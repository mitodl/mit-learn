"""Allow blank profile claim labels, for summaries"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("learning_resources", "0146_contentfile_is_assessment"),
    ]

    operations = [
        migrations.AlterField(
            model_name="profileclaim",
            name="label",
            field=models.CharField(blank=True, max_length=512),
        ),
    ]
