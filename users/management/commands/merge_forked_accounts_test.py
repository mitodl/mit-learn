"""Tests for the merge_forked_accounts management command"""

from io import StringIO
from uuid import uuid4

import pytest
from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from keycloak.exceptions import KeycloakConnectionError

from content_feedback.factories import ContentFeedbackFactory
from learning_resources.constants import (
    FAVORITES_DESCRIPTION,
    FAVORITES_TITLE,
    PrivacyLevel,
)
from learning_resources.factories import (
    LearningPathFactory,
    LearningResourceTopicFactory,
    UserListFactory,
    UserListRelationshipFactory,
)
from learning_resources.models import UserList
from learning_resources_search.factories import PercolateQueryFactory
from main.factories import GroupFactory, UserFactory
from profiles.factories import ProgramCertificateFactory, ProgramLetterFactory
from profiles.models import Profile, ProgramLetter
from profiles.views import user_certificates
from users.management.commands.merge_forked_accounts import (
    COMBINED_RELATIONS,
    LEFT_RELATIONS,
    MOVED_RELATIONS,
    Command,
)
from website_content.factories import WebsiteContentFactory
from website_content.models import WebsiteContent

User = get_user_model()

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _no_percolate_index(mocker):
    """Don't index the percolate queries the tests create"""
    mocker.patch("learning_resources_search.signals.percolate_query_saved_actions")


@pytest.fixture(autouse=True)
def mock_keycloak(mocker):
    """Mock the Keycloak admin API"""
    mock = mocker.patch("profiles.api.keycloak_api")
    mocker.patch(
        "users.management.commands.merge_forked_accounts.keycloak_api", new=mock
    )
    return mock


@pytest.fixture
def kept():
    """Return the account the learner logs in to now"""
    return UserFactory.create(unsubscribe_uuid=None)


@pytest.fixture
def old(kept):
    """Return the account Learn forked from"""
    User.objects.filter(id=kept.id).update(scim_external_id=None)
    kept.refresh_from_db()
    return UserFactory.create(global_id=None, scim_external_id=kept.global_id)


def create_favorites(author, **kwargs):
    """Create a Favorites list the way Learn does for a new user"""
    return UserListFactory.create(
        author=author,
        title=FAVORITES_TITLE,
        **{"description": FAVORITES_DESCRIPTION, **kwargs},
    )


def run(*args):
    """Run the command and return its output"""
    out = StringIO()
    call_command("merge_forked_accounts", *args, stdout=out)
    return out.getvalue()


def merge(*args):
    """Run the command for real and return its output"""
    return run("--commit", "--scim-id-from", "old", *args)


def test_every_user_relation_is_accounted_for():
    """A new model that points at a user has to say what a merge does with it"""
    relations = {
        (relation.related_model._meta.label, relation.field.name)  # noqa: SLF001
        for relation in User._meta.get_fields(include_hidden=True)  # noqa: SLF001
        if relation.auto_created
        and not relation.concrete
        # A many-to-many relation's rows are in its through table, also listed.
        and not relation.many_to_many
    }

    assert relations == {*MOVED_RELATIONS, *COMBINED_RELATIONS, *LEFT_RELATIONS}


def test_dry_run_saves_nothing(old, kept):
    """Without --commit the merge is reported and rolled back"""
    user_list = UserListFactory.create(author=old)
    email = old.email

    output = run()

    user_list.refresh_from_db()
    old.refresh_from_db()
    assert user_list.author == old
    assert old.is_active
    assert old.email == email
    assert f"user_id={old.id} into user_id={kept.id}" in output
    assert f"learning_resources.UserList moved: {user_list.id}" in output
    assert "Dry run: would merge 1 accounts. Nothing saved." in output


