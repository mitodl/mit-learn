"""Tests for views for REST APIs for users"""

# pylint: disable=redefined-outer-name, unused-argument, too-many-arguments
import json
from datetime import UTC, datetime, timedelta
from operator import itemgetter

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status

from learning_resources.constants import LearningResourceDelivery
from learning_resources.factories import LearningResourceTopicFactory
from learning_resources.serializers import LearningResourceTopicSerializer
from learning_resources_search.serializers_test import get_request_object
from main.factories import UserFactory
from main.utils import frontend_absolute_url
from profiles.factories import ProgramCertificateFactory, ProgramLetterFactory
from profiles.models import Profile, ProgramLetter
from profiles.serializers import (
    ProfileSerializer,
    ProgramCertificateSerializer,
    ProgramLetterSerializer,
)
from profiles.utils import DEFAULT_PROFILE_IMAGE, IMAGE_MEDIUM, IMAGE_SMALL, image_uri

pytestmark = [pytest.mark.django_db]

User = get_user_model()

PROGRAM_LETTER_TEMPLATE_DATA = {
    "id": 4,
    "meta": {},
    "program_letter_footer": "",
    "program_letter_logo": {},
    "title": "Supply Chain Management",
    "program_id": 1,
    "program_letter_footer_text": "",
    "program_letter_header_text": "",
    "program_letter_text": "<p>Congratulations</p>",
    "program_letter_signatories": [],
}


def test_list_users(staff_client, staff_user):
    """
    List users
    """
    url = reverse("profile:v0:user_api-list")
    resp = staff_client.get(url)
    assert resp.status_code == 200
    assert resp.json() == [
        {
            "id": staff_user.id,
            "username": staff_user.username,
            "global_id": staff_user.global_id,
            "first_name": staff_user.first_name,
            "last_name": staff_user.last_name,
            "is_learning_path_editor": True,
            "is_article_editor": True,
            "profile": ProfileSerializer(staff_user.profile).data,
            "is_authenticated": True,
        }
    ]


# These can be removed once all clients have been updated and are sending both these fields
@pytest.mark.parametrize("email_optin", [None, True, False])
@pytest.mark.parametrize("toc_optin", [None, True, False])
def test_create_user(staff_client, staff_user, email_optin, toc_optin):  # pylint: disable=too-many-arguments
    """
    Create a user and assert the response
    """
    staff_user.email = ""
    staff_user.profile.email_optin = None
    staff_user.profile.save()
    staff_user.save()
    url = reverse("profile:v0:user_api-list")
    email = "test.email@example.com"
    payload = {
        "email": email,
        "profile": {
            "name": "name",
            "image": "image",
            "image_small": "image_small",
            "image_medium": "image_medium",
            "bio": "bio",
            "headline": "headline",
            "placename": "",
        },
    }
    if email_optin is not None:
        payload["profile"]["email_optin"] = email_optin
    if toc_optin is not None:
        payload["profile"]["toc_optin"] = toc_optin

    resp = staff_client.post(url, data=payload)
    user = User.objects.get(username=resp.json()["username"])
    assert resp.status_code == 201
    assert resp.json()["profile"] == ProfileSerializer(user.profile).data
    assert user.email == email
    assert user.profile.email_optin is email_optin
    assert user.profile.toc_optin is toc_optin


def test_get_user(staff_client, user):
    """
    Get a user
    """
    url = reverse("profile:v0:user_api-detail", kwargs={"username": user.username})
    resp = staff_client.get(url)
    assert resp.status_code == 200
    assert resp.json() == {
        "id": user.id,
        "username": user.username,
        "global_id": user.global_id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "is_article_editor": True,
        "is_learning_path_editor": True,
        "profile": ProfileSerializer(user.profile).data,
        "is_authenticated": True,
    }


