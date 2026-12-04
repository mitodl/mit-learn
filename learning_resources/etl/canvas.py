import logging
import zipfile
from collections.abc import Generator
from datetime import UTC, date, datetime, time
from pathlib import Path
from tempfile import TemporaryDirectory

from django.conf import settings

from learning_resources.constants import (
    TUTOR_PROBLEM_TYPE,
    TUTOR_SOLUTION_TYPE,
    VALID_TUTOR_PROBLEM_FILE_TYPES,
    LearningResourceType,
    PlatformType,
)
from learning_resources.etl.canvas_utils import (
    canvas_course_checksum,
    canvas_course_folder,
    canvas_course_url,
    canvas_url_config,
    get_published_items,
    latest_canvas_archives,
    parse_canvas_settings,
)
from learning_resources.etl.constants import ETLSource
from learning_resources.etl.olx import get_edx_module_id
from learning_resources.etl.ownership import TUTOR_PROBLEM_FILE, may_write
from learning_resources.etl.utils import process_olx_path
from learning_resources.models import (
    LearningResource,
    LearningResourcePlatform,
    LearningResourceRun,
)
from learning_resources.utils import resource_unpublished_actions
from main.utils import checksum_for_content

log = logging.getLogger(__name__)


def sync_canvas_archive(bucket, key: str, overwrite, *, tutor_files=True):
    """
    Sync a Canvas course archive from S3

    Args:
        bucket: the course archive bucket
        key (str): the archive's key
        overwrite (bool): re-extract files whose content is unchanged
        tutor_files (bool): load the archive's tutor problem files too
    """
    from learning_resources.etl.loaders import load_content_files

    course_folder = canvas_course_folder(key)
    url_config_file = f"{key.split('.imscc', maxsplit=1)[0]}.metadata.json"
    with TemporaryDirectory() as export_tempdir:
        course_archive_path = Path(export_tempdir, key.rsplit("/", maxsplit=1)[-1])
        bucket.download_file(key, course_archive_path)
        url_config = canvas_url_config(bucket, export_tempdir, url_config_file)
        checksum = canvas_course_checksum(course_archive_path, url_config)
        resource_readable_id, run = run_for_canvas_archive(
            course_archive_path,
            course_folder=course_folder,
            checksum=checksum,
            overwrite=overwrite,
        )
        if run:
            failed_content_keys = []
            canvas_content_files = list(
                transform_canvas_content_files(
                    course_archive_path,
                    run,
                    url_config=url_config,
                    overwrite=overwrite,
                    failed_keys=failed_content_keys,
                )
            )
            content_files_ids = load_content_files(
                run,
                canvas_content_files,
                failed_keys=failed_content_keys,
            )

            canvas_problem_files, problem_files_ids, failed_problem_paths = (
                load_canvas_problem_files(course_archive_path, run, overwrite=overwrite)
                if tutor_files
                else ([], [], [])
            )
            content_loaded = content_files_ids or not canvas_content_files
            # load_problem_file swallows per-file errors and returns None
            problems_loaded = any(problem_files_ids) or not canvas_problem_files
            # extraction failures are judged course-wide: a partial failure
            # (anything loaded) still stamps, but if every file failed the
            # course must not masquerade as legitimately empty
            anything_loaded = bool(content_files_ids) or any(problem_files_ids)
            all_extractions_failed = (
                bool(failed_content_keys or failed_problem_paths)
                and not anything_loaded
            )
            if content_loaded and problems_loaded and not all_extractions_failed:
                # a failed or empty load must be retried on the next sync, so
                # only mark processed once everything loaded (or was unpublished)
                run.checksum = checksum
                run.save(update_fields=["checksum"])

    return resource_readable_id


def canvas_run_id(course_folder: str, course_code: str | None) -> str:
    """Name a Canvas course's one run from its course folder and course code"""
    return f"{course_folder}-{course_code}+canvas"


def load_canvas_problem_files(
    course_archive_path: Path, run: LearningResourceRun, *, overwrite
) -> tuple[list[dict], list[int | None], list[str]]:
    """
    Load the tutor problem files of a Canvas course archive into its run

    Returns:
        tuple: the problem files read from the archive, the id each was saved as
            (None for one that failed to save), and the source paths whose
            extraction failed. All three are empty when another pipeline owns
            the source's tutor problem files, so the caller reads it as
            nothing to load rather than as a failed load.
    """
    from learning_resources.etl.loaders import load_problem_files

    if not may_write(run.learning_resource.etl_source, TUTOR_PROBLEM_FILE):
        return [], [], []
    failed_problem_paths = []
    canvas_problem_files = list(
        transform_canvas_problem_files(
            course_archive_path,
            run,
            overwrite=overwrite,
            failed_source_paths=failed_problem_paths,
        )
    )
    problem_files_ids = load_problem_files(
        run,
        canvas_problem_files,
        failed_source_paths=failed_problem_paths,
    )
    return canvas_problem_files, problem_files_ids, failed_problem_paths


