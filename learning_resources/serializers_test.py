"""Tests for learning_resources serializers"""

import copy
import datetime
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from channels.factories import (
    ChannelDepartmentDetailFactory,
    ChannelTopicDetailFactory,
    ChannelUnitDetailFactory,
)
from channels.models import Channel
from learning_resources import factories, serializers
from learning_resources.constants import (
    CURRENCY_USD,
    LEARNING_MATERIAL_RESOURCE_TYPE_GROUP,
    PROGRAM_RELATIONSHIPS_CONTEXT_KEY,
    Availability,
    CertificationType,
    Format,
    LearningResourceDelivery,
    LearningResourceRelationTypes,
    LearningResourceType,
    Pace,
    PlatformType,
)
from learning_resources.etl.loaders import load_instructors
from learning_resources.factories import (
    CourseFactory,
    LearningResourceFactory,
    LearningResourceInstructorFactory,
    LearningResourceOfferorFactory,
    LearningResourcePriceFactory,
    LearningResourceRunFactory,
    ProgramFactory,
)
from learning_resources.models import (
    ContentFile,
    LearningResource,
    LearningResourceRelationship,
)
from learning_resources.utils import learn_url_for_resource, path_slug
from main.test_utils import assert_json_equal, drf_datetime
from main.utils import frontend_absolute_url

pytestmark = pytest.mark.django_db


datetime_format = "%Y-%m-%dT%H:%M:%SZ"
datetime_millis_format = "%Y-%m-%dT%H:%M:%S.%fZ"


def test_serialize_course_to_json():
    """
    Verify that a serialized course contains the expected attributes
    """
    course = factories.CourseFactory.create()
    serializer = serializers.CourseSerializer(instance=course)

    assert_json_equal(
        serializer.data,
        {
            "course_numbers": serializers.CourseNumberSerializer(
                instance=course.course_numbers, many=True
            ).data
        },
    )


def test_serialize_program_to_json():
    """
    Verify that a serialized program contains courses as LearningResources
    """
    program = factories.ProgramFactory.create()

    # Add an unpublished course to the program
    course = factories.CourseFactory.create(is_unpublished=True)
    program.learning_resource.resources.add(
        course.learning_resource,
        through_defaults={
            "relation_type": LearningResourceRelationTypes.PROGRAM_COURSES
        },
    )

    serializer = serializers.ProgramSerializer(instance=program)
    assert_json_equal(
        serializer.data,
        {
            "course_count": program.courses.filter(child__published=True).count(),
            "program_count": program.child_programs.filter(
                child__published=True
            ).count(),
        },
    )


def test_serialize_learning_path_to_json():
    """
    Verify that a serialized learning path has the correct data
    """
    learning_path = factories.LearningPathFactory.create()
    serializer = serializers.LearningPathSerializer(instance=learning_path)

    assert_json_equal(
        serializer.data,
        {
            "id": learning_path.id,
            "item_count": learning_path.learning_resource.children.count(),
        },
    )


def test_serialize_podcast_to_json():
    """
    Verify that a serialized podcast has the correct data
    """
    podcast = factories.PodcastFactory.create()
    serializer = serializers.PodcastSerializer(instance=podcast)

    assert_json_equal(
        serializer.data,
        {
            "apple_podcasts_url": podcast.apple_podcasts_url,
            "episode_count": podcast.learning_resource.children.count(),
            "google_podcasts_url": podcast.google_podcasts_url,
            "id": podcast.id,
            "rss_url": podcast.rss_url,
        },
    )


def test_serialize_podcast_episode_to_json():
    """
    Verify that a serialized podcast episode has the correct data
    """
    podcast_episode = factories.PodcastEpisodeFactory.create()
    serializer = serializers.PodcastEpisodeSerializer(instance=podcast_episode)

    assert_json_equal(
        serializer.data,
        {
            "duration": podcast_episode.duration,
            "audio_url": podcast_episode.audio_url,
            "episode_link": podcast_episode.episode_link,
            "podcasts": podcast_episode.learning_resource.parents.filter(
                relation_type=LearningResourceRelationTypes.PODCAST_EPISODES.value
            ).values_list("parent__id", flat=True),
            "parent_podcasts": [],
            "id": podcast_episode.id,
            # transcript and rss are excluded: the transcript
            # is served from the dedicated endpoint, gated on has_transcript.
            "has_transcript": bool(podcast_episode.transcript),
        },
    )


def test_serialize_video_resource_playlists_to_json():
    """
    Verify that a serialized video resource has the correct playlist data
    """
    playlist = factories.VideoPlaylistFactory.create()
    video = factories.VideoFactory.create()
    LearningResourceRelationship.objects.get_or_create(
        parent=playlist.learning_resource,
        child=video.learning_resource,
        relation_type=LearningResourceRelationTypes.PLAYLIST_VIDEOS.value,
    )
    serializer = serializers.VideoResourceSerializer(instance=video.learning_resource)
    assert serializer.data["playlists"] == [playlist.learning_resource.id]


def test_serialize_video_resource_with_video_object():
    """
    Verify that VideoResourceSerializer correctly serializes a video with a Video object
    """
    video = factories.VideoFactory.create(
        duration="PT10M30S",
        transcript="This is the video transcript.",
    )
    resource = LearningResource.objects.for_serialization().get(
        pk=video.learning_resource.pk
    )
    serializer = serializers.VideoResourceSerializer(instance=resource)

    assert serializer.data["video"] == {
        "id": video.id,
        "duration": "PT10M30S",
        "caption_urls": [],
        "cover_image_url": None,
        "streaming_url": None,
        "license": None,
    }
    assert serializer.data["content_files"] == []
    assert serializer.data["description"] == resource.description


@pytest.mark.parametrize(
    "license_url", ["", "https://creativecommons.org/licenses/by-nc/4.0/"]
)
def test_serialize_video_and_playlist_license(license_url):
    """A video's and a playlist's license serialize as the URL, or None if blank"""
    video = factories.VideoFactory.create(license=license_url)
    playlist = factories.VideoPlaylistFactory.create(license=license_url)

    expected = license_url or None
    assert serializers.VideoSerializer(instance=video).data["license"] == expected
    assert (
        serializers.VideoPlaylistSerializer(instance=playlist).data["license"]
        == expected
    )


def test_serialize_video_resource_with_content_files():
    """
    Verify that VideoResourceSerializer correctly serializes a video with content files
    """
    video_resource = factories.LearningResourceFactory.create(
        resource_type=LearningResourceType.video.name,
        description="",
    )
    content_file = factories.ContentFileFactory.create(
        run=None,
        direct_learning_resource=video_resource,
        title="Video Content File",
        description="Content file description",
    )
    resource = LearningResource.objects.for_serialization().get(pk=video_resource.pk)
    serializer = serializers.VideoResourceSerializer(instance=resource)

    assert len(serializer.data["content_files"]) == 1
    assert serializer.data["content_files"][0]["id"] == content_file.id
    assert serializer.data["content_files"][0]["title"] == "Video Content File"
    # Full text fields are excluded from nested API responses
    for field in ("content", "summary", "flashcards"):
        assert field not in serializer.data["content_files"][0]
    # Description should fall back to content file's description when resource has none
    assert serializer.data["description"] == "Content file description"


def test_serialize_document_resource_with_content_files():
    """
    Verify that DocumentResourceSerializer serializes content files without
    the full text fields
    """
    document_resource = factories.LearningResourceFactory.create(
        resource_type=LearningResourceType.document.name,
    )
    content_file = factories.ContentFileFactory.create(
        run=None,
        direct_learning_resource=document_resource,
        title="Document Content File",
    )
    resource = LearningResource.objects.for_serialization().get(pk=document_resource.pk)
    serializer = serializers.DocumentResourceSerializer(instance=resource)

    assert len(serializer.data["content_files"]) == 1
    assert serializer.data["content_files"][0]["id"] == content_file.id
    for field in ("content", "summary", "flashcards"):
        assert field not in serializer.data["content_files"][0]


