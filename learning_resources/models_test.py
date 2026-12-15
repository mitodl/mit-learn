"""Tests for learning_resources.models"""

import importlib
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from django.apps import apps as django_apps
from django.db import IntegrityError, transaction

from channels.factories import ChannelFactory
from learning_resources.constants import (
    LearningResourceRelationTypes,
    LearningResourceType,
)
from learning_resources.etl.olx import get_edx_module_id
from learning_resources.factories import (
    ContentFileFactory,
    CourseFactory,
    LearningPathFactory,
    LearningResourceFactory,
    LearningResourceRunFactory,
    LearningResourceTopicFactory,
    LearningResourceViewEventFactory,
    ProgramFactory,
)
from learning_resources.models import (
    ContentFile,
    CredentialMetadata,
    LearningResource,
)
from main.utils import now_in_utc

pytestmark = [pytest.mark.django_db]


def test_program_creation():
    """Test that a program has associated LearningResource, run, topics, etc"""
    program = ProgramFactory.create()
    resource = program.learning_resource
    assert resource.title is not None
    assert resource.image.url is not None
    assert resource.resource_type == LearningResourceType.program.name
    assert resource.program == program
    assert program.courses.count() >= 1
    run = program.runs.first()
    assert run.start_date is not None
    assert run.image.url is not None
    assert len(run.resource_prices.all()) > 0
    assert run.instructors.count() > 0
    assert resource.topics.count() > 0
    assert resource.offered_by is not None
    assert resource.runs.count() == program.runs.count()
    assert len(resource.resource_prices.all()) == 0


def test_course_creation():
    """Test that a course has associated LearningResource, runs, topics, etc"""
    course = CourseFactory.create()
    resource = course.learning_resource
    assert resource.resource_type == LearningResourceType.course.name
    assert resource.title is not None
    assert resource.image.url is not None
    assert 0 <= len(resource.resource_prices.all()) <= 3
    assert resource.course == course
    run = resource.runs.first()
    assert run.start_date is not None
    assert run.image.url is not None
    assert len(run.resource_prices.all()) > 0
    assert run.instructors.count() > 0
    assert resource.topics.count() > 0
    assert resource.offered_by is not None
    assert resource.runs.count() == course.runs.count()
    assert len(resource.resource_prices.all()) == 0


def test_best_run_and_published_runs_ignore_variant_runs():
    """Variant runs should not drive displayed run data."""
    resource = LearningResourceFactory.create(
        resource_type=LearningResourceType.course.name
    )
    resource.runs.all().delete()
    now = datetime.now(tz=UTC)
    b2b_run = LearningResourceRunFactory.create(
        learning_resource=resource,
        published=True,
        b2b_only=True,
        is_variant=True,
        start_date=now + timedelta(days=1),
        end_date=now + timedelta(days=90),
        enrollment_start=now - timedelta(days=1),
        enrollment_end=now + timedelta(days=30),
    )
    public_run = LearningResourceRunFactory.create(
        learning_resource=resource,
        published=True,
        is_variant=False,
        start_date=now + timedelta(days=10),
        end_date=now + timedelta(days=100),
        enrollment_start=now - timedelta(days=1),
        enrollment_end=now + timedelta(days=30),
    )

    serialized_resource = LearningResource.objects.for_serialization().get(
        id=resource.id
    )

    assert serialized_resource.best_run == public_run
    assert serialized_resource.published_runs == [public_run]
    assert b2b_run not in serialized_resource.published_runs


def _enrollable_run(resource, *, languages, starts_in_days):
    """Create a published run, open for enrollment, in the given languages"""
    now = now_in_utc()
    return LearningResourceRunFactory.create(
        learning_resource=resource,
        published=True,
        is_variant=False,
        languages=languages,
        start_date=now + timedelta(days=starts_in_days),
        end_date=now + timedelta(days=starts_in_days + 90),
        enrollment_start=now - timedelta(days=1),
        enrollment_end=now + timedelta(days=30),
    )


