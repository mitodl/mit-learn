"""Integration tests for learning_resources.lib.warehouse against a real
StarRocks instance (the `starrocks/allin1-ubuntu` image — see
docker-compose.services.yml and .github/workflows/ci.yml).

Skipped entirely unless STARROCKS_HOST is configured, so a local `pytest`
run without the `backend` compose profile up (or without CI's service
container) doesn't fail — warehouse_test.py's mock-based tests already cover
this module's logic without a live dependency; these tests exist to prove
the DB-API wiring itself works against a real StarRocks server, which a
mock can't do.
"""

import os
from datetime import UTC, datetime, timedelta

import pytest
from django.conf import settings
from django.test import override_settings

from learning_resources.lib.warehouse import (
    BaseWarehouseETLTask,
    iter_group_stats,
    iter_rows,
)
from learning_resources.lib.warehouse_factories import WarehouseTestRowFactory

pytestmark = [
    pytest.mark.skipif(
        not settings.STARROCKS_HOST,
        reason="STARROCKS_HOST is not configured — no live StarRocks to test against",
    ),
]

# CI runs `pytest -n logical` (see .github/workflows/ci.yml); these
# tests share one real StarRocks table across a CREATE/INSERT/DROP
# lifecycle, so two xdist workers running this module's tests concurrently
# would race on it (one worker's teardown DROP colliding with another's
# still-running test, or their inserted rows contaminating each other's
# assertions). PYTEST_XDIST_WORKER is unset (falls back to "master") when
# not running under xdist, so this is a no-op outside CI.
_WORKER_ID = os.environ.get("PYTEST_XDIST_WORKER", "master")
_TEST_DB = f"test_integrations_{_WORKER_ID}"
_TEST_TABLE = "integrations__learn__test"
_TEST_VIEW = f"{_TEST_DB}.{_TEST_TABLE}"


@pytest.fixture
def starrocks_conn():
    """Open a live connection to the StarRocks test instance, with a scratch
    table created before the test and dropped after.
    """
    import pymysql

    conn = pymysql.connect(
        host=settings.STARROCKS_HOST,
        port=settings.STARROCKS_PORT,
        user=settings.STARROCKS_USER,
        password=settings.STARROCKS_PASSWORD,
    )
    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS {_TEST_DB}")
            cur.execute(f"""
                CREATE TABLE IF NOT EXISTS {_TEST_VIEW} (
                    id INT,
                    title VARCHAR(255),
                    last_modified DATETIME
                )
                ENGINE=OLAP
                DUPLICATE KEY(id)
                DISTRIBUTED BY HASH(id)
                PROPERTIES ("replication_num" = "1")
            """)
        conn.commit()
        yield conn
    finally:
        with conn.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS {_TEST_VIEW}")
        conn.commit()
        conn.close()


def _insert_rows(conn, rows):
    with conn.cursor() as cur:
        cur.executemany(
            f"INSERT INTO {_TEST_VIEW} (id, title, last_modified) VALUES (%s, %s, %s)",  # noqa: S608
            [(row["id"], row["title"], row["last_modified"]) for row in rows],
        )
    conn.commit()


class _CollectingTask(BaseWarehouseETLTask):
    name = "test.CollectingTask"
    table_name = _TEST_TABLE
    writes = None

    def fetch_and_upsert(self, conn, *, since=None, **_) -> int:
        self.collected = list(iter_rows(conn, self.view_name, since=since))
        return len(self.collected)


def test_iter_rows_reads_real_rows(starrocks_conn):
    """iter_rows pulls actual rows back from a live StarRocks table."""
    rows = WarehouseTestRowFactory.create_batch(3)
    _insert_rows(starrocks_conn, rows)

    result = sorted(iter_rows(starrocks_conn, _TEST_VIEW), key=lambda r: r["id"])

    assert [r["id"] for r in result] == sorted(row["id"] for row in rows)
    assert [r["title"] for r in result] == [
        row["title"] for row in sorted(rows, key=lambda r: r["id"])
    ]


def test_iter_rows_since_filters_real_rows(starrocks_conn):
    """An incremental pull only returns rows newer than the watermark."""
    now = datetime.now(tz=UTC)
    old_row = WarehouseTestRowFactory.create(
        id=1, last_modified=now - timedelta(days=1)
    )
    new_row = WarehouseTestRowFactory.create(
        id=2, last_modified=now + timedelta(minutes=1)
    )
    _insert_rows(starrocks_conn, [old_row, new_row])

    result = list(iter_rows(starrocks_conn, _TEST_VIEW, since=now))

    assert [r["id"] for r in result] == [new_row["id"]]


