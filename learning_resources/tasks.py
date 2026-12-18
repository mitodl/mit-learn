"""
learning_resources tasks
"""

import datetime as datetime_module
import logging
import uuid
from collections import Counter
from datetime import UTC, datetime

import boto3
import celery
from celery.exceptions import Ignore
from django.conf import settings
from django.core.cache import caches
from django.db import OperationalError, transaction
from django.db.models import F, Q
from django.utils import timezone

from learning_resources.api import (
    sync_website_content_to_learning_resource,
    unpublish_website_content_learning_resource,
)
from learning_resources.constants import (
    CREDENTIAL_METADATA_RESOURCE_TYPES,
    LearningResourceType,
    PlatformType,
)
from learning_resources.credentials_store import (
    active_credential_metadata_fields,
    incomplete_credential_metadata_query,
    missing_credential_metadata_fields,
)
from learning_resources.etl import (
    loaders,
    ovs,
    pipelines,
    podcast,
    shadow,
    warehouse_content_files,
    warehouse_guards,
    warehouse_media,
    warehouse_mitxonline,
    warehouse_ocw,
    warehouse_view_counts,
    warehouse_xpro,
    youtube,
)
from learning_resources.etl.canvas import (
    sync_canvas_archive,
)
from learning_resources.etl.canvas_utils import canvas_course_folder
from learning_resources.etl.constants import (
    MARKETING_PAGE_FILE_TYPE,
    RESOURCE_FILE_ETL_SOURCES,
    ETLSource,
)
from learning_resources.etl.edx_shared import (
    get_most_recent_course_archives,
    sync_edx_archive,
    sync_edx_course_files,
    unpublish_excluded_content_files,
)
from learning_resources.etl.loaders import (
    load_learning_materials,
    load_run_dependent_values,
)
from learning_resources.etl.ownership import (
    CONTENT_FILE,
    TRANSCRIPT,
    Pipeline,
    get_owner,
    is_shadow_run,
    may_write,
    writing_as,
)
from learning_resources.etl.pipelines import ocw_courses_etl
from learning_resources.etl.utils import (
    get_bucket_by_name,
    get_s3_prefix_for_source,
)
from learning_resources.lib.warehouse import (
    WAREHOUSE_STATE_CACHE,
    BaseWarehouseETLTask,
    connect_to_warehouse,
    iter_group_stats,
    iter_rows,
    run_locked,
)
from learning_resources.models import (
    ClaimExtraction,
    ContentFile,
    LearningResource,
    LearningResourceRun,
    Unit,
    VideoChannel,
)
from learning_resources.site_scrapers.utils import scraper_for_site
from learning_resources.utils import (
    build_program_children_content_bulk,
    content_files_loaded_actions,
    html_to_markdown,
    programs_needing_children_heal,
    resource_unpublished_actions,
    resource_upserted_actions,
    strip_markdown_images,
)
from learning_resources_search.constants import (
    CONTENT_FILE_TYPE,
    SEARCH_CONN_EXCEPTIONS,
)
from learning_resources_search.exceptions import RetryError
from main.celery import app
from main.constants import ISOFORMAT
from main.decorators import cooldown_task
from main.utils import chunks, now_in_utc, run_on_worker_loop
from news_events.etl import warehouse as news_warehouse
from news_events.tasks import (
    SyncMediumMITNewsTask,
    SyncMITPEEventsTask,
    SyncMITPENewsTask,
    SyncOLEventsTask,
)

log = logging.getLogger(__name__)

CLEANUP_RETRY_EXCEPTIONS = (*SEARCH_CONN_EXCEPTIONS, OperationalError)

# Lives in a DB-backed cache of its own (Redis is ephemeral, "durable" is
# culled) so a beat outage of any length is caught up by the next sweep.
RELEASED_CONTENT_FILES_WATERMARK_KEY = "released_content_files:swept_through"


@app.task(acks_late=True, reject_on_worker_lost=True)
def update_next_start_date_and_prices():
    """Update expired next start dates and prices"""
    resources = LearningResource.objects.filter(next_start_date__lt=timezone.now())
    for resource in resources:
        load_run_dependent_values(resource)
        if resource.published:
            resource_upserted_actions(
                resource, percolate=False, generate_embeddings=True
            )
    return len(resources)


@app.task(acks_late=True, reject_on_worker_lost=True)
def reindex_released_content_files() -> int:
    """
    Reindex runs with content files released since the last sweep (watermark
    minus OVERLAP, or LOOKBACK without one). The watermark only advances once
    every hook is dispatched, and now is read first so no release falls
    between two windows.
    """
    sweep_cache = caches["release_sweep"]
    now = now_in_utc()
    watermark = sweep_cache.get(RELEASED_CONTENT_FILES_WATERMARK_KEY)
    since = (
        watermark - settings.RELEASED_CONTENT_FILES_SWEEP_OVERLAP
        if watermark
        else now - settings.RELEASED_CONTENT_FILES_LOOKBACK
    )
    # visible() keeps the scan on contentfile_published_date_idx; the upper
    # bound repeats visible()'s so the index range stops at now
    run_ids = (
        ContentFile.objects.visible(now)
        .filter(release_date__gt=since, release_date__lte=now)
        .values_list("run_id", flat=True)
        .distinct()
    )
    runs = LearningResourceRun.objects.filter(id__in=run_ids)
    for run in runs:
        content_files_loaded_actions(run)
    sweep_cache.set(RELEASED_CONTENT_FILES_WATERMARK_KEY, now, timeout=None)
    return len(runs)


@app.task(acks_late=True, reject_on_worker_lost=True)
@cooldown_task(wait_time=900)
def get_mitxonline_data() -> int | None:
    """Execute the MITX Online ETL pipeline"""
    courses = pipelines.mitxonline_courses_etl()
    programs = pipelines.mitxonline_programs_etl()
    return len(courses) + len(programs)


@app.task
@cooldown_task(
    wait_time=900,
    key_func=lambda *, sheets_id=None: f"sheets_id={sheets_id}",
)
def get_oll_data(sheets_id=None) -> int | None:
    """Execute the OLL ETL pipeline.

    Args:
        sheets_id (str): If provided, retrieved data from the
        google spreadsheet with this id.

    """
    courses = pipelines.oll_etl(sheets_id)
    return len(courses)


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_mitpe_data():
    """Execute the Professional Education ETL pipeline"""
    courses, programs = pipelines.mitpe_etl()
    return len(courses) + len(programs)


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_sloan_data():
    """Execute the Sloan ETL pipelines"""
    courses = pipelines.sloan_courses_etl()
    return len(courses)


@app.task(acks_late=True, reject_on_worker_lost=True)
@cooldown_task(wait_time=900)
def get_xpro_data() -> int | None:
    """Execute the xPro ETL pipeline"""
    courses = pipelines.xpro_courses_etl()
    programs = pipelines.xpro_programs_etl()
    return len(courses) + len(programs)


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_mit_climate_data():
    """Execute the MIT Climate ETL pipeline"""
    articles = pipelines.mit_climate_etl()
    return len(articles)


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_content_files(  # noqa: PLR0913
    ids: list[int],
    etl_source: str,
    keys: list[str],
    *,
    overwrite: bool = False,
    overwrite_units: bool = False,
    ocr_pdfs: bool = False,
):
    """
    Task to sync edX course content files with database
    """
    if not (
        settings.AWS_ACCESS_KEY_ID
        and settings.AWS_SECRET_ACCESS_KEY
        and settings.COURSE_ARCHIVE_BUCKET_NAME is not None
    ):
        log.warning("Required settings missing for %s files", etl_source)
        return
    # the fan-out checked before queueing this, but the task can run after the
    # ownership row changes (a long fan-out, a redelivered message)
    if not may_write(etl_source, CONTENT_FILE):
        return
    sync_edx_course_files(
        etl_source,
        ids,
        keys,
        overwrite=overwrite,
        overwrite_units=overwrite_units,
        ocr_pdfs=ocr_pdfs,
    )


def get_content_tasks(  # noqa: PLR0913
    etl_source: str,
    *,
    chunk_size: int | None = None,
    overwrite: bool = False,
    overwrite_units: bool = False,
    learning_resource_ids: list[int] | None = None,
    ocr_pdfs: bool = False,
) -> celery.group:
    """
    Return a list of grouped celery tasks for indexing edx content
    """
    if chunk_size is None:
        chunk_size = settings.LEARNING_COURSE_ITERATOR_CHUNK_SIZE

    archive_keys = get_most_recent_course_archives(etl_source)
    learning_resources = _content_file_resource_ids(etl_source, learning_resource_ids)

    return celery.group(
        [
            get_content_files.si(
                ids,
                etl_source,
                archive_keys,
                overwrite=overwrite,
                overwrite_units=overwrite_units,
                ocr_pdfs=ocr_pdfs,
            )
            for ids in chunks(
                learning_resources,
                chunk_size=chunk_size,
            )
        ]
    )


def _content_file_resource_ids(etl_source: str, learning_resource_ids):
    """Course ids whose archives should be processed for an edX source"""
    if learning_resource_ids:
        return (
            LearningResource.objects.filter(
                id__in=learning_resource_ids, etl_source=etl_source
            )
            .order_by("-id")
            .values_list("id", flat=True)
        )
    return (
        LearningResource.objects.filter(Q(published=True) | Q(test_mode=True))
        .filter(course__isnull=False, etl_source=etl_source)
        .order_by("-id")
        .values_list("id", flat=True)
    )


@app.task(acks_late=True, reject_on_worker_lost=True)
def unpublish_excluded_files(
    ids: list[int], etl_source: str, keys: list[str], *, dry_run: bool = False
):
    """Unpublish excluded content files and date unreleased ones for some courses"""
    if not may_write(etl_source, CONTENT_FILE):
        return []
    return unpublish_excluded_content_files(etl_source, ids, keys, dry_run=dry_run)


@app.task(bind=True)
def unpublish_all_excluded_files(
    self, *, etl_source, chunk_size=None, learning_resource_ids=None, dry_run=False
):
    """Fan out unpublish_excluded_files over an edX source's current archives"""
    if not may_write(etl_source, CONTENT_FILE):
        return None
    if chunk_size is None:
        chunk_size = settings.LEARNING_COURSE_ITERATOR_CHUNK_SIZE
    archive_keys = get_most_recent_course_archives(etl_source)
    # drops whole courses with nothing to unpublish; the runs of the ones that
    # remain are guarded in unpublish_excluded_content_files, as a course keeps
    # runs whose archives would otherwise be downloaded for no rows. Not applied
    # to the ingestion fan-out, where a course with no content files yet is
    # exactly the one that needs its archive read.
    resource_ids = (
        _content_file_resource_ids(etl_source, learning_resource_ids)
        .filter(runs__content_files__isnull=False)
        .distinct()
    )
    return self.replace(
        celery.group(
            [
                unpublish_excluded_files.si(
                    ids, etl_source, archive_keys, dry_run=dry_run
                )
                for ids in chunks(resource_ids, chunk_size=chunk_size)
            ]
        )
    )


