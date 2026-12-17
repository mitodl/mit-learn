"""Merge the second account Learn created for some learners into one"""

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.management import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Max, Q
from mitol.keycloak import api as keycloak_api

from learning_resources.constants import (
    FAVORITES_DESCRIPTION,
    FAVORITES_TITLE,
    PrivacyLevel,
)
from learning_resources.models import UserList
from profiles.api import sync_email_optin_to_keycloak
from profiles.models import Profile, ProgramCertificate, ProgramLetter
from profiles.views import user_certificates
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
# access nobody asked for, so the command reports what stays behind.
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
    return not value and value is not False


def compare_profiles(old_profile, profile):
    """
    Sort the old profile's values into the ones to take and the ones to leave.

    :returns: the fields to take from the old profile, and the fields where both
        have a value and the kept one's stays
    :rtype: tuple[list[str], list[str]]
    """
    has_image = any(getattr(profile, field) for field in PROFILE_IMAGE_FIELDS)
    take, differ = [], []
    for field in (*PROFILE_FIELDS, *PROFILE_IMAGE_FIELDS, *PROFILE_FLAGS):
        value, kept_value = getattr(old_profile, field), getattr(profile, field)
        if is_blank(value) or value == kept_value:
            continue
        if field in PROFILE_FLAGS and not value:
            continue
        if field in PROFILE_IMAGE_FIELDS:
            # One picture in several sizes, so all of it or none of it.
            is_taken = not has_image
        elif field in PROFILE_FLAGS:
            is_taken = True
        else:
            # An opt-out stands, since the old account's subscriptions move.
            is_taken = is_blank(kept_value) or (field == "email_optin" and not value)
        (take if is_taken else differ).append(field)
    return take, differ


def merge_profile(old, kept):
    """
    Fill what the kept profile is missing from the old one.

    :returns: the fields taken from the old profile, and the fields where both
        had a value and the kept one's stayed
    :rtype: tuple[list[str], list[str]]
    """
    profiles = {
        profile.user_id: profile
        for profile in Profile.objects.select_for_update()
        .filter(user__in=[old, kept])
        .order_by("id")
    }
    if old.id not in profiles:
        return [], []
    old_profile = profiles[old.id]
    profile = profiles.get(kept.id) or Profile.objects.create(user=kept)

    taken, differ = compare_profiles(old_profile, profile)
    for field in taken:
        setattr(profile, field, getattr(old_profile, field))
    if taken:
        profile.save(update_fields=[*taken, "updated_at"])

    old_topics = set(old_profile.topic_interests.all())
    topics = set(profile.topic_interests.all())
    if old_topics and not topics:
        profile.topic_interests.set(old_topics)
        taken.append("topic_interests")
    elif old_topics - topics:
        differ.append("topic_interests")
    return taken, differ


def opted_out(user):
    """Return True if the user opted out of email"""
    return Profile.objects.filter(user=user, email_optin=False).exists()


def lock_favorites(old, kept):
    """
    Return the Favorites lists a merge combines, locked so they can't change.

    Learn looks the list up by title and expects one per user. The kept
    account's is used if it has one, and otherwise the old account's first.

    :returns: the list to keep, and the old account's lists to empty into it
    :rtype: tuple[UserList | None, list[UserList]]
    """
    lists = list(
        UserList.objects.select_for_update()
        .filter(author__in=[old, kept], title=FAVORITES_TITLE)
        .order_by("id")
    )
    old_lists = [favorites for favorites in lists if favorites.author_id == old.id]
    kept_lists = [favorites for favorites in lists if favorites.author_id == kept.id]
    target = next(iter([*kept_lists, *old_lists]), None)
    return target, [favorites for favorites in old_lists if favorites != target]


def favorites_skip_reason(target, emptied):
    """Return why these Favorites lists can't be combined, or None"""
    if any(
        favorites.description not in ("", FAVORITES_DESCRIPTION)
        or favorites.privacy_level != PrivacyLevel.private.value
        for favorites in emptied
    ):
        # Anyone can call a list Favorites. Deleting this one would lose its
        # description or break its share link.
        return "the old account's Favorites list was customized"
    if emptied and target.privacy_level != PrivacyLevel.private.value:
        return "private favorites would join a list others can read"
    return None