def test_moves_rows(old, kept):
    """Rows that can't clash point at the kept account, soft-deleted ones too"""
    user_list = UserListFactory.create(author=old)
    path = LearningPathFactory.create(author=old)
    feedback = ContentFeedbackFactory.create(user=old)
    content = WebsiteContentFactory.create(user=old)
    deleted_content = WebsiteContentFactory.create(user=old)
    deleted_content.delete()
    query = PercolateQueryFactory.create()
    query.users.add(old, kept)

    merge()

    assert UserList.objects.get(id=user_list.id).author == kept
    path.refresh_from_db()
    assert path.author == kept
    feedback.refresh_from_db()
    assert feedback.user == kept
    assert set(
        WebsiteContent.all_objects.filter(user=kept).values_list("id", flat=True)
    ) == {content.id, deleted_content.id}
    assert list(query.users.all()) == [kept]


def test_retires_old_account(old, kept):
    """The old account can't be used, found by email, or merged twice"""
    unsubscribe_uuid = old.unsubscribe_uuid
    email, username = old.email, old.username
    scim_id, external_id = old.scim_id, old.scim_external_id

    assert "Merged 1 accounts" in merge()

    old.refresh_from_db()
    kept.refresh_from_db()
    assert not old.is_active
    assert not old.has_usable_password()
    # Keycloak's next write to the id it knows reaches the kept account.
    assert old.scim_external_id is None
    assert User.objects.get(scim_id=scim_id) == kept
    assert kept.scim_external_id == external_id
    assert kept.is_active
    assert kept.unsubscribe_uuid == unsubscribe_uuid
    assert not User.objects.filter(email=email).exists()
    assert not User.objects.filter(username=username).exists()
    assert "Merged 0 accounts" in merge()


def test_combines_favorites(old, kept):
    """The kept account has one Favorites list, with no resource in it twice"""
    favorites = create_favorites(kept)
    old_favorites = create_favorites(old)
    shared = UserListRelationshipFactory.create(parent=favorites, position=4).child
    UserListRelationshipFactory.create(parent=old_favorites, child=shared, position=0)
    first, second = (
        UserListRelationshipFactory.create(parent=old_favorites, position=n).child
        for n in (1, 2)
    )

    output = merge()

    assert f"favorites added: {first.id}, {second.id}" in output
    assert f"favorites already there: {shared.id}" in output
    assert UserList.objects.get(title=FAVORITES_TITLE) == favorites
    assert list(favorites.children.values_list("child_id", "position")) == [
        (shared.id, 4),
        (first.id, 5),
        (second.id, 6),
    ]


def test_moves_favorites_if_kept_has_none(old, kept):
    """The old Favorites list moves whole if there's nothing to combine it with"""
    old_favorites = create_favorites(old, description="For the fall")
    item = UserListRelationshipFactory.create(parent=old_favorites)

    merge()

    assert UserList.objects.get(author=kept) == old_favorites
    assert list(old_favorites.children.all()) == [item]


def test_combines_two_old_favorites_lists(old, kept):
    """The kept account gets one Favorites list even if the old one had two"""
    first, second = create_favorites(old), create_favorites(old)
    items = [
        UserListRelationshipFactory.create(parent=parent, position=0).child_id
        for parent in (first, second)
    ]

    merge()

    favorites = UserList.objects.get(author=kept, title=FAVORITES_TITLE)
    assert (
        list(favorites.children.order_by("position").values_list("child_id", flat=True))
        == items
    )


def test_skips_if_private_favorites_would_be_exposed(old, kept):
    """Private favorites don't join a list that anyone with its link can read"""
    create_favorites(kept, privacy_level=PrivacyLevel.unlisted.value)
    old_favorites = create_favorites(old)

    assert "skipped: private favorites would join a list others can read" in merge()

    old_favorites.refresh_from_db()
    assert old_favorites.author == old


def test_skips_if_second_old_favorites_would_be_exposed(old):
    """The same goes for two lists on the old account"""
    for level in (PrivacyLevel.unlisted, PrivacyLevel.private):
        create_favorites(old, privacy_level=level.value)

    assert "skipped: private favorites would join a list others can read" in merge()


