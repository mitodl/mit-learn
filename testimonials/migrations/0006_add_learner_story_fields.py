import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("learning_resources", "0148_ocw_license"),
        ("testimonials", "0005_alter_attestation_channels"),
    ]

    operations = [
        migrations.AddField(
            model_name="attestation",
            name="location",
            field=models.CharField(
                blank=True,
                default="",
                db_default="",
                help_text="Where the attestant is from, shown after their name",
                max_length=255,
            ),
        ),
        migrations.AddField(
            model_name="attestation",
            name="summary",
            field=models.TextField(
                blank=True,
                default="",
                db_default="",
                help_text="A short summary of the attestant's story",
            ),
        ),
        migrations.AddField(
            model_name="attestation",
            name="story_url",
            field=models.URLField(
                blank=True,
                default="",
                db_default="",
                help_text="The attestant's full story. Leave blank to hide the link.",
                max_length=2048,
            ),
        ),
        migrations.AddField(
            model_name="attestation",
            name="resource",
            field=models.ForeignKey(
                blank=True,
                help_text="A resource from the story. Leave blank to hide the link.",
                limit_choices_to=models.Q(
                    ("resource_type", "learning_path"), _negated=True
                ),
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to="learning_resources.learningresource",
            ),
        ),
    ]