def _upcoming_run(resource, *, languages, starts_in_days):
    """
    Create a published run, not open for enrollment yet, in the given
    languages. starts_in_days must be more than 7.
    """
    start = now_in_utc() + timedelta(days=starts_in_days)
    return LearningResourceRunFactory.create(
        learning_resource=resource,
        published=True,
        is_variant=False,
        languages=languages,
        start_date=start,
        end_date=start + timedelta(days=90),
        enrollment_start=start - timedelta(days=7),
        enrollment_end=start + timedelta(days=7),
    )


def _archived_run(resource, *, languages, started_days_ago):
    """
    Create a published run, over and closed for enrollment, in the given
    languages. started_days_ago must be more than 90.
    """
    start = now_in_utc() - timedelta(days=started_days_ago)
    return LearningResourceRunFactory.create(
        learning_resource=resource,
        published=True,
        is_variant=False,
        languages=languages,
        start_date=start,
        end_date=start + timedelta(days=90),
        enrollment_start=start - timedelta(days=30),
        enrollment_end=start + timedelta(days=7),
    )


def _course_without_runs():
    """Create a course with no runs"""
    resource = LearningResourceFactory.create(
        resource_type=LearningResourceType.course.name
    )
    resource.runs.all().delete()
    return resource


def _load(resource, *, prefetched):
    """Load the resource again, with or without its runs prefetched"""
    return (
        LearningResource.objects.for_serialization()
        if prefetched
        else LearningResource.objects
    ).get(id=resource.id)


@pytest.mark.parametrize("prefetched", [True, False])
@pytest.mark.parametrize("english_languages", [None, [], ["en"], ["en", "es"]])
def test_best_run_prefers_english_runs(prefetched, english_languages):
    """
    Among runs open for enrollment, a run in another language loses to an
    English run that would otherwise lose
    """
    resource = _course_without_runs()
    _enrollable_run(resource, languages=["el"], starts_in_days=1)
    english_run = _enrollable_run(
        resource, languages=english_languages, starts_in_days=10
    )

    assert _load(resource, prefetched=prefetched).best_run == english_run


@pytest.mark.parametrize("prefetched", [True, False])
@pytest.mark.parametrize("tier", ["upcoming", "archived"])
def test_best_run_prefers_english_runs_among_upcoming_and_archived_runs(
    prefetched, tier
):
    """
    Among upcoming runs, and among archived runs, a run in another language
    loses to an English run that would otherwise lose
    """
    resource = _course_without_runs()
    if tier == "upcoming":
        # The sooner upcoming run would win on dates alone
        _upcoming_run(resource, languages=["el"], starts_in_days=30)
        english_run = _upcoming_run(resource, languages=None, starts_in_days=60)
    else:
        # The most recent archived run would win on dates alone
        _archived_run(resource, languages=["el"], started_days_ago=200)
        english_run = _archived_run(resource, languages=None, started_days_ago=400)

    assert _load(resource, prefetched=prefetched).best_run == english_run


@pytest.mark.parametrize("prefetched", [True, False])
@pytest.mark.parametrize(
    ("translated_tier", "english_tier"),
    [
        ("enrollable", "upcoming"),
        ("enrollable", "archived"),
        ("upcoming", "archived"),
    ],
)
def test_best_run_prefers_a_translated_run_in_an_earlier_tier(
    prefetched, translated_tier, english_tier
):
    """
    The English preference applies within a tier, not across tiers: a run in
    another language that is open for enrollment beats an upcoming or
    archived English run, and an upcoming one beats an archived English run
    """
    resource = _course_without_runs()
    make_run = {
        "enrollable": lambda languages: _enrollable_run(
            resource, languages=languages, starts_in_days=1
        ),
        "upcoming": lambda languages: _upcoming_run(
            resource, languages=languages, starts_in_days=30
        ),
        "archived": lambda languages: _archived_run(
            resource, languages=languages, started_days_ago=200
        ),
    }
    translated_run = make_run[translated_tier](["el"])
    make_run[english_tier](None)

    assert _load(resource, prefetched=prefetched).best_run == translated_run


