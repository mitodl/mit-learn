"""
Add the Explore page's Featured, Watch and Listen slots, each empty until an
editor picks its path. The Featured row moves off the "explore" slot, which keeps the
home page's Explore card, so the slot's description stops promising the top of
the Explore page.
"""

from django.db import migrations

# Frozen here, as in 0147.
SLOTS = {
    "explore-featured": 'The "Featured" row at the top of the Explore page.',
    "explore-watch": 'The "Watch" section of the Explore page.',
    "explore-listen": 'The "Listen" section of the Explore page.',
}

EXPLORE_DESCRIPTION_BEFORE = (
    "The home page's Explore card and the top of the Explore page."
)
EXPLORE_DESCRIPTION_AFTER = "The home page's Explore card."


def create_slots(apps, schema_editor):
    """Create the empty slots, and narrow the explore slot's description"""
    FeaturedList = apps.get_model("learning_resources", "FeaturedList")
    for slug, description in SLOTS.items():
        FeaturedList.objects.get_or_create(
            slug=slug, defaults={"description": description}
        )
    # Only 0147's text: an editor's own description stays.
    FeaturedList.objects.filter(
        slug="explore", description=EXPLORE_DESCRIPTION_BEFORE
    ).update(description=EXPLORE_DESCRIPTION_AFTER)


def remove_slots(apps, schema_editor):
    """Remove the slots no editor has filled, and restore the description"""
    FeaturedList = apps.get_model("learning_resources", "FeaturedList")
    FeaturedList.objects.filter(slug__in=SLOTS, learning_path__isnull=True).delete()
    FeaturedList.objects.filter(
        slug="explore", description=EXPLORE_DESCRIPTION_AFTER
    ).update(description=EXPLORE_DESCRIPTION_BEFORE)


class Migration(migrations.Migration):
    """Add the explore-featured, explore-watch and explore-listen slots"""

    dependencies = [
        ("learning_resources", "0150_profile_claim_names"),
    ]

    operations = [
        migrations.RunPython(create_slots, reverse_code=remove_slots),
    ]
