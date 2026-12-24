"""learning_resources data loaders"""

import logging
from collections.abc import Collection, Iterable
from typing import NamedTuple

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import caches
from django.db import transaction
from django.db.models import Max, Q, QuerySet
from django.utils.text import slugify

from learning_resources.constants import (
    CONTENT_TYPE_PAGE,
    OCW_CONTENT_CATEGORY_LECTURE_VIDEOS,
    OCW_CONTENT_CATEGORY_PRACTICE_AND_ASSIGNMENT,
    OCW_COURSE_CONTENT_CATEGORY_MAPPING,
    OCW_INSTRUCTOR_INSIGHTS_TAG,
    OCW_VISIBLE_TAGS,
    LearningResourceDelivery,
    LearningResourceRelationTypes,
    LearningResourceType,
    PlatformType,
    RunStatus,
)
from learning_resources.etl import shadow
from learning_resources.etl.constants import (
    CONTENT_TAG_CATEGORIES,
    EDX_RUN_ID_SOURCES,
    READABLE_ID_FIELD,
    ContentTagCategory,
    CourseLoaderConfig,
    ETLSource,
    ProgramLoaderConfig,
    ResourceNextRunConfig,
)
from learning_resources.etl.exceptions import ExtractException
from learning_resources.etl.ownership import (
    CONTENT_FILE,
    OwnershipError,
    RunMode,
    is_shadow_run,
    may_write,
    run_mode,
)
from learning_resources.etl.practice_problems import (
    ParsedDocument,
    ParsedProblem,
    parse_structured_problems,
    without_repeats,
)
from learning_resources.etl.problem_assessment import (
    assess_problem,
    concepts_checksum,
    rejection_reason,
)
from learning_resources.etl.utils import (
    enough_youtube_matches,
    most_common_topics,
    most_restrictive_license,
)
from learning_resources.etl.warehouse_guards import MAX_UNPUBLISH_SHARE
from learning_resources.models import (
    ContentFile,
    Course,
    LearningResource,
    LearningResourceContentTag,
    LearningResourceDepartment,
    LearningResourceImage,
    LearningResourceInstructor,
    LearningResourceOfferor,
    LearningResourcePlatform,
    LearningResourcePrice,
    LearningResourceRelationship,
    LearningResourceRun,
    LearningResourceTopic,
    Podcast,
    PodcastEpisode,
    PracticeProblem,
    Program,
    RunInstructorRelationship,
    TutorProblemFile,
    Unit,
    UnitContentFile,
    Video,
    VideoChannel,
    VideoPlaylist,
)
from learning_resources.utils import (
    add_parent_topics_to_learning_resource,
    bulk_resources_unpublished_actions,
    content_files_loaded_actions,
    resource_delete_actions,
    resource_run_delete_actions,
    resource_run_unpublished_actions,
    resource_unpublished_actions,
    resource_upserted_actions,
    similar_topics_action,
)

log = logging.getLogger()

User = get_user_model()

CONTENT_TASKS_CACHE_TIMEOUT = 300


def update_index(learning_resource, newly_created):
    """
    Upsert or remove the learning resource from the search index

    Args:
        learning resource (LearningResource): a learning resource
        newly_created (bool): whether the learning resource has just been created
    """
    if not newly_created and not learning_resource.published:
        resource_unpublished_actions(learning_resource)
    elif learning_resource.published:
        resource_upserted_actions(
            learning_resource, percolate=False, generate_embeddings=True
        )


def load_topics(resource, topics_data):
    """
    Load the topics for a resource into the database.

    Topics must exist; if they don't, then we skip them.
    """

    if topics_data is not None:
        topics = []

        for topic_data in topics_data:
            topic = LearningResourceTopic.objects.filter(
                name=topic_data["name"]
            ).first()
            topics.append(topic) if topic else log.warning(
                "Skipped adding topic %s to resource %s", topic_data["name"], resource
            )

        resource.topics.set(topics)
        resource.save()
        add_parent_topics_to_learning_resource(resource)

    return resource.topics.all()


def load_model_topics(resource, *, created, fallback=None):
    """
    Tag a new or untagged resource with the decision model's topics.

    Call it outside a transaction: it waits on a network call. A resource that
    already has topics keeps them, so the model is asked about each resource
    once rather than on every load (regenerate_resource_topics retags in bulk).
    If the model picks no topics the resource gets the fallback topics, if
    any. If the model can't be asked the resource is left as it is, so the
    next load asks again rather than settling on the fallback.

    Args:
        resource (LearningResource): the resource to tag
        created (bool): whether the resource was just created
        fallback (iterable of dict): topics to use if the model picks none,
            read only then: pass a QuerySet to skip the query otherwise

    Returns:
        bool: False if the resource was deleted while the model was answering,
        so the caller neither indexes it nor links it to anything

    The model call can take a while, and load_topics saves the whole row, so
    the topics are saved onto the row as it is after the call, locked: the
    resource is refreshed in place, a concurrent unpublish or metadata update
    is kept, and a resource that was deleted, unpublished or tagged meanwhile
    is left alone.
    """
    had_topics = resource.topics.exists()
    if not created and had_topics:
        return True
    was_published = resource.published
    topics_data = similar_topics_action(resource)
    if topics_data is None:
        # a failed call can take as long as an answer: the resource may be gone
        if not LearningResource.objects.filter(id=resource.id).exists():
            log.info("Resource %s was deleted while being tagged", resource.id)
            return False
        return True
    with transaction.atomic():
        if not (
            LearningResource.objects.select_for_update().filter(id=resource.id).exists()
        ):
            log.info("Resource %s was deleted while being tagged", resource.id)
            return False
        resource.refresh_from_db()
        if (was_published and not resource.published) or (
            not had_topics and resource.topics.exists()
        ):
            return True
        # None, not [], when there is nothing to load: [] would clear the topics
        load_topics(resource, topics_data or fallback or None)
    return True


def load_departments(
    resource: LearningResource, department_data: list[str]
) -> list[LearningResourceDepartment]:
    """Load the departments for a resource into the database"""
    departments = []

    if department_data:
        for department_id in department_data:
            department = LearningResourceDepartment.objects.get(
                department_id=department_id
            )
            departments.append(department)

    resource.departments.set(departments)

    return resource.departments.all()


def load_run_dependent_values(
    resource: LearningResource,
) -> ResourceNextRunConfig:
    """
    Assign prices, availability, and next_start_date to a resource based on its runs

    Args:
        resource (LearningResource): the resource to update

    Returns:
        tuple[datetime.time | None, list[Decimal], str]: date, prices, and availability
    """
    best_run = resource.best_run
    if resource.published and best_run:
        resource.availability = best_run.availability
        resource.prices = (
            best_run.prices
            if resource.certification and best_run and best_run.prices
            else []
        )
        resource.resource_prices.set(
            best_run.resource_prices.all()
            if resource.certification and best_run and best_run.resource_prices
            else []
        )
        resource.location = best_run.location
        resource.duration = best_run.duration
        resource.min_weeks = best_run.min_weeks
        resource.max_weeks = best_run.max_weeks
        resource.time_commitment = best_run.time_commitment
        resource.min_weekly_hours = best_run.min_weekly_hours
        resource.max_weekly_hours = best_run.max_weekly_hours
    next_run = resource.next_run
    if resource.published and next_run:
        resource.next_start_date = (
            max(filter(None, [next_run.start_date, next_run.enrollment_start]))
            if next_run.start_date or next_run.enrollment_start
            else None
        )
    else:
        resource.next_start_date = None
    resource.save()
    return ResourceNextRunConfig(
        next_start_date=resource.next_start_date,
        prices=resource.prices,
        resource_prices=resource.resource_prices.all(),
        availability=resource.availability,
        location=resource.location,
        duration=resource.duration,
        min_weeks=resource.min_weeks,
        max_weeks=resource.max_weeks,
        time_commitment=resource.time_commitment,
        min_weekly_hours=resource.min_weekly_hours,
        max_weekly_hours=resource.max_weekly_hours,
    )


def load_instructors(
    run: LearningResourceRun, instructors_data: list[dict] | None
) -> list[LearningResourceInstructor]:
    """Load the instructors for a resource run into the database.

    `None` (as opposed to `[]`) means the source didn't provide instructor
    data at all; leave whatever's already on the run alone rather than
    clearing it — same convention as load_topics's `topics_data`.
    """
    if instructors_data is None:
        return list(run.instructors.all())

    instructors = []
    valid_attributes = ["first_name", "last_name"]
    relations = []
    for idx, prof in enumerate(instructors_data):
        full_name = (
            prof.get("full_name", "")
            or f"{prof.get('first_name') or ''} {prof.get('last_name') or ''}"
        ).strip()
        if full_name:
            instructor, _ = LearningResourceInstructor.objects.update_or_create(
                full_name=full_name,
                defaults={
                    key: value
                    for key, value in prof.items()
                    if value and key in valid_attributes
                },
            )
            relation, _ = RunInstructorRelationship.objects.update_or_create(
                run=run,
                instructor=instructor,
                defaults={
                    "position": idx,
                },
            )
            relations.append(relation.id)
    RunInstructorRelationship.objects.filter(run=run).exclude(id__in=relations).delete()
    run.save()
    return instructors


def load_prices(
    run: LearningResourceRun, prices_data: list[dict] | None
) -> list[LearningResourcePrice]:
    """Load the prices for a resource run into the database.

    `None` (as opposed to `[]`) means the source didn't provide price data
    at all; leave whatever's already on the run alone rather than clearing
    it — same convention as load_topics's `topics_data`.
    """
    if prices_data is None:
        return list(run.resource_prices.all())

    prices = []
    for price in prices_data:
        lr_price, _ = LearningResourcePrice.objects.get_or_create(
            amount=price["amount"],
            currency=price["currency"],
        )
        prices.append(lr_price)

    run.resource_prices.set(prices)
    run.save()
    return prices


def load_image(resource: LearningResource, image_data: dict) -> LearningResourceImage:
    """Load the image for a resource into the database"""
    if image_data:
        image, _ = LearningResourceImage.objects.get_or_create(
            url=image_data.get("url"),
            description=image_data.get("description"),
            alt=image_data.get("alt"),
        )
        resource.image = image
    else:
        resource.image = None
        image = None
    resource.save()
    return image


def load_offered_by(
    resource: LearningResource, offered_by_data: dict
) -> LearningResourceOfferor:
    """# noqa: D401
    Saves an offered_by to the resource.

    Args:
        resource (LearningResource): learning resource
        offered_by_data (dict): the offered by data for the resource

    Returns:
        offered_by (LearningResourceOfferor): Created or updated offered_by
    """
    if offered_by_data is None:
        resource.offered_by = None
    else:
        offered_by = LearningResourceOfferor.objects.filter(**offered_by_data).first()
        resource.offered_by = offered_by
    resource.save()
    return resource.offered_by