def _replace_with_content_tasks(task, etl_source: str, **kwargs):
    """
    Replace a task with the content-file fan-out for an edX source, if the legacy
    ETL still owns that source's content files.

    The check comes before get_content_tasks, which lists the archive bucket.
    """
    if not may_write(etl_source, CONTENT_FILE):
        return None
    return task.replace(get_content_tasks(etl_source, **kwargs))


@app.task(bind=True)
def import_all_oll_files(
    self,
    *,
    chunk_size=None,
    overwrite=False,
    overwrite_units=False,
    learning_resource_ids=None,
):
    """Ingest MIT edX files from an S3 bucket"""
    return _replace_with_content_tasks(
        self,
        ETLSource.oll.name,
        chunk_size=chunk_size,
        overwrite=overwrite,
        overwrite_units=overwrite_units,
        learning_resource_ids=learning_resource_ids,
    )


@app.task(bind=True)
def import_all_mitxonline_files(
    self,
    *,
    chunk_size=None,
    overwrite=False,
    overwrite_units=False,
    learning_resource_ids=None,
):
    """Ingest MITx Online files from an S3 bucket"""
    return _replace_with_content_tasks(
        self,
        ETLSource.mitxonline.name,
        chunk_size=chunk_size,
        overwrite=overwrite,
        overwrite_units=overwrite_units,
        learning_resource_ids=learning_resource_ids,
    )


@app.task(bind=True)
def import_all_xpro_files(
    self,
    *,
    chunk_size=None,
    overwrite=False,
    overwrite_units=False,
    learning_resource_ids=None,
):
    """Ingest xPRO OLX files from an S3 bucket"""
    return _replace_with_content_tasks(
        self,
        ETLSource.xpro.name,
        chunk_size=chunk_size,
        overwrite=overwrite,
        overwrite_units=overwrite_units,
        learning_resource_ids=learning_resource_ids,
    )


@app.task(bind=True)
def import_content_files(  # noqa: PLR0913
    self,
    etl_source,
    *,
    chunk_size=None,
    overwrite=False,
    overwrite_units=False,
    learning_resource_ids=None,
    ocr_pdfs=False,
):
    """Import content files for any edX-based ETL source.

    This task wraps get_content_tasks so that the S3 archive listing and
    task-group construction happen asynchronously in a Celery worker, rather
    than blocking the calling task. ocr_pdfs re-extracts every PDF with LLM OCR.
    """
    return _replace_with_content_tasks(
        self,
        etl_source,
        chunk_size=chunk_size,
        overwrite=overwrite,
        overwrite_units=overwrite_units,
        learning_resource_ids=learning_resource_ids,
        ocr_pdfs=ocr_pdfs,
    )


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_podcast_data():
    """
    Execute the Podcast ETL pipeline

    Returns:
        int:
            The number of results that were fetched
    """
    results = pipelines.podcast_etl()
    return len(list(results))


@app.task(acks_late=True)
def get_ocw_courses(
    *,
    url_paths,
    force_overwrite,
    utc_start_timestamp=None,
    skip_content_files=settings.OCW_SKIP_CONTENT_FILES,
    ocr_pdfs=False,
):
    """
    Task to sync a batch of OCW Next courses
    """
    if utc_start_timestamp:
        utc_start_timestamp = datetime.strptime(  # noqa: DTZ007
            utc_start_timestamp, ISOFORMAT
        )
        utc_start_timestamp = utc_start_timestamp.replace(tzinfo=UTC)

    ocw_courses_etl(
        url_paths=url_paths,
        force_overwrite=force_overwrite,
        start_timestamp=utc_start_timestamp,
        skip_content_files=skip_content_files,
        ocr_pdfs=ocr_pdfs,
    )


@app.task(bind=True, acks_late=True)
def update_ocw_learning_material_resources(self):  # noqa: ARG001
    """
    Task to update OCW learning materials resources without updating
    ocw courses or content files
    """

    for course in LearningResource.objects.filter(
        published=True, etl_source=ETLSource.ocw.name, resource_type="course"
    ):
        course_run = course.runs.filter(published=True).first()
        if not course_run:
            log.warning(
                "Published course %s has no published run; "
                "skipping learning materials update",
                course.readable_id,
            )
            continue
        content_file_ids = course_run.content_files.filter(published=True).values_list(
            "id", flat=True
        )

        try:
            load_learning_materials(course_run, content_file_ids)
        except Exception as e:
            error = (
                f"Error loading learning materials for course run {course_run.id}: {e}"
            )
            log.exception(error)


@app.task(bind=True, acks_late=True)
def get_ocw_data(  # noqa: PLR0913
    self,
    *,
    force_overwrite: bool | None = False,
    course_url_substring: str | None = None,
    utc_start_timestamp: datetime | None = None,
    prefix: str | None = None,
    skip_content_files: bool | None = settings.OCW_SKIP_CONTENT_FILES,
):
    """
    Task to sync OCW Next course data with database
    """
    if not (
        settings.AWS_ACCESS_KEY_ID
        and settings.AWS_SECRET_ACCESS_KEY
        and settings.OCW_LIVE_BUCKET
    ):
        log.warning("Required settings missing for get_ocw_data")
        return None

    if not may_write(ETLSource.ocw.name, LearningResourceType.course.name):
        return None

    # get all the courses prefixes we care about
    raw_data_bucket = boto3.resource(
        "s3",
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
    ).Bucket(name=settings.OCW_LIVE_BUCKET)

    ocw_courses = set()
    log.info("Assembling list of courses...")

    if not prefix:
        prefix = "courses/"

    if course_url_substring:
        prefix = prefix + course_url_substring + "/"

    for bucket_file in raw_data_bucket.objects.filter(Prefix=prefix):
        key_pieces = bucket_file.key.split("/")
        if "/".join(key_pieces[:2]) != "":
            path = "/".join(key_pieces[:2]) + "/"
            ocw_courses.add(path)

    if len(ocw_courses) == 0:
        log.info("No courses matching url substring")
        return None

    log.info("Backpopulating %d OCW courses...", len(ocw_courses))

    ocw_tasks = celery.group(
        [
            get_ocw_courses.si(
                url_paths=url_path,
                force_overwrite=force_overwrite,
                utc_start_timestamp=utc_start_timestamp,
                skip_content_files=skip_content_files,
            )
            for url_path in chunks(
                ocw_courses, chunk_size=settings.OCW_ITERATOR_CHUNK_SIZE
            )
        ]
    )
    return self.replace(ocw_tasks)


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_youtube_playlist_data(
    channel_id, playlist_data, offered_by_code, *, create_videos
):
    """
    Load a single youtube playlist and its videos

    Args:
        channel_id (str): youtube's id for the playlist's channel
        playlist_data (dict): the raw playlist data from the youtube api
        offered_by_code (str): the offered_by code for the playlist
        create_videos (bool): whether to create videos from this playlist
            or match to existing videos without creating new ones
    """
    # get_youtube_data checked before queueing this, but the task can run after
    # the ownership row changes (a long fan-out, a redelivered message)
    if not warehouse_media.may_write_youtube():
        return

    video_channel = VideoChannel.objects.filter(channel_id=channel_id).first()
    if video_channel is None:
        # the channel task upserts the channel before fanning out, so this only
        # happens if the channel was deleted mid-run
        log.error("No VideoChannel for channel_id=%s", channel_id)
        return

    youtube_client = youtube.get_youtube_client()
    playlist_id = playlist_data["id"]
    loaders.load_playlist(
        video_channel,
        youtube.transform_playlist(
            playlist_data,
            youtube.extract_playlist_items(youtube_client, playlist_id),
            offered_by_code,
            create_videos=create_videos,
        ),
    )


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_youtube_channel_data(channel_config):
    """
    Load a single youtube channel and fan its playlists out into their own tasks.

    The channel row is upserted before the playlist tasks are queued so they
    can find it, and the channel's full playlist listing is resolved before
    anything is unpublished, so a failed extraction can't unpublish a live
    playlist.

    Args:
        channel_config (dict): the channel's configuration
    """
    if not warehouse_media.may_write_youtube():
        return

    channel_id = channel_config["channel_id"]
    youtube_client = youtube.get_youtube_client()

    channel_data = youtube.extract_channel(youtube_client, channel_id)
    if channel_data is None:
        log.warning("No youtube data for channel_id=%s", channel_id)
        return

    create_videos = channel_config.get("create_videos", True)
    playlists = list(
        youtube.extract_playlist_metadata(
            youtube_client,
            channel_config.get("playlists", []),
            channel_id,
            create_videos_channel_setting=create_videos,
        )
    )

    video_channel = loaders.upsert_video_channel(
        youtube.transform_channel(channel_data)
    )
    loaders.unpublish_removed_playlists(
        video_channel, [playlist_data["id"] for playlist_data, _ in playlists]
    )

    log.info(
        "Queueing %d playlists for youtube channel_id=%s", len(playlists), channel_id
    )
    for playlist_data, playlist_create_videos in playlists:
        get_youtube_playlist_data.delay(
            channel_id,
            playlist_data,
            channel_config.get("offered_by", None),
            create_videos=playlist_create_videos,
        )


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_youtube_data(*, channel_ids=None):
    """
    Fan the YouTube ETL out into one task per channel, each of which fans out
    into one task per playlist.

    Nothing waits on the fan-out: no worker holds more than a single playlist's
    worth of work, so a culled pod costs only the playlist it was loading and
    the redelivered message picks it back up.

    Args:
        channel_ids (list of str or None):
            if a list the extraction is limited to those channels

    Returns:
        int: the number of channels queued
    """
    if not warehouse_media.may_write_youtube():
        return 0

    missing = [
        setting
        for setting in ("YOUTUBE_CONFIG_URL", "YOUTUBE_DEVELOPER_KEY")
        if not getattr(settings, setting)
    ]
    if missing:
        log.error("Missing required settings: %s", ", ".join(missing))
        return 0

    channel_configs = youtube.get_youtube_channel_configs(channel_ids=channel_ids)
    if not channel_configs:
        # an empty config would unpublish every channel below, so treat it as a
        # failure rather than as "youtube offers nothing"
        log.error("No youtube channel configs found")
        return 0

    if not channel_ids:
        # only a full run knows the complete set of configured channels; a run
        # filtered to specific channels must not unpublish the rest
        loaders.unpublish_removed_youtube_channels(
            [channel_config["channel_id"] for channel_config in channel_configs]
        )

    log.info("Queueing %d youtube channels", len(channel_configs))
    for channel_config in channel_configs:
        get_youtube_channel_data.delay(channel_config)

    return len(channel_configs)


