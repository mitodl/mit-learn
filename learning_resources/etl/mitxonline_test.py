"""Tests for MITx Online ETL functions"""

import json

# pylint: disable=redefined-outer-name
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
import requests
from responses import matchers as responses_matchers

from learning_resources.constants import (
    CURRENCY_USD,
    CertificationType,
    Format,
    LearningResourceType,
    Pace,
    PlatformType,
    RunStatus,
)
from learning_resources.etl.constants import ETLSource
from learning_resources.etl.mitxonline import (
    CMS_COURSE_PAGE_TYPE,
    CMS_PAGE_KEY,
    CMS_PROGRAM_PAGE_TYPE,
    OFFERED_BY,
    _fetch_courses_by_ids,
    _fetch_data,
    _learn_product_url_for_mitx_course,
    _learn_product_url_for_mitx_program,
    _parse_datetime,
    _transform_image,
    _transform_run,
    extract_courses,
    extract_programs,
    fetch_cms_pages,
    get_child_positions,
    get_course_ids_from_req_tree,
    get_program_ids_from_req_tree,
    is_fully_enrollable,
    parse_certificate_type,
    parse_full_description,
    parse_page_attribute,
    parse_prices,
    transform_courses,
    transform_programs,
    transform_topics,
)
from learning_resources.etl.utils import (
    generate_course_numbers_json,
    get_department_id_by_name,
    parse_certification,
    parse_string_to_int,
    strip_enrollment_modes,
)
from learning_resources.factories import (
    LearningResourceFactory,
    LearningResourceRunFactory,
)
from learning_resources.models import LearningResource
from learning_resources.serializers import (
    LearningResourceMetadataDisplaySerializer,
    LearningResourceSerializer,
)
from learning_resources.test_utils import set_up_topics
from main.test_utils import any_instance_of
from main.utils import clean_data, now_in_utc

pytestmark = pytest.mark.django_db


def _expected_course_numbers(course_data):
    """Build expected course_numbers json from a course's runs (latest run first)."""
    runs_by_recency = sorted(
        (course_run for course_run in course_data["courseruns"] if course_run),
        key=lambda course_run: (
            _parse_datetime(
                course_run.get("start_date") or course_run.get("enrollment_start")
            )
            or datetime.min.replace(tzinfo=UTC)
        ),
        reverse=True,
    )
    course_numbers = []
    for course_run in runs_by_recency:
        course_number = course_run.get("course_number")
        if course_number and course_number not in course_numbers:
            course_numbers.append(course_number)
    if not course_numbers:
        return []
    return generate_course_numbers_json(
        course_numbers[0], extra_nums=course_numbers[1:], is_ocw=False
    )


@pytest.fixture
def mock_mitxonline_programs_data():
    """Mock mitxonline data"""
    with open("./test_json/mitxonline_programs.json") as f:  # noqa: PTH123
        return json.loads(f.read())


@pytest.fixture
def mock_mitxonline_courses_data():
    """Mock mitxonline data"""
    with open("./test_json/mitxonline_courses.json") as f:  # noqa: PTH123
        return json.loads(f.read())


@pytest.fixture
def mocked_mitxonline_programs_responses(
    mocked_responses, settings, mock_mitxonline_programs_data
):
    """Mock the programs api response"""
    settings.MITX_ONLINE_PROGRAMS_API_URL = "http://localhost/test/programs/api"
    mocked_responses.add(
        mocked_responses.GET,
        settings.MITX_ONLINE_PROGRAMS_API_URL,
        json=mock_mitxonline_programs_data,
    )
    return mocked_responses


@pytest.fixture
def mocked_mitxonline_courses_responses(
    mocked_responses, settings, mock_mitxonline_courses_data
):
    """Mock the courses api response"""
    settings.MITX_ONLINE_COURSES_API_URL = "http://localhost/test/courses/api"
    mocked_responses.add(
        mocked_responses.GET,
        settings.MITX_ONLINE_COURSES_API_URL,
        json=mock_mitxonline_courses_data,
    )
    return mocked_responses


def mock_fetch_courses_by_ids(mocker, courses):
    """Mock course lookup by id while preserving the requested order."""
    courses_by_id = {course["id"]: course for course in courses}
    return mocker.patch(
        "learning_resources.etl.mitxonline._fetch_courses_by_ids",
        side_effect=lambda course_ids: [
            courses_by_id[course_id]
            for course_id in course_ids
            if course_id in courses_by_id
        ],
    )


CMS_PAGES_URL = "https://mitxonline.example.test/api/v2/pages/"


def _cms_page(readable_id, page_type=CMS_COURSE_PAGE_TYPE, **fields):
    """Build a Wagtail product page as returned by the MITx Online pages API"""
    details_key = (
        "program_details" if page_type == CMS_PROGRAM_PAGE_TYPE else "course_details"
    )
    return {
        "about": "",
        "what_you_learn": "",
        "prerequisites": "",
        "faqs": [],
        details_key: {"readable_id": readable_id},
        **fields,
    }


def _mock_cms_pages(mocked_responses, settings, page_type, pages, page_size=20):
    """Register paginated pages API responses for a page type"""
    settings.MITX_ONLINE_BASE_URL = "https://mitxonline.example.test/"
    for offset in range(0, max(len(pages), 1), page_size):
        mocked_responses.add(
            mocked_responses.GET,
            CMS_PAGES_URL,
            match=[
                responses_matchers.query_param_matcher(
                    {
                        "fields": "*",
                        "type": page_type,
                        "limit": "20",
                        "offset": str(offset),
                    }
                )
            ],
            json={
                "meta": {"total_count": len(pages)},
                "items": pages[offset : offset + page_size],
            },
        )


def test_mitxonline_extract_programs(
    mocked_mitxonline_programs_responses, mock_mitxonline_programs_data, settings
):
    """Verify that the extraction function calls the mitxonline programs API and returns the responses"""
    program = mock_mitxonline_programs_data["results"][0]
    page = _cms_page(
        program["readable_id"], CMS_PROGRAM_PAGE_TYPE, about="<p>About</p>"
    )
    _mock_cms_pages(
        mocked_mitxonline_programs_responses,
        settings,
        CMS_PROGRAM_PAGE_TYPE,
        [page],
    )
    expected = [
        {**item, CMS_PAGE_KEY: page if item is program else None}
        for item in mock_mitxonline_programs_data["results"]
    ]
    assert extract_programs() == expected


def test_mitxonline_extract_programs_disabled(settings):
    """Verify an empty list is returned if the API URL isn't set"""
    settings.MITX_ONLINE_PROGRAMS_API_URL = None
    assert extract_programs() == []


def test_mitxonline_extract_courses(
    mocked_mitxonline_courses_responses, mock_mitxonline_courses_data, settings
):
    """Verify that the extraction function calls the mitxonline courses API and returns the responses"""
    course = mock_mitxonline_courses_data["results"][0]
    page = _cms_page(course["readable_id"], about="<p>About</p>")
    _mock_cms_pages(
        mocked_mitxonline_courses_responses,
        settings,
        CMS_COURSE_PAGE_TYPE,
        [page],
    )
    expected = [
        {**item, CMS_PAGE_KEY: page if item is course else None}
        for item in mock_mitxonline_courses_data["results"]
    ]
    assert extract_courses() == expected


def test_fetch_cms_pages_paginates(mocked_responses, settings):
    """All pages are fetched 20 at a time and keyed by readable_id"""
    pages = [_cms_page(f"course-v1:MITx+{i}") for i in range(45)]
    _mock_cms_pages(mocked_responses, settings, CMS_COURSE_PAGE_TYPE, pages)

    result = fetch_cms_pages(CMS_COURSE_PAGE_TYPE)

    assert result == {page["course_details"]["readable_id"]: page for page in pages}
    assert len(mocked_responses.calls) == 3


def test_fetch_cms_pages_failure(mocked_responses, settings):
    """A failed fetch returns no pages rather than raising"""
    settings.MITX_ONLINE_BASE_URL = "https://mitxonline.example.test/"
    mocked_responses.add(mocked_responses.GET, CMS_PAGES_URL, status=500)

    assert fetch_cms_pages(CMS_PROGRAM_PAGE_TYPE) == {}


