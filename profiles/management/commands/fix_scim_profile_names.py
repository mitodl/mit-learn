"""
Replace profile names that hold a SCIM name object with the user's full name.

The SCIM adapter used to fall back to the SCIM `name` attribute when `fullName`
was missing, saving it as a string like "{'familyName': 'Doe', 'givenName':
'Jane'}". The same payload set the user's first_name and last_name, so the name
is rebuilt from those. A profile whose user has neither is skipped and listed
by id for manual review.

Reports what would change by default. Pass --apply to update the profiles.
"""  # noqa: INP001

from django.core.management import BaseCommand
from django.template.defaultfilters import pluralize

from profiles.models import Profile

UPDATE_BATCH_SIZE = 5000

UNNAMED_IDS_SHOWN = 100

# str() of a dict whose first key is a SCIM name sub-attribute
SCIM_NAME_SUBATTRIBUTES = (
    "formatted|familyName|givenName|middleName|honorificPrefix|honorificSuffix"
)
SCIM_NAME_DICT_REGEX = rf"^\{{'({SCIM_NAME_SUBATTRIBUTES})': "


def _profiles_with_scim_name_dicts():
    """Profiles whose name is a SCIM name object saved as a string"""
    return Profile.objects.filter(name__regex=SCIM_NAME_DICT_REGEX)


def _unnamed(profiles):
    """Profiles whose user has no first or last name to rebuild one from"""
    return profiles.filter(user__first_name="", user__last_name="")


def fix_profile_names():
    """
    Set each affected profile's name to its user's first and last name.

    Profiles are updated in batches with bulk_update, so no save signals run
    and updated_at is unchanged. Fixed profiles drop out of the query, so an
    interrupted run can be repeated.

    :returns: how many profiles were fixed, and the ids of those skipped
    :rtype: tuple[int, list[int]]
    """
    fixed = 0
    skipped_ids = []
    last_pk = 0
    while batch := list(
        _profiles_with_scim_name_dicts()
        .filter(pk__gt=last_pk)
        .select_related("user")
        .order_by("pk")
        .only("pk", "name", "user__first_name", "user__last_name")[:UPDATE_BATCH_SIZE]
    ):
        last_pk = batch[-1].pk
        to_update = []
        for profile in batch:
            name = f"{profile.user.first_name} {profile.user.last_name}".strip()
            if name:
                profile.name = name
                to_update.append(profile)
            else:
                skipped_ids.append(profile.pk)
        # filtered again at write time, so a name SCIM fixed meanwhile is kept
        fixed += _profiles_with_scim_name_dicts().bulk_update(to_update, ["name"])
    return fixed, skipped_ids


class Command(BaseCommand):
    """Replace profile names that hold a SCIM name object"""

    help = __doc__

    def add_arguments(self, parser):
        """Define the command's CLI flags"""
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Update the profiles. Without this, only report what would change.",
        )

    def handle(self, *args, **options):  # noqa: ARG002
        """Fix profile names, or report how many would be fixed"""
        if not options["apply"]:
            profiles = _profiles_with_scim_name_dicts()
            count = profiles.count()
            unnamed = _unnamed(profiles).count()
            self.stdout.write(
                f"{count} profile{pluralize(count)} "
                f"{pluralize(count, 'has,have')} a SCIM name object as "
                f"their name, and {unnamed} of them can't be fixed because "
                "their user has no first or last name. Pass --apply to "
                "replace the rest with the user's first and last name."
            )
            return

        fixed, skipped_ids = fix_profile_names()
        self.stdout.write(
            self.style.SUCCESS(f"Fixed {fixed} profile{pluralize(fixed)}")
        )
        if skipped_ids:
            skipped = len(skipped_ids)
            shown = ", ".join(map(str, skipped_ids[:UNNAMED_IDS_SHOWN]))
            more = skipped - UNNAMED_IDS_SHOWN
            self.stdout.write(
                self.style.WARNING(
                    f"{skipped} profile{pluralize(skipped)} "
                    f"{pluralize(skipped, 'needs,need')} manual review, because "
                    f"the user has no first or last name: {shown}"
                    + (f" and {more} more" if more > 0 else "")
                )
            )
