"""ETL utils test"""

import datetime
import pathlib
import tarfile
from decimal import Decimal
from tempfile import TemporaryDirectory

import pypdf
import pytest
import requests

from learning_resources.constants import (
    CONTENT_TYPE_FILE,
    CURRENCY_USD,
    LearningResourceDelivery,
    LearningResourceType,
    OfferedBy,
    RunStatus,
)
from learning_resources.etl import utils
from learning_resources.etl.constants import CommitmentConfig, DurationConfig, ETLSource
from learning_resources.etl.olx import OlxArchive, get_edx_module_id
from learning_resources.etl.olx_test import (
    START_FUTURE,
    START_LATER,
    START_PAST,
    _colon_olx,
    _dated_olx,
    _reference_olx,
    _start,
    _video_olx,
    _write_html,
    _write_olx,
)
from learning_resources.etl.utils import (
    get_s3_prefix_for_source,
    parse_certification,
    parse_string_to_int,
    strip_enrollment_modes,
)
from learning_resources.factories import (
    ContentFileFactory,
    LearningResourceFactory,
    LearningResourceImageFactory,
    LearningResourceOfferorFactory,
    LearningResourceRunFactory,
    LearningResourceTopicFactory,
    PracticeProblemFactory,
    TutorProblemFileFactory,
)

pytestmark = pytest.mark.django_db


def get_olx_test_docs():
    """Get a list of edx docs from a sample archive file"""
    script_dir = pathlib.Path(__file__).parent.absolute().parent.parent
    with TemporaryDirectory() as temp:
        with tarfile.open(
            pathlib.Path(script_dir, "test_json", "exported_courses_12345.tar.gz")
        ) as tar:
            tar.extractall(temp, filter="data")
        with tarfile.open(pathlib.Path(temp, "content-devops-0001.tar.gz")) as tar:
            tar.extractall(temp, filter="data")

        olx_path = pathlib.Path(temp, "content-devops-0001")
        return list(utils.documents_from_olx(OlxArchive(olx_path)))


@pytest.mark.parametrize("has_bucket", [True, False])
@pytest.mark.parametrize("metadata", [None, {"foo": "bar"}])
def test_sync_s3_text(mock_ocw_learning_bucket, has_bucket, metadata):
    """
    Verify data is saved to S3 if a bucket and metadata are provided
    """
    key = "fake_key"
    utils.sync_s3_text(
        mock_ocw_learning_bucket.bucket if has_bucket else None, key, metadata
    )
    s3_objects = list(
        mock_ocw_learning_bucket.bucket.objects.filter(Prefix=f"extracts/{key}")
    )
    assert len(s3_objects) == (1 if has_bucket and metadata is not None else 0)


@pytest.mark.parametrize("token", ["abc123", "", None])
@pytest.mark.parametrize("ocr_strategy", ["no_ocr", "ocr_and_text_extraction", None])
@pytest.mark.parametrize("data", [b"data", b"", None])
@pytest.mark.parametrize("headers", [None, {"a": "header"}])
def test_extract_text_metadata(  # noqa: PLR0913
    mocker, settings, data, token, ocr_strategy, headers
):
    """
    Verify that tika is called and returns a response
    """
    settings.TIKA_TIMEOUT = 120
    settings.TIKA_ACCESS_TOKEN = token
    settings.TIKA_OCR_STRATEGY = ocr_strategy
    mock_response = {"metadata": {"Author:": "MIT"}, "content": "Extracted text"}
    mock_tika = mocker.patch(
        "learning_resources.etl.utils.tika_parser.from_buffer",
        return_value=mock_response,
    )
    response = utils.extract_text_metadata(data, other_headers=headers)

    expected_headers = {"X-Tika-PDFOcrStrategy": ocr_strategy} if ocr_strategy else {}
    expected_options = {"timeout": 120, "verify": True}

    if token:
        expected_headers["X-Access-Token"] = token
    if headers:
        expected_headers = {**expected_headers, **headers}
    expected_options["headers"] = expected_headers

    if data:
        assert response == mock_response
        mock_tika.assert_called_once_with(data, requestOptions=expected_options)
    else:
        assert response is None
        mock_tika.assert_not_called()


@pytest.mark.parametrize("content", ["text", None])
def test_extract_text_from_url(mocker, content):
    """extract_text_from_url should make appropriate requests and calls to extract_text_metadata"""
    mime_type = "application/pdf"
    url = "http://test.edu/file.pdf"
    mock_request = mocker.patch(
        "learning_resources.etl.utils.requests.get",
        return_value=mocker.Mock(content=content, is_redirect=False),
    )
    mock_extract = mocker.patch("learning_resources.etl.utils.extract_text_metadata")
    utils.extract_text_from_url(url, mime_type=mime_type)

    mock_request.assert_called_once_with(url, timeout=30, allow_redirects=False)
    if content:
        mock_extract.assert_called_once_with(
            content, other_headers={"Content-Type": mime_type}
        )


def test_extract_text_from_url_refuses_redirect(mocked_responses):
    """extract_text_from_url should not follow a redirect off the requested host"""
    url = "https://abc.cloudfront.net/a.vtt"
    mocked_responses.get(
        url, status=302, headers={"Location": "http://169.254.169.254/latest/"}
    )

    with pytest.raises(requests.HTTPError):
        utils.extract_text_from_url(url)


@pytest.mark.parametrize(
    ("text", "readable_id"),
    [
        (
            "The cat sat on the mat",
            "the-cat-sat-on-the-mat65e998f1508038ccb0e8afbb2fe10b7b",
        ),
        (
            "the dog chased a hog",
            "the-dog-chased-a-hog0adcc86118883d4b8bf121c4a0e036d6",
        ),
    ],
)
def test_generate_readable_id(text, readable_id):
    """Test that the same readable_id is always created for a given string"""
    assert utils.generate_readable_id(text) == readable_id


def test_strip_extra_whitespace():
    """Test that extra whitespace is removed from text"""
    text = " This\n\n is      a\t\ttest. "
    assert utils.strip_extra_whitespace(text) == "This is a test."


def test_parse_dates():
    """Test that parse_dates returns correct dates"""
    for datestring in ("May 13-30, 2020", "May 13 - 30,2020"):
        assert utils.parse_dates(datestring) == (
            datetime.datetime(2020, 5, 13, 12, tzinfo=datetime.UTC),
            datetime.datetime(2020, 5, 30, 12, tzinfo=datetime.UTC),
        )
    for datestring in ("Jun 24-Aug 11, 2020", "Jun  24 -  Aug 11,    2020"):
        assert utils.parse_dates(datestring) == (
            datetime.datetime(2020, 6, 24, 12, tzinfo=datetime.UTC),
            datetime.datetime(2020, 8, 11, 12, tzinfo=datetime.UTC),
        )
    for datestring in ("Nov 25, 2020-Jan 26, 2021", "Nov 25,2020  -Jan   26,2021"):
        assert utils.parse_dates(datestring) == (
            datetime.datetime(2020, 11, 25, 12, tzinfo=datetime.UTC),
            datetime.datetime(2021, 1, 26, 12, tzinfo=datetime.UTC),
        )
    assert utils.parse_dates("This is not a date") is None


@pytest.mark.parametrize("has_metadata", [True, False])
@pytest.mark.parametrize("matching_edx_module_id", [True, False])
@pytest.mark.parametrize("overwrite", [True, False])
@pytest.mark.parametrize("folder", ["folder", "static"])
@pytest.mark.parametrize("tika_content", ["tika'ed text", ""])
def test_transform_content_files(  # noqa: PLR0913
    mocker,
    folder,
    has_metadata,
    matching_edx_module_id,
    overwrite,
    tika_content,
    settings,
):
    """transform_content_files"""
    settings.SKIP_TIKA = False
    run = LearningResourceRunFactory.create(published=True)
    document = "some text in the document"
    file_extension = ".pdf" if folder == "static" else ".html"
    content_type = "course"
    archive_checksum = "7s35721d1647f962d59b8120a52210a7"
    metadata = {"title": "the title of the course"} if has_metadata else None
    tika_output = {"content": tika_content, "metadata": metadata}

    if folder == "static":
        edx_module_id = (
            f"asset-v1:{run.run_id.replace('course-v1:', '')}+type@asset+block@uuid.pdf"
        )
    else:
        edx_module_id = (
            f"block-v1:{run.run_id.replace('course-v1:', '')}+type@folder+block@uuid"
        )

    if matching_edx_module_id:
        ContentFileFactory.create(
            content="existing content",
            content_title=metadata["title"] if metadata else "",
            content_type=content_type,
            published=True,
            run=run,
            archive_checksum=archive_checksum,
            key=edx_module_id,
        )

    documents_mock = mocker.patch(
        "learning_resources.etl.utils.documents_from_olx",
        return_value=[
            (
                document,
                {
                    "content_type": content_type,
                    "archive_checksum": archive_checksum,
                    "file_extension": file_extension,
                    "source_path": f"root/{folder}/uuid{file_extension}",
                },
            )
        ],
    )
    extract_mock = mocker.patch(
        "learning_resources.etl.utils.extract_text_metadata", return_value=tika_output
    )

    # Mock the video metadata and URL lookup process_olx_path uses
    video_metadata = {"test": "video"}
    test_url = "https://example.com/test"

    mocker.patch(
        "learning_resources.etl.olx.OlxArchive.video_metadata",
        return_value=video_metadata,
    )
    mocker.patch(
        "learning_resources.etl.utils.get_url_from_module_id", return_value=test_url
    )

    script_dir = (pathlib.Path(__file__).parent.absolute()).parent.parent

    with utils.unpacked_course_archive(
        pathlib.Path(script_dir, "test_json", "exported_courses_12345.tar.gz"), run
    ) as archive:
        content = list(utils.transform_content_files(archive, run, overwrite=overwrite))

    if tika_content or (matching_edx_module_id and not overwrite):
        assert content == [
            {
                "content": "existing content"
                if (matching_edx_module_id and not overwrite)
                else tika_output["content"],
                "title": metadata["title"] if has_metadata else "Uuid",
                "key": edx_module_id,
                "release_date": None,
                "published": True,
                "content_title": metadata["title"] if has_metadata else "",
                "content_type": content_type,
                "archive_checksum": archive_checksum,
                "file_extension": file_extension,
                "source_path": f"root/{folder}/uuid{file_extension}",
                "edx_module_id": edx_module_id,
                "url": test_url,
                "content_language": None,
            }
        ]
    else:
        assert content == []

    if matching_edx_module_id and not overwrite:
        extract_mock.assert_not_called()
    else:
        extract_mock.assert_called_once_with(document, other_headers={})
    assert documents_mock.called is True


