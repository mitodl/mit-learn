"""Cache invalidation for channel pages"""

from main.utils import clear_views_caches_and_purge_pages

FEATURED_RESOURCES_CACHE_PREFIX = "featured_resources"


def featured_page_urls(channel_urls):
    """Return the channels' pages, plus the homepage, which shows the featured rows"""
    return [*channel_urls, "/"]


def clear_featured_caches(channel_urls):
    """
    Clear the Redis featured-list cache, then hard-purge from Fastly the
    channels' pages and the homepage.

    Takes the `channel_url`s of the channel pages to purge. Best-effort, see
    `clear_views_caches_and_purge_pages`.
    """
    clear_views_caches_and_purge_pages(
        [FEATURED_RESOURCES_CACHE_PREFIX], featured_page_urls(channel_urls)
    )