@app.task
def get_youtube_transcripts(
    *, created_after=None, created_minutes=None, overwrite=False
):
    """
    Fetch transcripts for Youtube videos

    Args:
        created_after (date or None):
            if str, transcripts are pulled only for videos added after date
        created_minutes (int or None):
            if str, transcripts are pulled only from videos added >= created_minutes ago
        overwrite (bool):
            if true, transcripts are updated for videos that already have transcripts
    """
    if not may_write(ETLSource.youtube.name, TRANSCRIPT):
        return

    videos = youtube.get_youtube_videos_for_transcripts_job(
        created_after=created_after,
        created_minutes=created_minutes,
        overwrite=overwrite,
    )

    log.info("Updating transcripts for %i videos", videos.count())
    youtube.get_youtube_transcripts(videos)


@app.task(acks_late=True)
def get_ovs_transcripts(*, overwrite=False):
    """
    Fetch transcripts for OVS videos from their caption URLs.

    Args:
        overwrite (bool):
            if true, transcripts are updated for videos that already have transcripts
    """
    if not may_write(ETLSource.ovs.name, TRANSCRIPT):
        return

    videos = ovs.get_ovs_videos_for_transcripts_job(overwrite=overwrite)

    log.info("Updating OVS transcripts for %i videos", videos.count())
    ovs.get_ovs_transcripts(videos)


@app.task(acks_late=True)
def sweep_empty_ovs_playlists(*, allow_mass_unpublish=False):
    """
    Unpublish OVS playlists the webhook left published with no published video.

    Runs only while the webhook owns OVS playlists and videos, the pairs the
    OVS webhook needs before it writes either.

    Args:
        allow_mass_unpublish (bool): skip the MAX_UNPUBLISH_SHARE check

    Returns:
        list[int]: the ids of the playlists it unpublished
    """
    with writing_as(Pipeline.WEBHOOK):
        if not may_write(ETLSource.ovs.name, ovs.OVS_TYPES):
            return []
        return loaders.unpublish_empty_ovs_playlists(
            allow_mass_unpublish=allow_mass_unpublish
        )


@app.task(acks_late=True)
def get_podcast_transcripts(*, overwrite=False):
    """
    Fetch transcripts for podcast episodes from their podcast:transcript urls.

    Args:
        overwrite (bool):
            if true, transcripts are updated for episodes that already have one
    """
    if not may_write(ETLSource.podcast.name, TRANSCRIPT):
        return

    episodes = podcast.get_podcast_episodes_for_transcripts_job(overwrite=overwrite)

    log.info("Updating podcast transcripts for %i episodes", episodes.count())
    podcast.get_podcast_transcripts(episodes)


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_learning_resource_views():
    """
    Load learning resource views from the PostHog ETL, until the warehouse owns
    (posthog, view_count) and SyncViewCountsTask writes the counts.
    """
    if not warehouse_view_counts.may_write_view_counts():
        return
    pipelines.posthog_etl()


@app.task(acks_late=True)
def summarize_content_files_task(
    content_file_ids: list[int], *, overwrite: bool = False
):
    """Process a batch of content files to generate summary and flashcards.
    Args:
        - content_file_ids (list[int]): List of content file ids to process
        - overwrite (bool): Whether to overwrite existing summary and flashcards
    Returns:
        - None
    """
    from learning_resources.content_summarizer import ContentSummarizer

    summarizer = ContentSummarizer()
    return summarizer.summarize_content_files_by_ids(content_file_ids, overwrite)


@app.task(bind=True, acks_late=True)
def summarize_unprocessed_content(
    self,
    *,
    batch_size=None,
    unprocessed_content_ids: list[int],
    overwrite: bool = False,
):
    """Summarize the unprocessed content files.

    Args:
        - batch_size (int): Batch size for batch import task
        - unprocessed_content_ids (list[int]): List of resource ids to process
        - overwrite (bool): Force overwrite existing embeddings

    Returns:
        - None
    """

    if batch_size is None:
        batch_size = settings.CONTENT_FILE_SUMMARIZER_BATCH_SIZE

    summarizer_tasks = celery.group(
        [
            summarize_content_files_task.si(
                content_file_ids=content_ids, overwrite=overwrite
            )
            for content_ids in chunks(
                unprocessed_content_ids,
                chunk_size=batch_size,
            )
        ]
    )
    return self.replace(summarizer_tasks)


@app.task(acks_late=True, reject_on_worker_lost=True)
def ingest_canvas_course(archive_path, overwrite):
    # reached from sync_canvas_courses and from the content_files webhook. The
    # archive is both the course's metadata and its content files.
    if not may_write(
        ETLSource.canvas.name, [LearningResourceType.course.name, CONTENT_FILE]
    ):
        return None
    bucket = get_bucket_by_name(settings.COURSE_ARCHIVE_BUCKET_NAME)
    return sync_canvas_archive(bucket, archive_path, overwrite=overwrite)


@app.task(acks_late=True)
def ingest_edx_run_archive(
    etl_source: str,
    archive_path: str,
    *,
    run_id: str | None = None,
    overwrite: bool = False,
):
    if not may_write(etl_source, CONTENT_FILE):
        return None
    return sync_edx_archive(
        etl_source, archive_path, run_id=run_id, overwrite=overwrite
    )


def unpublish_removed_canvas_courses(
    course_folders: list[str], *, allow_mass_unpublish: bool = True
) -> int:
    """
    Unpublish and delete canvas courses that no longer have an archive in S3.

    A canvas readable id is f"{course_folder}-{course_code}", so the archive's
    S3 folder identifies its resource on its own - the same mapping the canvas
    delete webhook uses to find a resource from a canvas course id. That means
    the S3 listing already knows which courses are still offered and the sweep
    doesn't have to wait on the imports to report back.

    Args:
        course_folders (list of str): folders of every archive currently in S3
        allow_mass_unpublish (bool): False refuses a sweep that would take more
            than warehouse_guards.MAX_UNPUBLISH_SHARE of the live courses, as
            the warehouse syncs do. The S3 sweep doesn't apply it.

    Returns:
        int: the number of stale courses deleted

    Raises:
        ExtractException: the sweep would take too many live courses
    """
    if not course_folders:
        log.error("No canvas archives listed, skipping stale course cleanup")
        return 0

    current_folders = set(course_folders)
    # a course swept or orphaned earlier is neither, and is left alone
    live = LearningResource.objects.filter(
        Q(published=True) | Q(test_mode=True), etl_source=ETLSource.canvas.name
    )
    stale_ids = [
        resource_id
        for resource_id, readable_id in live.values_list("id", "readable_id")
        if readable_id.split("-", 1)[0] not in current_folders
    ]
    if not stale_ids:
        log.info("No stale canvas courses to delete")
        return 0

    if not allow_mass_unpublish:
        warehouse_guards.refuse_unpublish_share(
            "canvas courses", live.count(), len(stale_ids)
        )

    stale_courses = LearningResource.objects.filter(id__in=stale_ids)
    stale_courses.update(test_mode=False, published=False)

    for resource in stale_courses:
        resource_unpublished_actions(resource)
    log.info("Unpublished %d stale canvas courses", len(stale_ids))
    return len(stale_ids)


@app.task(acks_late=True, reject_on_worker_lost=True)
def sync_canvas_courses(canvas_course_ids=None, overwrite=False):  # noqa: FBT002
    """
    Sync all canvas courses from the S3 bucket, queuing an ingestion task per course.

    Each course is ingested by its own independent task; nothing waits on them,
    so this returns as soon as the archives are queued.

    Args:
        canvas_course_ids (list or None): If set, sync only these canvas course
            ids. If None, sync every course and unpublish stale ones.
        overwrite (bool): Whether to overwrite existing content files

    Returns:
        int or None: the number of courses queued, or None if no archives were found
    """
    # every archive it queues is ingested by ingest_canvas_course, which needs
    # both pairs, so with either one moved there is nothing to queue
    if not may_write(
        ETLSource.canvas.name, [LearningResourceType.course.name, CONTENT_FILE]
    ):
        return None

    bucket = get_bucket_by_name(settings.COURSE_ARCHIVE_BUCKET_NAME)
    s3_prefix = get_s3_prefix_for_source(ETLSource.canvas.name)
    exports = bucket.objects.filter(Prefix=s3_prefix)
    log.info("syncing all canvas courses")
    latest_archives = {}

    for archive in exports:
        key = archive.key
        course_folder = canvas_course_folder(key)
        log.info("processing course folder %s", course_folder)

        if (
            key.endswith("imscc")
            and (not canvas_course_ids or course_folder in canvas_course_ids)
            and (
                (course_folder not in latest_archives)
                or max(
                    archive.last_modified, latest_archives[course_folder].last_modified
                )
                == archive.last_modified
            )
        ):
            latest_archives[course_folder] = archive

    if not latest_archives:
        # an empty listing would sweep every canvas course away, so treat it as
        # a failed run rather than as "canvas offers nothing"
        log.error("No canvas archives found under %s", s3_prefix)
        return None

    if not canvas_course_ids:
        # only a full run lists every archive; a run filtered to specific
        # courses must not unpublish the rest. Sweeping before the fan-out
        # means a culled import can't hold up (or lose) the cleanup.
        unpublish_removed_canvas_courses(list(latest_archives.keys()))

    log.info("Queueing %d canvas course archives", len(latest_archives))
    for archive in latest_archives.values():
        ingest_canvas_course.delay(archive.key, overwrite)
    return len(latest_archives)


@app.task(bind=True)
def scrape_marketing_pages(self):
    """
    Scrape marketing pages for programs and courses and store them as content
    files. Child courses are scraped before their parent programs so a program's
    children section is built from child marketing pages that already exist.
    Programs whose stored page is missing its children section (and whose
    children content is now available) are re-scraped to heal them.
    """
    log.info("Running scrape_marketing_pages task")
    resource_types = dict(
        LearningResource.objects.filter(
            published=True, resource_type__in=["course", "program"]
        ).values_list("id", "resource_type")
    )
    # Unpublished pages don't count as existing, so a resource whose page was
    # unpublished along with it gets re-scraped (and republished) if the
    # resource comes back.
    existing_page_resource_ids = set(
        ContentFile.objects.filter(
            file_type=MARKETING_PAGE_FILE_TYPE, published=True
        ).values_list("learning_resource_id", flat=True)
    )

    missing_ids = set(resource_types) - existing_page_resource_ids
    missing_course_ids = sorted(
        rid for rid in missing_ids if resource_types[rid] == "course"
    )
    program_ids_with_pages = {
        rid
        for rid in existing_page_resource_ids
        if resource_types.get(rid) == "program"
    }
    program_ids = {rid for rid in missing_ids if resource_types[rid] == "program"}
    program_ids |= programs_needing_children_heal(program_ids_with_pages)

    course_tasks = [
        marketing_page_for_resources.si(ids)
        for ids in chunks(missing_course_ids, chunk_size=settings.QDRANT_CHUNK_SIZE)
    ]
    program_tasks = [
        marketing_page_for_resources.si(ids)
        for ids in chunks(sorted(program_ids), chunk_size=settings.QDRANT_CHUNK_SIZE)
    ]

    if course_tasks and program_tasks:
        scrape_tasks = celery.chain(
            celery.group(course_tasks), celery.group(program_tasks)
        )
    elif course_tasks:
        scrape_tasks = celery.group(course_tasks)
    elif program_tasks:
        scrape_tasks = celery.group(program_tasks)
    else:
        return None
    return self.replace(scrape_tasks)


