"""Warehouse-pull loading of content files.

The OL Data Platform's ``integrations__learn__content_files`` (MITx Online and
xPRO) and ``integrations__learn__ocw_content_files`` views have one row per file
with its extracted text. Together they are far larger than the catalog views:
the Open edX one alone had 2.9 million rows in 5.6 GB of compressed Parquet on
2026-10-26. The warehouse connection buffers a whole result in memory, so they
are never read whole, and every read names one run.

A source's sync reads one row of aggregates per run (``iter_group_stats``), and
queues a load for each run whose fingerprint differs from the one stored on it
(``LearningResourceRun.checksum``, which the archive ETL keeps its archive's
checksum in). A load reads that run's rows and hands them to the loader the
archive ETL uses. A run the view does not list is left alone: the view holds a
run back while its export is being checked, so absence does not mean deletion.

A load unpublishes the run's files its rows leave out, unless the number of rows
it read differs from the number it was told to expect
(ol-data-platform docs/design/contentfile_scoped_pull_contract.md §4). That count
comes from the same build as the rows, so it can't catch a build that names a
run's files differently, and a load refuses to unpublish more of a run's files by
key than MAX_UNPUBLISH_SHARE of them or RUN_UNPUBLISH_FLOOR, whichever is more. A
file whose extraction failed has a row with no text. Its stored row is left as it
is and is not unpublished.

An Open edX load then replaces the run's units (Unit, UnitContentFile) with the
ones ``integrations__learn__content_file_units`` lists for it, built by a port of
OlxArchive.units from the export the files came from, as the archive ETL does
after loading an archive's files. A run the units view has no rows for keeps the
units it has, as when the archive ETL can't build them.

When a run's files land but its unit rows don't load (e.g. a row with no title),
the run stores a units-pending marker in place of its fingerprint, and later
syncs retry only its units (``retry_run_units``) until they load or the files
change, without reloading the files or reindexing them.

Canvas's ETL writes a course from the same archive as its files, so its course
and run come from ``integrations__learn__canvas_courses`` (``load_canvas_course``)
and its sync and loads need the warehouse to own both. Its files have no release
dates, units, completeness or learning materials, as in the archive ETL.
"""

import json
import logging
from collections.abc import Collection
from enum import StrEnum
from typing import NamedTuple

from django.db.models import Count, Q

from learning_resources.constants import CONTENT_TYPE_PAGE, LearningResourceType
from learning_resources.etl import canvas, loaders
from learning_resources.etl.constants import ETLSource
from learning_resources.etl.ownership import CONTENT_FILE
from learning_resources.etl.utils import hide_unreleased_files
from learning_resources.etl.warehouse_guards import (
    refuse_empty,
    refuse_unpublish_share,
    utc_timestamp_or_none,
    warehouse_list,
)
from learning_resources.models import LearningResourceRun
from main.utils import checksum_for_content, clean_data

log = logging.getLogger(__name__)

OPEN_EDX_VIEW = "integrations__learn__content_files"
OCW_VIEW = "integrations__learn__ocw_content_files"
CANVAS_VIEW = "integrations__learn__canvas_content_files"
VIEWS = {
    ETLSource.mitxonline.name: OPEN_EDX_VIEW,
    ETLSource.xpro.name: OPEN_EDX_VIEW,
    ETLSource.ocw.name: OCW_VIEW,
    ETLSource.canvas.name: CANVAS_VIEW,
}
# The sources whose ETL writes the course along with its files, from one row per
# run of this view, keyed by run_id.
CANVAS_COURSES_VIEW = "integrations__learn__canvas_courses"
COURSE_VIEWS = {ETLSource.canvas.name: CANVAS_COURSES_VIEW}
# What a sync or load of a source's content files writes, and so must own
WRITES = {
    etl_source: [LearningResourceType.course.name, CONTENT_FILE]
    if etl_source in COURSE_VIEWS
    else [CONTENT_FILE]
    for etl_source in VIEWS
}
# The sources whose files have release dates
DATED_SOURCES = (ETLSource.mitxonline.name, ETLSource.xpro.name)
# The sources whose runs have units. OCW's ETL builds none.
OPEN_EDX_UNITS_VIEW = "integrations__learn__content_file_units"
UNIT_VIEWS = {
    ETLSource.mitxonline.name: OPEN_EDX_UNITS_VIEW,
    ETLSource.xpro.name: OPEN_EDX_UNITS_VIEW,
}
RUN_COLUMN = "run_readable_id"
EXTRACTION_FAILED = "failed"
# Files one load may unpublish whatever the run's size, so that ordinary edits
# to a small run (where one file is over MAX_UNPUBLISH_SHARE) still load.
RUN_UNPUBLISH_FLOOR = 10

