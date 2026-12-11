from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models
from django.db.models.functions import Upper


class Migration(migrations.Migration):
    """
    Index UPPER(user_email), which is what user_email__iexact compares on
    Postgres.

    Built concurrently so the certificate sync isn't blocked while the index
    builds.
    """

    atomic = False

    dependencies = [
        ("profiles", "0040_programcertificate_is_revoked"),
    ]

    operations = [
        AddIndexConcurrently(
            model_name="programcertificate",
            index=models.Index(Upper("user_email"), name="programcert_email_upper_idx"),
        ),
    ]