def test_fetch_cms_pages_no_base_url(settings):
    """Without a base url there is nothing to fetch"""
    settings.MITX_ONLINE_BASE_URL = None
    assert fetch_cms_pages(CMS_COURSE_PAGE_TYPE) == {}


def test_parse_full_description():
    """The product page sections are combined into markdown"""
    page = _cms_page(
        "course-v1:MITx+1",
        about='<p>About text <img src="x.png" alt=""></p>',
        what_you_learn="<ul><li>Regression</li></ul>",
        prerequisites="",
        faqs=[
            {"question": "Is it free?", "answer": "<p>Auditing is free.</p>"},
            {"question": "", "answer": "<p>dropped</p>"},
        ],
    )

    full_description = parse_full_description({CMS_PAGE_KEY: page})

    assert full_description.startswith("## About\n\nAbout text")
    assert "## What you'll learn" in full_description
    assert "Regression" in full_description
    assert "Prerequisites" not in full_description
    assert "### Is it free?\n\nAuditing is free." in full_description
    assert "dropped" not in full_description
    assert "x.png" not in full_description


@pytest.mark.parametrize(
    ("cms_page", "expected"),
    [
        ({"about": "<p>More details</p>"}, "## About\n\nMore details"),
        ({}, None),
    ],
)
def test_transform_course_full_description(
    mock_mitxonline_courses_data, cms_page, expected
):
    """full_description comes from the product page when one was fetched"""
    course = {
        **mock_mitxonline_courses_data["results"][0],
        CMS_PAGE_KEY: _cms_page("x", **cms_page),
    }
    assert transform_courses([course])[0]["full_description"] == expected


def test_transform_without_cms_page_omits_full_description(
    mock_mitxonline_courses_data,
):
    """
    Without a fetched product page the key is left out, so loading keeps the
    stored value (e.g. courses nested in a program)
    """
    course = mock_mitxonline_courses_data["results"][0]
    assert "full_description" not in transform_courses([course])[0]


def test_mitxonline_extract_courses_disabled(settings):
    """Verify an empty list is returned if the API URL isn't set"""
    settings.MITX_ONLINE_COURSES_API_URL = None
    assert extract_courses() == []


@pytest.mark.parametrize(
    ("req_tree", "expected_ids"),
    [
        ([], []),
        (
            [
                {
                    "data": {"node_type": "program_root", "course": None},
                    "id": 1,
                    "children": [
                        {
                            "data": {
                                "node_type": "operator",
                                "operator": "all_of",
                                "course": None,
                                "elective_flag": False,
                            },
                            "id": 2,
                            "children": [
                                {
                                    "data": {"node_type": "course", "course": 10},
                                    "id": 3,
                                },
                                {
                                    "data": {"node_type": "course", "course": 20},
                                    "id": 4,
                                },
                            ],
                        }
                    ],
                }
            ],
            [10, 20],
        ),
        (
            [
                {
                    "data": {"node_type": "program_root", "course": None},
                    "id": 1,
                    "children": [
                        {
                            "data": {
                                "node_type": "operator",
                                "operator": "all_of",
                                "course": None,
                                "elective_flag": False,
                                "title": "Required Courses",
                            },
                            "id": 2,
                            "children": [
                                {
                                    "data": {"node_type": "course", "course": 10},
                                    "id": 3,
                                },
                            ],
                        },
                        {
                            "data": {
                                "node_type": "operator",
                                "operator": "min_number_of",
                                "operator_value": "2",
                                "course": None,
                                "elective_flag": True,
                                "title": "Elective Courses",
                            },
                            "id": 4,
                            "children": [
                                {
                                    "data": {"node_type": "course", "course": 30},
                                    "id": 5,
                                },
                                {
                                    "data": {"node_type": "course", "course": 40},
                                    "id": 6,
                                },
                                {
                                    "data": {"node_type": "course", "course": 50},
                                    "id": 7,
                                },
                            ],
                        },
                    ],
                }
            ],
            [10, 30, 40, 50],
        ),
    ],
    ids=["empty_tree", "required_only", "required_and_electives"],
)
def test_get_course_ids_from_req_tree(req_tree, expected_ids):
    """Test that course IDs are correctly extracted from a req_tree"""
    assert get_course_ids_from_req_tree(req_tree) == expected_ids


def test_get_course_ids_from_req_tree_with_required_program():
    """Test that required_program nodes are resolved via programs_by_id"""
    programs_by_id = {
        99: {
            "id": 99,
            "req_tree": [
                {
                    "data": {"node_type": "operator", "operator": "all_of"},
                    "id": 200,
                    "children": [
                        {"data": {"node_type": "course", "course": 70}, "id": 201},
                        {"data": {"node_type": "course", "course": 80}, "id": 202},
                    ],
                }
            ],
        }
    }
    req_tree = [
        {
            "data": {"node_type": "operator", "operator": "all_of"},
            "id": 1,
            "children": [
                {"data": {"node_type": "course", "course": 10}, "id": 2},
                {
                    "data": {
                        "node_type": "program",
                        "required_program": 99,
                        "course": None,
                    },
                    "id": 3,
                },
            ],
        }
    ]
    assert get_course_ids_from_req_tree(req_tree, programs_by_id) == [10, 70, 80]


def test_get_course_ids_from_req_tree_missing_program():
    """Test that missing required_program references are gracefully skipped"""
    req_tree = [
        {
            "data": {
                "node_type": "program",
                "required_program": 999,
                "course": None,
            },
            "id": 1,
        }
    ]
    assert get_course_ids_from_req_tree(req_tree, programs_by_id={}) == []


def test_get_course_ids_from_req_tree_circular_reference():
    """Test that circular program references don't cause infinite recursion"""
    programs_by_id = {
        1: {
            "id": 1,
            "req_tree": [
                {
                    "data": {
                        "node_type": "program",
                        "required_program": 2,
                    },
                    "id": 10,
                    "children": [],
                },
                {"data": {"node_type": "course", "course": 100}, "id": 11},
            ],
        },
        2: {
            "id": 2,
            "req_tree": [
                {
                    "data": {
                        "node_type": "program",
                        "required_program": 1,
                    },
                    "id": 20,
                    "children": [],
                },
                {"data": {"node_type": "course", "course": 200}, "id": 21},
            ],
        },
    }
    result = get_course_ids_from_req_tree(programs_by_id[1]["req_tree"], programs_by_id)
    assert set(result) == {100, 200}


def test_get_course_ids_from_req_tree_deduplicates():
    """Test that duplicate course IDs are deduplicated"""
    req_tree = [
        {
            "data": {"node_type": "operator", "operator": "all_of"},
            "id": 1,
            "children": [
                {"data": {"node_type": "course", "course": 10}, "id": 2},
                {"data": {"node_type": "course", "course": 10}, "id": 3},
                {"data": {"node_type": "course", "course": 20}, "id": 4},
            ],
        }
    ]
    assert get_course_ids_from_req_tree(req_tree) == [10, 20]


def test_get_course_ids_from_req_tree_display_mode_course():
    """Test that child programs with display_mode='course' are not recursed into."""
    programs_by_id = {
        50: {
            "display_mode": "course",
            "req_tree": [
                {
                    "data": {"node_type": "course", "course": 300},
                    "id": 10,
                },
                {
                    "data": {"node_type": "course", "course": 400},
                    "id": 11,
                },
            ],
        },
        60: {
            "display_mode": "program",
            "req_tree": [
                {
                    "data": {"node_type": "course", "course": 500},
                    "id": 12,
                },
            ],
        },
    }
    req_tree = [
        {
            "data": {"node_type": "operator", "operator": "all_of"},
            "id": 1,
            "children": [
                {"data": {"node_type": "course", "course": 10}, "id": 2},
                {
                    "data": {"node_type": "program", "required_program": 50},
                    "id": 3,
                },
                {
                    "data": {"node_type": "program", "required_program": 60},
                    "id": 4,
                },
            ],
        }
    ]
    result = get_course_ids_from_req_tree(req_tree, programs_by_id)
    assert result == [10, 500]