# The columns whose aggregates tell that a run changed. The OCW view's
# last_modified moves for every file of a course when any of them changes. The
# Open edX one moves with an export. The platform can also recompute a file's
# release date without one, which these catch if it moves the run's latest date
# or dates another file. Any other recompute needs a reload.
FINGERPRINT_COLUMNS = {
    ETLSource.mitxonline.name: ("last_modified", "release_date"),
    ETLSource.xpro.name: ("last_modified", "release_date"),
    ETLSource.ocw.name: ("last_modified",),
    # every row of a course moves when its newest export is read
    ETLSource.canvas.name: ("last_modified",),
}
# What a units-only retry reads of a run's files besides the FINGERPRINT_COLUMNS
# (retry_run_units): not their text
UNITS_RETRY_COLUMNS = ("key", "course_xml_version", "extraction_status")


class UnitsLoad(StrEnum):
    """What became of an Open edX run's units in a load"""

    LOADED = "loaded"
    # the units can't be trusted for this export, or the files didn't land:
    # the next sync reloads the whole run
    REREAD = "reread"
    # the files landed and the unit rows were read, but they didn't load: the
    # next sync retries only the units
    PENDING = "pending"


def _fingerprint(etl_source: str, stats: dict) -> str:
    """Hash a run's aggregates, as ``iter_group_stats`` names them"""
    fields = ["row_count"]
    for column in FINGERPRINT_COLUMNS[etl_source]:
        fields += [f"{column}_count", f"{column}_max"]
    return checksum_for_content(
        json.dumps([stats[field] for field in fields], default=str)
    )


def _units_pending(fingerprint: str) -> str:
    """
    Return what a run stores in place of its fingerprint when its files landed
    and its units didn't. A hash, so it fits the 32 characters the fingerprint
    does.
    """
    return checksum_for_content(f"units pending {fingerprint}")


def _stats_of_rows(etl_source: str, rows: list[dict]) -> dict:
    """Compute from a run's rows the aggregates iter_group_stats reads from the view"""
    stats = {"row_count": len(rows)}
    for column in FINGERPRINT_COLUMNS[etl_source]:
        values = [row[column] for row in rows if row[column] is not None]
        stats[f"{column}_count"] = len(values)
        stats[f"{column}_max"] = max(values, default=None)
    return stats


def _loadable_runs(etl_source: str):
    """
    Return the runs a source's content files load into: the runs of a published
    or test-mode course, best first where two courses share a run id, as
    edx_shared.run_for_edx_archive chooses.
    """
    return (
        LearningResourceRun.objects.filter(
            Q(learning_resource__published=True) | Q(learning_resource__test_mode=True),
            learning_resource__etl_source=etl_source,
            learning_resource__resource_type=LearningResourceType.course.name,
        )
        .select_related("learning_resource")
        .order_by("-published", "id")
    )


def loadable_run(etl_source: str, run_id: str) -> LearningResourceRun | None:
    """Return the run a source's content files for a run id load into, if any"""
    return _loadable_runs(etl_source).filter(run_id=run_id).first()


def _stored_runs(etl_source: str) -> dict[str, tuple[str | None, int]]:
    """Return each loadable run's stored checksum and number of published files"""
    stored = {}
    for run_id, checksum, published_files in (
        _loadable_runs(etl_source)
        .annotate(
            published_files=Count(
                "content_files", filter=Q(content_files__published=True)
            )
        )
        .values_list("run_id", "checksum", "published_files")
    ):
        stored.setdefault(run_id, (checksum, published_files))
    return stored