@pytest.mark.parametrize("prefetched", [True, False])
def test_best_run_picks_another_language_when_there_is_no_other_run(prefetched):
    """With only runs in other languages, the best run is picked from them"""
    resource = _course_without_runs()
    first_run = _enrollable_run(resource, languages=["el"], starts_in_days=1)
    _enrollable_run(resource, languages=["zh_HANS"], starts_in_days=10)

    assert _load(resource, prefetched=prefetched).best_run == first_run


def test_learning_resources_views_count():
    """Test that views count is correct"""
    course = CourseFactory.create()
    resource = course.learning_resource
    LearningResourceViewEventFactory.create_batch(3, learning_resource=resource)
    assert resource.views_count == 3
    assert (
        LearningResource.objects.for_serialization().get(id=resource.id).views_count
        == 3
    )
    assert (
        LearningResource.objects.for_search_serialization()
        .get(id=resource.id)
        .views_count
        == 3
    )


def test_learning_resources_in_featured_lists_count():
    """Test that in_featured_lists count is correct"""
    course = CourseFactory.create()
    resource = course.learning_resource
    assert resource.in_featured_lists == 0

    channel = ChannelFactory.create()
    featured_learning_path = LearningPathFactory.create().learning_resource
    featured_learning_path.resources.set(
        [resource],
        through_defaults={
            "relation_type": LearningResourceRelationTypes.LEARNING_PATH_ITEMS
        },
    )

    channel = ChannelFactory.create()
    channel.featured_list = featured_learning_path
    channel.save()

    other_learning_path = LearningPathFactory.create().learning_resource
    other_learning_path.resources.set(
        [resource],
        through_defaults={
            "relation_type": LearningResourceRelationTypes.LEARNING_PATH_ITEMS
        },
    )

    assert featured_learning_path.resources.count() == 1
    assert featured_learning_path.channel.first() == channel
    assert LearningResource.objects.get(id=resource.id).in_featured_lists == 1
    assert (
        LearningResource.objects.for_serialization()
        .get(id=resource.id)
        .in_featured_lists
        == 1
    )
    assert (
        LearningResource.objects.for_search_serialization()
        .get(id=resource.id)
        .in_featured_lists
        == 1
    )


def test_topics_for_serialization_ordered_by_name():
    """Topics should serialize in alphabetical order regardless of creation order"""
    names = ["Physics", "Biology", "Chemistry"]
    resource = LearningResourceFactory.create()
    resource.topics.set([LearningResourceTopicFactory.create(name=n) for n in names])

    prefetched = LearningResource.objects.for_serialization().get(id=resource.id)
    assert [topic.name for topic in prefetched.topics_for_serialization()] == sorted(
        names
    )
    # the plain related manager has to agree with the prefetch: serializers use both
    assert [topic.name for topic in resource.topics.all()] == sorted(names)


def test_content_file_run_key_unique():
    """A second ContentFile with the same (run, key) is rejected"""
    run = LearningResourceRunFactory.create()
    ContentFile.objects.create(run=run, key="file.pdf")

    with pytest.raises(IntegrityError), transaction.atomic():
        ContentFile.objects.create(run=run, key="file.pdf")


def test_content_file_null_key_unique():
    """NULLS NOT DISTINCT: a second keyless ContentFile on the same run is rejected"""
    run = LearningResourceRunFactory.create()
    ContentFile.objects.create(run=run, key=None)

    with pytest.raises(IntegrityError), transaction.atomic():
        ContentFile.objects.create(run=run, key=None)


def test_content_file_visible_and_hidden_are_complements():
    """visible() and hidden() partition every row, with no overlap"""
    now = now_in_utc()
    run = LearningResourceRunFactory.create()
    rows = {
        name: ContentFileFactory.create(run=run, published=published, release_date=date)
        for name, published, date in [
            ("undated", True, None),
            ("past", True, now - timedelta(days=1)),
            ("exactly_now", True, now),
            ("future", True, now + timedelta(days=1)),
            ("past_unpublished", False, now - timedelta(days=1)),
        ]
    }
    names = {row.id: name for name, row in rows.items()}

    def named(queryset):
        return {names[pk] for pk in queryset.values_list("id", flat=True)}

    assert named(ContentFile.objects.visible(now=now)) == {
        "undated",
        "past",
        "exactly_now",
    }
    assert named(ContentFile.objects.hidden(now=now)) == {"future", "past_unpublished"}