def sync_canvas_tutor_files(bucket, key: str, overwrite) -> int | None:
    """
    Load only the tutor problem files of a Canvas course archive, for a course
    whose metadata and content files another pipeline writes. They go into the
    run that pipeline wrote, which the archive's course folder and course code
    name, so a course with no run yet is skipped and its next archive or
    sync_canvas_courses loads them.

    Nothing marks which archive a run's tutor problem files came from (the
    run's checksum is the warehouse's), so an archive that is no longer its
    course's newest is skipped: a task delayed past a newer export would
    otherwise put back the older files and prune the newer ones.

    Args:
        bucket: the course archive bucket
        key (str): the archive's key
        overwrite (bool): re-extract files whose content is unchanged

    Returns:
        int | None: how many problem files were saved, or None if the course
            has no run yet or the archive isn't its newest
    """
    course_folder = canvas_course_folder(key)
    with TemporaryDirectory() as export_tempdir:
        course_archive_path = Path(export_tempdir, key.rsplit("/", maxsplit=1)[-1])
        bucket.download_file(key, course_archive_path)
        course_code = parse_canvas_settings(course_archive_path).get("course_code")
        run_id = canvas_run_id(course_folder, course_code)
        run = LearningResourceRun.objects.filter(
            run_id=run_id, learning_resource__etl_source=ETLSource.canvas.name
        ).first()
        if run is None:
            # a new course or a changed course code waits for the warehouse to
            # write its run; one that never resolves is a naming mismatch
            log.warning(
                "No canvas run %s yet, skipping its tutor problem files", run_id
            )
            return None
        # checked last, right before the write, to keep the window small
        newest = latest_canvas_archives(
            bucket.objects.filter(Prefix=f"{key.rsplit('/', maxsplit=1)[0]}/")
        ).get(course_folder)
        if newest is None or newest.key != key:
            log.info(
                "Canvas archive %s isn't course %s's newest, skipping its tutor "
                "problem files",
                key,
                course_folder,
            )
            return None
        _, problem_files_ids, _ = load_canvas_problem_files(
            course_archive_path, run, overwrite=overwrite
        )
    return sum(1 for problem_file_id in problem_files_ids if problem_file_id)


def parse_canvas_date(value: str | date | None) -> datetime | None:
    """
    Read a date from a Canvas course's settings, None if it has none or a bad one.
    A warehouse driver hands back a typed column as a date or datetime. A value
    with no zone is read as UTC, and a bare date as midnight UTC.
    """
    if not value:
        return None
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime.combine(value, time.min)
    else:
        try:
            parsed = datetime.fromisoformat(value)
        except (ValueError, TypeError):
            log.warning("Invalid Canvas date format: %s", value)
            return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def upsert_canvas_course(  # noqa: PLR0913
    course_folder: str,
    course_code: str | None,
    *,
    title: str,
    url: str,
    start_date: datetime | None,
    end_date: datetime | None,
) -> LearningResourceRun:
    """
    Write a Canvas course as an unpublished, test-mode resource with its one run,
    and retire the resources a change of its course code left behind. The run's
    dates are set when it is created.

    Args:
        course_folder (str): the Canvas course id its archives are filed under
        course_code (str | None): course_code in the course's settings
        title (str): the course's title
        url (str): the course's home in Canvas
        start_date (datetime | None): when the course starts
        end_date (datetime | None): when the course ends

    Returns:
        LearningResourceRun: the course's run
    """
    readable_id = f"{course_folder}-{course_code}"
    # create placeholder learning resource
    resource, _ = LearningResource.objects.update_or_create(
        readable_id=readable_id,
        defaults={
            "title": title,
            "published": False,
            "url": url,
            "test_mode": True,
            "etl_source": ETLSource.canvas.name,
            "platform": LearningResourcePlatform.objects.get(
                code=PlatformType.canvas.name
            ),
            "resource_type": LearningResourceType.course.name,
            "resource_category": LearningResourceType.course.value,
        },
    )

    if course_code:
        orphaned_resources = LearningResource.objects.filter(
            etl_source=ETLSource.canvas.name,
            readable_id__istartswith=f"{course_folder}-",
        ).exclude(id=resource.id)
        # the update doubles as the guard so the common (no orphans) case is one query
        if orphaned_resources.update(test_mode=False, published=False):
            orphans = list(orphaned_resources)
            log.info(
                "Deleting %d resources orphaned by a course code change in folder %s",
                len(orphans),
                course_folder,
            )
            for orphan in orphans:
                resource_unpublished_actions(orphan)
    else:
        log.warning(
            "Canvas archive in folder %s has no course code; skipping orphan cleanup",
            course_folder,
        )

    if resource.runs.count() == 0:
        LearningResourceRun.objects.create(
            run_id=canvas_run_id(course_folder, course_code),
            learning_resource=resource,
            published=True,
            start_date=start_date,
            end_date=end_date,
        )
    return resource.runs.first()