@pytest.mark.parametrize("logged_in", [True, False])
def test_get_profile(logged_in, user, user_client):
    """Anonymous users should be able to view a person's profile"""
    profile = user.profile
    url = reverse(
        "profile:v0:profile_api-detail", kwargs={"user__username": user.username}
    )
    resp = user_client.get(url)
    if not logged_in:
        user_client.logout()
    assert resp.status_code == 200
    assert resp.json() == {
        "name": profile.name,
        "image": profile.image,
        "image_small": None,
        "image_medium": None,
        "image_file": None,
        "image_small_file": None,
        "image_medium_file": None,
        "profile_image_small": image_uri(profile, IMAGE_SMALL),
        "profile_image_medium": image_uri(profile, IMAGE_MEDIUM),
        "bio": profile.bio,
        "headline": profile.headline,
        "username": profile.user.username,
        "placename": profile.location.get("value", ""),
        "topic_interests": LearningResourceTopicSerializer(
            profile.topic_interests, many=True
        ).data,
        "goals": profile.goals,
        "current_education": profile.current_education,
        "certificate_desired": profile.certificate_desired,
        "time_commitment": profile.time_commitment,
        "delivery": profile.delivery,
        "preference_search_filters": {
            "delivery": profile.delivery,
            "certification": (
                profile.certificate_desired == Profile.CertificateDesired.YES.value
            ),
        },
        "email_optin": profile.email_optin,
    }


def test_get_profile_automatically_creates_profile(user, user_client):
    """Profiles should automatically get created for users without one"""
    user.profile.delete()
    url = reverse("profile:v0:profile_api-detail", kwargs={"user__username": "me"})
    resp = user_client.get(url)
    assert resp.status_code == 200
    user.refresh_from_db()
    assert user.profile is not None


@pytest.mark.parametrize("email", ["", "test.email@example.com"])
@pytest.mark.parametrize("email_optin", [None, True, False])
@pytest.mark.parametrize("toc_optin", [None, True, False])
def test_patch_user(staff_client, user, email, email_optin, toc_optin):
    """
    Update a users' profile
    """
    user.email = ""
    user.save()
    profile = user.profile
    profile.email_optin = None
    profile.save()
    payload = {"profile": {"name": "othername"}}
    if email:
        payload["email"] = email
    if email_optin is not None:
        payload["profile"]["email_optin"] = email_optin
    if toc_optin is not None:
        payload["profile"]["toc_optin"] = toc_optin
    url = reverse("profile:v0:user_api-detail", kwargs={"username": user.username})
    resp = staff_client.patch(url, data=payload)
    user.refresh_from_db()
    profile.refresh_from_db()
    assert resp.status_code == 200
    assert resp.json() == {
        "id": user.id,
        "username": user.username,
        "global_id": user.global_id,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "is_learning_path_editor": True,
        "is_article_editor": True,
        "profile": ProfileSerializer(user.profile).data,
        "is_authenticated": True,
    }
    user.refresh_from_db()
    profile.refresh_from_db()
    assert user.email == email
    assert profile.email_optin is email_optin
    assert profile.toc_optin is toc_optin


def test_patch_username(staff_client, user):
    """
    Trying to update a users's username does not change anything
    """
    url = reverse("profile:v0:user_api-detail", kwargs={"username": user.username})
    resp = staff_client.patch(url, data={"username": "notallowed"})
    assert resp.status_code == 200
    assert resp.json()["username"] == user.username


def test_patch_profile_by_user(client, logged_in_profile):
    """
    Test that users can update their profiles, including profile images
    """
    url = reverse(
        "profile:v0:profile_api-detail",
        kwargs={"user__username": logged_in_profile.user.username},
    )
    # create a dummy image file in memory for upload
    location_json = {"value": "Boston"}
    resp = client.patch(
        url,
        data={
            "bio": "updated_bio_value",
            "location": json.dumps(location_json),
        },
        format="multipart",
    )
    assert resp.status_code == 200
    assert resp.json()["bio"] == "updated_bio_value"
    assert resp.json()["placename"] == "Boston"

    logged_in_profile.refresh_from_db()
    assert logged_in_profile.location == location_json