def load_content_tags(
    learning_resources_obj: LearningResource or ContentFile,
    content_tags_data: list[str],
    *,
    is_content_file: bool,
) -> list[LearningResourceContentTag]:
    """Load the content tags for a resource into the database"""
    if content_tags_data is not None:
        tags = []
        for content_tag in content_tags_data:
            tag, _ = LearningResourceContentTag.objects.get_or_create(name=content_tag)
            tags.append(tag)
        if is_content_file:
            learning_resources_obj.content_tags.set(tags)
        else:
            learning_resources_obj.resource_tags.set(tags)
        learning_resources_obj.save()
    return (
        learning_resources_obj.content_tags.all()
        if is_content_file
        else learning_resources_obj.resource_tags.all()
    )


def _resolve_run_prices(
    run_data: dict,
    resource_prices: list[dict] | None,
    status: str | None,
    learning_resource: LearningResource,
) -> list[dict] | None:
    """Normalize run_data's "prices" summary field for one run.

    Returns the resource_prices list to pass to load_prices, or None if no
    price data was provided by this source (leave existing values alone).
    """
    if resource_prices is None:
        return None

    run_data["prices"] = sorted({price["amount"] for price in resource_prices})
    if status == RunStatus.archived.value or learning_resource.certification is False:
        # Archived runs or runs of resources w/out certificates should not
        # have prices
        run_data["prices"] = []
        return []
    return resource_prices


def delete_moved_runs(learning_resource: LearningResource, run_id: str):
    """
    Delete runs with this run_id under other courses of the same source.

    For edX-style sources a run belongs to one course at a time, so if the
    source now lists it under learning_resource, any other row is not the real
    run anymore.

    Args:
        learning_resource (LearningResource): the course the run is loaded under
        run_id (str): the run's id in the source
    """
    if (
        learning_resource.resource_type != LearningResourceType.course.name
        or learning_resource.etl_source not in EDX_RUN_ID_SOURCES
    ):
        return
    for moved_run in (
        LearningResourceRun.objects.filter(
            run_id=run_id,
            learning_resource__etl_source=learning_resource.etl_source,
            learning_resource__resource_type=LearningResourceType.course.name,
        )
        .exclude(learning_resource=learning_resource)
        .select_related("learning_resource")
    ):
        log.warning(
            "Run %s moved from %s to %s, deleting the old run",
            run_id,
            moved_run.learning_resource.readable_id,
            learning_resource.readable_id,
        )
        resource_run_delete_actions(moved_run)


def load_run(
    learning_resource: LearningResource, run_data: dict
) -> LearningResourceRun:
    """
    Load the resource run into the database

    Args:
        learning_resource (LearningResource): the concrete parent learning resource
        run_data (dict): dictionary of data to create/update the run with

    Returns:
        LearningResourceRun: the created/updated resource run
    """
    run_id = run_data.pop("run_id")

    image_data = run_data.pop("image", None)
    status = run_data.pop("status", None)
    # `None` (as opposed to an omitted key, which defaults to `[]`) is the
    # sentinel for "not provided by this source, leave existing value
    # alone" — same convention load_topics uses for `topics_data`. Sources
    # that don't have instructor/price data (e.g. the warehouse-pull
    # transforms, which lack pricing entirely) pass `None` explicitly
    # rather than `[]`, so a sync doesn't wipe data another pipeline wrote.
    instructors_data = run_data.pop("instructors", [])
    resource_prices = _resolve_run_prices(
        run_data, run_data.pop("prices", []), status, learning_resource
    )

    if learning_resource.test_mode:
        run_data["published"] = True

    with transaction.atomic():
        delete_moved_runs(learning_resource, run_id)
        previously_published = (
            LearningResourceRun.objects.filter(
                learning_resource=learning_resource, run_id=run_id
            )
            .values_list("published", flat=True)
            .first()
        )
        (
            learning_resource_run,
            _,
        ) = LearningResourceRun.objects.select_for_update().update_or_create(
            learning_resource=learning_resource,
            run_id=run_id,
            defaults={**run_data},
        )
        load_instructors(learning_resource_run, instructors_data)
        load_prices(learning_resource_run, resource_prices)
        load_image(learning_resource_run, image_data)

        # Remove cached best run if present
        if hasattr(learning_resource, "best_run"):
            del learning_resource.best_run

        if previously_published and not learning_resource_run.published:
            resource_run_unpublished_actions(learning_resource_run)
        elif learning_resource.published or learning_resource.test_mode:
            if (
                learning_resource.etl_source
                in (
                    ETLSource.mitxonline.value,
                    ETLSource.xpro.value,
                )
                and learning_resource_run.content_files.count() == 0
            ):
                # webhook may have been sent before run was created or was best
                # run, so trigger a contentfile ingestion for the course. If
                # already ingested & checksums match, no new files are created
                from learning_resources.tasks import import_content_files

                etl_source = learning_resource.etl_source
                resource_id = learning_resource.id
                cache_key = f"content_tasks_triggered_{etl_source}_{resource_id}"

                def enqueue_content_tasks():
                    redis_cache = caches["redis"]
                    if not redis_cache.add(
                        cache_key,
                        True,  # noqa: FBT003
                        timeout=CONTENT_TASKS_CACHE_TIMEOUT,
                    ):
                        return
                    import_content_files.delay(
                        etl_source,
                        learning_resource_ids=[resource_id],
                    )

                transaction.on_commit(enqueue_content_tasks)
            elif previously_published is False and learning_resource_run.published:
                # Run was republished. Its content files are still present and
                # published (retained sources keep them in Qdrant), just absent
                # from OpenSearch. Re-index them without a full re-ingest.
                # Runs that remain unpublished must not trip this on every
                # sync — it re-embeds their files with overwrite=True.
                content_files_loaded_actions(learning_resource_run)
    return learning_resource_run


def upsert_course_or_program(  # noqa: C901
    resource_data: dict,
    resource_type: str,
    *,
    config: CourseLoaderConfig = None,
) -> tuple[LearningResource, bool]:
    """
    Return a resource object and whether it was created or not

    Args:
        resource_data (dict):
            a dict of course/program data values
        resource_type (str):
            the type of resource to load (course or program)
        config (CourseLoaderConfig):
            configuration on how to load a course

    Returns:
        tuple(LearningResource, bool):
            the created/updated course and whether it was created or not

    """
    platform_name = resource_data.pop("platform")
    unique_field_name = resource_data.pop("unique_field", READABLE_ID_FIELD)
    unique_field_value = resource_data.get(unique_field_name)
    readable_id = resource_data.pop("readable_id")
    runs = resource_data.pop("runs", [])
    # A load that doesn't hash its data leaves the stored hash stale, so it
    # clears it and the next hashing sync reloads the resource.
    resource_data.setdefault("etl_checksum", None)

    if not runs:
        resource_data["published"] = False

    if not resource_data.get("resource_category"):
        if resource_type == LearningResourceType.course.name:
            resource_category = LearningResourceType.course.value
        else:
            resource_category = LearningResourceType.program.value
        resource_data["resource_category"] = resource_category
    platform = LearningResourcePlatform.objects.filter(code=platform_name).first()
    if not platform:
        log.exception(
            "Platform %s is null or not in database: %s",
            platform_name,
            readable_id,
        )
        return None, None

    if config and config.fetch_only:
        # Do not upsert the course, it should already exist.
        # Just find it and return it.
        resource = (
            LearningResource.objects.filter(
                readable_id=readable_id,
                platform=platform,
                resource_type=resource_type,
            )
            .filter(Q(published=True) | Q(test_mode=True))
            .first()
        )
        if not resource:
            log.warning("No published or test_mode resource found for %s", readable_id)
        return resource, False

    if unique_field_name != READABLE_ID_FIELD:
        resource_data[READABLE_ID_FIELD] = readable_id
        # Some dupes may result, so we should delete all but the
        # most recently updated resource w/matching unique value
        existing_courses = LearningResource.objects.filter(
            **{unique_field_name: unique_field_value},
            platform=platform,
            resource_type=LearningResourceType.course.name,
        ).order_by("-updated_on")
        if existing_courses.count() > 0:
            for course in existing_courses[1:]:
                resource_delete_actions(course)
        # does a resource with the same readable id already exist?
        # if so, update it with the new unique field value
        elif LearningResource.objects.filter(
            readable_id=resource_data["readable_id"],
            platform=platform,
            resource_type=LearningResourceType.course.name,
        ).exists():
            resource_data[unique_field_name] = unique_field_value
            unique_field_name = READABLE_ID_FIELD
            unique_field_value = resource_data.pop(READABLE_ID_FIELD)
        return LearningResource.objects.select_for_update().update_or_create(
            **{unique_field_name: unique_field_value},
            platform=platform,
            resource_type=resource_type,
            defaults=resource_data,
        )
    else:
        unique_field_value = readable_id
    return LearningResource.objects.select_for_update().update_or_create(
        **{unique_field_name: unique_field_value},
        platform=platform,
        resource_type=resource_type,
        defaults=resource_data,
    )


def load_course(
    resource_data: dict,
    *,
    config=CourseLoaderConfig(),
) -> LearningResource:
    """
    Load the course into the database

    Args:
        resource_data (dict):
            a dict of course data values
        config (CourseLoaderConfig):
            configuration on how to load this program

    Returns:
        Course:
            the created/updated course
    """
    # Backstop for a sync that calls this per course: a shadow run's batch
    # loaders compare instead of loading, and this has nothing to compare with.
    if is_shadow_run():
        msg = f"A shadow run cannot load course {resource_data.get('readable_id')}"
        raise OwnershipError(msg)

    topics_data = resource_data.pop("topics", None)
    offered_bys_data = resource_data.pop("offered_by", None)
    image_data = resource_data.pop("image", None)
    course_data = resource_data.pop("course", None)
    department_data = resource_data.pop("departments", [])
    content_tags_data = resource_data.pop("content_tags", [])
    resource_data.setdefault("delivery", [LearningResourceDelivery.online.name])
    runs_data = resource_data.get("runs", [])
    force_ingest = resource_data.pop("force_ingest", False)

    with transaction.atomic():
        learning_resource, created = upsert_course_or_program(
            resource_data,
            LearningResourceType.course.name,
            config=config,
        )
        if config.fetch_only or not learning_resource:
            return learning_resource

        Course.objects.update_or_create(
            learning_resource=learning_resource, defaults=course_data
        )

        run_ids_to_update_or_create = [run["run_id"] for run in runs_data]
        if force_ingest:
            """
            for the case where we are force ingesting the content and published=False
            we set the course to "test_mode" in learn
            """
            learning_resource.require_summaries = True
            if learning_resource.published is False:
                learning_resource.test_mode = True
            learning_resource.save()
        for course_run_data in runs_data:
            load_run(learning_resource, course_run_data)

        if config.prune:
            # mark runs no longer included here as unpublished
            # This generally should not be done when loading courses
            # from a program (config.prune=False).
            # The course ETL should be the ultimate source of truth for
            # courses and their runs.
            for run in learning_resource.runs.exclude(
                Q(run_id__in=run_ids_to_update_or_create)
                | Q(learning_resource__test_mode=True)
            ).filter(published=True):
                run.published = False
                run.save()
                resource_run_unpublished_actions(run)

        load_run_dependent_values(learning_resource)
        load_topics(learning_resource, topics_data)
        load_offered_by(learning_resource, offered_bys_data)
        load_image(learning_resource, image_data)
        load_departments(learning_resource, department_data)
        load_content_tags(learning_resource, content_tags_data, is_content_file=False)

    update_index(learning_resource, created)
    return learning_resource