@app.task(
    acks_late=True,
    reject_on_worker_lost=True,
    autoretry_for=(RetryError,),
    retry_backoff=True,
    rate_limit=settings.CELERY_RATE_LIMIT,
)
def marketing_page_for_resources(resource_ids):
    from learning_resources_search.tasks import upsert_content_file
    from vector_search.tasks import generate_embeddings

    content_file_ids = []
    resources = list(LearningResource.objects.filter(id__in=resource_ids))
    program_resources = [
        resource
        for resource in resources
        if resource.resource_type == LearningResourceType.program.name
    ]
    program_children_content = (
        build_program_children_content_bulk(program_resources)
        if program_resources
        else {}
    )

    for learning_resource in resources:
        marketing_page_url = learning_resource.url
        try:
            scraper = scraper_for_site(marketing_page_url)
            page_content = scraper.scrape()
        except Exception:
            # Isolate per-resource failures so one bad page can't fail the whole
            # chunk. When these tasks are chained (course group -> program group),
            # a failed task poisons the chord header and the program group never
            # runs, so keep this batch succeeding for pages that do scrape.
            log.exception(
                "Failed to scrape marketing page for resource %s (%s)",
                learning_resource.id,
                marketing_page_url,
            )
            continue
        if page_content:
            content_file, _ = ContentFile.objects.update_or_create(
                learning_resource=learning_resource,
                file_type=MARKETING_PAGE_FILE_TYPE,
                defaults={
                    "file_extension": ".md",
                    "key": marketing_page_url,
                    "url": marketing_page_url,
                },
            )
            content = strip_markdown_images(html_to_markdown(page_content))
            if learning_resource.resource_type == LearningResourceType.program.name:
                children_content = program_children_content.get(
                    learning_resource.id, ""
                )
                if children_content:
                    content += children_content
            content_file.content = content
            content_file.published = learning_resource.published
            content_file.save()
            content_file_ids.append(content_file.id)
            if content_file.published:
                upsert_content_file.delay(content_file.id)
    if content_file_ids:
        generate_embeddings.delay(content_file_ids, CONTENT_FILE_TYPE, overwrite=True)


def cleanup_content_file_etl_sources() -> list[str]:
    """
    Return the sources whose unpublished content files cleanup reaps.

    Canvas only while the warehouse owns both its pairs. The legacy
    run_for_canvas_archive reloads a run whose files are all unpublished, so
    reaping them under the legacy ETL would leave that run empty until its
    archive changes.
    """
    canvas = ETLSource.canvas.name
    if all(
        get_owner(canvas, resource_type) == Pipeline.WAREHOUSE
        for resource_type in warehouse_content_files.WRITES[canvas]
    ):
        return [*RESOURCE_FILE_ETL_SOURCES, canvas]
    return RESOURCE_FILE_ETL_SOURCES


@app.task(
    autoretry_for=(RetryError,),
    retry_backoff=True,
    rate_limit=settings.CELERY_SEARCH_RATE_LIMIT,
)
def cleanup_deleted_content_files():
    """
    Physically delete ContentFile records that have been soft-deleted
    (published=False) for longer than settings.CONTENT_FILE_RETENTION_DAYS.

    Scoped to ETL sources whose contentfiles are managed by the soft-delete
    flow (cleanup_content_file_etl_sources) so that contentfiles owned by other
    sources are not affected.
    """
    from learning_resources_search.tasks import wrap_retry_exception

    etl_sources = cleanup_content_file_etl_sources()
    try:
        with wrap_retry_exception(*CLEANUP_RETRY_EXCEPTIONS):
            cutoff = now_in_utc() - datetime_module.timedelta(
                days=settings.CONTENT_FILE_RETENTION_DAYS
            )
            chunk_size = settings.CONTENT_FILE_CLEANUP_CHUNK_SIZE
            content_file_label = ContentFile._meta.label  # noqa: SLF001
            total_deleted = 0
            found_candidates = False
            last_id = 0
            while True:
                chunk = list(
                    ContentFile.objects.filter(
                        published=False,
                        updated_on__lt=cutoff,
                        run__learning_resource__etl_source__in=etl_sources,
                        id__gt=last_id,
                    )
                    .order_by("id")
                    .values_list("id", flat=True)[:chunk_size]
                )

                if not chunk:
                    if not found_candidates:
                        log.info(
                            "cleanup_deleted_content_files: "
                            "no eligible content files found"
                        )
                    return total_deleted

                found_candidates = True
                last_id = chunk[-1]
                _, per_model = ContentFile.objects.filter(
                    id__in=chunk,
                    published=False,
                    updated_on__lt=cutoff,
                    run__learning_resource__etl_source__in=etl_sources,
                ).delete()
                total_deleted += per_model.get(content_file_label, 0)
    except (RetryError, Ignore):
        raise
    except:  # noqa: E722
        error = "cleanup_deleted_content_files threw an error"
        log.exception(error)
        return error


@app.task(acks_late=True, reject_on_worker_lost=True)
def sync_website_content_learning_resource(content_id: int) -> None:
    """
    Mirror a published article into a LearningResource.

    Articles only: news has the news feed instead. Re-checked here rather than
    trusting the caller, so a direct call -- a backfill, say -- cannot mirror
    something the plugin would have skipped.

    Args:
        content_id (int): id of the content item that was published or updated
    """
    from website_content.constants import WebsiteContentType
    from website_content.models import WebsiteContent

    content = WebsiteContent.objects.filter(id=content_id).first()
    if (
        content is None
        # Unpublished or deleted between the hook firing and this running.
        or not content.is_published
        or content.content_type != WebsiteContentType.article.name
    ):
        log.info("Skipping learning resource sync for website content %s", content_id)
        return
    sync_website_content_to_learning_resource(content)

    # The check above is a read, and the row can change under it: unpublishing
    # runs in the request, so it can land between that read and this write and
    # then have nothing queued behind it to notice -- leaving a published,
    # indexed resource for content that is no longer public. Whoever writes
    # last reconciles, so re-read the row and undo if it has moved on.
    if not WebsiteContent.objects.filter(id=content_id, is_published=True).exists():
        log.info(
            "WebsiteContent %s was unpublished while syncing, undoing the sync",
            content_id,
        )
        try:
            unpublish_website_content_learning_resource(content_id)
        except Exception:
            # Any failure, not just a database one: the undo runs the search
            # and vector hooks inline, which fail in other ways -- a broker
            # that cannot be reached escapes `try_with_retry_as_task`, whose
            # own fallback is an unguarded `.delay()`.
            #
            # This task does not retry, so raising would leave the resource
            # unpublished in the database and still in the index with nothing
            # behind it. Hand the undo to the task that does retry; its own
            # republish guard makes a late run safe.
            log.exception(
                "Undoing the sync failed for content %s, queueing the removal",
                content_id,
            )
            try:
                unpublish_website_content_learning_resource_task.delay(content_id)
            except Exception:
                # Queueing needs the broker, which is exactly what may have
                # sent us here. Nothing further to try: the row is already
                # unpublished and the indexes are left to the next reindex.
                log.exception("Could not queue the removal for content %s", content_id)


@app.task(
    acks_late=True,
    reject_on_worker_lost=True,
    # Retried, unlike the sync side: this task is where the inline removal
    # hands off when it fails, and the callers that do so describe it as the
    # one carrying the retries. Without a policy a transient database or
    # search error failed it once and left the resource indexed.
    autoretry_for=(Exception,),
    retry_kwargs={"max_retries": 3, "countdown": 5},
)
def unpublish_website_content_learning_resource_task(content_id: int) -> None:
    """
    Take an unpublished WebsiteContent item's LearningResource out of search.

    Takes an id rather than the instance because the content may since have
    been deleted -- the resource still has to come out of the index.

    Args:
        content_id (int): id of the content item that was unpublished
    """
    from website_content.models import WebsiteContent

    # Queued work can run late. If the item was republished in the meantime, a
    # stale removal would unpublish the resource the republish just restored,
    # so bail out -- the mirror of the sync task only acting on a published
    # row. `objects` hides soft-deleted rows, so a row that is gone or
    # soft-deleted still falls through and gets cleaned up.
    if WebsiteContent.objects.filter(id=content_id, is_published=True).exists():
        log.info(
            "WebsiteContent %s is published again, skipping learning resource removal",
            content_id,
        )
        return

    unpublish_website_content_learning_resource(content_id)


def credential_metadata_resources(resource_type: str, *, overwrite: bool = False):
    """
    Resources of one type the credential metadata sweep should generate for.

    Args:
        resource_type (str): the LearningResourceType to select
        overwrite (bool): include resources that already have metadata

    Returns:
        QuerySet: the matching resources, empty when no configuration is
            active for this type
    """
    active_fields = active_credential_metadata_fields(resource_type)
    if not active_fields:
        log.warning(
            "No active %s CredentialMetadataConfiguration; nothing to generate",
            resource_type,
        )
        return LearningResource.objects.none()

    resources = LearningResource.objects.filter(
        Q(published=True) | Q(test_mode=True)
    ).filter(
        resource_type=resource_type,
        etl_source=ETLSource.mitxonline.name,
        platform=PlatformType.mitxonline.name,
    )
    if not overwrite:
        resources = resources.filter(
            incomplete_credential_metadata_query(active_fields)
        )
    return resources


