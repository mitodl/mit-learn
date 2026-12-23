"""Tests for the course profiles API"""

import pytest
from django.contrib.auth.models import Group
from rest_framework.reverse import reverse

from learning_resources.constants import (
    GROUP_CONTENT_FILE_CONTENT_VIEWERS,
    PlatformType,
)
from learning_resources.factories import (
    LearningResourceFactory,
    LearningResourcePlatformFactory,
    LearningResourceRunFactory,
    ProfileClaimFactory,
    RunProfileFactory,
    UnitFactory,
)
from learning_resources.models import ProfileClaim, RunProfile, Unit

pytestmark = pytest.mark.django_db

Level = ProfileClaim.Level
Kind = ProfileClaim.Kind

URL = "/api/v1/course_profiles/"


def _claim(profile, display_id, kind, text, **fields):
    """
    Store a claim of a profile, at the level its id shows; claims are stored
    in profile order. A claim's label is its text unless it has one.
    """
    prefix = display_id.partition(":")[0]
    level = {"run": Level.RUN, "ctx": Level.CONTEXT}.get(prefix, Level.UNIT)
    return ProfileClaimFactory.create(
        profile=profile,
        uid=f"uid:{display_id}",
        display_id=display_id,
        level=level,
        kind=kind,
        label=fields.pop("label", text),
        description=text,
        **fields,
    )


def _profile():
    """
    Create a profile with claims of every sort, stored in the order the
    profile build stores them: context claims, then each unit's summary and
    claims, then the run claims
    """
    profile = RunProfileFactory.create()
    run = profile.run
    context = UnitFactory.create(
        run=run, kind=Unit.Kind.CONTEXT, external_id="context", position=None
    )
    first = UnitFactory.create(run=run, position=1, title="Kinematics")
    second = UnitFactory.create(run=run, position=2, title="Forces")
    _claim(profile, "ctx:aud:0", Kind.AUDIENCE, "Undergrads.", unit=context)
    _claim(profile, "ctx:desc", Kind.SUMMARY, "A physics course.", unit=context)
    _claim(profile, "ctx:obj:0", Kind.SKILL, "Solve mechanics problems.", unit=context)
    _claim(
        profile,
        "ctx:prereq:0",
        Kind.PREREQUISITE,
        "Students should have taken single-variable calculus.",
        label="Calculus",
        unit=context,
        data={"kind": "prerequisite", "course_ref": "18.01"},
    )
    _claim(profile, "U01:summary", Kind.SUMMARY, "Motion in one dimension.", unit=first)
    _claim(
        profile, "U01:c1", Kind.CONCEPT, "About velocity.", label="Velocity", unit=first
    )
    _claim(
        profile,
        "U01:c2",
        Kind.CONCEPT,
        "About acceleration.",
        label="Acceleration",
        unit=first,
    )
    # a concept the unit names twice is listed once
    _claim(
        profile, "U01:c3", Kind.CONCEPT, "Velocity again.", label="Velocity", unit=first
    )
    _claim(profile, "U01:s1", Kind.SKILL, "Compute a velocity.", unit=first)
    _claim(profile, "U02:c1", Kind.CONCEPT, "About force.", label="Force", unit=second)
    _claim(profile, "run:summary:0", Kind.SUMMARY, "About motion.")
    _claim(profile, "run:audience:0", Kind.AUDIENCE, "Engineers.")
    _claim(
        profile,
        "run:concept:0",
        Kind.CONCEPT,
        "The three laws of motion.",
        label="Newton's laws",
        data={"unit_ids": ["U01", "U02"], "concept_claim_ids": ["U02:c1"]},
    )
    _claim(profile, "run:skill:0", Kind.SKILL, "Draw a free-body diagram.")
    _claim(
        profile,
        "run:prerequisite:0",
        Kind.PREREQUISITE,
        "Differentiating polynomials.",
        label="Derivatives",
        data={
            "rationale": "U01 differentiates position.",
            "first_needed_unit_id": "U01",
            "only_needed_for_optional_material": False,
            "prerequisite_claim_ids": ["U01:p1"],
        },
    )
    _claim(profile, "run:limitation:0", Kind.LIMITATION, "No optics.")
    return profile, first, second


@pytest.mark.parametrize("logged_in", [True, False])
def test_course_profiles_api_permissions(client, user, logged_in):
    """Learners and anonymous users cannot read course profiles"""
    RunProfileFactory.create()
    if logged_in:
        client.force_login(user)

    assert client.get(URL).status_code == 403


def test_course_profiles_api_content_viewer(client, user):
    """Content file viewers, like learn-ai's user, can read course profiles"""
    group, _ = Group.objects.get_or_create(name=GROUP_CONTENT_FILE_CONTENT_VIEWERS)
    user.groups.add(group)
    client.force_login(user)
    profile = RunProfileFactory.create()

    resp = client.get(URL)

    assert resp.status_code == 200
    assert [item["run_readable_id"] for item in resp.data["results"]] == [
        profile.run.run_id
    ]


