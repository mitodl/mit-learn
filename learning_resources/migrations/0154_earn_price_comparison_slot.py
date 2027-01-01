"""
Add the Earn page's "Why the price is different" slot, empty until an editor
picks its path. The page has no other curated section, so the "earn" slot's
description stops promising the top of the Earn page.
"""

from django.db import migrations

# Frozen here, as in 0147.
SLOTS = {
    "earn-price-comparison": (
        "The two courses compared in the Earn page's \"Why the price is "
        'different" section: an academic course first, then a professional one.'
    ),
}

EARN_DESCRIPTION_BEFORE = "The home page's Earn card and the top of the Earn page."
EARN_DESCRIPTION_AFTER = "The home page's Earn card."


def create_slots(apps, schema_editor):
    """Create the empty slot, and narrow the earn slot's description"""
    FeaturedList = apps.get_model("learning_resources", "FeaturedList")
    for slug, description in SLOTS.items():
        FeaturedList.objects.get_or_create(
            slug=slug, defaults={"description": description}
        )
    # Only 0147's text: an editor's own description stays.
    FeaturedList.objects.filter(
        slug="earn", description=EARN_DESCRIPTION_BEFORE
    ).update(description=EARN_DESCRIPTION_AFTER)


def remove_slots(apps, schema_editor):
    """Remove the slot if no editor has filled it, and restore the description"""
    FeaturedList = apps.get_model("learning_resources", "FeaturedList")
    FeaturedList.objects.filter(slug__in=SLOTS, learning_path__isnull=True).delete()
    FeaturedList.objects.filter(slug="earn", description=EARN_DESCRIPTION_AFTER).update(
        description=EARN_DESCRIPTION_BEFORE
    )


class Migration(migrations.Migration):
    """Add the earn-price-comparison slot"""

    dependencies = [
        ("learning_resources", "0153_explore_time_slots"),
    ]

    operations = [
        migrations.RunPython(create_slots, reverse_code=remove_slots),
    ]
