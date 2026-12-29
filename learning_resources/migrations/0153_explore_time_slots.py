"""
Add the four slots of the Explore page's "How much time do you have?"
section, one per column, each empty until an editor picks its path. A column
shows its path's first two items; an empty slot hides its column.
"""

from django.db import migrations

# Frozen here, as in 0147.
SLOTS = {
    "explore-time-2-minutes": (
        'The "2 minutes" column of the Explore page\'s "How much time do you '
        'have?" section.'
    ),
    "explore-time-20-minutes": (
        'The "20 minutes" column of the Explore page\'s "How much time do you '
        'have?" section.'
    ),
    "explore-time-hour": (
        'The "An hour" column of the Explore page\'s "How much time do you '
        'have?" section.'
    ),
    "explore-time-weekend": (
        'The "A weekend" column of the Explore page\'s "How much time do you '
        'have?" section.'
    ),
}


def create_slots(apps, schema_editor):
    """Create the empty slots"""
    FeaturedList = apps.get_model("learning_resources", "FeaturedList")
    for slug, description in SLOTS.items():
        FeaturedList.objects.get_or_create(
            slug=slug, defaults={"description": description}
        )


def remove_slots(apps, schema_editor):
    """Remove the slots no editor has filled"""
    FeaturedList = apps.get_model("learning_resources", "FeaturedList")
    FeaturedList.objects.filter(slug__in=SLOTS, learning_path__isnull=True).delete()


class Migration(migrations.Migration):
    """Add the explore-time-* slots"""

    dependencies = [
        ("learning_resources", "0152_explore_watch_shorts_description"),
    ]

    operations = [
        migrations.RunPython(create_slots, reverse_code=remove_slots),
    ]