def test_patch_topic_interests(client, logged_in_profile):
    """Test that patching Profile.topic_interests works correctly"""
    topics = LearningResourceTopicFactory.create_batch(3)
    topic_ids = {topic.id for topic in topics}

    url = reverse(
        "profile:v0:profile_api-detail",
        kwargs={"user__username": logged_in_profile.user.username},
    )

    assert logged_in_profile.topic_interests.count() == 0

    resp = client.patch(
        url,
        data={
            "topic_interests": [topic.id for topic in topics],
        },
    )

    assert resp.status_code == status.HTTP_200_OK

    assert sorted(
        resp.json()["topic_interests"], key=lambda topic: topic["id"]
    ) == sorted(
        LearningResourceTopicSerializer(topics, many=True).data,
        key=lambda topic: topic["id"],
    )

    logged_in_profile.refresh_from_db()

    assert logged_in_profile.topic_interests.count() == len(topics)

    profile_topic_ids = {topic.id for topic in logged_in_profile.topic_interests.all()}

    assert profile_topic_ids == topic_ids


@pytest.mark.parametrize(
    ("field", "before", "value", "after"),
    [
        (
            "goals",
            [],
            [Profile.Goal.LIFELONG_LEARNING],
            [Profile.Goal.LIFELONG_LEARNING],
        ),
        (
            "certificate_desired",
            "",
            Profile.CertificateDesired.YES,
            Profile.CertificateDesired.YES,
        ),
        (
            "current_education",
            "",
            Profile.CurrentEducation.MASTERS,
            Profile.CurrentEducation.MASTERS,
        ),
        (
            "time_commitment",
            "",
            Profile.TimeCommitment.ZERO_TO_FIVE_HOURS,
            Profile.TimeCommitment.ZERO_TO_FIVE_HOURS,
        ),
        (
            "delivery",
            [],
            [LearningResourceDelivery.hybrid.name],
            [LearningResourceDelivery.hybrid.name],
        ),
    ],
)
def test_patch_onboarding_fields(  # noqa: PLR0913
    client, logged_in_profile, field, before, value, after
):
    """Test that patching Profile onboarding fields works correctly"""
    url = reverse(
        "profile:v0:profile_api-detail",
        kwargs={"user__username": logged_in_profile.user.username},
    )

    setattr(logged_in_profile, field, before)
    logged_in_profile.save()
    logged_in_profile.refresh_from_db()
    assert getattr(logged_in_profile, field) == before

    resp = client.patch(
        url,
        data={
            (field): after,
        },
    )

    assert resp.status_code == status.HTTP_200_OK

    logged_in_profile.refresh_from_db()

    assert resp.json()[field] == after
    assert getattr(logged_in_profile, field) == after


def test_patch_profile_round_trip_with_null_email_optin(client, logged_in_profile):
    """
    Onboarding PATCHes back the whole profile it just fetched, so a stored null
    email_optin has to be accepted rather than rejected as a null value.
    """
    logged_in_profile.email_optin = None
    logged_in_profile.save()

    url = reverse(
        "profile:v0:profile_api-detail",
        kwargs={"user__username": logged_in_profile.user.username},
    )

    fetched = client.get(url).json()
    assert fetched["email_optin"] is None

    resp = client.patch(url, data={**fetched, "topic_interests": []})

    assert resp.status_code == status.HTTP_200_OK, resp.json()
    logged_in_profile.refresh_from_db()
    assert logged_in_profile.email_optin is None


def test_initialized_avatar(client, user):
    """
    Test that a PNG avatar image is returned for a user
    """
    url = reverse(
        "profile:name-initials-avatar",
        kwargs={
            "username": user.username,
            "color": "afafaf",
            "bgcolor": "dedede",
            "size": 92,
        },
    )
    resp = client.get(url)
    assert resp.status_code == 200
    assert (
        resp.__getitem__("Content-Type")  # pylint:disable=unnecessary-dunder-call
        == "image/png"
    )


def test_initials_avatar_fake_user(client):
    """
    Test that a default avatar image is returned for a fake user
    """
    url = reverse(
        "profile:name-initials-avatar",
        kwargs={
            "username": "fakeuser",
            "color": "afafaf",
            "bgcolor": "dedede",
            "size": 92,
        },
    )
    response = client.get(url, follow=True)
    last_url, _ = response.redirect_chain[-1]
    assert last_url.endswith(DEFAULT_PROFILE_IMAGE)


