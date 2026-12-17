"""Merge the second account Learn created for some learners into one"""

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.management import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Max

from learning_resources.constants import FAVORITES_TITLE
from learning_resources.models import UserList
from profiles.models import Profile, ProgramLetter
from users.management.commands.backfill_global_id import (
    claimed_elsewhere,
    unlinked_users,
)

User = get_user_model()

# Every relation to a user is in one of these three. The test checks that, so a
# new model has to say what a merge does with its rows.

# Rows that only need to point at the kept account.
MOVED_RELATIONS = (
    ("learning_resources.LearningPath", "author"),
    ("learning_resources.CredentialMetadataGenerationLog", "generated_by"),
    ("website_content.WebsiteContent", "user"),
    ("website_content.WebsiteContentImageUpload", "user"),
    ("content_feedback.ContentFeedback", "user"),
)
# Rows that can clash with one the kept account has. Each has its own function.
COMBINED_RELATIONS = (
    ("profiles.Profile", "user"),
    ("profiles.ProgramLetter", "user"),
    ("learning_resources.UserList", "author"),
    ("learning_resources_search.PercolateQuery_users", "user"),
)
# Credentials, the audit log and permissions. Moving permissions would grant
# access nobody asked for, so the command reports them instead.
LEFT_RELATIONS = (
    ("admin.LogEntry", "user"),
    ("guardian.UserObjectPermission", "user"),
    ("users.User_groups", "user"),
    ("users.User_user_permissions", "user"),
    ("oauth2_provider.Application", "user"),
    ("oauth2_provider.Grant", "user"),
    ("oauth2_provider.AccessToken", "user"),
    ("oauth2_provider.RefreshToken", "user"),
    ("oauth2_provider.IDToken", "user"),
    ("oauth2_provider.DeviceGrant", "user"),
)

PROFILE_FIELDS = (
    "name",
    "headline",
    "bio",
    "location",
    "goals",
    "certificate_desired",
    "current_education",
    "time_commitment",
    "delivery",
    "email_optin",
    "toc_optin",
)
PROFILE_IMAGE_FIELDS = (
    "image",
    "image_small",
    "image_medium",
    "image_file",
    "image_small_file",
    "image_medium_file",
)
PROFILE_FLAGS = ("has_logged_in", "completed_onboarding")


def forked_users():
    """Return the unlinked users whose external id is another user's global_id"""
    return unlinked_users().filter(claimed_elsewhere())


def is_blank(value):
    """Return True if a profile field was never filled in. False is an answer."""
    return value is None or value in ("", [], {})


def merge_profile(old, kept):
    """
    Fill what the kept profile is missing from the old one.

    :returns: the names of the fields that were filled
    :rtype: list[str]
    """
    old_profile = Profile.objects.filter(user=old).first()
    if old_profile is None:
        return []
    profile, _ = Profile.objects.get_or_create(user=kept)

    filled = [
        field
        for field in PROFILE_FIELDS
        if is_blank(getattr(profile, field))
        and not is_blank(getattr(old_profile, field))
    ]
    # One picture in several sizes, so all of it or none of it.
    if not any(getattr(profile, field) for field in PROFILE_IMAGE_FIELDS):
        filled += [
            field for field in PROFILE_IMAGE_FIELDS if getattr(old_profile, field)
        ]
    filled += [
        field
        for field in PROFILE_FLAGS
        if getattr(old_profile, field) and not getattr(profile, field)
    ]
    for field in filled:
        setattr(profile, field, getattr(old_profile, field))
    if filled:
        profile.save()

    if old_profile.topic_interests.exists() and not profile.topic_interests.exists():
        profile.topic_interests.set(old_profile.topic_interests.all())
        filled.append("topic_interests")
    return filled


def merge_favorites(old, kept):
    """
    Move the old Favorites items into the kept account's Favorites list.

    Learn looks the list up by title and expects one per user.

    :returns: the ids of the learning resources added
    :rtype: list[int]
    """
    favorites = (
        UserList.objects.filter(author=kept, title=FAVORITES_TITLE)
        .order_by("id")
        .first()
    )
    added = []
    if favorites is None:
        return added
    present = set(favorites.children.values_list("child_id", flat=True))
    last = favorites.children.aggregate(last=Max("position"))["last"]
    position = 0 if last is None else last + 1
    for old_favorites in UserList.objects.filter(author=old, title=FAVORITES_TITLE):
        for item in old_favorites.children.order_by("position", "id"):
            if item.child_id in present:
                continue
            item.parent = favorites
            item.position = position
            item.save()
            position += 1
            present.add(item.child_id)
            added.append(item.child_id)
        favorites.topics.add(*old_favorites.topics.all())
        old_favorites.delete()
    return added


def move_letters(old, kept):
    """
    Move program letters, except for certificates the kept account has one for.

    Learn expects one letter per user and certificate. A letter left behind
    still opens at its shared link, which doesn't depend on its user.

    :returns: the ids of the letters moved
    :rtype: list[uuid.UUID]
    """
    kept_certificates = ProgramLetter.objects.filter(
        user=kept, certificate__isnull=False
    ).values_list("certificate_id", flat=True)
    letters = ProgramLetter.objects.filter(user=old).exclude(
        certificate_id__in=list(kept_certificates)
    )
    moved = list(letters.values_list("id", flat=True))
    ProgramLetter.objects.filter(id__in=moved).update(user=kept)
    return moved


