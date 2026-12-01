"""Tests for the fix_scim_profile_names management command"""  # noqa: INP001

from io import StringIO

import pytest
from django.core.management import call_command

from main.factories import UserFactory
from profiles.management.commands import fix_scim_profile_names as command
from profiles.models import Profile

pytestmark = pytest.mark.django_db

SCIM_NAME = "{'familyName': 'Doe', 'givenName': 'Jane'}"


def _make_user(name, first_name="Jane", last_name="Doe"):
    user = UserFactory.create(first_name=first_name, last_name=last_name)
    user.profile.name = name
    user.profile.save()
    return user


def _run(*args):
    out = StringIO()
    call_command("fix_scim_profile_names", *args, stdout=out)
    return out.getvalue()


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        (SCIM_NAME, "Jane Doe"),
        ("{'givenName': 'Jane', 'familyName': 'Doe'}", "Jane Doe"),
        ("{'givenName': 'Jane'}", "Jane Doe"),
        ("{'middleName': 'Q', 'givenName': 'Jane'}", "Jane Doe"),
        ("{'formatted': 'Jane Doe'}", "Jane Doe"),
        ("Jane Q. Doe", "Jane Q. Doe"),
        ("{curly} Jane", "{curly} Jane"),
        ("", ""),
    ],
)
def test_fix_scim_profile_names_apply(name, expected):
    """Only names that are a SCIM name object are replaced"""
    user = _make_user(name)

    _run("--apply")

    user.profile.refresh_from_db()
    assert user.profile.name == expected


def test_fix_scim_profile_names_dry_run():
    """Without --apply, the count is reported and nothing changes"""
    user = _make_user(SCIM_NAME)
    _make_user("Jane Doe")

    _make_user(SCIM_NAME, first_name="", last_name="")

    output = _run()

    user.profile.refresh_from_db()
    assert user.profile.name == SCIM_NAME
    assert output.startswith(
        "2 profiles have a SCIM name object as their name, and 1 of them can't be fixed"
    )


def test_fix_scim_profile_names_skips_users_without_names():
    """A user with no first or last name is left as-is and listed"""
    user = _make_user(SCIM_NAME, first_name="", last_name="")
    fixed = _make_user(SCIM_NAME, first_name="Jane", last_name="")

    output = _run("--apply")

    user.profile.refresh_from_db()
    fixed.profile.refresh_from_db()
    assert user.profile.name == SCIM_NAME
    assert fixed.profile.name == "Jane"
    assert "Fixed 1 profile" in output
    assert (
        f"1 profile needs manual review, because the user has no first or last name: {user.profile.pk}"
        in output
    )


def test_fix_scim_profile_names_batches(mocker):
    """Every affected profile is fixed when there's more than one batch"""
    mocker.patch(
        "profiles.management.commands.fix_scim_profile_names.UPDATE_BATCH_SIZE", 2
    )
    users = [_make_user(SCIM_NAME) for _ in range(5)]

    assert "Fixed 5 profiles" in _run("--apply")
    for user in users:
        user.profile.refresh_from_db()
        assert user.profile.name == "Jane Doe"


def test_fix_scim_profile_names_skips_across_batches(mocker):
    """Skipped profiles don't stall the batching or get listed twice"""
    mocker.patch(
        "profiles.management.commands.fix_scim_profile_names.UPDATE_BATCH_SIZE", 2
    )
    users = [
        _make_user(SCIM_NAME, first_name=first, last_name="")
        for first in ["", "Jane", "", "Jane", "Jane"]
    ]
    skipped_pks = [users[0].profile.pk, users[2].profile.pk]

    output = _run("--apply")

    assert "Fixed 3 profiles" in output
    assert output.strip().endswith(f"name: {skipped_pks[0]}, {skipped_pks[1]}")
    for user in users:
        user.profile.refresh_from_db()
    assert [user.profile.name for user in users] == [
        SCIM_NAME,
        "Jane",
        SCIM_NAME,
        "Jane",
        "Jane",
    ]


def test_fix_scim_profile_names_caps_listed_ids(mocker):
    """Only the first UNNAMED_IDS_SHOWN skipped ids are listed"""
    mocker.patch(
        "profiles.management.commands.fix_scim_profile_names.UNNAMED_IDS_SHOWN", 1
    )
    users = [_make_user(SCIM_NAME, first_name="", last_name="") for _ in range(3)]

    output = _run("--apply")

    assert output.strip().endswith(f"name: {users[0].profile.pk} and 2 more")


def test_fix_scim_profile_names_keeps_names_fixed_meanwhile(mocker):
    """A name SCIM fixes between the batch read and the write is kept"""
    user = _make_user(SCIM_NAME)
    calls = []

    def profiles_with_scim_name_dicts():
        calls.append(1)
        if len(calls) == 2:  # the write after the first batch read
            Profile.objects.filter(pk=user.profile.pk).update(name="Jane Q. Doe")
        return Profile.objects.filter(name__regex=command.SCIM_NAME_DICT_REGEX)

    mocker.patch.object(
        command,
        "_profiles_with_scim_name_dicts",
        side_effect=profiles_with_scim_name_dicts,
    )

    assert "Fixed 0 profiles" in _run("--apply")
    user.profile.refresh_from_db()
    assert user.profile.name == "Jane Q. Doe"