def test_serialize_practice_problem_resource():
    """A practice problem is serialized with its source, without its solution"""
    problem = factories.PracticeProblemFactory.create(
        pages=[2, 3],
        context="Take $g = 9.8$.",
        challenge_level="stretch",
        concepts=["Kinematics"],
    )
    problem.refresh_from_db()
    run = problem.content_file.run
    resource = LearningResource.objects.for_serialization().get(
        pk=problem.learning_resource_id
    )
    data = serializers.LearningResourceSerializer(instance=resource).data

    assert data["practice_problem"] == {
        "number": problem.number,
        "document_title": "Problem Set 1",
        "context": "Take $g = 9.8$.",
        "statement": problem.statement,
        "parts": [{"label": "a", "body": "Find $v(t)$."}],
        "pages": [2, 3],
        "topics": [],
        "points": "",
        "challenge_level": "stretch",
        "concepts": ["Kinematics"],
        "source": {
            "course_id": run.learning_resource.id,
            "course_title": run.learning_resource.title,
            "course_readable_id": run.learning_resource.readable_id,
            "semester": run.semester,
            "year": run.year,
            "file_title": problem.content_file.title,
            "file_url": problem.content_file.url,
        },
    }
    assert problem.solution not in str(data)


def test_serialize_document_resource_without_practice_problem():
    """A document that is not a practice problem has none"""
    document = factories.LearningResourceFactory.create(
        resource_type=LearningResourceType.document.name,
    )
    resource = LearningResource.objects.for_serialization().get(pk=document.pk)
    data = serializers.LearningResourceSerializer(instance=resource).data
    assert data["practice_problem"] is None


def test_serialize_podcast_episode_playlists_to_json():
    """
    Verify that a serialized podcast episode resource has the correct podcast data
    """
    podcast = factories.PodcastFactory.create()
    podcast_episode = factories.PodcastEpisodeFactory.create()
    LearningResourceRelationship.objects.get_or_create(
        parent=podcast.learning_resource,
        child=podcast_episode.learning_resource,
        relation_type=LearningResourceRelationTypes.PODCAST_EPISODES.value,
    )
    serializer = serializers.PodcastEpisodeSerializer(instance=podcast_episode)
    assert serializer.data["podcasts"] == [podcast.learning_resource.id]
    assert serializer.data["parent_podcasts"] == [
        {
            "id": podcast.learning_resource.id,
            "title": podcast.learning_resource.title,
            "readable_id": podcast.learning_resource.readable_id,
            "learn_url": learn_url_for_resource(podcast.learning_resource, []),
        }
    ]


@pytest.mark.parametrize("has_context", [True, False])
@pytest.mark.parametrize(
    ("params", "detail_key", "specific_serializer_cls", "detail_serializer_cls"),
    [
        (
            {"is_program": True},
            "program",
            serializers.ProgramResourceSerializer,
            serializers.ProgramSerializer,
        ),
        (
            {"is_course": True},
            "course",
            serializers.CourseResourceSerializer,
            serializers.CourseSerializer,
        ),
        (
            {"is_learning_path": True},
            "learning_path",
            serializers.LearningPathResourceSerializer,
            serializers.LearningPathSerializer,
        ),
        (
            {"is_podcast": True},
            "podcast",
            serializers.PodcastResourceSerializer,
            serializers.PodcastSerializer,
        ),
        (
            {"is_podcast_episode": True},
            "podcast_episode",
            serializers.PodcastEpisodeResourceSerializer,
            serializers.PodcastEpisodeSerializer,
        ),
    ],
)
def test_learning_resource_serializer(  # noqa: PLR0913
    rf,
    user,
    has_context,
    params,
    detail_key,
    specific_serializer_cls,
    detail_serializer_cls,
):
    """Test that LearningResourceSerializer uses the correct serializer"""
    request = rf.get("/")
    request.user = user
    context = {"request": request} if has_context else {}

    resource = factories.LearningResourceFactory.create(**params)
    for department in resource.departments.all():
        ChannelDepartmentDetailFactory.create(department=department)

    resource = LearningResource.objects.for_serialization().get(pk=resource.pk)

    result = serializers.LearningResourceSerializer(
        instance=resource, context=context
    ).data
    expected = specific_serializer_cls(instance=resource, context=context).data

    if resource.resource_category in [
        LearningResourceType.course.value,
        LearningResourceType.program.value,
    ]:
        resource_type_group = LearningResourceType(resource.resource_category).name
    else:
        resource_type_group = LEARNING_MATERIAL_RESOURCE_TYPE_GROUP
    assert result == expected

    # learn_url's construction per resource type is covered exhaustively in
    # utils_test; here only assert it is present and absolute, then drop it so
    # the comparison below stays a check on the field set.
    assert result["learn_url"].startswith(frontend_absolute_url("/"))
    result = {key: value for key, value in result.items() if key != "learn_url"}

    assert result == {
        "id": resource.id,
        "title": resource.title,
        "url_slug": path_slug(resource.title),
        "created_on": resource.created_on.isoformat().replace("+00:00", "Z"),
        "description": resource.description,
        "full_description": resource.full_description,
        "languages": resource.languages,
        "last_modified": drf_datetime(resource.last_modified),
        "require_summaries": resource.require_summaries,
        "offered_by": serializers.LearningResourceOfferorSerializer(
            instance=resource.offered_by
        ).data,
        "platform": serializers.LearningResourcePlatformSerializer(
            instance=resource.platform
        ).data,
        "prices": sorted([f"{price:.2f}" for price in resource.prices]),
        "resource_prices": sorted(
            [
                {"amount": f"{price:.2f}", "currency": CURRENCY_USD}
                for price in resource.resource_prices.all()
            ],
            key=lambda price: price.amount,
        ),
        "professional": resource.professional,
        "test_mode": False,
        "position": None,
        "certification": resource.certification,
        "certification_type": {
            "code": resource.certification_type,
            "name": CertificationType[resource.certification_type].value,
        },
        "free": (
            detail_key
            not in (LearningResourceType.course.name, LearningResourceType.program.name)
            or (
                not resource.professional
                and (
                    not resource.resource_prices.all()
                    or all(
                        price.amount == Decimal("0.00")
                        for price in resource.resource_prices.all()
                    )
                )
            )
        ),
        "resource_category": resource.resource_category,
        "resource_type_group": resource_type_group,
        "published": resource.published,
        "readable_id": resource.readable_id,
        "course_feature": sorted([tag.name for tag in resource.resource_tags.all()]),
        "resource_type": resource.resource_type,
        "url": resource.url,
        "image": serializers.LearningResourceImageSerializer(
            instance=resource.image
        ).data,
        "departments": [
            {
                "department_id": dept.department_id,
                "name": dept.name,
                "channel_url": frontend_absolute_url(
                    f"/c/department/{Channel.objects.get(department_detail__department=dept).name}",
                ),
                "school": {
                    "id": dept.school.id,
                    "name": dept.school.name,
                    "url": dept.school.url,
                },
            }
            for dept in resource.departments.all()
        ],
        "topics": [
            serializers.LearningResourceTopicSerializer(topic).data
            for topic in resource.topics.all()
        ],
        "ocw_topics": sorted(resource.ocw_topics),
        "runs": [
            serializers.LearningResourceRunSerializer(instance=run).data
            for run in resource.published_runs
        ],
        detail_key: detail_serializer_cls(instance=getattr(resource, detail_key)).data,
        "views": resource.views.count(),
        "delivery": [
            {"code": lr_delivery, "name": LearningResourceDelivery[lr_delivery].value}
            for lr_delivery in resource.delivery
        ],
        "format": [
            {"code": lr_format, "name": Format[lr_format].value}
            for lr_format in resource.format
        ],
        "pace": [
            {"code": lr_pace, "name": Pace[lr_pace].value} for lr_pace in resource.pace
        ],
        "location": resource.location,
        "next_start_date": resource.next_start_date,
        "availability": resource.availability,
        "completeness": 1.0,
        "continuing_ed_credits": resource.continuing_ed_credits,
        "license_cc": resource.license_cc,
        "duration": resource.duration,
        "time_commitment": resource.time_commitment,
        "min_weekly_hours": resource.min_weekly_hours,
        "max_weekly_hours": resource.max_weekly_hours,
        "min_weeks": resource.min_weeks,
        "max_weeks": resource.max_weeks,
        "best_run_id": resource.best_run.id if resource.best_run else None,
    }