def move_subscriptions(old, kept):
    """
    Move search and channel subscriptions.

    :returns: the ids of the subscribed queries
    :rtype: list[int]
    """
    queries = list(old.percolate_queries.all())
    kept.percolate_queries.add(*queries)
    old.percolate_queries.clear()
    return [query.id for query in queries]


def move_rows(label, field, old, kept):
    """
    Point a model's rows at the kept account, soft-deleted ones included.

    :returns: the primary keys of the rows moved
    :rtype: list
    """
    # Not all_objects: safedelete lists soft-deleted rows there, but its update()
    # leaves them out.
    manager = apps.get_model(label)._base_manager  # noqa: SLF001
    moved = list(manager.filter(**{field: old}).values_list("pk", flat=True))
    updated = manager.filter(pk__in=moved).update(**{field: kept})
    if updated != len(moved):
        msg = f"Moved {updated} of {len(moved)} {label} rows from user {old.id}"
        raise CommandError(msg)
    return moved


def access_not_copied(old):
    """Describe the old account's permissions, which a merge doesn't copy"""
    access = [flag for flag in ("is_staff", "is_superuser") if getattr(old, flag)]
    access += [f"group {name}" for name in old.groups.values_list("name", flat=True)]
    permissions = old.user_permissions.count() + old.userobjectpermission_set.count()
    if permissions:
        access.append(f"{permissions} permissions")
    return access


def retire(old, kept):
    """
    Deactivate the old account and release what identifies the learner.

    Its email and username would block a new signup with that address, and its
    external id is what marks it as a fork.
    """
    # Unsubscribe links in emails sent to the old account use its uuid.
    unsubscribe_uuid = old.unsubscribe_uuid
    old.unsubscribe_uuid = None
    old.is_active = False
    old.email = ""
    old.username = f"merged-{old.pk}-into-{kept.pk}"
    old.scim_username = None
    old.scim_external_id = None
    old.set_unusable_password()
    old.save()
    if kept.unsubscribe_uuid is None and unsubscribe_uuid is not None:
        kept.unsubscribe_uuid = unsubscribe_uuid
        kept.save(update_fields=["unsubscribe_uuid", "updated_on"])


class Command(BaseCommand):
    """
    Merge forked accounts into the account each learner logs in to now.

    Learn created a second account for some learners, because the first had no
    global_id. The second holds their Keycloak id as its global_id. The first
    only has it as scim_external_id, so nobody can log in to it, and its
    profile, lists and subscriptions are out of reach.

    This moves them to the second account and deactivates the first. Where both
    accounts have a value, the second account's is kept. It only reports what it
    would do unless --commit is given.
    """

    help = __doc__

    def add_arguments(self, parser):
        """Add command arguments"""
        parser.add_argument(
            "--commit",
            action="store_true",
            help="Save the merges. Without it, every change is rolled back.",
        )
        parser.add_argument(
            "--user-id",
            type=int,
            action="append",
            help="Only merge this old account. Can be given more than once.",
        )

    def handle(self, *args, **options):  # noqa: ARG002
        """Merge each forked account, one transaction per account"""
        forked = forked_users().order_by("id")
        if options["user_id"]:
            forked = forked.filter(id__in=options["user_id"])
            for user_id in sorted(
                set(options["user_id"]) - set(forked.values_list("id", flat=True))
            ):
                self.stdout.write(f"user_id={user_id} is not a forked account")

        merged = 0
        for user_id in list(forked.values_list("id", flat=True)):
            with transaction.atomic():
                merged += self.merge(user_id)
                if not options["commit"]:
                    transaction.set_rollback(True)

        if options["commit"]:
            self.stdout.write(f"Merged {merged} accounts")
        else:
            self.stdout.write(f"Dry run: would merge {merged} accounts. Nothing saved.")

    def merge(self, user_id):
        """
        Merge one forked account, reporting ids and field names but no values.

        :returns: True if it was merged, False if it was skipped
        :rtype: bool
        """
        external_id = User.objects.values_list("scim_external_id", flat=True).get(
            id=user_id
        )
        # Locked in id order, and read again: a login or a SCIM update can change
        # either row after the list was made.
        rows = {
            user.id: user
            for user in User.objects.select_for_update()
            .filter(id__in=[user_id, User.objects.get(global_id=external_id).id])
            .order_by("id")
        }
        old = rows.pop(user_id)
        (kept,) = rows.values()
        self.stdout.write(f"user_id={old.id} into user_id={kept.id}")
        if old.global_id is not None or old.scim_external_id != kept.global_id:
            self.stdout.write("  skipped: no longer a forked account")
            return False
        if not (old.is_active and kept.is_active):
            # Someone may have deactivated it on purpose.
            self.stdout.write("  skipped: one of the accounts is inactive")
            return False

        access = access_not_copied(old)
        # Favorites first, so the old list is gone before the others move.
        changes = {
            "profile fields filled": merge_profile(old, kept),
            "favorites added": merge_favorites(old, kept),
            "learning_resources.UserList": move_rows(
                "learning_resources.UserList", "author", old, kept
            ),
            "profiles.ProgramLetter": move_letters(old, kept),
            "subscriptions": move_subscriptions(old, kept),
            **{
                label: move_rows(label, field, old, kept)
                for label, field in MOVED_RELATIONS
            },
        }
        retire(old, kept)

        for name, items in changes.items():
            if items:
                self.stdout.write(f"  {name}: {', '.join(str(item) for item in items)}")
        if access:
            self.stdout.write(f"  access not copied: {', '.join(access)}")
        return True
