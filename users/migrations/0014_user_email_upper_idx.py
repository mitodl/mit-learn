from django.contrib.postgres.operations import AddIndexConcurrently
from django.db import migrations, models
from django.db.models.functions import Upper


class Migration(migrations.Migration):
    """
    Index UPPER(email), which is what email__iexact compares on Postgres.

    Built concurrently so the users table isn't locked against writes while
    the index builds.
    """

    atomic = False

    dependencies = [
        ("users", "0013_drop_social_auth_tables"),
    ]

    operations = [
        AddIndexConcurrently(
            model_name="user",
            index=models.Index(Upper("email"), name="users_user_email_upper_idx"),
        ),
    ]