@pytest.mark.parametrize("has_context", [True, False])
def test_learning_resource_serializer_caches_child_serializers(rf, user, has_context):
    """LearningResourceSerializer memoizes one child serializer per resource_type"""
    request = rf.get("/")
    request.user = user
    context = {"request": request} if has_context else {}

    serializer = serializers.LearningResourceSerializer(context=context)

    children = {}
    for resource_type, expected_cls in serializer.serializer_cls_mapping.items():
        child = serializer._child_serializer(resource_type)  # noqa: SLF001
        assert isinstance(child, expected_cls)
        assert child.context == context
        # repeated lookups return the very same instance, not an equal one
        assert serializer._child_serializer(resource_type) is child  # noqa: SLF001
        children[resource_type] = child

    # each resource_type gets its own child
    assert len({id(child) for child in children.values()}) == len(children)

    # the cache is per-parent-instance, so context never leaks across serializers
    other = serializers.LearningResourceSerializer(context={})
    for resource_type, child in children.items():
        assert other._child_serializer(resource_type) is not child  # noqa: SLF001


def test_learning_resource_serializer_many_matches_individual(rf, user):
    """
    Serializing a mixed list with many=True (which reuses a single child
    serializer, and therefore a single child serializer cache) produces the same
    output as serializing each resource on its own.
    """
    request = rf.get("/")
    request.user = user
    context = {"request": request}

    resources = [
        LearningResourceFactory.create(**params)
        for params in (
            {"is_course": True},
            {"is_program": True},
            {"is_learning_path": True},
            {"is_podcast": True},
            {"is_podcast_episode": True},
            {"is_video": True},
            {"is_video_playlist": True},
            # a second course, to exercise a cache hit within one list pass
            {"is_course": True},
        )
    ]
    queryset = LearningResource.objects.for_serialization().filter(
        pk__in=[resource.pk for resource in resources]
    )
    # every mapped resource_type except document is covered here
    assert {resource.resource_type for resource in queryset} == set(
        serializers.LearningResourceSerializer.serializer_cls_mapping
    ) - {LearningResourceType.document.name}

    results = serializers.LearningResourceSerializer(
        queryset, many=True, context=context
    ).data
    expected = [
        serializers.LearningResourceSerializer(instance=resource, context=context).data
        for resource in queryset
    ]

    assert_json_equal(results, expected)


def test_serialize_run_related_models():
    """
    Verify that a serialized run contains attributes for related objects
    """
    run = factories.LearningResourceRunFactory()
    serializer = serializers.LearningResourceRunSerializer(run)
    assert len(serializer.data["prices"]) > 0
    assert str(serializer.data["prices"][0].replace(".", "")).isnumeric()
    assert len(serializer.data["resource_prices"]) > 0
    assert serializer.data["resource_prices"][0]["amount"].replace(".", "").isnumeric()
    assert len(serializer.data["instructors"]) > 0
    for attr in ("first_name", "last_name", "full_name"):
        assert attr in serializer.data["instructors"][0]


def test_serialize_resource_excludes_variant_runs():
    """Variant runs should not be visible in resource API results."""
    resource = LearningResourceFactory.create(
        resource_type=LearningResourceType.course.name
    )
    resource.runs.all().delete()
    public_run = LearningResourceRunFactory.create(
        learning_resource=resource, published=True, is_variant=False
    )
    LearningResourceRunFactory.create(
        learning_resource=resource, published=True, b2b_only=True, is_variant=True
    )

    serialized_resource = serializers.LearningResourceSerializer(resource).data

    assert [run["id"] for run in serialized_resource["runs"]] == [public_run.id]


@pytest.mark.parametrize(
    ("data", "error"),
    [
        (9999, "Invalid topic ids: {9999}"),
        (None, "Invalid topic ids: {None}"),
        ("a", "Topic ids must be integers"),
    ],
)
def test_learningpath_serializer_validation_bad_topic(data, error):
    """
    Test that the LearningPathResourceSerializer invalidates a non-existent topic
    """
    serializer_data = {
        "readable_id": "abc123",
        "title": "My List",
        "description": "My Description",
        "topics": [data],
        "resource_type": LearningResourceType.learning_path.name,
    }
    serializer = serializers.LearningPathResourceSerializer(data=serializer_data)
    assert serializer.is_valid() is False
    assert serializer.errors["topics"][0] == error


def test_learningpath_serializer_validation():
    """
    Test that the LearningPathResourceSerializer validates and saves properly
    """
    topic_ids = [
        topic.id for topic in factories.LearningResourceTopicFactory.create_batch(3)
    ]
    serializer_data = {
        "readable_id": "abc123",
        "title": "My List",
        "description": "My Description",
        "topics": topic_ids,
        "resource_type": LearningResourceType.learning_path.name,
    }
    serializer = serializers.LearningPathResourceSerializer(data=serializer_data)
    assert serializer.is_valid(raise_exception=True)


@pytest.mark.parametrize("child_exists", [True, False])
def test_learningpathitem_serializer_validation(child_exists):
    """
    Test that the StaffListItemSerializer validates content_type and object correctly
    """
    learning_path = factories.LearningPathFactory.create()
    data = {
        "parent": learning_path.learning_resource.id,
        "child": (
            factories.CourseFactory.create().learning_resource.id
            if child_exists
            else 9999
        ),
        "relation_type": LearningResourceRelationTypes.LEARNING_PATH_ITEMS.value,
    }
    serializer = serializers.LearningResourceRelationshipSerializer(data=data)
    assert serializer.is_valid() is child_exists
    if child_exists:
        serializer.save()
        saved_item = learning_path.learning_resource.children.all().first()
        assert (
            saved_item.relation_type
            == LearningResourceRelationTypes.LEARNING_PATH_ITEMS.value
        )


@pytest.mark.parametrize(
    ("existing_relationships", "expected_position"),
    [
        (
            [
                {
                    "relation_type": (
                        LearningResourceRelationTypes.LEARNING_PATH_ITEMS.value
                    ),
                    "position": 0,
                }
            ],
            1,
        ),
        (
            [
                {
                    "relation_type": (
                        LearningResourceRelationTypes.LEARNING_PATH_ITEMS.value
                    ),
                    "position": 2,
                },
                {
                    "relation_type": (
                        LearningResourceRelationTypes.PROGRAM_COURSES.value
                    ),
                    "position": 99,
                },
            ],
            3,
        ),
    ],
    ids=["zero_max_position", "scopes_by_relation_type"],
)
def test_learning_resource_relationship_serializer_create_position(
    existing_relationships, expected_position
):
    """Create should append using relation-type scoped sibling positions."""
    parent = LearningResourceFactory.create()
    new_child = LearningResourceFactory.create()

    for relationship_data in existing_relationships:
        LearningResourceRelationship.objects.create(
            parent=parent,
            child=LearningResourceFactory.create(),
            relation_type=relationship_data["relation_type"],
            position=relationship_data["position"],
        )

    serializer = serializers.LearningResourceRelationshipSerializer(
        data={
            "parent": parent.id,
            "child": new_child.id,
            "relation_type": LearningResourceRelationTypes.LEARNING_PATH_ITEMS.value,
        }
    )

    assert serializer.is_valid(raise_exception=True)
    relationship = serializer.save()

    assert relationship.position == expected_position


