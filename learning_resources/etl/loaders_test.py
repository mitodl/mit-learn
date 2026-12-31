"""Tests for ETL loaders"""

import json
import threading
import time
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

# pylint: disable=redefined-outer-name,too-many-locals,too-many-lines
from types import SimpleNamespace

import pytest
from django.db import connection, connections
from django.forms.models import model_to_dict
from django.test import override_settings

from learning_resources.constants import (
    CONTENT_TYPE_FILE,
    CONTENT_TYPE_PAGE,
    CURRENCY_USD,
    OCW_CONTENT_CATEGORY_LECTURE_VIDEOS,
    OCW_CONTENT_CATEGORY_OPEN_TEXTBOOKS,
    Availability,
    LearningResourceDelivery,
    LearningResourceRelationTypes,
    LearningResourceType,
    OfferedBy,
    PlatformType,
    RunStatus,
)
from learning_resources.etl import loaders
from learning_resources.etl.constants import (
    CourseLoaderConfig,
    CourseNumberType,
    ETLSource,
    ProgramLoaderConfig,
)
from learning_resources.etl.edx_shared import sync_edx_course_files
from learning_resources.etl.exceptions import ExtractException
from learning_resources.etl.loaders import (
    ProgramLoadResult,
    calculate_completeness,
    load_content_file,
    load_content_files,
    load_course,
    load_course_units,
    load_courses,
    load_image,
    load_instructors,
    load_model_topics,
    load_offered_by,
    load_ovs_video_from_webhook,
    load_playlist,
    load_podcast,
    load_podcast_episode,
    load_podcasts,
    load_prices,
    load_problem_file,
    load_problem_files,
    load_program,
    load_programs,
    load_run,
    load_run_dependent_values,
    load_topics,
    load_video,
    load_video_with_content_file,
    load_videos,
    load_videos_from_content_files,
    prune_ovs_playlists,
    unpublish_empty_ovs_playlists,
    unpublish_orphaned_videos,
    unpublish_removed_playlists,
    unpublish_removed_youtube_channels,
)
from learning_resources.etl.mitxonline import transform_programs
from learning_resources.etl.ownership import (
    CONTENT_FILE,
    OwnershipError,
    shadowing,
)
from learning_resources.etl.practice_problems_test import (
    _header,
    _node,
    structured_markdown,
)
from learning_resources.etl.problem_assessment import concepts_checksum
from learning_resources.etl.utils import get_s3_prefix_for_source
from learning_resources.etl.xpro import _parse_datetime
from learning_resources.factories import (
    ContentFileFactory,
    CourseFactory,
    ETLSourceOwnershipFactory,
    LearningResourceContentTagFactory,
    LearningResourceDepartmentFactory,
    LearningResourceFactory,
    LearningResourceInstructorFactory,
    LearningResourceOfferorFactory,
    LearningResourcePlatformFactory,
    LearningResourcePriceFactory,
    LearningResourceRunFactory,
    LearningResourceTopicFactory,
    PodcastEpisodeFactory,
    PodcastFactory,
    ProgramFactory,
    TutorProblemFileFactory,
    VideoChannelFactory,
    VideoFactory,
    VideoPlaylistFactory,
)
from learning_resources.models import (
    ContentFile,
    Course,
    ETLSourceOwnership,
    LearningResource,
    LearningResourceImage,
    LearningResourceOfferor,
    LearningResourceRelationship,
    LearningResourceRun,
    PodcastEpisode,
    PracticeProblem,
    Program,
    TutorProblemFile,
    Unit,
    Video,
)
from learning_resources.test_utils import set_up_topics
from main.utils import now_in_utc

pytestmark = pytest.mark.django_db

LOCK_WAIT_TIMEOUT_SECONDS = 30

non_transformable_attributes = (
    "id",
    "platform",
    "departments",
    "content_tags",
    "resource_tags",
    "resources",
    "delivery",
    "resource_prices",
)


@pytest.fixture(autouse=True)
def youtube_video_platform():
    """Fixture for a youtube video platform"""
    return LearningResourcePlatformFactory.create(code=PlatformType.youtube.name)


@pytest.fixture(autouse=True)
def climate_platform():
    """Fixture for a climate platform"""
    return LearningResourcePlatformFactory.create(code=PlatformType.climate.name)


@pytest.fixture(autouse=True)
def ovs_platform():
    """Fixture for an OVS video platform"""
    return LearningResourcePlatformFactory.create(code=PlatformType.ovs.name)


@pytest.fixture
def mock_get_similar_topics_decision(mocker):
    mocker.patch(
        "learning_resources_search.plugins.get_similar_topics_decision",
        return_value=["topic1", "topic2"],
    )


@pytest.fixture(autouse=True)
def mock_upsert_tasks(mocker):
    """Mock out the upsert task helpers"""
    return SimpleNamespace(
        upsert_learning_resource=mocker.patch(
            "learning_resources_search.tasks.upsert_learning_resource",
        ),
        upsert_learning_resource_immutable_signature=mocker.patch(
            "learning_resources_search.tasks.upsert_learning_resource.si",
        ),
        deindex_learning_resource=mocker.patch(
            "learning_resources_search.tasks.deindex_document"
        ),
        deindex_learning_resource_immutable_signature=mocker.patch(
            "learning_resources_search.tasks.deindex_document.si"
        ),
        batch_deindex_resources=mocker.patch(
            "learning_resources_search.tasks.bulk_deindex_learning_resources.si"
        ),
    )


@pytest.mark.parametrize("published", [False, True])
@pytest.mark.parametrize("test_mode", [False, True])
@pytest.mark.parametrize("newly_created", [False, True])
def test_update_index_test_mode_behavior(
    mocker,
    published,
    test_mode,
    newly_created,
):
    """Test update_index unpublishes existing unpublished resources"""
    resource_unpublished_actions = mocker.patch(
        "learning_resources.etl.loaders.resource_unpublished_actions"
    )
    lr = LearningResourceFactory.create(published=published, test_mode=test_mode)

    loaders.update_index(lr, newly_created)
    if not published and not newly_created:
        resource_unpublished_actions.assert_called_once()
    else:
        resource_unpublished_actions.assert_not_called()


@pytest.fixture
def learning_resource_offeror():
    """Return a LearningResourceOfferer"""
    return LearningResourceOfferorFactory.create()


@pytest.mark.parametrize("program_exists", [True, False])
@pytest.mark.parametrize("is_published", [True, False])
@pytest.mark.parametrize("courses_exist", [True, False])
@pytest.mark.parametrize("has_retired_course", [True, False])
@pytest.mark.parametrize("delivery", [LearningResourceDelivery.in_person.name, None])
def test_load_program(  # noqa: PLR0913
    mock_upsert_tasks,
    django_capture_on_commit_callbacks,
    program_exists,
    is_published,
    courses_exist,
    has_retired_course,
    delivery,
):
    """Test that load_program loads the program"""
    platform = LearningResourcePlatformFactory.create()

    program = (
        ProgramFactory.create(courses=[], platform=platform.code)
        if program_exists
        else ProgramFactory.build(courses=[], platform=platform.code)
    )

    LearningResourcePlatformFactory.create(code=platform.code)

    if program_exists:
        learning_resource = program.learning_resource
        learning_resource.is_published = is_published
        learning_resource.platform = platform
        learning_resource.runs.set([])
        learning_resource.save()

    courses = (
        CourseFactory.create_batch(2, platform=platform.code)
        if courses_exist
        else CourseFactory.build_batch(2, platform=platform.code)
    )

    before_course_count = len(courses) if courses_exist else 0
    after_course_count = len(courses)

    if program_exists and has_retired_course:
        course = CourseFactory.create(platform=platform.code)
        before_course_count += 1
        after_course_count += 1
        program.learning_resource.resources.set(
            [course.learning_resource],
            through_defaults={
                "relation_type": LearningResourceRelationTypes.PROGRAM_COURSES.value
            },
        )
        assert program.learning_resource.children.count() == 1

    assert Program.objects.count() == (1 if program_exists else 0)
    assert Course.objects.count() == before_course_count

    run_data = {
        "run_id": program.learning_resource.readable_id,
        "enrollment_start": "2017-01-01T00:00:00Z",
        "start_date": "2017-01-20T00:00:00Z",
        "end_date": "2017-06-20T00:00:00Z",
    }

    delivery_data = {"delivery": [delivery]} if delivery else {}
    with django_capture_on_commit_callbacks(execute=True):
        result, _, _ = load_program(
            {
                "platform": platform.code,
                "readable_id": program.learning_resource.readable_id,
                "professional": False,
                "title": program.learning_resource.title,
                "url": program.learning_resource.url,
                "image": {"url": program.learning_resource.image.url},
                "published": is_published,
                "runs": [run_data],
                "availability": program.learning_resource.availability,
                "courses": [
                    {
                        "readable_id": course.learning_resource.readable_id,
                        "platform": platform.code,
                        "availability": course.learning_resource.availability,
                    }
                    for course in courses
                ],
                **delivery_data,
            },
        )

    assert Program.objects.count() == 1
    assert Course.objects.count() == after_course_count

    # assert we got a program back and that each course is in a program
    assert isinstance(result, LearningResource)
    assert result.delivery == (
        [delivery if delivery is not None else LearningResourceDelivery.online.name]
    )
    assert result.professional is False
    assert result.children.count() == len(courses)
    assert result.program.courses.count() == len(courses)
    assert result.runs.filter(published=True).count() == 1

    assert result.runs.filter(published=True).first().start_date == _parse_datetime(
        run_data["start_date"]
    )

    for relationship, data in zip(
        sorted(
            result.program.learning_resource.children.all(),
            key=lambda item: item.child.readable_id,
        ),
        sorted(courses, key=lambda course: course.learning_resource.readable_id),
    ):
        assert isinstance(relationship.child, LearningResource)
        assert relationship.child.readable_id == data.learning_resource.readable_id

    # Verify positions are assigned sequentially matching input order
    ordered_children = list(result.children.order_by("position"))
    for idx, relationship in enumerate(ordered_children):
        assert relationship.position == idx

    # Note: update_index is called by load_programs (after pass 2),
    # not by load_program directly, so indexing is not asserted here.
    mock_upsert_tasks.upsert_learning_resource_immutable_signature.assert_not_called()


@pytest.mark.django_db
def test_load_program_preserves_preset_resource_category(mock_upsert_tasks):
    """Test that load_program preserves a pre-set resource_category
    rather than overwriting it with the default.
    """
    platform = LearningResourcePlatformFactory.create()
    program = ProgramFactory.build(courses=[], platform=platform.code)

    run_data = {
        "run_id": program.learning_resource.readable_id,
        "enrollment_start": "2017-01-01T00:00:00Z",
        "start_date": "2017-01-20T00:00:00Z",
        "end_date": "2017-06-20T00:00:00Z",
    }

    result, _, _ = load_program(
        {
            "platform": platform.code,
            "readable_id": program.learning_resource.readable_id,
            "professional": False,
            "title": program.learning_resource.title,
            "url": program.learning_resource.url,
            "image": {"url": program.learning_resource.image.url},
            "published": True,
            "runs": [run_data],
            "courses": [],
            "resource_category": LearningResourceType.course.value,
        },
    )

    assert result.resource_category == LearningResourceType.course.value
    assert result.resource_type == LearningResourceType.program.name


@pytest.mark.django_db
def test_load_program_defaults_resource_category(mock_upsert_tasks):
    """Test that load_program sets resource_category to the default
    when it is not pre-set in the input data.
    """
    platform = LearningResourcePlatformFactory.create()
    program = ProgramFactory.build(courses=[], platform=platform.code)

    run_data = {
        "run_id": program.learning_resource.readable_id,
        "enrollment_start": "2017-01-01T00:00:00Z",
        "start_date": "2017-01-20T00:00:00Z",
        "end_date": "2017-06-20T00:00:00Z",
    }

    result, _, _ = load_program(
        {
            "platform": platform.code,
            "readable_id": program.learning_resource.readable_id,
            "professional": False,
            "title": program.learning_resource.title,
            "url": program.learning_resource.url,
            "image": {"url": program.learning_resource.image.url},
            "published": True,
            "runs": [run_data],
            "courses": [],
        },
    )

    assert result.resource_category == LearningResourceType.program.value
    assert result.resource_type == LearningResourceType.program.name


@pytest.mark.django_db
def test_load_run_sets_test_resource_run_to_published(mocker):
    """
    Test that load_run sets the test_mode run to published
    """

    mock_qs = mocker.patch.object(
        loaders.LearningResourceRun.objects, "filter", autospec=True
    )
    mock_qs.return_value.exists.return_value = True

    test_mode_learning_resource = LearningResourceFactory.create(test_mode=True)

    test_mode_run_id = "test_run_id"
    test_mode_run_data = {"run_id": test_mode_run_id, "published": False}

    LearningResourceRunFactory.create(
        learning_resource=test_mode_learning_resource,
        run_id=test_mode_run_id,
        published=False,
    )

    result = loaders.load_run(test_mode_learning_resource, test_mode_run_data)
    assert result.published
    regular_learning_resource = LearningResourceFactory.create(test_mode=False)
    regular_run_id = "test_run_id"
    regular_run_data = {"run_id": regular_run_id, "published": False}
    LearningResourceRunFactory.create(
        learning_resource=regular_learning_resource,
        run_id=regular_run_id,
        published=False,
    )

    result = loaders.load_run(regular_learning_resource, regular_run_data)
    assert not result.published


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("test_mode", "new_published", "expect_unpublish"),
    [
        (False, False, True),  # published->False fires the unpublish hook
        (False, True, False),  # stays published, no hook
        (True, False, False),  # test_mode forces published=True, never unpublishes
    ],
)
def test_load_run_unpublishes_on_transition(
    mocker, test_mode, new_published, expect_unpublish
):
    """A run flipped published->False via load_run should trigger unpublish actions"""
    mock_unpublish = mocker.patch(
        "learning_resources.etl.loaders.resource_run_unpublished_actions",
    )
    resource = LearningResourceFactory.create(is_course=True, test_mode=test_mode)
    run = LearningResourceRunFactory.create(learning_resource=resource, published=True)

    loaders.load_run(resource, {"run_id": run.run_id, "published": new_published})

    if expect_unpublish:
        mock_unpublish.assert_called_once()
    else:
        mock_unpublish.assert_not_called()


def test_load_program_bad_platform(mocker):
    """A bad platform should log an exception and not create the program"""
    mock_log = mocker.patch("learning_resources.etl.loaders.log.exception")
    bad_platform = "bad_platform"
    props = {
        "readable_id": "abc123",
        "platform": bad_platform,
        "professional": False,
        "title": "program title",
        "image": {"url": "https://www.test.edu/image.jpg"},
        "description": "description",
        "url": "https://test.edu",
        "published": True,
        "courses": [],
    }
    result, _, _ = load_program(props, config=ProgramLoaderConfig(prune=True))
    assert result is None
    mock_log.assert_called_once_with(
        "Platform %s is null or not in database: %s", bad_platform, "abc123"
    )


@pytest.mark.parametrize("course_exists", [True, False])
@pytest.mark.parametrize("is_published", [True, False])
@pytest.mark.parametrize("is_run_published", [True, False])
@pytest.mark.parametrize("delivery", [LearningResourceDelivery.hybrid.name, None])
@pytest.mark.parametrize("has_upcoming_run", [True, False])
@pytest.mark.parametrize("has_departments", [True, False])
def test_load_course(  # noqa: PLR0913, PLR0912, PLR0915
    mock_upsert_tasks,
    django_capture_on_commit_callbacks,
    course_exists,
    is_published,
    is_run_published,
    delivery,
    has_upcoming_run,
    has_departments,
):
    """Test that load_course loads the course"""
    platform = LearningResourcePlatformFactory.create()

    course = (
        CourseFactory.create(learning_resource__runs=[], platform=platform.code)
        if course_exists
        else CourseFactory.build(learning_resource__runs=[], platform=platform.code)
    )

    learning_resource = course.learning_resource

    learning_resource.published = is_published

    now = now_in_utc()
    start_date = now + timedelta(10) if has_upcoming_run else now - timedelta(10)
    end_date = start_date + timedelta(30)
    old_start_date = now - timedelta(365)
    old_end_date = old_start_date + timedelta(30)

    if course_exists:
        run = LearningResourceRunFactory.create(
            learning_resource=learning_resource,
            published=True,
            enrollment_start=start_date - timedelta(30),
            start_date=start_date,
            end_date=end_date,
            enrollment_end=end_date - timedelta(30),
        )
        old_run = LearningResourceRunFactory.create(
            learning_resource=learning_resource,
            published=True,
            start_date=old_start_date,
            end_date=old_end_date,
            enrollment_start=old_start_date - timedelta(30),
            enrollment_end=old_end_date - timedelta(30),
        )
        learning_resource.runs.set([run, old_run])
        learning_resource.save()
    else:
        run = LearningResourceRunFactory.build(
            start_date=start_date,
            end_date=end_date,
            enrollment_start=start_date - timedelta(30),
            enrollment_end=end_date - timedelta(30),
        )
        old_run = LearningResourceRunFactory.build(
            learning_resource=learning_resource,
            published=True,
            start_date=old_start_date,
            end_date=old_end_date,
            enrollment_start=old_start_date - timedelta(30),
            enrollment_end=old_end_date - timedelta(30),
        )
    assert Course.objects.count() == (1 if course_exists else 0)
    if has_departments:
        department = LearningResourceDepartmentFactory.create()
        departments = [department.department_id]
    else:
        departments = []
    delivery_data = {"delivery": [delivery]} if delivery else {}
    props = {
        "readable_id": learning_resource.readable_id,
        "platform": platform.code,
        "professional": True,
        "title": learning_resource.title,
        "image": {"url": learning_resource.image.url},
        "description": learning_resource.description,
        "url": learning_resource.url,
        "published": is_published,
        "departments": departments,
        **delivery_data,
    }

    if is_run_published:
        runs = [
            {
                "run_id": old_run.run_id,
                "enrollment_start": old_run.enrollment_start,
                "start_date": old_run.start_date,
                "end_date": old_run.end_date,
                "prices": [
                    {"amount": Decimal("30.00"), "currency": CURRENCY_USD},
                    {"amount": Decimal("120.00"), "currency": CURRENCY_USD},
                ],
            },
            {
                "run_id": run.run_id,
                "enrollment_start": run.enrollment_start,
                "start_date": run.start_date,
                "end_date": run.end_date,
                "prices": [
                    {"amount": Decimal("0.00"), "currency": CURRENCY_USD},
                    {"amount": Decimal("49.00"), "currency": CURRENCY_USD},
                ],
            },
        ]
        props["runs"] = runs
    else:
        props["runs"] = []

    with django_capture_on_commit_callbacks(execute=True):
        result = load_course(props, config=CourseLoaderConfig(prune=True))
    assert result.professional is True

    if is_published and is_run_published and has_upcoming_run:
        assert result.next_start_date == start_date
    else:
        assert result.next_start_date is None
    assert result.prices == (
        [Decimal("0.00"), Decimal("49.00")]
        if is_run_published and result.certification
        else []
    )
    assert [price.amount for price in result.resource_prices.all()] == (
        [Decimal("0.00"), Decimal("49.00")]
        if is_run_published and result.certification
        else []
    )

    if course_exists and (not is_published or not is_run_published):
        mock_upsert_tasks.deindex_learning_resource_immutable_signature.assert_called_with(
            result.id, result.resource_type
        )
    elif is_published and is_run_published:
        mock_upsert_tasks.upsert_learning_resource_immutable_signature.assert_called_with(
            result.id
        )
    else:
        mock_upsert_tasks.deindex_learning_resource_immutable_signature.assert_not_called()
        mock_upsert_tasks.upsert_learning_resource_immutable_signature.assert_not_called()

    if course_exists and is_published:
        course.refresh_from_db()
        assert course.learning_resource.runs.last().published is is_run_published
        assert course.learning_resource.published == (is_published and is_run_published)

    assert Course.objects.count() == 1
    assert LearningResourceRun.objects.filter(published=True).count() == (
        2 if is_run_published else 0
    )

    # assert we got a course back
    assert isinstance(result, LearningResource)

    assert result.delivery == (
        [delivery if delivery is not None else LearningResourceDelivery.online.name]
    )

    if departments == []:
        assert result.departments.count() == 0
    else:
        assert result.departments.count() == 1
        assert result.departments.first().department_id == departments[0]

    props.pop("delivery")
    for key, value in props.items():
        assert getattr(result, key) == value, f"Property {key} should equal {value}"


def test_load_course_updates_course_numbers(mock_upsert_tasks):
    """load_course should replace course_numbers on an existing course"""
    platform = LearningResourcePlatformFactory.create()
    course = CourseFactory.create(
        learning_resource__runs=[],
        platform=platform.code,
        course_numbers=[
            {
                "value": "old-number",
                "department": None,
                "listing_type": CourseNumberType.primary.name,
                "primary": True,
                "sort_coursenum": "old-number",
            }
        ],
    )
    learning_resource = course.learning_resource

    new_course_numbers = [
        {
            "value": "18.03.1x",
            "department": None,
            "listing_type": CourseNumberType.primary.name,
            "primary": True,
            "sort_coursenum": "18.03.1x",
        }
    ]
    props = {
        "readable_id": learning_resource.readable_id,
        "platform": platform.code,
        "title": learning_resource.title,
        "url": learning_resource.url,
        "published": learning_resource.published,
        "runs": [],
        "course": {"course_numbers": new_course_numbers},
    }

    load_course(props, config=CourseLoaderConfig(prune=True))

    assert Course.objects.count() == 1
    course.refresh_from_db()
    assert course.course_numbers == new_course_numbers


def test_load_course_bad_platform(mocker):
    """A bad platform should log an exception and not create the course"""
    mock_log = mocker.patch("learning_resources.etl.loaders.log.exception")
    bad_platform = "bad_platform"
    props = {
        "readable_id": "abc123",
        "platform": bad_platform,
        "etl_source": ETLSource.ocw.name,
        "title": "course title",
        "image": {"url": "https://www.test.edu/image.jpg"},
        "description": "description",
        "url": "https://test.edu",
        "published": True,
        "runs": [
            {
                "run_id": "test_run_id",
                "enrollment_start": now_in_utc(),
                "start_date": now_in_utc(),
                "end_date": now_in_utc(),
            }
        ],
    }
    result = load_course(props, config=CourseLoaderConfig(prune=True))
    assert result is None
    mock_log.assert_called_once_with(
        "Platform %s is null or not in database: %s", bad_platform, "abc123"
    )