def test_get_child_positions_interleaves_courses_and_display_mode_course_programs():
    """Courses and display_mode="course" sub-programs share PROGRAM_COURSES slots in req_tree traversal order."""
    programs_by_id = {
        36: {"display_mode": "course", "req_tree": []},
        37: {"display_mode": "course", "req_tree": []},
    }
    req_tree = [
        {
            "data": {"node_type": "operator", "operator": "all_of"},
            "id": 1,
            "children": [
                {
                    "data": {"node_type": "program", "required_program": 36},
                    "id": 2,
                },
                {
                    "data": {"node_type": "program", "required_program": 37},
                    "id": 3,
                },
                {"data": {"node_type": "course", "course": 159}, "id": 4},
                {"data": {"node_type": "course", "course": 152}, "id": 5},
            ],
        }
    ]
    assert get_child_positions(req_tree, programs_by_id) == {
        ("program", 36): 0,
        ("program", 37): 1,
        ("course", 159): 2,
        ("course", 152): 3,
    }


def test_get_child_positions_recurses_through_display_mode_program():
    """A display_mode="program" child's req_tree is expanded inline; the program itself takes no slot."""
    programs_by_id = {
        50: {
            "display_mode": "program",
            "req_tree": [
                {"data": {"node_type": "course", "course": 600}, "id": 100},
                {"data": {"node_type": "course", "course": 601}, "id": 101},
            ],
        },
    }
    req_tree = [
        {"data": {"node_type": "course", "course": 10}, "id": 1},
        {
            "data": {"node_type": "program", "required_program": 50},
            "id": 2,
        },
        {"data": {"node_type": "course", "course": 20}, "id": 3},
    ]
    assert get_child_positions(req_tree, programs_by_id) == {
        ("course", 10): 0,
        ("course", 600): 1,
        ("course", 601): 2,
        ("course", 20): 3,
    }


def test_get_child_positions_handles_circular_reference():
    """Circular program references must not loop infinitely."""
    programs_by_id = {
        1: {
            "display_mode": "program",
            "req_tree": [
                {"data": {"node_type": "program", "required_program": 2}, "id": 10},
                {"data": {"node_type": "course", "course": 100}, "id": 11},
            ],
        },
        2: {
            "display_mode": "program",
            "req_tree": [
                {"data": {"node_type": "program", "required_program": 1}, "id": 20},
                {"data": {"node_type": "course", "course": 200}, "id": 21},
            ],
        },
    }
    positions = get_child_positions(programs_by_id[1]["req_tree"], programs_by_id)
    assert set(positions.keys()) == {("course", 100), ("course", 200)}


def test_get_child_positions_skips_program_nodes_without_programs_by_id():
    """Program nodes are ignored if programs_by_id is None or empty."""
    req_tree = [
        {"data": {"node_type": "course", "course": 10}, "id": 1},
        {"data": {"node_type": "program", "required_program": 999}, "id": 2},
    ]
    assert get_child_positions(req_tree, None) == {("course", 10): 0}
    assert get_child_positions(req_tree, {}) == {("course", 10): 0}


def test_transform_programs_stamps_position_on_child_programs(mocker, settings):
    """Only display_mode="course" sub-programs get a stamped position."""
    settings.MITX_ONLINE_BASE_URL = "https://mitxonline.mit.edu"
    settings.APP_BASE_URL = "https://learn.example.test/"
    mocker.patch(
        "learning_resources.etl.mitxonline._fetch_courses_by_ids",
        return_value=[],
    )
    with open("./test_json/mitxonline_child_program_positions.json") as f:  # noqa: PTH123
        programs = json.load(f)

    result = list(transform_programs(programs))
    parent = next(p for p in result if p["readable_id"] == "parent")
    by_readable = {cp["readable_id"]: cp for cp in parent["child_programs"]}
    assert by_readable["child-as-course"]["position"] == 1
    assert by_readable["child-as-program"]["position"] is None


@pytest.mark.parametrize(
    ("req_tree", "expected_ids"),
    [
        ([], []),
        (
            [
                {
                    "data": {"node_type": "operator", "operator": "all_of"},
                    "id": 1,
                    "children": [
                        {"data": {"node_type": "course", "course": 10}, "id": 2},
                        {
                            "data": {
                                "node_type": "program",
                                "required_program": 99,
                            },
                            "id": 3,
                        },
                        {
                            "data": {
                                "node_type": "program",
                                "required_program": 100,
                            },
                            "id": 4,
                        },
                    ],
                }
            ],
            [99, 100],
        ),
    ],
    ids=["empty_tree", "programs_in_tree"],
)
def test_get_program_ids_from_req_tree(req_tree, expected_ids):
    """Test that program IDs are correctly extracted from a req_tree"""
    assert get_program_ids_from_req_tree(req_tree) == expected_ids


def test_get_program_ids_from_req_tree_deduplicates():
    """Test that duplicate program IDs are deduplicated across sections"""
    req_tree = [
        {
            "data": {"node_type": "operator", "operator": "all_of"},
            "id": 1,
            "children": [
                {
                    "data": {"node_type": "program", "required_program": 99},
                    "id": 2,
                },
                {
                    "data": {"node_type": "program", "required_program": 100},
                    "id": 3,
                },
            ],
        },
        {
            "data": {"node_type": "operator", "operator": "min_number_of"},
            "id": 4,
            "children": [
                {
                    "data": {"node_type": "program", "required_program": 99},
                    "id": 5,
                },
            ],
        },
    ]
    assert get_program_ids_from_req_tree(req_tree) == [99, 100]


def test_get_program_ids_from_req_tree_deduplicates_nested():
    """Test that duplicate program IDs are deduplicated across nesting depths"""
    req_tree = [
        {
            "data": {"node_type": "program", "required_program": 50},
            "id": 1,
            "children": [
                {
                    "data": {"node_type": "program", "required_program": 60},
                    "id": 2,
                    "children": [
                        {
                            "data": {
                                "node_type": "program",
                                "required_program": 50,
                            },
                            "id": 3,
                        },
                    ],
                },
            ],
        },
    ]
    assert get_program_ids_from_req_tree(req_tree) == [50, 60]


def test_transform_programs_logs_warning_for_missing_child_program(mocker, settings):
    """transform_programs should warn when req_tree references unknown program ids."""
    set_up_topics(is_mitx=True)
    settings.MITX_ONLINE_BASE_URL = "https://mitxonline.mit.edu"

    programs = [
        {
            "id": 1,
            "readable_id": "parent-program",
            "title": "Parent Program",
            "availability": "anytime",
            "enrollment_modes": [],
            "req_tree": [
                {
                    "id": 10,
                    "data": {
                        "node_type": "program",
                        "required_program": 999,
                    },
                    "children": [],
                }
            ],
            "page": {
                "page_url": "/programs/parent-program",
                "live": True,
                "description": "Parent program description",
            },
            "topics": [],
            "departments": [],
            "certificate_type": None,
        }
    ]

    mocker.patch(
        "learning_resources.etl.mitxonline._fetch_courses_by_ids", return_value=[]
    )
    mock_log_warning = mocker.patch("learning_resources.etl.mitxonline.log.warning")

    transformed = list(transform_programs(programs))

    assert len(transformed) == 1
    assert transformed[0]["child_programs"] == []
    mock_log_warning.assert_called_once_with(
        "Program %s references missing child program id=%s in req_tree",
        "parent-program",
        999,
    )