@pytest.fixture(name="topic_owner")
def fixture_topic_owner(request):
    """Build an object exposing topics_for_serialization()."""
    if request.param == "learning_resource":
        return factories.CourseFactory.create().learning_resource
    if request.param == "user_list":
        return factories.UserListFactory.create()

    msg = f"Unknown topic owner: {request.param}"
    raise ValueError(msg)


@pytest.mark.parametrize(
    "topic_owner", ["learning_resource", "user_list"], indirect=True
)
def test_topics_for_serialization_fallback_annotates_channel_url(topic_owner):
    """Fallback topic loading should include channel_url annotation."""
    topic = factories.LearningResourceTopicFactory.create()
    topic_owner.topics.set([topic])
    channel_topic_detail = ChannelTopicDetailFactory.create(topic=topic)

    topics = topic_owner.topics_for_serialization()

    assert len(topics) == 1
    assert "channel_url" in topics[0].__dict__
    assert topics[0].channel_url == channel_topic_detail.channel.channel_url


def test_direct_content_files_for_serialization_fallback_selects_related_resource():
    """Fallback content file loading should use the serialization queryset."""
    learning_resource = LearningResourceFactory.create(
        resource_type=LearningResourceType.document.name,
    )
    content_file = ContentFile.objects.create(
        direct_learning_resource=learning_resource,
        title="Direct file",
    )

    content_files = learning_resource.direct_content_files_for_serialization()

    assert len(content_files) == 1
    assert content_files[0].id == content_file.id
    assert "direct_learning_resource" in content_files[0]._state.fields_cache  # noqa: SLF001


@pytest.mark.parametrize(
    "expected_types", [["Assignments", "Tools"], ["Lecture Audio"], [], None]
)
@pytest.mark.parametrize("has_channels", [True, False])
def test_content_file_serializer(settings, expected_types, has_channels):
    """Verify that the ContentFileSerializer has the correct data"""
    settings.APP_BASE_URL = "https://test.edu/"
    content_kwargs = {
        "content": "Test content",
        "content_author": "MIT",
        "content_language": "en",
        "content_title": "test title",
        "edx_module_id": "edx_module_id",
        "youtube_id": "youtube_id",
    }
    platform = PlatformType.ocw.name
    course = factories.CourseFactory.create(platform=platform)
    direct_learning_resource = factories.LearningResourceFactory.create(
        resource_type=LearningResourceType.document.name,
    )
    content_file = factories.ContentFileFactory.create(
        run=course.learning_resource.runs.first(),
        direct_learning_resource=direct_learning_resource,
        **content_kwargs,
    )
    if has_channels:
        for topic in content_file.run.learning_resource.topics.all():
            ChannelTopicDetailFactory.create(topic=topic)

        for department in course.learning_resource.departments.all():
            ChannelDepartmentDetailFactory.create(department=department)
        ChannelUnitDetailFactory.create(unit=course.learning_resource.offered_by)

    content_file = ContentFile.objects.for_serialization().get(pk=content_file.pk)

    serialized = serializers.ContentFileSerializer(content_file).data

    assert_json_equal(
        serialized,
        {
            "id": content_file.id,
            "run_id": content_file.run.id,
            "run_readable_id": content_file.run.run_id,
            "platform": {
                "name": PlatformType[platform].value,
                "code": platform,
            },
            "file_extension": content_file.file_extension,
            "offered_by": {
                "name": content_file.run.learning_resource.offered_by.name,
                "code": content_file.run.learning_resource.offered_by.code,
                "display_facet": True,
                "channel_url": frontend_absolute_url(
                    f"/c/unit/{Channel.objects.get(unit_detail__unit=content_file.run.learning_resource.offered_by).name}"
                )
                if has_channels
                else None,
            },
            "run_title": content_file.run.title,
            "run_slug": content_file.run.slug,
            "departments": [
                {
                    "name": dept.name,
                    "department_id": dept.department_id,
                    "channel_url": frontend_absolute_url(
                        f"/c/department/{Channel.objects.get(department_detail__department=dept).name}"
                    )
                    if has_channels
                    else None,
                    "school": {
                        "id": dept.school.id,
                        "name": dept.school.name,
                        "url": dept.school.url,
                    }
                    if dept.school
                    else None,
                }
                for dept in content_file.run.learning_resource.departments.all()
            ],
            "semester": content_file.run.semester,
            "year": int(content_file.run.year),
            "topics": [
                {
                    "name": topic.name,
                    "id": topic.id,
                    "icon": topic.icon,
                    "parent": topic.parent,
                    "channel_url": frontend_absolute_url(
                        f"/c/topic/{Channel.objects.get(topic_detail__topic=topic).name}"
                        if has_channels
                        else None,
                    )
                    if has_channels
                    else None,
                }
                for topic in content_file.run.learning_resource.topics.all()
            ],
            "key": content_file.key,
            "source_path": content_file.source_path,
            "uid": content_file.uid,
            "title": content_file.title,
            "description": content_file.description,
            "require_summaries": content_file.run.learning_resource.require_summaries,
            "file_type": content_file.file_type,
            "content_type": content_file.content_type,
            "checksum": content_file.checksum,
            "url": content_file.url,
            "content": content_kwargs["content"],
            "content_title": content_kwargs["content_title"],
            "content_author": content_kwargs["content_author"],
            "content_language": content_kwargs["content_language"],
            "image_src": content_file.image_src,
            "resource_id": str(content_file.run.learning_resource.id),
            "resource_readable_id": content_file.run.learning_resource.readable_id,
            "course_number": [
                coursenum["value"]
                for coursenum in content_file.run.learning_resource.course.course_numbers
            ],
            "content_feature_type": sorted(
                [tag.name for tag in content_file.content_tags.all()]
            ),
            "edx_module_id": content_file.edx_module_id,
            "summary": content_file.summary,
            "flashcards": content_file.flashcards,
            "direct_learning_resource_id": direct_learning_resource.id,
            "youtube_id": content_file.youtube_id,
        },
    )


def test_content_file_serializer_direct_learning_resource_only():
    """Serializer should use direct_learning_resource when run/resource are empty."""
    direct_learning_resource = factories.LearningResourceFactory.create(
        resource_type=LearningResourceType.document.name,
    )
    content_file = ContentFile.objects.create(
        direct_learning_resource=direct_learning_resource,
        title="Direct file",
    )

    content_file = ContentFile.objects.for_serialization().get(pk=content_file.pk)
    serialized = serializers.ContentFileSerializer(content_file).data

    assert serialized["resource_id"] == str(direct_learning_resource.id)
    assert serialized["resource_readable_id"] == direct_learning_resource.readable_id
    assert serialized["direct_learning_resource_id"] == direct_learning_resource.id
    assert serialized["platform"]["code"] == direct_learning_resource.platform.code