def test_load_course_prune_preserves_checksum_on_unpublished_runs():
    """
    Runs pruned from course data are unpublished but KEEP their checksum, so a
    later re-ingest of the same (unchanged) archive is skipped by the archive
    guard instead of needlessly re-ingesting and re-embedding.
    """
    platform = LearningResourcePlatformFactory.create()
    course = CourseFactory.create(
        learning_resource__runs=[],
        platform=platform.code,
    )
    learning_resource = course.learning_resource

    retained_run = LearningResourceRunFactory.create(
        learning_resource=learning_resource,
        published=True,
        checksum="retain_checksum",
    )
    pruned_run = LearningResourceRunFactory.create(
        learning_resource=learning_resource,
        published=True,
        checksum="pruned_checksum",
    )

    props = {
        "readable_id": learning_resource.readable_id,
        "platform": platform.code,
        "professional": True,
        "title": learning_resource.title,
        "image": {"url": learning_resource.image.url},
        "description": learning_resource.description,
        "url": learning_resource.url,
        "published": True,
        "runs": [
            {
                "run_id": retained_run.run_id,
                "enrollment_start": retained_run.enrollment_start,
                "start_date": retained_run.start_date,
                "end_date": retained_run.end_date,
                "prices": [],
            }
        ],
    }

    load_course(props, config=CourseLoaderConfig(prune=True))

    retained_run.refresh_from_db()
    pruned_run.refresh_from_db()
    assert retained_run.published is True
    assert retained_run.checksum == "retain_checksum"
    assert pruned_run.published is False
    # checksum is preserved (not nulled) so an unchanged archive re-ingest is skipped
    assert pruned_run.checksum == "pruned_checksum"


def test_load_program_prune_preserves_checksum_on_unpublished_runs():
    """
    Runs pruned from program data are unpublished but KEEP their checksum, mirroring
    the course prune path, so a later re-ingest of the same (unchanged) archive is
    skipped by the archive guard instead of needlessly re-ingesting.
    """
    platform = LearningResourcePlatformFactory.create()
    program = ProgramFactory.create(courses=[], platform=platform.code)
    learning_resource = program.learning_resource
    learning_resource.runs.set([])

    retained_run = LearningResourceRunFactory.create(
        learning_resource=learning_resource,
        published=True,
        checksum="retain_checksum",
    )
    pruned_run = LearningResourceRunFactory.create(
        learning_resource=learning_resource,
        published=True,
        checksum="pruned_checksum",
    )

    load_program(
        {
            "platform": platform.code,
            "readable_id": learning_resource.readable_id,
            "professional": False,
            "title": learning_resource.title,
            "url": learning_resource.url,
            "image": {"url": learning_resource.image.url},
            "published": True,
            "availability": learning_resource.availability,
            "runs": [
                {
                    "run_id": retained_run.run_id,
                    "enrollment_start": retained_run.enrollment_start,
                    "start_date": retained_run.start_date,
                    "end_date": retained_run.end_date,
                    "prices": [],
                }
            ],
            "courses": [],
        },
    )

    retained_run.refresh_from_db()
    pruned_run.refresh_from_db()
    assert retained_run.published is True
    assert retained_run.checksum == "retain_checksum"
    assert pruned_run.published is False
    # checksum is preserved (not nulled) so an unchanged archive re-ingest is skipped
    assert pruned_run.checksum == "pruned_checksum"


@pytest.mark.parametrize("unique_url", [True, False])
def test_load_course_unique_urls(unique_url):
    """
    If url is supposed to be unique field, unpublish unpublished courses with same url
    and update the published course with the new readable id
    """
    unique_url = "https://mit.edu/unique.html"
    readable_id = "new_unique_course_id"
    platform = LearningResourcePlatformFactory.create(code=PlatformType.ocw.name)
    old_unpublished_courses = LearningResourceFactory.create_batch(
        2, url=unique_url, platform=platform, is_course=True, published=False
    )
    old_course = LearningResourceFactory.create(
        url=unique_url, platform=platform, is_course=True
    )
    props = {
        "readable_id": readable_id,
        "platform": PlatformType.ocw.name,
        "offered_by": {"code": OfferedBy.ocw.name},
        "title": "New title",
        "url": unique_url,
        "description": "something",
        "unique_field": "url",
        "runs": [
            {
                "run_id": "run_id",
                "enrollment_start": "2024-01-01T00:00:00Z",
                "start_date": "2024-01-20T00:00:00Z",
                "end_date": "2024-06-20T00:00:00Z",
            }
        ],
    }
    result = load_course(props)
    assert result.readable_id == readable_id
    assert result.url == unique_url
    assert result.published is True
    for unpublished_course in old_unpublished_courses:
        assert (
            LearningResource.objects.filter(pk=unpublished_course.id).exists() is False
        )
    old_course.refresh_from_db()
    assert old_course == result


def test_load_course_old_id_new_url():
    """
    If url is supposed to be unique field, and a resource with the same readable_id
    but different url exists, that resource should be updated with the new url.
    """
    unique_url = "https://mit.edu/unique.html"
    readable_id = "new_unique_course_id"
    platform = LearningResourcePlatformFactory.create(code=PlatformType.ocw.name)
    existing_course = LearningResourceFactory.create(
        readable_id=readable_id,
        url="https://mit.edu/old.html",
        platform=platform,
        is_course=True,
    )
    props = {
        "readable_id": readable_id,
        "platform": PlatformType.ocw.name,
        "offered_by": {"code": OfferedBy.ocw.name},
        "title": "New title",
        "url": unique_url,
        "description": "something",
        "unique_field": "url",
        "runs": [
            {
                "run_id": "run_id",
                "enrollment_start": "2024-01-01T00:00:00Z",
                "start_date": "2024-01-20T00:00:00Z",
                "end_date": "2024-06-20T00:00:00Z",
            }
        ],
    }
    result = load_course(props)
    assert result.readable_id == readable_id
    assert result.url == unique_url
    assert result.published is True
    existing_course.refresh_from_db()
    assert existing_course.url == unique_url
    assert existing_course.readable_id == readable_id


@pytest.mark.parametrize("course_exists", [True, False])
def test_load_course_fetch_only(mocker, course_exists):
    """When fetch_only is True, course should just be fetched from db"""
    mock_next_runs_prices = mocker.patch(
        "learning_resources.etl.loaders.load_run_dependent_values"
    )
    mock_warn = mocker.patch("learning_resources.etl.loaders.log.warning")
    platform = LearningResourcePlatformFactory.create(code=PlatformType.mitpe.name)
    if course_exists:
        resource = LearningResourceFactory.create(is_course=True, platform=platform)
    else:
        resource = LearningResourceFactory.build(is_course=True, platform=platform)

    props = {
        "readable_id": resource.readable_id,
        "platform": platform.code,
        "offered_by": {"code": OfferedBy.ocw.name},
    }
    result = load_course(props, config=CourseLoaderConfig(fetch_only=True))
    if course_exists:
        assert result == resource
        mock_warn.assert_not_called()
    else:
        assert result is None
        mock_warn.assert_called_once_with(
            "No published or test_mode resource found for %s",
            resource.readable_id,
        )
    mock_next_runs_prices.assert_not_called()


@pytest.mark.parametrize("run_exists", [True, False])
@pytest.mark.parametrize("status", [RunStatus.archived.value, RunStatus.current.value])
@pytest.mark.parametrize("certification", [True, False])
@pytest.mark.django_db(transaction=True)
def test_load_run(mocker, run_exists, status, certification):
    """Test that load_run loads the course run"""
    today = now_in_utc()
    mock_import_task = mocker.patch(
        "learning_resources.tasks.import_content_files",
    )
    course = LearningResourceFactory.create(
        is_course=True,
        runs=[],
        certification=certification,
        etl_source=ETLSource.xpro.value,
    )
    learning_resource_run = (
        LearningResourceRunFactory.create(
            learning_resource=course,
        )
        if run_exists
        else LearningResourceRunFactory.build()
    )
    prices = [Decimal("70.00"), Decimal("20.00")]
    props = model_to_dict(
        LearningResourceRunFactory.build(
            run_id=learning_resource_run.run_id,
            prices=["70.00", "20.00"],
            enrollment_start=today - timedelta(days=30),
            enrollment_end=today + timedelta(days=30),
        )
    )
    props["status"] = status
    props["prices"] = [{"amount": price, "currency": CURRENCY_USD} for price in prices]

    del props["id"]
    del props["learning_resource"]
    del props["resource_prices"]

    assert LearningResourceRun.objects.count() == (1 if run_exists else 0)
    assert course.certification == certification

    result = load_run(course, props)

    assert LearningResourceRun.objects.count() == 1

    assert result.learning_resource == course

    assert isinstance(result, LearningResourceRun)
    assert result.prices == (
        []
        if (status == RunStatus.archived.value or certification is False)
        else sorted(prices)
    )

    assert [price.amount for price in result.resource_prices.all()] == (
        []
        if (status == RunStatus.archived.value or certification is False)
        else sorted(prices)
    )
    for key, value in props.items():
        assert getattr(result, key) == value, f"Property {key} should equal {value}"

    # import_content_files is called for best runs (regardless of whether they're new)
    # when the course is from an edx source (xpro in this case)
    course.refresh_from_db()
    if result == course.best_run:
        mock_import_task.delay.assert_called_once_with(
            course.etl_source, learning_resource_ids=[course.id]
        )
    else:
        mock_import_task.delay.assert_not_called()


@pytest.mark.django_db(transaction=True)
def test_load_run_none_instructors_and_prices_leave_existing_values_alone(mocker):
    """`None` (not an omitted key, which still defaults to `[]`) for
    run_data's "instructors"/"prices" is the sentinel for "not provided by
    this source, leave alone" — same convention load_topics already uses
    for `topics_data`. A source that doesn't have instructor/price data
    (e.g. the warehouse-pull transforms) must not wipe out values another
    pipeline already populated.
    """
    mocker.patch("learning_resources.tasks.import_content_files")
    course = LearningResourceFactory.create(
        is_course=True, runs=[], certification=True, etl_source=ETLSource.xpro.value
    )
    run = LearningResourceRunFactory.create(learning_resource=course, prices=[])
    instructor = LearningResourceInstructorFactory.create(full_name="Jane Doe")
    load_instructors(run, [{"full_name": instructor.full_name}])
    load_prices(run, [{"amount": Decimal("49.00"), "currency": CURRENCY_USD}])
    run.prices = [Decimal("49.00")]
    run.save()

    run_data = {
        "run_id": run.run_id,
        "title": run.title,
        "instructors": None,
        "prices": None,
    }
    result = load_run(course, run_data)

    assert result.id == run.id
    assert [i.full_name for i in result.instructors.all()] == [instructor.full_name]
    assert [p.amount for p in result.resource_prices.all()] == [Decimal("49.00")]
    assert result.prices == [Decimal("49.00")]


@pytest.mark.parametrize(
    "etl_source",
    [ETLSource.mitxonline.value, ETLSource.xpro.value],
)
@pytest.mark.django_db(transaction=True)
def test_load_run_calls_import_content_files_for_best_run(mocker, etl_source):
    """Test that load_run calls import_content_files for best runs even if not newly created"""
    from datetime import UTC, datetime

    mock_import_task = mocker.patch(
        "learning_resources.tasks.import_content_files",
    )

    # Create course with an existing older run
    course = LearningResourceFactory.create(
        is_course=True,
        create_runs=False,
        etl_source=etl_source,
        published=True,
    )
    LearningResourceRunFactory.create(
        learning_resource=course,
        start_date=datetime(2023, 1, 1, tzinfo=UTC),
    )

    # Load a newer run that will become the best run
    newer_run_props = model_to_dict(
        LearningResourceRunFactory.build(
            start_date=datetime(2024, 1, 1, tzinfo=UTC),
        )
    )
    newer_run_props["prices"] = []
    del newer_run_props["id"]
    del newer_run_props["learning_resource"]
    del newer_run_props["resource_prices"]

    result = load_run(course, newer_run_props)

    course.refresh_from_db()
    assert result == course.best_run

    mock_import_task.delay.assert_called_once_with(
        course.etl_source, learning_resource_ids=[course.id]
    )


@pytest.mark.parametrize(
    "etl_source",
    [ETLSource.mitxonline.value, ETLSource.xpro.value],
)
@pytest.mark.parametrize("run_exists", [True, False])
@pytest.mark.django_db(transaction=True)
def test_load_run_calls_import_content_files_for_test_mode(
    mocker, etl_source, run_exists
):
    """Test that load_run calls import_content_files for test_mode courses regardless of best_run"""
    from datetime import UTC, datetime

    mock_import_task = mocker.patch(
        "learning_resources.tasks.import_content_files",
    )

    # Create test_mode course
    course = LearningResourceFactory.create(
        is_course=True,
        create_runs=False,
        etl_source=etl_source,
        published=False,
        test_mode=True,
    )

    if run_exists:
        # Create an existing run that's already the best run
        existing_run = LearningResourceRunFactory.create(
            learning_resource=course,
            start_date=datetime(2024, 1, 1, tzinfo=UTC),
        )
        course.refresh_from_db()

        # Update the existing run with new data
        run_props = model_to_dict(existing_run)
        run_props["title"] = "Updated Title"
        run_props["prices"] = []
        run_props["instructors"] = []
        run_props["image"] = None
        del run_props["id"]
        del run_props["learning_resource"]
        del run_props["resource_prices"]
    else:
        # Create new run
        run_props = model_to_dict(
            LearningResourceRunFactory.build(
                start_date=datetime(2024, 1, 1, tzinfo=UTC),
            )
        )
        run_props["prices"] = []
        run_props["image"] = None
        del run_props["id"]
        del run_props["learning_resource"]
        del run_props["resource_prices"]

    result = load_run(course, run_props)

    # For test_mode courses, import_content_files should always be called
    mock_import_task.delay.assert_called_once_with(
        course.etl_source, learning_resource_ids=[course.id]
    )
    assert result.learning_resource.test_mode is True


@pytest.mark.parametrize(
    "etl_source",
    [ETLSource.mitxonline.value, ETLSource.xpro.value],
)
def test_load_run_skips_import_content_files_for_non_best_run_published_course(
    mocker, etl_source
):
    """Test that load_run doesn't call import_content_files for non-best runs of published courses"""
    from datetime import UTC, datetime

    mock_import_task = mocker.patch(
        "learning_resources.tasks.import_content_files",
    )

    # Create published (non-test-mode) course with existing best run
    course = LearningResourceFactory.create(
        is_course=True,
        create_runs=False,
        etl_source=etl_source,
        published=True,
        test_mode=False,
    )

    # Create the best run (newer date)
    best_run = LearningResourceRunFactory.create(
        learning_resource=course,
        start_date=datetime(2024, 6, 1, tzinfo=UTC),
    )
    course.refresh_from_db()
    assert course.best_run == best_run

    # Now add an older run that won't be the best run
    older_run_props = model_to_dict(
        LearningResourceRunFactory.build(
            start_date=datetime(2023, 1, 1, tzinfo=UTC),
        )
    )
    older_run_props["prices"] = []
    del older_run_props["id"]
    del older_run_props["learning_resource"]
    del older_run_props["resource_prices"]

    result = load_run(course, older_run_props)

    course.refresh_from_db()

    # Verify the result is not the best run
    assert result != course.best_run

    # import_content_files should not be called for non-best runs
    mock_import_task.delay.assert_not_called()


@pytest.mark.parametrize(
    "etl_source",
    [ETLSource.ocw.value, ETLSource.oll.value, ETLSource.youtube.value],
)
def test_load_run_skips_import_content_files_for_unsupported_sources(
    mocker, etl_source
):
    """Test that load_run doesn't call import_content_files for non-edx sources"""
    mock_import_task = mocker.patch(
        "learning_resources.tasks.import_content_files",
    )

    course = LearningResourceFactory.create(
        is_course=True,
        create_runs=False,
        etl_source=etl_source,
        published=True,
    )

    run_props = model_to_dict(LearningResourceRunFactory.build())
    run_props["prices"] = []
    del run_props["id"]
    del run_props["learning_resource"]
    del run_props["resource_prices"]

    load_run(course, run_props)

    # import_content_files should not be called for non-edx sources
    mock_import_task.delay.assert_not_called()


@pytest.mark.parametrize(
    "etl_source",
    [ETLSource.mitxonline.value, ETLSource.xpro.value],
)
@pytest.mark.django_db(transaction=True)
def test_load_run_skips_import_content_files_when_content_files_exist(
    mocker, etl_source
):
    """Test that load_run doesn't call import_content_files when content files already exist"""
    mock_import_task = mocker.patch(
        "learning_resources.tasks.import_content_files",
    )

    course = LearningResourceFactory.create(
        is_course=True,
        create_runs=False,
        etl_source=etl_source,
        published=True,
    )
    run = LearningResourceRunFactory.create(
        learning_resource=course,
    )
    # Add existing content files to the run
    ContentFileFactory.create_batch(3, run=run)
    course.refresh_from_db()
    assert course.best_run == run
    assert run.content_files.count() == 3

    # Update the existing run (not creating a new one)
    run_props = model_to_dict(run)
    run_props["title"] = "Updated Title"
    run_props["prices"] = []
    run_props["instructors"] = []
    run_props["image"] = None
    del run_props["id"]
    del run_props["learning_resource"]
    del run_props["resource_prices"]

    result = load_run(course, run_props)

    course.refresh_from_db()
    assert result == course.best_run

    # import_content_files should NOT be called because content files already exist
    mock_import_task.delay.assert_not_called()


@pytest.mark.parametrize("new_published", [True, False])
def test_load_run_content_files_loaded_actions_only_on_republish(mocker, new_published):
    """
    content_files_loaded_actions should fire only when a previously unpublished
    run becomes published, not on every sync of a run that stays unpublished
    (which would re-embed its content files each time).
    """
    mock_loaded_actions = mocker.patch(
        "learning_resources.etl.loaders.content_files_loaded_actions",
        autospec=True,
    )
    course = LearningResourceFactory.create(
        is_course=True,
        create_runs=False,
        etl_source=ETLSource.mitxonline.value,
        published=True,
    )
    run = LearningResourceRunFactory.create(learning_resource=course, published=False)
    ContentFileFactory.create(run=run)

    load_run(course, {"run_id": run.run_id, "published": new_published})

    assert mock_loaded_actions.call_count == (1 if new_published else 0)


@pytest.mark.parametrize(
    "etl_source",
    [
        ETLSource.mitxonline.value,
        ETLSource.xpro.value,
        ETLSource.oll.value,
    ],
)
@pytest.mark.parametrize("new_course_has_run", [True, False])
@pytest.mark.parametrize("old_course_test_mode", [True, False])
def test_load_run_deletes_moved_run(
    etl_source, new_course_has_run, old_course_test_mode
):
    """
    A run_id loaded under one course is deleted from every other course of the
    same source, test mode or not, so only the run the source lists now remains
    """
    old_course, new_course = LearningResourceFactory.create_batch(
        2, is_course=True, create_runs=False, etl_source=etl_source
    )
    old_course.test_mode = old_course_test_mode
    old_course.save()
    old_run = LearningResourceRunFactory.create(learning_resource=old_course)
    ContentFileFactory.create(run=old_run)
    if new_course_has_run:
        LearningResourceRunFactory.create(
            learning_resource=new_course, run_id=old_run.run_id
        )

    run = load_run(new_course, {"run_id": old_run.run_id})

    assert list(LearningResourceRun.objects.filter(run_id=old_run.run_id)) == [run]
    assert run.learning_resource == new_course
    assert not ContentFile.objects.filter(run_id=old_run.id).exists()


@pytest.mark.parametrize(
    ("other_etl_source", "etl_source", "resource_type"),
    [
        # same run_id in another source
        (
            ETLSource.xpro.value,
            ETLSource.mitxonline.value,
            LearningResourceType.course.name,
        ),
        # a source whose run_ids aren't edX course run keys
        (ETLSource.ocw.value, ETLSource.ocw.value, LearningResourceType.course.name),
        # program runs never move
        (
            ETLSource.mitxonline.value,
            ETLSource.mitxonline.value,
            LearningResourceType.program.name,
        ),
    ],
)
def test_load_run_keeps_run_id_under_other_resources(
    other_etl_source, etl_source, resource_type
):
    """Runs are only deleted as moved within one edX-style source's courses"""
    other_run = LearningResourceRunFactory.create(
        learning_resource=LearningResourceFactory.create(
            resource_type=resource_type,
            etl_source=other_etl_source,
            create_runs=False,
        )
    )
    resource = LearningResourceFactory.create(
        resource_type=resource_type, etl_source=etl_source, create_runs=False
    )

    load_run(resource, {"run_id": other_run.run_id})

    assert LearningResourceRun.objects.filter(id=other_run.id).exists()


@pytest.mark.parametrize("parent_factory", [CourseFactory, ProgramFactory])
@pytest.mark.parametrize("topics_exist", [True, False])
def test_load_topics(mocker, parent_factory, topics_exist):
    """Test that load_topics assigns topics to the parent object"""

    topics = (
        LearningResourceTopicFactory.create_batch(3)
        if topics_exist
        else LearningResourceTopicFactory.build_batch(3)
    )
    parent = parent_factory.create()
    total_topic_count = len(topics) if topics_exist else 0

    load_topics(parent.learning_resource, [])

    assert parent.learning_resource.topics.count() == 0

    load_topics(parent.learning_resource, [{"name": topic.name} for topic in topics])

    assert parent.learning_resource.topics.count() == total_topic_count

    load_topics(parent.learning_resource, None)

    assert parent.learning_resource.topics.count() == total_topic_count

    load_topics(parent.learning_resource, [])

    assert parent.learning_resource.topics.count() == 0


@pytest.mark.parametrize("instructor_exists", [True, False])
def test_load_instructors(instructor_exists):
    """Test that load_instructors creates and/or assigns instructors to the course run"""
    instructors = (
        LearningResourceInstructorFactory.create_batch(3)
        if instructor_exists
        else LearningResourceInstructorFactory.build_batch(3)
    )
    run = LearningResourceRunFactory.create(no_instructors=True)

    assert run.instructors.count() == 0

    load_instructors(
        run, [{"full_name": instructor.full_name} for instructor in instructors]
    )

    assert run.instructors.count() == len(instructors)
    # Instructors should maintain their original order
    assert [i.full_name for i in instructors] == [
        i.full_name for i in run.instructors.all()
    ]


def test_load_instructors_dupe_full_names():
    """Test that no dupe instructors are created and no integrity errors are raised"""
    instructor_data = [
        {"full_name": "John Doe", "first_name": "John", "last_name": "Doe"},
        {"full_name": "", "first_name": "John", "last_name": "Doe"},
        {"full_name": None, "first_name": "John", "last_name": "Doe"},
        {"full_name": "John Doe", "email": "johndoe@test.edu"},
        {"first_name": "John", "last_name": "Doe", "profession": "QA analyst"},
    ]
    run = LearningResourceRunFactory.create(no_instructors=True)

    assert run.instructors.count() == 0

    load_instructors(run, instructor_data)

    assert run.instructors.count() == 1
    assert run.instructors.first().full_name == "John Doe"
    assert run.instructors.first().first_name == "John"
    assert run.instructors.first().last_name == "Doe"