def test_course_profile(staff_client):
    """A profile lists its course-level claims, stated claims and outline"""
    assert reverse("lr:v1:course_profiles_api-list") == URL
    profile, first, second = _profile()
    resource = profile.run.learning_resource

    resp = staff_client.get(URL)

    assert resp.status_code == 200
    assert resp.data["count"] == 1
    data = resp.data["results"][0]
    assert data["readable_id"] == resource.readable_id
    assert data["platform"] == resource.platform_id
    assert data["run_readable_id"] == profile.run.run_id
    assert "status" not in data
    assert data["summary"] == "About motion."
    assert data["audience"] == ["Engineers."]
    assert data["concepts"] == ["Newton's laws"]
    assert data["skills"] == ["Draw a free-body diagram."]
    # coverage limitations are left out
    assert "limitations" not in data
    # the context's own audience and description are left to the run claims,
    # and its stated objectives too: the run's skills keep them
    assert "stated_objectives" not in data
    assert data["prerequisites"] == {
        "course_states": "listed",
        "stated": [
            {
                "label": "Calculus",
                "statement": "Students should have taken single-variable calculus.",
                "kind": "prerequisite",
                "course_ref": "18.01",
            }
        ],
        "assumed_by_material": [{"label": "Derivatives", "first_needed_unit": "U01"}],
    }
    # in course order, without their summaries
    assert data["units"] == [
        {
            "id": "U01",
            "title": "Kinematics",
            "url": first.url,
            "concepts": ["Velocity", "Acceleration"],
        },
        {
            "id": "U02",
            "title": "Forces",
            "url": second.url,
            "concepts": ["Force"],
        },
    ]


def test_course_profile_sparse_claims(staff_client):
    """
    A profile without a summary, and claims missing optional fields, still
    serialize
    """
    profile = RunProfileFactory.create()
    _claim(profile, "run:concept:0", Kind.CONCEPT, "Pushes.", label="Force")
    _claim(profile, "run:prerequisite:0", Kind.PREREQUISITE, "", label="Algebra")
    _claim(
        profile,
        "ctx:prereq:0",
        Kind.PREREQUISITE,
        "Some programming helps.",
        label="Programming",
        data={"kind": "recommended"},
    )

    data = staff_client.get(URL).data["results"][0]

    assert data["summary"] is None
    assert data["concepts"] == ["Force"]
    prerequisites = data["prerequisites"]
    assert prerequisites["assumed_by_material"] == [
        {"label": "Algebra", "first_needed_unit": None}
    ]
    assert prerequisites["stated"][0]["kind"] == "recommended"
    assert prerequisites["stated"][0]["course_ref"] is None
    assert data["units"] == []


@pytest.mark.parametrize(
    ("states_none", "stated", "course_states"),
    [
        (True, False, "none"),
        (False, False, "not_stated"),
        # a course that lists prerequisites as well lists them
        (True, True, "listed"),
    ],
)
def test_course_profile_prerequisites_course_states(
    staff_client, states_none, stated, course_states
):
    """
    The profile says whether the course lists prerequisites, says it has
    none or doesn't say, and keeps what its material assumes apart
    """
    profile = RunProfileFactory.create()
    if states_none:
        _claim(
            profile,
            "ctx:prereq:0",
            Kind.NO_PREREQUISITES,
            "There are no prerequisites for this course.",
            label="None",
            data={"kind": "explicitly_none"},
        )
    if stated:
        _claim(
            profile,
            "ctx:prereq:1",
            Kind.PREREQUISITE,
            "Some calculus helps.",
            label="Calculus",
            data={"kind": "recommended"},
        )
    _claim(profile, "run:prerequisite:0", Kind.PREREQUISITE, "", label="Algebra")

    prerequisites = staff_client.get(URL).data["results"][0]["prerequisites"]

    assert prerequisites["course_states"] == course_states
    assert [item["label"] for item in prerequisites["stated"]] == (
        ["Calculus"] if stated else []
    )
    assert prerequisites["assumed_by_material"] == [
        {"label": "Algebra", "first_needed_unit": None}
    ]


def test_course_profile_deleted_unit(staff_client):
    """A unit deleted since the profile was built is left out of the outline"""
    _, first, second = _profile()
    first.delete()

    data = staff_client.get(URL).data["results"][0]

    assert [unit["title"] for unit in data["units"]] == [second.title]


@pytest.mark.parametrize(
    ("status", "listed"),
    [
        (RunProfile.Status.READY, True),
        (RunProfile.Status.STALE, False),
        (RunProfile.Status.BUILDING, False),
        (RunProfile.Status.FAILED, False),
    ],
)
def test_course_profiles_by_status(staff_client, status, listed):
    """Only ready profiles are listed"""
    RunProfileFactory.create(status=status)

    resp = staff_client.get(URL)

    assert resp.data["count"] == (1 if listed else 0)


def test_course_profiles_filtered(staff_client):
    """Profiles filter by their resource's readable id and platform"""
    mitxonline = LearningResourcePlatformFactory.create(
        code=PlatformType.mitxonline.name
    )
    ocw = LearningResourcePlatformFactory.create(code=PlatformType.ocw.name)
    course = LearningResourceFactory.create(
        readable_id="course-v1:MITx+8.01x", platform=mitxonline
    )
    profile = RunProfileFactory.create(
        run=LearningResourceRunFactory.create(learning_resource=course)
    )
    # the same readable id on another platform
    RunProfileFactory.create(
        run=LearningResourceRunFactory.create(
            learning_resource=LearningResourceFactory.create(
                readable_id="course-v1:MITx+8.01x", platform=ocw
            )
        )
    )
    RunProfileFactory.create()

    resp = staff_client.get(
        URL,
        {"readable_id": course.readable_id, "platform": PlatformType.mitxonline.name},
    )

    assert [item["run_readable_id"] for item in resp.data["results"]] == [
        profile.run.run_id
    ]
    resp = staff_client.get(URL, {"readable_id": "course-v1:MITx+none"})
    assert resp.data["count"] == 0


def test_course_profiles_queries(staff_client, django_assert_max_num_queries):
    """Listing profiles takes the same number of queries however many there are"""
    for _ in range(3):
        _profile()

    with django_assert_max_num_queries(8):
        resp = staff_client.get(URL)

    assert resp.data["count"] == 3