def test_documents_from_olx():
    """documents_from_olx reads the bytes and metadata of each archive path"""
    parsed_documents = get_olx_test_docs()
    # the asset manifests, course settings and about page are excluded,
    # everything else is yielded
    assert len(parsed_documents) == 85
    assert not [
        doc
        for doc in parsed_documents
        if "/policies/" in doc[1]["source_path"]
        or "/about/" in doc[1]["source_path"]
        or doc[1]["source_path"].endswith("assets/assets.xml")
    ]

    formula2do = next(
        doc
        for doc in parsed_documents
        if doc[1]["source_path"].endswith("formula2do.xml")
    )
    assert formula2do[0] == b'<html filename="formula2do" display_name="To do list"/>\n'
    assert formula2do[1]["source_path"].endswith("formula2do.xml")
    assert formula2do[1]["content_type"] == CONTENT_TYPE_FILE
    assert formula2do[1]["mime_type"].endswith("/xml")


@pytest.mark.parametrize(
    ("etl_source", "expected_setting"),
    [
        (ETLSource.xpro.name, "XPRO_COURSE_BUCKET_PREFIX"),
        (ETLSource.mitxonline.name, "MITX_ONLINE_COURSE_BUCKET_PREFIX"),
        (ETLSource.oll.name, "OLL_COURSE_BUCKET_PREFIX"),
        (ETLSource.canvas.name, "CANVAS_COURSE_BUCKET_PREFIX"),
    ],
)
def test_get_s3_prefix_for_source(settings, etl_source, expected_setting):
    """Test that get_s3_prefix_for_source returns correct prefix for each ETL source"""
    expected_prefix = getattr(settings, expected_setting)
    assert get_s3_prefix_for_source(etl_source) == expected_prefix


@pytest.mark.parametrize(
    "invalid_source",
    [
        "invalid_source",
        "ocw",  # OCW is not in the mapping
        "",
        "MITX_ONLINE",  # wrong case
    ],
)
def test_get_s3_prefix_for_source_invalid(invalid_source):
    """Test that get_s3_prefix_for_source raises ValueError for invalid sources"""
    with pytest.raises(
        ValueError, match=f"No S3 prefix found for ETL source: {invalid_source}"
    ):
        get_s3_prefix_for_source(invalid_source)


def test_get_bucket_by_name(aws_settings, mock_course_archive_bucket):  # pylint: disable=unused-argument
    """The correct bucket should be returned by the function"""
    assert utils.get_bucket_by_name(aws_settings.COURSE_ARCHIVE_BUCKET_NAME) == (
        mock_course_archive_bucket.bucket
    )


@pytest.mark.parametrize(
    ("readable_id", "is_ocw", "dept_ids"),
    [
        ("MITx+7.03.2x", False, ["7"]),
        ("course-v1:MITxT+21A.819.2x", False, ["21A"]),
        ("11.343", True, ["11"]),
        ("21W.202", True, ["CMS-W"]),
        ("21H.331", True, ["21H"]),
        ("course-v1:MITxT+123.658.2x", False, []),
        ("MITx+CITE101x", False, []),
        ("RanD0mStr1ng", False, []),
    ],
)
def test_extract_valid_department_from_id(readable_id, is_ocw, dept_ids):
    """Test that correct department is extracted from ID"""
    assert (
        utils.extract_valid_department_from_id(readable_id, is_ocw=is_ocw) == dept_ids
    )


@pytest.mark.parametrize(
    ("license_urls", "expected"),
    [
        (
            [
                "https://creativecommons.org/licenses/by-nc/4.0/",
                "https://creativecommons.org/licenses/by-nc-sa/4.0/",
            ],
            "https://creativecommons.org/licenses/by-nc-sa/4.0/",
        ),
        (
            [
                "https://creativecommons.org/licenses/by-nc/4.0/",
                "https://creativecommons.org/licenses/by-nc/4.0/",
            ],
            "https://creativecommons.org/licenses/by-nc/4.0/",
        ),
        (
            [
                "https://creativecommons.org/licenses/by-nc-sa/4.0/",
                "https://en.wikipedia.org/wiki/All_rights_reserved",
            ],
            "https://en.wikipedia.org/wiki/All_rights_reserved",
        ),
        (
            [
                "https://creativecommons.org/publicdomain/zero/1.0/",
                "https://creativecommons.org/licenses/by-nc/4.0/",
            ],
            "https://creativecommons.org/licenses/by-nc/4.0/",
        ),
        (
            ["https://creativecommons.org/publicdomain/zero/1.0/", ""],
            "https://creativecommons.org/publicdomain/zero/1.0/",
        ),
        (["", ""], ""),
        ([], ""),
    ],
)
def test_most_restrictive_license(license_urls, expected):
    """
    All Rights Reserved beats every Creative Commons license, which keeps every
    condition of the given licenses, and public domain loses to all of them
    """
    assert utils.most_restrictive_license(license_urls) == expected


def test_most_common_topics():
    """Test that most_common_topics returns the correct topics"""
    max_topics = 4
    common_topics = [
        LearningResourceTopicFactory.create(name=f"Topic {number}")
        for number in range(997, 1001)
    ]
    uncommon_topics = LearningResourceTopicFactory.create_batch(3)
    resources = []
    for topic in common_topics:
        resources.extend(LearningResourceFactory.create_batch(2, topics=[topic]))
    resources.extend(
        [LearningResourceFactory.create(topics=[topic]) for topic in uncommon_topics]
    )
    assert {
        topic["name"]
        for topic in utils.most_common_topics(resources, max_topics=max_topics)
    } == {topic.name for topic in common_topics}


@pytest.mark.parametrize(
    ("original", "expected"),
    [
        (None, LearningResourceDelivery.online.name),
        (LearningResourceDelivery.online.value, LearningResourceDelivery.online.name),
        ("Blended", LearningResourceDelivery.hybrid.name),
        ("In person", LearningResourceDelivery.in_person.name),
    ],
)
def test_parse_format(original, expected):
    """parse_format should return expected format"""
    assert utils.transform_delivery(original) == [expected]


def test_parse_bad_format(mocker):
    """An exception log should be called for invalid formats"""
    mock_log = mocker.patch("learning_resources.etl.utils.log.exception")
    assert utils.transform_delivery("bad_format") == [
        LearningResourceDelivery.online.name
    ]
    mock_log.assert_called_once_with("Invalid delivery %s", "bad_format")


@pytest.mark.parametrize(
    ("offered_by", "status", "enrollment_modes", "has_cert"),
    [
        (
            OfferedBy.ocw.name,
            RunStatus.archived.value,
            [{"mode_slug": "verified"}, {"mode_slug": "audit"}],
            False,
        ),
        (
            OfferedBy.ocw.name,
            RunStatus.current.value,
            [{"mode_slug": "verified"}, {"mode_slug": "audit"}],
            False,
        ),
        (
            OfferedBy.mitx.name,
            RunStatus.archived.value,
            [{"mode_slug": "verified"}, {"mode_slug": "audit"}],
            False,
        ),
        (
            OfferedBy.mitx.name,
            RunStatus.current.value,
            [{"mode_slug": "verified"}, {"mode_slug": "audit"}],
            True,
        ),
        (
            OfferedBy.mitx.name,
            RunStatus.upcoming.value,
            [{"mode_slug": "verified"}, {"mode_slug": "audit"}],
            True,
        ),
        (
            OfferedBy.mitx.name,
            RunStatus.current.value,
            [{"mode_slug": "audit"}],
            False,
        ),
        (
            OfferedBy.mitx.name,
            RunStatus.current.value,
            [{"mode_slug": "verified"}],
            True,
        ),
        (
            OfferedBy.mitx.name,
            RunStatus.current.value,
            [],
            False,
        ),
        (
            OfferedBy.mitx.name,
            RunStatus.current.value,
            None,
            True,
        ),
    ],
)
def test_parse_certification(offered_by, status, enrollment_modes, has_cert):
    """The parse_certification function should return the expected bool value"""
    offered_by_obj = LearningResourceOfferorFactory.create(code=offered_by)

    resource = LearningResourceRunFactory.create(
        learning_resource=LearningResourceFactory.create(
            published=True,
            resource_type=LearningResourceType.podcast.name,
            offered_by=offered_by_obj,
        ),
    ).learning_resource
    assert resource.runs.count() == 1
    runs = [
        {
            "status": status,
            **(
                {"enrollment_modes": enrollment_modes}
                if enrollment_modes is not None
                else {}
            ),
            **run,
        }
        for run in resource.runs.all().values()
    ]
    assert parse_certification(offered_by_obj.code, runs) == has_cert


def test_parse_certification_handles_explicit_none_enrollment_modes():
    """A run with enrollment_modes=None should not error and should be treated as cert-eligible for MITx."""
    runs = [
        {
            "published": True,
            "status": RunStatus.current.value,
            "enrollment_modes": None,
        }
    ]

    assert parse_certification(OfferedBy.mitx.name, runs) is True