def merge_favorites(target, emptied):
    """
    Move the items of some Favorites lists into another, and delete the lists.

    The old account's other lists move whole, so this runs before they do.

    :returns: the learning resource ids added to the list, the ones it already
        had, and the ids of the lists that were emptied and deleted
    :rtype: tuple[list[int], list[int], list[int]]
    """
    added, already_there, deleted = [], [], []
    if target is None:
        return added, already_there, deleted
    present = set(target.children.values_list("child_id", flat=True))
    last = target.children.aggregate(last=Max("position"))["last"]
    position = 0 if last is None else last + 1
    for favorites in emptied:
        for item in favorites.children.order_by("position", "id"):
            if item.child_id in present:
                already_there.append(item.child_id)
                continue
            item.parent = target
            item.position = position
            item.save()
            position += 1
            present.add(item.child_id)
            added.append(item.child_id)
        target.topics.add(*favorites.topics.all())
        deleted.append(favorites.id)
        favorites.delete()
    return added, already_there, deleted


def move_letters(old, kept):
    """
    Move program letters, except for certificates the kept account has one for.

    Learn expects one letter per user and certificate. A letter left behind
    still opens at its shared link, which doesn't depend on its user.

    :returns: the certificate ids of the letters moved, and of the letters left.
        Not the letter ids: anyone who has one can read the learner's letter.
    :rtype: tuple[list[str | None], list[str | None]]
    """
    kept_certificates = set(
        ProgramLetter.objects.filter(user=kept, certificate__isnull=False).values_list(
            "certificate_id", flat=True
        )
    )
    moved, left = [], []
    for letter in ProgramLetter.objects.filter(user=old).order_by("id"):
        if letter.certificate_id in kept_certificates:
            left.append(letter.certificate_id)
            continue
        if letter.certificate_id is not None:
            kept_certificates.add(letter.certificate_id)
        letter.user = kept
        letter.save(update_fields=["user"])
        moved.append(letter.certificate_id)
    return moved, left


def keep_certificates(certificates, kept):
    """
    Keep the certificates that only matched the old account's email.

    A letter makes a certificate its user's whatever their email is, so this
    creates one where the program has letters. It won't for a revoked one.

    :param certificates: what the old account matched. Pass them once it is
        retired, when only the kept account's own matches are left.
    :returns: the ids of the certificates kept, and of those that no longer match
    :rtype: tuple[list[str], list[str]]
    """
    matched = set(user_certificates(kept).values_list("pk", flat=True))
    # A letter keeps a revoked certificate the learner's too, if it's reinstated.
    matched.update(
        ProgramLetter.objects.filter(user=kept).values_list("certificate_id", flat=True)
    )
    unmatched = [cert for cert in certificates if cert.pk not in matched]
    lettered = [cert for cert in unmatched if cert.has_program_letter]
    ProgramLetter.objects.bulk_create(
        ProgramLetter(user=kept, certificate=cert) for cert in lettered
    )
    return (
        [cert.pk for cert in lettered],
        [cert.pk for cert in unmatched if not cert.has_program_letter],
    )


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


def left_behind(old):
    """Describe what stays on the old account, for someone to check"""
    left = [flag for flag in ("is_staff", "is_superuser") if getattr(old, flag)]
    left += [f"group {name}" for name in old.groups.values_list("name", flat=True)]
    for label, field in LEFT_RELATIONS:
        manager = apps.get_model(label)._base_manager  # noqa: SLF001
        count = manager.filter(**{field: old}).count()
        if count and label != "users.User_groups":
            left.append(f"{count} {label}")
    return left


