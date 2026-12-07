"""Tests for the warehouse-pull view counts"""

import uuid
from datetime import UTC, datetime

import pytest

from learning_resources import tasks
from learning_resources.api import update_resource_view_counts
from learning_resources.etl import posthog, warehouse_view_counts
from learning_resources.etl.ownership import Pipeline, writing_as
from learning_resources.factories import (
    ETLSourceOwnershipFactory,
    LearningResourceFactory,
    LearningResourceViewEventFactory,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def warehouse_owns_view_counts():
    """Name the warehouse as the owner of (posthog, view_count)"""
    ETLSourceOwnershipFactory.create(
        etl_source=warehouse_view_counts.VIEW_COUNTS_SOURCE,
        resource_type=warehouse_view_counts.VIEW_COUNT,
        owner=Pipeline.WAREHOUSE,
    )


@pytest.fixture
def mock_upserted(mocker):
    """Mock the reindex the legacy recount also triggers"""
    return mocker.patch(
        "learning_resources.etl.warehouse_view_counts.resource_upserted_actions"
    )


def row(resource, count):
    """Row of integrations__learn__resource_view_counts"""
    return {
        "learning_resource_id": resource.id,
        "view_count": count,
        "drawer_view_count": count // 10,
    }


@pytest.mark.usefixtures("warehouse_owns_view_counts")
def test_sync_view_counts_writes_changed_counts(mock_upserted):
    """Only counts that changed are written and reindexed"""
    unchanged = LearningResourceFactory.create(view_count=5)
    raised = LearningResourceFactory.create(view_count=5)
    lowered = LearningResourceFactory.create(view_count=50)
    never_counted = LearningResourceFactory.create(view_count=None)
    absent = LearningResourceFactory.create(view_count=7)

    with writing_as(Pipeline.WAREHOUSE):
        changed = warehouse_view_counts.sync_view_counts(
            [
                row(unchanged, 5),
                row(raised, 9),
                row(lowered, 40),
                row(never_counted, 3),
            ]
        )

    assert changed == 3
    for resource, count in (
        (unchanged, 5),
        (raised, 9),
        (lowered, 40),
        (never_counted, 3),
        (absent, 7),
    ):
        resource.refresh_from_db()
        assert resource.view_count == count
    assert {call.args[0].id for call in mock_upserted.call_args_list} == {
        raised.id,
        lowered.id,
        never_counted.id,
    }
    for call in mock_upserted.call_args_list:
        assert call.kwargs == {"percolate": False, "generate_embeddings": False}


@pytest.mark.usefixtures("warehouse_owns_view_counts")
def test_sync_view_counts_skips_unpublished_and_unknown(mock_upserted):
    """An unpublished resource keeps its count, and an unknown id is ignored"""
    unpublished = LearningResourceFactory.create(view_count=1, published=False)

    with writing_as(Pipeline.WAREHOUSE):
        changed = warehouse_view_counts.sync_view_counts(
            [row(unpublished, 10), {"learning_resource_id": 999999, "view_count": 4}]
        )

    assert changed == 0
    unpublished.refresh_from_db()
    assert unpublished.view_count == 1
    mock_upserted.assert_not_called()


def test_sync_view_counts_writes_nothing_unless_warehouse_owns(mock_upserted):
    """With no ownership row the legacy task owns the counts"""
    resource = LearningResourceFactory.create(view_count=1)

    with writing_as(Pipeline.WAREHOUSE):
        assert warehouse_view_counts.sync_view_counts([row(resource, 10)]) == 0

    resource.refresh_from_db()
    assert resource.view_count == 1
    mock_upserted.assert_not_called()


@pytest.mark.parametrize("warehouse_owns", [True, False])
def test_get_learning_resource_views_runs_only_while_legacy_owns(
    mocker, warehouse_owns
):
    """The legacy task stops extracting once the warehouse owns the counts"""
    if warehouse_owns:
        ETLSourceOwnershipFactory.create(
            etl_source=warehouse_view_counts.VIEW_COUNTS_SOURCE,
            resource_type=warehouse_view_counts.VIEW_COUNT,
            owner=Pipeline.WAREHOUSE,
        )
    mock_etl = mocker.patch("learning_resources.tasks.pipelines.posthog_etl")

    tasks.get_learning_resource_views.delay()

    assert mock_etl.called is not warehouse_owns


@pytest.mark.usefixtures("warehouse_owns_view_counts")
def test_sync_view_counts_task_reads_the_view(mocker, settings, mock_upserted):
    """SyncViewCountsTask reads the qualified view and writes its counts"""
    settings.WAREHOUSE_CATALOG = "ol_data_lake_production"
    settings.WAREHOUSE_SCHEMA = "ol_warehouse_production_integrations"
    resource = LearningResourceFactory.create(view_count=2)
    mocker.patch("learning_resources.lib.warehouse.connect_to_warehouse")
    mock_iter = mocker.patch(
        "learning_resources.tasks.iter_rows", return_value=iter([row(resource, 8)])
    )

    assert tasks.SyncViewCountsTask.run() == 1

    assert mock_iter.call_args.args[1] == (
        "ol_data_lake_production.ol_warehouse_production_integrations."
        "integrations__learn__resource_view_counts"
    )
    resource.refresh_from_db()
    assert resource.view_count == 8
    mock_upserted.assert_called_once()


@pytest.mark.parametrize("warehouse_owns", [True, False])
def test_update_resource_view_counts_recounts_only_while_legacy_owns(
    warehouse_owns,
):
    """The recount from stored events leaves the warehouse's counts alone"""
    if warehouse_owns:
        ETLSourceOwnershipFactory.create(
            etl_source=warehouse_view_counts.VIEW_COUNTS_SOURCE,
            resource_type=warehouse_view_counts.VIEW_COUNT,
            owner=Pipeline.WAREHOUSE,
        )
    resource = LearningResourceFactory.create(view_count=8)
    LearningResourceViewEventFactory.create_batch(2, learning_resource=resource)

    update_resource_view_counts()

    resource.refresh_from_db()
    assert resource.view_count == (8 if warehouse_owns else 2)


@pytest.mark.usefixtures("warehouse_owns_view_counts")
def test_legacy_loader_keeps_events_but_not_counts_once_warehouse_owns(mocker):
    """A legacy run past the task's check at the flip stores its events only"""
    mock_upserted = mocker.patch(
        "learning_resources.etl.posthog.resource_upserted_actions"
    )
    resource = LearningResourceFactory.create(view_count=8)

    posthog.load_posthog_lrd_view_events(
        [
            posthog.PostHogLearningResourceViewEvent(
                resource_id=resource.id,
                event_date=datetime(2026, 12, 7, tzinfo=UTC),
                event_uuid=str(uuid.uuid4()),
            )
        ]
    )

    assert resource.views.count() == 1
    resource.refresh_from_db()
    assert resource.view_count == 8
    mock_upserted.assert_not_called()
