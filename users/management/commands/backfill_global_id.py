"""Link SCIM-provisioned users to their Keycloak subject by setting global_id"""

from argparse import ArgumentTypeError

from django.contrib.auth import get_user_model
from django.core.management import BaseCommand
from django.db import IntegrityError, transaction
from django.db.models import Exists, F, OuterRef
from keycloak.exceptions import KeycloakGetError
from mitol.keycloak import api as keycloak_api

from main.utils import now_in_utc

User = get_user_model()

HTTP_NOT_FOUND = 404


def positive_int(value):
    """Parse a command-line integer that must be at least 1"""
    number = int(value)
    if number < 1:
        msg = f"must be at least 1, got {number}"
        raise ArgumentTypeError(msg)
    return number


def unlinked_users():
    """Return users with no global_id whose SCIM external id could supply one"""
    return User.objects.filter(
        global_id__isnull=True, scim_external_id__isnull=False
    ).exclude(scim_external_id="")


def claimed_elsewhere():
    """Match a row whose external id is already another row's global_id"""
    return Exists(User.objects.filter(global_id=OuterRef("scim_external_id")))


def shared_with_unlinked():
    """Match a row whose external id is also on another unlinked row"""
    return Exists(
        unlinked_users()
        .filter(scim_external_id=OuterRef("scim_external_id"))
        .exclude(pk=OuterRef("pk"))
    )


def linkable_users():
    """Return the unlinked users whose external id names only them"""
    return unlinked_users().exclude(claimed_elsewhere()).exclude(shared_with_unlinked())


def still_unlinked(pairs):
    """Return the (id, external id) pairs whose user still has no global_id"""
    unlinked = set(
        User.objects.filter(
            id__in=[user_id for user_id, _ in pairs], global_id__isnull=True
        ).values_list("id", flat=True)
    )
    return [pair for pair in pairs if pair[0] in unlinked]


class Command(BaseCommand):
    """
    Set global_id from scim_external_id for users that SCIM provisioned
    without one.

    mitol-django-scim releases before global_id was stamped on create left the
    Keycloak subject only in scim_external_id. Nothing links such a row when its
    user logs in: the gateway looks users up by global_id, and creating a second
    account fails on the username they share, so the user can't log in.

    Rows whose external id is already another row's global_id, or is shared
    with another unlinked row, are skipped and listed. Those are duplicate
    accounts for one Keycloak subject: linking one of them by id order would
    pick an account arbitrarily, so they need a merge, not a link.
    """

    help = __doc__

    def add_arguments(self, parser):
        """Add command arguments"""
        parser.add_argument(
            "--batch-size",
            type=positive_int,
            default=1000,
            help="Number of rows to update per transaction",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would change without writing",
        )
        parser.add_argument(
            "--verify-sample",
            type=positive_int,
            metavar="N",
            help=(
                "Look up N random candidates in Keycloak and report how many "
                "name a live user, then exit without writing"
            ),
        )

    def handle(self, *args, **options):  # noqa: ARG002
        """Report duplicates, then sample, dry-run, or backfill"""
        candidates = unlinked_users()
        claimed = list(
            candidates.filter(claimed_elsewhere())
            .order_by("id")
            .values_list("id", "scim_external_id")
        )
        shared = list(
            candidates.filter(shared_with_unlinked())
            .exclude(claimed_elsewhere())
            .order_by("scim_external_id", "id")
            .values_list("id", "scim_external_id")
        )
        self.stdout.write(
            f"{candidates.count()} users have no global_id and a SCIM external id. "
            f"Skipping {len(claimed)} whose id is another user's global_id and "
            f"{len(shared)} that share their id with another unlinked user."
        )
        for user_id, external_id in claimed:
            self.stdout.write(
                f"  needs merge: user_id={user_id} {external_id} is another "
                "user's global_id"
            )
        for user_id, external_id in shared:
            self.stdout.write(
                f"  needs merge: user_id={user_id} {external_id} is on another "
                "unlinked user"
            )

        if options["verify_sample"] is not None:
            self.verify_sample(options["verify_sample"])
            return
        if options["dry_run"]:
            self.stdout.write(
                f"Would set global_id on {linkable_users().count()} users"
            )
            return

        updated, conflicts, skipped = self.backfill(options["batch_size"])
        self.stdout.write(
            f"Set global_id on {updated} users; {len(conflicts)} conflicted "
            f"with a concurrent write; {len(skipped)} were no longer linkable "
            "when updated"
        )
        for user_id, external_id in conflicts:
            self.stdout.write(
                f"  backfill_global_id_conflict: user_id={user_id} {external_id}"
            )
        for user_id, external_id in skipped:
            self.stdout.write(f"  no longer linkable: user_id={user_id} {external_id}")

    def verify_sample(self, size):
        """Check that a random sample of external ids names a Keycloak user"""
        client = keycloak_api.get_admin_client()
        sample = (
            linkable_users().order_by("?").values_list("id", "scim_external_id")[:size]
        )
        missing = []
        for user_id, external_id in sample:
            try:
                client.get_user(external_id)
            except KeycloakGetError as exc:
                if exc.response_code != HTTP_NOT_FOUND:
                    raise
                missing.append((user_id, external_id))
        self.stdout.write(
            f"{len(sample) - len(missing)} of {len(sample)} sampled external ids "
            "name a Keycloak user"
        )
        for user_id, external_id in missing:
            self.stdout.write(f"  not in Keycloak: user_id={user_id} {external_id}")

    def backfill(self, batch_size):
        """
        Link candidates in primary key order, one transaction per batch.

        A batch can still hit the global_id unique constraint if another row
        takes one of its ids after the batch is selected (e.g. a SCIM PUT sets
        global_id from externalId). That batch is rolled back and retried row
        by row, so only the conflicting rows are skipped. A row that stopped
        being linkable after its batch was selected (see link) is reported
        apart from those, as it is left unlinked without a conflict.

        :returns: the number of rows linked, the (id, external id) pairs that
            conflicted, and those that were no longer linkable
        """
        updated = 0
        conflicts = []
        skipped = []
        last_id = 0
        while True:
            batch = list(
                linkable_users()
                .filter(id__gt=last_id)
                .order_by("id")
                .values_list("id", "scim_external_id")[:batch_size]
            )
            if not batch:
                return updated, conflicts, skipped
            last_id = batch[-1][0]
            try:
                with transaction.atomic():
                    linked = self.link([user_id for user_id, _ in batch])
            except IntegrityError:
                for pair in batch:
                    try:
                        with transaction.atomic():
                            linked = self.link([pair[0]])
                    except IntegrityError:
                        conflicts.append(pair)
                        continue
                    updated += linked
                    if not linked:
                        skipped += still_unlinked([pair])
            else:
                updated += linked
                if linked < len(batch):
                    skipped += still_unlinked(batch)
            self.stdout.write(f"Linked {updated} users so far (through id {last_id})")

    def link(self, user_ids):
        """
        Set global_id on the given users that are still linkable.

        The eligibility filter is applied again in the UPDATE itself, so a row
        that gained a duplicate (or lost its external id) after the batch was
        selected is left alone rather than linked.
        """
        return (
            linkable_users()
            .filter(id__in=user_ids)
            .update(global_id=F("scim_external_id"), updated_on=now_in_utc())
        )