def test_mitxonline_transform_programs(
    mock_mitxonline_programs_data, mock_mitxonline_courses_data, mocker, settings
):
    """Test that mitxonline program data is correctly transformed into our normalized structure"""
    set_up_topics(is_mitx=True)

    # Mock now_in_utc to return a date before the test data's end dates
    mock_now = datetime(2023, 1, 1, tzinfo=UTC)
    mocker.patch("learning_resources.etl.mitxonline.now_in_utc", return_value=mock_now)

    settings.MITX_ONLINE_PROGRAMS_API_URL = "http://localhost/test/programs/api"
    settings.MITX_ONLINE_COURSES_API_URL = "http://localhost/test/courses/api"
    settings.APP_BASE_URL = "https://learn.example.test/"
    mock_fetch_courses_by_ids(mocker, mock_mitxonline_courses_data["results"])

    result = transform_programs(mock_mitxonline_programs_data["results"])
    expected = []
    programs_by_id = {p["id"]: p for p in mock_mitxonline_programs_data["results"]}
    courses_by_id = {c["id"]: c for c in mock_mitxonline_courses_data["results"]}
    for program_data in mock_mitxonline_programs_data["results"]:
        program_course_ids = get_course_ids_from_req_tree(
            program_data.get("req_tree", []), programs_by_id
        )
        expected_courses = []
        for cid in program_course_ids:
            course_data = courses_by_id.get(cid)
            if course_data is None or "PROCTORED EXAM" in course_data["title"]:
                continue
            has_course_product_page = bool(
                parse_page_attribute(course_data, "page_url")
            )
            runs = [
                _transform_run(course_run, course_data)
                for course_run in course_data["courseruns"]
            ]
            has_certification = parse_certification(OFFERED_BY["code"], runs)
            strip_enrollment_modes(runs)
            expected_courses.append(
                {
                    "readable_id": course_data["readable_id"],
                    "offered_by": OFFERED_BY,
                    "platform": PlatformType.mitxonline.name,
                    "resource_type": LearningResourceType.course.name,
                    "professional": False,
                    "etl_source": ETLSource.mitxonline.value,
                    "force_ingest": course_data.get(
                        "ingest_content_files_for_ai", False
                    ),
                    "departments": [
                        get_department_id_by_name(course_data["departments"][0]["name"])
                    ],
                    "title": course_data["title"],
                    "image": _transform_image(course_data),
                    "description": clean_data(
                        course_data.get("page", {}).get("description", None)
                    ),
                    "published": bool(
                        course_data.get("page", {}).get("page_url", None)
                        and course_data.get("page", {}).get("live", None)
                        and len(
                            [
                                run
                                for run in course_data["courseruns"]
                                if run["is_enrollable"]
                            ]
                        )
                        > 0
                        and course_data.get("include_in_learn_catalog", False)
                    ),
                    "certification": has_certification,
                    "certification_type": parse_certificate_type(
                        course_data["certificate_type"]
                    )
                    if has_certification
                    else CertificationType.none.name,
                    "url": (
                        f"{settings.APP_BASE_URL.rstrip('/')}/courses/{course_data['readable_id']}"
                        if has_course_product_page
                        else None
                    ),
                    "availability": course_data["availability"],
                    "format": [Format.asynchronous.name],
                    "pace": [Pace.instructor_paced.name],
                    "topics": transform_topics(
                        course_data["topics"], OFFERED_BY["code"]
                    ),
                    "runs": runs,
                    "course": {"course_numbers": _expected_course_numbers(course_data)},
                    "position": len(expected_courses),
                }
            )
        has_program_product_page = bool(parse_page_attribute(program_data, "page_url"))
        expected_program_url = (
            f"{settings.APP_BASE_URL.rstrip('/')}/courses/p/{program_data['readable_id']}"
            if (
                has_program_product_page
                and program_data.get("display_mode") == "course"
            )
            else (
                f"{settings.APP_BASE_URL.rstrip('/')}/programs/{program_data['readable_id']}"
                if has_program_product_page
                else None
            )
        )
        expected_pace = sorted({p for c in expected_courses for p in c["pace"]})
        expected.append(
            {
                "readable_id": program_data["readable_id"],
                "title": program_data["title"],
                "offered_by": OFFERED_BY,
                "etl_source": ETLSource.mitxonline.name,
                "platform": PlatformType.mitxonline.name,
                "resource_type": LearningResourceType.program.name,
                "resource_category": LearningResourceType.course.value
                if program_data.get("display_mode") == "course"
                else LearningResourceType.program.value,
                "departments": [
                    get_department_id_by_name(program_data["departments"][0]["name"])
                ]
                if program_data["departments"]
                else [],
                "professional": False,
                "certification": program_data.get("certificate_type") is not None,
                "certification_type": parse_certificate_type(
                    program_data["certificate_type"]
                ),
                "image": _transform_image(program_data),
                "description": clean_data(
                    program_data.get("page", {}).get("description", None)
                ),
                "published": bool(
                    program_data.get("page", {}).get("page_url", None) is not None
                    and program_data.get("page", {}).get("live", None)
                    and program_data.get("page", {}).get(
                        "include_in_learn_catalog", False
                    )
                ),
                "url": expected_program_url,
                "availability": program_data["availability"],
                "topics": transform_topics(program_data["topics"], OFFERED_BY["code"]),
                "format": [Format.asynchronous.name],
                "pace": expected_pace,
                "runs": [
                    {
                        "run_id": program_data["readable_id"],
                        "start_date": any_instance_of(datetime, type(None)),
                        "end_date": any_instance_of(datetime, type(None)),
                        "enrollment_start": any_instance_of(datetime, type(None)),
                        "enrollment_end": any_instance_of(datetime, type(None)),
                        "published": bool(
                            program_data.get("page", {}).get("page_url", None)
                            is not None
                        ),
                        "prices": parse_prices(
                            program_data,
                            program_data.get("enrollment_modes", []),
                            fully_enrollable=True,
                        ),
                        "image": _transform_image(program_data),
                        "title": program_data["title"],
                        "description": clean_data(
                            program_data.get("page", {}).get("description", None)
                        ),
                        "url": expected_program_url,
                        "status": RunStatus.current.value
                        if has_program_product_page
                        else RunStatus.archived.value,
                        "availability": program_data["availability"],
                        "format": [Format.asynchronous.name],
                        "pace": expected_pace,
                        "duration": program_data.get("duration") or "",
                        "time_commitment": program_data.get("time_commitment") or "",
                        "min_weeks": program_data.get("min_weeks"),
                        "max_weeks": program_data.get("max_weeks"),
                        "min_weekly_hours": parse_string_to_int(
                            program_data.get("min_weekly_hours")
                        ),
                        "max_weekly_hours": parse_string_to_int(
                            program_data.get("max_weekly_hours")
                        ),
                    }
                ],
                "courses": expected_courses,
                "child_programs": [],
            }
        )
    result = sorted(result, key=lambda x: x["readable_id"])
    expected = sorted(expected, key=lambda x: x["readable_id"])
    assert result == expected


def test_mitxonline_transform_courses(mock_mitxonline_courses_data, mocker, settings):
    """Test that mitxonline courses data is correctly transformed into our normalized structure"""
    set_up_topics(is_mitx=True)

    # Mock now_in_utc to return a date before the test data's end dates
    mock_now = datetime(2023, 1, 1, tzinfo=UTC)
    mocker.patch("learning_resources.etl.mitxonline.now_in_utc", return_value=mock_now)
    settings.APP_BASE_URL = "https://learn.example.test/"

    result = transform_courses(mock_mitxonline_courses_data["results"])
    expected = []
    for course_data in mock_mitxonline_courses_data["results"]:
        if "PROCTORED EXAM" in course_data["title"]:
            continue
        has_course_product_page = bool(parse_page_attribute(course_data, "page_url"))
        runs = [
            _transform_run(course_run, course_data)
            for course_run in course_data["courseruns"]
        ]
        has_certification = parse_certification(OFFERED_BY["code"], runs)
        strip_enrollment_modes(runs)
        expected.append(
            {
                "readable_id": course_data["readable_id"],
                "platform": PlatformType.mitxonline.name,
                "etl_source": ETLSource.mitxonline.name,
                "force_ingest": course_data.get("ingest_content_files_for_ai", False),
                "resource_type": LearningResourceType.course.name,
                "departments": [
                    get_department_id_by_name(course_data["departments"][0]["name"])
                ],
                "title": course_data["title"],
                "image": _transform_image(course_data),
                "description": clean_data(
                    course_data.get("page", {}).get("description", None)
                ),
                "offered_by": OFFERED_BY,
                "published": bool(
                    course_data.get("page", {}).get("page_url", None)
                    and course_data.get("page", {}).get("live", None)
                    and len(
                        [
                            run
                            for run in course_data["courseruns"]
                            if run["is_enrollable"]
                        ]
                    )
                    > 0
                    and course_data.get("include_in_learn_catalog", False)
                ),
                "professional": False,
                "certification": has_certification,
                "certification_type": parse_certificate_type(
                    course_data["certificate_type"]
                )
                if has_certification
                else CertificationType.none.name,
                "topics": transform_topics(course_data["topics"], OFFERED_BY["code"]),
                "url": (
                    f"{settings.APP_BASE_URL.rstrip('/')}/courses/{course_data['readable_id']}"
                    if has_course_product_page
                    else None
                ),
                "runs": runs,
                "course": {"course_numbers": _expected_course_numbers(course_data)},
                "availability": course_data["availability"],
                "format": [Format.asynchronous.name],
                "pace": [Pace.instructor_paced.name],
            }
        )
    assert expected == result