def test_set_learning_path_request_serializer():
    """Test serializer for setting learning path relationships"""
    lists = factories.LearningPathFactory.create_batch(2)
    resource = factories.LearningResourceFactory.create()

    serializer = serializers.SetLearningPathsRequestSerializer()

    data1 = {
        "learning_path_ids": [
            str(lists[0].learning_resource.id),
            lists[1].learning_resource.id,
        ],
        "learning_resource_id": str(resource.id),
    }
    assert serializer.to_internal_value(data1) == {
        "learning_path_ids": [
            lists[0].learning_resource.id,
            lists[1].learning_resource.id,
        ],
        "learning_resource_id": resource.id,
    }

    invalid = serializers.SetLearningPathsRequestSerializer(
        data={"learning_path_ids": [1, 2], "learning_resource_id": 3}
    )
    assert invalid.is_valid() is False
    assert "learning_path_ids" in invalid.errors
    assert "learning_resource_id" in invalid.errors


def test_set_userlist_request_serializer():
    """Test serializer for setting userlist relationships"""
    lists = factories.UserListFactory.create_batch(2)
    resource = factories.LearningResourceFactory.create()

    serializer = serializers.SetUserListsRequestSerializer()

    data1 = {
        "userlist_ids": [str(lists[0].id), lists[1].id],
        "learning_resource_id": str(resource.id),
    }
    assert serializer.to_internal_value(data1) == {
        "userlist_ids": [lists[0].id, lists[1].id],
        "learning_resource_id": resource.id,
    }


def test_set_userlist_request_serializer_invalid():
    """Test serializer errors for bad userlist relationship data"""
    invalid = serializers.SetUserListsRequestSerializer(
        data={"userlist_ids": [-1, -2], "learning_resource_id": -3}
    )
    assert invalid.is_valid() is False
    assert "userlist_ids" in invalid.errors
    assert "learning_resource_id" in invalid.errors


def _create_identical_runs_resource():
    learning_resource = LearningResourceFactory.create(
        professional=False,
        resource_type="course",
        runs=[],
        certification=True,
        delivery=["in_person"],
    )
    learning_resource.resource_prices.set(
        [LearningResourcePriceFactory.create(amount=Decimal("1.00"), currency="USD")]
    )
    start_date = datetime.datetime.now(tz=datetime.UTC)
    run = LearningResourceRunFactory.create(
        learning_resource=learning_resource,
        published=True,
        start_date=start_date,
        location="online",
        delivery=["in_person"],
        prices=[Decimal("0.00"), Decimal("1.00")],
        resource_prices=[
            LearningResourcePriceFactory.create(amount=Decimal("1.00"), currency="USD")
        ],
    )
    run.prices = [Decimal("1.00")]
    run.save()
    run = LearningResourceRunFactory.create(
        learning_resource=learning_resource,
        published=True,
        prices=[Decimal("0.00"), Decimal("1.00")],
        start_date=start_date,
        location="online",
        delivery=["in_person"],
        resource_prices=[
            LearningResourcePriceFactory.create(amount=Decimal("1.00"), currency="USD")
        ],
    )
    run.save()
    return learning_resource


def test_certificate_display():
    # If certification is none and the resource is free - show "no certificate"
    resource = LearningResourceFactory(
        certification_type=CertificationType.none.name,
        professional=False,
        prices=[Decimal("0.00")],
    )
    serialized_resource = serializers.LearningResourceSerializer(resource).data
    metadata_serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    assert serialized_resource["free"]
    assert metadata_serializer.data["certification"] == CertificationType.none.value

    # If course is "free" and certificate type is not explicitly "none" then dont display anything
    resource = LearningResourceFactory(
        certification_type=CertificationType.completion.name,
        prices=[Decimal("0.00")],
        resource_type="course",
        professional=False,
    )
    resource.resource_prices.set(
        [LearningResourcePriceFactory.create(amount=Decimal("0.00"))]
    )
    serialized_resource = serializers.LearningResourceSerializer(resource).data
    metadata_serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    assert serialized_resource["free"]
    assert metadata_serializer.data.get("certification") is None

    # If resource is not free and certification is not none - show the certification type
    resource = LearningResourceFactory(
        certification=False,
        professional=False,
        resource_type="course",
        certification_type=CertificationType.professional.name,
        prices=[Decimal("100.00")],
        offered_by=LearningResourceOfferorFactory.create(professional=False),
    )
    resource.resource_prices.set(
        [LearningResourcePriceFactory.create(amount=Decimal("100.00"))]
    )
    serialized_resource = serializers.LearningResourceSerializer(resource).data
    metadata_serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )

    assert not serialized_resource["free"]
    assert (
        metadata_serializer.data["certification"]
        == CertificationType.professional.value
    )


def test_price_display():
    # If certification is none and the resource is free - show "free"
    resource = _create_identical_runs_resource()
    resource.resource_prices.set(
        [
            LearningResourcePriceFactory.create(amount=Decimal("0.00")),
            LearningResourcePriceFactory.create(amount=Decimal("100.00")),
        ]
    )
    serialized_resource = serializers.LearningResourceSerializer(resource).data
    metadata_serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    assert serialized_resource["free"]
    assert metadata_serializer.data["price"] == "Free"

    # If course is "free" and certificate type is not explicitly "none" then display Free as well as certificate price
    resource = _create_identical_runs_resource()
    resource.prices = [Decimal("0.00"), Decimal("100.00")]
    resource.resource_prices.set(
        [
            LearningResourcePriceFactory.create(amount=Decimal("0.00")),
            LearningResourcePriceFactory.create(amount=Decimal("100.00")),
        ]
    )
    serialized_resource = serializers.LearningResourceSerializer(resource).data
    metadata_serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    assert serialized_resource["free"]
    assert metadata_serializer.data["price"] == "Free"
    assert (
        metadata_serializer.data["extra_price_info"]
        == f"Earn a certificate: ${serialized_resource['prices'][1]}"
    )

    # If resource is not free and certification is not none - show the price
    resource = _create_identical_runs_resource()
    resource.resource_prices.set(
        [LearningResourcePriceFactory.create(amount=Decimal("100.00"))]
    )
    resource.prices = [Decimal("100.00")]
    resource.save()
    serialized_resource = serializers.LearningResourceSerializer(resource).data
    metadata_serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    assert not serialized_resource["free"]
    assert metadata_serializer.data["price"] == f"${serialized_resource['prices'][0]}"
    assert metadata_serializer.data["extra_price_info"] is None


def test_instructors_display():
    """Test that the instructors_display field is correctly populated"""
    resource = LearningResourceFactory()
    resource.runs.all().delete()
    serialized_resource = serializers.LearningResourceSerializer(resource).data
    metadata_serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )

    assert metadata_serializer.data["instructors"] is None

    instructors = LearningResourceInstructorFactory.create_batch(3)
    run = LearningResourceRunFactory.create(
        learning_resource=resource, no_instructors=True
    )
    assert run.instructors.count() == 0
    load_instructors(
        run, [{"full_name": instructor.full_name} for instructor in instructors]
    )
    # Clear cached properties so they pick up the new run with instructors
    if hasattr(resource, "_published_runs"):
        delattr(resource, "_published_runs")
    if hasattr(resource, "published_runs"):
        del resource.__dict__["published_runs"]
    serialized_resource = serializers.LearningResourceSerializer(resource).data
    metadata_serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    assert sorted(metadata_serializer.data["instructors"]) == sorted(
        [instructor.full_name for instructor in instructors]
    )


@pytest.mark.parametrize(
    ("run_languages", "expected"),
    [
        ([None, []], None),
        ([["el"]], ["el"]),
        ([["el"], ["zh_HANS"]], ["el", "zh_HANS"]),
        ([None, ["el"]], ["el", "en"]),
        ([[], ["el"]], ["el", "en"]),
        ([["en"], ["el"]], ["el", "en"]),
    ],
)
def test_languages_display(run_languages, expected):
    """
    Run languages are combined, and once any run has languages, a run
    without any counts as English
    """
    resource = LearningResourceFactory.create()
    resource.runs.all().delete()
    for languages in run_languages:
        LearningResourceRunFactory.create(
            learning_resource=resource,
            published=True,
            is_variant=False,
            languages=languages,
        )
    resource = LearningResource.objects.get(id=resource.id)
    serialized_resource = serializers.LearningResourceSerializer(resource).data
    metadata_serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )

    assert metadata_serializer.data["languages"] == expected


