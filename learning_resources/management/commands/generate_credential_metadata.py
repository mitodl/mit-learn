"""Management command for pre-populating credential metadata"""

from django.core.management import BaseCommand, CommandError

from learning_resources.constants import CREDENTIAL_METADATA_RESOURCE_TYPES
from learning_resources.tasks import (
    credential_metadata_resource_ids,
    generate_all_credential_metadata,
)


class Command(BaseCommand):
    """Generate Open Badges credential metadata for MITx Online resources"""

    help = "Generate Open Badges credential metadata for MITx Online resources"

    def add_arguments(self, parser):
        parser.add_argument(
            "--overwrite",
            dest="overwrite",
            action="store_true",
            help="Regenerate metadata for resources that already have it",
        )
        parser.add_argument(
            "--resource-type",
            dest="resource_types",
            action="append",
            choices=CREDENTIAL_METADATA_RESOURCE_TYPES,
            help=(
                "Generate for this resource type only. Repeatable."
                " Defaults to every type credential metadata is generated"
                f" for ({', '.join(CREDENTIAL_METADATA_RESOURCE_TYPES)})."
            ),
        )
        parser.add_argument(
            "--resource-ids",
            dest="resource_ids",
            help=(
                "Generate for these learning resources only. (Comma separated"
                " Ids) A resource that isn't eligible, or already has complete"
                " metadata without --overwrite, is skipped."
            ),
        )
        parser.add_argument(
            "--dry-run",
            dest="dry_run",
            action="store_true",
            help=(
                "Print how many resources would be generated for, and exit"
                " without spending anything"
            ),
        )

    @staticmethod
    def _parse_resource_ids(value: str | None) -> list[int] | None:
        """Parse --resource-ids, or return None when it wasn't passed"""
        if value is None:
            return None
        try:
            resource_ids = [
                int(resource_id)
                for resource_id in value.split(",")
                if resource_id.strip()
            ]
        except ValueError as exc:
            msg = f"--resource-ids must be comma separated ids: {exc}"
            raise CommandError(msg) from exc
        if not resource_ids:
            msg = "--resource-ids must name at least one id"
            raise CommandError(msg)
        return resource_ids

    def handle(self, *args, **options):  # noqa: ARG002
        """Run the credential metadata sweep"""
        overwrite = options["overwrite"]

        resource_types = options["resource_types"]
        resource_ids = self._parse_resource_ids(options["resource_ids"])

        selected_ids = credential_metadata_resource_ids(
            overwrite=overwrite,
            resource_types=resource_types,
            resource_ids=resource_ids,
        )
        count = len(selected_ids)
        if resource_ids is not None:
            skipped = sorted(set(resource_ids) - set(selected_ids))
            if skipped:
                # With --overwrite, complete metadata no longer excludes a
                # resource, so anything skipped is ineligible and the hint
                # would be misleading.
                reason = (
                    "that aren't eligible"
                    if overwrite
                    else "that aren't eligible or already have complete"
                    " metadata (pass --overwrite to regenerate)"
                )
                self.stdout.write(
                    f"Skipping {len(skipped)} resource(s) {reason}:"
                    f" {', '.join(map(str, skipped))}"
                )
        if options["dry_run"]:
            self.stdout.write(
                f"{count} resource(s) would have credential metadata generated"
            )
            return
        if not count:
            self.stdout.write("No resources need credential metadata generation")
            return

        task = generate_all_credential_metadata.delay(
            overwrite=overwrite,
            resource_types=resource_types,
            resource_ids=resource_ids,
        )
        self.stdout.write(
            f"Started task {task} to generate credential metadata for"
            f" {count} resource(s)"
        )

        self.stdout.write(
            "Generation runs in the background, roughly a minute per resource."
            " Follow the celery logs for progress."
        )