def credential_metadata_resource_ids(
    *,
    overwrite: bool = False,
    resource_types: list[str] | None = None,
    resource_ids: list[int] | None = None,
):
    """
    Return the ids of the resources the sweep should generate for, newest first.

    Args:
        overwrite (bool): include resources that already have metadata
        resource_types (list of str): the types to select, defaulting to
            every type in CREDENTIAL_METADATA_RESOURCE_TYPES. Narrowing lets
            one type be swept without the other -- a first program run, say,
            without paying to recheck the whole course catalogue.
        resource_ids (list of int): select only these resources, defaulting
            to every resource. The sweep's other filters still apply, so an
            id that isn't eligible, or already has complete metadata without
            `overwrite`, is left out.

    Returns:
        list of int: the matching resource ids across the selected types,
            newest first. A list rather than a QuerySet: the types are
            selected by separate queries, and ids are all the caller needs.
    """
    ids = []
    for resource_type in resource_types or CREDENTIAL_METADATA_RESOURCE_TYPES:
        resources = credential_metadata_resources(resource_type, overwrite=overwrite)
        if resource_ids is not None:
            resources = resources.filter(id__in=resource_ids)
        ids.extend(resources.values_list("id", flat=True))
    # Sorted across the types rather than per query, so the newest resources
    # are generated for first whichever type they are.
    return sorted(ids, reverse=True)


@app.task(acks_late=True, reject_on_worker_lost=True)
def generate_credential_metadata_for_resource(
    resource_id: int, *, overwrite: bool = False
) -> bool:
    """
    Generate and store credential metadata for one resource.

    Only the fields the resource is actually missing are generated, unless
    `overwrite` asks for the row to be regenerated whole.

    Args:
        resource_id (int): the resource to generate for
        overwrite (bool): regenerate even if the resource already has
            complete metadata

    Returns:
        bool: whether anything was stored
    """

    from learning_resources.credentials import generate_and_save_credential_metadata

    # The type decides both which queryset re-checks eligibility and which
    # prompts generation uses, and the task is handed an id, so read it back
    # before anything else.
    resource_type = (
        LearningResource.objects.filter(id=resource_id)
        .values_list("resource_type", flat=True)
        .first()
    )
    resource = (
        credential_metadata_resources(resource_type, overwrite=overwrite)
        .filter(id=resource_id)
        .first()
        if resource_type in CREDENTIAL_METADATA_RESOURCE_TYPES
        else None
    )
    if not resource:
        log.info(
            "Skipping credential metadata for resource %s:"
            " it no longer needs generating",
            resource_id,
        )
        return False

    fields = (
        None
        if overwrite
        else missing_credential_metadata_fields(
            resource, active_credential_metadata_fields(resource.resource_type)
        )
    )
    metadata = run_on_worker_loop(
        generate_and_save_credential_metadata(resource, fields=fields)
    )
    if metadata.errors:
        log.warning(
            "Credential metadata for %s is missing %s",
            resource.readable_id,
            ", ".join(sorted(metadata.errors)),
        )
    return bool(metadata.fields)


@app.task
def generate_all_credential_metadata(
    *,
    overwrite=False,
    resource_types: list[str] | None = None,
    resource_ids: list[int] | None = None,
) -> int:
    """
    Queue credential metadata generation for MITx Online resources.

    Covers every type in CREDENTIAL_METADATA_RESOURCE_TYPES -- courses and
    programs today. One task per resource whatever its type: the leaf reads
    the type back off the resource and generates from that type's own
    prompts, so nothing here has to fan out per type.

    Args:
        overwrite (bool): regenerate resources that already have metadata
        resource_types (list of str): the types to sweep, defaulting to all
            of them
        resource_ids (list of int): sweep only these resources, defaulting
            to all of them -- see credential_metadata_resource_ids

    Returns:
        int: how many resources were queued. Zero is the normal case for the
            daily non-overwriting sweep once the catalogue has been filled.
    """
    generation_tasks = [
        generate_credential_metadata_for_resource.si(resource_id, overwrite=overwrite)
        for resource_id in credential_metadata_resource_ids(
            overwrite=overwrite,
            resource_types=resource_types,
            resource_ids=resource_ids,
        )
    ]
    if not generation_tasks:
        log.info("No resources need credential metadata generation")
        return 0
    celery.group(generation_tasks).apply_async()
    log.info(
        "Queued credential metadata generation for %d resource(s)",
        len(generation_tasks),
    )
    return len(generation_tasks)


def unit_claims_resource_ids() -> list[int]:
    """
    Return the published courses that have units on any run.

    The task resolves each course's best run, which isn't queryable, and skips
    a course whose best run has no units.
    """
    return list(
        LearningResource.objects.filter(
            published=True,
            resource_type=LearningResourceType.course.name,
            runs__units__isnull=False,
        )
        .distinct()
        .values_list("id", flat=True)
    )


@app.task(acks_late=True)
def generate_claims_for_resource(
    resource_id: int, *, overwrite: bool = False
) -> dict | None:
    """
    Generate resource profile claims for a course's best run: step 1 for its
    context unit, then each of its units and bins, and step 2 for the run.

    The context and the units don't depend on each other, so one that fails is
    logged and skipped without costing the rest; running again retries only
    what failed, since stored extractions are reused. The run's claims are
    generated only when none failed: claims missing a unit would misjudge
    which knowledge the course teaches before it is needed.

    When nothing failed, the extractions the best run uses are then the
    resource's only published ones: see publish_claim_extractions. Step 3 then
    loads them into the best run's resource profile, which is rebuilt only when
    it is out of date, and the resource's other profiles are deleted.
    When something failed, what is published is left as it is, so the resource
    keeps its last complete claims and profile, rather than none or claims
    missing a unit, until a sweep succeeds.

    Args:
        resource_id (int): the LearningResource id
        overwrite (bool): regenerate claims that are already stored

    Returns:
        dict | None: counts of context, unit and run extractions that were
            extracted, skipped (no text, a context unit over the input budget,
            a unit that would need more than max_parts parts, or for the run,
            a failed unit) and failed (no valid response, or a split unit's
            merge call over the merge's input budget), and whether the
            profile was built, unchanged or failed; or None when the best run
            has no units
    """
    # deferred: the claim modules import the AI libraries, kept out of boot
    from learning_resources.profiles.context_claims import generate_context_claims
    from learning_resources.profiles.run_claims import generate_run_claims
    from learning_resources.profiles.unit_claims import generate_unit_claims

    resource = LearningResource.objects.get(id=resource_id)
    run = resource.best_run
    if not run or not run.units.exists():
        log.info("No units to generate claims for in %s", resource.readable_id)
        publish_claim_extractions(resource, [])
        _publish_profile_for_sweep(resource, None, Counter())
        return None

    stats = Counter()
    # ids of the best run's extractions
    current_ids = []

    def _extract(kind, external_id, generate):
        """Return the extraction, or None, and whether the call failed"""
        try:
            extraction = generate()
        except Exception:
            log.exception(
                "Claim extraction failed for %s %s of run %s",
                kind,
                external_id,
                run.run_id,
            )
            stats[f"{kind}_failed"] += 1
            return None, True
        if extraction:
            current_ids.append(extraction.id)
        stats[f"{kind}_extracted" if extraction else f"{kind}_skipped"] += 1
        return extraction, False

    context, any_failed = None, False
    if run.units.filter(kind=Unit.Kind.CONTEXT).exists():
        context, any_failed = _extract(
            Unit.Kind.CONTEXT,
            "context",
            lambda: generate_context_claims(run, overwrite=overwrite),
        )
    units = run.units.exclude(kind=Unit.Kind.CONTEXT).order_by(
        F("position").asc(nulls_last=True), "external_id"
    )
    unit_extractions = []
    for unit in units:
        extraction, failed = _extract(
            Unit.Kind.UNIT,
            unit.external_id,
            lambda unit=unit: generate_unit_claims(unit, overwrite=overwrite),
        )
        any_failed = any_failed or failed
        unit_extractions.append((unit, extraction))
    if any_failed:
        log.info(
            "Not generating run claims for %s: a unit or the context failed",
            run.run_id,
        )
        stats["run_skipped"] += 1
    else:
        run_extraction, any_failed = _extract(
            "run",
            run.run_id,
            lambda: generate_run_claims(
                run, context, unit_extractions, overwrite=overwrite
            ),
        )
    if any_failed:
        log.info(
            "Not publishing claims for %s: an extraction failed, so its last"
            " published claims and profile are kept",
            resource.readable_id,
        )
    else:
        publish_claim_extractions(resource, current_ids)
        _publish_profile_for_sweep(resource, run_extraction, stats)
    log.info("Generated claims for %s: %s", resource.readable_id, dict(stats))
    return dict(stats)


def _publish_profile_for_sweep(
    resource: LearningResource, run_extraction: ClaimExtraction | None, stats: Counter
) -> None:
    """
    Load the best run's published claims into its resource profile: step 3.

    A profile that fails to build is logged and counted, and the resource keeps
    its last profile.
    """
    # deferred, like the claim modules
    from learning_resources.profiles.run_profile import publish_resource_profile

    try:
        built = publish_resource_profile(resource, run_extraction)
    except Exception:
        log.exception("Building the profile of %s failed", resource.readable_id)
        stats["profile_failed"] += 1
        return
    if built is not None:
        stats["profile_built" if built else "profile_unchanged"] += 1


def publish_claim_extractions(
    resource: LearningResource, current_ids: list[int]
) -> None:
    """
    Publish a course's current claim extractions and unpublish the rest.

    The rest are those of runs that aren't the best run, and of best-run
    units, or the best run itself, that were skipped this time. Rows whose
    unit or run was deleted, which no course sweeps, are unpublished too.
    It isn't called when an extraction failed: see
    generate_claims_for_resource.

    Args:
        resource (LearningResource): the course
        current_ids (list of int): ids of the best run's extractions
    """
    extractions = ClaimExtraction.objects.filter(
        Q(unit__run__learning_resource=resource) | Q(run__learning_resource=resource)
    )
    with transaction.atomic():
        extractions.filter(id__in=current_ids, published=False).update(published=True)
        extractions.filter(published=True).exclude(id__in=current_ids).update(
            published=False
        )
        ClaimExtraction.objects.filter(
            published=True, unit__isnull=True, run__isnull=True
        ).update(published=False)


@app.task(acks_late=True)
def generate_all_claims(resource_ids: list[int], *, overwrite: bool = False) -> int:
    """
    Queue resource profile claim generation for each resource.

    Step 1 (context and unit claims), step 2 (run claims) and step 3 (the
    resource profile) all run.

    Args:
        resource_ids (list of int): the LearningResource ids
        overwrite (bool): regenerate claims that are already stored

    Returns:
        int: how many courses were queued
    """
    celery.group(
        [
            generate_claims_for_resource.si(resource_id, overwrite=overwrite)
            for resource_id in resource_ids
        ]
    ).apply_async()
    return len(resource_ids)