@pytest.mark.parametrize(
    ("readable_id", "has_product_page", "expected"),
    [
        (
            "course-v1:MITx+1+2T2025",
            True,
            "https://learn.example.test/courses/course-v1:MITx+1+2T2025",
        ),
        ("course-v1:MITx+1+2T2025", False, None),
        (None, True, None),
    ],
)
def test_learn_product_url_for_mitx_course(
    settings, readable_id, has_product_page, expected
):
    """Test Learn URL mapping for MITx Online courses."""
    settings.APP_BASE_URL = "https://learn.example.test/"
    assert (
        _learn_product_url_for_mitx_course(
            readable_id, has_product_page=has_product_page
        )
        == expected
    )


@pytest.mark.parametrize(
    ("readable_id", "display_mode", "has_product_page", "expected"),
    [
        (
            "program-v1:MITx+abc",
            "course",
            True,
            "https://learn.example.test/courses/p/program-v1:MITx+abc",
        ),
        (
            "program-v1:MITx+abc",
            "certificate",
            True,
            "https://learn.example.test/programs/program-v1:MITx+abc",
        ),
        (
            "program-v1:MITx+abc",
            None,
            True,
            "https://learn.example.test/programs/program-v1:MITx+abc",
        ),
        ("program-v1:MITx+abc", "course", False, None),
        (None, "course", True, None),
    ],
)
def test_learn_product_url_for_mitx_program(
    settings, readable_id, display_mode, has_product_page, expected
):
    """Test Learn URL mapping for MITx Online programs."""
    settings.APP_BASE_URL = "https://learn.example.test/"
    assert (
        _learn_product_url_for_mitx_program(
            readable_id, display_mode, has_product_page=has_product_page
        )
        == expected
    )


@pytest.mark.parametrize("include_in_learn_catalog", [True, False, None])
def test_mitxonline_transform_courses_not_in_catalog(
    mock_mitxonline_courses_data, mocker, include_in_learn_catalog
):
    """Test that a course with include_in_learn_catalog=False/None is not published"""
    mock_now = datetime(2023, 1, 1, tzinfo=UTC)
    mocker.patch("learning_resources.etl.mitxonline.now_in_utc", return_value=mock_now)

    # Use only the first course and set include_in_learn_catalog to False/None
    course = mock_mitxonline_courses_data["results"][0]
    course["include_in_learn_catalog"] = include_in_learn_catalog
    # Ensure all other publish conditions are met
    assert course["page"]["page_url"]
    assert course["page"]["live"]
    assert any(run["is_enrollable"] for run in course["courseruns"])

    result = transform_courses([course])
    assert result[0]["published"] is bool(include_in_learn_catalog)


@pytest.mark.parametrize("include_in_learn_catalog", [True, False, None])
def test_mitxonline_transform_programs_not_in_catalog(
    mock_mitxonline_programs_data,
    mock_mitxonline_courses_data,
    settings,
    mocker,
    include_in_learn_catalog,
):
    """Program published mirrors bool(include_in_learn_catalog) when other publish conditions are met."""
    set_up_topics(is_mitx=True)
    settings.MITX_ONLINE_COURSES_API_URL = "http://localhost/test/courses/api"
    mock_now = datetime(2023, 1, 1, tzinfo=UTC)
    mocker.patch("learning_resources.etl.mitxonline.now_in_utc", return_value=mock_now)
    mock_fetch_courses_by_ids(mocker, mock_mitxonline_courses_data["results"])

    # Use only the first program and set include_in_learn_catalog to True/False/None
    program = mock_mitxonline_programs_data["results"][0]
    program["page"]["include_in_learn_catalog"] = include_in_learn_catalog
    # Ensure all other publish conditions are met
    program["page"]["page_url"] = "/programs/test-program/"
    program["page"]["live"] = True

    result = list(transform_programs([program]))
    assert result[0]["published"] is bool(include_in_learn_catalog)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("start_dt", "enrollment_dt", "expected_dt"),
    [
        (None, "2023-03-01 14:00:00+00:00", "2023-03-01 14:00:00+00:00"),
        ("2023-03-01 14:00:00+00:00", None, "2023-03-01 14:00:00+00:00"),
        (
            "2023-03-01 14:00:00+00:00",
            "2023-03-01 14:00:00+00:00",
            "2023-03-01 14:00:00+00:00",
        ),
        (None, None, None),
    ],
)
def test_course_run_start_date_value(
    mock_mitxonline_courses_data,
    mock_mitxonline_programs_data,
    start_dt,
    enrollment_dt,
    expected_dt,
):
    """Test that the start date value is correctly determined for course runs"""
    results = [
        result
        for result in mock_mitxonline_courses_data["results"]
        if "PROCTORED" not in result["title"]
    ]
    results[0]["courseruns"][0]["start_date"] = start_dt
    results[0]["courseruns"][0]["enrollment_start"] = enrollment_dt
    transformed_courses = transform_courses(results)
    assert transformed_courses[0]["runs"][0]["start_date"] == _parse_datetime(
        expected_dt
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("start_dt", "enrollment_dt", "expected_dt"),
    [
        (None, "2019-02-20T15:00:00", "2019-02-20T15:00:00"),
        ("2024-02-20T15:00:00", None, "2024-02-20T15:00:00"),
        ("2023-02-20T15:00:00", "2024-02-20T15:00:00", "2023-02-20T15:00:00"),
        (None, None, None),
    ],
)
def test_program_run_start_date_value(  # noqa: PLR0913
    mocker,
    mock_mitxonline_programs_data,
    mock_mitxonline_courses_data,
    start_dt,
    enrollment_dt,
    expected_dt,
):
    """Test that the start date value is correctly determined for program runs"""
    mock_fetch_courses_by_ids(mocker, mock_mitxonline_courses_data["results"])

    mock_mitxonline_programs_data["results"][0]["start_date"] = start_dt
    mock_mitxonline_programs_data["results"][0]["enrollment_start"] = enrollment_dt

    transformed_programs = list(
        transform_programs(mock_mitxonline_programs_data["results"])
    )

    assert transformed_programs[0]["runs"][0]["start_date"] == _parse_datetime(
        expected_dt
    )


@pytest.mark.parametrize(
    ("min_price", "max_price", "mode_data", "fully_enrollable", "expected"),
    [
        # Both modes: verified prices + free for audit (deduplicated, sorted)
        (
            100,
            1000,
            [{"mode_slug": "verified"}, {"mode_slug": "audit"}],
            True,
            [0, 100, 1000],
        ),
        (
            None,
            100,
            [{"mode_slug": "verified"}, {"mode_slug": "audit"}],
            True,
            [0, 100],
        ),
        (
            9.99,
            None,
            [{"mode_slug": "verified"}, {"mode_slug": "audit"}],
            True,
            [0, 9.99],
        ),
        # Audit only: free only (no verified prices)
        (100, 1000, [{"mode_slug": "audit"}], True, [0]),
        (99.99, 3000, [{"mode_slug": "audit"}], True, [0]),
        # Verified only: verified prices, no free
        (100, 1000, [{"mode_slug": "verified"}], True, [100, 1000]),
        # No modes: fallback to free
        (100, 1000, [], True, [0]),
        # Not fully enrollable: always free
        (100, 1000, [{"mode_slug": "verified"}, {"mode_slug": "audit"}], False, [0]),
        (100, 1000, [{"mode_slug": "audit"}], False, [0]),
        # No prices set: always free regardless of modes
        (None, None, [{"mode_slug": "audit"}], True, [0]),
        (None, None, [{"mode_slug": "verified"}], True, [0]),
    ],
)
def test_parse_prices(min_price, max_price, mode_data, fully_enrollable, expected):
    """Test that the prices are correctly parsed from the parent data"""
    program_data = {"min_price": min_price, "max_price": max_price}
    assert parse_prices(program_data, mode_data, fully_enrollable=fully_enrollable) == [
        {"amount": float(price), "currency": CURRENCY_USD} for price in expected
    ]