@pytest.mark.parametrize("is_anonymous", [True, False])
def test_get_user_by_me(mocker, client, user, is_anonymous):
    """Test that user can request their own user by the 'me' alias"""
    if not is_anonymous:
        client.force_login(user)
    resp = client.get(reverse("profile:v0:users_api-me"))

    if is_anonymous:
        assert resp.json() == {
            "id": None,
            "username": "",
            "global_id": None,
            "email": "",
            "is_learning_path_editor": False,
            "is_article_editor": False,
            "is_authenticated": False,
            "is_sso_user": False,
        }
    else:
        assert resp.json() == {
            "id": user.id,
            "username": user.username,
            "global_id": user.global_id,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "is_learning_path_editor": False,
            "is_article_editor": False,
            "profile": ProfileSerializer(user.profile).data,
            "is_authenticated": True,
            "is_sso_user": False,
        }


def test_get_user_by_me_sets_csrf_cookie(client):
    """Test that GET /users/me/ sets the CSRF cookie in the response"""
    resp = client.get(reverse("profile:v0:users_api-me"))
    assert settings.CSRF_COOKIE_NAME in resp.cookies


@pytest.mark.parametrize("is_anonymous", [True, False])
def test_letter_intercept_view_generates_program_letter(
    mocker, client, user, is_anonymous
):
    """
    Test that the letter intercept view generates a
    ProgramLetter and then passes the user along to the display.
    Also test that anonymous users do not generate letters and cant access this page
    """
    micromasters_program_id = 1
    if not is_anonymous:
        client.force_login(user)
        cert = ProgramCertificateFactory(
            user_email=user.email, micromasters_program_id=micromasters_program_id
        )
        assert ProgramLetter.objects.filter(user=user).count() == 0

        response = client.get(
            reverse(
                "profile:program-letter-intercept",
                kwargs={"program_id": micromasters_program_id},
            )
        )
        assert ProgramLetter.objects.filter(user=user).count() == 1
        letter_id = ProgramLetter.objects.get(user=user, certificate=cert).id
        assert response.url == frontend_absolute_url(
            f"/program_letter/{letter_id}/view"
        )
    else:
        cert = ProgramCertificateFactory(
            user_email=user.email, micromasters_program_id=micromasters_program_id
        )
        ProgramLetterFactory(user=user, certificate=cert)
        response = client.get(
            reverse(
                "profile:program-letter-intercept",
                kwargs={"program_id": micromasters_program_id},
            )
        )
        assert response.status_code == 302


def test_letter_intercept_view_refuses_revoked_certificate(client, user):
    """A revoked certificate 404s like a missing one and gets no letter."""
    client.force_login(user)
    ProgramCertificateFactory(
        user_email=user.email, micromasters_program_id=1, is_revoked=True
    )

    response = client.get(
        reverse("profile:program-letter-intercept", kwargs={"program_id": 1})
    )

    assert response.status_code == 404
    assert not ProgramLetter.objects.filter(user=user).exists()


def test_letter_intercept_view_with_several_certificates(client, user):
    """
    Statistics and Data Science tracks share a MicroMasters program id, so one
    link can match several certificates. It opens the earliest completed, with
    record_hash breaking a tie, so a learner always lands on the same letter.
    """
    client.force_login(user)
    completed_on = datetime(2026, 1, 1, tzinfo=UTC)
    for record_hash, timestamp in [
        ("d", completed_on),
        ("a", completed_on + timedelta(days=1)),
        ("c", completed_on),
        ("b", None),
    ]:
        ProgramCertificateFactory(
            user_email=user.email,
            micromasters_program_id=1,
            record_hash=record_hash,
            program_completion_timestamp=timestamp,
        )

    response = client.get(
        reverse("profile:program-letter-intercept", kwargs={"program_id": 1})
    )

    letter = ProgramLetter.objects.get(user=user)
    assert letter.certificate_id == "c"
    assert response.url == frontend_absolute_url(f"/program_letter/{letter.id}/view")