def test_content_file_visible_on_related_manager():
    """visible()/hidden() work through the run's related manager, defaulting now"""
    run = LearningResourceRunFactory.create()
    other_run = LearningResourceRunFactory.create()
    visible_file = ContentFileFactory.create(run=run, published=True)
    ContentFileFactory.create(
        run=run, published=True, release_date=now_in_utc() + timedelta(days=1)
    )
    ContentFileFactory.create(run=other_run, published=True)

    assert list(run.content_files.visible()) == [visible_file]
    assert run.content_files.hidden().count() == 1


def test_credential_metadata_round_trip():
    """A stored description and criteria list read back unchanged"""
    resource = LearningResourceFactory.create(is_course=True)
    CredentialMetadata.objects.create(
        learning_resource=resource,
        description="A course about modelling fluid flow.",
        criteria=["Applied conservation laws", "Modelled fluid flow"],
    )

    stored = LearningResource.objects.get(id=resource.id).credential_metadata
    assert stored.description == "A course about modelling fluid flow."
    assert stored.criteria == ["Applied conservation laws", "Modelled fluid flow"]


def test_credential_metadata_long_criteria():
    """A criteria bullet longer than any varchar is stored whole"""
    resource = LearningResourceFactory.create(is_course=True)
    bullet = "Demonstrated " + ("a very specific skill " * 500)

    stored = CredentialMetadata.objects.create(
        learning_resource=resource, criteria=[bullet]
    )
    stored.refresh_from_db()

    assert stored.criteria == [bullet]


def test_credential_metadata_deleted_with_its_resource():
    """Metadata does not outlive the resource it describes"""
    resource = LearningResourceFactory.create(is_course=True)
    CredentialMetadata.objects.create(
        learning_resource=resource, description="A course"
    )

    resource.delete()

    assert not CredentialMetadata.objects.exists()


# Visible means published and released. A query filtering content files on
# published alone shows unreleased rows, and nothing catches that at runtime,
# so this test scans the source for such queries. Each allowed one below isn't
# a visibility check or reads rows OLX never dates. Keys are prefixes of the
# query with whitespace removed.
CONTENT_FILE_PUBLISHED_READERS = {
    # OCW learning materials: OCW files have no release date
    "learning_resources/tasks.py: content_files.filter(published=True).values_list",
    # the same, and every file the run keeps: load_learning_materials replaces the
    # course's materials from these ids, so a hidden file must not lose its own
    "learning_resources/etl/warehouse_content_files.py: content_files.filter(published=True).values_list",
    # marketing pages attached directly to a resource: never dated
    "learning_resources/tasks.py: ContentFile.objects.filter(file_type=MARKETING",
    "learning_resources/credentials.py: ContentFile.objects.filter(learning_resource=",
    "learning_resources/utils.py: ContentFile.objects.filter(learning_resource_id__in=all_course_ids",
    # units link a run's files before they release; readers filter visibility
    "learning_resources/etl/loaders.py: ContentFile.objects.filter(run=run, published=True).values_list",
    # "did this archive ever produce rows", not visibility
    "learning_resources/etl/edx_shared.py: content_files.filter(published=True).exists()",
    "learning_resources/etl/canvas.py: content_files.filter(published=True).exists()",
    # writers that flip published, and the soft-delete purge of published=False rows
    "learning_resources/utils.py: resource_content_files.filter(published=True).update(",
    "learning_resources/utils.py: ContentFile.objects.filter(learning_resource_id__in=resource_ids",
    "learning_resources_search/indexing_api.py: content_files.filter(published=True).update(",
    "learning_resources/tasks.py: ContentFile.objects.filter(published=False",
    "learning_resources/etl/loaders.py: ContentFile.objects.filter(run=course_run, published=True",
    "learning_resources/tasks.py: ContentFile.objects.filter(id__in=chunk",
}