def old_certificates(old, kept):
    """
    Return the old account's certificates, and revoked ones for its email.

    A revocation can be reversed, and the certificate then has to match someone.
    """
    certificates = list(user_certificates(old).order_by("pk"))
    if old.email and old.email.lower() != kept.email.lower():
        certificates += ProgramCertificate.objects.filter(
            user_email__iexact=old.email, is_revoked=True
        ).order_by("pk")
    return certificates


def retire(old, kept, *, scim_id_from):
    """
    Deactivate the old account and release what identifies the learner.

    Keycloak's SCIM client addresses a row by scim_id, so it would otherwise go
    on updating the old row, and could reactivate it. Usernames are unique, and
    mitol-django-apigateway, which Learn is moving to, refuses to create an
    account whose email only an inactive one holds.
    """
    scim_id, external_id = old.scim_id, old.scim_external_id
    unsubscribe_uuid = old.unsubscribe_uuid
    marker = f"merged-{old.pk}-into-{kept.pk}"

    old.unsubscribe_uuid = None
    old.is_active = False
    old.email = ""
    old.username = marker
    old.scim_username = None
    # Not None: SCIM responses that list this row need an id.
    old.scim_id = marker
    old.scim_external_id = None
    old.set_unusable_password()
    old.save()

    kept.scim_external_id = external_id
    if scim_id_from == "old":
        kept.scim_id = scim_id
    if kept.unsubscribe_uuid is None:
        # Emails sent to the old account link to its uuid.
        kept.unsubscribe_uuid = unsubscribe_uuid
    kept.save(
        update_fields=["scim_id", "scim_external_id", "unsubscribe_uuid", "updated_on"]
    )