@pytest.mark.parametrize(
    "customized",
    [
        {"description": "For the fall"},
        {"privacy_level": PrivacyLevel.unlisted.value},
    ],
)
def test_skips_if_old_favorites_were_customized(old, kept, customized):
    """A list the learner described or shared isn't deleted for its title"""
    create_favorites(kept)
    old_favorites = create_favorites(old, **customized)

    assert "skipped: the old account's Favorites list was customized" in merge()

    old_favorites.refresh_from_db()
    assert old_favorites.author == old


def test_locks_favorites_before_checking_them(old, kept):
    """The lists are read once, locked, so they can't be shared after the check"""
    create_favorites(kept)
    create_favorites(old)

    with CaptureQueriesContext(connection) as queries:
        merge()

    reads = [
        query["sql"]
        for query in queries
        if query["sql"].startswith("SELECT") and f"'{FAVORITES_TITLE}'" in query["sql"]
    ]
    assert len(reads) == 1
    assert reads[0].endswith("FOR UPDATE")


@pytest.mark.parametrize(("old_optin", "kept_optin"), [(False, True), (False, False)])
def test_keeps_email_opt_out(old, kept, mock_keycloak, old_optin, kept_optin):
    """Keycloak hears about an opt-out, or its next update would undo it"""
    Profile.objects.filter(user=old).update(email_optin=old_optin)
    Profile.objects.filter(user=kept).update(email_optin=kept_optin)

    assert "opted out of email, which --commit tells Keycloak" in run()
    mock_keycloak.update_user.assert_not_called()

    output = merge()

    assert Profile.objects.get(user=kept).email_optin is False
    assert "Keycloak told about the email opt-out" in output
    mock_keycloak.update_user.assert_called_once()
    assert mock_keycloak.update_user.call_args.args == (kept.global_id,)
    attributes = mock_keycloak.update_user.call_args.kwargs["attributes"]
    assert attributes.email_optin == 0


def test_does_not_tell_keycloak_without_an_opt_out(old, kept, mock_keycloak):
    """Keycloak isn't written to for anyone else"""
    Profile.objects.filter(user__in=[old, kept]).update(email_optin=True)

    merge()

    mock_keycloak.update_user.assert_not_called()


def test_opt_out_survives_a_scim_update_after_the_commit(
    mocker, old, kept, mock_keycloak
):
    """A SCIM update that waited for the merge can't cancel the opt-out"""
    Profile.objects.filter(user=old).update(email_optin=False)
    original = Command.opt_out_in_keycloak

    def scim_update_first(self, user):
        Profile.objects.filter(user=user).update(email_optin=True)
        original(self, user)

    mocker.patch.object(Command, "opt_out_in_keycloak", scim_update_first)

    assert "Keycloak told about the email opt-out" in merge()

    assert Profile.objects.get(user=kept).email_optin is False
    mock_keycloak.update_user.assert_called_once()


@pytest.mark.parametrize(
    ("configured", "error"),
    [
        (True, KeycloakConnectionError("down")),
        (True, TypeError("unexpected response")),
        (False, None),
    ],
)
def test_reports_an_opt_out_keycloak_missed(
    old, kept, mock_keycloak, configured, error
):
    """The merge stands, and the output says what is left to do by hand"""
    Profile.objects.filter(user=kept).update(email_optin=False)
    mock_keycloak.is_admin_client_configured.return_value = configured
    mock_keycloak.update_user.side_effect = error

    output = merge()

    assert f"Keycloak NOT told that user_id={kept.id} opted out" in output
    assert "Merged 1 accounts" in output
    old.refresh_from_db()
    assert not old.is_active


def test_keeps_certificates_matched_by_old_email(old, kept):
    """A certificate for the old email stays the learner's, or is reported"""
    lettered = ProgramCertificateFactory.create(user_email=old.email)
    unlettered = ProgramCertificateFactory.create(
        user_email=old.email, micromasters_program_id=None
    )

    output = merge()

    assert list(user_certificates(kept)) == [lettered]
    assert f"certificates kept with a new letter: {lettered.pk}" in output
    assert f"certificates that no longer match: {unlettered.pk}" in output
    assert "the emails differ" in output