def test_letter_intercept_view_skips_revoked_certificate(client, user):
    """A revoked certificate for the program does not stand in for a valid one."""
    client.force_login(user)
    ProgramCertificateFactory(
        user_email=user.email, micromasters_program_id=1, is_revoked=True
    )
    cert = ProgramCertificateFactory(user_email=user.email, micromasters_program_id=1)

    response = client.get(
        reverse("profile:program-letter-intercept", kwargs={"program_id": 1})
    )

    letter = ProgramLetter.objects.get(user=user)
    assert letter.certificate == cert
    assert response.url == frontend_absolute_url(f"/program_letter/{letter.id}/view")


@pytest.mark.parametrize("is_anonymous", [True, False])
def test_program_letter_api_view(mocker, client, rf, user, is_anonymous):
    """
    Test that the program letter display page is viewable by
    all users logged in or not
    """
    mocker.patch(
        "profiles.serializers.fetch_program_letter_template_data",
        return_value=PROGRAM_LETTER_TEMPLATE_DATA,
    )
    micromasters_program_id = 1
    if not is_anonymous:
        client.force_login(user)
    cert = ProgramCertificateFactory(
        user_email=user.email, micromasters_program_id=micromasters_program_id
    )
    program_letter = ProgramLetterFactory(user=user, certificate=cert)
    letter_url = reverse(
        "profile:v1:program_letters_api-detail", args=[program_letter.id]
    )
    response = client.get(letter_url)
    assert (
        response.data
        == ProgramLetterSerializer(
            instance=program_letter, context={"request": rf.get(letter_url)}
        ).data
    )


def test_program_letter_api_view_omits_certificate_pii(mocker, client, user):
    """
    The unauthenticated letter endpoint exposes only the name and program the
    letter itself states -- not the learner's contact or demographic details.

    Anyone holding the letter's uuid can read this response, so a field added
    to ProgramCertificate must not reach it by default.
    """
    mocker.patch(
        "profiles.serializers.fetch_program_letter_template_data",
        return_value=PROGRAM_LETTER_TEMPLATE_DATA,
    )
    cert = ProgramCertificateFactory(
        user_email=user.email,
        micromasters_program_id=1,
        user_street_address="77 Massachusetts Ave",
        user_year_of_birth="1970",
    )
    program_letter = ProgramLetterFactory(user=user, certificate=cert)

    response = client.get(
        reverse("profile:v1:program_letters_api-detail", args=[program_letter.id])
    )

    assert response.status_code == 200
    assert set(response.json()["certificate"]) == {"user_full_name", "program_title"}


@pytest.mark.parametrize("certificate_id", [None, "no-such-record-hash"])
def test_program_letter_api_view_without_certificate(
    client, settings, user, certificate_id
):
    """
    A letter whose certificate is gone 404s instead of erroring.

    certificate is nullable, and a certificate_id with no matching row raises
    DoesNotExist on access. Every field of the response derives from the
    certificate, so there is nothing to serve without one. Nothing is mocked
    here on purpose: MICROMASTERS_CMS_API_URL is set because the template fetch
    dereferences the certificate too, and the view has to stop short of it.
    """
    settings.MICROMASTERS_CMS_API_URL = "https://micromasters.example.com/api/v0/"
    letter = ProgramLetter.objects.create(user=user, certificate=None)
    if certificate_id is not None:
        ProgramLetter.objects.filter(pk=letter.pk).update(certificate_id=certificate_id)

    response = client.get(
        reverse("profile:v1:program_letters_api-detail", args=[letter.id])
    )

    assert response.status_code == 404


def test_program_letter_api_view_revoked_certificate(client, settings, user):
    """
    A letter issued before its certificate was revoked 404s. Nothing is mocked,
    so the view has to stop before the template fetch.
    """
    settings.MICROMASTERS_CMS_API_URL = "https://micromasters.example.com/api/v0/"
    cert = ProgramCertificateFactory(user_email=user.email, is_revoked=True)
    letter = ProgramLetterFactory(user=user, certificate=cert)

    response = client.get(
        reverse("profile:v1:program_letters_api-detail", args=[letter.id])
    )

    assert response.status_code == 404