@pytest.mark.parametrize(
    ("enrollment_modes", "expected_prices"),
    [
        # Both modes: verified prices + free audit price (deduplicated, sorted)
        (
            [{"mode_slug": "verified"}, {"mode_slug": "audit"}],
            [0, 100, 200],
        ),
        # Audit only: free only
        (
            [{"mode_slug": "audit"}],
            [0],
        ),
        # Verified only: verified prices, no free
        (
            [{"mode_slug": "verified"}],
            [100, 200],
        ),
        # No modes: free only
        (
            [],
            [0],
        ),
    ],
)
def test_transform_run_prices_by_enrollment_mode(
    mocker, enrollment_modes, expected_prices
):
    """Test that run prices reflect enrollment modes correctly"""
    mock_now = datetime(2023, 1, 1, tzinfo=UTC)
    mocker.patch("learning_resources.etl.mitxonline.now_in_utc", return_value=mock_now)

    course = {
        "min_price": 100,
        "max_price": 200,
        "page": {
            "page_url": "/courses/test/",
            "live": True,
            "description": "Test",
            "feature_image_src": None,
            "instructors": [],
        },
        "availability": "dated",
        "duration": "",
        "time_commitment": "",
        "min_weeks": None,
        "max_weeks": None,
        "min_weekly_hours": None,
        "max_weekly_hours": None,
    }
    run = {
        "title": "Test Run",
        "courseware_id": "course-v1:MITxT+TEST+1T2024",
        "start_date": "2024-01-01T00:00:00Z",
        "end_date": "2024-06-01T00:00:00Z",
        "enrollment_start": "2023-12-01T00:00:00Z",
        "enrollment_end": "2024-05-01T00:00:00Z",
        "is_enrollable": True,
        "is_self_paced": False,
        "enrollment_modes": enrollment_modes,
        "page": {},
    }
    result = _transform_run(run, course)
    assert result["prices"] == [
        {"amount": float(p), "currency": CURRENCY_USD} for p in expected_prices
    ]


def test_transform_run_prices_not_fully_enrollable(mocker):
    """Test that non-enrollable runs always get free-only prices regardless of modes"""
    mock_now = datetime(2023, 1, 1, tzinfo=UTC)
    mocker.patch("learning_resources.etl.mitxonline.now_in_utc", return_value=mock_now)

    course = {
        "min_price": 100,
        "max_price": 200,
        "page": {
            "page_url": "/courses/test/",
            "live": True,
            "description": "Test",
            "feature_image_src": None,
            "instructors": [],
        },
        "availability": "dated",
        "duration": "",
        "time_commitment": "",
        "min_weeks": None,
        "max_weeks": None,
        "min_weekly_hours": None,
        "max_weekly_hours": None,
    }
    free_price = [{"amount": 0.0, "currency": CURRENCY_USD}]
    for modes in (
        [{"mode_slug": "verified"}, {"mode_slug": "audit"}],
        [{"mode_slug": "audit"}],
        [{"mode_slug": "verified"}],
        [],
    ):
        run = {
            "title": "Test Run",
            "courseware_id": "course-v1:MITxT+TEST+1T2024",
            "start_date": "2024-01-01T00:00:00Z",
            "end_date": "2024-06-01T00:00:00Z",
            "enrollment_start": "2023-12-01T00:00:00Z",
            "enrollment_end": "2024-05-01T00:00:00Z",
            "is_enrollable": False,
            "is_self_paced": False,
            "enrollment_modes": modes,
            "page": {},
        }
        result = _transform_run(run, course)
        assert result["prices"] == free_price, (
            f"Expected free-only prices for non-enrollable run with modes {modes}"
        )


@pytest.mark.parametrize("b2b_only", [True, False])
def test_transform_run_published_unless_b2b_only(mocker, b2b_only):
    """Contract-only runs are never published; public runs in a contract are."""
    mock_now = datetime(2023, 1, 1, tzinfo=UTC)
    mocker.patch("learning_resources.etl.mitxonline.now_in_utc", return_value=mock_now)
    course = {
        "min_price": 100,
        "max_price": 200,
        "page": {
            "page_url": "/courses/test/",
            "live": True,
            "description": "Test",
            "feature_image_src": None,
            "instructors": [],
        },
        "availability": "dated",
        "duration": "",
        "time_commitment": "",
        "min_weeks": None,
        "max_weeks": None,
        "min_weekly_hours": None,
        "max_weekly_hours": None,
    }
    run = {
        "title": "B2B Run",
        "courseware_id": "course-v1:MITxT+TEST+B2B",
        "start_date": "2024-01-01T00:00:00Z",
        "end_date": "2024-06-01T00:00:00Z",
        "enrollment_start": "2023-12-01T00:00:00Z",
        "enrollment_end": "2024-05-01T00:00:00Z",
        "is_enrollable": True,
        "is_self_paced": False,
        "enrollment_modes": [{"mode_slug": "verified"}],
        "b2b_contract": 123,
        "b2b_only": b2b_only,
        "page": {},
    }

    result = _transform_run(run, course)

    assert result["b2b_only"] is b2b_only
    assert result["is_variant"] is b2b_only
    assert result["published"] is not b2b_only


def test_transform_run_with_non_default_variant_is_unpublished(mocker):
    """Non-default language variant runs should never be published."""
    mock_now = datetime(2023, 1, 1, tzinfo=UTC)
    mocker.patch("learning_resources.etl.mitxonline.now_in_utc", return_value=mock_now)
    course = {
        "min_price": 100,
        "max_price": 200,
        "page": {
            "page_url": "/courses/test/",
            "live": True,
            "description": "Test",
            "feature_image_src": None,
            "instructors": [],
        },
        "availability": "dated",
        "duration": "",
        "time_commitment": "",
        "min_weeks": None,
        "max_weeks": None,
        "min_weekly_hours": None,
        "max_weekly_hours": None,
    }
    run = {
        "title": "French Variant",
        "courseware_id": "course-v1:MITxT+TEST+FR",
        "start_date": "2024-01-01T00:00:00Z",
        "end_date": "2024-06-01T00:00:00Z",
        "enrollment_start": "2023-12-01T00:00:00Z",
        "enrollment_end": "2024-05-01T00:00:00Z",
        "is_enrollable": True,
        "is_self_paced": False,
        "enrollment_modes": [{"mode_slug": "verified"}],
        "language": "fr",
        "possible_variant_sets": [
            {"language": "en", "active": True, "default_variant": True},
            {"language": "fr", "active": True, "default_variant": False},
        ],
        "page": {},
    }

    result = _transform_run(run, course)

    assert result["b2b_only"] is False
    assert result["is_variant"] is True
    assert result["published"] is False


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        (None, None),
        ("", None),
        ("en", None),
        ("el", ["el"]),
        ("zh_HANS", ["zh_HANS"]),
    ],
)
def test_transform_run_languages(language, expected):
    """A run's languages are its MITx Online language, left blank for English"""
    course = {
        "page": {"page_url": "/courses/test/", "live": True, "instructors": []},
    }
    run = {
        "title": "Run",
        "courseware_id": "course-v1:MITxT+TEST+1T2026",
        "start_date": "2024-01-01T00:00:00Z",
        "end_date": None,
        "enrollment_start": None,
        "enrollment_end": None,
        "enrollment_modes": [],
        "page": {},
    }
    if language is not None:
        run["language"] = language

    assert _transform_run(run, course)["languages"] == expected