@pytest.mark.parametrize("source", ["old", "kept"])
def test_keeps_the_scim_id_it_is_told_to(old, kept, source):
    """Keycloak's next write has to reach the kept account"""
    scim_id = {"old": old, "kept": kept}[source].scim_id

    output = run()
    assert f"scim_id: {old.scim_id} on the old account, {kept.scim_id} on" in output
    with pytest.raises(CommandError, match="--commit needs --scim-id-from"):
        run("--commit")
    assert User.objects.get(id=old.id).is_active

    merge("--scim-id-from", source)
    assert User.objects.get(scim_id=scim_id) == kept


def test_skips_if_old_email_is_someone_elses(old, kept):
    """A certificate for a shared address can't be given to either person"""
    third = UserFactory.create(email=old.email.upper())
    certificate = ProgramCertificateFactory.create(user_email=old.email)

    assert "skipped: a third account has the old account's email" in merge()

    assert not user_certificates(kept).exists()
    assert not user_certificates(third).exists()
    old.refresh_from_db()
    assert list(user_certificates(old)) == [certificate]


def test_skips_two_old_accounts_for_one_kept(old):
    """Only one of them can be the account Keycloak writes to"""
    UserFactory.create(global_id=None, scim_external_id=old.scim_external_id)

    output = merge()

    assert output.count("skipped: a third account has the same external id") == 2
    assert "Merged 0 accounts" in output


def test_ignores_certificates_both_emails_match(old, kept):
    """Emails that only differ in case match the same certificates"""
    User.objects.filter(id=old.id).update(email=kept.email.upper())
    certificate = ProgramCertificateFactory.create(user_email=kept.email)

    output = merge()

    assert list(user_certificates(kept)) == [certificate]
    assert "certificates" not in output


def test_reports_revoked_certificates(old, kept):
    """A revoked certificate is reported, because it can be reinstated"""
    certificate = ProgramCertificateFactory.create(
        user_email=old.email, is_revoked=True
    )

    assert f"certificates that no longer match: {certificate.pk}" in merge()


def test_skips_if_both_accounts_have_unsubscribe_links(old, kept):
    """One account can't answer for two uuids, and sent links never expire"""
    kept.unsubscribe_uuid = uuid4()
    kept.save()

    assert "skipped: both accounts have been sent unsubscribe links" in merge()

    old.refresh_from_db()
    assert old.is_active


@pytest.mark.parametrize("changed", ["old", "kept"])
def test_skips_a_pair_that_changed(mocker, old, kept, changed):
    """A pair that stopped being a fork mid-run is skipped, and the run goes on"""
    mocker.patch(
        "users.management.commands.merge_forked_accounts.forked_users",
        return_value=User.objects.filter(id=old.id),
    )
    UserFactory.create(global_id=None, scim_external_id=None)
    if changed == "old":
        User.objects.filter(id=old.id).update(scim_external_id=None)
    else:
        User.objects.filter(id=kept.id).update(global_id=None)

    output = merge()

    assert f"user_id={old.id} skipped: no longer a forked account" in output
    assert "Merged 0 accounts" in output


def test_fills_blank_profile_fields(old, kept):
    """The kept profile's own answers win, and False is an answer"""
    Profile.objects.filter(user=old).update(
        bio="old bio",
        headline="old headline",
        goals=[Profile.Goal.CAREER_GROWTH.value],
        email_optin=True,
        toc_optin=True,
        image="https://example.edu/old.png",
        completed_onboarding=True,
    )
    Profile.objects.filter(user=kept).update(
        bio="", headline="kept headline", goals=[], email_optin=False, toc_optin=None
    )
    topic = LearningResourceTopicFactory.create()
    old.profile.topic_interests.add(topic)

    output = merge()

    profile = Profile.objects.get(user=kept)
    assert profile.bio == "old bio"
    assert profile.headline == "kept headline"
    assert profile.goals == [Profile.Goal.CAREER_GROWTH.value]
    assert profile.email_optin is False
    assert profile.toc_optin is True
    assert profile.image == "https://example.edu/old.png"
    assert profile.completed_onboarding
    assert list(profile.topic_interests.all()) == [topic]
    assert Profile.objects.get(user=old).bio == "old bio"
    # The output names fields, so it can be shared without the learner's data.
    assert "bio" in output
    assert "differ, kept account's stays: name, headline" in output
    assert "old bio" not in output
    assert old.email not in output


