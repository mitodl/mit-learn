import django.db.models.deletion
from django.db import migrations, models

# The slots the frontend asks for, each empty until an editor picks its path.
# Frozen here: a slot added later gets its own migration.
SLOTS = {
    "explore": "The home page's Explore card and the top of the Explore page.",
    "learn": "The home page's Learn card and the top of the Learn page.",
    "earn": "The home page's Earn card and the top of the Earn page.",
    "explore-read": 'The "Read" section of the Explore page.',
    "learn-recommended-path": 'The "Recommended Path" on the Learn page.',
}


def create_slots(apps, schema_editor):
    """Create the empty slots"""
    FeaturedList = apps.get_model("learning_resources", "FeaturedList")
    for slug, description in SLOTS.items():
        FeaturedList.objects.get_or_create(
            slug=slug, defaults={"description": description}
        )


class Migration(migrations.Migration):
    dependencies = [
        ("learning_resources", "0146_contentfile_is_assessment"),
    ]

    operations = [
        migrations.CreateModel(
            name="FeaturedList",
            fields=[
                (
                    "id",
                    models.AutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("created_on", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_on", models.DateTimeField(auto_now=True)),
                ("slug", models.SlugField(unique=True)),
                (
                    "description",
                    models.TextField(
                        blank=True,
                        default="",
                        help_text="For editors: where this list shows up.",
                    ),
                ),
                (
                    "learning_path",
                    models.ForeignKey(
                        blank=True,
                        limit_choices_to={"resource_type": "learning_path"},
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="featured_lists",
                        to="learning_resources.learningresource",
                    ),
                ),
            ],
            options={
                "ordering": ["slug"],
            },
        ),
        migrations.RunPython(create_slots, reverse_code=migrations.RunPython.noop),
    ]