def test_metadata_display_serializer_all_runs_are_identical():
    learning_resource = _create_identical_runs_resource()
    identical_runs_resource = serializers.LearningResourceSerializer(
        learning_resource
    ).data

    display_data_serializer = serializers.LearningResourceMetadataDisplaySerializer(
        identical_runs_resource
    )

    assert display_data_serializer.all_runs_are_identical(identical_runs_resource)
    """
    Start testing qualities that will cause all_runs_are_identical to return False
    """

    # Test that all_runs_are_identical will return False if there is more than 1 delivery type
    differing_runs_resource = copy.deepcopy(identical_runs_resource)
    differing_runs_resource["runs"][0]["delivery"] = [
        {
            "name": "online",
            "code": "online",
        },
        {
            "name": "offline",
            "code": "offline",
        },
    ]
    assert (
        display_data_serializer.all_runs_are_identical(differing_runs_resource) is False
    )
    # Test that all_runs_are_identical will return False if not all runs have same prices
    differing_runs_resource = copy.deepcopy(identical_runs_resource)
    differing_runs_resource["runs"][0]["resource_prices"] = [
        {"amount": "10.00", "currency": "USD"},
        {"amount": "20.00", "currency": "BTC"},
    ]
    differing_runs_resource["runs"][1]["resource_prices"] = [
        {"amount": "10.00", "currency": "USD"},
        {"amount": "21.00", "currency": "BTC"},
    ]
    assert (
        display_data_serializer.all_runs_are_identical(differing_runs_resource) is False
    )

    # Test that all_runs_are_identical will return True if all runs DO have same prices
    differing_runs_resource = copy.deepcopy(identical_runs_resource)
    differing_runs_resource["runs"][0]["resource_prices"] = [
        {"amount": "10.00", "currency": "USD"},
        {"amount": "20.00", "currency": "BTC"},
    ]
    differing_runs_resource["runs"][1]["resource_prices"] = [
        {"amount": "10.00", "currency": "USD"},
        {"amount": "20.00", "currency": "BTC"},
    ]
    assert (
        display_data_serializer.all_runs_are_identical(differing_runs_resource) is True
    )
    """
    Test that all_runs_are_identical will return False if there is more than 1 unique location
    and the delivery method is in_person or hybrid
    """
    differing_runs_resource = copy.deepcopy(identical_runs_resource)
    differing_runs_resource["runs"][0]["location"] = "test"
    differing_runs_resource["runs"][1]["location"] = "other"
    differing_runs_resource["delivery"] = [
        {
            "code": LearningResourceDelivery.in_person.name,
            "name": LearningResourceDelivery.in_person.value,
        }
    ]
    assert (
        display_data_serializer.all_runs_are_identical(differing_runs_resource) is False
    )

    """
    Test that all_runs_are_identical will return False if there is more than 1 unique location
    and the delivery method is in_person or hybrid
    """
    differing_runs_resource = copy.deepcopy(identical_runs_resource)
    differing_runs_resource["runs"][0]["location"] = "test"
    differing_runs_resource["delivery"] = [
        {"code": LearningResourceDelivery.online.name}
    ]
    assert (
        display_data_serializer.all_runs_are_identical(differing_runs_resource) is False
    )


def test_metadata_display_serializer_show_start_anytime():
    learning_resource = LearningResourceFactory.create(
        professional=False,
        resource_type="course",
        runs=[],
        certification=True,
        delivery=[LearningResourceDelivery.in_person.name],
        availability=Availability.anytime.name,
    )
    serialized_resource = serializers.LearningResourceSerializer(learning_resource).data
    metadata_serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    assert metadata_serializer.show_start_anytime(serialized_resource)
    learning_resource = LearningResourceFactory.create(
        professional=False,
        resource_type="course",
        runs=[],
        certification=True,
        delivery=["in_person"],
        availability=Availability.dated.name,
    )
    serialized_resource = serializers.LearningResourceSerializer(learning_resource).data
    metadata_serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    assert metadata_serializer.show_start_anytime(serialized_resource) is False


def test_runs_by_date_handles_dateless_runs():
    """
    runs_by_date should not crash when runs have no usable start_date (issue #12295);
    such runs sort last, whether the value is None, missing, empty, or unparseable.
    """
    serialized_resource = {
        "runs": [
            {"id": 1, "start_date": None},
            {"id": 2, "start_date": "2024-01-01T00:00:00Z"},
            {"id": 3},  # start_date key missing
            {"id": 4, "start_date": ""},  # empty string
            {"id": 5, "start_date": "not a date"},  # unparseable
        ]
    }
    serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    ordered = serializer.runs_by_date(serialized_resource)
    assert [run["id"] for run in ordered] == [2, 1, 3, 4, 5]


def _serialized_resource_with_bad_run_date(bad_start_date):
    """Serialize a course with one valid run and one with a bad start_date"""
    resource = LearningResourceFactory.create(
        resource_type="course", availability=Availability.dated.name
    )
    serialized_resource = serializers.LearningResourceSerializer(resource).data
    delivery = [
        {
            "code": LearningResourceDelivery.online.name,
            "name": LearningResourceDelivery.online.value,
        }
    ]
    serialized_resource["delivery"] = delivery
    good_run = serialized_resource["runs"][0]
    good_run.update(
        {
            "start_date": "2024-01-01T00:00:00Z",
            "delivery": delivery,
            "location": "",
            "resource_prices": [],
        }
    )
    bad_run = copy.deepcopy(good_run)
    if bad_start_date == "missing":
        bad_run.pop("start_date")
    else:
        bad_run["start_date"] = bad_start_date
    serialized_resource["runs"] = [good_run, bad_run]
    return serialized_resource, bad_run


@pytest.mark.parametrize("bad_start_date", [None, "", "not a date", "missing"])
def test_date_methods_handle_unusable_start_dates(bad_start_date):
    """
    dates_for_runs, total_runs_with_dates, get_starts, and render_document
    should skip runs with unusable start_date values, not crash on them.
    """
    serialized_resource, _ = _serialized_resource_with_bad_run_date(bad_start_date)
    serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    assert serializer.dates_for_runs(serialized_resource) == ["January 01, 2024"]
    assert serializer.total_runs_with_dates(serialized_resource) == 1
    assert serializer.get_starts(serialized_resource) == ["January 01, 2024"]
    assert isinstance(serializer.render_document(), dict)


@pytest.mark.parametrize("bad_start_date", [None, "", "not a date", "missing"])
def test_date_methods_handle_all_runs_dateless(bad_start_date):
    """Date methods should return empty values when no run has a usable date"""
    serialized_resource, bad_run = _serialized_resource_with_bad_run_date(
        bad_start_date
    )
    serialized_resource["runs"] = [bad_run]
    serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    assert serializer.dates_for_runs(serialized_resource) == []
    assert serializer.total_runs_with_dates(serialized_resource) == 0
    assert serializer.get_starts(serialized_resource) is None
    assert isinstance(serializer.render_document(), dict)


@pytest.mark.parametrize("bad_start_date", [None, "", "not a date", "missing"])
def test_get_runs_handles_unusable_start_dates(bad_start_date):
    """get_runs should render an empty date for runs with unusable start_dates"""
    serialized_resource, bad_run = _serialized_resource_with_bad_run_date(
        bad_start_date
    )
    # differing location so all_runs_are_identical is False
    bad_run["location"] = "Elsewhere"
    serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    runs = serializer.get_runs(serialized_resource)
    assert [run["start_date"] for run in runs] == ["January 01, 2024", ""]