class Command(BaseCommand):
    """
    Merge forked accounts into the account each learner logs in to now.

    Learn created a second account for some learners, because the first had no
    global_id. The second holds their Keycloak id as its global_id. The first
    only has it as scim_external_id, so nobody can log in to it, and its
    profile, lists and subscriptions are out of reach.

    This moves them to the second account and deactivates the first. Where both
    accounts have a value, the second account's is kept, except that an email
    opt-out on either one is, and Keycloak is told about it. It only reports what
    it would do unless --commit is given.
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
        parser.add_argument(
            "--scim-id-from",
            choices=["old", "kept"],
            help=(
                "Which account Keycloak's SCIM client writes to, which the kept "
                "account takes the scim_id of. --commit needs it, and Learn can't "
                "tell. Look up the scim_ids a dry run prints in Keycloak's "
                "mapping, and use --user-id if the pairs aren't all the same."
            ),
        )

    def handle(self, *args, **options):  # noqa: ARG002
        """Merge each forked account, one transaction per account"""
        if options["commit"] and options["scim_id_from"] is None:
            msg = "--commit needs --scim-id-from"
            raise CommandError(msg)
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
                kept = self.merge(user_id, options["scim_id_from"])
                # Read before the commit: a SCIM update waiting for these rows
                # can opt the learner back in as soon as they are released.
                opt_out = kept is not None and opted_out(kept)
                if not options["commit"]:
                    transaction.set_rollback(True)
            merged += kept is not None
            # After the commit, so a SCIM update Keycloak answers with sees it.
            if options["commit"] and opt_out:
                self.opt_out_in_keycloak(kept)

        if options["commit"]:
            self.stdout.write(f"Merged {merged} accounts")
        else:
            self.stdout.write(f"Dry run: would merge {merged} accounts. Nothing saved.")

    def opt_out_in_keycloak(self, user):
        """
        Tell Keycloak the learner opted out of email.

        Its SCIM updates set email_optin, and one that doesn't say otherwise
        opts the learner in.
        """
        Profile.objects.filter(user=user).update(email_optin=False)
        reason = "its admin client isn't configured"
        try:
            if keycloak_api.is_admin_client_configured():
                sync_email_optin_to_keycloak(user, email_optin=False)
                self.stdout.write("  Keycloak told about the email opt-out")
                return
        except Exception as exc:  # noqa: BLE001
            # Whatever it is, this merge is saved and the next ones can go on.
            reason = type(exc).__name__
        self.stdout.write(
            f"  Keycloak NOT told that user_id={user.id} opted out of email "
            f"({reason}). Set it there, or its next update opts them back in"
        )

    def skip_reason(self, old, kept, favorites):
        """Return why a pair has to be left for a person, or None"""
        if not (old.is_active and kept.is_active):
            # Someone may have deactivated it on purpose.
            return "one of the accounts is inactive"
        others = User.objects.exclude(id__in=[old.id, kept.id])
        if others.filter(scim_external_id=old.scim_external_id).exists():
            return "a third account has the same external id"
        if old.email and others.filter(email__iexact=old.email).exists():
            # The address may be someone else's now, and certificates go by it.
            return "a third account has the old account's email"
        if (
            ProgramLetter.objects.filter(certificate__in=old_certificates(old, kept))
            .exclude(user__in=[old, kept])
            .exists()
        ):
            # They had the old account's email before, so whose is it?
            return "a third account has a letter for one of the certificates"
        if old.unsubscribe_uuid and kept.unsubscribe_uuid:
            # An account has one uuid, and the links in sent emails don't expire.
            return "both accounts have been sent unsubscribe links"
        return favorites_skip_reason(*favorites)

    def merge(self, user_id, scim_id_from):
        """
        Merge one forked account, reporting ids and field names but no values.

        :returns: the kept account, or None if the pair was skipped
        :rtype: User | None
        """
        # Locked in id order. A login or a SCIM update can have changed either
        # row since the list was made, so check them again.
        external_id = User.objects.values_list("scim_external_id", flat=True).get(
            id=user_id
        )
        pair = Q(id=user_id)
        if external_id:
            pair |= Q(global_id=external_id)
        rows = {
            user.id: user
            for user in User.objects.select_for_update().filter(pair).order_by("id")
        }
        old = rows.pop(user_id)
        kept = next(iter(rows.values()), None)
        if (
            kept is None
            or old.global_id is not None
            or old.scim_external_id != kept.global_id
        ):
            self.stdout.write(f"user_id={old.id} skipped: no longer a forked account")
            return None

        self.stdout.write(f"user_id={old.id} into user_id={kept.id}")
        self.stdout.write(
            f"  scim_id: {old.scim_id} on the old account, {kept.scim_id} on the "
            f"kept one, which {'has' if kept.scim_external_id else 'lacks'} an "
            "external id"
        )
        favorites = lock_favorites(old, kept)
        if reason := self.skip_reason(old, kept, favorites):
            self.stdout.write(f"  skipped: {reason}")
            return None

        self.report("left on the old account", left_behind(old))
        if old.email.lower() != kept.email.lower():
            self.stdout.write("  the emails differ, the kept account's stays")

        taken, differ = merge_profile(old, kept)
        self.report("profile fields taken from the old account", taken)
        self.report("profile fields that differ, kept account's stays", differ)
        if opted_out(kept):
            self.stdout.write("  opted out of email, which --commit tells Keycloak")
        added, already_there, deleted = merge_favorites(*favorites)
        self.report("favorites added", added)
        self.report("favorites already there", already_there)
        self.report("favorites lists deleted", deleted)
        moved, left = move_letters(old, kept)
        self.report("letters moved, by certificate", moved)
        self.report("letters left, the kept account has its own, by certificate", left)
        self.report("subscriptions moved", move_subscriptions(old, kept))
        for label, field in (
            ("learning_resources.UserList", "author"),
            *MOVED_RELATIONS,
        ):
            self.report(f"{label} moved", move_rows(label, field, old, kept))

        certificates = old_certificates(old, kept)
        retire(old, kept, scim_id_from=scim_id_from)
        lettered, unmatched = keep_certificates(certificates, kept)
        self.report("certificates kept with a new letter", lettered)
        self.report("certificates that no longer match", unmatched)
        return kept

    def report(self, name, items):
        """Write one line of the report, if there's anything to say"""
        if items:
            self.stdout.write(f"  {name}: {', '.join(str(item) for item in items)}")