def test_strip_enrollment_modes():
    """strip_enrollment_modes should remove enrollment_modes from all run dicts."""
    runs = [
        {"status": "current", "enrollment_modes": [{"mode_slug": "verified"}]},
        {"status": "current"},
        {"status": "current", "enrollment_modes": None},
    ]
    strip_enrollment_modes(runs)
    assert all("enrollment_modes" not in run for run in runs)


@pytest.mark.parametrize(
    ("previous_archive", "identical"),
    [
        ("test_json/course-v1:MITxT+8.01.3x+3T2022_no_change.tar.gz", True),
        ("test_json/course-v1:MITxT+8.01.3x+3T2022_minor_change.tar.gz", False),
    ],
)
def test_calc_checksum(previous_archive, identical):
    """
    calc_checksum should be able to accurately identify identical vs different archives.
    All 3 tar.gz files created on OSX from the same directory.  One archive has a minor
    text change in one file, "400" to "500".
    """
    reference_checksum = utils.calc_checksum(
        "test_json/course-v1:MITxT+8.01.3x+3T2022.tar.gz"
    )
    assert (utils.calc_checksum(previous_archive) == reference_checksum) is identical


@pytest.mark.parametrize(
    ("dept_name", "dept_id"), [("Biology", "7"), ("Metaphysics", None)]
)
def test_get_department_id_by_name(dept_name, dept_id):
    """Test that the correct department ID (if any) is returned"""
    assert utils.get_department_id_by_name(dept_name) == dept_id


@pytest.mark.parametrize(
    ("duration_str", "expected"),
    [
        ("1:00:00", "PT1H"),
        ("1:30:04", "PT1H30M4S"),
        ("00:00", "PT0S"),
        ("00:00:00", "PT0S"),
        ("00:01:00", "PT1M"),
        ("01:00:00", "PT1H"),
        ("00:00:01", "PT1S"),
        ("02:59", "PT2M59S"),
        ("72:59", "PT1H12M59S"),
        ("3675", "PT1H1M15S"),
        ("5", "PT5S"),
        ("PT1H30M4S", "PT1H30M4S"),
        ("", None),
        (None, None),
        ("bad_duration", None),
        ("PTBarnum", None),
    ],
)
def test_parse_duration(mocker, duration_str, expected):
    """Test that parse_duration returns the expected duration"""
    mock_warn = mocker.patch("learning_resources.etl.utils.log.warning")
    assert utils.iso8601_duration(duration_str) == expected
    assert mock_warn.call_count == (1 if duration_str and expected is None else 0)


@pytest.mark.parametrize(
    ("amount", "currency", "valid_currency"),
    [
        (410.52, "EUR", True),
        (100.00, "USD", True),
        (200.00, "YYY", False),
    ],
)
def test_transform_price(amount, currency, valid_currency):
    """Test that transform_price returns the expected price"""
    assert utils.transform_price(Decimal(amount), currency) == {
        "amount": amount,
        "currency": currency if valid_currency else CURRENCY_USD,
    }


def test_text_from_srt_content():
    """Test that text_from_srt_content returns expected text"""
    srt_content = (
        "1\n"
        "00:00:00,000 --> 00:00:02,000\n"
        "This is the first subtitle."
        "\n"
        "2\n"
        "00:00:02,000 --> 00:00:04,000\n"
        "This is the second subtitle."
    )
    assert utils.text_from_srt_content(srt_content) == (
        "This is the first subtitle.\nThis is the second subtitle."
    )


def test_text_from_sjson_content():
    """Test that text_from_sjson_content returns expected text"""
    sjson_content = """
        {
            "start": [0,2],
            "end": [2,4],
            "text": ["This is the first subtitle.",
                 "This is the second subtitle."
            ]
        }
    """
    assert utils.text_from_sjson_content(sjson_content) == (
        "This is the first subtitle. This is the second subtitle."
    )


@pytest.mark.parametrize(
    "content", ["x", "[]", '{"text": [1]}', '{"text": null}', '{"text": "hi"}']
)
def test_text_from_sjson_content_not_a_transcript(content):
    """JSON that isn't an sjson transcript returns None, like unparseable content"""
    assert utils.text_from_sjson_content(content) is None


@pytest.mark.parametrize(
    ("hour", "expected"), [("3", 3), (2, 2), ("", None), ("one", None)]
)
def test_parse_string_to_int(hour, expected):
    """Test that the weekly hours are correctly parsed"""
    assert parse_string_to_int(hour) == expected


@pytest.mark.parametrize(
    ("raw_value", "min_weeks", "max_weeks"),
    [
        ("3 Days", 1, 1),  # <= 5 days == 1 week
        ("7 Days", 2, 2),  # >7 days = 2 weeks
        ("4 to 8 Days", 1, 2),
        ("3-4 Weeks, no weekends", 3, 4),
        ("5 - 6 MoNths", 20, 24),
        ("1 WEEK", 1, 1),
        ("1 month more or less", 4, 4),
        ("2-3 meses", 8, 12),  # 2-3 months in Spanish
        ("1 mes", 4, 4),  # 1 month in Spanish
        ("1 semana", 1, 1),  # 1 week in Spanish
        ("2 - 3 semanas", 2, 3),
        ("Unparseable duration", None, None),
        ("", None, None),
        ("2 days in person+3 live webinars", 1, 1),
        ("2 weeks in person+3 live webinars", 2, 2),
    ],
)
def test_parse_resource_duration(raw_value, min_weeks, max_weeks):
    """Test that parse_resource_duration returns the expected min/max weeks"""
    assert utils.parse_resource_duration(raw_value) == DurationConfig(
        duration=raw_value, min_weeks=min_weeks, max_weeks=max_weeks
    )


@pytest.mark.parametrize(
    ("raw_value", "min_hours", "max_hours"),
    [
        ("5 Hours", 5, 5),
        ("3-4 Hours per Week", 3, 4),
        ("15 - 16 Hours per Week", 15, 16),
        ("5-8 hrs per week", 5, 8),
        ("5 - 10", 5, 10),
        ("5 to 10", 5, 10),
        ("6 horas", 6, 6),
        ("1 hour", 1, 1),
        ("1 hora", 1, 1),
        ("", None, None),
    ],
)
def test_parse_resource_commitment(raw_value, min_hours, max_hours):
    """Test that parse_resource_commitment returns the expected min/max hours"""
    assert utils.parse_resource_commitment(raw_value) == CommitmentConfig(
        commitment=raw_value, min_weekly_hours=min_hours, max_weekly_hours=max_hours
    )


@pytest.mark.parametrize(
    ("uuid_string", "expected"),
    [
        ("550e8400-e29b-41d4-a716-446655440000", True),
        ("123e4567e89b12d3a456426614174000", True),
        ("not-a-uuid", False),
        ("", False),
        ("123", False),
        ("550e8400-e29b-41d4-a716", False),  # too short
        ("550e8400e29b41d4a71644665544000g", False),  # invalid character
    ],
)
def test_is_valid_uuid(uuid_string, expected):
    """Test that is_valid_uuid correctly validates UUID strings"""
    assert utils.is_valid_uuid(uuid_string) == expected


@pytest.mark.parametrize(
    (
        "etl_source",
        "module_id",
        "has_video_meta",
        "expected_url_pattern",
    ),
    [
        # Asset URLs
        (
            "mitxonline",
            "asset-v1:test+type@asset+block@image.png",
            False,
            "https://mitxonline.org/asset-v1:test+type@asset+block@image.png",
        ),
        (
            "mitxonline",
            "asset-v1:test+type@asset+block@video.mp4",
            False,
            "https://mitxonline.org/asset-v1:test+type@asset+block@video.mp4",
        ),
        (
            "mitxonline",
            "asset-v1:test+type@asset+block@transcript.srt",
            True,
            "https://mitxonline.org/courses/course-v1:test_run/jump_to_id/test_video",
        ),
        (
            "mitxonline",
            "asset-v1:test+type@asset+block@transcript.srt",
            False,
            "https://mitxonline.org/asset-v1:test+type@asset+block@transcript.srt",
        ),  # SRT without video meta returns asset URL
        # Block URLs with valid UUID
        (
            "mitxonline",
            "block-v1:test+type@html+block@550e8400-e29b-41d4-a716-446655440000",
            False,
            "https://mitxonline.org/courses/course-v1:test_run/jump_to_id/550e8400-e29b-41d4-a716-446655440000",
        ),
        # OLL source with run_id modification
        (
            "oll",
            "block-v1:test+type@html+block@550e8400-e29b-41d4-a716-446655440000",
            False,
            "https://oll.org/courses/course-v1:course-v1:test_run/jump_to_id/550e8400-e29b-41d4-a716-446655440000",
        ),
        # Invalid cases
        (
            "",
            "asset-v1:test+type@asset+block@file.txt",
            False,
            "None/asset-v1:test+type@asset+block@file.txt",
        ),  # Empty etl_source returns None as root_url
        (
            "mitxonline",
            "block-v1:test+type@html+block@invalid-uuid",
            False,
            None,
        ),  # Invalid UUID
        ("mitxonline", "unknown-format", False, None),  # Unknown format
    ],
)
def test_get_url_from_module_id(
    settings,
    etl_source,
    module_id,
    has_video_meta,
    expected_url_pattern,
):
    """Test that get_url_from_module_id generates correct URLs for different module types"""
    # Setup settings
    settings.CONTENT_BASE_URL_MITXONLINE = "https://mitxonline.org"
    settings.CONTENT_BASE_URL_OLL = "https://oll.org"

    run = LearningResourceRunFactory.create(
        run_id="course-v1:test_run", learning_resource__etl_source=etl_source
    )

    # Setup metadata
    video_srt_metadata = (
        {
            "asset-v1:test+type@asset+block@transcript.srt": {
                "module_id": "block-v1:test+type@video+block@test_video"
            }
        }
        if has_video_meta
        else None
    )

    result = utils.get_url_from_module_id(module_id, run, video_srt_metadata)

    if expected_url_pattern:
        assert result == expected_url_pattern
    else:
        assert result is None