def test_course_with_english_and_greek_runs_lists_both_languages():
    """
    A course with a published English run and a published Greek run lists
    both languages, and its best run is the English one
    """
    now = now_in_utc()
    course = {
        "readable_id": "course-v1:MITxT+TEST",
        "page": {"page_url": "/courses/test/", "live": True, "instructors": []},
    }
    resource = LearningResourceFactory.create(
        resource_type=LearningResourceType.course.name
    )
    resource.runs.all().delete()

    runs = {}
    # The Greek run starts first, so it would be the best run on dates alone
    for language, starts_in_days in [("el", 1), ("en", 10)]:
        run_data = _transform_run(
            {
                "title": f"Run in {language}",
                "courseware_id": f"course-v1:MITxT+TEST+1T2027_{language}",
                "start_date": (now + timedelta(days=starts_in_days)).isoformat(),
                "end_date": (now + timedelta(days=starts_in_days + 90)).isoformat(),
                "enrollment_start": (now - timedelta(days=1)).isoformat(),
                "enrollment_end": (now + timedelta(days=30)).isoformat(),
                "is_enrollable": True,
                "enrollment_modes": [],
                "language": language,
                "page": {},
            },
            course,
        )
        assert run_data["published"] is True
        runs[language] = LearningResourceRunFactory.create(
            learning_resource=resource,
            **{
                field: run_data[field]
                for field in (
                    "run_id",
                    "published",
                    "is_variant",
                    "languages",
                    "start_date",
                    "end_date",
                    "enrollment_start",
                    "enrollment_end",
                )
            },
        )

    resource = LearningResource.objects.get(id=resource.id)
    metadata = LearningResourceMetadataDisplaySerializer(
        LearningResourceSerializer(resource).data
    ).data

    assert metadata["languages"] == ["el", "en"]
    assert resource.best_run == runs["en"]


@pytest.mark.parametrize(
    ("cert_type", "expected_cert_type", "error"),
    [
        ("Certificate of Completion", CertificationType.completion.name, False),
        ("MicroMasters Credential", CertificationType.micromasters.name, False),
        ("Pro Cert", CertificationType.completion.name, True),
    ],
)
def test_parse_certificate_type(mocker, cert_type, expected_cert_type, error):
    """Test that the certificate type is correctly parsed"""
    mock_log = mocker.patch("learning_resources.etl.mitxonline.log.error")
    assert parse_certificate_type(cert_type) == expected_cert_type
    assert mock_log.call_count == (1 if error else 0)


@pytest.mark.parametrize(
    ("mock_responses", "expected_results"),
    [
        (
            [
                {
                    "results": [{"id": 1, "name": "Course 1"}],
                    "next": "http://localhost/api/courses?page=2",
                },
                {
                    "results": [{"id": 2, "name": "Course 2"}],
                    "next": None,
                },
            ],
            [{"id": 1, "name": "Course 1"}, {"id": 2, "name": "Course 2"}],
        ),
        (
            [
                {
                    "results": [
                        {"id": 1, "name": "Course 1"},
                        {"id": 3, "name": "Course 3"},
                    ],
                    "next": "http://localhost/api/courses?page=2",
                },
                {
                    "results": [
                        {"id": 4, "name": "Course 4"},
                        {"id": 5, "name": "Course 5"},
                    ],
                    "next": "http://localhost/api/courses?page=3",
                },
                {
                    "results": [{"id": 2, "name": "Course 2"}],
                    "next": None,
                },
            ],
            [
                {"id": 1, "name": "Course 1"},
                {"id": 3, "name": "Course 3"},
                {"id": 4, "name": "Course 4"},
                {"id": 5, "name": "Course 5"},
                {"id": 2, "name": "Course 2"},
            ],
        ),
    ],
)
def test_fetch_data(mock_responses, expected_results, mocker, settings):
    """Test _fetch_data to ensure it handles pagination and avoids parameter growth"""
    settings.REQUESTS_TIMEOUT = 5
    mock_get = mocker.patch(
        "learning_resources.etl.mitxonline.requests.get",
        side_effect=[
            mocker.Mock(json=mocker.Mock(return_value=response))
            for response in mock_responses
        ],
    )

    url = "http://localhost/api/courses"

    results = list(_fetch_data(url))

    assert results == expected_results
    assert mock_get.call_count == len(mock_responses)
    i = 0
    for i, call in enumerate(mock_get.mock_calls):
        args = call.args
        kwargs = call.kwargs
        assert args[0] == url
        if mock_responses[i - 1]["next"]:
            parsed = urlparse(mock_responses[i - 1]["next"])
            assert kwargs["params"] == parse_qs(parsed.query)


def test_fetch_data_preserves_scheme(mocker, settings):
    """_fetch_data should follow the original scheme even if "next" is http"""
    settings.REQUESTS_TIMEOUT = 5
    mock_get = mocker.patch(
        "learning_resources.etl.mitxonline.requests.get",
        side_effect=[
            mocker.Mock(
                json=mocker.Mock(
                    return_value={
                        "results": [{"id": 1}],
                        # upstream returns an http next URL
                        "next": "http://mitxonline.example.com/api/courses?page=2",
                    }
                )
            ),
            mocker.Mock(
                json=mocker.Mock(return_value={"results": [{"id": 2}], "next": None})
            ),
        ],
    )

    list(_fetch_data("https://mitxonline.example.com/api/courses"))

    # the second request must keep the https scheme of the initial request
    assert (
        mock_get.mock_calls[1].args[0] == "https://mitxonline.example.com/api/courses"
    )


def test_fetch_data_rejects_cross_host_next_url(mocker, settings):
    """_fetch_data should not send API credentials to an unexpected next host."""
    settings.REQUESTS_TIMEOUT = 5
    settings.MITX_ONLINE_ETL_API_KEY = "secret-key"
    mock_get = mocker.patch(
        "learning_resources.etl.mitxonline.requests.get",
        return_value=mocker.Mock(
            json=mocker.Mock(
                return_value={
                    "results": [{"id": 1}],
                    "next": "https://evil.example.com/api/courses?page=2",
                }
            )
        ),
    )

    with pytest.raises(
        ValueError,
        match="MITx Online pagination attempted to leave the configured host",
    ):
        list(_fetch_data("https://mitxonline.example.com/api/courses"))

    assert mock_get.call_count == 1


def test_fetch_data_non_json_response(mocker, settings):
    """_fetch_data should raise a clear error when the API returns non-JSON"""
    settings.REQUESTS_TIMEOUT = 5
    mock_get = mocker.patch(
        "learning_resources.etl.mitxonline.requests.get",
        return_value=mocker.Mock(
            status_code=502,
            headers={"Content-Type": "text/html"},
            json=mocker.Mock(
                side_effect=requests.exceptions.JSONDecodeError(
                    "Expecting value", "", 0
                )
            ),
        ),
    )

    with pytest.raises(
        ValueError, match="MITx Online API returned a non-JSON response"
    ):
        list(_fetch_data("https://mitxonline.example.com/api/courses"))

    assert mock_get.call_count == 1


@pytest.mark.parametrize("api_key", [None, "", "secret-key"])
def test_fetch_data_authorization_header(mocker, settings, api_key):
    """_fetch_data should send an Api-Key Authorization header when a key is set"""
    settings.REQUESTS_TIMEOUT = 5
    settings.MITX_ONLINE_ETL_API_KEY = api_key
    mock_get = mocker.patch(
        "learning_resources.etl.mitxonline.requests.get",
        return_value=mocker.Mock(
            json=mocker.Mock(return_value={"results": [], "next": None})
        ),
    )

    list(_fetch_data("http://localhost/api/courses"))

    headers = mock_get.call_args.kwargs["headers"]
    if api_key:
        assert headers["Authorization"] == f"Api-Key {api_key}"
    else:
        assert "Authorization" not in headers


