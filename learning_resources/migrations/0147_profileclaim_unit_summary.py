"""Add the unit summary kind of profile claim, and allow blank claim labels"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("learning_resources", "0146_contentfile_is_assessment"),
    ]

    operations = [
        migrations.AlterField(
            model_name="profileclaim",
            name="kind",
            field=models.CharField(
                choices=[
                    ("concept", "Concept"),
                    ("skill", "Skill"),
                    ("assumed", "Assumed knowledge"),
                    ("assessment", "Assessment expectation"),
                    ("unit_summary", "Unit summary"),
                    ("context", "Context"),
                    ("summary", "Summary"),
                    ("audience", "Audience"),
                    ("topic", "Main topic"),
                    ("outcome", "Learning outcome"),
                    ("preparation", "Inferred preparation"),
                    ("limitation", "Coverage limitation"),
                ],
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name="profileclaim",
            name="label",
            field=models.CharField(blank=True, max_length=512),
        ),
    ]
