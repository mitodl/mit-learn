"""Tests for the merge_forked_accounts management command"""

from io import StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from content_feedback.factories import ContentFeedbackFactory
from learning_resources.constants import FAVORITES_TITLE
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
from profiles.models import Profile
from users.management.commands.merge_forked_accounts import (
    COMBINED_RELATIONS,
    LEFT_RELATIONS,
    MOVED_RELATIONS,
)
from website_content.factories import WebsiteContentFactory
from website_content.models import WebsiteContent

User = get_user_model()

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _no_percolate_index(mocker):
    """Don't index the percolate queries the tests create"""
    mocker.patch("learning_resources_search.signals.percolate_query_saved_actions")


@pytest.fixture
def kept():
    """Return the account the learner logs in to now"""
    return UserFactory.create()


@pytest.fixture
def old(kept):
    """Return the account Learn forked from"""
    return UserFactory.create(global_id=None, scim_external_id=kept.global_id)


def run(*args):
    """Run the command and return its output"""
    out = StringIO()
    call_command("merge_forked_accounts", *args, stdout=out)
    return out.getvalue()


def merge(*args):
    """Run the command for real and return its output"""
    return run("--commit", *args)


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
    assert f"learning_resources.UserList: {user_list.id}" in output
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
    kept.unsubscribe_uuid = None
    kept.save()
    unsubscribe_uuid = old.unsubscribe_uuid
    email, username = old.email, old.username

    assert "Merged 1 accounts" in merge()

    old.refresh_from_db()
    kept.refresh_from_db()
    assert not old.is_active
    assert not old.has_usable_password()
    assert old.scim_external_id is None
    assert kept.is_active
    assert kept.unsubscribe_uuid == unsubscribe_uuid
    assert not User.objects.filter(email=email).exists()
    assert not User.objects.filter(username=username).exists()
    assert "Merged 0 accounts" in merge()


def test_combines_favorites(old, kept):
    """The kept account has one Favorites list, with no resource in it twice"""
    favorites = UserListFactory.create(author=kept, title=FAVORITES_TITLE)
    old_favorites = UserListFactory.create(author=old, title=FAVORITES_TITLE)
    shared = UserListRelationshipFactory.create(parent=favorites, position=4).child
    UserListRelationshipFactory.create(parent=old_favorites, child=shared, position=0)
    first, second = (
        UserListRelationshipFactory.create(parent=old_favorites, position=n).child
        for n in (1, 2)
    )

    merge()

    assert UserList.objects.get(title=FAVORITES_TITLE) == favorites
    assert list(favorites.children.values_list("child_id", "position")) == [
        (shared.id, 4),
        (first.id, 5),
        (second.id, 6),
    ]


def test_moves_favorites_if_kept_has_none(old, kept):
    """The old Favorites list moves whole if there's nothing to combine it with"""
    old_favorites = UserListFactory.create(author=old, title=FAVORITES_TITLE)
    item = UserListRelationshipFactory.create(parent=old_favorites)

    merge()

    assert UserList.objects.get(author=kept) == old_favorites
    assert list(old_favorites.children.all()) == [item]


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
    # The output names fields, so it can be shared without the learner's data.
    assert "bio" in output
    assert "old bio" not in output
    assert old.email not in output


def test_keeps_one_letter_per_certificate(old, kept):
    """A letter for a certificate the kept account has one for stays put"""
    certificate = ProgramCertificateFactory.create()
    ProgramLetterFactory.create(user=kept, certificate=certificate)
    duplicate = ProgramLetterFactory.create(user=old, certificate=certificate)
    letter = ProgramLetterFactory.create(user=old)

    merge()

    duplicate.refresh_from_db()
    letter.refresh_from_db()
    assert duplicate.user == old
    assert letter.user == kept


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
    assert f"access not copied: is_staff, group {group.name}" in output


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