def test_load_instructors_no_full_name():
    """Test that instructors with no full name are not created"""
    instructor_data = [
        {"full_name": " ", "first_name": "", "last_name": " "},
        {"full_name": "", "first_name": None, "last_name": ""},
        {"full_name": None, "first_name": "", "last_name": None},
    ]
    run = LearningResourceRunFactory.create(no_instructors=True)

    assert run.instructors.count() == 0
    load_instructors(run, instructor_data)
    assert run.instructors.count() == 0


@pytest.mark.parametrize("parent_factory", [CourseFactory, ProgramFactory])
@pytest.mark.parametrize("offeror_exists", [True, False])
@pytest.mark.parametrize("has_other_offered_by", [True, False])
@pytest.mark.parametrize("null_data", [True, False])
def test_load_offered_bys(
    parent_factory, offeror_exists, has_other_offered_by, null_data
):
    """Test that load_offered_bys creates and/or assigns offeror to the parent object"""
    resource = parent_factory.create().learning_resource
    LearningResourceOfferor.objects.all().delete()

    ocw_offeror = (
        LearningResourceOfferorFactory.create(is_ocw=True) if offeror_exists else None
    )
    mitx_offeror = LearningResourceOfferorFactory.create(is_mitx=True)

    resource.offered_by = mitx_offeror if has_other_offered_by else None
    resource.save()

    expected = None
    if offeror_exists and not null_data:
        expected = ocw_offeror

    load_offered_by(resource, None if null_data else {"name": "MIT OpenCourseWare"})

    assert resource.offered_by == expected


@pytest.mark.parametrize("prune", [True, False])
def test_load_courses(mocker, prune):
    """Test that load_courses calls the expected functions"""

    course_to_unpublish = CourseFactory.create(etl_source=ETLSource.xpro.name)
    courses = CourseFactory.create_batch(3, etl_source=ETLSource.xpro.name)

    courses_data = [
        {"readable_id": course.learning_resource.readable_id} for course in courses
    ]

    mock_load_course = mocker.patch(
        "learning_resources.etl.loaders.load_course",
        autospec=True,
        side_effect=[course.learning_resource for course in courses],
    )
    config = CourseLoaderConfig(prune=prune)
    load_courses(ETLSource.xpro.name, courses_data, config=config)
    assert mock_load_course.call_count == len(courses)
    for course_data in courses_data:
        mock_load_course.assert_any_call(course_data, config=config)
    course_to_unpublish.refresh_from_db()
    assert course_to_unpublish.learning_resource.published is not prune


@pytest.mark.parametrize("prune_empty", [True, False])
def test_load_courses_empty(prune_empty):
    """An empty course set prunes the source only when prune_empty is set"""
    course = CourseFactory.create(etl_source=ETLSource.xpro.name)
    test_mode_course = CourseFactory.create(
        etl_source=ETLSource.xpro.name, learning_resource__test_mode=True
    )

    assert (
        load_courses(
            ETLSource.xpro.name, [], config=CourseLoaderConfig(prune_empty=prune_empty)
        )
        == []
    )

    course.refresh_from_db()
    test_mode_course.refresh_from_db()
    assert course.learning_resource.published is not prune_empty
    assert test_mode_course.learning_resource.published is True


@pytest.mark.parametrize("resource_type", ["course", "program"])
def test_prune_leaves_unpublished_resources_alone(mocker, resource_type):
    """A prune doesn't save or requeue search removal for one already unpublished"""
    factory = CourseFactory if resource_type == "course" else ProgramFactory
    published = factory.create(learning_resource__etl_source=ETLSource.mitpe.name)
    unpublished = factory.create(
        learning_resource__etl_source=ETLSource.mitpe.name,
        learning_resource__published=False,
    )
    updated_on = unpublished.learning_resource.updated_on
    mock_unpublished_actions = mocker.patch(
        "learning_resources.etl.loaders.resource_unpublished_actions"
    )

    if resource_type == "course":
        load_courses(
            ETLSource.mitpe.name, [], config=CourseLoaderConfig(prune_empty=True)
        )
    else:
        load_programs(
            ETLSource.mitpe.name, [], config=ProgramLoaderConfig(prune_empty=True)
        )

    published.learning_resource.refresh_from_db()
    unpublished.learning_resource.refresh_from_db()
    assert published.learning_resource.published is False
    assert unpublished.learning_resource.updated_on == updated_on
    mock_unpublished_actions.assert_called_once_with(published.learning_resource)


def test_load_courses_skips_write_when_not_owned(mocker):
    """load_courses should no-op (no writes, no prune) for a pair legacy does not own"""
    ETLSourceOwnershipFactory.create(
        etl_source=ETLSource.see.name,
        resource_type=LearningResourceType.course.name,
        owner=ETLSourceOwnership.Pipeline.WEBHOOK,
    )
    course_to_unpublish = CourseFactory.create(etl_source=ETLSource.see.name)

    mock_load_course = mocker.patch(
        "learning_resources.etl.loaders.load_course", autospec=True
    )

    result = load_courses(
        ETLSource.see.name,
        [{"readable_id": "some-course"}],
        config=CourseLoaderConfig(prune=True),
    )

    assert result == []
    mock_load_course.assert_not_called()
    course_to_unpublish.refresh_from_db()
    assert course_to_unpublish.learning_resource.published is True


def test_load_programs(mocker):
    """Test that load_programs calls the expected functions"""
    program_data = [{"courses": [{"platform": "a"}, {}], "id": 5}]

    mock_load_program = mocker.patch(
        "learning_resources.etl.loaders.load_program",
        autospec=True,
        return_value=ProgramLoadResult(
            resource=ProgramFactory.create().learning_resource,
            created=True,
            child_programs_data=[],
        ),
    )
    load_programs("mitx", program_data, config=ProgramLoaderConfig(prune=True))
    assert mock_load_program.call_count == len(program_data)


@pytest.mark.parametrize("prune_empty", [True, False])
def test_load_programs_empty(prune_empty):
    """An empty program set prunes the source only when prune_empty is set"""
    program = ProgramFactory.create(learning_resource__etl_source=ETLSource.mitpe.name)

    assert (
        load_programs(
            ETLSource.mitpe.name,
            [],
            config=ProgramLoaderConfig(prune_empty=prune_empty),
        )
        == []
    )

    program.refresh_from_db()
    assert program.learning_resource.published is not prune_empty


@pytest.mark.parametrize(
    ("course_owner", "fetch_only"),
    [
        (ETLSourceOwnership.Pipeline.LEGACY, False),
        (ETLSourceOwnership.Pipeline.WEBHOOK, True),
    ],
)
def test_load_programs_does_not_write_courses_it_does_not_own(
    mock_upsert_tasks, course_owner, fetch_only
):
    """A program's courses are only fetched when another pipeline owns the courses"""
    platform = LearningResourcePlatformFactory.create()
    ETLSourceOwnershipFactory.create(
        etl_source=ETLSource.mitpe.name,
        resource_type=LearningResourceType.course.name,
        owner=course_owner,
    )
    course = CourseFactory.create(
        platform=platform.code, etl_source=ETLSource.mitpe.name
    ).learning_resource
    title = course.title

    run = {
        "run_id": "program-run",
        "enrollment_start": "2026-01-01T00:00:00Z",
        "start_date": "2026-01-01T00:00:00Z",
        "end_date": "2027-01-01T00:00:00Z",
    }
    result = load_programs(
        ETLSource.mitpe.name,
        [
            {
                "readable_id": "program-1",
                "platform": platform.code,
                "etl_source": ETLSource.mitpe.name,
                "title": "Program",
                "runs": [run],
                "courses": [
                    {
                        "readable_id": course.readable_id,
                        "platform": platform.code,
                        "etl_source": ETLSource.mitpe.name,
                        "title": "Rewritten by the program",
                        "runs": [{**run, "run_id": "course-run"}],
                    }
                ],
            }
        ],
        config=ProgramLoaderConfig(prune=True, courses=CourseLoaderConfig()),
    )

    course.refresh_from_db()
    assert (course.title == title) is fetch_only
    assert list(result[0].children.values_list("child_id", flat=True)) == [course.id]


def test_load_programs_skips_write_when_not_owned(mocker):
    """load_programs should no-op (no writes, no prune) for a pair legacy does not own"""
    ETLSourceOwnershipFactory.create(
        etl_source=ETLSource.see.name,
        resource_type=LearningResourceType.program.name,
        owner=ETLSourceOwnership.Pipeline.WEBHOOK,
    )
    program_to_unpublish = ProgramFactory.create(
        learning_resource__etl_source=ETLSource.see.name
    )

    mock_load_program = mocker.patch(
        "learning_resources.etl.loaders.load_program", autospec=True
    )

    result = load_programs(
        ETLSource.see.name,
        [{"courses": [], "id": 1}],
        config=ProgramLoaderConfig(prune=True),
    )

    assert result == []
    mock_load_program.assert_not_called()
    program_to_unpublish.refresh_from_db()
    assert program_to_unpublish.learning_resource.published is True


@pytest.fixture
def mitxonline_program_children_fixture(mocker, settings):
    """
    Set up topics/platform, patch _fetch_courses_by_ids, and return the parsed
    mitxonline_program_children_loader JSON fixture.
    """
    set_up_topics(is_mitx=True)
    LearningResourcePlatformFactory.create(code=PlatformType.mitxonline.name)

    with open("./test_json/mitxonline_program_children_loader.json") as f:  # noqa: PTH123
        fixture_data = json.load(f)

    mocker.patch(
        "learning_resources.etl.mitxonline._fetch_courses_by_ids",
        side_effect=lambda course_ids: [
            course
            for course in fixture_data["courses"]
            if course["id"] in set(course_ids)
        ],
    )
    settings.MITX_ONLINE_BASE_URL = "https://mitxonline.mit.edu"
    return fixture_data


def test_load_programs_with_child_program_relationships(
    mitxonline_program_children_fixture,
):
    """End-to-end loader test for mixed child course/program relationships."""
    transformed_programs = list(
        transform_programs(mitxonline_program_children_fixture["programs"])
    )
    load_programs(
        ETLSource.mitxonline.name,
        transformed_programs,
        config=ProgramLoaderConfig(prune=False),
    )

    parent_resource = LearningResource.objects.get(readable_id="mitx-parent-program")
    child_program_resource = LearningResource.objects.get(
        readable_id="mitx-child-program"
    )
    child_course_display_program_resource = LearningResource.objects.get(
        readable_id="mitx-child-program-displayed-as-course"
    )

    child_program_rel = LearningResourceRelationship.objects.get(
        parent=parent_resource,
        child=child_program_resource,
    )
    child_course_display_rel = LearningResourceRelationship.objects.get(
        parent=parent_resource,
        child=child_course_display_program_resource,
    )

    assert (
        child_program_rel.relation_type
        == LearningResourceRelationTypes.PROGRAM_PROGRAMS
    )
    assert (
        child_course_display_rel.relation_type
        == LearningResourceRelationTypes.PROGRAM_COURSES
    )

    child_program_positions = list(
        parent_resource.children.filter(
            child__resource_type=LearningResourceType.program.name
        )
        .order_by("position")
        .values_list("position", flat=True)
    )
    assert child_program_positions == sorted(set(child_program_positions))


def test_load_program_honors_explicit_course_position(mock_upsert_tasks):
    """An explicit `position` on each course_data entry should be honored, preserving gaps for pass 2 to fill."""
    platform = LearningResourcePlatformFactory.create()
    program = ProgramFactory.build(courses=[], platform=platform.code)
    courses = CourseFactory.create_batch(3, platform=platform.code)

    # Simulate gaps where pass 2 would later insert display_mode="course"
    # child programs at positions 0 and 2.
    program_courses = [
        {
            "readable_id": courses[0].learning_resource.readable_id,
            "platform": platform.code,
            "availability": courses[0].learning_resource.availability,
            "position": 1,
        },
        {
            "readable_id": courses[1].learning_resource.readable_id,
            "platform": platform.code,
            "availability": courses[1].learning_resource.availability,
            "position": 3,
        },
        {
            "readable_id": courses[2].learning_resource.readable_id,
            "platform": platform.code,
            "availability": courses[2].learning_resource.availability,
            "position": 4,
        },
    ]

    result, _, _ = load_program(
        {
            "platform": platform.code,
            "readable_id": program.learning_resource.readable_id,
            "professional": False,
            "title": program.learning_resource.title,
            "url": program.learning_resource.url,
            "image": {"url": program.learning_resource.image.url},
            "published": True,
            "runs": [
                {
                    "run_id": program.learning_resource.readable_id,
                    "start_date": "2024-01-01T00:00:00Z",
                    "enrollment_start": "2023-12-01T00:00:00Z",
                    "end_date": "2024-06-01T00:00:00Z",
                }
            ],
            "availability": program.learning_resource.availability,
            "courses": program_courses,
        },
    )

    positions_by_readable = {
        rel.child.readable_id: rel.position for rel in result.children.all()
    }
    assert positions_by_readable == {
        courses[0].learning_resource.readable_id: 1,
        courses[1].learning_resource.readable_id: 3,
        courses[2].learning_resource.readable_id: 4,
    }


def test_load_programs_orders_courses_by_req_tree_with_display_mode_course_children(
    mitxonline_program_children_fixture,
):
    """
    PROGRAM_COURSES children should land in req_tree order, interleaving
    display_mode="course" sub-programs among regular courses.
    """
    transformed = list(
        transform_programs(mitxonline_program_children_fixture["programs"])
    )
    load_programs(
        ETLSource.mitxonline.name,
        transformed,
        config=ProgramLoaderConfig(prune=False),
    )

    parent_resource = LearningResource.objects.get(readable_id="mitx-parent-program")
    program_courses = (
        parent_resource.children.filter(
            relation_type=LearningResourceRelationTypes.PROGRAM_COURSES.value
        )
        .order_by("position")
        .values_list("child__readable_id", flat=True)
    )
    assert list(program_courses) == [
        "course-10",
        "course-70",
        "mitx-child-program-displayed-as-course",
    ]


def test_load_programs_appends_program_program_children_after_courses(
    mitxonline_program_children_fixture,
):
    """PROGRAM_PROGRAMS children must sit at positions strictly greater than every PROGRAM_COURSES position so pass 2's display_mode="course" children don't collide with them."""
    transformed = list(
        transform_programs(mitxonline_program_children_fixture["programs"])
    )
    load_programs(
        ETLSource.mitxonline.name,
        transformed,
        config=ProgramLoaderConfig(prune=False),
    )

    parent_resource = LearningResource.objects.get(readable_id="mitx-parent-program")
    program_courses_max = max(
        parent_resource.children.filter(
            relation_type=LearningResourceRelationTypes.PROGRAM_COURSES.value
        ).values_list("position", flat=True)
    )
    program_programs_positions = list(
        parent_resource.children.filter(
            relation_type=LearningResourceRelationTypes.PROGRAM_PROGRAMS.value
        ).values_list("position", flat=True)
    )
    assert program_programs_positions, "expected at least one PROGRAM_PROGRAMS child"
    assert min(program_programs_positions) > program_courses_max


def test_create_child_program_relationships_uses_existing_max_position():
    """New child without explicit position should land at existing_max + 1."""
    platform = LearningResourcePlatformFactory.create(code=PlatformType.mitxonline.name)
    parent = ProgramFactory.create(
        platform=platform.code,
        learning_resource__readable_id="parent-with-existing-children",
    ).learning_resource
    existing_child = CourseFactory.create(platform=platform.code).learning_resource
    LearningResourceRelationship.objects.create(
        parent=parent,
        child=existing_child,
        relation_type=LearningResourceRelationTypes.PROGRAM_COURSES.value,
        position=5,
    )
    new_child_program = ProgramFactory.create(
        platform=platform.code,
        learning_resource__readable_id="new-child-program",
    ).learning_resource

    loaders._create_child_program_relationships(  # noqa: SLF001
        [
            (
                parent,
                [{"readable_id": new_child_program.readable_id}],
            )
        ]
    )

    new_rel = LearningResourceRelationship.objects.get(
        parent=parent, child=new_child_program
    )
    assert new_rel.position == 6


def test_load_programs_idempotent_child_relationships(
    mitxonline_program_children_fixture,
):
    """Running load_programs twice should not duplicate child program relationships."""
    for _ in range(2):
        # Re-transform each iteration since transform_programs pops keys.
        transformed = list(
            transform_programs(mitxonline_program_children_fixture["programs"])
        )
        load_programs(
            ETLSource.mitxonline.name,
            transformed,
            config=ProgramLoaderConfig(prune=False),
        )

    parent_resource = LearningResource.objects.get(readable_id="mitx-parent-program")
    # Should have exactly 2 child-program relationships, not 4
    program_child_count = parent_resource.children.filter(
        child__resource_type=LearningResourceType.program.name
    ).count()
    assert program_child_count == 2


@pytest.mark.parametrize("is_published", [True, False])
@pytest.mark.parametrize("calc_score", [True, False])
def test_load_content_files(mocker, is_published, calc_score):
    """Test that load_content_files calls the expected functions"""
    course = LearningResourceFactory.create(is_course=True, create_runs=False)
    course_run = LearningResourceRunFactory.create(
        published=is_published, learning_resource=course
    )
    LearningResourceRunFactory.create(
        published=is_published,
        learning_resource=course,
        start_date=now_in_utc() - timedelta(days=365),
    )
    assert course.runs.count() == 2

    deleted_content_file = ContentFileFactory.create(run=course_run)
    deleted_content_file_learning_resource = LearningResourceFactory.create(
        resource_type=LearningResourceType.document.value,
    )
    deleted_content_file.direct_learning_resource = (
        deleted_content_file_learning_resource
    )
    deleted_content_file.save()

    returned_content_file_id = deleted_content_file.id + 1

    content_data = [{"a": "b"}, {"a": "c"}]
    mock_load_content_file = mocker.patch(
        "learning_resources.etl.loaders.load_content_file",
        return_value=returned_content_file_id,
        autospec=True,
    )
    mock_bulk_index = mocker.patch(
        "learning_resources_search.plugins.tasks.index_run_content_files.si",
    )
    mock_bulk_delete = mocker.patch(
        "learning_resources_search.plugins.tasks.deindex_run_content_files.si",
        autospec=True,
    )

    mocker.patch(
        "learning_resources_search.indexing_api.deindex_run_content_files",
        autospec=True,
    )
    mock_calc_score = mocker.patch(
        "learning_resources.etl.loaders.calculate_completeness"
    )
    load_content_files(course_run, content_data, calc_completeness=calc_score)
    assert mock_load_content_file.call_count == len(content_data)
    assert mock_bulk_index.call_count == (1 if is_published else 0)
    assert mock_bulk_delete.call_count == 0 if is_published else 1
    assert mock_calc_score.call_count == (1 if calc_score else 0)
    deleted_content_file.refresh_from_db()
    deleted_content_file_learning_resource.refresh_from_db()

    assert not deleted_content_file.published
    assert not deleted_content_file_learning_resource.published


def test_load_content_files_empty_input_preserves_existing_files(mocker):
    """Empty ingests should not unpublish or delete existing content files."""
    course = LearningResourceFactory.create(is_course=True, create_runs=False)
    course_run = LearningResourceRunFactory.create(
        published=True, learning_resource=course
    )
    existing_content_file = ContentFileFactory.create(run=course_run, published=True)
    existing_direct_resource = LearningResourceFactory.create(
        resource_type=LearningResourceType.document.value,
        published=True,
    )
    existing_content_file.direct_learning_resource = existing_direct_resource
    existing_content_file.save()

    mock_log_error = mocker.patch("learning_resources.etl.loaders.log.error")
    mock_content_files_loaded_actions = mocker.patch(
        "learning_resources.etl.loaders.content_files_loaded_actions",
        autospec=True,
    )

    result = load_content_files(course_run, [], calc_completeness=False)

    assert result == []
    mock_log_error.assert_called_once()
    mock_content_files_loaded_actions.assert_not_called()

    existing_content_file.refresh_from_db()
    existing_direct_resource.refresh_from_db()
    assert existing_content_file.published
    assert existing_direct_resource.published


def test_load_content_files_all_none_ids_preserves_existing_files(mocker):
    """
    If every load_content_file call swallows an exception and returns None,
    those None ids are skipped and the resulting id list is empty.
    load_content_files must treat that as an empty ingest and preserve
    the existing published content files.
    """
    course = LearningResourceFactory.create(is_course=True, create_runs=False)
    course_run = LearningResourceRunFactory.create(
        published=True, learning_resource=course
    )
    existing_content_file = ContentFileFactory.create(run=course_run, published=True)
    existing_direct_resource = LearningResourceFactory.create(
        resource_type=LearningResourceType.document.value,
        published=True,
    )
    existing_content_file.direct_learning_resource = existing_direct_resource
    existing_content_file.save()

    mocker.patch(
        "learning_resources.etl.loaders.load_content_file",
        return_value=None,
        autospec=True,
    )
    mock_log_error = mocker.patch("learning_resources.etl.loaders.log.error")
    mock_content_files_loaded_actions = mocker.patch(
        "learning_resources.etl.loaders.content_files_loaded_actions",
        autospec=True,
    )

    result = load_content_files(
        course_run,
        [{"title": "doomed-1"}, {"title": "doomed-2"}],
        calc_completeness=False,
    )

    assert result == []
    mock_log_error.assert_called_once()
    mock_content_files_loaded_actions.assert_not_called()

    existing_content_file.refresh_from_db()
    existing_direct_resource.refresh_from_db()
    assert existing_content_file.published
    assert existing_direct_resource.published


def test_load_content_files_does_not_update_already_unpublished_stale_files(mocker):
    """Already-unpublished stale files should be left untouched so updated_on retention clock is preserved."""
    course = LearningResourceFactory.create(is_course=True, create_runs=False)
    course_run = LearningResourceRunFactory.create(
        published=True, learning_resource=course
    )

    kept_content_file = ContentFileFactory.create(run=course_run, published=True)
    stale_published_file = ContentFileFactory.create(run=course_run, published=True)
    stale_unpublished_file = ContentFileFactory.create(run=course_run, published=False)

    old_timestamp = now_in_utc() - timedelta(days=20)
    ContentFile.objects.filter(id=stale_unpublished_file.id).update(
        updated_on=old_timestamp
    )

    mocker.patch(
        "learning_resources.etl.loaders.load_content_file",
        return_value=kept_content_file.id,
        autospec=True,
    )
    mocker.patch(
        "learning_resources.etl.loaders.content_files_loaded_actions",
        autospec=True,
    )

    result = load_content_files(
        course_run, [{"title": "kept"}], calc_completeness=False
    )

    assert result == [kept_content_file.id]

    stale_published_file.refresh_from_db()
    stale_unpublished_file.refresh_from_db()
    assert stale_published_file.published is False
    assert stale_unpublished_file.published is False
    assert stale_unpublished_file.updated_on == old_timestamp