class RunsToLoad(NamedTuple):
    """What a source's sync loads"""

    # (run_id, number of rows) of each run to load
    files: list[tuple[str, int]]
    # run_id of each run whose files are current and whose units are pending,
    # to retry alone (retry_run_units)
    units: list[str]


def runs_to_load(
    etl_source: str, run_stats: list[dict], *, allow_mass_unpublish: bool = False
) -> RunsToLoad:
    """
    Choose the runs a source's sync should load.

    A run is loaded when its fingerprint differs from the stored one, or when
    it has no published files, as process_course_archive reloads a run whose
    files were unpublished or deleted since. A run whose files are current and
    whose units are pending gets its units retried alone.

    Args:
        etl_source (str): the source
        run_stats (list of dict): one row per run from iter_group_stats
        allow_mass_unpublish (bool): lift the limit on how many files may go

    Returns:
        RunsToLoad: the runs whose files to load, and those whose units to retry

    Raises:
        ExtractException: the view is empty, or the loads would unpublish too
            many files
    """
    refuse_empty(**{VIEWS[etl_source]: run_stats})
    stored = _stored_runs(etl_source)

    to_load = RunsToLoad(files=[], units=[])
    missing = 0
    for stats in run_stats:
        run_id = stats[RUN_COLUMN]
        if run_id not in stored:
            continue
        checksum, published_files = stored[run_id]
        if published_files:
            fingerprint = _fingerprint(etl_source, stats)
            if checksum == fingerprint:
                continue
            if checksum == _units_pending(fingerprint):
                if etl_source in UNIT_VIEWS:
                    to_load.units.append(run_id)
                continue
        to_load.files.append((run_id, stats["row_count"]))
        missing += max(published_files - stats["row_count"], 0)
    if not allow_mass_unpublish:
        refuse_unpublish_share(
            f"{etl_source} content files",
            sum(published_files for _, published_files in stored.values()),
            missing,
        )
    return to_load


def _transform_common(row: dict) -> dict:
    """Transform the columns of a row both views carry into ContentFile fields"""
    return {
        "key": row["key"],
        "published": bool(row["published"]),
        "title": row["title"],
        "url": row["url"],
        "content": row["content"],
        "content_title": row["content_title"],
        "content_type": row["content_type"],
        "file_extension": row["file_extension"],
    }


def transform_open_edx_row(row: dict) -> dict:
    """
    Transform a row of integrations__learn__content_files into what
    utils.transform_content_files builds. The view leaves out archive_checksum,
    the checksum of the file's bytes, which only the archive ETL reads.
    """
    return {
        **_transform_common(row),
        "edx_module_id": row["edx_module_id"],
        "source_path": row["source_path"],
        "release_date": utc_timestamp_or_none(row["release_date"]),
    }


def transform_ocw_row(row: dict) -> dict:
    """
    Transform a row of integrations__learn__ocw_content_files into what
    ocw.transform_content_files builds. The view carries a resource's HTML body
    as published, and ocw.transform_contentfile cleans it.
    """
    is_page = row["content_type"] == CONTENT_TYPE_PAGE
    return {
        **_transform_common(row),
        "description": row["description"]
        if is_page
        else clean_data(row["description"]),
        "file_type": row["file_type"],
        "image_src": row["image_src"],
        "youtube_id": row["youtube_id"],
        "content_tags": warehouse_list(row["content_tags"]),
    }


def transform_canvas_row(row: dict) -> dict:
    """
    Transform a row of integrations__learn__canvas_content_files into what
    canvas.transform_canvas_content_files builds
    """
    return {
        **_transform_common(row),
        "edx_module_id": row["edx_module_id"],
        "source_path": row["source_path"],
    }


TRANSFORMS = {
    ETLSource.mitxonline.name: transform_open_edx_row,
    ETLSource.xpro.name: transform_open_edx_row,
    ETLSource.ocw.name: transform_ocw_row,
    ETLSource.canvas.name: transform_canvas_row,
}