@app.task(acks_late=True)
def rebuild_resource_profile(resource_id: int) -> bool | None:
    """
    Rebuild a resource's profile from its published run extraction: step 3
    only.

    No claims are generated, so it makes no model calls. It rebuilds even when
    the profile is current, to apply a change to the code that builds
    profiles, which the freshness check doesn't see. Like a sweep, it deletes
    the profiles of the resource's other runs.

    When the best run changed since the resource's last successful sweep, its
    published run extraction is another run's, so nothing is rebuilt and the
    next sweep replaces the profile.

    Args:
        resource_id (int): the LearningResource id

    Returns:
        bool | None: True when the profile was rebuilt, or None when the
            resource has no published run extraction for its best run

    Raises:
        ProfileBuildError: when the extraction refers to units or extractions
            that are gone, or to extractions that are no longer published
    """
    # deferred, like the claim modules
    from learning_resources.profiles.run_profile import publish_resource_profile

    resource = LearningResource.objects.get(id=resource_id)
    # publish_claim_extractions publishes at most one run extraction: the
    # best run's, as of the resource's last successful sweep
    extraction = ClaimExtraction.objects.filter(
        run__learning_resource=resource,
        level=ClaimExtraction.Level.RUN,
        published=True,
    ).first()
    if extraction is None:
        log.info(
            "No published run claims to rebuild a profile from for %s",
            resource.readable_id,
        )
        return None
    best_run = resource.best_run
    if best_run is None or extraction.run_id != best_run.id:
        log.info(
            "Not rebuilding the profile of %s: its published run claims are for"
            " run %s, not its best run %s; a claims sweep replaces them",
            resource.readable_id,
            extraction.run_id,
            best_run.id if best_run else None,
        )
        return None
    return publish_resource_profile(resource, extraction, force=True)


@app.task(acks_late=True)
def rebuild_resource_profiles(resource_ids: list[int]) -> int:
    """
    Queue a profile rebuild for each resource, without generating claims.

    Args:
        resource_ids (list of int): the LearningResource ids

    Returns:
        int: how many resources were queued
    """
    celery.group(
        [rebuild_resource_profile.si(resource_id) for resource_id in resource_ids]
    ).apply_async()
    return len(resource_ids)


# Names the SyncYouTubeTask run whose playlist loads are current. Kept where
# the warehouse watermarks are, so it outlives a cache flush.
YOUTUBE_SYNC_GENERATION_KEY = "warehouse_etl:youtube_sync_generation"


@app.task(acks_late=True, reject_on_worker_lost=True)
def load_warehouse_youtube_playlist(channel_id, playlist_data, generation):
    """
    Load a single youtube playlist and its videos, as read from the warehouse

    Args:
        channel_id (str): youtube's id for the playlist's channel
        playlist_data (dict): the playlist as load_playlist takes it
        generation (str): the generation of the SyncYouTubeTask run that
            queued this
    """
    with writing_as(Pipeline.WAREHOUSE):
        # ownership can change between the sync that queued this and now
        if not warehouse_media.may_write_youtube():
            return
        # A later sync may have unpublished this playlist, and loading it from
        # the earlier read would publish it again. That sync queued every
        # playlist it kept, so nothing is lost by dropping this one.
        if caches[WAREHOUSE_STATE_CACHE].get(YOUTUBE_SYNC_GENERATION_KEY) != generation:
            log.warning(
                "Skipping youtube playlist %s: queued by a superseded sync",
                playlist_data["playlist_id"],
            )
            return
        video_channel = VideoChannel.objects.filter(channel_id=channel_id).first()
        if video_channel is None:
            log.error("No VideoChannel for channel_id=%s", channel_id)
            return
        loaders.load_playlist(video_channel, playlist_data)


class SyncYouTubeTask(BaseWarehouseETLTask):
    """
    Warehouse-pull sync of the youtube channels, playlists and videos, replacing
    get_youtube_data once ETLSourceOwnership names the warehouse for
    youtube video_playlist and video.

    Like get_youtube_data, it fans out into one task per playlist, so a culled
    worker costs one playlist and not the run. A shadow run queues nothing and
    writes nothing: it hands the playlists to shadow.observe_youtube.

    Always a full sync, whatever ``since`` is: a playlist is loaded together
    with all of its videos, and the views carry no per-playlist change time.

    A run that would unpublish more than warehouse_guards.MAX_UNPUBLISH_SHARE of
    the published playlists or videos fails before writing. Queue it with
    ``allow_mass_unpublish=True`` when the removal is real.
    """

    name = "learning_resources.tasks.SyncYouTubeTask"
    table_name = "integrations__learn__youtube_playlists"
    writes = (ETLSource.youtube.name, warehouse_media.YOUTUBE_TYPES)

    def fetch_and_upsert(
        self,
        conn,
        *,
        since=None,  # noqa: ARG002
        allow_mass_unpublish: bool = False,
    ) -> int:
        """Read the four youtube views and queue a load of each playlist."""
        channels, playlists, playlist_videos, videos = (
            list(iter_rows(conn, self.qualified_name(table)))
            for table in (
                "integrations__learn__youtube_channels",
                self.table_name,
                "integrations__learn__youtube_playlist_videos",
                "integrations__learn__youtube_videos",
            )
        )
        playlists_by_channel = warehouse_media.prepare_youtube_sync(
            channels,
            playlists,
            playlist_videos,
            videos,
            allow_mass_unpublish=allow_mass_unpublish,
        )
        if playlists_by_channel is None:
            return 0
        if is_shadow_run():
            # the channel sync and the playlist tasks write, so a shadow
            # compares what they would load instead
            to_load = warehouse_media.playlists_to_load(channels, playlists_by_channel)
            shadow.observe_youtube(to_load)
            return len(to_load)
        # Set once the checks have passed, so a refused run leaves an earlier
        # run's queued loads current, and before this run unpublishes
        # anything, so those loads cannot republish what this one removes.
        generation = uuid.uuid4().hex
        caches[WAREHOUSE_STATE_CACHE].set(
            YOUTUBE_SYNC_GENERATION_KEY, generation, timeout=None
        )
        to_load = warehouse_media.sync_youtube_channels(channels, playlists_by_channel)
        log.info("Queueing %d youtube playlists from the warehouse", len(to_load))
        for channel_id, playlist_data in to_load:
            load_warehouse_youtube_playlist.delay(channel_id, playlist_data, generation)
        return len(to_load)


SyncYouTubeTask = app.register_task(SyncYouTubeTask())


class SyncPodcastsTask(BaseWarehouseETLTask):
    """
    Warehouse-pull sync of the podcasts and their episodes, replacing
    get_podcast_data once ETLSourceOwnership names the warehouse for podcast
    podcast and podcast_episode.

    Always a full sync, whatever ``since`` is: load_podcasts unpublishes the
    episodes a podcast no longer lists, so it needs all of them.

    A run that would unpublish more than warehouse_guards.MAX_UNPUBLISH_SHARE of
    the published podcasts or episodes fails before writing. Queue it with
    ``allow_mass_unpublish=True`` when the removal is real.
    """

    name = "learning_resources.tasks.SyncPodcastsTask"
    table_name = "integrations__learn__podcasts"
    writes = (ETLSource.podcast.name, warehouse_media.PODCAST_TYPES)

    def fetch_and_upsert(
        self,
        conn,
        *,
        since=None,  # noqa: ARG002
        allow_mass_unpublish: bool = False,
    ) -> int:
        """Read the two podcast views and load them."""
        return warehouse_media.sync_podcasts(
            list(iter_rows(conn, self.view_name)),
            list(
                iter_rows(
                    conn, self.qualified_name("integrations__learn__podcast_episodes")
                )
            ),
            allow_mass_unpublish=allow_mass_unpublish,
        )


SyncPodcastsTask = app.register_task(SyncPodcastsTask())


class SyncXproCoursesTask(BaseWarehouseETLTask):
    """
    Warehouse-pull sync of the xPRO courses and their runs, replacing
    get_xpro_data's course half once ETLSourceOwnership names the warehouse for
    xpro course.

    Always a full sync, whatever ``since`` is: a course is loaded with all of
    its runs, and the runs view lists only the runs that are open now.

    A run that would unpublish more than warehouse_guards.MAX_UNPUBLISH_SHARE of
    the published courses fails before writing. Queue it with
    ``allow_mass_unpublish=True`` when the removal is real.
    """

    name = "learning_resources.tasks.SyncXproCoursesTask"
    table_name = "integrations__learn__xpro_courses"
    writes = (ETLSource.xpro.name, [LearningResourceType.course.name])

    def fetch_and_upsert(
        self,
        conn,
        *,
        since=None,  # noqa: ARG002
        allow_mass_unpublish: bool = False,
    ) -> int:
        """Read the xPRO course and run views and load them."""
        return warehouse_xpro.sync_courses(
            list(iter_rows(conn, self.view_name)),
            list(
                iter_rows(conn, self.qualified_name("integrations__learn__xpro_runs"))
            ),
            allow_mass_unpublish=allow_mass_unpublish,
        )


SyncXproCoursesTask = app.register_task(SyncXproCoursesTask())


class SyncXproProgramsTask(BaseWarehouseETLTask):
    """
    Warehouse-pull sync of the xPRO programs, replacing get_xpro_data's program
    half once ETLSourceOwnership names the warehouse for xpro program.

    A program's courses are looked up among the xPRO courses MIT Learn has,
    not loaded, so run SyncXproCoursesTask first. Always a full sync, whatever
    ``since`` is.

    A run that would unpublish more than warehouse_guards.MAX_UNPUBLISH_SHARE of
    the published programs fails before writing. Queue it with
    ``allow_mass_unpublish=True`` when the removal is real.
    """

    name = "learning_resources.tasks.SyncXproProgramsTask"
    table_name = "integrations__learn__xpro_programs"
    writes = (ETLSource.xpro.name, [LearningResourceType.program.name])

    def fetch_and_upsert(
        self,
        conn,
        *,
        since=None,  # noqa: ARG002
        allow_mass_unpublish: bool = False,
    ) -> int:
        """Read the xPRO program view and load the programs."""
        return warehouse_xpro.sync_programs(
            list(iter_rows(conn, self.view_name)),
            allow_mass_unpublish=allow_mass_unpublish,
        )


SyncXproProgramsTask = app.register_task(SyncXproProgramsTask())