def unpublish_resources(resources: QuerySet) -> None:
    """
    Unpublish the published resources of a queryset and remove them from
    search. One already unpublished is left alone, so a prune doesn't requeue
    its removal on every run.
    """
    if is_shadow_run():
        msg = "A shadow run cannot unpublish resources"
        raise OwnershipError(msg)
    for learning_resource in resources.filter(published=True):
        learning_resource.published = False
        learning_resource.save()
        resource_unpublished_actions(learning_resource)


def load_courses(
    etl_source: str, courses_data: list[dict], *, config=CourseLoaderConfig()
) -> list[LearningResource]:
    """
    Load a list of courses

    Args:
        etl_source (str): The ETL source of the course data
        courses_data (list of dict):
            a list of course data values
        config (CourseLoaderConfig):
            configuration on how to load this program

    Returns:
        A list of course LearningResources
    """
    # A shadow run compares the batch with what is stored and loads nothing.
    # The other batch loaders a shadow can reach do the same.
    if is_shadow_run():
        shadow.observe(
            etl_source,
            LearningResourceType.course.name,
            courses_data or [],
            prune=config.prune,
            prune_empty=config.prune_empty,
        )
        return []
    # Backstop: every pipeline checks before it extracts, so this only stops a
    # caller that skipped that check. The other batch loaders do the same.
    if not may_write(etl_source, LearningResourceType.course.name):
        return []

    courses_list = list(courses_data or [])

    courses = [
        course
        for course in [load_course(course, config=config) for course in courses_list]
        if course is not None
    ]

    if (courses or config.prune_empty) and config.prune:
        unpublish_resources(
            LearningResource.objects.filter(
                etl_source=etl_source, resource_type=LearningResourceType.course.name
            ).exclude(
                Q(id__in=[learning_resource.id for learning_resource in courses])
                | Q(test_mode=True)
            )
        )

    return courses


class ProgramLoadResult(NamedTuple):
    """Result of loading a single program."""

    resource: LearningResource | None
    created: bool
    child_programs_data: list[dict]


class LoadedProgramCourse(NamedTuple):
    """A loaded course paired with the explicit child position to assign,
    or None to fall back to the sequential index in load_program.
    """

    position: int | None
    resource: LearningResource


def load_program(
    program_data: dict,
    *,
    config=ProgramLoaderConfig(),
) -> ProgramLoadResult:
    """
    Load the program into the database

    Args:
        program_data (dict):
            a dict of program data values
        config (ProgramLoaderConfig):
            configuration on how to load this program

    Returns:
        ProgramLoadResult with the loaded resource (or None), whether it was
        newly created, and child program data for deferred relationship
        creation in load_programs().
    """
    # pylint: disable=too-many-locals

    courses_data = program_data.pop("courses")
    # Child programs are popped here but handled in a second pass by
    # load_programs(), since the child programs may not be loaded yet.
    child_programs_data = program_data.pop("child_programs", [])
    topics_data = program_data.pop("topics", [])
    offered_by_data = program_data.pop("offered_by", None)
    departments_data = program_data.pop("departments", None)
    image_data = program_data.pop("image", None)
    program_data.setdefault("delivery", [LearningResourceDelivery.online.name])
    runs_data = program_data.get("runs", [])

    with transaction.atomic():
        learning_resource, created = upsert_course_or_program(
            program_data, LearningResourceType.program.name
        )
        if not learning_resource:
            return ProgramLoadResult(
                resource=None, created=False, child_programs_data=[]
            )

        load_topics(learning_resource, topics_data)
        load_image(learning_resource, image_data)
        load_offered_by(learning_resource, offered_by_data)
        load_departments(learning_resource, departments_data)

        Program.objects.get_or_create(learning_resource=learning_resource)

        run_ids_to_update_or_create = [run["run_id"] for run in runs_data]

        for run_data in runs_data:
            load_run(learning_resource, run_data)

        if config.prune:
            # mark runs no longer included here as unpublished
            for run in learning_resource.runs.exclude(
                Q(run_id__in=run_ids_to_update_or_create)
                | Q(learning_resource__test_mode=True)
            ).filter(published=True):
                run.published = False
                run.save()

        load_run_dependent_values(learning_resource)

        loaded_courses: list[LoadedProgramCourse] = []
        for course_data in courses_data:
            # skip courses that don't define a readable_id
            if not course_data.get("readable_id", None):
                continue

            explicit_position = course_data.pop("position", None)
            course_resource = load_course(course_data, config=config.courses)
            if course_resource:
                loaded_courses.append(
                    LoadedProgramCourse(
                        position=explicit_position, resource=course_resource
                    )
                )
        # Replace all children with position-ordered course relationships.
        # Pass 2 in load_programs() will re-create child-program
        # relationships after all programs exist.
        learning_resource.children.all().delete()
        LearningResourceRelationship.objects.bulk_create(
            [
                LearningResourceRelationship(
                    parent=learning_resource,
                    child=loaded.resource,
                    relation_type=LearningResourceRelationTypes.PROGRAM_COURSES,
                    position=(
                        loaded.position if loaded.position is not None else fallback_idx
                    ),
                )
                for fallback_idx, loaded in enumerate(loaded_courses)
            ]
        )

    return ProgramLoadResult(learning_resource, created, child_programs_data)


def _create_child_program_relationships(
    deferred_child_programs: list[tuple[LearningResource, list[dict]]],
) -> None:
    """
    Create child-program relationships for programs loaded in pass 1.

    For each parent, batch-fetches all referenced child resources, then
    uses update_or_create to ensure relation_type stays current if
    display_mode changes between ETL runs. Stale child-program
    relationships (from children no longer in the req_tree) are removed.
    """
    for parent_resource, child_programs_data in deferred_child_programs:
        # Collect valid readable_ids and batch-fetch child resources
        readable_ids = [
            cpd["readable_id"] for cpd in child_programs_data if cpd.get("readable_id")
        ]
        if not readable_ids:
            continue

        child_resources_by_id = {
            lr.readable_id: lr
            for lr in LearningResource.objects.filter(
                readable_id__in=readable_ids,
                resource_type=LearningResourceType.program.name,
                platform__code=parent_resource.platform.code,
            )
        }

        existing_max = parent_resource.children.aggregate(Max("position")).get(
            "position__max"
        )
        explicit_max = max(
            (
                cpd["position"]
                for cpd in child_programs_data
                if cpd.get("position") is not None
            ),
            default=-1,
        )
        next_position = (
            max(existing_max if existing_max is not None else -1, explicit_max) + 1
        )
        kept_child_ids = set()
        for child_program_data in child_programs_data:
            readable_id = child_program_data.get("readable_id")
            if not readable_id:
                log.warning(
                    "Skipping child program relationship with missing readable_id: "
                    "parent=%s",
                    parent_resource.readable_id,
                )
                continue
            child_resource = child_resources_by_id.get(readable_id)
            if not child_resource:
                log.warning(
                    "Skipping child program relationship for parent=%s; "
                    "child readable_id=%s not found",
                    parent_resource.readable_id,
                    readable_id,
                )
                continue
            relation_type = (
                LearningResourceRelationTypes.PROGRAM_COURSES
                if child_program_data.get("display_mode") == "course"
                else LearningResourceRelationTypes.PROGRAM_PROGRAMS
            )
            explicit_position = child_program_data.get("position")
            if explicit_position is not None:
                position = explicit_position
            else:
                position = next_position
                next_position += 1
            _, _created = LearningResourceRelationship.objects.update_or_create(
                parent=parent_resource,
                child=child_resource,
                defaults={
                    "relation_type": relation_type,
                    "position": position,
                },
            )
            kept_child_ids.add(child_resource.id)

        # Remove stale child-program relationships no longer in req_tree.
        # Only delete relationships whose child is a program resource;
        # course relationships are managed by .set() in load_program.
        parent_resource.children.filter(
            child__resource_type=LearningResourceType.program.name,
        ).exclude(child_id__in=kept_child_ids).delete()


def load_programs(
    etl_source: str, programs_data: Iterable[dict], *, config=ProgramLoaderConfig()
) -> list[LearningResource]:
    """
    Load a list of programs.

    This uses a two-pass strategy:
    1. Load each program and its direct course children.
    2. Create deferred child-program relationships once all programs exist.

    For MITx Online data, each deferred child program may map to either
    PROGRAM_PROGRAMS or PROGRAM_COURSES based on child `display_mode`.
    """
    if is_shadow_run():
        shadow.observe(
            etl_source,
            LearningResourceType.program.name,
            programs_data,
            prune=config.prune,
            prune_empty=config.prune_empty,
            # as below, where the source's courses are looked up unless this
            # pipeline owns them
            fetch_courses=config.courses.fetch_only
            or run_mode(etl_source, LearningResourceType.course.name) != RunMode.WRITE,
        )
        return []
    if not may_write(etl_source, LearningResourceType.program.name):
        return []

    if not config.courses.fetch_only and not may_write(
        etl_source, LearningResourceType.course.name
    ):
        # The source's courses belong to another pipeline, so link each program
        # to the courses that pipeline loaded instead of writing them here.
        config = config._replace(courses=config.courses._replace(fetch_only=True))

    # Pass 1: load all programs and their course children
    results: list[ProgramLoadResult] = []
    deferred_child_programs = []
    for program_data in programs_data:
        result = load_program(program_data, config=config)
        results.append(result)
        if result.resource and result.child_programs_data:
            deferred_child_programs.append(
                (result.resource, result.child_programs_data)
            )

    # Pass 2: create child program relationships now that all programs exist
    _create_child_program_relationships(deferred_child_programs)

    # Update search index after all relationships (including pass 2) are created
    for result in results:
        if result.resource:
            update_index(result.resource, result.created)

    programs = [r.resource for r in results if r.resource is not None]
    if (programs or config.prune_empty) and config.prune:
        unpublish_resources(
            LearningResource.objects.filter(
                etl_source=etl_source, resource_type=LearningResourceType.program.name
            ).exclude(id__in=[lr.id for lr in programs])
        )
    return programs


