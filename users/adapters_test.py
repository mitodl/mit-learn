import json
from uuid import uuid4

import pytest
from django.test import RequestFactory
from django.urls import reverse

from main.factories import UserFactory
from main.middleware.scim_scope_test import _token
from users.adapters import LearnUserAdapter, full_name_from_scim
from users.models import User


@pytest.mark.django_db
def test_save_related_creates_profile_and_favorites_if_missing(mocker, settings):
    """
    Test that saving a LearnUserAdapter creates a profile and default favorites list
    """
    settings.MITOL_AUTHENTICATION_PLUGINS = "learning_resources.plugins.FavoritesListPlugin,profiles.plugins.CreateProfilePlugin"

    # simulate a new and blank unsaved user
    user = UserFactory.create()
    user.scim_id = None
    user.global_id = None
    user.id = None
    user.unsubscribe_uuid = None
    scimUser = LearnUserAdapter(user)
    scimUser.request = RequestFactory()
    scimUser.obj.request = RequestFactory()
    scimUser.from_dict(
        {
            "userName": "test",
            "fullName": {"name": "test"},
            "externalId": 123,
            "profile": {},
        }
    )
    scimUser.save()
    user.refresh_from_db()
    assert user.user_lists.count() == 1
    # Profile should be linked to user and saved
    assert user.profile.user == user


@pytest.mark.parametrize(
    ("scim_user", "expected"),
    [
        ({"fullName": " Jane Doe ", "name": {"givenName": "J"}}, "Jane Doe"),
        ({"name": {"givenName": "Jane", "familyName": "Doe"}}, "Jane Doe"),
        ({"fullName": None, "name": {"givenName": "Jane"}}, "Jane"),
        ({"fullName": " ", "name": {"familyName": "Doe"}}, "Doe"),
        ({"fullName": {"name": "test"}}, ""),
        ({"name": {"givenName": 123, "familyName": "Doe"}}, "Doe"),
        ({"name": {"givenName": " Jane ", "familyName": " "}}, "Jane"),
        ({"name": {"formatted": "Dr. Jane Doe", "givenName": "Jane"}}, "Dr. Jane Doe"),
        ({"fullName": "Jane Doe", "name": None}, "Jane Doe"),
        ({"name": None}, ""),
        ({}, ""),
    ],
)
def test_full_name_from_scim(scim_user, expected):
    """Use fullName when it's a non-empty string, else name's parts"""
    assert full_name_from_scim(scim_user) == expected


@pytest.mark.django_db
def test_from_dict_without_full_name_uses_name_parts():
    """A SCIM user with no fullName gets a name, not the name dict as a string"""
    scim_user = LearnUserAdapter(UserFactory.create())
    scim_user.from_dict(
        {"userName": "jdoe", "name": {"givenName": "Jane", "familyName": "Doe"}}
    )

    assert scim_user.obj.profile.name == "Jane Doe"


@pytest.fixture
def scim_client(client):
    """Return a test client with a valid scim-scoped bearer token"""
    token = _token(UserFactory.create(is_staff=True))
    client.defaults["HTTP_AUTHORIZATION"] = f"Bearer {token.token}"
    return client


def _scim_user(**attrs):
    return {
        "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"],
        "userName": "jdoe@example.com",
        "externalId": str(uuid4()),
        "emails": [{"value": "jdoe@example.com", "primary": True}],
        **attrs,
    }


@pytest.mark.django_db
def test_scim_create_with_null_name(scim_client):
    """An explicit null name is treated as absent instead of a server error"""
    payload = _scim_user(name=None, fullName="Jane Doe")
    response = scim_client.post(
        reverse("scim:root") + "Users",
        data=json.dumps(payload),
        content_type="application/scim+json",
    )

    assert response.status_code == 201
    user = User.objects.get(global_id=payload["externalId"])
    assert user.profile.name == "Jane Doe"


@pytest.mark.django_db
@pytest.mark.skip_nplusone_check  # django_scim's PATCH looks the user up repeatedly
@pytest.mark.parametrize(
    ("full_name", "expected"), [(" Jane Q. Doe ", "Jane Q. Doe"), (None, "Jane Doe")]
)
def test_scim_patch_replace_full_name(scim_client, full_name, expected):
    """A PATCH replace of fullName never stores a non-string name"""
    user = UserFactory.create(first_name="Jane", last_name="Doe")

    response = scim_client.patch(
        reverse("scim:root") + f"Users/{user.id}",
        data=json.dumps(
            {
                "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
                "Operations": [{"op": "replace", "value": {"fullName": full_name}}],
            }
        ),
        content_type="application/scim+json",
    )

    assert response.status_code == 200
    user.profile.refresh_from_db()
    assert user.profile.name == expected


@pytest.mark.django_db
@pytest.mark.skip_nplusone_check  # django_scim's PATCH looks the user up repeatedly
@pytest.mark.parametrize(
    "operation",
    [
        {"op": "replace", "path": "userName", "value": None},
        # Keycloak's shape: no path, and the value a JSON string
        {"op": "replace", "value": json.dumps({"userName": None})},
    ],
    ids=["spec", "keycloak"],
)
def test_scim_patch_null_username_keeps_the_username(scim_client, operation):
    """
    A PATCH replacing userName with null keeps the stored username (NOT NULL)
    instead of failing the save
    """
    user = UserFactory.create(username="kept")

    response = scim_client.patch(
        reverse("scim:root") + f"Users/{user.id}",
        data=json.dumps(
            {
                "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
                "Operations": [operation],
            }
        ),
        content_type="application/scim+json",
    )

    assert response.status_code == 200
    user.refresh_from_db()
    assert user.username == "kept"


@pytest.mark.django_db
@pytest.mark.skip_nplusone_check  # django_scim's PUT looks the user up repeatedly
def test_scim_put_duplicate_username_conflicts_without_db_detail(scim_client):
    """A PUT taking another user's userName is a 409 that leaves out the database error"""
    taken = UserFactory.create(username="taken")
    user = UserFactory.create()

    response = scim_client.put(
        reverse("scim:root") + f"Users/{user.id}",
        data=json.dumps(_scim_user(userName=taken.username)),
        content_type="application/scim+json",
    )

    assert response.status_code == 409
    assert "DETAIL" not in response.content.decode()


@pytest.mark.django_db
def test_null_username_replace_keeps_the_username():
    """
    The adapter's replace of userName with null keeps the stored username
    (NOT NULL) instead of failing the save
    """
    user = UserFactory.create(username="kept")
    adapter = LearnUserAdapter(user)

    adapter.handle_replace(adapter.split_path("userName"), None, {"op": "replace"})

    user.refresh_from_db()
    assert user.username == "kept"