def test_keeps_one_letter_per_certificate(old, kept):
    """A letter for a certificate the kept account has one for stays put"""
    certificate = ProgramCertificateFactory.create()
    ProgramLetterFactory.create(user=kept, certificate=certificate)
    duplicate = ProgramLetterFactory.create(user=old, certificate=certificate)
    letter = ProgramLetterFactory.create(user=old)

    output = merge()

    assert f"letters moved, by certificate: {letter.certificate_id}" in output
    assert f"has its own, by certificate: {certificate.pk}" in output
    # Anyone can read a letter whose id they have.
    assert str(letter.id) not in output
    assert str(duplicate.id) not in output
    duplicate.refresh_from_db()
    letter.refresh_from_db()
    assert duplicate.user == old
    assert letter.user == kept


def test_skips_if_a_third_account_has_the_letter(old, kept):
    """A certificate someone else already claimed isn't given to the learner"""
    certificate = ProgramCertificateFactory.create(user_email=old.email)
    third = UserFactory.create()
    ProgramLetterFactory.create(user=third, certificate=certificate)

    assert "skipped: a third account has a letter for one of the" in merge()

    assert list(user_certificates(third)) == [certificate]
    assert not user_certificates(kept).exists()


def test_revoked_certificate_with_a_moved_letter_still_matches(old, kept):
    """The letter keeps it the learner's, so there is nothing to report"""
    certificate = ProgramCertificateFactory.create(
        user_email=old.email, is_revoked=True
    )
    ProgramLetterFactory.create(user=old, certificate=certificate)

    assert "certificates that no longer match" not in merge()

    certificate.is_revoked = False
    certificate.save()
    assert list(user_certificates(kept)) == [certificate]


def test_moved_letter_is_not_duplicated(old, kept):
    """A moved letter already makes the certificate the kept account's"""
    certificate = ProgramCertificateFactory.create(user_email=old.email)
    letter = ProgramLetterFactory.create(user=old, certificate=certificate)

    output = merge()

    assert ProgramLetter.objects.get(certificate=certificate) == letter
    assert list(user_certificates(kept)) == [certificate]
    assert "with a new letter" not in output


def test_reports_access_without_copying_it(old, kept):
    """A merge doesn't grant anyone the old account's permissions"""
    group = GroupFactory.create()
    old.groups.add(group)
    old.is_staff = True
    old.save()

    output = merge()

    kept.refresh_from_db()
    assert not kept.is_staff
    assert not kept.groups.exists()
    assert f"left on the old account: is_staff, group {group.name}" in output


@pytest.mark.parametrize("inactive", ["old", "kept"])
def test_skips_inactive_accounts(old, kept, inactive):
    """An account someone deactivated is left for a person to look at"""
    user = {"old": old, "kept": kept}[inactive]
    user.is_active = False
    user.save()
    user_list = UserListFactory.create(author=old)

    output = merge()

    user_list.refresh_from_db()
    assert user_list.author == old
    assert "skipped: one of the accounts is inactive" in output
    assert "Merged 0 accounts" in output


def test_user_id_limits_the_merge(old):
    """Only the given old accounts are merged"""
    other_kept = UserFactory.create()
    other_old = UserFactory.create(
        global_id=None, scim_external_id=other_kept.global_id
    )

    output = merge("--user-id", str(old.id), "--user-id", str(other_kept.id))

    old.refresh_from_db()
    other_old.refresh_from_db()
    assert not old.is_active
    assert other_old.is_active
    assert f"user_id={other_kept.id} is not a forked account" in output


def test_unlinked_account_without_a_fork_is_left_alone():
    """backfill_global_id handles an account nobody else has claimed"""
    user = UserFactory.create(global_id=None)

    assert "Merged 0 accounts" in merge()

    user.refresh_from_db()
    assert user.is_active