def test_iter_rows_where_filters_real_rows(starrocks_conn):
    """A where clause binds its values, including ones that need escaping."""
    rows = [
        WarehouseTestRowFactory.create(id=1, title="course-v1:MITx+6.00'x"),
        WarehouseTestRowFactory.create(id=2, title="other"),
    ]
    _insert_rows(starrocks_conn, rows)

    result = list(
        iter_rows(starrocks_conn, _TEST_VIEW, where={"title": "course-v1:MITx+6.00'x"})
    )

    assert [r["id"] for r in result] == [1]


def test_iter_rows_reads_named_columns_including_a_reserved_word(starrocks_conn):
    """Named columns are quoted, so a column called key (reserved) reads"""
    view = f"{_TEST_DB}.integrations__learn__test_keys"
    with starrocks_conn.cursor() as cur:
        cur.execute(f"""
            CREATE TABLE IF NOT EXISTS {view} (
                id INT,
                `key` VARCHAR(255),
                content VARCHAR(255)
            )
            ENGINE=OLAP
            DUPLICATE KEY(id)
            DISTRIBUTED BY HASH(id)
            PROPERTIES ("replication_num" = "1")
        """)
        cur.execute(f"INSERT INTO {view} VALUES (1, 'a', 'text')")  # noqa: S608
    starrocks_conn.commit()
    try:
        result = list(iter_rows(starrocks_conn, view, columns=("id", "key")))
    finally:
        with starrocks_conn.cursor() as cur:
            cur.execute(f"DROP TABLE IF EXISTS {view}")
        starrocks_conn.commit()

    assert result == [{"id": 1, "key": "a"}]


def test_iter_group_stats_aggregates_real_rows(starrocks_conn):
    """iter_group_stats returns one row of aggregates per group, ignoring nulls."""
    newest = datetime(2026, 10, 20, 10, tzinfo=UTC)
    rows = [
        WarehouseTestRowFactory.create(
            id=1, title="a", last_modified=newest - timedelta(days=1)
        ),
        WarehouseTestRowFactory.create(id=2, title="a", last_modified=newest),
        WarehouseTestRowFactory.create(id=3, title="a", last_modified=None),
        WarehouseTestRowFactory.create(id=4, title="b", last_modified=newest),
    ]
    _insert_rows(starrocks_conn, rows)

    result = list(
        iter_group_stats(
            starrocks_conn,
            _TEST_VIEW,
            "title",
            columns=("last_modified",),
            where={"title": "a"},
        )
    )

    assert result == [
        {
            "title": "a",
            "row_count": 3,
            "last_modified_count": 2,
            "last_modified_max": newest.replace(tzinfo=None),
        }
    ]


def test_base_warehouse_etl_task_runs_against_real_starrocks(mocker, starrocks_conn):
    """BaseWarehouseETLTask.run() connects, fetches, and closes against a
    real StarRocks connection end-to-end (connect_to_warehouse itself, not
    just iter_rows, since the other tests here pass starrocks_conn directly).

    Uses a second, task-owned connection rather than the `starrocks_conn`
    fixture's own connection: `run()` unconditionally closes whatever
    connect_to_warehouse() returns, which would otherwise close the
    fixture's connection out from under its own teardown.
    """
    import pymysql

    task_conn = pymysql.connect(
        host=settings.STARROCKS_HOST,
        port=settings.STARROCKS_PORT,
        user=settings.STARROCKS_USER,
        password=settings.STARROCKS_PASSWORD,
    )
    mocker.patch(
        "learning_resources.lib.warehouse.connect_to_warehouse",
        return_value=task_conn,
    )
    rows = WarehouseTestRowFactory.create_batch(2)
    _insert_rows(starrocks_conn, rows)

    task = _CollectingTask()
    # default_catalog is StarRocks' internal catalog, where the scratch
    # table lives; this also exercises the WAREHOUSE_* composition end to end.
    with override_settings(
        WAREHOUSE_CATALOG="default_catalog", WAREHOUSE_SCHEMA=_TEST_DB
    ):
        count = task.run()

    assert count == len(rows)
    assert {r["id"] for r in task.collected} == {row["id"] for row in rows}