def test_total_runs_with_dates(mocker):
    """
    Test total_runs_with_dates method
    """
    mocker.patch(
        "learning_resources.serializers.LearningResourceMetadataDisplaySerializer.dates_for_runs",
        return_value=["2023-01-01", "2023-02-01"],
    )
    serializer = serializers.LearningResourceMetadataDisplaySerializer()
    serialized_resource = mocker.Mock()
    assert serializer.total_runs_with_dates(serialized_resource) == 2


def test_total_runs_with_dates_no_runs(mocker):
    """
    Test total_runs_with_dates method with no runs
    """
    mocker.patch(
        "learning_resources.serializers.LearningResourceMetadataDisplaySerializer.dates_for_runs",
        return_value=[],
    )
    serializer = serializers.LearningResourceMetadataDisplaySerializer()
    serialized_resource = mocker.Mock()
    assert serializer.total_runs_with_dates(serialized_resource) == 0


def test_total_runs_with_dates_single_run(mocker):
    """
    Test total_runs_with_dates method with a single run
    """
    mocker.patch(
        "learning_resources.serializers.LearningResourceMetadataDisplaySerializer.dates_for_runs",
        return_value=["2023-01-01"],
    )
    serializer = serializers.LearningResourceMetadataDisplaySerializer()
    serialized_resource = mocker.Mock()
    assert serializer.total_runs_with_dates(serialized_resource) == 1


def test_metadata_display_serializer_should_show_format():
    learning_resource = _create_identical_runs_resource()
    serialized_resource = serializers.LearningResourceSerializer(learning_resource).data
    metadata_serializer = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    assert metadata_serializer.should_show_format(serialized_resource)
    serialized = copy.deepcopy(serialized_resource)
    serialized["delivery"] = []
    assert metadata_serializer.should_show_format(serialized) is False

    serialized = copy.deepcopy(serialized_resource)
    serialized["resource_type"] = "podcast"
    assert metadata_serializer.should_show_format(serialized) is False


def test_get_program_courses_direct_courses_unchanged():
    """Programs with direct PROGRAM_COURSES children return them without parent_program"""
    course_lr = CourseFactory.create(
        learning_resource__title="Direct Course"
    ).learning_resource
    program_lr = ProgramFactory.create(courses=[course_lr]).learning_resource

    serialized_resource = serializers.LearningResourceSerializer(program_lr).data
    metadata = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    result = metadata.data["program_courses"]

    assert len(result) == 1
    assert result[0]["title"] == "Direct Course"
    assert result[0]["resource_type"] == "course"
    assert "parent_program" not in result[0]


def test_get_program_courses_with_child_programs():
    """Programs with PROGRAM_PROGRAMS children recurse to include their courses"""
    grandchild_course = CourseFactory.create(
        learning_resource__title="Grandchild Course"
    ).learning_resource
    child_program_lr = ProgramFactory.create(
        courses=[grandchild_course], learning_resource__title="Child Program"
    ).learning_resource
    parent_lr = ProgramFactory.create(courses=[]).learning_resource
    LearningResourceRelationship.objects.create(
        parent=parent_lr,
        child=child_program_lr,
        relation_type=LearningResourceRelationTypes.PROGRAM_PROGRAMS,
    )

    serialized_resource = serializers.LearningResourceSerializer(parent_lr).data
    metadata = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    result = metadata.data["program_courses"]

    # Should include the child program and the grandchild course
    assert len(result) == 2
    child_prog = next(r for r in result if r["title"] == "Child Program")
    grandchild = next(r for r in result if r["title"] == "Grandchild Course")

    assert "parent_program" not in child_prog
    assert grandchild["parent_program"] == "Child Program"


def test_get_program_courses_mixed_children():
    """Programs with both direct courses and child programs include all"""
    # Direct course
    direct_course = CourseFactory.create(
        learning_resource__title="Direct Course"
    ).learning_resource

    # Child program with its own course
    nested_course = CourseFactory.create(
        learning_resource__title="Nested Course"
    ).learning_resource
    child_program_lr = ProgramFactory.create(
        courses=[nested_course], learning_resource__title="Sub Program"
    ).learning_resource

    parent_lr = ProgramFactory.create(courses=[direct_course]).learning_resource
    LearningResourceRelationship.objects.create(
        parent=parent_lr,
        child=child_program_lr,
        relation_type=LearningResourceRelationTypes.PROGRAM_PROGRAMS,
    )

    serialized_resource = serializers.LearningResourceSerializer(parent_lr).data
    metadata = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    result = metadata.data["program_courses"]

    titles = [r["title"] for r in result]
    assert "Direct Course" in titles
    assert "Sub Program" in titles
    assert "Nested Course" in titles


def test_get_program_courses_programs_as_courses_not_recursed():
    """Child programs with PROGRAM_COURSES relation type are not recursed into"""
    # This course is a child of the PAC — should NOT appear
    hidden_course = CourseFactory.create(
        learning_resource__title="Hidden Course"
    ).learning_resource
    pac_lr = ProgramFactory.create(
        courses=[hidden_course], learning_resource__title="Program As Course"
    ).learning_resource

    # Program-as-course uses PROGRAM_COURSES relation
    parent_lr = ProgramFactory.create(courses=[pac_lr]).learning_resource

    serialized_resource = serializers.LearningResourceSerializer(parent_lr).data
    metadata = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    result = metadata.data["program_courses"]

    assert len(result) == 1
    assert result[0]["title"] == "Program As Course"


def test_get_program_courses_depth_limit():
    """Recursion stops at max depth of 2"""
    # Create a 3-level deep hierarchy: Level 0 -> Level 1 -> Level 2 -> Deep Course
    deep_course = CourseFactory.create(
        learning_resource__title="Deep Course"
    ).learning_resource
    resources = []
    for i in range(3):
        lr = ProgramFactory.create(
            courses=[], learning_resource__title=f"Level {i}"
        ).learning_resource
        resources.append(lr)

    # Level 2 has the deep course
    LearningResourceRelationship.objects.create(
        parent=resources[2],
        child=deep_course,
        relation_type=LearningResourceRelationTypes.PROGRAM_COURSES,
    )

    for i in range(2):
        LearningResourceRelationship.objects.create(
            parent=resources[i],
            child=resources[i + 1],
            relation_type=LearningResourceRelationTypes.PROGRAM_PROGRAMS,
        )

    serialized_resource = serializers.LearningResourceSerializer(resources[0]).data
    metadata = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    result = metadata.data["program_courses"]
    titles = [r["title"] for r in result]

    # Depth limit of 2: Level 0 -> Level 1 (depth 1) -> Level 2 (depth 2)
    # Level 2's children (Deep Course) should not be reached
    assert "Level 1" in titles
    assert "Level 2" in titles
    assert "Deep Course" not in titles


def test_get_program_courses_ignores_non_program_relations():
    """Only PROGRAM_COURSES and PROGRAM_PROGRAMS relations appear in program_courses"""
    course_lr = CourseFactory.create(
        learning_resource__title="Program Course"
    ).learning_resource
    program_lr = ProgramFactory.create(courses=[course_lr]).learning_resource

    # Add a non-program relation type
    unrelated_lr = CourseFactory.create(
        learning_resource__title="Learning Path Item"
    ).learning_resource
    LearningResourceRelationship.objects.create(
        parent=program_lr,
        child=unrelated_lr,
        relation_type=LearningResourceRelationTypes.LEARNING_PATH_ITEMS,
    )

    serialized_resource = serializers.LearningResourceSerializer(program_lr).data
    metadata = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    result = metadata.data["program_courses"]

    assert len(result) == 1
    assert result[0]["title"] == "Program Course"