def test_process_olx_path_malformed_sjson(mocker, settings):
    """Test that process_olx_path handles malformed SJSON content gracefully"""
    run = LearningResourceRunFactory.create(run_id="course-v1:test_run")
    olx_path = mocker.Mock()
    olx_path.__str__ = mocker.Mock(return_value="path/to/malformed_content.sjson")

    malformed_sjson_content = """{ "start": [0,2], "end": [2,4], "text": ["Valid text", "Another valid text" }"""
    metadata = {
        "content_type": CONTENT_TYPE_FILE,
        "archive_checksum": "checksum123",
        "file_extension": ".sjson",
        "source_path": "path/to/malformed_content.sjson",
    }
    mocker.patch(
        "learning_resources.etl.utils.documents_from_olx",
        return_value=[
            (
                malformed_sjson_content.encode("utf-8"),
                metadata,
            ),
        ],
    )
    tika_output = {
        "content": malformed_sjson_content.encode("utf-8"),
        "metadata": metadata,
    }
    mocker.patch(
        "learning_resources.etl.utils.extract_text_metadata", return_value=tika_output
    )

    script_dir = (pathlib.Path(__file__).parent.absolute()).parent.parent

    with utils.unpacked_course_archive(
        pathlib.Path(script_dir, "test_json", "exported_courses_12345.tar.gz"), run
    ) as archive:
        content = list(utils.transform_content_files(archive, run, overwrite=True))
    # Since the SJSON is malformed, no content should be returned
    assert content == []


def test_process_olx_path_encrypted_pdf(mocker, settings, tmp_path):
    """
    Test that process_olx_path records encrypted PDFs as failures and skips them
    """
    settings.OCR_MODEL = "test_model"
    settings.SKIP_TIKA = False

    run = LearningResourceRunFactory.create()
    olx_path = tmp_path / "course"
    olx_path.mkdir()

    # Create the file so stat() works
    source_rel_path = "static/encrypted.pdf"
    full_path = olx_path / source_rel_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_bytes(b"fake pdf content")
    tika_from_buffer_mock = mocker.patch(
        "learning_resources.etl.utils.tika_parser.from_buffer",
    )

    # Mock documents_from_olx to yield this file
    mocker.patch(
        "learning_resources.etl.utils.documents_from_olx",
        return_value=[
            (
                b"fake pdf content",
                {
                    "content_type": CONTENT_TYPE_FILE,
                    "mime_type": "application/pdf",
                    "archive_checksum": "checksum",
                    "file_extension": ".pdf",
                    "source_path": source_rel_path,
                },
            )
        ],
    )

    # the course has no video directory, so no transcript metadata is needed
    mocker.patch(
        "learning_resources.etl.utils.get_url_from_module_id",
        return_value="http://example.com",
    )
    mock_log = mocker.patch("learning_resources.etl.utils.log")

    # Mock PdfReader to raise FileNotDecryptedError
    mocker.patch(
        "learning_resources.etl.utils.PdfReader",
        side_effect=pypdf.errors.FileNotDecryptedError,
    )

    failed = []
    results = list(
        utils.process_olx_path(
            str(olx_path),
            run,
            overwrite=True,
            use_ocr=True,
            failed_source_paths=failed,
        )
    )

    assert len(results) == 0
    assert failed == [source_rel_path]
    mock_log.exception.assert_called_with(
        "Extraction failed for %s in run %s, skipping file", source_rel_path, run.id
    )
    tika_from_buffer_mock.assert_not_called()


@pytest.mark.parametrize(
    (
        "content",
        "source_path",
        "edx_module_id",
        "video_srt_metadata",
        "mock_xml_content",
        "expected_title",
    ),
    [
        (
            "some content",
            "path/to/vid.srt",
            "asset-v1:mit+course+video+block@vid",
            {"asset-v1:mit+course+video+block@vid": {"title": "Video Title"}},
            None,
            "Video Title",
        ),
        (
            '<html display_name="XML Title"/>',
            "path/to/doc.xml",
            "block-v1:mit+course+type@xml+block@doc",
            None,
            None,
            "XML Title",
        ),
        (
            '<!DOCTYPE video [<!ENTITY e "x">]><video display_name="T">&e;</video>',
            "video/my-video.xml",
            "block-v1:mit+course+type@video+block@my-video",
            None,
            None,
            "My Video",
        ),
        (
            "<html><body>Content</body></html>",
            "html/doc.html",
            "block-v1:mit+course+type@html+block@doc",
            None,
            '<html display_name="HTML via XML Title"/>',
            "HTML via XML Title",
        ),
        (
            "<html><head><title>HTML Tag Title</title></head><body>Content</body></html>",
            "html/doc.html",
            "block-v1:mit+course+type@html+block@doc",
            None,
            None,
            "HTML Tag Title",
        ),
        (
            "<html><body>Content</body></html>",
            "html/my-file-name.html",
            "block-v1:mit+course+type@html+block@my-file-name",
            None,
            None,
            "My File Name",
        ),
    ],
)
def test_get_title_for_content(  # noqa: PLR0913
    tmp_path,
    content,
    source_path,
    edx_module_id,
    video_srt_metadata,
    mock_xml_content,
    expected_title,
):
    """Test get_title_for_content for various scenarios"""
    olx_path = tmp_path / "course"
    olx_path.mkdir()

    if mock_xml_content:
        # Create corresponding XML file
        xml_dir = olx_path / "html"
        xml_dir.mkdir(parents=True, exist_ok=True)
        xml_file = xml_dir / f"{pathlib.Path(source_path).stem}.xml"
        xml_file.write_text(mock_xml_content)

    title = utils.get_title_for_content(
        content,
        str(olx_path),
        source_path,
        edx_module_id,
        video_srt_metadata,
    )

    assert title == expected_title


def test_extract_content_ocr_fallback_to_tika(mocker, settings, tmp_path):
    """
    Test that _extract_content falls back to Tika if OCR extraction returns None.
    """
    settings.OCR_MODEL = "test_model"
    settings.SKIP_TIKA = False

    olx_path = tmp_path / "course"
    olx_path.mkdir()

    source_rel_path = "static/test.pdf"
    file_path = olx_path / source_rel_path
    file_path.parent.mkdir(parents=True, exist_ok=True)

    file_path.write_bytes(b"fake pdf content")

    metadata = {
        "content_type": CONTENT_TYPE_FILE,
        "mime_type": "application/pdf",
        "archive_checksum": "checksum",
        "file_extension": ".pdf",
        "source_path": source_rel_path,
        "title": "Tika Title",
    }

    document = b"fake pdf content"
    mocker.patch("learning_resources.etl.utils.pdf_is_valid", return_value=True)
    mock_should_use_ocr = mocker.patch(
        "learning_resources.etl.utils._should_use_ocr", return_value=True
    )
    mock_extract_ocr = mocker.patch(
        "learning_resources.etl.utils._extract_content_with_ocr", return_value=None
    )
    mock_extract_tika = mocker.patch(
        "learning_resources.etl.utils._extract_content_with_tika",
        return_value={"content": "tika content", "content_title": "Tika Title"},
    )

    result = utils._extract_content(  # noqa: SLF001
        document,
        metadata,
        str(olx_path),
        "test_key",
        use_ocr=True,
    )

    mock_should_use_ocr.assert_called_once_with(
        file_extension=".pdf", file_path=file_path, use_ocr=True
    )
    mock_extract_ocr.assert_called_once_with(
        file_path,
        False,  # noqa: FBT003
        figure_folder=utils._figure_folder("test_key", metadata),  # noqa: SLF001
    )
    mock_extract_tika.assert_called_once_with(
        document, "application/pdf", ".pdf", "test_key"
    )

    assert result == {"content": "tika content", "content_title": "Tika Title"}


@pytest.mark.parametrize(
    ("max_pages", "is_tutor_problem", "converted"),
    [
        (10, False, False),
        (10, True, True),
        (20, False, True),
        (0, False, True),
    ],
)
def test_extract_content_with_ocr_page_limit(  # noqa: PLR0913
    mocker, settings, tmp_path, max_pages, is_tutor_problem, converted
):
    """PDFs over the page limit are not OCR'd, unless the limit is 0"""
    settings.OCR_PDF_MAX_PAGE_THRESHOLD = max_pages
    mocker.patch(
        "learning_resources.etl.utils.PdfReader",
        return_value=mocker.Mock(pages=[None] * 15),
    )
    to_markdown = mocker.patch(
        "learning_resources.etl.utils._pdf_to_markdown", return_value="markdown"
    )
    result = utils._extract_content_with_ocr(  # noqa: SLF001
        tmp_path / "doc.pdf", is_tutor_problem
    )
    assert to_markdown.called is converted
    assert result == (
        {"content": "markdown", "content_title": ""} if converted else None
    )


def test_pdf_to_markdown_is_structured(mocker, tmp_path):
    """A PDF's OCR'd content is its markdown tagged with problems and parts"""
    converter = mocker.patch(
        "learning_resources.converters.opendataloader_llm_converter.OpenDataLoaderLLMConverter"
    )
    converter.return_value.convert_to_structured_markdown.return_value = "tagged"
    assert utils._pdf_to_markdown(tmp_path / "doc.pdf") == "tagged"  # noqa: SLF001
    converter.assert_called_once_with(tmp_path / "doc.pdf")