def load_content_file(
    course_run: LearningResourceRun, content_file_data: dict
) -> ContentFile:
    """
    Sync a course run file/page to the database

    Args:
        course_run (LearningResourceRun): a LearningResourceRun for a Course
        content_file_data (dict): File metadata as JSON

    Returns:
        Int: the id of the object that was created or updated
    """
    try:
        content_file_tags = content_file_data.pop("content_tags", [])
        key = content_file_data.get("key")
        try:
            content_file, _ = ContentFile.objects.update_or_create(
                run=course_run, key=key, defaults=content_file_data
            )
        except ContentFile.MultipleObjectsReturned:
            # Celery workers roll concurrently with the migrate job, so this
            # can run against pre-migration duplicates for a few minutes.
            # Collapse to the best row (keep LLM summaries), then retry.
            # Locked so two workers collapsing the same (run, key) agree on
            # one survivor instead of deleting each other's pick.
            with transaction.atomic():
                dupes = list(
                    ContentFile.objects.select_for_update()
                    .filter(run=course_run, key=key)
                    .order_by("id")
                )
                keep = sorted(
                    dupes, key=lambda cf: (bool(cf.summary), cf.updated_on, cf.id)
                )[-1]
                ContentFile.objects.filter(
                    id__in=[cf.id for cf in dupes if cf.id != keep.id]
                ).delete()
                content_file, _ = ContentFile.objects.update_or_create(
                    run=course_run, key=key, defaults=content_file_data
                )
        load_content_tags(content_file, content_file_tags, is_content_file=True)
        return content_file.id  # noqa: TRY300
    except:  # noqa: E722
        log.exception(
            "ERROR syncing course file %s for run %d",
            content_file_data.get("uid", ""),
            course_run.id,
        )


def calculate_completeness(
    run: LearningResourceRun, content_tags: list[list[str]] | None = None
):
    """Calculate the completeness score of an OCW course"""
    ocw_resource = run.learning_resource
    if any(
        coursenum["value"]
        for coursenum in ocw_resource.course.course_numbers
        if coursenum["value"].endswith("SC")
    ):
        # SC courses get an automatic 1.0 score
        new_score = 1.0
    else:
        if content_tags is None:
            content_tags = [
                [tag.name for tag in content_file.content_tags.all()]
                for content_file in run.content_files.only("content_tags")
            ]
        content_keys = CONTENT_TAG_CATEGORIES.values()
        content_tags_dict = dict(zip(content_keys, [0] * len(content_keys)))
        for content_file_tags in content_tags:
            if content_file_tags is None:
                continue
            for content_tag in content_file_tags:
                category = CONTENT_TAG_CATEGORIES.get(content_tag)
                if category:
                    content_tags_dict[category] = content_tags_dict.get(category, 0) + 1
        lecture_video_rating = min(
            content_tags_dict.get(ContentTagCategory.videos.value, 0) / 24, 1.0
        )
        lecture_notes_rating = min(
            content_tags_dict.get(ContentTagCategory.notes.value, 0) / 24, 1.0
        )
        exams_rating = min(
            content_tags_dict.get(ContentTagCategory.exams.value, 0), 1.0
        )
        problem_set_rating = min(
            content_tags_dict.get(ContentTagCategory.problem_sets.value, 0) / 10, 1.0
        )
        log.info(
            "Videos: %.2f, Notes: %.2f, Exams: %.2f Problems/Assignments: %.2f",
            lecture_video_rating,
            lecture_notes_rating,
            exams_rating,
            problem_set_rating,
        )
        new_score = (
            0.4 * lecture_video_rating
            + 0.2 * lecture_notes_rating
            + 0.2 * exams_rating
            + 0.2 * problem_set_rating
        )
    if ocw_resource.completeness != new_score:
        ocw_resource.completeness = new_score
        ocw_resource.save(update_fields=["completeness"])
        update_index(ocw_resource, newly_created=False)
    return new_score


def _unpublish_stale_content_files(
    course_run: LearningResourceRun,
    content_files_ids: list[int],
    failed_keys: list,
) -> None:
    """Unpublish a run's files a load left out, and their direct resources"""
    stale_published_files = ContentFile.objects.filter(
        run=course_run, published=True
    ).exclude(id__in=content_files_ids)
    if failed_keys:
        stale_published_files = stale_published_files.exclude(key__in=failed_keys)
    stale_direct_resource_ids = list(
        stale_published_files.filter(direct_learning_resource__isnull=False)
        .values_list("direct_learning_resource_id", flat=True)
        .distinct()
    )
    stale_published_files.update(published=False)
    if stale_direct_resource_ids:
        LearningResource.objects.filter(
            id__in=stale_direct_resource_ids, published=True
        ).update(published=False)
        for resource in LearningResource.objects.filter(
            id__in=stale_direct_resource_ids
        ):
            update_index(resource, newly_created=False)


def load_content_files(
    course_run: LearningResourceRun,
    content_files_data: list[dict],
    *,
    calc_completeness: bool = False,
    failed_keys: list | None = None,
    prune: bool = True,
) -> list[int]:
    """
    Sync all content files for a course run to database and S3 if not present in DB

    Args:
        course_run (LearningResourceRun): a course run
        content_files_data (list or generator): Details about the content files
        calc_completeness: bool: Whether to calculate the completeness score
        failed_keys: list: caller-owned list of ContentFile keys whose
            extraction failed, mutated in place while content_files_data is
            consumed and extended here with any file that failed to save;
            those records are exempted from the stale/unpublish pass
        prune: bool: Whether to unpublish the run's files content_files_data
            leaves out. False when it may not be the run's complete set.

    Returns:
        list of int: Ids of the ContentFile objects that were created/updated

    """
    # Backstop, as in load_courses: every caller checks before it extracts, so
    # this only stops one that skipped that check.
    if not may_write(course_run.learning_resource.etl_source, CONTENT_FILE):
        return []

    if course_run.learning_resource.resource_type == LearningResourceType.course.name:
        content_files_ids = []
        content_tags = []
        failed_keys = [] if failed_keys is None else failed_keys
        for content_file in content_files_data:
            content_tags.append(content_file.get("content_tags") or [])
            file_id = load_content_file(course_run, content_file)
            if file_id is not None:
                content_files_ids.append(file_id)
            else:
                failed_keys.append(content_file.get("key"))

        if not content_files_ids:
            log.error(
                "No content files were ingested for run %s from archive payload; "
                "preserving existing content files",
                course_run.run_id,
            )
            return content_files_ids

        if prune:
            _unpublish_stale_content_files(course_run, content_files_ids, failed_keys)

        if calc_completeness:
            calculate_completeness(course_run, content_tags=content_tags)
        content_files_loaded_actions(run=course_run)

        return content_files_ids
    return None


UNIT_EXTERNAL_ID_MAX_LENGTH = Unit._meta.get_field("external_id").max_length  # noqa: SLF001
UNIT_TITLE_MAX_LENGTH = Unit._meta.get_field("title").max_length  # noqa: SLF001
UNIT_URL_MAX_LENGTH = Unit._meta.get_field("url").max_length  # noqa: SLF001


def load_course_units(
    run: LearningResourceRun,
    units_data: list[dict],
    *,
    failed_keys: Collection[str] = (),
) -> list[int]:
    """
    Replace a run's units with the ones built from its latest archive.

    A unit that links no published file is dropped, except the context unit
    and a unit the run already has whose files include one that failed to
    extract: it is kept, with whatever links remain, so the unit doesn't leave
    the course until that file next loads.

    Args:
        run (LearningResourceRun): the run the units belong to
        units_data (list of dict): units as returned by OlxArchive.units. Empty
            means the outline could not be read, and the run's units are kept,
            minus their links to files no longer published
        failed_keys (collection of str): keys of the run's files whose text
            failed to extract in this load

    Returns:
        list of int: ids of the run's units after the load
    """
    if not units_data:
        UnitContentFile.objects.filter(
            unit__run=run, content_file__published=False
        ).delete()
        return list(run.units.values_list("id", flat=True))
    file_ids = dict(
        ContentFile.objects.filter(run=run, published=True).values_list("key", "id")
    )
    failed_keys = set(failed_keys)
    existing_ids = (
        set(run.units.values_list("external_id", flat=True)) if failed_keys else set()
    )
    units = []
    unit_links = []
    seen = set()
    position = 0
    for unit_data in units_data:
        links = {
            file_ids[key]: relation
            for key, relation in unit_data["content_files"].items()
            if key in file_ids
        }
        external_id = unit_data["external_id"]
        kept_for_failed_files = (
            external_id in existing_ids
            and not failed_keys.isdisjoint(unit_data["content_files"])
        )
        # a block in two places of the outline keeps its first
        if (
            not links
            and unit_data["kind"] != Unit.Kind.CONTEXT
            and not kept_for_failed_files
        ) or external_id in seen:
            continue
        if len(external_id) > UNIT_EXTERNAL_ID_MAX_LENGTH:
            # cut, it could match another unit's id
            log.warning("Unit id too long, skipping: %s", external_id)
            continue
        seen.add(external_id)
        url = unit_data.get("url") or ""
        is_ordered = unit_data["kind"] == Unit.Kind.UNIT
        units.append(
            Unit(
                run=run,
                external_id=external_id,
                kind=unit_data["kind"],
                title=unit_data["title"][:UNIT_TITLE_MAX_LENGTH],
                # a cut url would be broken
                url=url if len(url) <= UNIT_URL_MAX_LENGTH else "",
                position=position if is_ordered else None,
            )
        )
        unit_links.append((links, is_ordered))
        position += is_ordered
    with transaction.atomic():
        # an upsert on the run's external ids keeps each unit's id across loads
        Unit.objects.bulk_create(
            units,
            update_conflicts=True,
            unique_fields=["run", "external_id"],
            update_fields=["kind", "title", "url", "position", "updated_on"],
        )
        unit_ids = [unit.id for unit in units]
        run.units.exclude(id__in=unit_ids).delete()
        UnitContentFile.objects.filter(unit__run=run).delete()
        UnitContentFile.objects.bulk_create(
            UnitContentFile(
                unit=unit,
                content_file_id=file_id,
                relation=relation,
                position=position_in_unit if is_ordered else None,
            )
            for unit, (links, is_ordered) in zip(units, unit_links, strict=True)
            for position_in_unit, (file_id, relation) in enumerate(links.items())
        )
    return unit_ids


# a problem's description: its text, up to this many characters
PRACTICE_PROBLEM_DESCRIPTION_CHARS = 1000


