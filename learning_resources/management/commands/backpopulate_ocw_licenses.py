"""Management command to fill in the license of OCW video content files"""

import boto3
from botocore.exceptions import ClientError
from django.conf import settings
from django.core.management import BaseCommand

from learning_resources.constants import OCW_DEFAULT_LICENSE
from learning_resources.etl.constants import ETLSource
from learning_resources.etl.ownership import CONTENT_FILE, may_write
from learning_resources.models import ContentFile
from learning_resources.utils import get_s3_object_and_read, safe_load_json


class Command(BaseCommand):
    """Fill in the license of OCW video content files from their data.json"""

    help = (
        "Fill in the license of OCW video content files that have none, reading "
        "only each file's data.json. Videos take it on the next YouTube ETL run."
    )

    def handle(self, *args, **options):  # noqa: ARG002
        """Fill in the license of OCW video content files from their data.json"""
        if not may_write(ETLSource.ocw.name, CONTENT_FILE):
            self.stdout.write("The legacy OCW ETL does not own content files")
            return
        bucket = boto3.resource(
            "s3",
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        ).Bucket(settings.OCW_LIVE_BUCKET)
        # the files the YouTube ETL matches videos to
        content_files = ContentFile.objects.visible().filter(
            run__learning_resource__etl_source=ETLSource.ocw.name,
            youtube_id__isnull=False,
            license="",
        )
        count = skipped = 0
        for content_file in content_files.iterator():
            key = f"{content_file.key}data.json"
            try:
                body = get_s3_object_and_read(bucket.Object(key))
            except ClientError as error:
                self.stderr.write(f"Skipped {key}: {error}")
                skipped += 1
                continue
            data = safe_load_json(body, key)
            content_file.license = data.get("license") or OCW_DEFAULT_LICENSE
            content_file.save(update_fields=["license"])
            count += 1
        self.stdout.write(
            f"Filled in the license of {count} OCW video content files, "
            f"skipped {skipped} without a readable data.json"
        )