def test_figure_folder(settings):
    """A file's figures have a folder per version, unless saving them is off"""
    settings.OCR_SAVE_FIGURES = True
    settings.OCR_FIGURES_STORAGE_PREFIX = "figures"
    folder = utils._figure_folder("a/key", {"archive_checksum": "abc"})  # noqa: SLF001
    prefix, file_folder, version = folder.split("/")
    assert (prefix, version) == ("figures", "abc")
    assert file_folder == utils._figure_folder("a/key", {}).split("/")[1]  # noqa: SLF001
    assert utils._figure_folder("other/key", {}) != folder  # noqa: SLF001
    settings.OCR_SAVE_FIGURES = False
    assert utils._figure_folder("a/key", {"archive_checksum": "abc"}) is None  # noqa: SLF001


@pytest.fixture
def figure_storage(settings, tmp_path):
    """Default storage on the file system, served from https://cdn.test/"""
    media = tmp_path / "media"
    settings.STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": str(media), "base_url": "https://cdn.test/"},
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        },
    }
    return media


def test_pdf_to_markdown_stores_figures(mocker, figure_storage, tmp_path):
    """Figures are saved to storage and linked by url"""
    from learning_resources.converters.opendataloader_llm_converter import Figure

    media = figure_storage
    old = media / "figures/file/old/p1_1.png"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"old")
    saved = Figure("p1_1", 1, [100, 400, 300, 600], "a diagram", 612, 792)
    unsaved = Figure("p1_2", 1, [100, 100, 300, 300], "a plot", 612, 792)

    def converter(pdf_path, *, figure_output):
        assert figure_output.link_prefix == ""
        figures_dir = figure_output.directory
        saved.path = figures_dir / "p1_1.png"
        saved.path.write_bytes(b"png")
        unsaved.path = figures_dir / "missing.png"  # its crop cannot be read
        return mocker.Mock(
            figures=[saved, unsaved],
            **{
                "convert_to_structured_markdown.return_value": (
                    f"{saved.image_markdown('p1_1.png')}\n\n"
                    f"{unsaved.image_markdown('missing.png')}"
                )
            },
        )

    mocker.patch(
        "learning_resources.converters.opendataloader_llm_converter.OpenDataLoaderLLMConverter",
        side_effect=converter,
    )
    markdown = utils._pdf_to_markdown(tmp_path / "doc.pdf", "figures/file/new")  # noqa: SLF001
    assert (
        saved.image_markdown("https://cdn.test/figures/file/new/p1_1.png") in markdown
    )
    assert unsaved.placeholder() in markdown
    assert (media / "figures/file/new/p1_1.png").read_bytes() == b"png"
    # older versions stay until no saved row links to them
    assert old.exists()


def test_extract_content_tutor_problem_figures_are_placeholders(
    mocker, settings, tmp_path
):
    """Tutor problem figures are not saved to storage"""
    settings.SKIP_TIKA = False
    settings.OCR_SAVE_FIGURES = True
    (tmp_path / "doc.pdf").write_bytes(b"pdf")
    metadata = {"file_extension": ".pdf", "source_path": "doc.pdf"}
    mocker.patch("learning_resources.etl.utils.pdf_is_valid", return_value=True)
    mocker.patch("learning_resources.etl.utils._should_use_ocr", return_value=True)
    extract_ocr = mocker.patch(
        "learning_resources.etl.utils._extract_content_with_ocr",
        return_value={"content": "markdown", "content_title": ""},
    )
    cleanup = mocker.patch(
        "learning_resources.etl.utils._delete_unlinked_figure_versions"
    )
    utils._extract_content(  # noqa: SLF001
        b"pdf", metadata, str(tmp_path), "key", use_ocr=True, is_tutor_problem=True
    )
    extract_ocr.assert_called_once_with(
        tmp_path / "doc.pdf",
        True,  # noqa: FBT003
        figure_folder=None,
    )
    cleanup.assert_not_called()


@pytest.mark.parametrize("converted", [True, False])
def test_extract_content_cleans_up_figures_after_ocr(
    mocker, settings, tmp_path, converted
):
    """Other figure versions are cleaned up only after a successful OCR"""
    settings.SKIP_TIKA = False
    settings.OCR_SAVE_FIGURES = True
    (tmp_path / "doc.pdf").write_bytes(b"pdf")
    metadata = {"file_extension": ".pdf", "source_path": "doc.pdf"}
    mocker.patch("learning_resources.etl.utils.pdf_is_valid", return_value=True)
    mocker.patch("learning_resources.etl.utils._should_use_ocr", return_value=True)
    mocker.patch(
        "learning_resources.etl.utils._extract_content_with_ocr",
        return_value={"content": "markdown", "content_title": ""}
        if converted
        else None,
    )
    mocker.patch(
        "learning_resources.etl.utils._extract_content_with_tika", return_value=None
    )
    cleanup = mocker.patch(
        "learning_resources.etl.utils._delete_unlinked_figure_versions"
    )
    utils._extract_content(b"pdf", metadata, str(tmp_path), "key", use_ocr=True)  # noqa: SLF001
    if converted:
        cleanup.assert_called_once_with(utils._figure_folder("key", metadata))  # noqa: SLF001
    else:
        cleanup.assert_not_called()


def test_delete_unlinked_figure_versions(figure_storage):
    """Only other versions no saved row links to are deleted"""
    folders = {
        name: figure_storage / f"figures/file/{name}"
        for name in (
            "new",
            "linked",
            "tutor",
            "statement",
            "context",
            "solution",
            "parts",
            "image",
            "unpublished",
            "unpublished_image",
            "unlinked",
        )
    }
    for folder in folders.values():
        folder.mkdir(parents=True)
        (folder / "p1_1.png").write_bytes(b"png")
    ContentFileFactory.create(
        content="![a](https://cdn.test/figures/file/linked/p1_1.png)"
    )
    TutorProblemFileFactory.create(
        run=LearningResourceRunFactory.create(),
        content="![a](https://cdn.test/figures/file/tutor/p1_1.png)",
    )
    # promoted problems still on an older version keep its figures
    PracticeProblemFactory.create(
        statement="![a](https://cdn.test/figures/file/statement/p1_1.png)"
    )
    PracticeProblemFactory.create(
        context="![a](https://cdn.test/figures/file/context/p1_1.png)"
    )
    PracticeProblemFactory.create(
        solution="![a](https://cdn.test/figures/file/solution/p1_1.png)"
    )
    PracticeProblemFactory.create(
        parts=[
            {"label": "a", "body": "![a](https://cdn.test/figures/file/parts/p1_1.png)"}
        ]
    )
    LearningResourceFactory.create(
        image=LearningResourceImageFactory.create(
            url="https://cdn.test/figures/file/image/p1_1.png"
        )
    )
    # an unpublished problem doesn't keep its version, by its text or its image
    PracticeProblemFactory.create(
        learning_resource__published=False,
        statement="![a](https://cdn.test/figures/file/unpublished/p1_1.png)",
    )
    LearningResourceFactory.create(
        published=False,
        image=LearningResourceImageFactory.create(
            url="https://cdn.test/figures/file/unpublished_image/p1_1.png"
        ),
    )
    utils._delete_unlinked_figure_versions("figures/file/new")  # noqa: SLF001
    for name in (
        "new",
        "linked",
        "tutor",
        "statement",
        "context",
        "solution",
        "parts",
        "image",
    ):
        assert (folders[name] / "p1_1.png").exists(), name
    for name in ("unpublished", "unpublished_image", "unlinked"):
        assert not (folders[name] / "p1_1.png").exists(), name


def test_extract_content_ocr_failure_falls_back_to_tika(
    mocker, settings, tmp_path, caplog
):
    """An OCR crash (e.g. missing converter output JSON) should fall through to tika"""
    settings.SKIP_TIKA = False
    mocker.patch("learning_resources.etl.utils._should_use_ocr", return_value=True)
    mocker.patch(
        "learning_resources.etl.utils._extract_content_with_ocr",
        side_effect=FileNotFoundError("no converter output json"),
    )
    mocker.patch(
        "learning_resources.etl.utils.extract_text_metadata",
        return_value={"content": "tika text", "metadata": {"title": "doc title"}},
    )
    result = utils._extract_content(  # noqa: SLF001
        b"pdf bytes",
        {
            "source_path": "web_resources/7.06_Fall2025_Exam1_answers.pdf",
            "file_extension": ".pdf",
            "mime_type": "application/pdf",
        },
        str(tmp_path),
        "test-key",
        use_ocr=True,
    )
    assert result["content"] == "tika text"
    ocr_records = [r for r in caplog.records if "OCR extraction failed" in r.message]
    assert ocr_records
    assert all(r.levelname == "WARNING" for r in ocr_records)


@pytest.mark.parametrize("ocr_content", ["", "  \n\t ", None])
def test_extract_content_blank_ocr_falls_back_to_tika(
    mocker, settings, tmp_path, ocr_content
):
    """A blank or whitespace-only OCR result falls through to tika"""
    settings.SKIP_TIKA = False
    mocker.patch("learning_resources.etl.utils.pdf_is_valid", return_value=True)
    mocker.patch("learning_resources.etl.utils._should_use_ocr", return_value=True)
    mocker.patch(
        "learning_resources.etl.utils._extract_content_with_ocr",
        return_value={"content": ocr_content, "content_title": ""},
    )
    mock_tika = mocker.patch(
        "learning_resources.etl.utils._extract_content_with_tika",
        return_value={"content": "tika text", "content_title": ""},
    )
    result = utils._extract_content(  # noqa: SLF001
        b"pdf bytes",
        {"source_path": "static/doc.pdf", "file_extension": ".pdf"},
        str(tmp_path),
        "test-key",
        use_ocr=True,
    )
    mock_tika.assert_called_once()
    assert result["content"] == "tika text"