# OCW's tags for files of solutions
SOLUTION_TAGS = frozenset(
    {"Exam Solutions", "Exams Solutions", "Problem Set Solutions"}
)


def _question_file_problems(
    course_run: LearningResourceRun, problem_tags: frozenset[str]
) -> list[ParsedProblem]:
    """
    Return the problems of a run's problem sets and exams, leaving out files that
    also hold solutions

    Args:
        course_run (LearningResourceRun): the run
        problem_tags (frozenset of str): the tags of files with problems
    """
    contents = (
        course_run.content_files.visible()
        .filter(
            file_extension__iexact=".pdf",
            content_tags__name__in=problem_tags,
        )
        .exclude(content_type=CONTENT_TYPE_PAGE)
        .exclude(
            id__in=course_run.content_files.filter(
                content_tags__name__in=SOLUTION_TAGS
            ).values("id")
        )
        .distinct()
        .values_list("content", flat=True)
    )
    documents = [parse_structured_problems(content) for content in contents]
    return [
        problem for document in documents if document for problem in document.problems
    ]


def load_learning_materials(
    course_run: LearningResourceRun,
    content_file_ids: list[int],
):
    """
    Create learning material objects from ocw content files.

    With CREATE_HIDDEN_OCW_LEARNING_MATERIALS, a converted problem set or exam
    PDF ("Practice & Assignment" tags) becomes a learning material per problem
    instead of one for the whole file; a file with no problems read from it
    becomes none.
    """
    # solutions files restate the problems of their problem set or exam, which
    # solutions files restate the problems of their problem set or exam, which
    # are read from that file instead. A file also tagged as the problem set may
    # hold both, so the problems that no other file has are read from it.
    material_ids = []
    if settings.CREATE_HIDDEN_OCW_LEARNING_MATERIALS:
        promoted_ocw_file_types = set(OCW_COURSE_CONTENT_CATEGORY_MAPPING.keys())
        practice_problem_tags = frozenset(
            tag
            for tag, category in OCW_COURSE_CONTENT_CATEGORY_MAPPING.items()
            if category == OCW_CONTENT_CATEGORY_PRACTICE_AND_ASSIGNMENT
        )
    else:
        promoted_ocw_file_types = set(OCW_VISIBLE_TAGS)
        practice_problem_tags = frozenset()

    content_files = (
        ContentFile.objects.filter(id__in=content_file_ids)
        .select_related("direct_learning_resource")
        .prefetch_related("content_tags")
    )
    question_problems = _question_file_problems(course_run, practice_problem_tags)

    for content_file in content_files:
        tag_names = {tag.name for tag in content_file.content_tags.all()}
        learning_material_tags = tag_names & promoted_ocw_file_types
        problem_tags = learning_material_tags & practice_problem_tags
        whole_file_tags = learning_material_tags - practice_problem_tags
        problems = (
            parse_structured_problems(content_file.content)
            if problem_tags - SOLUTION_TAGS
            and content_file.content_type != CONTENT_TYPE_PAGE
            and (content_file.file_extension or "").lower() == ".pdf"
            else None
        )
        if problems and tag_names & SOLUTION_TAGS:
            problems.problems = without_repeats(problems.problems, question_problems)
        if problems and problems.problems:
            material_ids.extend(
                load_practice_problems(course_run, content_file, problem_tags, problems)
            )
        if content_file.content_type != CONTENT_TYPE_PAGE and whole_file_tags:
            material_ids.append(
                load_learning_material(course_run, content_file, whole_file_tags)
            )

        # OCW lecture videos combine youtube and ocw data and are
        # managed through a separate process
        elif (
            content_file.direct_learning_resource
            and content_file.direct_learning_resource.resource_type
            == LearningResourceType.video.name
        ):
            material_ids.append(content_file.direct_learning_resource.id)
        elif content_file.direct_learning_resource:
            direct_resource = content_file.direct_learning_resource
            direct_resource.published = False
            direct_resource.save()
            content_file.direct_learning_resource = None
            content_file.save()
            update_index(direct_resource, newly_created=False)

    unpublish_stale_practice_problems(course_run, content_file_ids, material_ids)
    course_run.learning_resource.resources.set(
        LearningResource.objects.filter(id__in=material_ids).only("id"),
        through_defaults={
            "relation_type": LearningResourceRelationTypes.COURSE_LEARNING_MATERIALS
        },
    )


def _practice_problem_description(statement: str, parts: list[str]) -> str:
    """Return the problem's text for search and cards, cut at a word"""
    text = " ".join(" ".join([statement, *parts]).split())
    if len(text) <= PRACTICE_PROBLEM_DESCRIPTION_CHARS:
        return text
    return text[:PRACTICE_PROBLEM_DESCRIPTION_CHARS].rsplit(" ", 1)[0] + "…"


def _assessed_practice_problem(
    problem: ParsedProblem,
    document: ParsedDocument,
    content_file: ContentFile,
    lookup: dict,
    course_title: str,
) -> PracticeProblem:
    """
    Return a parsed problem's new or existing PracticeProblem, updated and
    assessed but not saved

    Args:
        problem (ParsedProblem): the problem
        document (ParsedDocument): the document it is from
        content_file (ContentFile): the document's file
        lookup (dict): the fields that identify the problem's learning resource
        course_title (str): the title of the course it is from
    """
    practice_problem = (
        PracticeProblem.objects.filter(
            **{f"learning_resource__{key}": value for key, value in lookup.items()}
        ).first()
        or PracticeProblem()
    )
    practice_problem.content_file = content_file
    practice_problem.node_id = problem.node_id
    practice_problem.number = problem.number
    practice_problem.document_title = (document.title or content_file.title or "")[:256]
    practice_problem.statement = problem.statement
    practice_problem.context = problem.context
    practice_problem.parts = [
        {"label": part.label, "body": part.body} for part in problem.parts
    ]
    practice_problem.solution = problem.solution
    practice_problem.pages = problem.pages
    practice_problem.topics = [topic[:256] for topic in problem.topics]
    practice_problem.points = problem.points[:64]
    assess_problem(practice_problem, course_title)
    return practice_problem


def _queue_concept_tagging(
    practice_problems: list[PracticeProblem], course_title: str
) -> None:
    """Queue the problems whose concepts are out of date to be tagged"""
    untagged_ids = [
        problem.id
        for problem in practice_problems
        if problem.concepts_checksum != concepts_checksum(problem, course_title)
    ]
    if untagged_ids:
        from learning_resources.tasks import tag_practice_problem_concepts

        transaction.on_commit(lambda: tag_practice_problem_concepts.delay(untagged_ids))


def load_practice_problems(
    course_run: LearningResourceRun,
    content_file: ContentFile,
    learning_material_tags: set[str],
    document: ParsedDocument,
) -> list[int]:
    """
    Create or update a "Practice & Assignment" learning material for each
    problem read from a content file's structured markdown

    A problem judged unlikely to stand on its own, or to have a cut-off figure,
    is stored unpublished with the answers, so it isn't asked about again.

    Returns:
        list[int]: the ids of the published problems' learning resources
    """
    run_resource = course_run.learning_resource
    resource_ids = []
    published_problems = []
    used_ids = set()
    for problem in document.problems:
        # problems are identified by their printed number (and, when numbering
        # restarts, their section), so a file converted again keeps its
        # problems' ids (and their places in user lists)
        suffix = f"problem-{problem.number}" if problem.number else problem.node_id
        if suffix in used_ids and problem.number and problem.section:
            suffix = f"problem-{slugify(problem.section)}-{problem.number}"
        if suffix in used_ids:
            suffix = f"{suffix}-{problem.node_id}"
        used_ids.add(suffix)
        title = problem.display_title
        if not problem.friendly_title and content_file.title:
            title = f"{content_file.title}: {title}"
        url = content_file.url
        if url and problem.pages:
            url = f"{url}#page={problem.pages[0]}"

        lookup = {
            "readable_id": f"{course_run.run_id}-{content_file.key}#{suffix}",
            "platform": run_resource.platform,
            "resource_type": LearningResourceType.document.name,
        }
        # assessed before the transaction, which a model call would hold open
        practice_problem = _assessed_practice_problem(
            problem, document, content_file, lookup, run_resource.title
        )
        rejected = rejection_reason(practice_problem)
        published = rejected is None
        if rejected:
            log.info(
                "Not publishing practice problem %s: %s",
                lookup["readable_id"],
                rejected,
            )

        with transaction.atomic():
            learning_resource, created = LearningResource.objects.update_or_create(
                **lookup,
                defaults={
                    "title": title[:256],
                    "description": _practice_problem_description(
                        problem.statement, [part.body for part in problem.parts]
                    ),
                    "url": url,
                    "etl_source": run_resource.etl_source,
                    "offered_by": run_resource.offered_by,
                    "published": published,
                    "resource_category": OCW_CONTENT_CATEGORY_PRACTICE_AND_ASSIGNMENT,
                },
            )
            practice_problem.learning_resource = learning_resource
            practice_problem.save()
            load_content_tags(
                learning_resource, learning_material_tags, is_content_file=False
            )
            # the problem's own figure, else none: cards show the problem's
            # details instead of a generic image
            load_image(learning_resource, problem.figure)
        if not load_model_topics(learning_resource, created=created):
            continue

        update_index(learning_resource, created)
        if published:
            resource_ids.append(learning_resource.id)
            published_problems.append(practice_problem)

    _queue_concept_tagging(published_problems, run_resource.title)

    # the file is shown as its problems, not as a whole
    if content_file.direct_learning_resource_id:
        whole_file = content_file.direct_learning_resource
        content_file.direct_learning_resource = None
        content_file.save()
        if whole_file.resource_type != LearningResourceType.video.name:
            whole_file.published = False
            whole_file.save()
            update_index(whole_file, newly_created=False)
    return resource_ids


def unpublish_stale_practice_problems(
    course_run: LearningResourceRun,
    content_file_ids: list[int],
    material_ids: list[int],
):
    """
    Unpublish the run's practice problems that were not loaded again: their
    file is gone, was converted again without them, or is no longer promoted.
    A file left out of content_file_ids but still published failed to load,
    and keeps its problems, as _unpublish_stale_content_files keeps the file.
    """
    stale = (
        LearningResource.objects.filter(
            practice_problem__content_file__run=course_run, published=True
        )
        .exclude(id__in=material_ids)
        .exclude(
            Q(practice_problem__content_file__published=True)
            & ~Q(practice_problem__content_file_id__in=content_file_ids)
        )
    )
    for learning_resource in stale:
        learning_resource.published = False
        learning_resource.save()
        update_index(learning_resource, newly_created=False)