class SyncMITxOnlineCoursesTask(BaseWarehouseETLTask):
    """
    Warehouse-pull sync of the MITx Online courses and their runs, replacing
    get_mitxonline_data's course half once ETLSourceOwnership names the
    warehouse for mitxonline course.

    Always a full sync, whatever ``since`` is: a course is loaded with all of
    its runs, and a run's published state and prices depend on when the view
    was built.

    A run that would unpublish more than warehouse_guards.MAX_UNPUBLISH_SHARE of
    the published courses fails before writing. Queue it with
    ``allow_mass_unpublish=True`` when the removal is real.
    """

    name = "learning_resources.tasks.SyncMITxOnlineCoursesTask"
    table_name = "integrations__learn__mitxonline_courses"
    writes = (ETLSource.mitxonline.name, [LearningResourceType.course.name])

    def fetch_and_upsert(
        self,
        conn,
        *,
        since=None,  # noqa: ARG002
        allow_mass_unpublish: bool = False,
    ) -> int:
        """Read the MITx Online course and run views and load them."""
        return warehouse_mitxonline.sync_courses(
            list(iter_rows(conn, self.view_name)),
            list(
                iter_rows(
                    conn, self.qualified_name("integrations__learn__mitxonline_runs")
                )
            ),
            allow_mass_unpublish=allow_mass_unpublish,
        )


SyncMITxOnlineCoursesTask = app.register_task(SyncMITxOnlineCoursesTask())


class SyncMITxOnlineProgramsTask(BaseWarehouseETLTask):
    """
    Warehouse-pull sync of the MITx Online programs, replacing
    get_mitxonline_data's program half once ETLSourceOwnership names the
    warehouse for mitxonline program.

    A program's courses are looked up among the MITx Online courses MIT Learn
    has, not loaded, so run SyncMITxOnlineCoursesTask first. Always a full
    sync, whatever ``since`` is.

    A run that would unpublish more than warehouse_guards.MAX_UNPUBLISH_SHARE of
    the published programs fails before writing. Queue it with
    ``allow_mass_unpublish=True`` when the removal is real.
    """

    name = "learning_resources.tasks.SyncMITxOnlineProgramsTask"
    table_name = "integrations__learn__mitxonline_programs"
    writes = (ETLSource.mitxonline.name, [LearningResourceType.program.name])

    def fetch_and_upsert(
        self,
        conn,
        *,
        since=None,  # noqa: ARG002
        allow_mass_unpublish: bool = False,
    ) -> int:
        """Read the MITx Online program views and load the programs."""
        return warehouse_mitxonline.sync_programs(
            *(
                list(iter_rows(conn, self.qualified_name(table)))
                for table in (
                    self.table_name,
                    "integrations__learn__mitxonline_program_children",
                    "integrations__learn__mitxonline_courses",
                )
            ),
            allow_mass_unpublish=allow_mass_unpublish,
        )


SyncMITxOnlineProgramsTask = app.register_task(SyncMITxOnlineProgramsTask())


class SyncOCWCoursesTask(BaseWarehouseETLTask):
    """
    Warehouse-pull sync of the OCW courses and their runs, replacing
    get_ocw_data and the ocw-studio webhook's course loads once
    ETLSourceOwnership names the warehouse for ocw course.

    It loads no content files. ocw_courses_etl loads a course's content files
    with the course, and stops for both once the warehouse owns ocw course.

    Always reads the whole view, whatever ``since`` is: only a full set prunes,
    and the view is a few thousand rows. A course whose row hashes as it did at
    its last load is skipped (warehouse_ocw.sync_courses). A course that fails
    to load is skipped too, and the run raises after loading the rest.

    A run that would unpublish more than warehouse_guards.MAX_UNPUBLISH_SHARE of
    the published courses fails before writing. Queue it with
    ``allow_mass_unpublish=True`` when the removal is real.
    """

    name = "learning_resources.tasks.SyncOCWCoursesTask"
    table_name = "integrations__learn__ocw_courses"
    writes = (ETLSource.ocw.name, [LearningResourceType.course.name])

    def fetch_and_upsert(
        self,
        conn,
        *,
        since=None,  # noqa: ARG002
        allow_mass_unpublish: bool = False,
    ) -> int:
        """Read the OCW course view and load the courses."""
        return warehouse_ocw.sync_courses(
            list(iter_rows(conn, self.view_name)),
            allow_mass_unpublish=allow_mass_unpublish,
        )


SyncOCWCoursesTask = app.register_task(SyncOCWCoursesTask())


def queue_warehouse_syncs(view_names):
    """
    Queue a full run of each warehouse sync that one of the named views reruns
    (see WAREHOUSE_VIEW_SYNCS): the catalog syncs, the Canvas content-file
    sync, which loads only the runs whose fingerprint changed, and the view
    counts sync.

    A source's syncs are chained in WAREHOUSE_VIEW_SYNCS order, and the sources
    run side by side. Each sync checks ownership when it runs, so this queues
    them whoever owns the source.

    Args:
        view_names (Iterable[str]): bare view names, e.g.
            "integrations__learn__ocw_courses"

    Returns:
        tuple[list[str], list[str]]: the names of the tasks queued, and the
        view names no sync reads
    """
    named = set(view_names)
    to_queue = [task for task, views in WAREHOUSE_VIEW_SYNCS if views & named]
    read = set().union(*(views for _, views in WAREHOUSE_VIEW_SYNCS))
    by_source = {}
    for task in to_queue:
        by_source.setdefault(task.writes[0], []).append(task.si())
    for signatures in by_source.values():
        celery.chain(*signatures).delay()
    return [task.name for task in to_queue], sorted(named - read)


# Two loads of one run at once could prune on a read that predates the other's
# upserts. The lock keeps a second load out, a redelivered copy included (see
# SYNC_LOCK_SECONDS). The time limit keeps a load inside the lock, and it is hard
# because load_content_file swallows a soft limit's exception. A worker killed mid-load
# holds up the run until the lock expires. A load that finds it held tries again
# until the same hour is up, then leaves the run to the next daily sync.
CONTENT_FILE_LOAD_LOCK_SECONDS = 60 * 60
CONTENT_FILE_LOAD_TIME_LIMIT_SECONDS = 55 * 60
CONTENT_FILE_LOAD_RETRY_SECONDS = 60
CONTENT_FILE_LOAD_MAX_RETRIES = 60


def _content_file_lock_key(etl_source: str, run_id: str) -> str:
    """Name the lock a load of a run's content files or units holds"""
    return f"warehouse_content_files:{etl_source}:{run_id}"


def _read_unit_rows(conn, etl_source: str, run_scope: dict) -> tuple[list | None, bool]:
    """
    Read a run's rows of its source's units view

    Returns:
        tuple: the rows (None for a source with no units view), and whether the
        read failed
    """
    if etl_source not in warehouse_content_files.UNIT_VIEWS:
        return None, False
    try:
        return (
            list(
                iter_rows(
                    conn,
                    BaseWarehouseETLTask.qualified_name(
                        warehouse_content_files.UNIT_VIEWS[etl_source]
                    ),
                    where=run_scope,
                )
            ),
            False,
        )
    except Exception:
        log.exception(
            "Units not read for %s run %s",
            etl_source,
            run_scope[warehouse_content_files.RUN_COLUMN],
        )
        return None, True


@app.task(
    bind=True,
    acks_late=True,
    reject_on_worker_lost=True,
    max_retries=CONTENT_FILE_LOAD_MAX_RETRIES,
    time_limit=CONTENT_FILE_LOAD_TIME_LIMIT_SECONDS,
)
def load_warehouse_content_files(  # noqa: PLR0913
    self,
    etl_source: str,
    run_id: str,
    expected_count: int | None = None,
    *,
    allow_mass_unpublish: bool = False,
    allow_shrink: bool = False,
) -> int:
    """
    Load one run's content files from the warehouse, and an Open edX run's
    units. A failed read of the units keeps the run's units, as the archive
    ETL does when it can't build them, and doesn't hold up the files. A Canvas
    run's course is written from its row first, as the archive ETL writes it
    from the archive, so a course Learn doesn't have yet loads too.

    Args:
        etl_source (str): the run's source
        run_id (str): the run's run_id, which is its run_readable_id in the view
        expected_count (int | None): the number of rows the caller saw for the
            run. Any other number skips the prune (see
            warehouse_content_files.load_run)
        allow_mass_unpublish (bool): lift the limit on how many of the run's
            published files the load may unpublish
        allow_shrink (bool): let the files a drop in the run's count explains
            go past the limit, still holding changed keys to it (what a sync
            run with allow_mass_unpublish queues)

    Returns:
        int: the number of files loaded
    """
    with writing_as(Pipeline.WAREHOUSE):
        # ownership can change between the sync that queued this and now
        if not may_write(etl_source, warehouse_content_files.WRITES[etl_source]):
            return 0
        course_view = warehouse_content_files.COURSE_VIEWS.get(etl_source)
        run = warehouse_content_files.loadable_run(etl_source, run_id)
        # a source that writes its course with the files can load a new one
        if run is None and course_view is None:
            log.info("No run to load %s content files for: %s", etl_source, run_id)
            return 0
        run_scope = {
            "etl_source": etl_source,
            warehouse_content_files.RUN_COLUMN: run_id,
        }

        def load():
            conn = connect_to_warehouse()
            try:
                course_rows = (
                    list(
                        iter_rows(
                            conn,
                            BaseWarehouseETLTask.qualified_name(course_view),
                            where={"run_id": run_id},
                        )
                    )
                    if course_view is not None
                    else None
                )
                rows = list(
                    iter_rows(
                        conn,
                        BaseWarehouseETLTask.qualified_name(
                            warehouse_content_files.VIEWS[etl_source]
                        ),
                        where=run_scope,
                    )
                )
                unit_rows, units_unread = _read_unit_rows(conn, etl_source, run_scope)
            finally:
                conn.close()
            target = run
            if course_rows is not None:
                if not course_rows:
                    log.info("No course in %s for run %s", course_view, run_id)
                    return 0
                target = warehouse_content_files.load_canvas_course(course_rows[0])
            return warehouse_content_files.load_run(
                target,
                rows,
                expected_count=expected_count,
                allow_mass_unpublish=allow_mass_unpublish is True,
                allow_shrink=allow_shrink is True,
                unit_rows=unit_rows,
                units_unread=units_unread,
            )

        count = run_locked(
            self,
            _content_file_lock_key(etl_source, run_id),
            load,
            lock_seconds=CONTENT_FILE_LOAD_LOCK_SECONDS,
            retry_seconds=CONTENT_FILE_LOAD_RETRY_SECONDS,
            max_retries=CONTENT_FILE_LOAD_MAX_RETRIES,
        )
        if count is None:
            log.warning("Gave up waiting for a load of %s run %s", etl_source, run_id)
            return 0
        return count