SPANISH_TEXT = "Comenzaremos nuestra configuración de evaluación"


VTT_DOCUMENT = f"WEBVTT\n\n00:00:00.000 --> 00:00:02.000\n{SPANISH_TEXT}"


@pytest.mark.parametrize(
    ("file_extension", "document", "expected"),
    [
        (".srt", f"1\n00:00:00,000 --> 00:00:02,000\n{SPANISH_TEXT}\n", SPANISH_TEXT),
        (
            ".srt",
            f"﻿1\n00:00:00,000 --> 00:00:02,000\n{SPANISH_TEXT}\n",
            SPANISH_TEXT,
        ),
        (
            ".sjson",
            f'{{"start": [0], "end": [2000], "text": ["{SPANISH_TEXT}"]}}',
            SPANISH_TEXT,
        ),
        # a .vtt has no transform, so its text is kept whole, as tika returns it
        (".vtt", f"{VTT_DOCUMENT}\n", VTT_DOCUMENT),
    ],
)
def test_extract_content_decodes_utf8_transcripts(  # noqa: PLR0913
    mocker, settings, tmp_path, file_extension, document, expected
):
    """A UTF-8 transcript is decoded as UTF-8 rather than by tika's charset guess"""
    settings.SKIP_TIKA = False
    mock_tika = mocker.patch("learning_resources.etl.utils.extract_text_metadata")
    result = utils._extract_content(  # noqa: SLF001
        document.encode("utf-8"),
        {
            "source_path": f"static/video-es-419{file_extension}",
            "file_extension": file_extension,
            "mime_type": "text/plain",
            "title": "Video",
        },
        str(tmp_path),
        "test-key",
    )
    assert result == {"content": expected, "content_title": "Video"}
    mock_tika.assert_not_called()


@pytest.mark.parametrize(
    ("text", "encoding"),
    [
        (SPANISH_TEXT, "latin-1"),
        # ASCII text in BOM-less UTF-16 is valid UTF-8 with a NUL after every
        # character, which postgres won't store
        ("Start our evaluation setup", "utf-16-le"),
    ],
)
def test_extract_content_sends_a_non_utf8_transcript_to_tika(
    mocker, settings, tmp_path, text, encoding
):
    """A transcript that isn't UTF-8 is left to tika's charset detection"""
    settings.SKIP_TIKA = False
    document = f"1\n00:00:00,000 --> 00:00:02,000\n{text}\n".encode(encoding)
    mock_tika = mocker.patch(
        "learning_resources.etl.utils.extract_text_metadata",
        return_value={"content": SPANISH_TEXT, "metadata": {}},
    )
    result = utils._extract_content(  # noqa: SLF001
        document,
        {
            "source_path": "static/video-es.srt",
            "file_extension": ".srt",
            "mime_type": "text/plain",
        },
        str(tmp_path),
        "test-key",
    )
    assert result == {"content": SPANISH_TEXT, "content_title": ""}
    mock_tika.assert_called_once_with(
        document, other_headers={"Content-Type": "text/plain"}
    )


@pytest.mark.parametrize("document", [b"", b"\n\n", b'{"text": [""]}'])
def test_extract_content_empty_transcript(mocker, settings, tmp_path, document):
    """A UTF-8 transcript with no text yields no content, without calling tika"""
    settings.SKIP_TIKA = False
    mock_tika = mocker.patch("learning_resources.etl.utils.extract_text_metadata")
    file_extension = ".sjson" if document.startswith(b"{") else ".srt"
    result = utils._extract_content(  # noqa: SLF001
        document,
        {
            "source_path": f"static/video-en{file_extension}",
            "file_extension": file_extension,
        },
        str(tmp_path),
        "test-key",
    )
    assert result is None
    mock_tika.assert_not_called()


def _extract_failing_for(name, failure):
    """Return a fake _extract_content giving failure() for a file ending in name"""

    def extract(document, metadata, olx_path, key, **kwargs):
        if metadata["source_path"].endswith(name):
            return failure()
        return {"content": "text", "content_title": ""}

    return extract


# an extraction that raises is recorded as failed; one Tika gave nothing back
# for is only skipped
EXTRACTION_FAILURES = [
    pytest.param(
        {"side_effect": RuntimeError("converter output missing")}, True, id="raise"
    ),
    pytest.param({"return_value": None}, False, id="none"),
]


@pytest.mark.django_db
@pytest.mark.parametrize(("failure", "recorded"), EXTRACTION_FAILURES)
def test_process_olx_path_skips_failed_files(mocker, tmp_path, failure, recorded):
    """A failed file is skipped, and recorded if it raised; other files still yield"""
    run = LearningResourceRunFactory.create()
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "good.html").write_text("<p>good</p>")
    (static_dir / "bad.html").write_text("<p>bad</p>")
    mocker.patch(
        "learning_resources.etl.utils._extract_content",
        side_effect=_extract_failing_for("bad.html", mocker.Mock(**failure)),
    )
    failed = []
    results = list(
        utils.process_olx_path(
            str(tmp_path), run, overwrite=True, failed_source_paths=failed
        )
    )
    assert len(results) == 1
    assert "good.html" in results[0]["source_path"]
    assert [pathlib.Path(path).name for path in failed] == (
        ["bad.html"] if recorded else []
    )


@pytest.mark.parametrize(
    ("etl_source", "ingested"),
    [(ETLSource.oll.name, True), (ETLSource.mitxonline.name, False)],
)
def test_process_olx_path_filters_by_the_runs_platform(
    mocker, tmp_path, etl_source, ingested
):
    """Whether the about page is ingested depends on the platform the run is from"""
    run = LearningResourceRunFactory.create(learning_resource__etl_source=etl_source)
    olx = _reference_olx(tmp_path)
    _write_olx(olx, "about/overview.html", "<p>about</p>")
    mocker.patch(
        "learning_resources.etl.utils._extract_content",
        return_value={"content": "text", "content_title": ""},
    )
    paths = [
        result["source_path"]
        for result in utils.process_olx_path(str(olx), run, overwrite=True)
    ]
    assert any(path.endswith("about/overview.html") for path in paths) is ingested


@pytest.mark.parametrize(
    ("language", "content_language"),
    [
        ("en", "en"),
        # normalized as the archive compares codes
        ("zh_HANS", "zh-hans"),
        # unset, or too long for the column, is None, so a load clears the
        # language an earlier one set
        (None, None),
        ("x" * 25, None),
    ],
)
def test_process_olx_path_records_the_transcript_language(
    mocker, tmp_path, language, content_language
):
    """A transcript is yielded with its video's title and its own language"""
    run = LearningResourceRunFactory.create(run_id="course-v1:test_run")
    olx = _video_olx(
        tmp_path, [(language, "vid.srt")], video_attrs='display_name="Lecture 1"'
    )
    mocker.patch(
        "learning_resources.etl.utils._extract_content",
        return_value={"content": "text", "content_title": ""},
    )

    results = {
        pathlib.Path(result["source_path"]).name: result
        for result in utils.process_olx_path(str(olx), run, overwrite=True)
    }

    transcript = results["vid.srt"]
    assert transcript["title"] == "Lecture 1"
    assert transcript["url"].endswith("/jump_to_id/vid")
    assert transcript["content_language"] == content_language
    assert results["h.html"]["content_language"] is None


def test_extract_content_invalid_pdf_raises(mocker, settings, tmp_path):
    """A PDF failing pdf_is_valid raises when OCR is on, so process_olx_path
    records a failure instead of the old silent drop
    """
    settings.SKIP_TIKA = False  # _extract_content short-circuits before pdf_is_valid
    (tmp_path / "bad.pdf").write_bytes(b"%PDF- not really")
    mocker.patch("learning_resources.etl.utils.pdf_is_valid", return_value=False)

    with pytest.raises(utils.InvalidPDFError):
        utils._extract_content(  # noqa: SLF001
            b"%PDF- not really",
            {
                "source_path": "bad.pdf",
                "file_extension": ".pdf",
                "mime_type": "application/pdf",
            },
            str(tmp_path),
            "test-key",
            use_ocr=True,
        )


def test_extract_content_no_ocr_skips_pdf_validation(mocker, settings, tmp_path):
    """Without OCR, PDFs go to tika unvalidated, as before"""
    settings.SKIP_TIKA = False
    (tmp_path / "bad.pdf").write_bytes(b"%PDF- not really")
    mock_is_valid = mocker.patch("learning_resources.etl.utils.pdf_is_valid")
    mocker.patch(
        "learning_resources.etl.utils._extract_content_with_tika",
        return_value={"content": "tika", "content_title": ""},
    )

    result = utils._extract_content(  # noqa: SLF001
        b"%PDF- not really",
        {"source_path": "bad.pdf", "file_extension": ".pdf"},
        str(tmp_path),
        "test-key",
    )

    assert result["content"] == "tika"
    mock_is_valid.assert_not_called()


def test_documents_from_olx_reads_archive_paths(tmp_path):
    """documents_from_olx yields exactly the archive's paths, excluded ones dropped"""
    olx = _reference_olx(tmp_path)
    _write_olx(
        olx,
        "chapter/ch.xml",
        '<chapter><vertical url_name="v"/>'
        '<vertical url_name="v_staff" visible_to_staff_only="true"/></chapter>',
    )
    _write_olx(
        olx, "vertical/v_staff.xml", '<vertical><html url_name="h_staff"/></vertical>'
    )
    _write_html(olx, "h_staff", "<p>staff only</p>")

    archive = OlxArchive(olx)
    assert olx / "html/h_staff.html" in archive.excluded
    documents = list(utils.documents_from_olx(archive))
    assert len(documents) == len(archive.paths)
    for (content, meta), path in zip(documents, archive.paths):
        assert meta["source_path"].endswith(str(path.relative_to(olx)))
        assert content == path.read_bytes()
        assert meta["file_extension"] == path.suffix


