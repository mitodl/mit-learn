"""Tests for the Explore page slot migrations (0151, 0152 and 0153)"""

import importlib

import pytest
from django.apps import apps

from learning_resources import factories, models

pytestmark = pytest.mark.django_db

migration = importlib.import_module(
    "learning_resources.migrations.0151_explore_featured_lists"
)

NEW_SLUGS = set(migration.SLOTS)


def test_create_slots_keeps_an_existing_slot():
    """A slot that already exists keeps its path and description"""
    path = factories.LearningPathFactory.create().learning_resource
    models.FeaturedList.objects.filter(slug="explore-watch").update(
        learning_path=path, description="Picked by an editor."
    )

    migration.create_slots(apps, None)

    slot = models.FeaturedList.objects.get(slug="explore-watch")
    assert slot.learning_path == path
    assert slot.description == "Picked by an editor."


def test_create_slots_recreates_missing_slots():
    """Missing slots come back empty, with the migration's descriptions"""
    models.FeaturedList.objects.filter(slug__in=NEW_SLUGS).delete()

    migration.create_slots(apps, None)

    slots = models.FeaturedList.objects.filter(slug__in=NEW_SLUGS)
    assert {slot.slug: slot.description for slot in slots} == migration.SLOTS
    assert all(slot.learning_path is None for slot in slots)


def test_create_slots_keeps_an_edited_explore_description():
    """Only 0147's text is narrowed; an editor's own description stays"""
    models.FeaturedList.objects.filter(slug="explore").update(
        description="Written by an editor."
    )

    migration.create_slots(apps, None)

    explore = models.FeaturedList.objects.get(slug="explore")
    assert explore.description == "Written by an editor."


def test_remove_slots_keeps_filled_slots():
    """The reverse deletes only the slots no editor has filled"""
    path = factories.LearningPathFactory.create().learning_resource
    models.FeaturedList.objects.filter(slug="explore-listen").update(learning_path=path)

    migration.remove_slots(apps, None)

    remaining = set(
        models.FeaturedList.objects.filter(slug__in=NEW_SLUGS).values_list(
            "slug", flat=True
        )
    )
    assert remaining == {"explore-listen"}
    # Slots from 0147 are not the reverse's to remove.
    assert models.FeaturedList.objects.filter(slug="explore-read").exists()


def test_remove_slots_restores_the_explore_description():
    """The reverse puts back 0147's description"""
    migration.remove_slots(apps, None)

    explore = models.FeaturedList.objects.get(slug="explore")
    assert explore.description == migration.EXPLORE_DESCRIPTION_BEFORE


def test_remove_slots_keeps_an_edited_explore_description():
    """The reverse leaves an editor's own description alone"""
    models.FeaturedList.objects.filter(slug="explore").update(
        description="Written by an editor."
    )

    migration.remove_slots(apps, None)

    explore = models.FeaturedList.objects.get(slug="explore")
    assert explore.description == "Written by an editor."


def test_reverse_then_forward_restores_the_slots():
    """Unapplying and reapplying leaves the slots as the migration made them"""
    migration.remove_slots(apps, None)
    migration.create_slots(apps, None)

    slots = models.FeaturedList.objects.filter(slug__in=NEW_SLUGS)
    assert {slot.slug: slot.description for slot in slots} == migration.SLOTS
    explore = models.FeaturedList.objects.get(slug="explore")
    assert explore.description == migration.EXPLORE_DESCRIPTION_AFTER


watch_migration = importlib.import_module(
    "learning_resources.migrations.0152_explore_watch_shorts_description"
)


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (watch_migration.DESCRIPTION_BEFORE, watch_migration.DESCRIPTION_AFTER),
        ("Written by an editor.", "Written by an editor."),
    ],
)
def test_update_watch_description(before, after):
    """Only 0151's text for explore-watch gains the shorts player"""
    models.FeaturedList.objects.filter(slug="explore-watch").update(description=before)

    watch_migration.update_description(apps, None)

    slot = models.FeaturedList.objects.get(slug="explore-watch")
    assert slot.description == after


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (watch_migration.DESCRIPTION_AFTER, watch_migration.DESCRIPTION_BEFORE),
        ("Written by an editor.", "Written by an editor."),
    ],
)
def test_restore_watch_description(before, after):
    """The reverse restores 0151's text, unless an editor rewrote it"""
    models.FeaturedList.objects.filter(slug="explore-watch").update(description=before)

    watch_migration.restore_description(apps, None)

    slot = models.FeaturedList.objects.get(slug="explore-watch")
    assert slot.description == after


time_migration = importlib.import_module(
    "learning_resources.migrations.0153_explore_time_slots"
)
TIME_SLUGS = set(time_migration.SLOTS)


def test_create_time_slots_keeps_an_existing_slot():
    """A time slot that already exists keeps its path and description"""
    path = factories.LearningPathFactory.create().learning_resource
    models.FeaturedList.objects.filter(slug="explore-time-hour").update(
        learning_path=path, description="Picked by an editor."
    )

    time_migration.create_slots(apps, None)

    slot = models.FeaturedList.objects.get(slug="explore-time-hour")
    assert slot.learning_path == path
    assert slot.description == "Picked by an editor."


def test_create_time_slots_recreates_missing_slots():
    """Missing time slots come back empty, with the migration's descriptions"""
    models.FeaturedList.objects.filter(slug__in=TIME_SLUGS).delete()

    time_migration.create_slots(apps, None)

    slots = models.FeaturedList.objects.filter(slug__in=TIME_SLUGS)
    assert {slot.slug: slot.description for slot in slots} == time_migration.SLOTS
    assert all(slot.learning_path is None for slot in slots)


def test_remove_time_slots_keeps_filled_slots():
    """The reverse deletes only the time slots no editor has filled"""
    path = factories.LearningPathFactory.create().learning_resource
    models.FeaturedList.objects.filter(slug="explore-time-weekend").update(
        learning_path=path
    )

    time_migration.remove_slots(apps, None)

    remaining = set(
        models.FeaturedList.objects.filter(slug__in=TIME_SLUGS).values_list(
            "slug", flat=True
        )
    )
    assert remaining == {"explore-time-weekend"}
    assert models.FeaturedList.objects.filter(slug="explore-watch").exists()