@pytest.mark.parametrize("has_release_date", [False, True])
def test_load_content_files_failed_keys_untouched(mocker, has_release_date):
    """
    Only files missing from this load are unpublished: failed ones, and a loaded
    one's direct resource, are left alone. release_date is never cleared.
    """
    course = LearningResourceFactory.create(is_course=True, create_runs=False)
    course_run = LearningResourceRunFactory.create(
        published=True, learning_resource=course
    )
    release_date = now_in_utc() + timedelta(days=5) if has_release_date else None
    direct_resource = LearningResourceFactory.create(published=True)
    loaded_cf, failed_cf, stale_cf = (
        ContentFileFactory.create(
            run=course_run,
            published=True,
            key=key,
            release_date=release_date,
            direct_learning_resource=direct_resource if key == "loaded-key" else None,
        )
        for key in ("loaded-key", "failed-key", "stale-key")
    )

    mocker.patch(
        "learning_resources.etl.loaders.load_content_file",
        return_value=loaded_cf.id,
        autospec=True,
    )
    mocker.patch(
        "learning_resources.etl.loaders.content_files_loaded_actions",
        autospec=True,
    )

    result = load_content_files(
        course_run,
        [{"key": "loaded-key", "content": "text"}],
        failed_keys=["failed-key"],
    )

    assert result == [loaded_cf.id]

    for obj in (loaded_cf, failed_cf, stale_cf, direct_resource):
        obj.refresh_from_db()
    assert (loaded_cf.published, loaded_cf.release_date) == (True, release_date)
    assert direct_resource.published is True
    assert (failed_cf.published, failed_cf.release_date) == (True, release_date)
    assert (stale_cf.published, stale_cf.release_date) == (False, release_date)


def test_load_content_files_keeps_a_file_that_fails_to_save(mocker):
    """A file the load couldn't save is reported and is not unpublished"""
    course = LearningResourceFactory.create(is_course=True, create_runs=False)
    course_run = LearningResourceRunFactory.create(
        published=True, learning_resource=course
    )
    loaded_cf, failing_cf = (
        ContentFileFactory.create(run=course_run, published=True, key=key)
        for key in ("loaded-key", "failing-key")
    )
    mocker.patch(
        "learning_resources.etl.loaders.load_content_file",
        side_effect=[loaded_cf.id, None],
        autospec=True,
    )
    mocker.patch(
        "learning_resources.etl.loaders.content_files_loaded_actions",
        autospec=True,
    )
    failed_keys = []

    load_content_files(
        course_run,
        [{"key": "loaded-key"}, {"key": "failing-key"}],
        failed_keys=failed_keys,
    )

    failing_cf.refresh_from_db()
    assert failing_cf.published is True
    assert failed_keys == ["failing-key"]


def test_load_content_files_keeps_a_failed_save_with_no_failed_keys(mocker):
    """The caller doesn't need to pass failed_keys for a failed save to be kept"""
    course = LearningResourceFactory.create(is_course=True, create_runs=False)
    course_run = LearningResourceRunFactory.create(
        published=True, learning_resource=course
    )
    loaded_cf, failing_cf = (
        ContentFileFactory.create(run=course_run, published=True, key=key)
        for key in ("loaded-key", "failing-key")
    )
    mocker.patch(
        "learning_resources.etl.loaders.load_content_file",
        side_effect=[loaded_cf.id, None],
        autospec=True,
    )
    mocker.patch(
        "learning_resources.etl.loaders.content_files_loaded_actions",
        autospec=True,
    )

    load_content_files(course_run, [{"key": "loaded-key"}, {"key": "failing-key"}])

    failing_cf.refresh_from_db()
    assert failing_cf.published is True


def test_load_content_files_prune_false_leaves_missing_files_published(mocker):
    """A load that may be partial unpublishes nothing but still runs its actions"""
    course = LearningResourceFactory.create(is_course=True, create_runs=False)
    course_run = LearningResourceRunFactory.create(
        published=True, learning_resource=course
    )
    loaded_cf, missing_cf = (
        ContentFileFactory.create(run=course_run, published=True, key=key)
        for key in ("loaded-key", "missing-key")
    )
    mocker.patch(
        "learning_resources.etl.loaders.load_content_file",
        return_value=loaded_cf.id,
        autospec=True,
    )
    mock_actions = mocker.patch(
        "learning_resources.etl.loaders.content_files_loaded_actions",
        autospec=True,
    )

    load_content_files(course_run, [{"key": "loaded-key"}], prune=False)

    missing_cf.refresh_from_db()
    assert missing_cf.published is True
    mock_actions.assert_called_once_with(run=course_run)


@pytest.mark.parametrize(
    ("owner", "writes"),
    [
        (ETLSourceOwnership.Pipeline.LEGACY, True),
        (ETLSourceOwnership.Pipeline.WAREHOUSE, False),
    ],
)
def test_load_content_files_skips_write_when_not_owned(mocker, owner, writes):
    """load_content_files writes and prunes only when legacy owns the source's content files"""
    course = LearningResourceFactory.create(
        is_course=True, create_runs=False, etl_source=ETLSource.xpro.name
    )
    course_run = LearningResourceRunFactory.create(
        published=True, learning_resource=course
    )
    ETLSourceOwnershipFactory.create(
        etl_source=ETLSource.xpro.name, resource_type=CONTENT_FILE, owner=owner
    )
    kept_cf = ContentFileFactory.create(run=course_run, published=True)
    stale_cf = ContentFileFactory.create(run=course_run, published=True)

    mock_load_content_file = mocker.patch(
        "learning_resources.etl.loaders.load_content_file",
        return_value=kept_cf.id,
        autospec=True,
    )
    mock_loaded_actions = mocker.patch(
        "learning_resources.etl.loaders.content_files_loaded_actions",
        autospec=True,
    )

    result = load_content_files(course_run, [{"key": kept_cf.key}])

    assert result == ([kept_cf.id] if writes else [])
    assert mock_load_content_file.called is writes
    assert mock_loaded_actions.called is writes
    stale_cf.refresh_from_db()
    assert stale_cf.published is not writes


@pytest.mark.parametrize("test_mode", [True, False])
def test_load_test_mode_resource_content_files(
    mocker, mock_course_archive_bucket, test_mode
):
    """Test that load_content_files calls the expected functions"""

    course = LearningResourceFactory.create(
        is_course=True,
        create_runs=False,
        test_mode=test_mode,
        published=False,
        etl_source=ETLSource.xpro.name,
    )
    course_run = LearningResourceRunFactory.create(
        published=True, learning_resource=course, checksum="testing124"
    )

    ContentFileFactory.create(run=course_run)

    content_data = [{"a": "b"}, {"a": "c"}]

    mock_load_content_files = mocker.patch(
        "learning_resources.etl.edx_shared.load_content_files",
        autospec=True,
        return_value=[],
    )
    mocker.patch(
        "learning_resources.etl.edx_shared.transform_content_files",
        return_value=iter(content_data),
    )
    mocker.patch(
        "learning_resources_search.plugins.tasks.deindex_run_content_files",
        autospec=True,
    )
    bucket = mock_course_archive_bucket.bucket
    with Path.open(
        Path("test_json/course-v1:MITxT+8.01.3x+3T2022.tar.gz"), "rb"
    ) as infile:
        bucket.put_object(
            Key=f"{get_s3_prefix_for_source(course.etl_source)}/{course.runs.first().run_id}/foo.tar.gz",
            Body=infile.read(),
            ACL="public-read",
        )
    mocker.patch(
        "learning_resources.etl.edx_shared.get_bucket_by_name",
        return_value=bucket,
    )
    sync_edx_course_files(
        course.etl_source,
        [course.id],
        [
            f"{get_s3_prefix_for_source(course.etl_source)}/{course.runs.first().run_id}/foo.tar.gz"
        ],
    )

    if test_mode:
        _, data_arg = mock_load_content_files.mock_calls[0].args
        assert list(data_arg) == content_data
    else:
        assert mock_load_content_files.call_count == 0


def test_load_content_file():
    """Test that load_content_file saves a ContentFile object"""
    learning_resource_run = LearningResourceRunFactory.create()

    props = model_to_dict(ContentFileFactory.build(run_id=learning_resource_run.id))
    props.pop("run")
    props.pop("id")

    result = load_content_file(learning_resource_run, props)

    assert ContentFile.objects.count() == 1

    # assert we got an integer back
    assert isinstance(result, int)

    loaded_file = ContentFile.objects.get(pk=result)
    assert loaded_file.run == learning_resource_run

    for key, value in props.items():
        assert getattr(loaded_file, key) == value, (
            f"Property {key} should equal {value}"
        )


def test_load_content_file_updates_existing():
    """Test that load_content_file updates an existing row for the same (run, key)"""
    learning_resource_run = LearningResourceRunFactory.create()
    existing = ContentFileFactory.create(run=learning_resource_run, key="some/key.pdf")

    result = load_content_file(
        learning_resource_run, {"key": "some/key.pdf", "title": "updated title"}
    )

    assert result == existing.id
    assert ContentFile.objects.filter(run=learning_resource_run).count() == 1
    existing.refresh_from_db()
    assert existing.title == "updated title"


def test_load_content_file_collapses_duplicates_keeps_summary():
    """MultipleObjectsReturned duplicates for (run, key) collapse onto the summary-bearing row"""
    with connection.cursor() as cur:
        cur.execute("DROP INDEX IF EXISTS contentfile_run_key_uniq")

    learning_resource_run = LearningResourceRunFactory.create()
    key = "shared/key.pdf"
    with_summary = ContentFileFactory.create(
        run=learning_resource_run,
        key=key,
        summary="an existing summary",
        flashcards=[{"question": "q", "answer": "a"}],
    )
    ContentFileFactory.create(run=learning_resource_run, key=key, summary="")

    result = load_content_file(
        learning_resource_run, {"key": key, "title": "new title"}
    )

    remaining = ContentFile.objects.filter(run=learning_resource_run, key=key)
    assert remaining.count() == 1
    kept = remaining.get()
    assert kept.id == with_summary.id
    assert result == with_summary.id
    assert kept.title == "new title"
    assert kept.summary == "an existing summary"
    assert kept.flashcards == [{"question": "q", "answer": "a"}]


def test_load_content_file_collapses_duplicates_keeps_latest_when_no_summary():
    """When neither duplicate has a summary, the one with the latest updated_on survives"""
    with connection.cursor() as cur:
        cur.execute("DROP INDEX IF EXISTS contentfile_run_key_uniq")

    learning_resource_run = LearningResourceRunFactory.create()
    key = "shared/key2.pdf"
    older = ContentFileFactory.create(run=learning_resource_run, key=key, summary="")
    newer = ContentFileFactory.create(run=learning_resource_run, key=key, summary="")
    ContentFile.objects.filter(id=older.id).update(
        updated_on=now_in_utc() - timedelta(days=1)
    )

    result = load_content_file(
        learning_resource_run, {"key": key, "title": "new title"}
    )

    remaining = ContentFile.objects.filter(run=learning_resource_run, key=key)
    assert remaining.count() == 1
    kept = remaining.get()
    assert kept.id == newer.id
    assert result == newer.id
    assert kept.title == "new title"


def test_load_problem_file():
    """Test that load_problem_file saves a TutorProblemFile object"""
    learning_resource_run = LearningResourceRunFactory.create()

    props = {
        "problem_title": "Problem 1",
        "type": "problem",
        "source_path": "ai/tutor/problems/Problem 1/problem/problem1",
        "content": "This is the content of the problem file.",
    }

    result = load_problem_file(learning_resource_run, props)

    # assert we got an integer back
    assert isinstance(result, int)

    assert TutorProblemFile.objects.count() == 1

    loaded_file = TutorProblemFile.objects.get(pk=result)
    assert loaded_file.run == learning_resource_run

    for key, value in props.items():
        assert getattr(loaded_file, key) == value, (
            f"Property {key} should equal {value}"
        )


def test_load_problem_files(mocker):
    """Test that load_content_files calls the expected functions"""
    course = LearningResourceFactory.create(is_course=True, create_runs=False)
    course_run = LearningResourceRunFactory.create(learning_resource=course)
    LearningResourceRunFactory.create(
        learning_resource=course,
        start_date=now_in_utc() - timedelta(days=365),
    )
    assert course.runs.count() == 2

    deleted_problem_file = TutorProblemFileFactory.create(run=course_run)

    content_data = [
        {
            "problem_title": "Problem 1",
            "type": "problem",
            "source_path": "ai/tutor/problems/Problem 1/problem/problem1",
        },
        {
            "problem_title": "Problem 1",
            "type": "solution",
            "source_path": "ai/tutor/problems/Problem 1/solution/sol1",
        },
    ]

    load_problem_files(course_run, content_data)

    assert TutorProblemFile.objects.filter(id=deleted_problem_file.id).exists() is False
    for file in content_data:
        assert TutorProblemFile.objects.filter(
            run=course_run, source_path=file["source_path"]
        ).exists()


def test_load_problem_files_retains_failed_source_paths():
    """Problem files whose extraction failed are not deleted as orphans"""
    run = LearningResourceRunFactory.create()
    failed = TutorProblemFileFactory.create(
        run=run, source_path="web_resources/ai/tutor/p1/failed.pdf"
    )
    orphan = TutorProblemFileFactory.create(
        run=run, source_path="web_resources/ai/tutor/p2/orphan.pdf"
    )

    load_problem_files(run, [], failed_source_paths=[failed.source_path])

    assert TutorProblemFile.objects.filter(id=failed.id).exists()
    assert not TutorProblemFile.objects.filter(id=orphan.id).exists()


def test_load_image():
    """Test that image resources are uniquely created or retrieved based on parameters"""
    resource_url = "https://mit.edu"
    LearningResourceImage.objects.filter(url=resource_url).delete()
    learning_resource = LearningResourceFactory.create()

    # first image should be different from second due to 'description' parameter
    image_a = load_image(learning_resource, image_data={"url": resource_url})
    image_b = load_image(
        learning_resource, image_data={"url": resource_url, "description": ""}
    )
    assert image_a.id != image_b.id

    # first image should be the same as third image since url and alt field matches
    image_c = load_image(
        learning_resource, image_data={"url": resource_url, "alt": None}
    )
    assert image_a.id == image_c.id

    # fourth image should have a totally new id since all fields are unique
    image_d = load_image(
        learning_resource,
        image_data={"url": resource_url, "alt": "test", "description": "new"},
    )
    assert image_d.id not in {image_a.id, image_b.id, image_c.id}


def test_load_content_file_error(mocker):
    """Test that an exception in load_content_file is logged"""
    learning_resource_run = LearningResourceRunFactory.create()
    mock_log = mocker.patch("learning_resources.etl.loaders.log.exception")
    load_content_file(learning_resource_run, {"uid": "badfile", "bad": "data"})
    mock_log.assert_called_once_with(
        "ERROR syncing course file %s for run %d", "badfile", learning_resource_run.id
    )


def build_podcast_data(learning_resource_offeror):
    """Build transformable data for a single podcast and its episodes"""
    podcast = PodcastFactory.build()
    podcast_data = model_to_dict(
        podcast.learning_resource, exclude=non_transformable_attributes
    )
    podcast_data["image"] = {"url": podcast.learning_resource.image.url}
    podcast_data["offered_by"] = {"name": learning_resource_offeror.name}
    podcast_data["episodes"] = [
        {
            **model_to_dict(
                episode.learning_resource, exclude=non_transformable_attributes
            ),
            "offered_by": {"name": learning_resource_offeror.name},
        }
        for episode in PodcastEpisodeFactory.build_batch(3)
    ]
    return podcast_data


def test_load_podcasts(learning_resource_offeror, podcast_platform):
    """Test load_podcasts"""

    podcasts_data = [build_podcast_data(learning_resource_offeror) for _ in range(3)]
    results = load_podcasts(
        podcasts_data, [data["readable_id"] for data in podcasts_data]
    )

    assert len(results) == len(podcasts_data)

    for result in results:
        assert isinstance(result, LearningResource)
        assert result.delivery == [LearningResourceDelivery.online.name]
        assert result.resource_type == LearningResourceType.podcast.name
        assert result.platform.code == PlatformType.podcast.name
        assert result.children.count() > 0
        for relation in result.children.all():
            assert (
                relation.child.resource_type
                == LearningResourceType.podcast_episode.name
            )
            assert (
                relation.relation_type
                == LearningResourceRelationTypes.PODCAST_EPISODES.value
            )


@pytest.mark.parametrize(
    "webhook_owned",
    [
        [LearningResourceType.podcast.name],
        [LearningResourceType.podcast.name, LearningResourceType.podcast_episode.name],
    ],
)
def test_load_podcasts_skips_when_legacy_does_not_own_every_type(
    learning_resource_offeror, podcast_platform, webhook_owned
):
    """The legacy ETL neither loads nor unpublishes once it loses any podcast type"""
    for resource_type in webhook_owned:
        ETLSourceOwnershipFactory.create(
            etl_source=ETLSource.podcast.name,
            resource_type=resource_type,
            owner=ETLSourceOwnership.Pipeline.WEBHOOK,
        )
    podcast = PodcastFactory.create().learning_resource

    loaded_data = build_podcast_data(learning_resource_offeror)
    assert load_podcasts([loaded_data], [loaded_data["readable_id"]]) == []

    podcast.refresh_from_db()
    assert podcast.published is True
    assert not LearningResource.objects.filter(
        readable_id=loaded_data["readable_id"]
    ).exists()


def test_load_podcasts_unpublish(learning_resource_offeror, podcast_platform):
    """Test load_podcasts when a podcast is no longer in the feed list"""
    podcast = PodcastFactory.create().learning_resource
    assert podcast.published is True
    assert podcast.children.count() > 0

    loaded_data = build_podcast_data(learning_resource_offeror)
    load_podcasts([loaded_data], [loaded_data["readable_id"]])

    podcast.refresh_from_db()

    assert podcast.published is False
    for relation in podcast.children.all():
        assert relation.child.published is False


def test_load_podcasts_preserves_tracked_feeds(
    learning_resource_offeror, podcast_platform
):
    """A tracked podcast that didn't load this run should stay published"""
    podcast = PodcastFactory.create().learning_resource
    loaded_data = build_podcast_data(learning_resource_offeror)
    assert podcast.children.count() > 0

    load_podcasts([loaded_data], [podcast.readable_id, loaded_data["readable_id"]])

    podcast.refresh_from_db()

    assert podcast.published is True
    for relation in podcast.children.all():
        assert relation.child.published is True


def test_load_podcasts_no_feeds_loaded(podcast_platform):
    """No feed loaded at all should leave the tracked podcasts alone"""
    podcast = PodcastFactory.create().learning_resource

    assert load_podcasts([], [podcast.readable_id]) == []

    podcast.refresh_from_db()

    assert podcast.published is True
    for relation in podcast.children.all():
        assert relation.child.published is True


def test_load_podcasts_untracked_unpublish(learning_resource_offeror, podcast_platform):
    """A podcast whose config is gone should be unpublished"""
    podcast = PodcastFactory.create().learning_resource
    loaded_data = build_podcast_data(learning_resource_offeror)

    load_podcasts([loaded_data], [loaded_data["readable_id"]])

    podcast.refresh_from_db()

    assert podcast.published is False
    for relation in podcast.children.all():
        assert relation.child.published is False


def test_load_podcasts_nothing_tracked_raises(podcast_platform):
    """Loading nothing should fail loudly rather than unpublish the catalog"""
    podcast = PodcastFactory.create().learning_resource

    with pytest.raises(ExtractException):
        load_podcasts([], [])

    podcast.refresh_from_db()

    assert podcast.published is True
    for relation in podcast.children.all():
        assert relation.child.published is True


@pytest.mark.parametrize("podcast_episode_exists", [True, False])
@pytest.mark.parametrize("is_published", [True, False])
def test_load_podcast_episode(  # noqa: PLR0913
    mock_upsert_tasks,
    django_capture_on_commit_callbacks,
    learning_resource_offeror,
    podcast_platform,
    podcast_episode_exists,
    is_published,
):
    """Test that load_podcast_episode loads the podcast episode"""
    podcast_episode = (
        LearningResourceFactory.create(published=is_published, is_podcast_episode=True)
        if podcast_episode_exists
        else LearningResourceFactory.build(
            published=is_published, is_podcast_episode=True
        )
    )

    props = model_to_dict(podcast_episode, exclude=non_transformable_attributes)
    props["image"] = {"url": podcast_episode.image.url}
    props["offered_by"] = {"name": learning_resource_offeror.name}
    topics = (
        podcast_episode.topics.all()
        if podcast_episode_exists
        else LearningResourceTopicFactory.build_batch(2)
    )
    props["topics"] = [model_to_dict(topic, exclude=["id"]) for topic in topics]

    with django_capture_on_commit_callbacks(execute=True):
        result = load_podcast_episode(props)

    assert PodcastEpisode.objects.count() == 1

    # assert we got a podcast episode back
    assert isinstance(result, LearningResource)
    assert result.resource_type == LearningResourceType.podcast_episode.name
    assert result.podcast_episode is not None

    for key, value in props.items():
        assert getattr(result, key) == value, f"Property {key} should equal {value}"

    if podcast_episode_exists and not is_published:
        mock_upsert_tasks.deindex_learning_resource_immutable_signature.assert_called_with(
            result.id, result.resource_type
        )
    elif is_published:
        mock_upsert_tasks.upsert_learning_resource_immutable_signature.assert_called_with(
            result.id
        )
    else:
        mock_upsert_tasks.upsert_learning_resource_immutable_signature.assert_not_called()
        mock_upsert_tasks.deindex_learning_resource.assert_not_called()


def test_load_podcast_no_episodes(mock_upsert_tasks, podcast_platform):
    """A podcast whose feed has no episodes is not loaded, and unpublished if it exists"""
    podcast = PodcastFactory.create().learning_resource
    assert podcast.resources.filter(published=True).exists()
    result = load_podcast(
        {"readable_id": podcast.readable_id, "published": True, "episodes": iter([])}
    )
    assert result is None
    podcast.refresh_from_db()
    assert podcast.published is False
    assert not podcast.resources.filter(published=True).exists()
    mock_upsert_tasks.deindex_learning_resource_immutable_signature.assert_called_with(
        podcast.id, podcast.resource_type
    )
    mock_upsert_tasks.batch_deindex_resources.assert_called_once()


def _episode_data(learning_resource_offeror, topics):
    """Build transformed data for a new podcast episode with these topic names"""
    episode = LearningResourceFactory.build(is_podcast_episode=True)
    data = model_to_dict(episode, exclude=non_transformable_attributes)
    data["image"] = {"url": episode.image.url}
    data["offered_by"] = {"name": learning_resource_offeror.name}
    data["topics"] = [{"name": name} for name in topics]
    return data


@pytest.mark.parametrize(
    ("model_topics", "expected_topics"),
    [(["Biology"], {"Biology"}), ([], {"History"})],
)
def test_load_podcast_episode_topics_from_decision_model(  # noqa: PLR0913
    mocker,
    learning_resource_offeror,
    podcast_platform,
    no_decision_model_topics,
    model_topics,
    expected_topics,
):
    """A new episode gets the model's topics, or the podcast's if the model has none"""
    for name in ("Biology", "History"):
        LearningResourceTopicFactory.create(name=name, parent=None)
    no_decision_model_topics.return_value = model_topics

    episode = load_podcast_episode(
        _episode_data(learning_resource_offeror, ["History"])
    )

    assert {topic.name for topic in episode.topics.all()} == expected_topics
    no_decision_model_topics.assert_called_once()