def test_course_units_from_archive(tmp_path):
    """Units are built from a course tarball"""
    olx = tmp_path / "course"
    _write_olx(
        olx,
        "course.xml",
        '<course url_name="run" org="MITx" course="1">'
        '<chapter><sequential url_name="seq" display_name="Lecture 1">'
        "<vertical><html><p>hi</p></html></vertical></sequential></chapter></course>",
    )
    tarpath = tmp_path / "course.tar.gz"
    with tarfile.open(tarpath, "w:gz") as tar:
        tar.add(olx, arcname="course")
    run = LearningResourceRunFactory.create()

    units = utils.course_units_from_archive(tarpath, run)

    assert [unit["title"] for unit in units] == ["Lecture 1", "Course context"]


def test_course_units_from_archive_raises_for_missing_block(tmp_path):
    """A course whose outline names a missing block file raises"""
    olx = tmp_path / "course"
    _write_olx(olx, "course.xml", '<course url_name="run" org="MITx" course="1"/>')
    tarpath = tmp_path / "course.tar.gz"
    with tarfile.open(tarpath, "w:gz") as tar:
        tar.add(olx, arcname="course")

    with pytest.raises(ValueError):  # noqa: PT011
        utils.course_units_from_archive(tarpath, LearningResourceRunFactory.create())


def test_unpacked_course_archive(tmp_path):
    """The archive is unpacked for the block and removed after it"""
    olx = tmp_path / "course"
    _write_olx(olx, "course.xml", '<course url_name="run" org="MITx" course="1"/>')
    tarpath = tmp_path / "course.tar.gz"
    with tarfile.open(tarpath, "w:gz") as tar:
        tar.add(olx, arcname="course")
    run = LearningResourceRunFactory.create()

    with utils.unpacked_course_archive(tarpath, run) as archive:
        assert archive.is_olx
        assert archive.etl_source == run.learning_resource.etl_source

    assert not archive.root.exists()


def test_process_olx_path_rejects_other_file_types(tmp_path):
    """A shared archive's file types can't be overridden"""
    archive = OlxArchive(tmp_path)

    with pytest.raises(ValueError):  # noqa: PT011
        list(
            utils.process_olx_path(
                str(tmp_path),
                LearningResourceRunFactory.create(),
                overwrite=False,
                valid_file_types=[".xml"],
                archive=archive,
            )
        )


def test_process_olx_path_dates_results_by_key(tmp_path, mocker):
    """Both foo bar.pdf twins are undated; each html block takes its chapter's start"""
    run = LearningResourceRunFactory.create(run_id="course-v1:test_run")
    olx = _dated_olx(tmp_path)
    for dating in ("dated", "undated"):
        _write_olx(
            olx,
            f"chapter/ch_{dating}.xml",
            f'<chapter><html url_name="h_{dating}"/></chapter>',
        )
    _write_html(olx, "h_dated", '<a href="/static/foo bar.pdf">f</a>')
    _write_html(olx, "h_undated", '<a href="/static/foo_bar.pdf">f</a>')

    _write_olx(olx, "static/foo bar.pdf", "pdf bytes 1")
    _write_olx(olx, "static/foo_bar.pdf", "pdf bytes 2")

    mocker.patch(
        "learning_resources.etl.utils._extract_content",
        return_value={"content": "text", "content_title": ""},
    )
    by_name = {
        pathlib.Path(result["source_path"]).name: result
        for result in utils.process_olx_path(str(olx), run, overwrite=True)
    }
    assert {
        name: (by_name[name]["published"], by_name[name]["release_date"])
        for name in ("foo bar.pdf", "foo_bar.pdf", "h_dated.html", "h_undated.html")
    } == {
        "foo bar.pdf": (True, None),
        "foo_bar.pdf": (True, None),
        "h_dated.html": (True, START_FUTURE),
        "h_undated.html": (True, None),
    }


@pytest.mark.parametrize(("failure", "recorded"), EXTRACTION_FAILURES)
@pytest.mark.parametrize(
    ("block", "transition"),
    [
        # a row whose block is now future-dated takes the date
        (("ch_dated", ""), (None, START_FUTURE)),
        # a row whose block lost its date, or whose date moved, follows suit;
        # the stale pass skips failed keys so nothing else would date it
        (("ch_undated", ""), (START_FUTURE, None)),
        (("ch_undated", _start(START_PAST)), (START_FUTURE, START_PAST)),
    ],
)
def test_process_olx_path_dates_rows_whose_extraction_fails(  # noqa: PLR0913
    tmp_path, mocker, failure, recorded, block, transition
):
    """
    Rows are dated before extraction, so a row whose extraction fails or yields
    nothing is still dated; published is not touched
    """
    chapter, start = block
    was, expected = transition
    run = LearningResourceRunFactory.create(run_id="course-v1:test_run")
    olx = _dated_olx(tmp_path)
    _write_olx(
        olx,
        f"chapter/{chapter}.xml",
        f'<chapter {start}><html url_name="h"/></chapter>',
    )
    _write_html(olx, "h", "<p>text</p>")
    key = get_edx_module_id("course/html/h.html", run)
    row = ContentFileFactory.create(run=run, key=key, published=True, release_date=was)
    mocker.patch("learning_resources.etl.utils._extract_content", **failure)
    deindex = mocker.patch(
        "learning_resources_search.tasks.deindex_run_content_files.delay"
    )
    remove = mocker.patch(
        "vector_search.tasks.remove_unpublished_run_content_files.delay"
    )

    failed = []
    assert (
        list(
            utils.process_olx_path(
                str(olx), run, overwrite=True, failed_source_paths=failed
            )
        )
        == []
    )

    assert any(path.endswith("html/h.html") for path in failed) is recorded
    row.refresh_from_db()
    assert (row.published, row.release_date) == (True, expected)
    # a newly hidden row leaves the indexes now, since the post-load reindex
    # never runs if loading fails
    hid = expected == START_FUTURE
    assert deindex.call_args_list == (
        [mocker.call(run.id, unpublished_only=True)] if hid else []
    )
    assert remove.call_args_list == ([mocker.call(run.id)] if hid else [])


def test_process_olx_path_tutor_problem_import_leaves_content_files_alone(
    tmp_path, mocker
):
    """A tutor problem import writes TutorProblemFiles, so it reconciles no rows"""
    run = LearningResourceRunFactory.create(run_id="course-v1:test_run")
    _write_olx(tmp_path, "problems/set1.py", "print(1)")
    row = ContentFileFactory.create(
        run=run,
        key=get_edx_module_id("problems/set1.py", run),
        release_date=START_FUTURE,
    )
    mocker.patch(
        "learning_resources.etl.utils._extract_content",
        return_value={"content": "text", "content_title": ""},
    )

    results = list(
        utils.process_olx_path(
            str(tmp_path),
            run,
            overwrite=True,
            valid_file_types=[".py"],
            is_tutor_problem_file_import=True,
        )
    )

    assert [pathlib.Path(result["source_path"]).name for result in results] == [
        "set1.py"
    ]
    # reconciling would have cleared this row's date
    row.refresh_from_db()
    assert row.release_date == START_FUTURE


def _key(run, name):
    """Return the content file key of the archive path course/html/<name>.html"""
    return get_edx_module_id(f"course/html/{name}.html", run)


@pytest.mark.parametrize("published", [True, False])
def test_reconcile_release_dates(published):
    """Each row takes its key's date; missing keys, other runs and published are kept"""
    run = LearningResourceRunFactory.create(run_id="course-v1:test_run")
    other_run = LearningResourceRunFactory.create(run_id="course-v1:other_run")
    rows = {
        name: ContentFileFactory.create(
            run=run, key=_key(run, name), published=published, release_date=was
        )
        for name, was in {
            "dated_now": None,
            "redated": START_PAST,
            "dated_later": None,
            "undated_now": START_FUTURE,
            "never_dated": None,
            "gone": START_FUTURE,
        }.items()
    }
    other = ContentFileFactory.create(
        run=other_run,
        key=_key(other_run, "dated_now"),
        published=published,
        release_date=START_PAST,
    )

    hidden = utils.reconcile_release_dates(
        run,
        {
            _key(run, "dated_now"): START_FUTURE,
            _key(run, "redated"): START_FUTURE,
            _key(run, "dated_later"): START_LATER,
            _key(run, "undated_now"): None,
            _key(run, "never_dated"): None,
            # a key the run has no row for is nothing to update
            _key(run, "absent"): START_FUTURE,
        },
    )

    for row in (*rows.values(), other):
        row.refresh_from_db()
    assert {name: row.release_date for name, row in rows.items()} == {
        "dated_now": START_FUTURE,
        "redated": START_FUTURE,
        "dated_later": START_LATER,
        "undated_now": None,
        "never_dated": None,
        "gone": START_FUTURE,
    }
    assert all(row.published is published for row in rows.values())
    assert (other.published, other.release_date) == (published, START_PAST)
    # dated_now, redated and dated_later were visible; gone already was hidden
    assert hidden == (3 if published else 0)


def test_reconcile_release_dates_without_dates_clears_the_run(
    django_assert_num_queries,
):
    """An archive that dates nothing leaves no dates behind, in one query"""
    run = LearningResourceRunFactory.create(run_id="course-v1:test_run")
    dated = ContentFileFactory.create(run=run, release_date=START_FUTURE)
    undated = ContentFileFactory.create(run=run, release_date=None)

    with django_assert_num_queries(1):
        utils.reconcile_release_dates(run, {dated.key: None, undated.key: None})

    dated.refresh_from_db()
    undated.refresh_from_db()
    assert (dated.release_date, undated.release_date) == (None, None)


