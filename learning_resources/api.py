"""Learning resource APIs"""

import logging
from urllib.parse import urljoin

from django.conf import settings
from django.db.models import Count

from learning_resources.constants import (
    ARTICLE_RESOURCE_CATEGORY,
    WEBSITE_CONTENT_READABLE_ID_PREFIX,
    LearningResourceType,
)
from learning_resources.etl.warehouse_view_counts import may_write_view_counts
from learning_resources.models import LearningResource, LearningResourceViewEvent
from learning_resources.utils import (
    add_parent_topics_to_learning_resource,
    resource_unpublished_actions,
    resource_upserted_actions,
)
from main.utils import chunks, clear_views_caches_and_purge_pages
from website_content.utils import extract_text_from_content

log = logging.getLogger(__name__)

VIEW_COUNT_BATCH_SIZE = 1000

# The Redis view cache prefix of the featured lists endpoint.
FEATURED_LISTS_CACHE_PREFIX = "featured_lists"

# The pages that show a featured list. A page that starts showing one adds
# its path here, so an editor's change reaches it without waiting out its
# cache.
FEATURED_LIST_PAGE_PATHS = [
    # The Explore, Learn and Earn cards.
    "/",
    # Featured, Watch, Listen and Read prefetch their slots into the page.
    "/explore",
    # Featured Courses and Recommended Path prefetch their slots into the page.
    "/learn",
    # "Why the price is different" prefetches its slot into the page.
    "/earn",
]


def _update_view_counts_batch(resource_ids: list[int]) -> int:
    counts = dict(
        LearningResourceViewEvent.objects.filter(learning_resource_id__in=resource_ids)
        .values("learning_resource_id")
        .annotate(total=Count("id"))
        .values_list("learning_resource_id", "total")
    )
    resources = list(
        LearningResource.objects.filter(id__in=resource_ids).only("id", "view_count")
    )

    for resource in resources:
        resource.view_count = counts.get(resource.id, 0)

    return LearningResource.objects.bulk_update(resources, ["view_count"])


def update_resource_view_counts() -> int:
    """
    Recount the view counts on all resources from their stored view events,
    unless the warehouse owns the counts: the events stop at its flip.

    Returns:
        int: the number of resources updated
    """
    if not may_write_view_counts():
        return 0
    updated = 0
    published_resource_ids = LearningResource.objects.filter(
        published=True
    ).values_list("id", flat=True)
    for resource_ids in chunks(
        published_resource_ids.iterator(chunk_size=VIEW_COUNT_BATCH_SIZE),
        chunk_size=VIEW_COUNT_BATCH_SIZE,
    ):
        updated += _update_view_counts_batch(resource_ids)

    return updated


def website_content_readable_id(content_id: int) -> str:
    """
    Return the readable_id identifying a WebsiteContent item's LearningResource.

    Keyed on the numeric id rather than the slug: a slug is absent on a draft
    and can change when the item is republished, while the resource has to be
    found again on every subsequent sync.
    """
    return f"{WEBSITE_CONTENT_READABLE_ID_PREFIX}{content_id}"


def sync_website_content_to_learning_resource(content) -> LearningResource:
    """
    Upsert the LearningResource mirroring a published article.

    Callers are responsible for only handing this articles -- the plugin and
    the task that reach it both check the content type. News is not mirrored:
    it has the news feed instead.

    Editorial content carries no external platform or offeror, and it is not
    ETL'd, so those are left unset -- `etl_source` in particular must stay
    empty, because `load_documents` unpublishes any document bearing an ETL
    source it did not just see.

    Topics come straight from the editor's selections, which hold only the
    leaves they picked; `add_parent_topics_to_learning_resource` fills in the
    ancestors search needs to filter on.

    Args:
        content (WebsiteContent): a published content item

    Returns:
        LearningResource: the resource mirroring it
    """
    url = content.get_url()
    resource, _ = LearningResource.objects.update_or_create(
        readable_id=website_content_readable_id(content.id),
        resource_type=LearningResourceType.document.name,
        defaults={
            "title": content.title,
            "description": extract_text_from_content(content.content),
            "published": True,
            "url": urljoin(settings.APP_BASE_URL, url) if url else None,
            "last_modified": content.updated_on,
            # `document` with an "Article" category, which is how the MIT
            # Climate ETL already models its articles -- and what the frontend
            # keys its "View Article" call to action off. `article` is not a
            # resource type: 0105 folded it into `document`.
            "resource_category": ARTICLE_RESOURCE_CATEGORY,
        },
    )
    resource.topics.set(content.topics.all())
    add_parent_topics_to_learning_resource(resource)
    # `percolate=False` follows the document loader: percolation drives
    # saved-search notifications, which are not this change's business.
    resource_upserted_actions(resource, percolate=False, generate_embeddings=True)
    return resource


def unpublish_website_content_learning_resource(content_id: int) -> None:
    """
    Take a WebsiteContent item's LearningResource out of search.

    The row is kept and marked unpublished rather than deleted, matching how
    every other resource leaves the index, so republishing restores it in place
    along with anything attached to it.

    Args:
        content_id (int): the id of the content item that was unpublished
    """
    resource = LearningResource.objects.filter(
        readable_id=website_content_readable_id(content_id),
        resource_type=LearningResourceType.document.name,
    ).first()
    if resource is None:
        # Nothing was ever published for this item -- a draft has no resource.
        return
    resource.published = False
    resource.save()
    resource_unpublished_actions(resource)

    # That hook queues the Qdrant removal, but vector search answers from the
    # payloads themselves -- see VECTOR_SEARCH_RESOURCES_FROM_PAYLOAD -- and a
    # stale payload still reads as published, because unpublishing deletes the
    # point rather than rewriting it. So drop the points here as well, keyed on
    # the readable_id already in hand: `remove_embeddings` would re-serialize
    # the resource only to derive the same filter.
    #
    # Best effort. The queued removal is the one carrying retries, so a Qdrant
    # that cannot be reached here must not fail the unpublish, and deleting
    # points that are already gone is a no-op when it runs.
    if settings.QDRANT_ENABLE_INDEXING_PLUGIN_HOOKS:
        # Gated as the search plugin gates its own: with the hooks off,
        # nothing indexed the points in the first place.
        from vector_search.constants import RESOURCES_COLLECTION_NAME
        from vector_search.utils import remove_points_matching_params

        try:
            remove_points_matching_params(
                {"readable_id": website_content_readable_id(content_id)},
                collection_name=RESOURCES_COLLECTION_NAME,
            )
        except Exception:
            log.exception(
                "Inline embedding removal failed for resource %s, leaving it queued",
                resource.id,
            )


def clear_featured_list_caches():
    """
    Clear the featured lists endpoint's Redis cache, then hard-purge from
    Fastly the pages that show a featured list. Best-effort, see
    `clear_views_caches_and_purge_pages`.
    """
    clear_views_caches_and_purge_pages(
        [FEATURED_LISTS_CACHE_PREFIX], FEATURED_LIST_PAGE_PATHS
    )