def load_canvas_course(row: dict) -> LearningResourceRun:
    """
    Write a row of integrations__learn__canvas_courses as its course and run, as
    run_for_canvas_archive writes them from the course's archive

    Args:
        row (dict): the course's row

    Returns:
        LearningResourceRun: the course's run
    """
    return canvas.upsert_canvas_course(
        row["course_id"],
        row["course_code"],
        title=row["title"],
        url=row["url"],
        start_date=canvas.parse_canvas_date(row["start_date"]),
        end_date=canvas.parse_canvas_date(row["end_date"]),
    )


def transform_unit_rows(rows: list[dict]) -> list[dict]:
    """
    Transform a run's rows of integrations__learn__content_file_units into the
    unit data OlxArchive.units builds, in the same order

    Args:
        rows (list of dict): the run's rows in the units view

    Returns:
        list of dict: unit data for load_course_units
    """
    return [
        {
            "external_id": row["external_id"],
            "kind": row["kind"],
            "title": row["title"],
            "url": row["url"],
            "content_files": dict(json.loads(row["content_files"])),
        }
        for row in sorted(rows, key=lambda row: row["unit_order"])
    ]


def load_run_units(
    run: LearningResourceRun,
    unit_rows: list[dict],
    failed_keys: Collection[str] = (),
) -> bool:
    """
    Replace a run's units with its rows of the units view. As in
    edx_shared.load_archive_units, a failure is logged rather than raised, so
    the run's files still count as loaded. Rows that can't be read keep the
    run's units less their links to files no longer published; a failed load
    keeps them as they were, links included, which unit_sources skips since it
    reads only published files.

    Args:
        run (LearningResourceRun): the run
        unit_rows (list of dict): the run's rows in its units view
        failed_keys (collection of str): keys of the run's files whose text
            failed to extract, so a unit dropped only for them is kept

    Returns:
        bool: whether the rows were read and loaded
    """
    units = []
    loaded = True
    try:
        units = transform_unit_rows(unit_rows)
    except Exception:
        log.exception("Units not read for run %s", run.run_id)
        loaded = False
    try:
        loaders.load_course_units(run, units, failed_keys=failed_keys)
    except Exception:
        log.exception("Units not loaded for run %s", run.run_id)
        return False
    return loaded


def _units_match_files(
    run: LearningResourceRun, rows: list[dict], unit_rows: list[dict] | None
) -> bool:
    """
    Tell whether a run's unit rows come from the export its file rows do. The
    files and units views are replaced in separate commits, so a read between
    the two can pair a new export's files with the last export's units. With no
    rows of either there is nothing to compare.
    """
    if not (rows and unit_rows):
        return True
    file_versions = {row["course_xml_version"] for row in rows}
    unit_versions = {row["course_xml_version"] for row in unit_rows}
    if len(file_versions) == 1 and unit_versions == file_versions:
        return True
    log.warning(
        "Units of %s are from export %s and its files from %s; keeping its units",
        run.run_id,
        sorted(unit_versions),
        sorted(file_versions),
    )
    return False


def _keep_outline(run: LearningResourceRun):
    """
    Keep a run's units, less their links to files no longer published, logging
    a failure as load_run_units does so the run's files still count as loaded
    """
    try:
        loaders.load_course_units(run, [])
    except Exception:
        log.exception("Unit links not pruned for run %s", run.run_id)


def _load_open_edx_units(  # noqa: PLR0913
    run: LearningResourceRun,
    unit_rows: list[dict] | None,
    *,
    files_landed: bool,
    units_unread: bool,
    units_match: bool,
    failed_keys: Collection[str],
) -> UnitsLoad:
    """
    Replace an Open edX run's units once all its files have landed, and say
    what the run should store in place of its fingerprint.

    Otherwise the outline is kept, less its links to unpublished files: before
    the files land (a short read, or a file that failed to save), because a unit
    whose new file is missing would lose its links and then the unit itself;
    with no unit rows (a source with no units view); and when the units can't
    be trusted for this export, which also holds back the fingerprint so the
    next sync reads them again. That is when the units view couldn't be read,
    when its rows are from another export than the files, and when it has no
    rows for the run: a built run always has its context unit, so none means
    the units for this export aren't built yet, or their build failed.

    Args:
        run (LearningResourceRun): the run
        unit_rows (list of dict | None): the run's rows in its units view
        files_landed (bool): every expected row was read and every file tried
            was saved
        units_unread (bool): the units view was there to read and the read failed
        units_match (bool): the unit rows are from the files' export
        failed_keys (collection of str): keys of the run's files whose text
            failed to extract

    Returns:
        UnitsLoad: REREAD when the whole run should be read again, PENDING when
        only its units should
    """
    if unit_rows is None and not units_unread:
        _keep_outline(run)
        return UnitsLoad.LOADED
    if units_unread or not unit_rows or not units_match:
        if unit_rows == []:
            log.warning("No units built yet for run %s; keeping its units", run.run_id)
        _keep_outline(run)
        return UnitsLoad.REREAD
    if not files_landed:
        _keep_outline(run)
        return UnitsLoad.REREAD
    if load_run_units(run, unit_rows, failed_keys):
        return UnitsLoad.LOADED
    return UnitsLoad.PENDING