def load_learning_material(
    course_run: LearningResourceRun,
    content_file: ContentFile,
    learning_material_tags: set[str],
):
    """
    Create learning material object from ocw content file
    """

    resource_categories = {
        OCW_COURSE_CONTENT_CATEGORY_MAPPING[tag] for tag in learning_material_tags
    }
    resource_categories = sorted(resource_categories)
    resource_category = resource_categories[0]

    with transaction.atomic():
        resource_type = LearningResourceType.document.name
        learning_resource, created = LearningResource.objects.update_or_create(
            readable_id=f"{course_run.run_id}-{content_file.key}",
            platform=course_run.learning_resource.platform,
            defaults={
                "resource_type": resource_type,
                "title": content_file.title,
                "url": content_file.url,
                "etl_source": course_run.learning_resource.etl_source,
                "offered_by": course_run.learning_resource.offered_by,
                "published": True,
                "resource_category": resource_category,
            },
        )
        load_content_tags(
            learning_resource, learning_material_tags, is_content_file=False
        )

        if content_file.image_src:
            load_image(learning_resource, {"url": content_file.image_src})

        content_file.direct_learning_resource = learning_resource
        content_file.save()

    # OCW gives learning materials such as open textbooks no topics
    if load_model_topics(learning_resource, created=created):
        update_index(learning_resource, created)

    return learning_resource.id


def load_problem_file(
    course_run: LearningResourceRun, problem_file_data: dict
) -> ContentFile:
    """
    Sync a tutorbot problem to the database

    Args:
        course_run (LearningResourceRun): a LearningResourceRun for a Course
        problem_file_data (dict): File metadata as JSON

    Returns:
        Int: the id of the object that was created or updated
    """
    try:
        problem_file, _ = TutorProblemFile.objects.update_or_create(
            run=course_run,
            source_path=problem_file_data.get("source_path"),
            defaults=problem_file_data,
        )
        return problem_file.id  # noqa: TRY300
    except:  # noqa: E722
        log.exception(
            "ERROR syncing problem file  %s for run %d",
            problem_file_data.get("source_path", ""),
            course_run.id,
        )


def load_problem_files(
    course_run: LearningResourceRun,
    problem_files_data: list[dict],
    *,
    failed_source_paths: list | None = None,
) -> list[int]:
    """
    Sync all problem files for canvas course

    Args:
        course_run (LearningResourceRun): a course run
        problem_files_data (list or generator): Details about the problem files
        failed_source_paths (list): caller-owned list of source paths whose
            extraction failed, mutated in place while problem_files_data is
            consumed; those records are retained rather than deleted as orphans

    Returns:
        list of int: Ids of the TutorProblemFile objects that were created/updated

    """
    problem_files_ids = [
        load_problem_file(course_run, problem_file)
        for problem_file in problem_files_data
    ]
    deletable = TutorProblemFile.objects.filter(run=course_run).exclude(
        id__in=problem_files_ids
    )
    if failed_source_paths:
        deletable = deletable.exclude(source_path__in=failed_source_paths)
    for file in deletable.all():
        file.delete()

    return problem_files_ids


def load_podcast_episode(episode_data: dict) -> LearningResource | None:
    """
    Load a podcast_episode into the database
    Args:
        episode_data (dict): data for the episode
        config (PodcastLoaderConfig):
            configuration for this loader

    Returns:
        LearningResource: Podcast episode resource object that was created/updated,
        or None if it was deleted while it was being loaded
    """
    readable_id = episode_data.pop("readable_id")
    topics_data = episode_data.pop("topics", [])
    offered_bys_data = episode_data.pop("offered_by", {})
    image_data = episode_data.pop("image", {})
    departments_data = episode_data.pop("departments", [])
    episode_data["resource_category"] = LearningResourceType.podcast_episode.value

    episode_model_data = episode_data.pop("podcast_episode", {})

    with transaction.atomic():
        learning_resource, created = LearningResource.objects.update_or_create(
            readable_id=readable_id,
            platform=LearningResourcePlatform.objects.get(
                code=PlatformType.podcast.name
            ),
            defaults=episode_data,
        )

        PodcastEpisode.objects.update_or_create(
            learning_resource=learning_resource, defaults=episode_model_data
        )
    load_image(learning_resource, image_data)
    load_offered_by(learning_resource, offered_bys_data)
    load_departments(learning_resource, departments_data)
    # an episode gets its own topics, the podcast's if the model picks none
    if not load_model_topics(learning_resource, created=created, fallback=topics_data):
        return None

    update_index(learning_resource, created)

    return learning_resource


def load_podcast(podcast_data: dict) -> LearningResource | None:
    """
    Load a single podcast

    Arg:
        podcast_data (dict):
            the normalized podcast data
        config (PodcastLoaderConfig):
            configuration for this loader
    Returns:
        LearningResource | None:
            the updated or created podcast resource, or None if the feed
            has no episodes (an existing podcast and its episodes get
            unpublished) or the podcast was deleted while it was being tagged
    """
    readable_id = podcast_data.pop("readable_id")
    episodes_data = list(podcast_data.pop("episodes", []))
    if not episodes_data:
        existing_resource = LearningResource.objects.filter(
            readable_id=readable_id,
            resource_type=LearningResourceType.podcast.name,
            platform__code=PlatformType.podcast.name,
            published=True,
        ).first()
        if existing_resource:
            existing_resource.published = False
            existing_resource.save()
            update_index(existing_resource, newly_created=False)
            episode_ids = list(
                existing_resource.children.filter(
                    relation_type=LearningResourceRelationTypes.PODCAST_EPISODES.value
                ).values_list("child__id", flat=True)
            )
            LearningResource.objects.filter(id__in=episode_ids).update(published=False)
            bulk_resources_unpublished_actions(
                episode_ids, LearningResourceType.podcast_episode.name
            )
        return None
    topics_data = podcast_data.pop("topics", [])
    offered_by_data = podcast_data.pop("offered_by", None)
    image_data = podcast_data.pop("image", {})
    podcast_model_data = podcast_data.pop("podcast", {})
    departments_data = podcast_data.pop("departments", [])
    podcast_data["resource_category"] = LearningResourceType.podcast.value
    with transaction.atomic():
        learning_resource, created = LearningResource.objects.update_or_create(
            readable_id=readable_id,
            platform=LearningResourcePlatform.objects.get(
                code=PlatformType.podcast.name
            ),
            defaults=podcast_data,
        )
        Podcast.objects.update_or_create(
            learning_resource=learning_resource, defaults=podcast_model_data
        )
        load_image(learning_resource, image_data)
        if topics_data:
            load_topics(learning_resource, topics_data)
        load_offered_by(learning_resource, offered_by_data)
        load_departments(learning_resource, departments_data)
    # a podcast without configured topics gets them from the decision model
    if not topics_data and not load_model_topics(learning_resource, created=created):
        return None

    episode_ids = []
    if learning_resource.published:
        for episode_data in episodes_data:
            episode = load_podcast_episode(episode_data)
            if episode:
                episode_ids.append(episode.id)

        unpublished_episode_ids = (
            learning_resource.children.filter(
                relation_type=LearningResourceRelationTypes.PODCAST_EPISODES.value,
            )
            .exclude(child__id__in=episode_ids)
            .values_list("child__id", flat=True)
        )
        LearningResource.objects.filter(id__in=unpublished_episode_ids).update(
            published=False
        )
        bulk_resources_unpublished_actions(
            unpublished_episode_ids,
            LearningResourceType.podcast_episode.name,
        )
        episode_ids.extend(unpublished_episode_ids)
        learning_resource.resources.set(
            episode_ids,
            through_defaults={
                "relation_type": LearningResourceRelationTypes.PODCAST_EPISODES,
            },
        )

    update_index(learning_resource, created)

    return learning_resource


def load_podcasts(
    podcasts_data: list[dict], tracked_ids: list[str]
) -> list[LearningResource]:
    """
    Load a list of podcasts

    Args:
        podcasts_data (iter of dict): iterable of podcast data
        tracked_ids (list of str): readable ids of every configured feed.
            Podcasts outside this list are the ones we no longer track; a
            podcast in it keeps its data even if this run couldn't fetch or
            parse its feed.

    Returns:
        list of LearningResources:
            list of the loaded podcast resources
    """
    if is_shadow_run():
        # fail the shadow where the owner's load would fail
        if not tracked_ids:
            msg = "No podcasts to track, the load would unpublish every podcast"
            raise ExtractException(msg)
        shadow.observe_podcasts(podcasts_data, tracked_ids)
        return []
    if not may_write(
        ETLSource.podcast.name,
        [LearningResourceType.podcast.name, LearningResourceType.podcast_episode.name],
    ):
        return []

    podcast_resources = []

    for podcast_data in podcasts_data:
        readable_id = podcast_data["readable_id"]
        try:
            podcast_resource = load_podcast(podcast_data)
        except ExtractException:
            log.exception("Error with extracted podcast: podcast_id=%s", readable_id)
        else:
            if podcast_resource:
                podcast_resources.append(podcast_resource)

    if not tracked_ids:
        msg = "No podcasts to track, refusing to unpublish every podcast"
        raise ExtractException(msg)

    # unpublish the podcasts and episodes we're no longer tracking
    unpublished_podcasts = LearningResource.objects.filter(
        resource_type=LearningResourceType.podcast.name
    ).exclude(readable_id__in=tracked_ids)
    unpublished_podcasts.update(published=False)
    bulk_resources_unpublished_actions(
        unpublished_podcasts.values_list("id", flat=True),
        LearningResourceType.podcast.name,
    )
    unpublished_episodes = LearningResource.objects.filter(
        resource_type=LearningResourceType.podcast_episode.name
    ).exclude(parents__parent__readable_id__in=tracked_ids)
    unpublished_episodes.update(published=False)
    bulk_resources_unpublished_actions(
        unpublished_episodes.values_list("id", flat=True),
        LearningResourceType.podcast_episode.name,
    )
    return podcast_resources


def load_video(video_data: dict) -> LearningResource | None:
    """
    Load a video into the database

    Args:
        video_data (dict): the video data

    Returns:
        LearningResource: the created or updated video resource

    """
    learning_resource, created, has_topics = _write_video(video_data)
    if not has_topics and not load_model_topics(learning_resource, created=created):
        return None
    update_index(learning_resource, created)
    return learning_resource


