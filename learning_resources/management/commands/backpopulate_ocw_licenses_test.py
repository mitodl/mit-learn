"""Tests for the backpopulate_ocw_licenses management command"""

import json
from io import StringIO

import boto3
import pytest
from django.core.management import call_command
from moto import mock_aws

from learning_resources.constants import CC_LICENSES_URL, OCW_DEFAULT_LICENSE
from learning_resources.etl.constants import ETLSource
from learning_resources.etl.ownership import CONTENT_FILE
from learning_resources.factories import (
    ContentFileFactory,
    ETLSourceOwnershipFactory,
    LearningResourceRunFactory,
)
from learning_resources.models import ETLSourceOwnership

pytestmark = pytest.mark.django_db

BY_NC = f"{CC_LICENSES_URL}by-nc/4.0/"


@pytest.fixture
def ocw_files(settings):
    """
    Two OCW videos and a document without a license. The first video and the
    document list a license in their data.json, the second video lists none.
    """
    settings.AWS_ACCESS_KEY_ID = "abc"
    settings.AWS_SECRET_ACCESS_KEY = "abc"  # noqa: S105
    settings.OCW_LIVE_BUCKET = "ocw-live"
    with mock_aws():
        bucket = boto3.resource(
            "s3",
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        ).create_bucket(Bucket=settings.OCW_LIVE_BUCKET)
        run = LearningResourceRunFactory.create(
            learning_resource__etl_source=ETLSource.ocw.name
        )
        files = {
            name: ContentFileFactory.create(
                run=run,
                key=f"courses/18-s997/resources/{name}/",
                youtube_id=youtube_id,
                license="",
            )
            for name, youtube_id in (
                ("lecture-1", "vid-1"),
                ("lecture-2", "vid-2"),
                ("notes", None),
            )
        }
        for name, data in (
            ("lecture-1", {"license": BY_NC}),
            ("lecture-2", {}),
            ("notes", {"license": BY_NC}),
        ):
            bucket.put_object(Key=f"{files[name].key}data.json", Body=json.dumps(data))
        yield files


def test_backpopulate_ocw_licenses(ocw_files):
    """Each OCW video takes its data.json license, or OCW's default without one"""
    call_command("backpopulate_ocw_licenses")

    for content_file in ocw_files.values():
        content_file.refresh_from_db()
    assert ocw_files["lecture-1"].license == BY_NC
    assert ocw_files["lecture-2"].license == OCW_DEFAULT_LICENSE
    assert ocw_files["notes"].license == ""


def test_backpopulate_ocw_licenses_missing_data_json(ocw_files):
    """A video whose data.json is gone is skipped and named, the rest filled in"""
    removed = ContentFileFactory.create(
        run=ocw_files["lecture-1"].run,
        key="courses/18-s997/resources/removed/",
        youtube_id="vid-removed",
        license="",
    )
    stderr = StringIO()

    call_command("backpopulate_ocw_licenses", stderr=stderr)

    removed.refresh_from_db()
    ocw_files["lecture-1"].refresh_from_db()
    assert removed.license == ""
    assert ocw_files["lecture-1"].license == BY_NC
    assert f"{removed.key}data.json" in stderr.getvalue()


def test_backpopulate_ocw_licenses_warehouse_owned(ocw_files):
    """Nothing changes while the warehouse owns OCW content files"""
    ETLSourceOwnershipFactory.create(
        etl_source=ETLSource.ocw.name,
        resource_type=CONTENT_FILE,
        owner=ETLSourceOwnership.Pipeline.WAREHOUSE,
    )

    call_command("backpopulate_ocw_licenses")

    for content_file in ocw_files.values():
        content_file.refresh_from_db()
        assert content_file.license == ""
