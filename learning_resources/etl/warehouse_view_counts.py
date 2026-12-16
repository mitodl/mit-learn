"""
Warehouse pull of learning resource view counts.

The data platform counts PostHog events per learning resource from the same
export get_learning_resource_views reads
(integrations__learn__resource_view_counts, ol-data-platform
docs/learn_marts_contract.md). Its view_count follows this app's rule: every
event that names the resource, whatever the event. SyncViewCountsTask writes
that count to LearningResource.view_count once ETLSourceOwnership names the
warehouse for (posthog, view_count), and the legacy task stops extracting.

View counts are not a catalog resource, so the pair has keys of its own, like
content files. Nothing is unpublished: a resource the view doesn't name keeps
its stored count.
"""

import logging
from collections.abc import Iterable

from learning_resources.etl.ownership import may_write
from learning_resources.models import LearningResource
from learning_resources.utils import resource_upserted_actions
from main.utils import chunks

log = logging.getLogger(__name__)

VIEW_COUNTS_SOURCE = "posthog"
VIEW_COUNT = "view_count"
VIEW_COUNTS_VIEW = "integrations__learn__resource_view_counts"

# Resources read and written per database round trip
VIEW_COUNT_BATCH_SIZE = 1000


def may_write_view_counts() -> bool:
    """Whether the current pipeline owns (posthog, view_count)."""
    return may_write(VIEW_COUNTS_SOURCE, VIEW_COUNT)


def sync_view_counts(rows: Iterable[dict]) -> int:
    """
    Write each published resource's view count from the view's rows, and
    reindex the resources whose count changed, as the legacy recount does.

    Args:
        rows: integrations__learn__resource_view_counts rows, each with
            learning_resource_id and view_count.

    Returns:
        int: the number of resources whose count changed
    """
    if not may_write_view_counts():
        return 0

    counts = {int(row["learning_resource_id"]): int(row["view_count"]) for row in rows}
    changed = []
    lowered = 0
    for resource_ids in chunks(sorted(counts), chunk_size=VIEW_COUNT_BATCH_SIZE):
        resources = LearningResource.objects.filter(
            id__in=resource_ids, published=True
        ).only("id", "view_count")
        for resource in resources:
            count = counts[resource.id]
            if resource.view_count == count:
                continue
            if resource.view_count is not None and count < resource.view_count:
                lowered += 1
            resource.view_count = count
            changed.append(resource)

    LearningResource.objects.bulk_update(
        changed, ["view_count"], batch_size=VIEW_COUNT_BATCH_SIZE
    )
    for resource in changed:
        resource_upserted_actions(resource, percolate=False, generate_embeddings=False)

    log.info(
        "View counts: %d row(s) read, %d resource(s) changed, %d of them lowered",
        len(counts),
        len(changed),
        lowered,
    )
    return len(changed)