def test_program_letter_reinstated_after_unrevoke(mocker, client, user):
    """
    Reversing a revocation brings back the same letter: its link serves again
    and the certificate list points at it instead of issuing a new one.
    """
    mocker.patch(
        "profiles.serializers.fetch_program_letter_template_data",
        return_value=PROGRAM_LETTER_TEMPLATE_DATA,
    )
    client.force_login(user)
    cert = ProgramCertificateFactory(user_email=user.email)
    letter = ProgramLetterFactory(user=user, certificate=cert)
    letter_url = reverse("profile:v1:program_letters_api-detail", args=[letter.id])
    list_url = reverse("profile:v0:user_program_certificates_api-list")

    cert.is_revoked = True
    cert.save()
    assert client.get(letter_url).status_code == 404
    assert client.get(list_url).json() == []

    cert.is_revoked = False
    cert.save()
    assert client.get(letter_url).status_code == 200
    [item] = client.get(list_url).json()
    assert item["record_hash"] == cert.record_hash
    assert item["program_letter_share_url"] == letter.get_absolute_url()
    assert ProgramLetter.objects.get(certificate=cert).id == letter.id


@pytest.mark.parametrize("is_anonymous", [True, False])
def test_program_letter_api_view_returns_404_for_invalid_id(
    mocker, client, user, is_anonymous
):
    """
    Test that the program letter api responds with 404
    for malformed uuids
    """
    response = client.get(
        reverse(
            "profile:v1:program_letters_api-detail",
            args=["5de96fc0-449e-4668-be89-a119dbdcab799999"],
        )
    )
    assert response.status_code == 404


def test_list_user_program_certificates_without_micromasters_program_id(client, user):
    """
    A certificate for a program with no MicroMasters id (e.g. DEDP Public
    Policy, which only ran on MITx Online) lists with no letter URLs instead
    of failing the whole request, and no letter is created for it. A
    certificate with an id alongside it still gets its letter.
    """
    client.force_login(user)
    cert = ProgramCertificateFactory(
        user_email=user.email, micromasters_program_id=None
    )
    other_cert = ProgramCertificateFactory(
        user_email=user.email, micromasters_program_id=1
    )

    resp = client.get(reverse("profile:v0:user_program_certificates_api-list"))

    assert resp.status_code == 200
    items = {item["record_hash"]: item for item in resp.json()}
    assert items[cert.record_hash]["program_letter_generate_url"] is None
    assert items[cert.record_hash]["program_letter_share_url"] is None
    assert not ProgramLetter.objects.filter(certificate=cert).exists()
    letter = ProgramLetter.objects.get(user=user, certificate=other_cert)
    assert items[other_cert.record_hash][
        "program_letter_share_url"
    ] == frontend_absolute_url(f"/program_letter/{letter.id}/view")


def test_program_letter_api_view_without_micromasters_program_id(
    client, settings, user
):
    """
    A letter issued before certificates without a MicroMasters program id
    stopped getting one 404s, rather than rendering whichever program's letter
    the CMS returns first. Nothing is mocked, so the view has to stop before
    the template fetch.
    """
    settings.MICROMASTERS_CMS_API_URL = "https://micromasters.example.com/api/v0/"
    cert = ProgramCertificateFactory(
        user_email=user.email, micromasters_program_id=None
    )
    letter = ProgramLetterFactory(user=user, certificate=cert)

    response = client.get(
        reverse("profile:v1:program_letters_api-detail", args=[letter.id])
    )

    assert response.status_code == 404