def run_for_canvas_archive(course_archive_path, course_folder, checksum, overwrite):
    """
    Generate and return a LearningResourceRun for a Canvas course
    """
    course_info = parse_canvas_settings(course_archive_path)
    course_code = course_info.get("course_code")
    run = upsert_canvas_course(
        course_folder,
        course_code,
        title=course_info.get("title", f"canvas course {course_folder}"),
        url=canvas_course_url(course_archive_path),
        start_date=parse_canvas_date(course_info.get("start_at")),
        end_date=parse_canvas_date(course_info.get("conclude_at")),
    )
    readable_id = f"{course_folder}-{course_code}"
    resource_readable_id = run.learning_resource.readable_id
    # rows that are all unpublished were stripped by a bulk deindex, not by
    # the export (which never unpublishes every row), so reload them
    stale_run = (
        run.content_files.exists()
        and not run.content_files.filter(published=True).exists()
    )
    if run.checksum == checksum and not overwrite and not stale_run:
        log.debug("Checksums match for %s, skipping load", readable_id)
        return resource_readable_id, None
    return resource_readable_id, run


def transform_canvas_content_files(
    course_zipfile: Path,
    run: LearningResourceRun,
    url_config: dict,
    *,
    overwrite,
    failed_keys: list | None = None,
) -> Generator[dict, None, None]:
    """
    Transform published content files from a Canvas course zipfile

    Files whose extraction fails are skipped and their keys added to
    failed_keys. Files no longer in the archive are unpublished by
    load_content_files and purged from both indexes by its
    content_files_loaded hook.
    """
    basedir = course_zipfile.name.split(".")[0]
    zipfile_path = course_zipfile.absolute()
    published_items = get_published_items(zipfile_path, url_config)

    failed_source_paths = []

    def _generate_content():
        """Inner generator for yielding content data"""
        with (
            TemporaryDirectory(prefix=basedir) as olx_path,
            zipfile.ZipFile(zipfile_path, "r") as course_archive,
        ):
            for member in course_archive.infolist():
                member_path = Path(member.filename).resolve()
                if member_path in published_items:
                    course_archive.extract(member, path=olx_path)
                    log.debug("processing active file %s", member.filename)
                else:
                    log.debug("skipping unpublished file %s", member.filename)

            for content_data in process_olx_path(
                olx_path,
                run,
                overwrite=overwrite,
                use_ocr=True,
                failed_source_paths=failed_source_paths,
            ):
                url_path = content_data["source_path"].lstrip(
                    content_data["source_path"].split("/")[0]
                )
                item_meta = published_items.get(
                    Path(content_data["source_path"]).resolve(), {}
                )
                item_url_config = url_config.get(url_path, {}) or url_config.get(
                    item_meta.get("title"), {}
                )
                content_url = item_url_config.get("url")
                content_data["content_title"] = item_meta.get("title")
                if content_url:
                    content_data["url"] = content_url
                yield content_data

    # use subgenerator for yielding content data
    yield from _generate_content()
    # files whose extraction failed are retained, not treated as unpublished
    if failed_keys is not None:
        failed_keys.extend(
            get_edx_module_id(str(Path(basedir) / Path(source_path)), run)
            for source_path in failed_source_paths
        )


def transform_canvas_problem_files(
    course_zipfile: Path,
    run: LearningResourceRun,
    *,
    overwrite,
    failed_source_paths: list | None = None,
) -> Generator[dict, None, None]:
    """
    Transform problem files from a Canvas course zipfile

    Files whose extraction fails are skipped and their existing records
    are retained (not deleted/unpublished).
    """
    basedir = course_zipfile.name.split(".")[0]
    with (
        TemporaryDirectory(prefix=basedir) as olx_path,
        zipfile.ZipFile(course_zipfile.absolute(), "r") as course_archive,
    ):
        for member in course_archive.infolist():
            if member.filename.startswith(settings.CANVAS_TUTORBOT_FOLDER):
                course_archive.extract(member, path=olx_path)
                log.debug("processing active problem set file %s", member.filename)
        for file_data in process_olx_path(
            olx_path,
            run,
            overwrite=overwrite,
            valid_file_types=VALID_TUTOR_PROBLEM_FILE_TYPES,
            is_tutor_problem_file_import=True,
            use_ocr=True,
            failed_source_paths=failed_source_paths,
        ):
            keys_to_keep = [
                "run",
                "content",
                "archive_checksum",
                "source_path",
                "file_extension",
            ]
            problem_file_data = {
                key: file_data[key] for key in keys_to_keep if key in file_data
            }
            path = file_data["source_path"]
            path = path[len(settings.CANVAS_TUTORBOT_FOLDER) :]
            path_parts = path.split("/", 1)

            if len(path_parts) != 2:  # noqa: PLR2004
                log.warning(
                    "unnested file in problem folder for course run %s: %s",
                    run.id,
                    path,
                )
                continue

            problem_file_data["problem_title"] = path_parts[0]

            problem_file_data["file_name"] = path_parts[1]

            if TUTOR_SOLUTION_TYPE in problem_file_data["file_name"].lower():
                problem_file_data["type"] = TUTOR_SOLUTION_TYPE
            else:
                problem_file_data["type"] = TUTOR_PROBLEM_TYPE

            problem_file_data["checksum"] = checksum_for_content(
                problem_file_data["content"]
            )

            yield problem_file_data