@pytest.mark.parametrize(
    ("run_data", "expected"),
    [
        # Fully enrollable: all conditions met
        (
            {
                "published": True,
                "is_enrollable": True,
                "end_date": "2124-01-01T00:00:00Z",
                "enrollment_end": "2124-01-01T00:00:00Z",
            },
            True,
        ),
        # Fully enrollable: no end dates (open-ended)
        (
            {
                "published": True,
                "is_enrollable": True,
                "end_date": None,
                "enrollment_end": None,
            },
            True,
        ),
        # Not enrollable: is_enrollable is False
        (
            {
                "published": True,
                "is_enrollable": False,
                "end_date": "2124-01-01T00:00:00Z",
                "enrollment_end": "2124-01-01T00:00:00Z",
            },
            False,
        ),
        # Not enrollable: published is False
        (
            {
                "published": False,
                "is_enrollable": True,
                "end_date": None,
                "enrollment_end": None,
            },
            False,
        ),
        # Not enrollable: end_date in the past
        (
            {
                "published": True,
                "is_enrollable": True,
                "end_date": "2022-01-01T00:00:00Z",
                "enrollment_end": None,
            },
            False,
        ),
        # Not enrollable: enrollment_end in the past
        (
            {
                "published": True,
                "is_enrollable": True,
                "end_date": None,
                "enrollment_end": "2022-01-01T00:00:00Z",
            },
            False,
        ),
        # Enrollable: missing published key defaults to True
        (
            {
                "is_enrollable": True,
                "end_date": None,
                "enrollment_end": None,
            },
            True,
        ),
        # Not enrollable: missing is_enrollable key defaults to False
        (
            {
                "published": True,
                "end_date": None,
                "enrollment_end": None,
            },
            False,
        ),
    ],
)
def test_is_fully_enrollable(mocker, run_data, expected):
    """Test that is_fully_enrollable returns the correct boolean value based on run data"""
    mock_now = datetime(2023, 6, 1, tzinfo=UTC)
    mocker.patch("learning_resources.etl.mitxonline.now_in_utc", return_value=mock_now)
    assert is_fully_enrollable(run_data) == expected


@pytest.mark.parametrize(
    ("enrollment_modes", "expected"),
    [
        (
            [{"mode_slug": "verified"}, {"mode_slug": "audit"}],
            {
                "certification": True,
                "certification_type": CertificationType.completion.name,
            },
        ),
        (
            [{"mode_slug": "verified"}],
            {
                "certification": True,
                "certification_type": CertificationType.completion.name,
            },
        ),
        (
            [{"mode_slug": "audit"}],
            {"certification": False, "certification_type": CertificationType.none.name},
        ),
        (
            [],
            {"certification": False, "certification_type": CertificationType.none.name},
        ),
    ],
)
def test_transform_program_certification_by_enrollment_modes(
    mocker,
    mock_mitxonline_programs_data,
    mock_mitxonline_courses_data,
    enrollment_modes,
    expected,
):
    """Test that program certification and certification_type depend on
    whether enrollment_modes includes 'verified'.
    """
    mock_now = datetime(2023, 1, 1, tzinfo=UTC)
    mocker.patch("learning_resources.etl.mitxonline.now_in_utc", return_value=mock_now)
    mock_fetch_courses_by_ids(mocker, mock_mitxonline_courses_data["results"])

    program = mock_mitxonline_programs_data["results"][0].copy()
    program["page"] = {**program["page"]}
    program["page"]["page_url"] = "/programs/test/"
    program["page"]["live"] = True
    program["certificate_type"] = "Certificate of Completion"
    program["enrollment_modes"] = enrollment_modes

    results = list(transform_programs([program]))
    result = results[0]

    assert result["certification"] is expected["certification"]
    assert result["certification_type"] == expected["certification_type"]


def test_fetch_courses_by_ids_empty_list(mocker, settings):
    """Test that _fetch_courses_by_ids returns [] for empty input"""
    settings.MITX_ONLINE_COURSES_API_URL = "http://localhost/test/courses/api"
    mock_get = mocker.patch("learning_resources.etl.mitxonline.requests.get")
    result = _fetch_courses_by_ids([])
    assert result == []
    mock_get.assert_not_called()


def test_fetch_courses_by_ids_preserves_requested_order(mocker, settings):
    """Requested ID order is preserved, with missing IDs silently dropped."""
    settings.MITX_ONLINE_COURSES_API_URL = "http://localhost/test/courses/api/"
    settings.MITX_ONLINE_ETL_API_KEY = "secret-key"
    settings.REQUESTS_TIMEOUT = 5
    mock_get = mocker.patch(
        "learning_resources.etl.mitxonline.requests.get",
        side_effect=[
            mocker.Mock(
                status_code=200,
                json=mocker.Mock(
                    return_value={
                        "id": 10,
                        "readable_id": "course-v1:T+A",
                        "page": {"live": True},
                    }
                ),
            ),
            mocker.Mock(
                status_code=200,
                json=mocker.Mock(
                    return_value={
                        "id": 20,
                        "readable_id": "course-v1:T+B",
                        "page": {"live": True},
                    }
                ),
            ),
            mocker.Mock(status_code=404),
        ],
    )

    result = _fetch_courses_by_ids([10, 20, 30])
    assert [course["id"] for course in result] == [10, 20]
    assert [call.args[0] for call in mock_get.mock_calls] == [
        "http://localhost/test/courses/api/10/",
        "http://localhost/test/courses/api/20/",
        "http://localhost/test/courses/api/30/",
    ]
    for call in mock_get.mock_calls:
        assert call.kwargs == {
            "headers": {"Authorization": "Api-Key secret-key"},
            "params": {"live": True},
            "timeout": settings.REQUESTS_TIMEOUT,
        }


def test_fetch_courses_by_ids_skips_error_responses(mocker, settings):
    """API error responses should not be returned as course data."""
    settings.MITX_ONLINE_COURSES_API_URL = "http://localhost/test/courses/api/"
    settings.REQUESTS_TIMEOUT = 5
    mock_log_warning = mocker.patch("learning_resources.etl.mitxonline.log.warning")
    mocker.patch(
        "learning_resources.etl.mitxonline.requests.get",
        side_effect=[
            mocker.Mock(
                status_code=200,
                json=mocker.Mock(
                    return_value={
                        "id": 10,
                        "readable_id": "course-v1:T+A",
                        "page": {"live": True},
                    }
                ),
            ),
            mocker.Mock(
                status_code=500,
                json=mocker.Mock(return_value={"detail": "Internal server error"}),
            ),
            mocker.Mock(
                status_code=200,
                json=mocker.Mock(return_value={"detail": "Permission denied"}),
            ),
        ],
    )

    result = _fetch_courses_by_ids([10, 20, 30])

    assert [course["id"] for course in result] == [10]
    mock_log_warning.assert_any_call(
        "Failed to fetch MITx Online course id=%s: status=%s",
        20,
        500,
    )
    mock_log_warning.assert_any_call(
        "Skipping invalid MITx Online course response for id=%s",
        30,
    )


def test_fetch_courses_by_ids_skips_unpublished_courses(mocker, settings):
    """Program course lookup should match standalone live course filtering."""
    settings.MITX_ONLINE_COURSES_API_URL = "http://localhost/test/courses/api/"
    settings.REQUESTS_TIMEOUT = 5
    mocker.patch(
        "learning_resources.etl.mitxonline.requests.get",
        side_effect=[
            mocker.Mock(
                status_code=200,
                json=mocker.Mock(
                    return_value={
                        "id": 10,
                        "readable_id": "course-v1:T+A",
                        "page": {"live": True},
                    }
                ),
            ),
            mocker.Mock(
                status_code=200,
                json=mocker.Mock(
                    return_value={
                        "id": 20,
                        "readable_id": "course-v1:T+B",
                        "page": {"live": False},
                    }
                ),
            ),
            mocker.Mock(
                status_code=200,
                json=mocker.Mock(
                    return_value={"id": 30, "readable_id": "course-v1:T+C"}
                ),
            ),
        ],
    )

    result = _fetch_courses_by_ids([10, 20, 30])

    assert [course["id"] for course in result] == [10]
