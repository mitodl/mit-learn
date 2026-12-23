"""Management command to tag resources with topics from the decision model again"""

from django.core.management import BaseCommand
from django.db import transaction
from django.db.models import Q

from learning_resources.constants import LearningResourceType
from learning_resources.etl.constants import ETLSource
from learning_resources.etl.loaders import load_topics
from learning_resources.models import LearningResource
from learning_resources.utils import (
    resource_upserted_actions,
    similar_topics_action,
)

PRACTICE_PROBLEM = "practice_problem"
# Podcasts are left out: one with topics in its podcast config gets them back on
# every podcast ETL run, which would undo a retag.
RESOURCE_FILTERS = {
    LearningResourceType.video.name: Q(resource_type=LearningResourceType.video.name),
    LearningResourceType.podcast_episode.name: Q(
        resource_type=LearningResourceType.podcast_episode.name
    ),
    PRACTICE_PROBLEM: Q(practice_problem__isnull=False),
    # OCW documents such as open textbooks, which OCW gives no topics. Other
    # sources' documents, such as MIT Climate articles, keep the topics their
    # source gives. Practice problems are documents too, and have their own
    # type here.
    LearningResourceType.document.name: Q(
        resource_type=LearningResourceType.document.name,
        etl_source=ETLSource.ocw.name,
        practice_problem__isnull=True,
    ),
}


class Command(BaseCommand):
    """Replace resources' topics with the ones the decision model picks"""

    help = (
        "Ask the decision model (OL_LLM_DECISION_MODEL) for the topics of published "
        "videos, podcast episodes, practice problems and OCW documents, "
        "and replace their topics with its answer. A resource it picks no topics "
        "for keeps the ones it has."
    )

    def add_arguments(self, parser):
        """Add the resource type, limit and dry-run options"""
        parser.add_argument(
            "--resource-type",
            dest="resource_types",
            action="append",
            choices=list(RESOURCE_FILTERS),
            help="Resource type to tag again; repeat for several (default: all)",
        )
        parser.add_argument(
            "--limit",
            type=int,
            default=None,
            help="Tag at most this many resources of each type",
        )
        parser.add_argument(
            "--readable-id",
            dest="readable_ids",
            action="append",
            help="Tag only the resource with this readable_id; repeatable",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Print the topics the model picks without saving them",
        )

    def handle(self, *args, **options):  # noqa: ARG002
        """Tag each selected resource and update its OpenSearch and Qdrant entries"""
        resource_types = options["resource_types"] or list(RESOURCE_FILTERS)
        changed = unchanged = empty = failed = skipped = 0
        for resource_type in resource_types:
            resources = (
                LearningResource.objects.filter(
                    RESOURCE_FILTERS[resource_type], published=True
                )
                .prefetch_related("topics")
                .order_by("id")
            )
            if options["readable_ids"]:
                resources = resources.filter(readable_id__in=options["readable_ids"])
            resources = resources[: options["limit"]]
            self.stdout.write(f"{resource_type}: {len(resources)} resources")
            for resource in resources:
                topics_data = similar_topics_action(resource)
                old = sorted(topic.name for topic in resource.topics.all())
                if topics_data is None:
                    failed += 1
                    self.stdout.write(f"  {resource.readable_id}: model error")
                    continue
                new = [topic["name"] for topic in topics_data]
                self.stdout.write(f"  {resource.readable_id}: {old} -> {new}")
                if not topics_data:
                    empty += 1
                    continue
                if options["dry_run"]:
                    continue
                # The model call can take a while, and load_topics saves the
                # whole row: save onto a fresh, locked copy so a concurrent ETL
                # update or unpublish is not overwritten
                with transaction.atomic():
                    resource = (  # noqa: PLW2901
                        LearningResource.objects.select_for_update()
                        .filter(id=resource.id, published=True)
                        .first()
                    )
                    if resource is None:
                        skipped += 1
                        continue
                    # compare with the locked row's topics, which a concurrent
                    # ETL run may have changed since the model was asked
                    before = sorted(topic.name for topic in resource.topics.all())
                    load_topics(resource, topics_data)
                    if sorted(topic.name for topic in resource.topics.all()) == before:
                        unchanged += 1
                        continue
                    changed += 1
                    # generate_embeddings also refreshes the resource's Qdrant
                    # payload, which vector search filters and counts topics
                    # from; it re-embeds only if the embedding text changed.
                    # The tasks are queued when the transaction commits.
                    resource_upserted_actions(
                        resource, percolate=False, generate_embeddings=True
                    )
        self.stdout.write(
            self.style.SUCCESS(
                f"Changed {changed}, unchanged {unchanged}, "
                f"no topics from the model {empty}, model errors {failed}, "
                f"unpublished or deleted meanwhile {skipped}"
                + (" (dry run, nothing saved)" if options["dry_run"] else "")
            )
        )
