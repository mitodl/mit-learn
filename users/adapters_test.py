import pytest
from django.test import RequestFactory

from main.factories import UserFactory
from users.adapters import LearnUserAdapter, full_name_from_scim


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