def _write_video(video_data: dict) -> tuple[LearningResource, bool, bool]:
    """
    Write a video to the database without updating the search index, for a
    caller that has more to write before the video's index document is right.
    A video without source topics is left for the caller to tag with
    load_model_topics, once outside any transaction.

    Returns:
        tuple: the video resource, whether it was created, and whether it got
        topics from the source
    """
    readable_id = video_data.pop("readable_id")
    platform = video_data.pop("platform")
    topics_data = video_data.pop("topics", None)
    offered_by_data = video_data.pop("offered_by", None)
    video_fields = video_data.pop("video", {})
    image_data = video_data.pop("image", None)
    video_data.setdefault("resource_category", LearningResourceType.video.value)
    video_data.pop("youtube_id", None)

    with transaction.atomic():
        (
            learning_resource,
            created,
        ) = LearningResource.objects.update_or_create(
            platform=LearningResourcePlatform.objects.get(code=platform),
            readable_id=readable_id,
            resource_type=LearningResourceType.video.name,
            defaults=video_data,
        )
        Video.objects.update_or_create(
            learning_resource=learning_resource, defaults=video_fields
        )
        load_image(learning_resource, image_data)
        if topics_data:
            load_topics(learning_resource, topics_data)
        load_offered_by(learning_resource, offered_by_data)

    return learning_resource, created, bool(topics_data)


def load_video_with_content_file(
    youtube_video_data: dict, content_file: ContentFile
) -> LearningResource | None:
    """
    Load a video into the database

    Args:
        youtube_video_data (dict): the video data
        content_file (ContentFile): the content file that matches the youtube id

    Returns:
        LearningResource: the created or updated video resource, or None if
        it was deleted while it was being loaded
    """

    video_data = youtube_video_data.copy()
    readable_id = video_data.pop("readable_id")
    video_fields = {**video_data.pop("video", {}), "license": content_file.license}
    image_data = video_data.pop("image", None)
    video_data["resource_category"] = LearningResourceType.video.value
    video_data.pop("youtube_id", None)
    video_data.pop("offered_by", None)
    video_data.pop("platform", None)

    # combine youtube data with content file data.
    video_data["url"] = content_file.url
    video_data["title"] = content_file.title
    video_data["description"] = content_file.description

    if content_file.content_tags.filter(name=OCW_INSTRUCTOR_INSIGHTS_TAG).exists():
        video_data["resource_category"] = LearningResourceType.video.value
    else:
        video_data["resource_category"] = OCW_CONTENT_CATEGORY_LECTURE_VIDEOS

    with transaction.atomic():
        (
            learning_resource,
            created,
        ) = LearningResource.objects.update_or_create(
            readable_id=readable_id,
            resource_type=LearningResourceType.video.name,
            etl_source=video_data["etl_source"],
            defaults=video_data,
        )
        Video.objects.update_or_create(
            learning_resource=learning_resource, defaults=video_fields
        )
        load_image(learning_resource, image_data)
        parent_resource = content_file.run.learning_resource
        learning_resource.offered_by = parent_resource.offered_by
        learning_resource.platform = parent_resource.platform
        learning_resource.save()

        content_file.direct_learning_resource = learning_resource
        content_file.save()

        parent_resource.resources.add(
            learning_resource,
            through_defaults={
                "relation_type": (
                    LearningResourceRelationTypes.COURSE_LEARNING_MATERIALS
                ),
            },
        )
    # a lecture video gets its own topics, its course's if the model picks none
    if not load_model_topics(
        learning_resource,
        created=created,
        # a QuerySet, so the course's topics are read only if they are needed
        fallback=parent_resource.topics.values("name"),
    ):
        return None

    update_index(learning_resource, created)

    return learning_resource


def load_videos(videos_data: iter) -> list[LearningResource]:
    """
    Load a list of videos into the database

    Args:
        videos_data (iter of dict): iterable of the video data

    Returns:
        list of Video:
            the list of loaded videos
    """

    # a video deleted while it was being loaded is left out
    return [video for video in (load_video(data) for data in videos_data) if video]


def load_document(document_data: dict) -> LearningResource | None:
    """
    Load a single document into the database

    Args:
        document_data (dict): the document data

    Returns:
        LearningResource: the created or updated document resource
    """
    readable_id = document_data.get("readable_id")
    topics_data = document_data.pop("topics")
    offered_by_data = document_data.pop("offered_by", None)
    image_url = document_data.pop("image")
    platform_code = document_data.pop("platform")
    platform = LearningResourcePlatform.objects.get(code=platform_code)
    with transaction.atomic():
        (
            learning_resource,
            created,
        ) = LearningResource.objects.update_or_create(
            platform=platform,
            readable_id=readable_id,
            resource_type=LearningResourceType.document.name,
            defaults=document_data,
        )
        load_image(learning_resource, image_url)
        if topics_data:
            load_topics(learning_resource, topics_data)
        load_offered_by(learning_resource, offered_by_data)
    if not topics_data and not load_model_topics(learning_resource, created=created):
        return None
    update_index(learning_resource, created)
    return learning_resource


def load_documents(
    etl_source: ETLSource, documents_data: iter
) -> list[LearningResource]:
    """
    Load a list of documents into the database

    Args:
            etl_source (ETLSource): the ETL source of the document data
        documents_data (iter of dict): iterable of the document data

    Returns:
        list of LearningResource:
            the list of loaded documents
    """
    if is_shadow_run():
        shadow.observe(
            etl_source, LearningResourceType.document.name, documents_data, prune=True
        )
        return []
    if not may_write(etl_source, LearningResourceType.document.name):
        return []

    document_resources = []
    for document_data in documents_data:
        try:
            document_resource = load_document(document_data)
        except ExtractException:
            log.exception(
                "Error with extracted document: document_id=%s",
                document_data.get("readable_id"),
            )
        else:
            if document_resource:
                document_resources.append(document_resource)
    # unpublish documents that no longer exist
    unpublished_document_ids = list(
        LearningResource.objects.filter(
            resource_type=LearningResourceType.document.name,
            etl_source=etl_source,
            published=True,
        )
        .exclude(id__in=[resource.id for resource in document_resources])
        .values_list("id", flat=True)
    )
    LearningResource.objects.filter(id__in=unpublished_document_ids).update(
        published=False
    )
    bulk_resources_unpublished_actions(
        unpublished_document_ids,
        LearningResourceType.document.name,
    )
    return document_resources


def _upsert_ovs_playlist_from_collection(collection_data: dict) -> LearningResource:
    """Upsert an OVS collection as a video_playlist LearningResource."""
    from learning_resources.etl.ovs import transform_collection

    playlist_data = transform_collection(collection_data)
    playlist_id = playlist_data.pop("playlist_id")
    platform_code = playlist_data.pop("platform")
    playlist_data["resource_category"] = LearningResourceType.video_playlist.value
    channel, _ = VideoChannel.objects.get_or_create(
        channel_id="ovs",
        defaults={
            "title": "ODL Video Service",
            "etl_source": ETLSource.ovs.name,
            "published": True,
        },
    )
    playlist, _ = LearningResource.objects.update_or_create(
        readable_id=playlist_id,
        resource_type=LearningResourceType.video_playlist.name,
        platform=LearningResourcePlatform.objects.get(code=platform_code),
        defaults=playlist_data,
    )
    VideoPlaylist.objects.update_or_create(
        learning_resource=playlist, defaults={"channel": channel}
    )
    return playlist


def prune_ovs_playlists(playlist_ids: list[int]) -> list[int]:
    """
    Unpublish the given OVS playlists that have no published videos left, and
    reindex the rest.

    The webhook sees one video at a time, so it only checks the playlists that
    video just left.

    Returns:
        list[int]: the ids of the playlists it unpublished
    """
    playlists = LearningResource.objects.filter(id__in=playlist_ids)
    with transaction.atomic():
        # A push holds its playlist's row until it commits, so waiting for the
        # lock here means a video that push adds counts in the check below.
        list(playlists.select_for_update().order_by("id").values_list("id"))
        with_videos = LearningResourceRelationship.objects.filter(
            parent_id__in=playlist_ids,
            relation_type=LearningResourceRelationTypes.PLAYLIST_VIDEOS.value,
            child__published=True,
        ).values("parent_id")
        empty_playlists = playlists.filter(published=True).exclude(id__in=with_videos)
        empty_playlist_ids = list(empty_playlists.values_list("id", flat=True))
        # Not empty_playlists: removing a video doesn't take the playlist lock,
        # so its subquery could now match a playlist the hooks below won't see.
        playlists.filter(id__in=empty_playlist_ids).update(published=False)
    if empty_playlist_ids:
        bulk_resources_unpublished_actions(
            empty_playlist_ids, LearningResourceType.video_playlist.name
        )
    for playlist in playlists.filter(published=True):
        update_index(playlist, newly_created=False)
    return empty_playlist_ids


def unpublish_empty_ovs_playlists(*, allow_mass_unpublish: bool = False) -> list[int]:
    """
    Unpublish every published OVS playlist that has no published video.

    The webhook prunes a playlist after the relationship change commits, so a
    failure between the two leaves an empty playlist published that no retry
    finds, and the same goes for a deleted video. This catches those. OVS
    playlists carry no etl_source, so they're matched on platform.

    Up to OVS_PLAYLIST_SWEEP_UNPUBLISH_FLOOR playlists are unpublished even
    when that is over MAX_UNPUBLISH_SHARE, because with few OVS playlists the
    share alone would refuse one. Above the floor the share applies.

    Args:
        allow_mass_unpublish (bool): skip the floor and share checks

    Returns:
        list[int]: the ids of the playlists it unpublished

    Raises:
        ExtractException: if that is more than both the floor and
            MAX_UNPUBLISH_SHARE of the published OVS playlists, and
            allow_mass_unpublish is False
    """
    published = LearningResource.objects.filter(
        resource_type=LearningResourceType.video_playlist.name,
        platform__code=PlatformType.ovs.name,
        published=True,
    )
    with_videos = LearningResourceRelationship.objects.filter(
        relation_type=LearningResourceRelationTypes.PLAYLIST_VIDEOS.value,
        child__published=True,
    ).values("parent_id")
    empty_ids = list(
        published.exclude(id__in=with_videos)
        .order_by("id")
        .values_list("id", flat=True)
    )
    if not empty_ids:
        return []
    published_count = published.count()
    floor = settings.OVS_PLAYLIST_SWEEP_UNPUBLISH_FLOOR
    if not allow_mass_unpublish and len(empty_ids) > max(
        floor, published_count * MAX_UNPUBLISH_SHARE
    ):
        msg = (
            f"Refusing to sweep: {len(empty_ids)} of {published_count} published "
            f"OVS playlists have no published video, over both the floor of "
            f"{floor} and the {MAX_UNPUBLISH_SHARE:.0%} limit: {empty_ids}. If "
            "they really are empty, rerun with allow_mass_unpublish=True."
        )
        raise ExtractException(msg)
    # prune_ovs_playlists checks again under the lock, so a playlist a push has
    # just added a video to is reindexed rather than unpublished
    unpublished_ids = prune_ovs_playlists(empty_ids)
    log.info(
        "Unpublished %d OVS playlists with no published video: %s",
        len(unpublished_ids),
        unpublished_ids,
    )
    return unpublished_ids