def test_load_podcast_episode_keeps_its_topics(
    learning_resource_offeror, podcast_platform, no_decision_model_topics
):
    """An episode that already has topics is not asked about again"""
    biology = LearningResourceTopicFactory.create(name="Biology", parent=None)
    LearningResourceTopicFactory.create(name="History", parent=None)
    data = _episode_data(learning_resource_offeror, ["History"])
    existing = LearningResourceFactory.create(
        is_podcast_episode=True,
        readable_id=data["readable_id"],
        platform=podcast_platform,
        topics=[biology],
    )

    episode = load_podcast_episode(data)

    assert episode.id == existing.id
    assert [topic.name for topic in episode.topics.all()] == ["Biology"]
    no_decision_model_topics.assert_not_called()


def test_load_podcast_episode_model_outage(
    learning_resource_offeror, podcast_platform, no_decision_model_topics
):
    """
    A new episode loaded while the model is down gets no topics rather than the
    podcast's, so the next load asks the model again
    """
    LearningResourceTopicFactory.create(name="History", parent=None)
    no_decision_model_topics.return_value = None

    episode = load_podcast_episode(
        _episode_data(learning_resource_offeror, ["History"])
    )

    assert not episode.topics.exists()


def test_load_podcast_episode_deleted_while_tagged(
    mocker, learning_resource_offeror, podcast_platform
):
    """An episode deleted while the model was answering is not indexed or returned"""
    mock_update_index = mocker.patch("learning_resources.etl.loaders.update_index")

    def delete_then_answer(resource):
        LearningResource.objects.filter(id=resource.id).delete()
        return []

    mocker.patch(
        "learning_resources.etl.loaders.similar_topics_action",
        side_effect=delete_then_answer,
    )

    assert load_podcast_episode(_episode_data(learning_resource_offeror, [])) is None
    mock_update_index.assert_not_called()


@pytest.mark.parametrize(
    ("created", "model_topics", "expected_topics", "asked"),
    [
        # a resource with topics keeps them and the model is not asked
        (False, ["Biology"], ["History"], False),
        # a new resource gets the model's topics
        (True, ["Biology"], ["Biology"], True),
        # no answer, or no topic likely enough: the topics are left alone
        (True, None, ["History"], True),
        (True, [], ["History"], True),
    ],
)
def test_load_model_topics(
    no_decision_model_topics, created, model_topics, expected_topics, asked
):
    """load_model_topics never clears a resource's topics"""
    biology = LearningResourceTopicFactory.create(name="Biology", parent=None)
    history = LearningResourceTopicFactory.create(name="History", parent=None)
    assert biology
    resource = LearningResourceFactory.create(topics=[history])
    no_decision_model_topics.return_value = model_topics

    load_model_topics(resource, created=created)

    assert [topic.name for topic in resource.topics.all()] == expected_topics
    assert no_decision_model_topics.called == asked


def test_load_model_topics_asks_about_an_untagged_resource(no_decision_model_topics):
    """An existing resource with no topics is asked about"""
    LearningResourceTopicFactory.create(name="Biology", parent=None)
    resource = LearningResourceFactory.create(topics=[])
    no_decision_model_topics.return_value = ["Biology"]

    load_model_topics(resource, created=False)

    assert [topic.name for topic in resource.topics.all()] == ["Biology"]


@pytest.mark.parametrize("change", ["unpublished", "tagged", "deleted"])
def test_load_model_topics_after_a_concurrent_change(no_decision_model_topics, change):
    """
    A resource unpublished, tagged or deleted while the model was answering is
    left as it is: the topics are saved onto the row as it is after the call
    """
    LearningResourceTopicFactory.create(name="Biology", parent=None)
    history = LearningResourceTopicFactory.create(name="History", parent=None)
    resource = LearningResourceFactory.create(topics=[], published=True)

    def change_then_answer(*args, **kwargs):
        if change == "unpublished":
            LearningResource.objects.filter(id=resource.id).update(published=False)
        elif change == "tagged":
            LearningResource.objects.get(id=resource.id).topics.set([history])
        else:
            LearningResource.objects.filter(id=resource.id).delete()
        return ["Biology"]

    no_decision_model_topics.side_effect = change_then_answer

    assert load_model_topics(resource, created=False) is (change != "deleted")

    stored = LearningResource.objects.filter(id=resource.id).first()
    if change == "deleted":
        assert stored is None
    else:
        assert stored.published is (change != "unpublished")
        assert [topic.name for topic in stored.topics.all()] == (
            ["History"] if change == "tagged" else []
        )


def test_load_model_topics_deleted_during_a_failed_call(no_decision_model_topics):
    """A resource deleted while the model call was failing is reported as gone"""
    resource = LearningResourceFactory.create(topics=[])

    def delete_then_fail(*args, **kwargs):
        LearningResource.objects.filter(id=resource.id).delete()

    no_decision_model_topics.side_effect = delete_then_fail

    assert load_model_topics(resource, created=False) is False


def test_load_model_topics_keeps_a_concurrent_update(no_decision_model_topics):
    """The model's topics are saved without undoing a change made meanwhile"""
    LearningResourceTopicFactory.create(name="Biology", parent=None)
    resource = LearningResourceFactory.create(topics=[], title="Old")

    def retitle_then_answer(*args, **kwargs):
        LearningResource.objects.filter(id=resource.id).update(title="New")
        return ["Biology"]

    no_decision_model_topics.side_effect = retitle_then_answer

    load_model_topics(resource, created=False)

    stored = LearningResource.objects.get(id=resource.id)
    assert stored.title == "New"
    assert resource.title == "New"
    assert [topic.name for topic in stored.topics.all()] == ["Biology"]


@pytest.mark.parametrize("configured", [True, False])
def test_load_podcast_topics(
    learning_resource_offeror, podcast_platform, no_decision_model_topics, configured
):
    """A podcast keeps its configured topics, and gets the model's if it has none"""
    for name in ("Biology", "History"):
        LearningResourceTopicFactory.create(name=name, parent=None)
    no_decision_model_topics.return_value = ["Biology"]
    podcast = PodcastFactory.build(episodes=[]).learning_resource
    podcast_data = model_to_dict(podcast, exclude=non_transformable_attributes)
    podcast_data["image"] = {"url": podcast.image.url}
    podcast_data["offered_by"] = {"name": learning_resource_offeror.name}
    podcast_data["topics"] = [{"name": "History"}] if configured else []
    podcast_data["episodes"] = [_episode_data(learning_resource_offeror, [])]

    result = load_podcast(podcast_data)

    assert [topic.name for topic in result.topics.all()] == (
        ["History"] if configured else ["Biology"]
    )
    # the episode is always asked, the podcast only when it has no topics
    assert no_decision_model_topics.call_count == (1 if configured else 2)


@pytest.mark.parametrize("podcast_exists", [True, False])
@pytest.mark.parametrize("is_published", [True, False])
def test_load_podcast(  # noqa: PLR0913
    mock_upsert_tasks,
    django_capture_on_commit_callbacks,
    learning_resource_offeror,
    podcast_platform,
    podcast_exists,
    is_published,
):
    """Test that load_podcast loads the podcast"""
    podcast = (
        PodcastFactory.create(episodes=[], is_unpublished=not is_published)
        if podcast_exists
        else PodcastFactory.build(episodes=[], is_unpublished=not is_published)
    ).learning_resource
    existing_podcast_episode = (
        PodcastEpisodeFactory.create(is_unpublished=not is_published).learning_resource
        if podcast_exists
        else None
    )
    if existing_podcast_episode:
        podcast.resources.set(
            [existing_podcast_episode],
            through_defaults={
                "relation_type": LearningResourceRelationTypes.PODCAST_EPISODES.value
            },
        )
        assert podcast.resources.count() == 1

    podcast_data = model_to_dict(podcast, exclude=non_transformable_attributes)
    podcast_data["title"] = "New Title"
    podcast_data["image"] = {"url": podcast.image.url}
    podcast_data["offered_by"] = {"name": learning_resource_offeror.name}
    topics = (
        podcast.topics.all()
        if podcast_exists
        else LearningResourceTopicFactory.build_batch(2)
    )
    podcast_data["topics"] = [model_to_dict(topic) for topic in topics]

    episode = PodcastEpisodeFactory.build().learning_resource
    episode_data = model_to_dict(episode, exclude=non_transformable_attributes)
    episode_data["image"] = {"url": episode.image.url}
    episode_data["offered_by"] = {"name": learning_resource_offeror.name}

    podcast_data["episodes"] = [episode_data]
    with django_capture_on_commit_callbacks(execute=True):
        result = load_podcast(podcast_data)

    new_podcast = LearningResource.objects.get(readable_id=podcast.readable_id)
    new_podcast_episode = new_podcast.resources.order_by("-created_on").first()

    assert new_podcast.title == "New Title"

    if is_published:
        assert new_podcast_episode.published is True

    if podcast_exists and is_published:
        assert new_podcast.id == podcast.id
        assert new_podcast.resources.count() == 2
    elif podcast_exists or is_published:
        assert new_podcast.resources.count() == 1
    else:
        assert new_podcast.resources.count() == 0

    if podcast_exists and not is_published:
        mock_upsert_tasks.deindex_learning_resource_immutable_signature.assert_called_with(
            result.id, result.resource_type
        )
    elif is_published:
        mock_upsert_tasks.upsert_learning_resource_immutable_signature.assert_called_with(
            result.id
        )
    else:
        mock_upsert_tasks.deindex_learning_resource_immutable_signature.assert_not_called()
        mock_upsert_tasks.upsert_learning_resource_immutable_signature.assert_not_called()


@pytest.mark.parametrize("video_exists", [True, False])
@pytest.mark.parametrize("is_published", [True, False])
@pytest.mark.parametrize("pass_topics", [True, False])
def test_load_video(mocker, video_exists, is_published, pass_topics):
    """Test that a video is properly loaded and saved"""
    expected_topics = [{"name": "Biology"}, {"name": "Chemistry"}]
    [
        LearningResourceTopicFactory.create(name=topic["name"])
        for topic in expected_topics
    ]

    video_resource = (
        VideoFactory.create() if video_exists else VideoFactory.build()
    ).learning_resource
    if video_exists:
        # an untagged video, so the model is asked about it
        video_resource.topics.clear()
    offered_by = LearningResourceOfferorFactory.create()

    mock_similar_topics_action = mocker.patch(
        "learning_resources.etl.loaders.similar_topics_action",
        return_value=expected_topics,
    )

    assert Video.objects.count() == (1 if video_exists else 0)

    props = {
        "readable_id": video_resource.readable_id,
        "platform": PlatformType.youtube.name,
        "resource_type": LearningResourceType.video.name,
        "etl_source": ETLSource.youtube.name,
        "title": video_resource.title,
        "description": video_resource.description,
        "full_description": video_resource.full_description,
        "image": {"url": video_resource.image.url},
        "last_modified": video_resource.last_modified,
        "url": video_resource.url,
        "offered_by": {"code": offered_by.code},
        "published": is_published,
        "video": {"duration": video_resource.video.duration},
        "youtube_id": "youtube123",
    }
    if pass_topics:
        props["topics"] = expected_topics

    result = load_video(props)
    assert Video.objects.count() == 1

    # assert we got a video resource back
    assert isinstance(result, LearningResource)
    assert result.published == is_published

    assert mock_similar_topics_action.call_count == (0 if pass_topics else 1)
    assert list(result.topics.values_list("name", flat=True).order_by("name")) == [
        topic["name"] for topic in expected_topics
    ]

    for key, value in props.items():
        assert getattr(result, key) == value, f"Property {key} should equal {value}"


def test_load_videos(mocker, mock_get_similar_topics_decision):
    """Verify that load_videos loads a list of videos"""
    assert Video.objects.count() == 0

    video_resources = [video.learning_resource for video in VideoFactory.build_batch(5)]
    videos_data = [
        {
            **model_to_dict(video, exclude=non_transformable_attributes),
            "offered_by": {"code": LearningResourceOfferorFactory.create().code},
            "platform": PlatformType.youtube.name,
        }
        for video in video_resources
    ]

    results = load_videos(videos_data)

    assert len(results) == len(video_resources)

    assert Video.objects.count() == len(video_resources)


@pytest.mark.parametrize("playlist_exists", [True, False])
def test_load_playlist(mocker, playlist_exists, mock_get_similar_topics_decision):
    """Test load_playlist"""
    expected_topics = [{"name": "Biology"}, {"name": "Physics"}]
    [
        LearningResourceTopicFactory.create(name=topic["name"])
        for topic in expected_topics
    ]

    mock_most_common_topics = mocker.patch(
        "learning_resources.etl.loaders.most_common_topics",
        return_value=expected_topics,
    )
    mock_bulk_unpublish = mocker.patch(
        "learning_resources.etl.loaders.bulk_resources_unpublished_actions",
    )
    channel = VideoChannelFactory.create()
    if playlist_exists:
        playlist = VideoPlaylistFactory.create(channel=channel).learning_resource
        deleted_video = VideoFactory.create().learning_resource
        playlist.resources.add(
            deleted_video,
            through_defaults={
                "relation_type": LearningResourceRelationTypes.PLAYLIST_VIDEOS,
                "position": 1,
            },
        )
    else:
        playlist = VideoPlaylistFactory.build().learning_resource

    video_resources = [video.learning_resource for video in VideoFactory.build_batch(5)]
    videos_data = [
        {
            **model_to_dict(video, exclude=non_transformable_attributes),
            "platform": PlatformType.youtube.name,
            "offered_by": {"code": LearningResourceOfferorFactory.create().code},
        }
        for video in video_resources
    ]

    props = {
        **model_to_dict(playlist, exclude=["topics", *non_transformable_attributes]),
        "platform": PlatformType.youtube.name,
        "offered_by": {"code": LearningResourceOfferorFactory.create().code},
        "playlist_id": playlist.readable_id,
        "url": f"https://youtube.com/playlist?list={playlist.readable_id}",
        "image": {
            "url": f"https://i.ytimg.com/vi/{playlist.readable_id}/hqdefault.jpg",
            "alt": playlist.title,
        },
        "videos": videos_data,
    }

    result = load_playlist(channel, props)

    assert isinstance(result, LearningResource)
    mock_most_common_topics.assert_called_once()

    assert result.resources.count() == len(video_resources)
    assert result.video_playlist.channel == channel
    assert result.video_playlist.parent_learning_resource is None
    assert list(result.topics.values_list("name", flat=True).order_by("name")) == [
        topic["name"] for topic in expected_topics
    ]
    if playlist_exists:
        deleted_video.refresh_from_db()
        assert not deleted_video.published
        mock_bulk_unpublish.assert_called_once_with(
            [deleted_video.id],
            LearningResourceType.video.name,
        )
    else:
        mock_bulk_unpublish.assert_called_once_with(
            [],
            LearningResourceType.video.name,
        )


def test_load_playlist_removed_videos_unpublished(
    mocker, mock_get_similar_topics_decision
):
    """Test that load_playlist unpublishes removed YouTube videos but not OCW videos"""
    expected_topics = [{"name": "Biology"}]
    LearningResourceTopicFactory.create(name="Biology")
    mocker.patch(
        "learning_resources.etl.loaders.most_common_topics",
        return_value=expected_topics,
    )
    mock_bulk_unpublish = mocker.patch(
        "learning_resources.etl.loaders.bulk_resources_unpublished_actions",
    )

    channel = VideoChannelFactory.create()
    ocw_platform = LearningResourcePlatformFactory.create(code=PlatformType.ocw.name)

    # Create an existing playlist with both a YouTube and OCW video
    playlist = VideoPlaylistFactory.create(channel=channel).learning_resource

    youtube_video = VideoFactory.create().learning_resource
    ocw_video = LearningResourceFactory.create(
        resource_type=LearningResourceType.video.name,
        platform=ocw_platform,
        published=True,
    )

    playlist.resources.add(
        youtube_video,
        through_defaults={
            "relation_type": LearningResourceRelationTypes.PLAYLIST_VIDEOS,
            "position": 0,
        },
    )
    playlist.resources.add(
        ocw_video,
        through_defaults={
            "relation_type": LearningResourceRelationTypes.PLAYLIST_VIDEOS,
            "position": 1,
        },
    )

    # Load playlist with new videos (excluding the old youtube and ocw videos)
    new_video_resources = [
        video.learning_resource for video in VideoFactory.build_batch(2)
    ]
    videos_data = [
        {
            **model_to_dict(video, exclude=non_transformable_attributes),
            "platform": PlatformType.youtube.name,
            "offered_by": {"code": LearningResourceOfferorFactory.create().code},
        }
        for video in new_video_resources
    ]

    props = {
        **model_to_dict(playlist, exclude=["topics", *non_transformable_attributes]),
        "platform": PlatformType.youtube.name,
        "offered_by": {"code": LearningResourceOfferorFactory.create().code},
        "playlist_id": playlist.readable_id,
        "url": f"https://youtube.com/playlist?list={playlist.readable_id}",
        "image": {
            "url": f"https://i.ytimg.com/vi/{playlist.readable_id}/hqdefault.jpg",
            "alt": playlist.title,
        },
        "videos": videos_data,
    }

    load_playlist(channel, props)

    # Both OCW and YouTube videos should be unpublished
    youtube_video.refresh_from_db()
    assert youtube_video.published is False

    ocw_video.refresh_from_db()
    assert ocw_video.published is False

    # the loader's queryset has no ORDER BY, so row order is arbitrary
    mock_bulk_unpublish.assert_called_once()
    unpublished_ids, resource_type = mock_bulk_unpublish.call_args[0]
    assert sorted(unpublished_ids) == sorted([youtube_video.id, ocw_video.id])
    assert resource_type == LearningResourceType.video.name


@pytest.mark.parametrize("all_videos_exist", [True, False])
def test_load_playlist_create_videos_false(
    mocker, all_videos_exist, mock_get_similar_topics_decision
):
    """Test load_playlist with create_videos=False uses load_videos_from_content_files"""
    expected_topics = [{"name": "Biology"}, {"name": "Physics"}]
    [
        LearningResourceTopicFactory.create(name=topic["name"])
        for topic in expected_topics
    ]
    mocker.patch(
        "learning_resources.etl.loaders.most_common_topics",
        return_value=expected_topics,
    )
    mocker.patch(
        "learning_resources.etl.loaders.bulk_resources_unpublished_actions",
    )
    mock_update_index = mocker.patch(
        "learning_resources.etl.loaders.update_index",
    )

    channel = VideoChannelFactory.create()

    if all_videos_exist:
        video_resource = VideoFactory.create(
            license="https://creativecommons.org/licenses/by-nc/4.0/"
        ).learning_resource
        parent_course = LearningResourceFactory.create(
            is_course=True,
            published=True,
        )
        parent_run = LearningResourceRunFactory.create(learning_resource=parent_course)
        ContentFileFactory.create(
            run=parent_run,
            direct_learning_resource=video_resource,
        )
        mock_load_from_cf = mocker.patch(
            "learning_resources.etl.loaders.load_videos_from_content_files",
            return_value=[video_resource],
        )
        videos_data = [{"youtube_id": "yt_existing"}]
    else:
        mock_load_from_cf = mocker.patch(
            "learning_resources.etl.loaders.load_videos_from_content_files",
            return_value=None,
        )
        videos_data = [{"youtube_id": "yt_missing"}]

    playlist = VideoPlaylistFactory.build().learning_resource
    props = {
        **model_to_dict(
            playlist,
            exclude=["topics", "offered_by", *non_transformable_attributes],
        ),
        "platform": PlatformType.youtube.name,
        "playlist_id": playlist.readable_id,
        "url": f"https://youtube.com/playlist?list={playlist.readable_id}",
        "image": {
            "url": f"https://i.ytimg.com/vi/{playlist.readable_id}/hqdefault.jpg",
            "alt": playlist.title,
        },
        "videos": videos_data,
        "create_videos": False,
    }

    result = load_playlist(channel, props)

    mock_load_from_cf.assert_called_once()

    if all_videos_exist:
        assert isinstance(result, LearningResource)
        assert result.resources.count() == 1
        assert result.video_playlist.channel == channel
        assert result.video_playlist.parent_learning_resource == parent_course
        assert (
            result.video_playlist.license
            == "https://creativecommons.org/licenses/by-nc/4.0/"
        )
    else:
        assert result is None
        mock_update_index.assert_not_called()


def test_load_playlist_create_videos_false_most_restrictive_license(
    mocker, mock_get_similar_topics_decision
):
    """
    A content-file playlist gets the most restrictive license of the videos it
    holds now, so a video that leaves the playlist stops counting
    """
    mocker.patch("learning_resources.etl.loaders.most_common_topics", return_value=[])
    mocker.patch("learning_resources.etl.loaders.bulk_resources_unpublished_actions")
    mocker.patch("learning_resources.etl.loaders.update_index")
    by_nc = "https://creativecommons.org/licenses/by-nc/4.0/"
    by_nc_sa = "https://creativecommons.org/licenses/by-nc-sa/4.0/"
    videos = [
        VideoFactory.create(license=license_url).learning_resource
        for license_url in (by_nc, by_nc_sa)
    ]
    run = LearningResourceRunFactory.create(
        learning_resource=LearningResourceFactory.create(is_course=True, published=True)
    )
    for video in videos:
        ContentFileFactory.create(run=run, direct_learning_resource=video)
    mock_load_from_cf = mocker.patch(
        "learning_resources.etl.loaders.load_videos_from_content_files"
    )
    channel = VideoChannelFactory.create()
    playlist = VideoPlaylistFactory.build().learning_resource
    props = {
        **model_to_dict(
            playlist,
            exclude=["topics", "offered_by", *non_transformable_attributes],
        ),
        "platform": PlatformType.youtube.name,
        "playlist_id": playlist.readable_id,
        "url": f"https://youtube.com/playlist?list={playlist.readable_id}",
        "create_videos": False,
    }
    videos_data = [{"youtube_id": video.readable_id} for video in videos]

    mock_load_from_cf.return_value = videos
    both = load_playlist(channel, {**props, "videos": videos_data})
    both_license = both.video_playlist.license
    mock_load_from_cf.return_value = videos[:1]
    first_only = load_playlist(channel, {**props, "videos": videos_data[:1]})
    first_only.video_playlist.refresh_from_db()

    assert first_only.id == both.id
    assert both_license == by_nc_sa
    assert first_only.video_playlist.license == by_nc