def _load_ocw_course_values(
    run: LearningResourceRun, rows: list[dict], *, complete: bool
) -> None:
    """
    Recompute what ocw_courses_etl derives for an OCW course from its files: the
    completeness score, from a complete read only, and the learning materials
    """
    if complete:
        # from every row, as a failed file still counts toward the score
        loaders.calculate_completeness(
            run,
            content_tags=[warehouse_list(row["content_tags"]) for row in rows],
        )
    loaders.load_learning_materials(
        run, run.content_files.filter(published=True).values_list("id", flat=True)
    )


def _refuse_unpublish_by_key(
    run: LearningResourceRun, rows: list[dict], *, allow_shrink: bool
) -> None:
    """
    Raise if the prune would unpublish more of the run's published files than
    the limit, counted by key: a build that renames every file has the same
    count. With ``allow_shrink``, the files the count drop explains don't count.
    """
    published = set(
        run.content_files.filter(published=True).values_list("key", flat=True)
    )
    missing = len(published - {row["key"] for row in rows})
    if allow_shrink:
        # the sync was told the count drop is real; renames still count
        missing -= max(len(published) - len(rows), 0)
    refuse_unpublish_share(
        f"{run.learning_resource.etl_source} content files of run {run.run_id}",
        len(published),
        missing,
        floor=RUN_UNPUBLISH_FLOOR,
    )


