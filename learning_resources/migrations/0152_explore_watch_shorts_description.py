"""
Tell editors that the Explore page's Watch slot also feeds its shorts player:
the path's regular videos fill the cards and its video shorts fill the player.
"""

from django.db import migrations

SLUG = "explore-watch"
DESCRIPTION_BEFORE = 'The "Watch" section of the Explore page.'
DESCRIPTION_AFTER = (
    'The "Watch" section of the Explore page: its regular videos fill the '
    "cards and its video shorts fill the shorts player, each in path order."
)


def update_description(apps, schema_editor):
    """Describe the shorts player, unless an editor has rewritten the text"""
    FeaturedList = apps.get_model("learning_resources", "FeaturedList")
    FeaturedList.objects.filter(slug=SLUG, description=DESCRIPTION_BEFORE).update(
        description=DESCRIPTION_AFTER
    )


def restore_description(apps, schema_editor):
    """Restore 0151's text, unless an editor has rewritten it"""
    FeaturedList = apps.get_model("learning_resources", "FeaturedList")
    FeaturedList.objects.filter(slug=SLUG, description=DESCRIPTION_AFTER).update(
        description=DESCRIPTION_BEFORE
    )


class Migration(migrations.Migration):
    """Mention the shorts player in the explore-watch slot's description"""

    dependencies = [
        ("learning_resources", "0151_explore_featured_lists"),
    ]

    operations = [
        migrations.RunPython(update_description, restore_description),
    ]