@pytest.mark.parametrize("playlist_exists", [True, False])
def test_load_playlist_create_videos_false_empty_playlist(
    mocker, playlist_exists, mock_get_similar_topics_decision
):
    """A playlist with no videos should be unpublished, not published empty"""
    mock_update_index = mocker.patch(
        "learning_resources.etl.loaders.update_index",
    )

    channel = VideoChannelFactory.create()
    if playlist_exists:
        playlist = VideoPlaylistFactory.create(channel=channel).learning_resource
        assert playlist.published
    else:
        playlist = VideoPlaylistFactory.build().learning_resource

    props = {
        "playlist_id": playlist.readable_id,
        "title": playlist.title,
        "published": True,
        "url": f"https://youtube.com/playlist?list={playlist.readable_id}",
        "videos": [],
        "create_videos": False,
    }

    result = load_playlist(channel, props)

    assert result is None
    if playlist_exists:
        playlist.refresh_from_db()
        assert not playlist.published
        mock_update_index.assert_called_once_with(playlist, newly_created=False)
    else:
        assert not LearningResource.objects.filter(
            readable_id=playlist.readable_id
        ).exists()
        mock_update_index.assert_not_called()


def test_load_video_with_content_file(mocker):
    """Test that load_video_with_content_file creates a video resource
    combining youtube data with OCW content file data
    """
    mock_update_index = mocker.patch(
        "learning_resources.etl.loaders.update_index",
    )

    ocw_platform = LearningResourcePlatformFactory.create(code=PlatformType.ocw.name)
    offeror = LearningResourceOfferorFactory.create(is_ocw=True)
    topic = LearningResourceTopicFactory.create(name="Physics")
    parent_course = LearningResourceFactory.create(
        is_course=True,
        platform=ocw_platform,
        offered_by=offeror,
        etl_source=ETLSource.ocw.name,
    )
    parent_course.topics.set([topic])
    run = LearningResourceRunFactory.create(learning_resource=parent_course)

    content_file = ContentFileFactory.create(
        run=run,
        title="OCW Lecture 1",
        url="https://ocw.mit.edu/lecture1",
        description="OCW lecture description",
        youtube_id="yt_abc123",
        license="https://creativecommons.org/licenses/by-nc/4.0/",
    )

    youtube_video_data = {
        "readable_id": "yt_abc123",
        "platform": PlatformType.youtube.name,
        "etl_source": ETLSource.youtube.name,
        "title": "YouTube Title (should be overridden)",
        "description": "YouTube description (should be overridden)",
        "url": "https://youtube.com/watch?v=yt_abc123",
        "published": True,
        "video": {"duration": "PT30M"},
        "image": {"url": "https://i.ytimg.com/vi/yt_abc123/hqdefault.jpg"},
        "youtube_id": "yt_abc123",
        "offered_by": {"code": "mit"},
    }

    result = load_video_with_content_file(youtube_video_data, content_file)

    assert isinstance(result, LearningResource)
    assert result.resource_type == LearningResourceType.video.name
    assert result.readable_id == "yt_abc123"
    # Title/description/url should come from content file, not youtube
    assert result.title == "OCW Lecture 1"
    assert result.description == "OCW lecture description"
    assert result.url == "https://ocw.mit.edu/lecture1"
    assert result.resource_category == OCW_CONTENT_CATEGORY_LECTURE_VIDEOS
    # Platform/offered_by/topics should come from parent course
    assert result.platform == ocw_platform
    assert result.offered_by == offeror
    assert list(result.topics.values_list("name", flat=True)) == ["Physics"]
    # Video model should be created
    assert result.video.duration == "PT30M"
    # License should come from the content file
    assert result.video.license == "https://creativecommons.org/licenses/by-nc/4.0/"
    # Content file should be linked
    content_file.refresh_from_db()
    assert content_file.direct_learning_resource == result
    # Parent course should have this as a child
    assert parent_course.children.filter(
        child=result,
        relation_type=LearningResourceRelationTypes.COURSE_LEARNING_MATERIALS,
    ).exists()
    assert mock_update_index.call_count == 1


@pytest.mark.parametrize(
    ("match_ratio", "expected_result"),
    [
        ("all_match", "returns_videos"),
        ("three_quarter_match", "returns_videos"),
        ("below_threshold", "returns_none"),
    ],
)
def test_load_videos_from_content_files(mocker, match_ratio, expected_result):
    """Test that load_videos_from_content_files respects the 3/4 threshold"""
    mock_load = mocker.patch(
        "learning_resources.etl.loaders.load_video_with_content_file",
        side_effect=lambda _data, _cf: LearningResourceFactory.create(
            resource_type=LearningResourceType.video.name,
        ),
    )

    run = LearningResourceRunFactory.create()

    # Create 4 content files with youtube_ids
    for i in range(4):
        ContentFileFactory.create(
            run=run,
            youtube_id=f"yt_id_{i}",
        )

    if match_ratio == "all_match":
        # All 4 match
        videos_data = [{"youtube_id": f"yt_id_{i}"} for i in range(4)]
    elif match_ratio == "three_quarter_match":
        # 3 out of 4 match (exactly 75%)
        videos_data = [
            {"youtube_id": "yt_id_0"},
            {"youtube_id": "yt_id_1"},
            {"youtube_id": "yt_id_2"},
            {"youtube_id": "yt_missing"},
        ]
    else:
        # 2 out of 4 match (50%, below threshold)
        videos_data = [
            {"youtube_id": "yt_id_0"},
            {"youtube_id": "yt_id_1"},
            {"youtube_id": "yt_missing_1"},
            {"youtube_id": "yt_missing_2"},
        ]

    result = load_videos_from_content_files(iter(videos_data))

    if expected_result == "returns_videos":
        assert result is not None
        expected_count = 4 if match_ratio == "all_match" else 3
        assert len(result) == expected_count
        assert mock_load.call_count == expected_count
    else:
        assert result is None
        mock_load.assert_not_called()


@pytest.mark.parametrize(
    ("content_file_published", "run_published", "release_date"),
    [
        pytest.param(False, True, None, id="unpublished-file"),
        pytest.param(True, False, None, id="unpublished-run"),
        pytest.param(True, True, now_in_utc() + timedelta(days=1), id="future-release"),
    ],
)
def test_load_videos_from_content_files_skips_hidden(
    mocker, content_file_published, run_published, release_date
):
    """Unpublished, unreleased or unpublished-run content files are not matched"""
    mock_load = mocker.patch(
        "learning_resources.etl.loaders.load_video_with_content_file",
    )
    ContentFileFactory.create(
        run=LearningResourceRunFactory.create(published=run_published),
        youtube_id="yt_id",
        published=content_file_published,
        release_date=release_date,
    )

    assert load_videos_from_content_files(iter([{"youtube_id": "yt_id"}])) is None
    mock_load.assert_not_called()


def test_load_videos_from_content_files_prefers_published(mocker):
    """A published content file is matched over an unpublished one with the same id"""
    mock_load = mocker.patch(
        "learning_resources.etl.loaders.load_video_with_content_file",
    )
    ContentFileFactory.create(youtube_id="yt_id", published=False)
    published = ContentFileFactory.create(youtube_id="yt_id")

    load_videos_from_content_files(iter([{"youtube_id": "yt_id"}]))

    assert mock_load.call_args.args[1] == published


def test_load_videos_from_content_files_shared_youtube_id(
    mocker, django_assert_max_num_queries
):
    """Content files sharing a youtube_id match the lowest id, in one query"""
    mock_load = mocker.patch(
        "learning_resources.etl.loaders.load_video_with_content_file",
    )
    run = LearningResourceRunFactory.create()
    first, _second = ContentFileFactory.create_batch(2, run=run, youtube_id="yt_id")
    other = ContentFileFactory.create(run=run, youtube_id="other_id")

    with django_assert_max_num_queries(1):
        load_videos_from_content_files(
            iter([{"youtube_id": "yt_id"}, {"youtube_id": "other_id"}])
        )

    assert [call.args[1] for call in mock_load.call_args_list] == [first, other]


def test_load_videos_from_content_files_empty_input():
    """Test that an empty iterable returns an empty list"""
    result = load_videos_from_content_files(iter([]))
    assert result == []


def _add_playlist_videos(playlist_resource, videos):
    """Attach videos to a playlist resource"""
    playlist_resource.resources.set(
        videos,
        through_defaults={
            "relation_type": LearningResourceRelationTypes.PLAYLIST_VIDEOS.value
        },
    )


def test_unpublish_removed_playlists(mock_upsert_tasks):
    """A removed playlist should take the videos it orphans with it"""
    channel = VideoChannelFactory.create()
    kept, removed = VideoPlaylistFactory.create_batch(2, channel=channel)
    other_channel_playlist = VideoPlaylistFactory.create()

    orphaned_video = VideoFactory.create().learning_resource
    shared_video = VideoFactory.create().learning_resource
    _add_playlist_videos(removed.learning_resource, [orphaned_video, shared_video])
    _add_playlist_videos(kept.learning_resource, [shared_video])

    unpublish_removed_playlists(channel, [kept.learning_resource.readable_id])

    for playlist, expected in (
        (kept, True),
        (removed, False),
        (other_channel_playlist, True),
    ):
        playlist.refresh_from_db()
        assert playlist.learning_resource.published is expected

    orphaned_video.refresh_from_db()
    assert orphaned_video.published is False
    # still listed under a published playlist, so not orphaned
    shared_video.refresh_from_db()
    assert shared_video.published is True


def test_unpublish_removed_playlists_noop(mocker):
    """Nothing should be unpublished when the channel's playlists all still exist"""
    mock_bulk_unpublish = mocker.patch(
        "learning_resources.etl.loaders.bulk_resources_unpublished_actions",
    )
    channel = VideoChannelFactory.create()
    playlists = VideoPlaylistFactory.create_batch(2, channel=channel)
    _add_playlist_videos(
        playlists[0].learning_resource, [VideoFactory.create().learning_resource]
    )

    unpublish_removed_playlists(
        channel, [playlist.learning_resource.readable_id for playlist in playlists]
    )

    mock_bulk_unpublish.assert_not_called()


def test_unpublish_orphaned_videos_sweeps_everything(mock_upsert_tasks):
    """Called without playlist ids it should catch any video left unlisted"""
    published_playlist = VideoPlaylistFactory.create().learning_resource
    stale_playlist = VideoPlaylistFactory.create(is_unpublished=True).learning_resource

    orphaned_video = VideoFactory.create().learning_resource
    listed_video = VideoFactory.create().learning_resource
    _add_playlist_videos(stale_playlist, [orphaned_video])
    _add_playlist_videos(published_playlist, [listed_video])

    unpublish_orphaned_videos()

    orphaned_video.refresh_from_db()
    assert orphaned_video.published is False
    listed_video.refresh_from_db()
    assert listed_video.published is True


def test_prune_ovs_playlists_unpublishes_only_the_playlists_it_checked(mocker):
    """A video removed after the check leaves that playlist to its own prune."""
    mocker.patch("learning_resources.etl.loaders.update_index")
    mock_unpublished = mocker.patch(
        "learning_resources.etl.loaders.bulk_resources_unpublished_actions"
    )
    empty_playlist = VideoPlaylistFactory.create().learning_resource
    playlist = VideoPlaylistFactory.create().learning_resource
    _add_playlist_videos(playlist, [VideoFactory.create().learning_resource])

    def remove_video_before_update(execute, sql, params, many, context):
        """Stand in for a concurrent removal, which takes no playlist lock"""
        if sql.startswith('UPDATE "learning_resources_learningresource"'):
            playlist.children.all().delete()
        return execute(sql, params, many, context)

    with connection.execute_wrapper(remove_video_before_update):
        prune_ovs_playlists([empty_playlist.id, playlist.id])

    empty_playlist.refresh_from_db()
    playlist.refresh_from_db()
    assert empty_playlist.published is False
    assert playlist.published is True
    mock_unpublished.assert_called_once_with(
        [empty_playlist.id], LearningResourceType.video_playlist.name
    )

    mock_unpublished.reset_mock()
    prune_ovs_playlists([playlist.id])

    playlist.refresh_from_db()
    assert playlist.published is False
    mock_unpublished.assert_called_once_with(
        [playlist.id], LearningResourceType.video_playlist.name
    )


@pytest.fixture
def ovs_media_settings(settings):
    """Allow the media host _ovs_video_payload uses"""
    settings.OVS_API_BASE_URL = "https://video.odl.mit.edu"
    settings.OVS_ALLOWED_MEDIA_HOSTS = [".cloudfront.net"]
    return settings


def _ovs_video_payload(
    key, collection_title="A collection", collection_key="ovs_collection"
):
    """Build a minimal OVS payload for a video in one collection"""
    return {
        "key": key,
        "title": key,
        "status": "Complete",
        "is_public": True,
        "sources": [
            {"src": f"https://du3yhovcx8dht.cloudfront.net/{key}/video__index.m3u8"}
        ],
        "collection": {"key": collection_key, "title": collection_title},
    }


def _ovs_playlist(readable_id):
    return LearningResource.objects.get(
        readable_id=readable_id,
        resource_type=LearningResourceType.video_playlist.name,
    )


def test_load_ovs_video_from_webhook_indexes_a_moved_video_after_the_move(
    ovs_media_settings, mocker
):
    """The video is indexed once, after its relationships change and commit."""
    mocker.patch(
        "learning_resources.etl.loaders.similar_topics_action", return_value=[]
    )
    mocker.patch("learning_resources.etl.loaders.bulk_resources_unpublished_actions")
    mock_update_index = mocker.patch("learning_resources.etl.loaders.update_index")
    load_ovs_video_from_webhook(
        _ovs_video_payload("moved", collection_key="old_collection")
    )
    baseline_depth = len(connection.savepoint_ids)
    seen_by_video_index = []

    def record_video_state(resource, newly_created):
        if resource.resource_type == LearningResourceType.video.name:
            seen_by_video_index.append(
                (
                    list(
                        resource.playlists.values_list("parent__readable_id", flat=True)
                    ),
                    len(connection.savepoint_ids),
                )
            )

    mock_update_index.side_effect = record_video_state
    load_ovs_video_from_webhook(
        _ovs_video_payload("moved", collection_key="new_collection")
    )

    assert seen_by_video_index == [(["new_collection"], baseline_depth)]


def test_load_ovs_video_from_webhook_asks_the_model_outside_the_transaction(
    ovs_media_settings, mocker
):
    """The webhook tags a new video after its transaction, not while holding it"""
    mocker.patch("learning_resources.etl.loaders.update_index")
    baseline_depth = len(connection.savepoint_ids)
    depths = []

    def record_depth(resource):
        depths.append(len(connection.savepoint_ids))

    mocker.patch(
        "learning_resources.etl.loaders.similar_topics_action",
        side_effect=record_depth,
    )

    load_ovs_video_from_webhook(_ovs_video_payload("tagged"))

    assert depths == [baseline_depth]


def test_load_ovs_video_from_webhook_skips_a_playlist_unpublished_meanwhile(
    ovs_media_settings, mocker
):
    """
    A playlist another webhook unpublished while the model was answering is not
    indexed again
    """
    mock_update_index = mocker.patch("learning_resources.etl.loaders.update_index")

    def unpublish_playlist_then_answer(resource):
        LearningResource.objects.filter(
            resource_type=LearningResourceType.video_playlist.name
        ).update(published=False)
        return []

    mocker.patch(
        "learning_resources.etl.loaders.similar_topics_action",
        side_effect=unpublish_playlist_then_answer,
    )

    video = load_ovs_video_from_webhook(_ovs_video_payload("new_video"))

    mock_update_index.assert_called_once_with(video, newly_created=True)


def test_load_ovs_video_from_webhook_deleted_while_tagged(ovs_media_settings, mocker):
    """A video deleted while the model was answering is not indexed or returned"""
    mock_update_index = mocker.patch("learning_resources.etl.loaders.update_index")

    def delete_then_answer(resource):
        LearningResource.objects.filter(id=resource.id).delete()
        return []

    mocker.patch(
        "learning_resources.etl.loaders.similar_topics_action",
        side_effect=delete_then_answer,
    )

    assert load_ovs_video_from_webhook(_ovs_video_payload("gone")) is None
    assert [
        call.args[0].resource_type for call in mock_update_index.call_args_list
    ] == [LearningResourceType.video_playlist.name]


class _IndexEnqueueError(Exception):
    """Stand in for a search task that couldn't be queued"""


def test_load_ovs_video_from_webhook_prunes_before_a_failed_video_index(
    ovs_media_settings, mocker
):
    """A video index failure leaves the prune done, and the retry reindexes."""
    mocker.patch(
        "learning_resources.etl.loaders.similar_topics_action", return_value=[]
    )
    mock_unpublished = mocker.patch(
        "learning_resources.etl.loaders.bulk_resources_unpublished_actions"
    )
    mock_update_index = mocker.patch("learning_resources.etl.loaders.update_index")
    load_ovs_video_from_webhook(
        _ovs_video_payload("moved", collection_key="old_collection")
    )

    def fail_for_the_video(resource, newly_created):
        if resource.resource_type == LearningResourceType.video.name:
            raise _IndexEnqueueError

    mock_update_index.side_effect = fail_for_the_video
    with pytest.raises(_IndexEnqueueError):
        load_ovs_video_from_webhook(
            _ovs_video_payload("moved", collection_key="new_collection")
        )

    old_playlist = _ovs_playlist("old_collection")
    assert old_playlist.published is False
    mock_unpublished.assert_called_once_with(
        [old_playlist.id], LearningResourceType.video_playlist.name
    )

    mock_update_index.side_effect = None
    mock_update_index.reset_mock()
    video = load_ovs_video_from_webhook(
        _ovs_video_payload("moved", collection_key="new_collection")
    )

    mock_update_index.assert_any_call(video, newly_created=False)
    assert list(video.playlists.values_list("parent__readable_id", flat=True)) == [
        "new_collection"
    ]


def _wait_for_blocked_learning_resource_query():
    """
    Wait until a query on learning resources is blocked on a lock in this database.

    A query blocked in Postgres can't signal the test, so pg_stat_activity is how
    the test sees it. A passing run doesn't depend on the timeout, which only
    bounds a failure.
    """
    deadline = time.monotonic() + LOCK_WAIT_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT count(*) FROM pg_stat_activity
                WHERE datname = current_database()
                AND pid <> pg_backend_pid()
                AND wait_event_type = 'Lock'
                AND query LIKE '%%learning_resources_learningresource%%'
                """
            )
            if cursor.fetchone()[0]:
                return True
        time.sleep(0.01)
    return False


@pytest.mark.django_db(transaction=True)
def test_prune_ovs_playlists_waits_for_a_push_into_the_playlist(
    ovs_media_settings, mocker
):
    """A push in flight keeps its playlist published, with the title it wrote."""
    mocker.patch("learning_resources.etl.loaders.update_index")
    mock_unpublished = mocker.patch(
        "learning_resources.etl.loaders.bulk_resources_unpublished_actions"
    )
    mocker.patch(
        "learning_resources.etl.loaders.similar_topics_action", return_value=[]
    )
    load_ovs_video_from_webhook(_ovs_video_payload("last_video")).delete()
    playlist = _ovs_playlist("ovs_collection")
    push_holds_playlist = threading.Event()
    push_may_commit = threading.Event()
    real_load_offered_by = loaders.load_offered_by

    def hold_push_open(resource, offered_by_data):
        """Stay in the push's transaction, which has written the playlist"""
        real_load_offered_by(resource, offered_by_data)
        push_holds_playlist.set()
        assert push_may_commit.wait(LOCK_WAIT_TIMEOUT_SECONDS)

    mocker.patch(
        "learning_resources.etl.loaders.load_offered_by", side_effect=hold_push_open
    )
    errors = []

    def start(function, *args):
        def run():
            try:
                function(*args)
            except Exception as error:  # noqa: BLE001
                errors.append(error)
            finally:
                connections.close_all()

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread

    push = start(
        load_ovs_video_from_webhook, _ovs_video_payload("new_video", "A new title")
    )
    threads = [push]
    try:
        assert push_holds_playlist.wait(LOCK_WAIT_TIMEOUT_SECONDS)
        threads.append(start(prune_ovs_playlists, [playlist.id]))
        assert _wait_for_blocked_learning_resource_query()
    finally:
        push_may_commit.set()
        for thread in threads:
            thread.join(LOCK_WAIT_TIMEOUT_SECONDS)

    assert errors == []
    playlist.refresh_from_db()
    assert playlist.published is True
    assert playlist.title == "A new title"
    assert playlist.resources.filter(readable_id="new_video").exists()
    mock_unpublished.assert_not_called()


def _playlist_with_videos(platform, *, published=1, unpublished=0):
    """Create a playlist on a platform holding published and unpublished videos"""
    playlist = VideoPlaylistFactory.create(
        learning_resource__platform=platform
    ).learning_resource
    _add_playlist_videos(
        playlist,
        [VideoFactory.create().learning_resource for _ in range(published)]
        + [
            VideoFactory.create(is_unpublished=True).learning_resource
            for _ in range(unpublished)
        ],
    )
    return playlist


def test_unpublish_empty_ovs_playlists(mocker, ovs_platform, youtube_video_platform):
    """OVS playlists with no published video are unpublished, and nothing else is"""
    mocker.patch("learning_resources.etl.loaders.update_index")
    mock_unpublished = mocker.patch(
        "learning_resources.etl.loaders.bulk_resources_unpublished_actions"
    )
    # 2 empty of 20 published is the MAX_UNPUBLISH_SHARE limit, so it's allowed
    kept = [_playlist_with_videos(ovs_platform) for _ in range(18)]
    empty = _playlist_with_videos(ovs_platform, published=0)
    unpublished_videos_only = _playlist_with_videos(
        ovs_platform, published=0, unpublished=1
    )
    youtube_empty = _playlist_with_videos(youtube_video_platform, published=0)

    swept = unpublish_empty_ovs_playlists()

    assert swept == sorted([empty.id, unpublished_videos_only.id])
    for playlist in (empty, unpublished_videos_only):
        playlist.refresh_from_db()
        assert playlist.published is False
    for playlist in [*kept, youtube_empty]:
        playlist.refresh_from_db()
        assert playlist.published is True
    mock_unpublished.assert_called_once_with(
        swept, LearningResourceType.video_playlist.name
    )

    assert unpublish_empty_ovs_playlists() == []


@pytest.fixture
def mock_ovs_prune_hooks(mocker):
    """Mock the search work prune_ovs_playlists triggers"""
    mocker.patch("learning_resources.etl.loaders.update_index")
    return mocker.patch(
        "learning_resources.etl.loaders.bulk_resources_unpublished_actions"
    )


def _ovs_playlists_with_empty(ovs_platform, *, total, empty):
    """Create `total` published OVS playlists, `empty` of them with no video"""
    for _ in range(total - empty):
        _playlist_with_videos(ovs_platform)
    return [_playlist_with_videos(ovs_platform, published=0) for _ in range(empty)]


def test_unpublish_empty_ovs_playlists_unpublishes_one_of_nine_by_default(
    mock_ovs_prune_hooks, ovs_platform
):
    """
    One leftover of 9 is over MAX_UNPUBLISH_SHARE, but within the default
    floor. 9 is production's count on 2026-11-02.
    """
    [empty] = _ovs_playlists_with_empty(ovs_platform, total=9, empty=1)

    assert unpublish_empty_ovs_playlists() == [empty.id]
    empty.refresh_from_db()
    assert empty.published is False


