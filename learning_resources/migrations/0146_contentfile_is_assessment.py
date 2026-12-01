from django.db import migrations, models
from django.db.models import Q

# The markers of learning_resources.models.is_assessment_content_file, frozen
# here so later changes to it don't change what this migration did
ASSESSMENT_MARKERS_Q = (
    Q(edx_module_id__icontains="+type@problem+")
    | Q(source_path__iendswith="assessment_qti.xml")
    | Q(key__iendswith="+block@assessment_qti")
    | Q(key__iendswith="assessment_qti.xml")
)


def backfill_is_assessment(apps, schema_editor):
    """Flag the existing assessment content files"""
    ContentFile = apps.get_model("learning_resources", "ContentFile")
    ContentFile.objects.filter(ASSESSMENT_MARKERS_Q).update(is_assessment=True)


class Migration(migrations.Migration):
    dependencies = [
        ("learning_resources", "0145_run_profile"),
    ]

    operations = [
        migrations.AddField(
            model_name="contentfile",
            name="is_assessment",
            field=models.BooleanField(
                default=False,
                help_text=(
                    "edX problem or Canvas quiz, kept out of search and summaries"
                ),
            ),
        ),
        migrations.RunPython(backfill_is_assessment, migrations.RunPython.noop),
    ]