def load_ovs_video_from_webhook(video_payload: dict) -> LearningResource | None:
    """
    Upsert a single OVS video and its collection-as-playlist from a webhook payload.

    A video that OVS moved to another collection leaves its old playlist. The
    video is indexed last, after its relationships commit and its old playlists
    are pruned, so its document has the new playlist, and an index failure
    leaves only the reindex for the sender's retry.
    `video_payload` is one result dict from the OVS public videos API. Returns the
    video LearningResource, or None if the payload has no usable streaming source
    or the video was deleted while it was being tagged.
    """
    from learning_resources.etl.ovs import transform_video

    video_data = transform_video(video_payload)
    if video_data is None:
        return None
    collection = video_payload.get("collection") or {}

    with transaction.atomic():
        playlist = (
            _upsert_ovs_playlist_from_collection(collection)
            if collection.get("key")
            else None
        )
        video, created, has_topics = _write_video(video_data)
        if playlist:
            LearningResourceRelationship.objects.update_or_create(
                parent=playlist,
                child=video,
                relation_type=LearningResourceRelationTypes.PLAYLIST_VIDEOS.value,
            )
        old_relationships = LearningResourceRelationship.objects.filter(
            child=video,
            relation_type=LearningResourceRelationTypes.PLAYLIST_VIDEOS.value,
        ).exclude(parent=playlist)
        old_playlist_ids = list(old_relationships.values_list("parent_id", flat=True))
        old_relationships.delete()
    prune_ovs_playlists(old_playlist_ids)
    # after the transaction: the model call can take a while
    video_exists = has_topics or load_model_topics(video, created=created)
    if playlist:
        # another webhook may have emptied and unpublished the playlist while
        # the model was answering
        playlist = LearningResource.objects.filter(
            id=playlist.id, published=True
        ).first()
    if playlist:
        update_index(playlist, newly_created=False)
    if not video_exists:
        return None
    update_index(video, newly_created=created)
    return video


def load_playlist(
    video_channel: VideoChannel, playlist_data: dict
) -> LearningResource | None:
    """
    Load a video playlist into the database

    Args:
        video_channel (VideoChannel): the video channel instance this playlist is under
        playlist_data (dict): the video playlist

    Returns:
        LearningResource | None: the created or updated playlist resource,
            or None if create_videos is False and the playlist has no videos
            or not enough videos could be matched
    """

    playlist_id = playlist_data.pop("playlist_id")
    thumbnail_data = playlist_data.pop("image", None)
    videos_data = playlist_data.pop("videos", [])
    offered_bys_data = playlist_data.pop("offered_by", None)
    create_videos = playlist_data.pop("create_videos", True)

    video_playlist_data = {"channel": video_channel}

    if create_videos:
        video_resources = load_videos(videos_data)
        video_playlist_data["parent_learning_resource_id"] = None
    else:
        video_resources = load_videos_from_content_files(videos_data)

        if not video_resources:
            existing_resource = LearningResource.objects.filter(
                readable_id=playlist_id,
                resource_type=LearningResourceType.video_playlist.name,
                platform__code=playlist_data.get("platform", PlatformType.youtube.name),
                published=True,
            ).first()
            if existing_resource:
                existing_resource.published = False
                existing_resource.save()
                update_index(existing_resource, newly_created=False)
            return None
        else:
            # Update the search index for parent courses which now
            # have a relationship to the newly created videos
            parent_ids = set(
                ContentFile.objects.filter(
                    direct_learning_resource__in=video_resources
                ).values_list("run__learning_resource_id", flat=True)
            )

            video_playlist_data["parent_learning_resource_id"] = (
                next(iter(parent_ids)) if len(parent_ids) == 1 else None
            )
            video_playlist_data["license"] = most_restrictive_license(
                Video.objects.filter(learning_resource__in=video_resources).values_list(
                    "license", flat=True
                )
            )

            for parent in LearningResource.objects.filter(id__in=parent_ids):
                update_index(parent, newly_created=False)

    playlist_data["resource_category"] = LearningResourceType.video_playlist.value
    with transaction.atomic():
        if thumbnail_data:
            image, _ = LearningResourceImage.objects.update_or_create(
                url=thumbnail_data.get("url"),
                alt=thumbnail_data.get("alt"),
            )
            playlist_data["image"] = image
        playlist_resource, created = LearningResource.objects.update_or_create(
            readable_id=playlist_id,
            resource_type=LearningResourceType.video_playlist.name,
            platform=LearningResourcePlatform.objects.get(
                code=playlist_data.pop("platform", PlatformType.youtube.name),
            ),
            defaults=playlist_data,
        )
        VideoPlaylist.objects.update_or_create(
            learning_resource=playlist_resource,
            defaults=video_playlist_data,
        )
        load_offered_by(playlist_resource, offered_bys_data)

    load_topics(playlist_resource, most_common_topics(video_resources))

    unpublished_videos = playlist_resource.resources.filter(
        resource_type=LearningResourceType.video.name,
        published=True,
    ).exclude(id__in=[video.id for video in video_resources])
    unpublished_video_ids = list(unpublished_videos.values_list("id", flat=True))
    unpublished_videos.update(published=False)
    bulk_resources_unpublished_actions(
        unpublished_video_ids,
        LearningResourceType.video.name,
    )

    playlist_resource.resources.clear()
    for idx, video in enumerate(video_resources):
        playlist_resource.resources.add(
            video,
            through_defaults={
                "relation_type": LearningResourceRelationTypes.PLAYLIST_VIDEOS,
                "position": idx,
            },
        )
    update_index(playlist_resource, created)

    return playlist_resource


def load_videos_from_content_files(
    youtube_videos_data: Iterable[dict],
) -> list[LearningResource] | None:
    """
    Find existing video content files matching the given video data.

    Checks how many videos have matching ContentFile objects by youtube_id.
    If at least 60% of the videos have matches, loads those videos.
    Otherwise returns None. Only visible content files on published runs
    match, so a video whose content file was removed is not republished.

    Args:
        youtube_videos_data (Iterable of dict): video data dicts from youtube

    Returns:
        list of LearningResource | None: list of existing video resources,
            or None if fewer than OCW_PLAYLIST_VIDEO_THRESHOLD
            of videos have matching content files
    """

    youtube_videos_data = list(youtube_videos_data)
    youtube_ids = {
        video_data["youtube_id"]
        for video_data in youtube_videos_data
        if video_data.get("youtube_id")
    }
    content_files_by_youtube_id = {
        content_file.youtube_id: content_file
        for content_file in ContentFile.objects.matching_youtube_videos(
            youtube_ids
        ).select_related("run__learning_resource")
    }

    matched = [
        (video_data, content_files_by_youtube_id[video_data["youtube_id"]])
        for video_data in youtube_videos_data
        if video_data.get("youtube_id") in content_files_by_youtube_id
    ]

    if not enough_youtube_matches(len(matched), len(youtube_videos_data)):
        return None

    videos = []
    for video_data, content_file in matched:
        video = load_video_with_content_file(video_data, content_file)
        if video:
            videos.append(video)
    return videos


def upsert_video_channel(video_channel_data: dict) -> VideoChannel:
    """
    Create or update the VideoChannel row itself, without touching its playlists

    Arg:
        video_channel_data (dict):
            the normalized video channel data, without a "playlists" key
    Returns:
        VideoChannel: the updated or created video channel
    """
    channel_data = {
        **video_channel_data,
        "etl_source": ETLSource.youtube.name,
        "published": True,
    }
    channel_id = channel_data.pop("channel_id")
    video_channel, _ = VideoChannel.objects.select_for_update().update_or_create(
        channel_id=channel_id, defaults=channel_data
    )
    return video_channel


def unpublish_orphaned_videos(playlist_ids: list[int] | None = None) -> None:
    """
    Unpublish published videos that are in no published playlist.

    Args:
        playlist_ids (list of int or None): only consider the videos of these
            playlist resources; if None, sweep every playlist video
    """
    playlist_videos = LearningResourceRelationship.objects.filter(
        relation_type=LearningResourceRelationTypes.PLAYLIST_VIDEOS.value
    )
    candidates = (
        playlist_videos.filter(parent_id__in=playlist_ids)
        if playlist_ids is not None
        else playlist_videos
    )

    orphaned_video_ids = list(
        LearningResource.objects.filter(
            published=True, id__in=candidates.values("child_id")
        )
        .exclude(
            # a video in another, still-published playlist isn't orphaned
            id__in=playlist_videos.filter(parent__published=True).values("child_id")
        )
        .values_list("id", flat=True)
    )

    if orphaned_video_ids:
        LearningResource.objects.filter(id__in=orphaned_video_ids).update(
            published=False
        )
        bulk_resources_unpublished_actions(
            orphaned_video_ids, LearningResourceType.video.name
        )


def unpublish_playlists(playlist_resources: QuerySet) -> None:
    """
    Unpublish playlist resources, and any video they leave orphaned

    Args:
        playlist_resources (QuerySet): the playlist LearningResources to unpublish
    """
    unpublished_ids = list(playlist_resources.values_list("id", flat=True))
    if not unpublished_ids:
        return

    LearningResource.objects.filter(id__in=unpublished_ids).update(published=False)
    bulk_resources_unpublished_actions(
        unpublished_ids, LearningResourceType.video_playlist.name
    )
    unpublish_orphaned_videos(unpublished_ids)


def unpublish_removed_playlists(
    video_channel: VideoChannel, playlist_ids: list[str]
) -> None:
    """
    Unpublish the channel's playlists that are no longer in its youtube listing

    Args:
        video_channel (VideoChannel): the video channel
        playlist_ids (list of str): youtube ids of the channel's current playlists
    """
    unpublish_playlists(
        LearningResource.objects.filter(video_playlist__channel=video_channel).exclude(
            readable_id__in=playlist_ids
        )
    )


def unpublish_removed_youtube_channels(channel_ids: list[str]) -> None:
    """
    Unpublish everything youtube no longer offers under the configured channels.

    Channels that aren't in channel_ids are unpublished, along with their
    playlists and any video left without a published playlist.

    Args:
        channel_ids (list of str): youtube ids of the configured channels
    """
    VideoChannel.objects.filter(etl_source=ETLSource.youtube.name).exclude(
        channel_id__in=channel_ids
    ).update(published=False)

    # Unpublish any video playlists not included in published channels
    unpublish_playlists(
        LearningResource.objects.filter(
            id__in=VideoPlaylist.objects.exclude(channel__channel_id__in=channel_ids)
            .filter(channel__etl_source=ETLSource.youtube.name)
            .values_list("learning_resource__id", flat=True)
        )
    )

    # Backstop: catch videos orphaned by anything the per-playlist path missed,
    # such as a run that died partway through or a playlist load that bailed
    unpublish_orphaned_videos()