@pytest.mark.parametrize("is_anonymous", [True, False])
def test_list_user_program_certificates(mocker, client, user, is_anonymous):
    """
    Test listing program certificates for a user
    """
    if not is_anonymous:
        client.force_login(user)
        certs = ProgramCertificateFactory.create_batch(
            3,
            user_email=user.email,
        )
    if not is_anonymous:
        # One cert already has a letter; the GET creates the other two and
        # reuses this one rather than issuing a second.
        letter = ProgramLetterFactory(user=user, certificate=certs[0])
    url = reverse("profile:v0:user_program_certificates_api-list")
    resp = client.get(url)
    if not is_anonymous:
        request = get_request_object(url)
        assert resp.status_code == 200
        assert ProgramLetter.objects.count() == len(certs)
        assert ProgramLetter.objects.get(certificate=certs[0]).id == letter.id

        letters = {
            item.certificate_id: item
            for item in ProgramLetter.objects.filter(certificate__in=certs)
        }
        for cert in certs:
            cert.user_letter = letters[cert.pk]
        # The list query has no ordering, so compare without it.
        assert sorted(resp.json(), key=itemgetter("record_hash")) == sorted(
            ProgramCertificateSerializer(
                certs, many=True, context={"request": request}
            ).data,
            key=itemgetter("record_hash"),
        )
        share_urls = [cert["program_letter_share_url"] for cert in resp.json()]
        assert all(share_urls), share_urls
    else:
        assert resp.status_code == 403


def test_list_user_program_certificates_omits_revoked(client, user):
    """Revoked certificates are left out of the list and get no letter."""
    client.force_login(user)
    cert = ProgramCertificateFactory(user_email=user.email)
    revoked = ProgramCertificateFactory(user_email=user.email, is_revoked=True)

    resp = client.get(reverse("profile:v0:user_program_certificates_api-list"))

    assert resp.status_code == 200
    assert [item["record_hash"] for item in resp.json()] == [cert.record_hash]
    assert "is_revoked" not in resp.json()[0]
    assert not ProgramLetter.objects.filter(certificate=revoked).exists()


def test_list_user_program_certificates_matches_email_case_insensitively(client, user):
    """A certificate whose email differs from the user's only in case is listed."""
    client.force_login(user)
    cert = ProgramCertificateFactory(
        user_email=user.email.upper(), micromasters_program_id=1
    )

    resp = client.get(reverse("profile:v0:user_program_certificates_api-list"))

    assert resp.status_code == 200
    assert [item["record_hash"] for item in resp.json()] == [cert.record_hash]
    assert resp.json()[0]["program_letter_share_url"]


def test_letter_intercept_view_matches_email_case_insensitively(client, user):
    """The letter link finds a certificate whose email differs only in case."""
    client.force_login(user)
    cert = ProgramCertificateFactory(
        user_email=user.email.upper(), micromasters_program_id=1
    )

    response = client.get(
        reverse("profile:program-letter-intercept", kwargs={"program_id": 1})
    )

    letter = ProgramLetter.objects.get(user=user, certificate=cert)
    assert response.url == frontend_absolute_url(f"/program_letter/{letter.id}/view")


def test_list_user_program_certificates_keeps_lettered_certificate_after_email_change(
    client, user
):
    """
    A certificate the user already has a letter for stays theirs after their
    email changes, so the letter doesn't disappear from the dashboard.
    """
    client.force_login(user)
    cert = ProgramCertificateFactory(
        user_email="old@example.com", micromasters_program_id=1
    )
    letter = ProgramLetterFactory(user=user, certificate=cert)

    resp = client.get(reverse("profile:v0:user_program_certificates_api-list"))

    assert resp.status_code == 200
    assert [item["record_hash"] for item in resp.json()] == [cert.record_hash]
    assert resp.json()[0]["program_letter_share_url"].endswith(
        f"/program_letter/{letter.id}/view"
    )
    assert ProgramLetter.objects.filter(user=user).count() == 1


def test_list_user_program_certificates_ignores_other_users_letters(client, user):
    """Another user's letter for a certificate doesn't make it this user's."""
    client.force_login(user)
    cert = ProgramCertificateFactory(user_email="someone@example.com")
    ProgramLetterFactory(user=UserFactory.create(), certificate=cert)

    resp = client.get(reverse("profile:v0:user_program_certificates_api-list"))

    assert resp.status_code == 200
    assert resp.json() == []