def test_unpublish_empty_ovs_playlists_refuses_past_the_floor_and_share(
    mock_ovs_prune_hooks, ovs_platform
):
    """Over both the floor and MAX_UNPUBLISH_SHARE it unpublishes nothing"""
    empty = _ovs_playlists_with_empty(ovs_platform, total=9, empty=2)
    empty_ids = sorted(playlist.id for playlist in empty)

    with pytest.raises(
        ExtractException,
        match=(
            rf"Refusing to sweep: 2 of 9 .*floor of 1 .*\[{empty_ids[0]}, "
            rf"{empty_ids[1]}\]"
        ),
    ):
        unpublish_empty_ovs_playlists()

    for playlist in empty:
        playlist.refresh_from_db()
        assert playlist.published is True
    mock_ovs_prune_hooks.assert_not_called()


@pytest.mark.parametrize(
    ("floor", "empty_count", "refused"),
    [(0, 1, True), (2, 2, False), (2, 3, True)],
)
def test_unpublish_empty_ovs_playlists_uses_the_floor_setting(
    mock_ovs_prune_hooks, ovs_platform, floor, empty_count, refused
):
    """OVS_PLAYLIST_SWEEP_UNPUBLISH_FLOOR sets how many it may unpublish"""
    empty = _ovs_playlists_with_empty(ovs_platform, total=9, empty=empty_count)

    with override_settings(OVS_PLAYLIST_SWEEP_UNPUBLISH_FLOOR=floor):
        if refused:
            with pytest.raises(ExtractException, match="Refusing to sweep"):
                unpublish_empty_ovs_playlists()
        else:
            assert unpublish_empty_ovs_playlists() == sorted(p.id for p in empty)

    for playlist in empty:
        playlist.refresh_from_db()
        assert playlist.published is refused


def test_unpublish_empty_ovs_playlists_override_skips_the_bound(
    mock_ovs_prune_hooks, ovs_platform
):
    """allow_mass_unpublish unpublishes past both the floor and the share"""
    empty = _ovs_playlists_with_empty(ovs_platform, total=9, empty=3)

    assert unpublish_empty_ovs_playlists(allow_mass_unpublish=True) == sorted(
        playlist.id for playlist in empty
    )
    for playlist in empty:
        playlist.refresh_from_db()
        assert playlist.published is False


def test_unpublish_removed_youtube_channels(mock_upsert_tasks):
    """A channel dropped from the config takes its playlists and videos with it"""
    channel = VideoChannelFactory.create(etl_source=ETLSource.youtube.name)
    ovs_channel = VideoChannelFactory.create(etl_source=ETLSource.ovs.name)
    playlist = VideoPlaylistFactory.create(channel=channel).learning_resource
    ovs_playlist = VideoPlaylistFactory.create(channel=ovs_channel).learning_resource
    video = VideoFactory.create().learning_resource
    _add_playlist_videos(playlist, [video])
    assert channel.published is True
    assert video.published is True
    assert playlist.published is True
    assert ovs_playlist.published is True

    # no channels configured, so the youtube channel is no longer offered
    unpublish_removed_youtube_channels([])

    video.refresh_from_db()
    assert video.published is False
    playlist.refresh_from_db()
    assert playlist.published is False
    channel.refresh_from_db()
    assert channel.published is False

    # other ETL sources are left alone
    ovs_channel.refresh_from_db()
    assert ovs_channel.published is True
    ovs_playlist.refresh_from_db()
    assert ovs_playlist.published is True


@pytest.mark.parametrize("course_exists", [True, False])
def test_load_course_percolation(
    mocker,
    mock_upsert_tasks,
    django_capture_on_commit_callbacks,
    course_exists,
):
    """Test loading a new course triggers percolation"""
    is_published = True
    is_run_published = True
    """Test that load_course loads the course"""
    platform = LearningResourcePlatformFactory.create()

    course = (
        CourseFactory.create(learning_resource__runs=[], platform=platform.code)
        if course_exists
        else CourseFactory.build(learning_resource__runs=[], platform=platform.code)
    )
    learning_resource = course.learning_resource
    learning_resource.published = is_published

    if course_exists:
        run = LearningResourceRunFactory.create(
            learning_resource=learning_resource, published=True
        )
        learning_resource.runs.set([run])
        learning_resource.save()
    else:
        run = LearningResourceRunFactory.build()
    assert Course.objects.count() == (1 if course_exists else 0)

    props = {
        "readable_id": learning_resource.readable_id,
        "platform": platform.code,
        "professional": True,
        "title": learning_resource.title,
        "image": {"url": learning_resource.image.url},
        "description": learning_resource.description,
        "url": learning_resource.url,
        "published": is_published,
    }
    if is_run_published:
        run = {
            "run_id": run.run_id,
            "enrollment_start": run.enrollment_start,
            "start_date": run.start_date,
            "end_date": run.end_date,
        }
        props["runs"] = [run]
    else:
        props["runs"] = []

    with django_capture_on_commit_callbacks(execute=True):
        result = load_course(props, config=CourseLoaderConfig(prune=True))
    mock_upsert_tasks.upsert_learning_resource_immutable_signature.assert_called_with(
        result.id
    )


@pytest.mark.parametrize("certification", [True, False])
def test_load_run_dependent_values(certification):
    """Prices and availability should be correctly assigned based on run data"""
    course = LearningResourceFactory.create(
        is_course=True, certification=certification, runs=[]
    )
    assert course.runs.count() == 0
    closest_date = now_in_utc() + timedelta(days=1)
    furthest_date = now_in_utc() + timedelta(days=2)
    best_run = LearningResourceRunFactory.create(
        learning_resource=course,
        published=True,
        availability=Availability.dated.name,
        prices=[Decimal("0.00"), Decimal("20.00")],
        resource_prices=LearningResourcePriceFactory.create_batch(2),
        start_date=closest_date,
        enrollment_start=None,
        location="Portland, ME",
        duration="3 - 4 weeks",
        min_weeks=3,
        max_weeks=4,
        time_commitment="5 - 10 hours per week",
        min_weekly_hours=5,
        max_weekly_hours=10,
    )
    LearningResourceRunFactory.create(
        learning_resource=course,
        published=True,
        availability=Availability.dated.name,
        prices=[Decimal("0.00"), Decimal("50.00")],
        resource_prices=LearningResourcePriceFactory.create_batch(2),
        start_date=furthest_date,
        enrollment_start=None,
        location="Portland, OR",
        duration="7 - 9 weeks",
        min_weeks=7,
        max_weeks=9,
        time_commitment="8 - 9 hours per week",
        min_weekly_hours=8,
        max_weekly_hours=19,
    )
    result = load_run_dependent_values(course)
    course.refresh_from_db()
    assert (
        result.prices == course.prices == ([] if not certification else best_run.prices)
    )
    assert (
        result.next_start_date
        == course.next_start_date
        == best_run.start_date
        == closest_date
    )
    assert (
        list(result.resource_prices)
        == list(course.resource_prices.all())
        == ([] if not certification else list(best_run.resource_prices.all()))
    )
    assert result.availability == course.availability == Availability.dated.name
    assert result.location == course.location == best_run.location
    for key in [
        "duration",
        "time_commitment",
        "min_weeks",
        "max_weeks",
        "min_weekly_hours",
        "max_weekly_hours",
    ]:
        assert getattr(result, key) == getattr(course, key) == getattr(best_run, key)


def test_load_run_dependent_values_resets_next_start_date():
    """Test that next_start_date is reset to None when best_run becomes None"""
    # Create a published course with an existing next_start_date
    previous_date = now_in_utc() + timedelta(days=5)
    course = LearningResourceFactory.create(
        is_course=True,
        published=True,
        next_start_date=previous_date,  # Course previously had a start date
    )

    # Ensure course has no runs, so best_run will return None
    course.runs.all().update(published=False)
    assert course.best_run is None

    # Verify the course initially has a next_start_date
    assert course.next_start_date == previous_date

    # Call load_run_dependent_values
    result = load_run_dependent_values(course)

    # Refresh course from database
    course.refresh_from_db()

    # Verify that next_start_date was reset to None
    assert result.next_start_date is None
    assert course.next_start_date is None


@pytest.mark.parametrize(
    ("has_start_date", "has_enrollment_start", "expect_next_start_date"),
    [
        (True, True, True),
        (True, False, True),
        (False, True, False),  # next_run requires start_date > now
        (False, False, False),
    ],
)
def test_load_run_dependent_values_next_start_date(
    has_start_date, has_enrollment_start, expect_next_start_date
):
    """Test that next_start_date is correctly set from the next_run (future runs only)"""
    course = LearningResourceFactory.create(is_course=True, published=True, runs=[])

    now = now_in_utc()
    future_start = now + timedelta(days=30)
    future_enrollment_start = now + timedelta(days=15)

    # Create a run with future dates
    LearningResourceRunFactory.create(
        learning_resource=course,
        published=True,
        start_date=future_start if has_start_date else None,
        enrollment_start=future_enrollment_start if has_enrollment_start else None,
    )

    # Call load_run_dependent_values
    result = load_run_dependent_values(course)

    # Refresh course from database
    course.refresh_from_db()

    # Verify that next_start_date is set correctly
    if expect_next_start_date:
        # next_start_date should be the max of start_date and enrollment_start
        expected_date = max(
            filter(
                None,
                [
                    future_start if has_start_date else None,
                    future_enrollment_start if has_enrollment_start else None,
                ],
            )
        )
        assert result.next_start_date == expected_date
    else:
        # No future dates, so next_start_date should be None
        assert result.next_start_date is None


@pytest.mark.parametrize(
    ("is_scholar_course", "tag_counts", "expected_score"),
    [
        (False, [24, 24, 1, 1, 8, 1, 1], 1.0),
        (False, [24, 0, 0, 0, 0, 0, 0], 0.4),
        (False, [12, 0, 0, 0, 0, 0, 0], 0.2),
        (False, [0, 24, 0, 0, 0, 0, 0], 0.2),
        (False, [0, 0, 1, 0, 0, 0, 0], 0.2),
        (False, [0, 0, 0, 1, 0, 0, 0], 0.2),
        (False, [0, 0, 0, 0, 4, 4, 2], 0.2),
        (False, [0, 0, 0, 0, 2, 2, 1], 0.1),
        (True, [0, 0, 0, 0, 0, 1, 0], 1.0),
    ],
)
def test_calculate_completeness(mocker, is_scholar_course, tag_counts, expected_score):
    """Test that calculate_completeness returns the expected value"""
    mock_index = mocker.patch("learning_resources.etl.loaders.update_index")
    tag_names = [
        "Lecture Videos",
        "Lecture Notes",
        "Exams with Solutions",
        "Exams",
        "Problem Sets with Solutions",
        "Problem Sets",
        "Assignments",
    ]
    resource = LearningResourceFactory.create(
        is_course=True,
        etl_source=ETLSource.ocw.name,
        platform=LearningResourcePlatformFactory.create(code=PlatformType.ocw.name),
        offered_by=LearningResourceOfferorFactory.create(is_ocw=True),
        completeness=1.0,
    )
    run = resource.runs.first()
    if is_scholar_course:
        course = resource.course
        course.course_numbers = [{"value": "scholarly-course-18.01SC"}]
        course.save()
    tags_with_counts = zip(tag_names, tag_counts)
    tags_list = []
    for tag_name, count in tags_with_counts:
        content_tag = LearningResourceContentTagFactory.create(name=tag_name)
        ContentFileFactory.create_batch(count, run=run, content_tags=[content_tag])
        tags_list.extend([[tag_name]] * count)
    assert round(calculate_completeness(run), ndigits=2) == expected_score
    assert (
        round(calculate_completeness(run, content_tags=tags_list), ndigits=2)
        == expected_score
    )
    assert mock_index.call_count == (1 if resource.completeness != 1.0 else 0)


def test_calculate_completeness_with_none_content_tags(mocker):
    """Test that calculate_completeness handles None values in content_tags list"""
    mock_index = mocker.patch("learning_resources.etl.loaders.update_index")
    resource = LearningResourceFactory.create(
        is_course=True,
        etl_source=ETLSource.ocw.name,
        platform=LearningResourcePlatformFactory.create(code=PlatformType.ocw.name),
        offered_by=LearningResourceOfferorFactory.create(is_ocw=True),
        completeness=0.0,
    )
    run = resource.runs.first()

    # Create some content files with tags
    content_tag = LearningResourceContentTagFactory.create(name="Lecture Videos")
    ContentFileFactory.create_batch(12, run=run, content_tags=[content_tag])

    # Test with content_tags list containing None values
    content_tags_with_none = [["Lecture Videos"]] * 12 + [None, None]

    # Should not raise an error and should calculate score based on non-None values
    score = calculate_completeness(run, content_tags=content_tags_with_none)
    assert score == 0.2  # 12 lecture videos / 24 = 0.5 * 0.4 = 0.2
    assert mock_index.call_count == 1


def test_load_content_files_with_none_content_tags(mocker):
    """Test that load_content_files handles None content_tags in source data"""
    course = LearningResourceFactory.create(is_course=True, create_runs=False)
    course_run = LearningResourceRunFactory.create(
        published=True, learning_resource=course
    )

    # Content data with some files having None content_tags
    content_data = [
        {"uid": "file1", "content_tags": ["Lecture Videos"]},
        {"uid": "file2", "content_tags": None},  # None value
        {"uid": "file3", "content_tags": ["Lecture Notes"]},
        {"uid": "file4"},  # Missing content_tags key
    ]

    mock_load_content_file = mocker.patch(
        "learning_resources.etl.loaders.load_content_file",
        side_effect=lambda run, _data: ContentFileFactory.create(run=run).id,
        autospec=True,
    )
    mocker.patch(
        "learning_resources_search.plugins.tasks.index_run_content_files.si",
    )
    mock_calc_score = mocker.patch(
        "learning_resources.etl.loaders.calculate_completeness"
    )

    # Should not raise an error
    result = load_content_files(course_run, content_data, calc_completeness=True)

    assert mock_load_content_file.call_count == len(content_data)
    assert mock_calc_score.call_count == 1
    assert len(result) == len(content_data)

    # Verify content_tags passed to calculate_completeness doesn't contain None
    call_args = mock_calc_score.call_args
    content_tags_arg = call_args.kwargs.get("content_tags")
    # All None values should have been converted to empty lists
    assert all(tags == [] or isinstance(tags, list) for tags in content_tags_arg)


def test_course_with_unpublished_force_ingest_is_test_mode():
    """
    Test that a course with force_ingest set to True
    and published set to False is marked as a test mode course
    """
    platform = LearningResourcePlatformFactory.create()
    course_data = {
        "readable_id": "testid",
        "platform": platform.code,
        "professional": True,
        "title": "test",
        "image": {"url": "http://test.com"},
        "description": "test",
        "force_ingest": True,
        "url": "http://test.com",
        "published": False,
        "departments": [],
        "runs": [
            {
                "run_id": "test-run",
                "enrollment_start": "2017-01-01T00:00:00Z",
                "start_date": "2017-01-20T00:00:00Z",
                "end_date": "2017-06-20T00:00:00Z",
            }
        ],
    }
    course = load_course(course_data)
    assert course.require_summaries is True
    assert course.test_mode is True
    assert course.published is False


@pytest.mark.django_db
def test_load_documents(mocker, climate_platform, mock_get_similar_topics_decision):
    documents_data = [
        {
            "title": "test",
            "readable_id": "test-article",
            "url": "",
            "description": "summary",
            "topics": [],
            "full_description": "",
            "image": {"url": "http://test.com"},
            "published": True,
            "etl_source": ETLSource.mit_climate.name,
            "offered_by": {
                "code": OfferedBy.climate.name,
            },
            "platform": PlatformType.climate.name,
        }
    ]
    unpublished_article = LearningResourceFactory.create(
        resource_type=LearningResourceType.document.name,
        etl_source=ETLSource.mit_climate.name,
        published=True,
    )
    already_unpublished_article = LearningResourceFactory.create(
        resource_type=LearningResourceType.document.name,
        etl_source=ETLSource.mit_climate.name,
        published=False,
    )
    other_source_article = LearningResourceFactory.create(
        resource_type=LearningResourceType.document.name,
        etl_source=ETLSource.oll.name,
        published=True,
    )
    mock_bulk_unpublish = mocker.patch(
        "learning_resources.etl.loaders.bulk_resources_unpublished_actions",
        autospec=True,
    )
    result = loaders.load_documents(ETLSource.mit_climate.name, documents_data)

    assert result[0].title == documents_data[0]["title"]
    assert result[0].published is True

    # a document missing from the batch is unpublished in the database as well
    # as handed to the unpublish actions, which only remove it from search
    mock_bulk_unpublish.assert_called_once_with(
        [unpublished_article.id], LearningResourceType.document.name
    )
    unpublished_article.refresh_from_db()
    assert unpublished_article.published is False
    already_unpublished_article.refresh_from_db()
    assert already_unpublished_article.published is False
    other_source_article.refresh_from_db()
    assert other_source_article.published is True


@pytest.mark.django_db
@pytest.mark.parametrize("create_hidden_ocw_learning_materials", [True, False])
def test_load_learning_materials(
    mocker, settings, create_hidden_ocw_learning_materials
):
    """
    Test that load_learning_materials runs load_learning_material
    based on CREATE_HIDDEN_OCW_LEARNING_MATERIALS setting
    """

    settings.CREATE_HIDDEN_OCW_LEARNING_MATERIALS = create_hidden_ocw_learning_materials

    ocw = LearningResourcePlatformFactory.create(code=PlatformType.ocw.name)
    ocw_course = CourseFactory.create(
        platform=ocw.code,
        learning_resource__is_course=True,
    )

    assignments_tag = LearningResourceContentTagFactory.create(
        name="Programming Assignments"
    )
    textbook_tag = LearningResourceContentTagFactory.create(name="Open Textbooks")
    irrelevant_content_tag = LearningResourceContentTagFactory.create(name="Syllabus")

    no_longer_relevant_resource = LearningResourceFactory.create(
        resource_type=LearningResourceType.document.name,
    )

    assignments_content_file = ContentFileFactory.create(
        run=ocw_course.learning_resource.runs.first(),
        content_tags=[assignments_tag],
        content_type=CONTENT_TYPE_FILE,
    )

    textbook_content_file = ContentFileFactory.create(
        run=ocw_course.learning_resource.runs.first(),
        content_tags=[textbook_tag],
        content_type=CONTENT_TYPE_FILE,
    )

    other_content_file = ContentFileFactory.create(
        run=ocw_course.learning_resource.runs.first(),
        content_tags=[irrelevant_content_tag],
        direct_learning_resource=no_longer_relevant_resource,
        content_type=CONTENT_TYPE_FILE,
    )

    mock_index = mocker.patch("learning_resources.etl.loaders.update_index")

    load_learning_materials_spy = mocker.spy(loaders, "load_learning_material")

    loaders.load_learning_materials(
        course_run=ocw_course.learning_resource.runs.first(),
        content_file_ids=[
            assignments_content_file.id,
            textbook_content_file.id,
            other_content_file.id,
        ],
    )

    if create_hidden_ocw_learning_materials:
        # Open Textbooks are promoted; the assignment was not converted to
        # structured markdown, so it has no problems and is not promoted
        assert load_learning_materials_spy.call_count == 1
        load_learning_materials_spy.assert_any_call(
            ocw_course.learning_resource.runs.first(),
            textbook_content_file,
            {"Open Textbooks"},
        )
        resource_relationships = ocw_course.learning_resource.children.all()
        assert resource_relationships.count() == 1
        assert set(
            resource_relationships.values_list("child__resource_category", flat=True)
        ) == {OCW_CONTENT_CATEGORY_OPEN_TEXTBOOKS}

        # 1 load_learning_material call (which calls update_index)
        # + 1 for unpublishing no_longer_relevant_resource
        assert mock_index.call_count == 2

        no_longer_relevant_resource.refresh_from_db()
        assert no_longer_relevant_resource.published is False
    else:
        # Only textbook is promoted
        assert load_learning_materials_spy.call_count == 1
        resource_relationships = ocw_course.learning_resource.children.all()
        assert resource_relationships.count() == 1


@pytest.mark.django_db
def test_load_learning_materials_demotes_page_content_files(mocker, settings):
    """
    Page content files should not be promoted to learning resources.
    If a page content file was previously promoted (has direct_learning_resource),
    load_learning_materials should unpublish that resource and clear the link.
    """
    ocw = LearningResourcePlatformFactory.create(code=PlatformType.ocw.name)
    ocw_course = CourseFactory.create(
        platform=ocw.code,
        learning_resource__is_course=True,
    )
    relevant_content_tag = LearningResourceContentTagFactory.create(
        name="Programming Assignments"
    )
    previously_promoted_resource = LearningResourceFactory.create(
        resource_type=LearningResourceType.document.name,
        published=True,
    )

    page_content_file = ContentFileFactory.create(
        run=ocw_course.learning_resource.runs.first(),
        content_tags=[relevant_content_tag],
        direct_learning_resource=previously_promoted_resource,
        content_type=CONTENT_TYPE_PAGE,
    )

    mock_index = mocker.patch("learning_resources.etl.loaders.update_index")

    loaders.load_learning_materials(
        course_run=ocw_course.learning_resource.runs.first(),
        content_file_ids=[page_content_file.id],
    )

    previously_promoted_resource.refresh_from_db()
    assert previously_promoted_resource.published is False

    page_content_file.refresh_from_db()
    assert page_content_file.direct_learning_resource is None

    mock_index.assert_called_once_with(
        previously_promoted_resource, newly_created=False
    )

    # No learning materials should be linked to the course
    assert ocw_course.learning_resource.children.count() == 0


@pytest.mark.django_db
def test_load_learning_materials_preserves_videos(mocker, settings):
    """
    Content files with a direct_learning_resource whose resource_type is
    video should be preserved as-is (not re-promoted or unpublished).
    Their resource id should appear in the final material_ids list so
    the course keeps them as children.
    """
    settings.CREATE_HIDDEN_OCW_LEARNING_MATERIALS = True
    ocw = LearningResourcePlatformFactory.create(code=PlatformType.ocw.name)
    ocw_course = CourseFactory.create(
        platform=ocw.code,
        learning_resource__is_course=True,
    )
    run = ocw_course.learning_resource.runs.first()

    # A video resource created by YouTube ETL
    video_resource = LearningResourceFactory.create(
        resource_type=LearningResourceType.video.name,
        published=True,
    )

    # Content file linked to the video resource
    video_content_file = ContentFileFactory.create(
        run=run,
        direct_learning_resource=video_resource,
        content_type=CONTENT_TYPE_FILE,
    )

    mock_index = mocker.patch("learning_resources.etl.loaders.update_index")

    loaders.load_learning_materials(
        course_run=run,
        content_file_ids=[video_content_file.id],
    )

    # The video resource should still be published and unchanged
    video_resource.refresh_from_db()
    assert video_resource.published is True

    # The content file should still be linked to the video resource
    video_content_file.refresh_from_db()
    assert video_content_file.direct_learning_resource == video_resource

    # The course should have the video as a child
    assert ocw_course.learning_resource.children.filter(
        child=video_resource,
        relation_type=LearningResourceRelationTypes.COURSE_LEARNING_MATERIALS,
    ).exists()

    # update_index should not have been called (no changes needed)
    mock_index.assert_not_called()