@app.task(
    bind=True,
    acks_late=True,
    reject_on_worker_lost=True,
    max_retries=CONTENT_FILE_LOAD_MAX_RETRIES,
    time_limit=CONTENT_FILE_LOAD_TIME_LIMIT_SECONDS,
)
def load_warehouse_units(self, etl_source: str, run_id: str) -> bool:
    """
    Load the units of a run whose files landed and whose units didn't, reading
    only the columns of the files that give their aggregates and failed keys,
    not their text, and leaving the files and their index alone
    (warehouse_content_files.retry_run_units). It holds the lock a load of the
    run does.

    Args:
        etl_source (str): the run's source
        run_id (str): the run's run_id, which is its run_readable_id in the view

    Returns:
        bool: whether the units loaded
    """
    with writing_as(Pipeline.WAREHOUSE):
        if not may_write(etl_source, CONTENT_FILE):
            return False
        run = warehouse_content_files.loadable_run(etl_source, run_id)
        if run is None:
            log.info("No run to load %s units for: %s", etl_source, run_id)
            return False
        run_scope = {
            "etl_source": etl_source,
            warehouse_content_files.RUN_COLUMN: run_id,
        }

        def load():
            conn = connect_to_warehouse()
            try:
                rows = list(
                    iter_rows(
                        conn,
                        BaseWarehouseETLTask.qualified_name(
                            warehouse_content_files.VIEWS[etl_source]
                        ),
                        columns=(
                            *warehouse_content_files.UNITS_RETRY_COLUMNS,
                            *warehouse_content_files.FINGERPRINT_COLUMNS[etl_source],
                        ),
                        where=run_scope,
                    )
                )
                unit_rows, units_unread = _read_unit_rows(conn, etl_source, run_scope)
            finally:
                conn.close()
            return warehouse_content_files.retry_run_units(
                run, rows, unit_rows, units_unread=units_unread
            )

        loaded = run_locked(
            self,
            _content_file_lock_key(etl_source, run_id),
            load,
            lock_seconds=CONTENT_FILE_LOAD_LOCK_SECONDS,
            retry_seconds=CONTENT_FILE_LOAD_RETRY_SECONDS,
            max_retries=CONTENT_FILE_LOAD_MAX_RETRIES,
        )
        return bool(loaded)


class SyncContentFilesTask(BaseWarehouseETLTask):
    """
    Warehouse-pull sync of one source's content files. Each source has its own
    subclass, because ownership is per source and ``writes`` names one.

    Always reads the view's per-run aggregates, whatever ``since`` is, and queues
    one load_warehouse_content_files per changed run: the view is too large to
    read whole. A shadow of content_file is refused, so a run writes or skips.

    A run that would unpublish more than warehouse_guards.MAX_UNPUBLISH_SHARE of
    the published files fails before queueing anything, and each load checks its
    own run by key (warehouse_content_files.load_run). Queue it with
    ``allow_mass_unpublish=True`` when the removal is real. That lifts the sync's
    check, and each load it queues gets ``allow_shrink``, so a run's count drop
    goes through but a run whose keys changed beyond it is still refused.
    """

    abstract = True
    writes = None

    def fetch_and_upsert(
        self,
        conn,
        *,
        since=None,  # noqa: ARG002
        allow_mass_unpublish: bool = False,
    ) -> int:
        """
        Read one row per run from the view, and queue a load of each changed
        run and a units-only load of each run whose units are pending.
        """
        etl_source = self.writes[0]
        run_stats = list(
            iter_group_stats(
                conn,
                self.view_name,
                warehouse_content_files.RUN_COLUMN,
                columns=warehouse_content_files.FINGERPRINT_COLUMNS[etl_source],
                where={"etl_source": etl_source},
            )
        )
        to_load = warehouse_content_files.runs_to_load(
            etl_source, run_stats, allow_mass_unpublish=allow_mass_unpublish
        )
        log.info(
            "Queueing %d %s runs' content files and %d runs' units",
            len(to_load.files),
            etl_source,
            len(to_load.units),
        )
        for run_id, row_count in to_load.files:
            load_warehouse_content_files.delay(
                etl_source, run_id, row_count, allow_shrink=allow_mass_unpublish
            )
        for run_id in to_load.units:
            load_warehouse_units.delay(etl_source, run_id)
        return len(to_load.files) + len(to_load.units)


class SyncOCWContentFilesTask(SyncContentFilesTask):
    """
    Replaces what ocw_courses_etl loads with a course once ETLSourceOwnership
    names the warehouse for ocw content_file, including the course's completeness
    and learning materials.
    """

    name = "learning_resources.tasks.SyncOCWContentFilesTask"
    table_name = warehouse_content_files.OCW_VIEW
    writes = (ETLSource.ocw.name, [CONTENT_FILE])


SyncOCWContentFilesTask = app.register_task(SyncOCWContentFilesTask())


class SyncMITxOnlineContentFilesTask(SyncContentFilesTask):
    """
    Replaces import_all_mitxonline_files once ETLSourceOwnership names the
    warehouse for mitxonline content_file.
    """

    name = "learning_resources.tasks.SyncMITxOnlineContentFilesTask"
    table_name = warehouse_content_files.OPEN_EDX_VIEW
    writes = (ETLSource.mitxonline.name, [CONTENT_FILE])


SyncMITxOnlineContentFilesTask = app.register_task(SyncMITxOnlineContentFilesTask())


class SyncXproContentFilesTask(SyncContentFilesTask):
    """
    Replaces import_all_xpro_files once ETLSourceOwnership names the warehouse
    for xpro content_file.
    """

    name = "learning_resources.tasks.SyncXproContentFilesTask"
    table_name = warehouse_content_files.OPEN_EDX_VIEW
    writes = (ETLSource.xpro.name, [CONTENT_FILE])


SyncXproContentFilesTask = app.register_task(SyncXproContentFilesTask())


class SyncCanvasContentFilesTask(SyncContentFilesTask):
    """
    Replaces sync_canvas_courses and the ingest_canvas_course loads it queues
    once ETLSourceOwnership names the warehouse for canvas course and
    content_file. Those write a course and its files from one archive, so this
    writes every course in integrations__learn__canvas_courses first, then
    unpublishes the Canvas courses the view no longer lists, and then queues
    the loads of the changed runs' files. Tutor problem files aren't written.
    """

    name = "learning_resources.tasks.SyncCanvasContentFilesTask"
    table_name = warehouse_content_files.CANVAS_VIEW
    writes = (
        ETLSource.canvas.name,
        warehouse_content_files.WRITES[ETLSource.canvas.name],
    )

    def fetch_and_upsert(
        self,
        conn,
        *,
        since=None,
        allow_mass_unpublish: bool = False,
    ) -> int:
        """
        Write the courses, sweep the removed ones, then queue changed runs.

        An incremental run (``since`` set) writes only the courses changed
        since then, and sweeps nothing, since its read isn't every course.
        """
        if is_shadow_run():
            # content_file can't be shadowed, so this is canvas/course shadowed
            # beside an owned canvas/content_file. The course writes below and
            # the loads it queues aren't batch loads a shadow can roll back.
            log.warning(
                "Canvas can't be shadowed: flip canvas/course and "
                "canvas/content_file to the warehouse together"
            )
            return 0
        courses = list(
            iter_rows(
                conn,
                self.qualified_name(warehouse_content_files.CANVAS_COURSES_VIEW),
                since=since,
            )
        )
        if since is None:
            warehouse_guards.refuse_empty(
                **{warehouse_content_files.CANVAS_COURSES_VIEW: courses}
            )
        for row in courses:
            # one bad row loses that course, as one bad archive did
            try:
                with transaction.atomic():
                    warehouse_content_files.load_canvas_course(row)
            except Exception:
                log.exception("Canvas course %s not written", row["run_id"])
        if since is None:
            unpublish_removed_canvas_courses(
                [row["course_id"] for row in courses],
                allow_mass_unpublish=allow_mass_unpublish,
            )
        return super().fetch_and_upsert(
            conn, since=since, allow_mass_unpublish=allow_mass_unpublish
        )


SyncCanvasContentFilesTask = app.register_task(SyncCanvasContentFilesTask())


class SyncViewCountsTask(BaseWarehouseETLTask):
    """
    Warehouse-pull sync of LearningResource.view_count, replacing
    get_learning_resource_views once ETLSourceOwnership names the warehouse for
    (posthog, view_count). Always a full sync: the view holds one row per
    resource, and a full read is what keeps a count right.
    """

    name = "learning_resources.tasks.SyncViewCountsTask"
    table_name = warehouse_view_counts.VIEW_COUNTS_VIEW
    writes = (
        warehouse_view_counts.VIEW_COUNTS_SOURCE,
        [warehouse_view_counts.VIEW_COUNT],
    )

    def fetch_and_upsert(
        self,
        conn,
        *,
        since=None,  # noqa: ARG002
        allow_mass_unpublish: bool = False,  # noqa: ARG002
    ) -> int:
        """Read the view counts view and write the counts that changed."""
        return warehouse_view_counts.sync_view_counts(iter_rows(conn, self.view_name))


SyncViewCountsTask = app.register_task(SyncViewCountsTask())


# The warehouse syncs, each with the views whose rebuild reruns it, in the order a
# batch naming several queues them: programs look their courses up, so a
# source's programs follow its courses. A program's course view reruns it too:
# the xPRO programs sync drops a course Learn doesn't have yet, so a course
# rebuild reruns it to add the course, and the MITx Online one reads that view.
WAREHOUSE_VIEW_SYNCS = (
    (SyncOCWCoursesTask, {"integrations__learn__ocw_courses"}),
    (
        SyncXproCoursesTask,
        {"integrations__learn__xpro_courses", "integrations__learn__xpro_runs"},
    ),
    (
        SyncXproProgramsTask,
        {"integrations__learn__xpro_programs", "integrations__learn__xpro_courses"},
    ),
    (
        SyncMITxOnlineCoursesTask,
        {
            "integrations__learn__mitxonline_courses",
            "integrations__learn__mitxonline_runs",
        },
    ),
    (
        SyncMITxOnlineProgramsTask,
        {
            "integrations__learn__mitxonline_programs",
            "integrations__learn__mitxonline_program_children",
            "integrations__learn__mitxonline_courses",
        },
    ),
    # Canvas content files have no per-run sender: the platform's Canvas export
    # webhook fires before the export reaches the warehouse, so a rebuild of the
    # views is the signal (ol-data-platform contentfile_scoped_pull_contract.md)
    (
        SyncCanvasContentFilesTask,
        {
            warehouse_content_files.CANVAS_COURSES_VIEW,
            warehouse_content_files.CANVAS_VIEW,
        },
    ),
    # One sync per feed, each reading its own rows of the feed view
    (SyncMediumMITNewsTask, {news_warehouse.NEWS_VIEW}),
    (SyncMITPENewsTask, {news_warehouse.NEWS_VIEW}),
    (SyncOLEventsTask, {news_warehouse.EVENTS_VIEW}),
    (SyncMITPEEventsTask, {news_warehouse.EVENTS_VIEW}),
    (SyncViewCountsTask, {warehouse_view_counts.VIEW_COUNTS_VIEW}),
)