def test_list_user_program_certificates_omits_revoked_lettered_certificate(
    client, user
):
    """A letter doesn't bring back a certificate that has been revoked."""
    client.force_login(user)
    cert = ProgramCertificateFactory(
        user_email="old@example.com", micromasters_program_id=1, is_revoked=True
    )
    ProgramLetterFactory(user=user, certificate=cert)

    resp = client.get(reverse("profile:v0:user_program_certificates_api-list"))

    assert resp.json() == []


def test_list_user_program_certificates_lists_a_certificate_once(client, user):
    """A certificate matched both by email and by a letter is listed once."""
    client.force_login(user)
    cert = ProgramCertificateFactory(user_email=user.email, micromasters_program_id=1)
    ProgramLetterFactory(user=user, certificate=cert)

    resp = client.get(reverse("profile:v0:user_program_certificates_api-list"))

    assert [item["record_hash"] for item in resp.json()] == [cert.record_hash]


@pytest.mark.parametrize("blank_email", ["", "   "])
def test_list_user_program_certificates_blank_email_matches_no_email(
    client, blank_email
):
    """
    A user with a blank email doesn't match certificates stored with a blank
    email, only ones they already have letters for.
    """
    user = UserFactory.create(email=blank_email)
    client.force_login(user)
    ProgramCertificateFactory(user_email=blank_email)
    lettered = ProgramCertificateFactory(
        user_email="old@example.com", micromasters_program_id=1
    )
    ProgramLetterFactory(user=user, certificate=lettered)

    resp = client.get(reverse("profile:v0:user_program_certificates_api-list"))

    assert [item["record_hash"] for item in resp.json()] == [lettered.record_hash]


def test_letter_intercept_view_uses_existing_letter_after_email_change(client, user):
    """The letter link opens the user's existing letter after their email changes."""
    client.force_login(user)
    cert = ProgramCertificateFactory(
        user_email="old@example.com", micromasters_program_id=1
    )
    letter = ProgramLetterFactory(user=user, certificate=cert)

    response = client.get(
        reverse("profile:program-letter-intercept", kwargs={"program_id": 1})
    )

    assert response.url == frontend_absolute_url(f"/program_letter/{letter.id}/view")
    assert ProgramLetter.objects.filter(user=user).count() == 1


def test_letter_intercept_view_ignores_other_users_letters(client, user):
    """The letter link 404s for a certificate only another user has a letter for."""
    client.force_login(user)
    cert = ProgramCertificateFactory(
        user_email="someone@example.com", micromasters_program_id=1
    )
    ProgramLetterFactory(user=UserFactory.create(), certificate=cert)

    response = client.get(
        reverse("profile:program-letter-intercept", kwargs={"program_id": 1})
    )

    assert response.status_code == 404
    assert not ProgramLetter.objects.filter(user=user).exists()


@pytest.mark.parametrize("own_case", ["exact", "upper"])
def test_list_user_program_certificates_case_variant_accounts_match_exactly(
    client, own_case
):
    """
    When two accounts share an email ignoring case, neither sees a certificate
    whose email matches only the other's exactly.
    """
    lower = UserFactory.create(email="jane@example.com")
    upper = UserFactory.create(email="Jane@Example.com")
    cert = ProgramCertificateFactory(
        user_email="jane@example.com", micromasters_program_id=1
    )
    user = lower if own_case == "exact" else upper
    client.force_login(user)

    resp = client.get(reverse("profile:v0:user_program_certificates_api-list"))

    expected = [cert.record_hash] if user == lower else []
    assert [item["record_hash"] for item in resp.json()] == expected


def test_letter_intercept_view_case_variant_account_matches_exactly(client):
    """The letter link doesn't hand one case-variant account the other's letter."""
    UserFactory.create(email="jane@example.com")
    upper = UserFactory.create(email="Jane@Example.com")
    ProgramCertificateFactory(user_email="jane@example.com", micromasters_program_id=1)
    client.force_login(upper)

    response = client.get(
        reverse("profile:program-letter-intercept", kwargs={"program_id": 1})
    )

    assert response.status_code == 404
    assert not ProgramLetter.objects.filter(user=upper).exists()