def _blank_pdf(pages=1) -> bytes:
    """Return a valid PDF of blank pages"""
    writer = pypdf.PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=72, height=72)
    with TemporaryDirectory() as tempdir:
        path = pathlib.Path(tempdir, "blank.pdf")
        writer.write(path)
        return path.read_bytes()


def test_documents_from_olx_file_path_points_at_the_file(tmp_path):
    """file_path is each file's real location, which source_path joined onto
    the archive root is not for an unpacked tarball
    """
    run = LearningResourceRunFactory.build()
    run.learning_resource.etl_source = ETLSource.mitxonline.name
    tarball = pathlib.Path("test_json/course-v1:MITxT+8.01.3x+3T2022.tar.gz")
    with utils.unpacked_course_archive(tarball, run) as archive:
        documents = list(utils.documents_from_olx(archive))
        assert documents
        for content, metadata in documents:
            file_path = pathlib.Path(metadata["file_path"])
            assert file_path.read_bytes() == content
            assert str(file_path).endswith(metadata["source_path"])


@pytest.mark.django_db
def test_process_olx_path_ocr_pdfs(mocker, tmp_path):
    """ocr_pdfs re-extracts unchanged PDFs with OCR and leaves other files cached"""
    run = LearningResourceRunFactory.create()
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "doc.pdf").write_bytes(b"pdf bytes")
    (static_dir / "page.html").write_text("<p>page</p>")
    archive = OlxArchive(tmp_path, run.learning_resource.etl_source)
    for _, metadata in utils.documents_from_olx(archive):
        ContentFileFactory.create(
            run=run,
            key=get_edx_module_id(metadata["source_path"], run),
            archive_checksum=metadata["archive_checksum"],
            content="stored text",
        )
    mock_extract = mocker.patch(
        "learning_resources.etl.utils._extract_content",
        return_value={"content": "OCR text", "content_title": ""},
    )

    results = {
        pathlib.Path(result["source_path"]).name: result["content"]
        for result in utils.process_olx_path(
            str(tmp_path), run, overwrite=False, ocr_pdfs=True, archive=archive
        )
    }

    assert results == {"doc.pdf": "OCR text", "page.html": "stored text"}
    mock_extract.assert_called_once()
    assert mock_extract.call_args.kwargs["use_ocr"] is True
    assert mock_extract.call_args.args[1]["file_extension"] == ".pdf"


@pytest.mark.django_db
def test_process_olx_path_ocr_pdfs_blank_ocr_keeps_tika_text(
    mocker, settings, tmp_path
):
    """With ocr_pdfs, a blank OCR result for an unchanged PDF is replaced by tika"""
    settings.SKIP_TIKA = False
    settings.OCR_MODEL = "test_model"
    run = LearningResourceRunFactory.create()
    static_dir = tmp_path / "static"
    static_dir.mkdir()
    (static_dir / "doc.pdf").write_bytes(b"pdf bytes")
    archive = OlxArchive(tmp_path, run.learning_resource.etl_source)
    for _, metadata in utils.documents_from_olx(archive):
        ContentFileFactory.create(
            run=run,
            key=get_edx_module_id(metadata["source_path"], run),
            archive_checksum=metadata["archive_checksum"],
            content="stored tika text",
        )
    mocker.patch("learning_resources.etl.utils.pdf_is_valid", return_value=True)
    mock_ocr = mocker.patch(
        "learning_resources.etl.utils._extract_content_with_ocr",
        return_value={"content": "   ", "content_title": ""},
    )
    mocker.patch(
        "learning_resources.etl.utils._extract_content_with_tika",
        return_value={"content": "tika text", "content_title": ""},
    )

    results = list(
        utils.process_olx_path(
            str(tmp_path), run, overwrite=False, ocr_pdfs=True, archive=archive
        )
    )

    mock_ocr.assert_called_once()
    assert [result["content"] for result in results] == ["tika text"]


def test_extract_content_ocr_uses_file_path(mocker, settings, tmp_path):
    """OCR reads the file at metadata's file_path, not olx_path/source_path"""
    settings.SKIP_TIKA = False
    settings.OCR_MODEL = "test_model"
    pdf_path = tmp_path / "unpacked" / "course" / "static" / "doc.pdf"
    pdf_path.parent.mkdir(parents=True)
    pdf_path.write_bytes(_blank_pdf())
    mock_ocr = mocker.patch(
        "learning_resources.etl.utils._pdf_to_markdown", return_value="# OCR"
    )

    result = utils._extract_content(  # noqa: SLF001
        pdf_path.read_bytes(),
        {
            "source_path": "course/static/doc.pdf",
            "file_extension": ".pdf",
            "file_path": str(pdf_path),
        },
        str(tmp_path / "unpacked" / "course"),
        "test-key",
        use_ocr=True,
    )

    assert result == {"content": "# OCR", "content_title": ""}
    mock_ocr.assert_called_once()
    assert mock_ocr.call_args.args[0] == pdf_path


@pytest.mark.parametrize(
    ("ocr_model", "pdf_bytes", "markdown", "expected"),
    [
        ("model", _blank_pdf(), "# OCR", {"content": "# OCR"}),
        (None, _blank_pdf(), "# OCR", None),
        ("model", b"", "# OCR", None),
        ("model", b"not a pdf", "# OCR", None),
        ("model", _blank_pdf(pages=3), "# OCR", None),
        ("model", _blank_pdf(), "  ", None),
        ("model", _blank_pdf(), RuntimeError("llm down"), None),
    ],
)
def test_extract_pdf_bytes_with_ocr(  # noqa: PLR0913
    mocker, settings, ocr_model, pdf_bytes, markdown, expected
):
    """In-memory PDFs are OCR'd, or None is returned for tika to take over"""
    settings.OCR_MODEL = ocr_model
    settings.OCR_PDF_MAX_PAGE_THRESHOLD = 2
    mocker.patch(
        "learning_resources.etl.utils._pdf_to_markdown",
        **(
            {"side_effect": markdown}
            if isinstance(markdown, Exception)
            else {"return_value": markdown}
        ),
    )

    assert utils.extract_pdf_bytes_with_ocr(pdf_bytes) == expected


@pytest.mark.parametrize("converted", [True, False])
def test_extract_pdf_bytes_with_ocr_saves_figures(mocker, settings, converted):
    """With its key, an in-memory PDF's figures are saved for its version"""
    settings.OCR_MODEL = "model"
    settings.OCR_SAVE_FIGURES = True
    settings.OCR_PDF_MAX_PAGE_THRESHOLD = 0
    to_markdown = mocker.patch(
        "learning_resources.etl.utils._pdf_to_markdown",
        return_value="# OCR" if converted else "",
    )
    cleanup = mocker.patch(
        "learning_resources.etl.utils._delete_unlinked_figure_versions"
    )
    utils.extract_pdf_bytes_with_ocr(_blank_pdf(), key="key", version="etag")
    folder = utils._figure_folder("key", {"archive_checksum": "etag"})  # noqa: SLF001
    assert folder.endswith("/etag")
    assert to_markdown.call_args.args[1] == folder
    if converted:
        cleanup.assert_called_once_with(folder)
    else:
        cleanup.assert_not_called()


def test_extract_pdf_bytes_with_ocr_without_key(mocker, settings):
    """Without a key, an in-memory PDF's figures are placeholders"""
    settings.OCR_MODEL = "model"
    settings.OCR_SAVE_FIGURES = True
    to_markdown = mocker.patch(
        "learning_resources.etl.utils._pdf_to_markdown", return_value="# OCR"
    )
    cleanup = mocker.patch(
        "learning_resources.etl.utils._delete_unlinked_figure_versions"
    )
    assert utils.extract_pdf_bytes_with_ocr(_blank_pdf()) == {"content": "# OCR"}
    assert to_markdown.call_args.args[1] is None
    cleanup.assert_not_called()


@pytest.mark.django_db
def test_transform_content_files_keys_colon_url_names(tmp_path, mocker):
    """A colon-named block's file is keyed by its url_name, failed or not"""
    run = LearningResourceRunFactory.create(run_id="course-v1:MITx+1+run")
    olx = tmp_path / "course"
    _colon_olx(olx)
    mocker.patch(
        "learning_resources.etl.utils._extract_content",
        side_effect=_extract_failing_for(
            "other.html", mocker.Mock(side_effect=RuntimeError("failed"))
        ),
    )
    failed_keys = []
    results = list(
        utils.transform_content_files(
            OlxArchive(olx), run, overwrite=True, failed_keys=failed_keys
        )
    )
    block = "block-v1:MITx+1+run+type@"
    ok = next(r for r in results if r["source_path"].endswith("h/ok.xml"))
    assert ok["key"] == ok["edx_module_id"] == f"{block}html+block@h:ok"
    assert failed_keys == [f"{block}html+block@h:other"]


@pytest.mark.django_db
def test_process_olx_path_keys_other_trees_by_source_path(tmp_path, mocker):
    """A tree that is not OLX, like Canvas, is keyed from source_path as before"""
    run = LearningResourceRunFactory.create()
    # a file at the root of a shallow temp dir: its folder is not in source_path
    path = tmp_path / "canvas123" / "page.html"
    mocker.patch(
        "learning_resources.etl.utils.documents_from_olx",
        return_value=[
            (
                b"<p>page</p>",
                {
                    "content_type": CONTENT_TYPE_FILE,
                    "file_extension": ".html",
                    "source_path": "/page.html",
                    "path": path,
                },
            )
        ],
    )
    mocker.patch(
        "learning_resources.etl.utils._extract_content",
        return_value={"content": "text", "content_title": ""},
    )
    [result] = utils.process_olx_path(str(tmp_path), run, overwrite=True)
    assert result["key"] == get_edx_module_id("/page.html", run)