def _practice_problem_setup(
    content=None, tag="Problem Sets", extension=".pdf", **file_kwargs
):
    """Create an OCW course run with a problem set PDF"""
    ocw = LearningResourcePlatformFactory.create(code=PlatformType.ocw.name)
    ocw_course = CourseFactory.create(
        platform=ocw.code,
        learning_resource__is_course=True,
    )
    run = ocw_course.learning_resource.runs.first()
    content_file = ContentFileFactory.create(
        run=run,
        content_tags=[LearningResourceContentTagFactory.create(name=tag)],
        content_type=CONTENT_TYPE_FILE,
        file_extension=extension,
        title="Problem Set 1",
        url="https://ocw.mit.edu/courses/x/resources/ps1.pdf",
        image_src=None,
        content=structured_markdown() if content is None else content,
        **file_kwargs,
    )
    return run, content_file


@pytest.mark.django_db
def test_load_learning_materials_practice_problems(mocker, settings):
    """A structured problem set PDF becomes a learning material per problem"""
    settings.CREATE_HIDDEN_OCW_LEARNING_MATERIALS = True
    whole_file = LearningResourceFactory.create(
        resource_type=LearningResourceType.document.name, published=True
    )
    run, content_file = _practice_problem_setup(direct_learning_resource=whole_file)
    mock_index = mocker.patch("learning_resources.etl.loaders.update_index")

    loaders.load_learning_materials(run, [content_file.id])

    problems = PracticeProblem.objects.filter(content_file=content_file).order_by(
        "number"
    )
    assert [p.number for p in problems] == ["1", "2"]
    first, second = problems
    resource = first.learning_resource
    assert resource.readable_id == f"{run.run_id}-{content_file.key}#problem-1"
    assert resource.resource_type == LearningResourceType.document.name
    assert resource.resource_category == "Practice & Assignment"
    assert resource.title == "Car and Bicycle Rider"
    assert resource.url == f"{content_file.url}#page=1"
    assert resource.published is True
    assert resource.platform == run.learning_resource.platform
    assert resource.offered_by == run.learning_resource.offered_by
    assert resource.description.startswith("A car moves at speed $v_0$. Find")
    assert list(resource.resource_tags.values_list("name", flat=True)) == [
        "Problem Sets"
    ]
    assert first.statement == "A car moves at speed $v_0$."
    assert [part["label"] for part in first.parts] == ["a", "b"]
    assert first.solution
    assert first.pages == [1, 2]
    assert first.document_title == "Problem Set 1"
    # no friendly title: the file's title names the problem
    assert second.learning_resource.title == "Problem Set 1: Problem 2"
    # a problem's image is its first figure, if it has one
    assert resource.image.url == "https://example.com/p1_1.png"
    assert resource.image.alt == "a velocity plot"
    assert second.learning_resource.image is None

    assert set(
        run.learning_resource.children.filter(
            relation_type=LearningResourceRelationTypes.COURSE_LEARNING_MATERIALS
        ).values_list("child_id", flat=True)
    ) == {first.learning_resource_id, second.learning_resource_id}

    # the whole file is no longer a learning material
    whole_file.refresh_from_db()
    assert whole_file.published is False
    content_file.refresh_from_db()
    assert content_file.direct_learning_resource is None
    mock_index.assert_any_call(whole_file, newly_created=False)
    mock_index.assert_any_call(first.learning_resource, True)  # noqa: FBT003


@pytest.mark.django_db
def test_load_learning_materials_practice_problems_reloaded(mocker, settings):
    """Loading again keeps problems' ids and unpublishes problems that are gone"""
    settings.CREATE_HIDDEN_OCW_LEARNING_MATERIALS = True
    run, content_file = _practice_problem_setup()
    mocker.patch("learning_resources.etl.loaders.update_index")
    loaders.load_learning_materials(run, [content_file.id])
    ids = dict(PracticeProblem.objects.values_list("number", "learning_resource_id"))

    # converted again without problem 2
    content_file.content = structured_markdown().split('<!-- node: {"id": "n6"')[0]
    content_file.save()
    loaders.load_learning_materials(run, [content_file.id])

    assert PracticeProblem.objects.get(number="1").learning_resource_id == ids["1"]
    assert LearningResource.objects.get(id=ids["1"]).published is True
    assert LearningResource.objects.get(id=ids["2"]).published is False
    assert list(run.learning_resource.children.values_list("child_id", flat=True)) == [
        ids["1"]
    ]

    # the file failed to load: it stays published, and so do its problems
    loaders.load_learning_materials(run, [])
    assert LearningResource.objects.get(id=ids["1"]).published is True

    # the file is gone from the run
    content_file.published = False
    content_file.save()
    loaders.load_learning_materials(run, [])
    assert LearningResource.objects.get(id=ids["1"]).published is False


@pytest.fixture
def mock_assess(mocker):
    """Judge problem 2 unlikely to stand on its own, and problem 1 likely to"""

    def assess(problem, _course_title):
        problem.challenge_level = "foundational"
        problem.standalone_probability = 0.1 if problem.number == "2" else 0.9

    return mocker.patch(
        "learning_resources.etl.loaders.assess_problem", side_effect=assess
    )


@pytest.mark.django_db
@pytest.mark.usefixtures("mock_assess")
def test_load_learning_materials_practice_problems_quality(
    mocker, settings, django_capture_on_commit_callbacks
):
    """Problems unlikely to stand on their own are stored but not published"""
    settings.CREATE_HIDDEN_OCW_LEARNING_MATERIALS = True
    settings.PRACTICE_PROBLEM_MIN_STANDALONE_PROBABILITY = 0
    run, content_file = _practice_problem_setup()
    mock_index = mocker.patch("learning_resources.etl.loaders.update_index")
    mock_tag = mocker.patch("learning_resources.tasks.tag_practice_problem_concepts")

    # no threshold: the answers are only recorded
    with django_capture_on_commit_callbacks(execute=True):
        loaders.load_learning_materials(run, [content_file.id])
    good = PracticeProblem.objects.get(number="1")
    bad = PracticeProblem.objects.get(number="2")
    assert good.challenge_level == "foundational"
    assert bad.standalone_probability == 0.1
    assert bad.learning_resource.published is True
    mock_tag.delay.assert_called_once_with([good.id, bad.id])

    # with one, a problem already published is unpublished
    settings.PRACTICE_PROBLEM_MIN_STANDALONE_PROBABILITY = 0.5
    mock_tag.reset_mock()
    mock_index.reset_mock()
    with django_capture_on_commit_callbacks(execute=True):
        loaders.load_learning_materials(run, [content_file.id])
    bad = PracticeProblem.objects.get(id=bad.id)
    good = PracticeProblem.objects.get(id=good.id)
    assert bad.learning_resource.published is False
    assert good.learning_resource.published is True
    assert list(run.learning_resource.children.values_list("child_id", flat=True)) == [
        good.learning_resource_id
    ]
    mock_index.assert_any_call(bad.learning_resource, False)  # noqa: FBT003
    mock_tag.delay.assert_called_once_with([good.id])

    # concepts are not read again while the problem is the same
    good.concepts_checksum = concepts_checksum(good, run.learning_resource.title)
    good.save()
    mock_tag.reset_mock()
    with django_capture_on_commit_callbacks(execute=True):
        loaders.load_learning_materials(run, [content_file.id])
    mock_tag.delay.assert_not_called()


@pytest.mark.django_db
def test_load_learning_materials_practice_problems_topics(
    mocker, settings, no_decision_model_topics
):
    """A new problem gets its topics from the decision model, once"""
    settings.CREATE_HIDDEN_OCW_LEARNING_MATERIALS = True
    LearningResourceTopicFactory.create(name="Physics", parent=None)
    no_decision_model_topics.return_value = ["Physics"]
    run, content_file = _practice_problem_setup()
    mocker.patch("learning_resources.etl.loaders.update_index")

    loaders.load_learning_materials(run, [content_file.id])

    problems = PracticeProblem.objects.filter(content_file=content_file)
    assert problems.count() == no_decision_model_topics.call_count == 2
    for problem in problems:
        assert [topic.name for topic in problem.learning_resource.topics.all()] == [
            "Physics"
        ]
    assert no_decision_model_topics.call_args.args[0] == {
        "title": "Problem Set 1: Problem 2",
        "description": problems.get(number="2").learning_resource.description,
        "full_description": None,
    }

    # loading again keeps the problems' topics without asking the model
    loaders.load_learning_materials(run, [content_file.id])
    assert no_decision_model_topics.call_count == 2


@pytest.mark.django_db
def test_load_learning_materials_practice_problems_sections(mocker, settings):
    """Problems sharing a printed number are told apart by their section"""
    settings.CREATE_HIDDEN_OCW_LEARNING_MATERIALS = True
    content = (
        _header()
        + _node("a1", "problem", problem="1", number="1", section="Part A")
        + "## Problem 1\n\nFirst.\n"
        + _node("b1", "problem", problem="1", number="1", section="Part B")
        + "## Problem 1\n\nSecond.\n"
        + _node("c1", "problem", problem="1", number="1")
        + "## Problem 1\n\nThird.\n"
    )
    run, content_file = _practice_problem_setup(content=content)
    mocker.patch("learning_resources.etl.loaders.update_index")

    loaders.load_learning_materials(run, [content_file.id])

    prefix = f"{run.run_id}-{content_file.key}#"
    assert dict(
        PracticeProblem.objects.values_list("node_id", "learning_resource__readable_id")
    ) == {
        "a1": f"{prefix}problem-1",
        "b1": f"{prefix}problem-part-b-1",
        # no section to tell it apart
        "c1": f"{prefix}problem-1-c1",
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("hidden_materials", "content", "tag", "extension"),
    [
        # prod: Practice & Assignment files are not promoted
        (False, None, "Problem Sets", ".pdf"),
        # not converted, or structuring failed its checks
        (True, "Plain text from tika", "Problem Sets", ".pdf"),
        (True, structured_markdown(status="needs_review"), "Exams", ".pdf"),
        # a solutions file, by its kind or its tag
        (True, structured_markdown(kind="solutions"), "Problem Sets", ".pdf"),
        (True, None, "Problem Set Solutions", ".pdf"),
        # not a practice and assignment file, or not a pdf
        (True, None, "Lecture Notes", ".pdf"),
        (True, None, "Problem Sets", ".docx"),
    ],
    ids=[
        "setting-off",
        "unstructured",
        "needs-review",
        "solutions-kind",
        "solutions-tag",
        "tag",
        "docx",
    ],
)
def test_load_learning_materials_no_practice_problems(  # noqa: PLR0913
    mocker, settings, hidden_materials, content, tag, extension
):
    """Files with no problems to read, or with the setting off, get no problems"""
    settings.CREATE_HIDDEN_OCW_LEARNING_MATERIALS = hidden_materials
    run, content_file = _practice_problem_setup(
        content=content, tag=tag, extension=extension
    )
    mocker.patch("learning_resources.etl.loaders.update_index")

    loaders.load_learning_materials(run, [content_file.id])

    assert not PracticeProblem.objects.exists()
    assert not run.learning_resource.children.exists()


@pytest.mark.django_db
def test_load_learning_materials_problems_with_solutions(mocker, settings):
    """A file tagged as a problem set and its solutions has its problems read"""
    settings.CREATE_HIDDEN_OCW_LEARNING_MATERIALS = True
    run, content_file = _practice_problem_setup()
    content_file.content_tags.add(
        LearningResourceContentTagFactory.create(name="Problem Set Solutions")
    )
    mocker.patch("learning_resources.etl.loaders.update_index")

    loaders.load_learning_materials(run, [content_file.id])

    problems = PracticeProblem.objects.filter(content_file=content_file)
    assert sorted(p.number for p in problems) == ["1", "2"]
    assert all(p.learning_resource.published for p in problems)


ORBIT = (
    "A satellite of mass $m$ moves in a circular orbit of radius $r$ around a"
    " planet. Find its speed and the period of its orbit."
)
PULLEY = (
    "Two blocks hang from a rope over a massless pulley without friction. Find the"
    " acceleration of each block after they are released from rest."
)


@pytest.mark.django_db
@pytest.mark.parametrize("solution_tag", ["Problem Set Solutions", "Exam Solutions"])
def test_load_learning_materials_answer_key_repeats(mocker, settings, solution_tag):
    """An answer key adds only the problems its course's question files lack"""
    settings.CREATE_HIDDEN_OCW_LEARNING_MATERIALS = True
    mocker.patch("learning_resources.etl.loaders.update_index")
    markdown = structured_markdown().replace("A car moves at speed $v_0$.", ORBIT)
    run, question_file = _practice_problem_setup(markdown)
    answer_key = ContentFileFactory.create(
        run=run,
        content_tags=[
            LearningResourceContentTagFactory.create(name="Problem Sets"),
            LearningResourceContentTagFactory.create(name=solution_tag),
        ],
        content_type=CONTENT_TYPE_FILE,
        file_extension=".pdf",
        image_src=None,
        content=markdown.replace("Compute $\\int_0^1 x\\,dx$.", PULLEY),
    )

    def published_numbers():
        return sorted(
            PracticeProblem.objects.filter(
                content_file=answer_key, learning_resource__published=True
            ).values_list("number", flat=True)
        )

    # while the question file has no problems, the key's are all there is
    ContentFile.objects.filter(id=question_file.id).update(content="not converted")
    loaders.load_learning_materials(run, [question_file.id, answer_key.id])
    assert published_numbers() == ["1", "2"]

    ContentFile.objects.filter(id=question_file.id).update(content=markdown)
    loaders.load_learning_materials(run, [question_file.id, answer_key.id])
    assert published_numbers() == ["2"]
    assert (
        question_file.practice_problems.filter(
            learning_resource__published=True
        ).count()
        == 2
    )

    # a question file that failed to load this time still has its problems
    loaders.load_learning_materials(run, [answer_key.id])
    assert published_numbers() == ["2"]


@pytest.mark.django_db
@pytest.mark.parametrize("learning_material_exists", [True, False])
def test_load_learning_material(mocker, learning_material_exists):
    """
    Test that load_learning_material creates a LearningMaterial
    for the given content file and links it to the course run
    """

    ocw = LearningResourcePlatformFactory.create(code=PlatformType.ocw.name)
    ocw_course = CourseFactory.create(
        platform=ocw.code,
        learning_resource__is_course=True,
    )

    content_tag = LearningResourceContentTagFactory.create(
        name="Programming Assignments"
    )

    content_file = ContentFileFactory.create(
        run=ocw_course.learning_resource.runs.first(),
        content_tags=[content_tag],
    )

    if learning_material_exists:
        existing_learning_material = LearningResourceFactory.create()

        existing_learning_material.readable_id = (
            f"{ocw_course.learning_resource.runs.first().run_id}-{content_file.key}"
        )
        existing_learning_material.platform = ocw_course.learning_resource.platform
        existing_learning_material.save()

        content_file.direct_learning_resource = existing_learning_material
        content_file.save()

    loaders.load_learning_material(
        ocw_course.learning_resource.runs.first(),
        content_file,
        {"Programming Assignments"},
    )

    assert (
        LearningResource.objects.filter(
            resource_type=LearningResourceType.document.name
        ).count()
        == 1
    )

    learning_material = LearningResource.objects.filter(
        resource_type=LearningResourceType.document.name
    ).last()

    assert learning_material.title == content_file.title
    assert learning_material.url == content_file.url

    assert content_file.direct_learning_resource_id == learning_material.id


def test_load_learning_material_gets_model_topics(no_decision_model_topics):
    """A new learning material such as an open textbook gets the model's topics"""
    LearningResourceTopicFactory.create(name="Biology", parent=None)
    no_decision_model_topics.return_value = ["Biology"]
    ocw = LearningResourcePlatformFactory.create(code=PlatformType.ocw.name)
    run = CourseFactory.create(
        platform=ocw.code, learning_resource__is_course=True
    ).learning_resource.runs.first()
    content_file = ContentFileFactory.create(
        run=run,
        content_tags=[LearningResourceContentTagFactory.create(name="Open Textbooks")],
    )

    material = LearningResource.objects.get(
        id=loaders.load_learning_material(run, content_file, {"Open Textbooks"})
    )

    assert [topic.name for topic in material.topics.all()] == ["Biology"]


def _unit_data(external_id, kind, files):
    return {
        "external_id": external_id,
        "kind": kind,
        "title": f"Title {external_id}",
        "url": f"https://example.com/{external_id}",
        "content_files": files,
    }


def test_load_course_units():
    """Units are upserted in order, link only published files and drop when empty"""
    run = LearningResourceRunFactory.create()
    lecture, notes, problem = ContentFileFactory.create_batch(3, run=run)
    unpublished = ContentFileFactory.create(run=run, published=False)
    other_run_file = ContentFileFactory.create()

    units_data = [
        _unit_data("seq1", "unit", {lecture.key: "core", notes.key: "supplementary"}),
        # links nothing published on this run, so it is dropped
        _unit_data("seq_empty", "unit", {unpublished.key: "core", "gone": "core"}),
        _unit_data("seq2", "unit", {problem.key: "assessment", notes.key: "core"}),
        _unit_data(
            "context", "context", {other_run_file.key: "core", lecture.key: "core"}
        ),
    ]
    load_course_units(run, units_data)

    units = list(run.units.order_by("id"))
    assert [(u.external_id, u.kind, u.position) for u in units] == [
        ("seq1", "unit", 0),
        ("seq2", "unit", 1),
        ("context", "context", None),
    ]
    assert [
        (link.content_file_id, link.relation, link.position)
        for link in units[0].unitcontentfile_set.all()
    ] == [(lecture.id, "core", 0), (notes.id, "supplementary", 1)]
    assert [link.position for link in units[1].unitcontentfile_set.all()] == [0, 1]
    # the context has no order
    assert [link.position for link in units[2].unitcontentfile_set.all()] == [None]
    assert set(notes.units.all()) == {units[0], units[1]}
    assert list(units[2].content_files.all()) == [lecture]

    # a reload keeps the ids of surviving units and replaces their links
    unit_ids = load_course_units(
        run, [_unit_data("seq2", "unit", {lecture.key: "core"})]
    )
    assert unit_ids == [units[1].id]
    assert list(run.units.all()) == [units[1]]
    assert list(units[1].content_files.all()) == [lecture]
    assert Unit.objects.get(id=units[1].id).position == 0


def test_load_course_units_queries_per_run():
    """The query count doesn't grow with the number of units or links"""
    from django.test.utils import CaptureQueriesContext

    def queries_for(count):
        run = LearningResourceRunFactory.create()
        files = ContentFileFactory.create_batch(count, run=run)
        units_data = [
            _unit_data(f"seq{n}", "unit", {file.key: "core" for file in files})
            for n in range(count)
        ]
        load_course_units(run, units_data)
        with CaptureQueriesContext(connection) as context:
            load_course_units(run, units_data[1:])
        return len(context.captured_queries)

    assert queries_for(2) == queries_for(8)


def test_load_course_units_duplicate_external_id():
    """A sequential the outline lists twice keeps its first place"""
    run = LearningResourceRunFactory.create()
    first, second = ContentFileFactory.create_batch(2, run=run)
    load_course_units(
        run,
        [
            _unit_data("seq1", "unit", {first.key: "core"}),
            _unit_data("seq2", "unit", {second.key: "core"}),
            _unit_data("seq1", "unit", {second.key: "core"}),
        ],
    )
    units = run.units.order_by("position")
    assert [(u.external_id, u.position) for u in units] == [("seq1", 0), ("seq2", 1)]
    assert list(units[0].content_files.all()) == [first]


def test_load_course_units_keeps_units_without_data():
    """
    An outline that could not be read keeps the run's units, minus their links
    to files no longer published
    """
    run = LearningResourceRunFactory.create()
    kept, dropped = ContentFileFactory.create_batch(2, run=run)
    load_course_units(
        run, [_unit_data("seq1", "unit", {kept.key: "core", dropped.key: "core"})]
    )
    dropped.published = False
    dropped.save()

    assert load_course_units(run, []) == list(run.units.values_list("id", flat=True))
    assert list(run.units.get().content_files.all()) == [kept]


def test_load_course_units_column_limits():
    """
    A long title is cut, a long url is dropped and a unit whose id is too long
    is skipped, so neither fails the load
    """
    run = LearningResourceRunFactory.create()
    file = ContentFileFactory.create(run=run)
    long_title = _unit_data("seq1", "unit", {file.key: "core"})
    long_title["title"] = "t" * 2000
    long_title["url"] = "https://example.com/" + "u" * 2048
    load_course_units(
        run, [long_title, _unit_data("s" * 1025, "unit", {file.key: "core"})]
    )

    unit = run.units.get()
    assert unit.external_id == "seq1"
    assert unit.title == "t" * 1024
    assert unit.url == ""


def test_load_course_units_keeps_a_unit_dropped_only_by_failed_files():
    """
    A unit the run has whose files failed to extract is kept with the links it
    still has; a new one, or one whose files are just gone, is dropped
    """
    run = LearningResourceRunFactory.create()
    kept = ContentFileFactory.create(run=run)
    load_course_units(
        run,
        [
            _unit_data("seq1", "unit", {kept.key: "core"}),
            _unit_data("seq2", "unit", {kept.key: "core"}),
        ],
    )
    seq1 = run.units.get(external_id="seq1")

    load_course_units(
        run,
        [
            _unit_data("seq1", "unit", {"failed": "core"}),
            _unit_data("seq2", "unit", {"gone": "core"}),
            _unit_data("seq3", "unit", {"failed": "core"}),
        ],
        failed_keys=["failed"],
    )

    assert list(run.units.values_list("id", "position")) == [(seq1.id, 0)]
    assert not run.units.get().content_files.exists()


def test_load_course_units_keeps_empty_context():
    """The context unit is kept with no files, unlike an empty sequential"""
    run = LearningResourceRunFactory.create()
    load_course_units(
        run,
        [
            _unit_data("seq1", "unit", {"gone": "core"}),
            _unit_data("context", "context", {}),
        ],
    )
    unit = run.units.get()
    assert (unit.external_id, unit.kind, unit.position) == ("context", "context", None)
    assert not unit.content_files.exists()


def test_load_course_and_unpublish_resources_refuse_a_shadow_run():
    """The loaders a sync calls per course write nothing inside a shadow run"""
    course = LearningResourceFactory.create(is_course=True, published=True)

    with shadowing():
        with pytest.raises(OwnershipError):
            loaders.load_course({"readable_id": course.readable_id})
        with pytest.raises(OwnershipError):
            loaders.unpublish_resources(LearningResource.objects.filter(id=course.id))

    course.refresh_from_db()
    assert course.published is True