def load_run(  # noqa: PLR0913
    run: LearningResourceRun,
    rows: list[dict],
    *,
    expected_count: int | None = None,
    allow_mass_unpublish: bool = False,
    allow_shrink: bool = False,
    unit_rows: list[dict] | None = None,
    units_unread: bool = False,
) -> int:
    """
    Load one run's rows as its content files, and an Open edX run's unit rows as
    its units.

    The stored fingerprint is cleared first and set only when the whole run
    landed, so a sync reloads a run that was read short, had a file fail to save
    or stopped partway. A run reloaded for having no published files already has
    the view's fingerprint, so leaving it in place would strand the repair. An
    Open edX run's units are replaced only once its files have landed, and its
    fingerprint waits for them too, so units that couldn't be read are retried
    with the files. Unit rows that were read and didn't load store the
    units-pending marker, so only the units are retried (see
    _load_open_edx_units and retry_run_units).

    Args:
        run (LearningResourceRun): the run
        rows (list of dict): the run's rows in its source's view
        expected_count (int | None): how many rows the sender saw. Any other
            number of rows skips the prune, and None trusts ``rows``
        allow_mass_unpublish (bool): lift the limit on how many of the run's
            published files the prune may unpublish
        allow_shrink (bool): don't count against the limit the files that the
            drop from the run's published files to its rows explains. Keys
            that changed beyond that still count, so a renamed run is refused
        unit_rows (list of dict | None): an Open edX run's rows in its units view
        units_unread (bool): the run's units view couldn't be read, so its
            fingerprint isn't stored and the next sync tries the units again

    Returns:
        int: the number of files loaded

    Raises:
        ExtractException: the prune would unpublish more of the run's files
            than the limit, checked before anything is written
    """
    etl_source = run.learning_resource.etl_source
    complete = expected_count is None or len(rows) == expected_count
    if not complete:
        log.warning(
            "Read %d of %d rows for %s run %s; not unpublishing its missing files",
            len(rows),
            expected_count,
            etl_source,
            run.run_id,
        )
    # before anything is written, so a view without course_xml_version fails
    # the load with nothing changed
    units_match = _units_match_files(run, rows, unit_rows)
    if run.checksum:
        run.checksum = None
        run.save(update_fields=["checksum"])
    if not rows:
        # nothing says the run emptied (the view holds a run back while its
        # export is checked), and the cleared fingerprint lets a sync retry it
        log.info("No rows for %s run %s; keeping its files", etl_source, run.run_id)
        return 0
    if complete and not allow_mass_unpublish:
        _refuse_unpublish_by_key(run, rows, allow_shrink=allow_shrink)
    failed_keys = [
        row["key"] for row in rows if row["extraction_status"] == EXTRACTION_FAILED
    ]
    extraction_failures = len(failed_keys)
    if etl_source in DATED_SOURCES:
        # every row, because a file that doesn't load keeps its old text, and a
        # date that moved has to hide or show that text
        hide_unreleased_files(
            run,
            {row["key"]: utc_timestamp_or_none(row["release_date"]) for row in rows},
        )
    transform = TRANSFORMS[etl_source]
    file_ids = loaders.load_content_files(
        run,
        (
            transform(row)
            for row in rows
            if row["extraction_status"] != EXTRACTION_FAILED
        ),
        failed_keys=failed_keys,
        prune=complete,
    )
    if not file_ids:
        return 0
    landed = complete and len(failed_keys) == extraction_failures
    units = UnitsLoad.LOADED
    if etl_source == ETLSource.ocw.name:
        _load_ocw_course_values(run, rows, complete=complete)
    elif etl_source in UNIT_VIEWS:
        units = _load_open_edx_units(
            run,
            unit_rows,
            files_landed=landed,
            units_unread=units_unread,
            units_match=units_match,
            failed_keys=failed_keys,
        )
    if landed and units != UnitsLoad.REREAD:
        fingerprint = _fingerprint(etl_source, _stats_of_rows(etl_source, rows))
        run.checksum = (
            fingerprint if units == UnitsLoad.LOADED else _units_pending(fingerprint)
        )
        run.save(update_fields=["checksum"])
    return len(file_ids)


def retry_run_units(
    run: LearningResourceRun,
    rows: list[dict],
    unit_rows: list[dict] | None,
    *,
    units_unread: bool = False,
) -> bool:
    """
    Load the units of a run whose files landed and whose units didn't, without
    reading or loading its files again. The run's files have to be the ones
    that landed: when its marker no longer matches their aggregates, the next
    sync reloads the whole run. Units that can't be read, aren't built or are
    from another export clear the marker, which also has the next sync reload
    the whole run, as a load does.

    Args:
        run (LearningResourceRun): the run
        rows (list of dict): the run's rows in its files view, with the
            UNITS_RETRY_COLUMNS and its source's FINGERPRINT_COLUMNS. One read,
            so the aggregates and the failed keys are from the same export
        unit_rows (list of dict | None): the run's rows in its units view
        units_unread (bool): the units view couldn't be read

    Returns:
        bool: whether the units loaded
    """
    etl_source = run.learning_resource.etl_source
    fingerprint = _fingerprint(etl_source, _stats_of_rows(etl_source, rows))
    # a load may have run since the sync chose this run
    run.refresh_from_db(fields=["checksum"])
    if run.checksum != _units_pending(fingerprint):
        log.info(
            "Units of %s no longer pending for these files; not retrying", run.run_id
        )
        return False
    units = _load_open_edx_units(
        run,
        unit_rows,
        files_landed=True,
        units_unread=units_unread,
        units_match=_units_match_files(run, rows, unit_rows),
        failed_keys=[
            row["key"] for row in rows if row["extraction_status"] == EXTRACTION_FAILED
        ],
    )
    if units == UnitsLoad.LOADED:
        run.checksum = fingerprint
    elif units == UnitsLoad.REREAD:
        run.checksum = None
    run.save(update_fields=["checksum"])
    return units == UnitsLoad.LOADED