CONTENT_FILE_QUERY_RE = re.compile(
    r"(?:ContentFile\.objects|\w*content_files)"
    r"(?:\.\w+\((?:[^()]|\([^()]*\))*\))*?"
    r"\.(?:filter|exclude)\((?:[^()]|\([^()]*\))*\bpublished\b"
    r"(?:[^()]|\([^()]*\))*\)(?:\.\w+\((?:[^()]|\([^()]*\))*\))*"
)


def _query_key(rel: str, snippet: str) -> str:
    """Return rel and the matched query with all whitespace removed"""
    flat = re.sub(r"\s+", "", snippet)
    return f"{rel}:{flat}"


def test_content_file_readers_use_visible_not_published():
    """Every content file query on `published` is an allowed non-visibility site"""
    root = Path(__file__).resolve().parents[1]
    offenders = []
    allowed = {re.sub(r"\s+", "", key) for key in CONTENT_FILE_PUBLISHED_READERS}
    for path in sorted(
        p
        for app in ("learning_resources", "learning_resources_search", "vector_search")
        for p in (root / app).rglob("*.py")
        if not p.name.endswith("_test.py") and "migrations" not in p.parts
    ):
        text = path.read_text()
        rel = str(path.relative_to(root))
        for match in CONTENT_FILE_QUERY_RE.finditer(text):
            key = _query_key(rel, match.group(0))
            if not any(key.startswith(prefix) for prefix in allowed):
                line = text.count("\n", 0, match.start()) + 1
                offenders.append(f"{rel}:{line}: {match.group(0).strip()}")
    assert offenders == [], (
        "Content file readers must use ContentFile.objects.visible()/hidden(); "
        "add deliberate non-visibility sites to CONTENT_FILE_PUBLISHED_READERS:\n"
        + "\n".join(offenders)
    )


@pytest.mark.parametrize(
    ("source_path", "is_assessment"),
    [
        # edX problem block
        ("problem/p1.xml", True),
        # Canvas quiz: the ETL keys it without ".xml", or with it under static/
        ("course/1234/assessment_qti.xml", True),
        ("course/static/assessment_qti.xml", True),
        # other edX blocks and a video transcript
        ("html/h1.xml", False),
        ("vertical/v1.xml", False),
        ("course/static/video-en.srt", False),
    ],
)
def test_is_assessment_set_on_save(source_path, is_assessment):
    """
    save() flags edX problems and Canvas quizzes, keyed the way the ETL keys
    them, and the migration's backfill flags the same files
    """
    run = LearningResourceRunFactory.create()
    key = get_edx_module_id(source_path, run)
    content_file = ContentFileFactory.create(
        run=run, key=key, edx_module_id=key, source_path=source_path
    )

    assert content_file.is_assessment is is_assessment
    assert (content_file in ContentFile.objects.assessments()) is is_assessment

    ContentFile.objects.filter(id=content_file.id).update(is_assessment=False)
    migration = importlib.import_module(
        "learning_resources.migrations.0146_contentfile_is_assessment"
    )
    migration.backfill_is_assessment(django_apps, None)
    content_file.refresh_from_db()
    assert content_file.is_assessment is is_assessment


def test_is_assessment_kept_by_update_or_create():
    """
    update_or_create saves an existing row with update_fields set to its
    defaults; the recomputed flag is saved too
    """
    run = LearningResourceRunFactory.create()
    content_file = ContentFileFactory.create(
        run=run, key="html-1", edx_module_id="html-1", source_path="html/h1.xml"
    )
    assert content_file.is_assessment is False
    problem_id = get_edx_module_id("problem/p1.xml", run)

    updated, created = ContentFile.objects.update_or_create(
        run=run, key="html-1", defaults={"edx_module_id": problem_id}
    )

    assert created is False
    assert updated.id == content_file.id
    content_file.refresh_from_db()
    assert content_file.is_assessment is True