def test_get_program_courses_follows_relationship_position():
    """program_courses lists a program's courses by relationship position, not id"""
    first, second = (
        CourseFactory.create(learning_resource__title=title).learning_resource
        for title in ("First", "Second")
    )
    program_lr = ProgramFactory.create(courses=[]).learning_resource
    for position, course in [(1, second), (0, first)]:
        LearningResourceRelationship.objects.create(
            parent=program_lr,
            child=course,
            position=position,
            relation_type=LearningResourceRelationTypes.PROGRAM_COURSES,
        )

    metadata = serializers.LearningResourceMetadataDisplaySerializer(
        serializers.LearningResourceSerializer(program_lr).data
    )

    assert [r["title"] for r in metadata.data["program_courses"]] == [
        "First",
        "Second",
    ]


def test_program_relationships_by_parent(django_assert_num_queries):
    """Every program's course and program relationships load in one query, by position"""
    first, second = (
        CourseFactory.create(learning_resource__title=title).learning_resource
        for title in ("First", "Second")
    )
    program_lr = ProgramFactory.create(courses=[]).learning_resource
    for position, course in [(1, second), (0, first)]:
        LearningResourceRelationship.objects.create(
            parent=program_lr,
            child=course,
            position=position,
            relation_type=LearningResourceRelationTypes.PROGRAM_COURSES,
        )
    LearningResourceRelationship.objects.create(
        parent=program_lr,
        child=CourseFactory.create().learning_resource,
        relation_type=LearningResourceRelationTypes.LEARNING_PATH_ITEMS,
    )
    empty_program_lr = ProgramFactory.create(courses=[]).learning_resource
    serialized = serializers.LearningResourceSerializer(
        [program_lr, empty_program_lr, CourseFactory.create().learning_resource],
        many=True,
    ).data

    with django_assert_num_queries(1):
        relationships = serializers.program_relationships_by_parent(serialized)

    assert relationships == {
        program_lr.id: [
            {
                "child": first.id,
                "relation_type": LearningResourceRelationTypes.PROGRAM_COURSES,
                "position": 0,
            },
            {
                "child": second.id,
                "relation_type": LearningResourceRelationTypes.PROGRAM_COURSES,
                "position": 1,
            },
        ],
        empty_program_lr.id: [],
    }


def test_get_program_courses_reads_relationships_from_context():
    """Relationships passed in the context save get_program_courses its own query"""
    course_lr = CourseFactory.create(
        learning_resource__title="Program Course"
    ).learning_resource
    program_lr = ProgramFactory.create(courses=[course_lr]).learning_resource
    serialized = serializers.LearningResourceSerializer(program_lr).data

    def render(context):
        with CaptureQueriesContext(connection) as queries:
            program_courses = serializers.LearningResourceMetadataDisplaySerializer(
                serialized, context=context
            ).data["program_courses"]
        return program_courses, len(queries)

    courses_without, queries_without = render({})
    courses_with, queries_with = render(
        {
            PROGRAM_RELATIONSHIPS_CONTEXT_KEY: serializers.program_relationships_by_parent(
                [serialized]
            )
        }
    )

    assert [course["title"] for course in courses_with] == ["Program Course"]
    assert courses_with == courses_without
    assert queries_with == queries_without - 1


def test_get_program_courses_recursive_ignores_non_program_relations():
    """Non-program relations in sub-programs are also filtered out"""
    # Valid course child of the sub-program
    real_course = CourseFactory.create(
        learning_resource__title="Real Course"
    ).learning_resource
    child_program_lr = ProgramFactory.create(
        courses=[real_course], learning_resource__title="Child Program"
    ).learning_resource

    # Non-program relation on the sub-program — should be excluded
    unrelated = CourseFactory.create(
        learning_resource__title="Unrelated Item"
    ).learning_resource
    LearningResourceRelationship.objects.create(
        parent=child_program_lr,
        child=unrelated,
        relation_type=LearningResourceRelationTypes.LEARNING_PATH_ITEMS,
    )

    parent_lr = ProgramFactory.create(courses=[]).learning_resource
    LearningResourceRelationship.objects.create(
        parent=parent_lr,
        child=child_program_lr,
        relation_type=LearningResourceRelationTypes.PROGRAM_PROGRAMS,
    )

    serialized_resource = serializers.LearningResourceSerializer(parent_lr).data
    metadata = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    result = metadata.data["program_courses"]
    titles = [r["title"] for r in result]

    assert "Child Program" in titles
    assert "Real Course" in titles
    assert "Unrelated Item" not in titles


def test_get_program_courses_excludes_unpublished_non_test_mode_children():
    """Unpublished non-test-mode child resources are excluded from program_courses."""
    visible_course = CourseFactory.create(
        learning_resource__title="Visible Course"
    ).learning_resource
    hidden_course = CourseFactory.create(
        is_unpublished=True, learning_resource__title="Hidden Course"
    ).learning_resource

    program_lr = ProgramFactory.create(courses=[visible_course]).learning_resource
    LearningResourceRelationship.objects.create(
        parent=program_lr,
        child=hidden_course,
        relation_type=LearningResourceRelationTypes.PROGRAM_COURSES,
    )

    serialized_resource = serializers.LearningResourceSerializer(program_lr).data
    metadata = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    result = metadata.data["program_courses"]
    titles = [r["title"] for r in result]

    assert "Visible Course" in titles
    assert "Hidden Course" not in titles


def test_get_program_courses_excludes_unpublished_test_mode_children_by_default():
    """Public-facing serializer should exclude unpublished test-mode children."""
    test_mode_course = CourseFactory.create(
        learning_resource__title="Test Mode Course",
        learning_resource__published=False,
        learning_resource__test_mode=True,
    ).learning_resource

    program_lr = ProgramFactory.create(courses=[]).learning_resource
    LearningResourceRelationship.objects.create(
        parent=program_lr,
        child=test_mode_course,
        relation_type=LearningResourceRelationTypes.PROGRAM_COURSES,
    )

    serialized_resource = serializers.LearningResourceSerializer(program_lr).data
    metadata = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource
    )
    result = metadata.data["program_courses"] or []
    titles = [r["title"] for r in result]

    assert "Test Mode Course" not in titles


def test_get_program_courses_includes_unpublished_test_mode_children_with_flag():
    """Embedding context can opt in to include unpublished test-mode children."""
    test_mode_course = CourseFactory.create(
        learning_resource__title="Test Mode Course",
        learning_resource__published=False,
        learning_resource__test_mode=True,
    ).learning_resource

    program_lr = ProgramFactory.create(courses=[]).learning_resource
    LearningResourceRelationship.objects.create(
        parent=program_lr,
        child=test_mode_course,
        relation_type=LearningResourceRelationTypes.PROGRAM_COURSES,
    )

    serialized_resource = serializers.LearningResourceSerializer(program_lr).data
    metadata = serializers.LearningResourceMetadataDisplaySerializer(
        serialized_resource,
        context={"include_test_mode_children": True},
    )
    result = metadata.data["program_courses"]
    titles = [r["title"] for r in result]

    assert "Test Mode Course" in titles


def test_credential_metadata_is_not_serialized():
    """
    Stored credential metadata stays off the public catalogue.

    It is served only by the credential metadata endpoint. Nothing
    excludes it by name: LearningResourceBaseSerializer.Meta uses `exclude`,
    and DRF skips reverse one-to-ones under it. That is implicit enough to be
    worth pinning, since a switch to `fields` or a ModelSerializer elsewhere
    would start leaking it silently.
    """
    resource = LearningResourceFactory.create(is_course=True)
    factories.CredentialMetadataFactory.create(learning_resource=resource)

    data = serializers.LearningResourceSerializer(instance=resource).data

    assert "credential_metadata" not in data
