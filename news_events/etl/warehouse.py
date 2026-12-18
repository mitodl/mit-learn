"""
Warehouse-pull loading of the external news and events feeds.

The OL Data Platform reads the four feeds the news_events pipelines poll (the
Open Learning Medium publication, MIT Professional Education news and events,
and openlearning.mit.edu events) into ``integrations__learn__news_feed_items``
and ``integrations__learn__event_feed_items``: one row per item, with its feed
source's fields repeated and its feed named in ``feed_name``. The functions here
turn one feed's rows into what that feed's ``transform`` returns and hand it to
the same loader, ``load_feed_sources``. Learn's own website content news stays
in Learn.

The views hold the platform's copy of each feed's HTML, unsanitized, so the
sanitizing the feed transforms do happens here.

Each sync is a full sync of its feed: load_feed_source deletes the source's
items a non-empty batch leaves out. A news feed that comes back empty is
refused, since every news feed has items and an empty one is a failed build.
An events feed may be empty, because the view lists only events that haven't
started. A sync that would delete more than MAX_UNPUBLISH_SHARE of a feed's
stored items, and more than DELETE_FLOOR, is refused too: that is what a
partial read of the feed upstream looks like. A real removal of that size has
to be run with the limit lifted.
"""

import logging
from urllib.parse import urljoin

from django.conf import settings

from learning_resources.etl.ownership import may_write
from learning_resources.etl.warehouse_guards import (
    refuse_empty,
    refuse_unpublish_share,
    utc_timestamp,
    utc_timestamp_or_none,
    warehouse_list,
)
from main.utils import clean_data, now_in_utc
from news_events.constants import FeedType
from news_events.etl.loaders import load_feed_sources
from news_events.etl.mitpe_events import MITPE_EVENTS_DESCRIPTION, MITPE_EVENTS_TITLE
from news_events.etl.ol_events import (
    OL_EVENTS_DESCRIPTION,
    OL_EVENTS_SOURCE_URL,
    OL_EVENTS_TITLE,
)
from news_events.models import FeedItem

log = logging.getLogger(__name__)

NEWS_VIEW = "integrations__learn__news_feed_items"
EVENTS_VIEW = "integrations__learn__event_feed_items"

# The feed whose summary the Medium transform reduces to plain text
MEDIUM_FEED = "medium_mit_news"

# Medium's feed lists its ten newest posts, so a day with a few new ones
# replaces that share of them. The share limit alone would refuse that. The
# floor applies to every feed, so a feed with ten or fewer stored items is never
# refused: a partial build of ol_events with 8 stored events and 1 row deletes 7.
DELETE_FLOOR = 10

# Each events feed's FeedSource, as its transform sets it and the view repeats
# it, for a day the view has no rows for the feed
EVENTS_SOURCES = {
    "ol_events": lambda: {
        "title": OL_EVENTS_TITLE,
        "url": OL_EVENTS_SOURCE_URL,
        "description": OL_EVENTS_DESCRIPTION,
    },
    "mitpe_events": lambda: {
        "title": MITPE_EVENTS_TITLE,
        "url": urljoin(settings.MITPE_BASE_URL, "/events"),
        "description": MITPE_EVENTS_DESCRIPTION,
    },
}


def _image(url: str | None, alt: str | None, description: str | None) -> dict | None:
    """Return the image dict load_image takes, or None when there is no URL."""
    if not url:
        return None
    return {"url": url, "alt": alt, "description": description}


def transform_item(row: dict, feed_type: str) -> dict:
    """
    Map a row of a feed items view to the item dict the feed's transform returns

    Args:
        row (dict): the warehouse row
        feed_type (str): news or events

    Returns:
        dict: normalized feed item data
    """
    summary_tags = set() if row["feed_name"] == MEDIUM_FEED else None
    if feed_type == FeedType.news.name:
        detail = {
            "authors": warehouse_list(row["authors"]),
            "topics": warehouse_list(row["topics"]),
            # Null for an undated post, which sync_feed drops before loading
            "publish_date": utc_timestamp_or_none(row["publish_date"]),
        }
    else:
        detail = {
            "audience": warehouse_list(row["audience"]),
            "location": warehouse_list(row["location"]),
            "event_type": warehouse_list(row["event_type"]),
            "event_datetime": utc_timestamp(row["event_datetime"]),
            "event_end_datetime": utc_timestamp_or_none(row["event_end_datetime"]),
        }
    return {
        "guid": row["guid"],
        "title": row["title"],
        "url": row["url"],
        "summary": clean_data(row["summary"], tags=summary_tags),
        "content": clean_data(row["content"]),
        "image": _image(row["image_url"], row["image_alt"], row["image_description"]),
        "detail": detail,
    }


def transform_source(rows: list[dict], feed_type: str) -> dict:
    """
    Map one feed's rows to the source dict the feed's transform returns

    Args:
        rows (list of dict): the feed's rows, which repeat its source's fields
        feed_type (str): news or events

    Returns:
        dict: normalized feed source data
    """
    first = rows[0]
    return {
        "title": first["feed_source_title"],
        "url": first["feed_source_url"],
        "feed_type": feed_type,
        "description": first["feed_source_description"],
        "image": _image(
            first["feed_source_image_url"],
            first["feed_source_image_alt"],
            first["feed_source_image_description"],
        ),
        "items": [transform_item(row, feed_type) for row in rows],
    }


def _refuse_mass_delete(feed_name: str, source: dict) -> None:
    """
    Raise if loading the source would delete more of its stored items than the
    limit allows. Events whose start has passed are left out: the loader
    deletes them on every run, whatever the batch.
    """
    stored = FeedItem.objects.filter(
        source__feed_type=source["feed_type"], source__url=source["url"]
    )
    if source["feed_type"] == FeedType.events.name:
        stored = stored.exclude(event_details__event_datetime__lt=now_in_utc())
    stored_guids = set(stored.values_list("guid", flat=True))
    kept = {item["guid"] for item in source["items"]}
    refuse_unpublish_share(
        f"{feed_name} feed items",
        len(stored_guids),
        len(stored_guids - kept),
        floor=DELETE_FLOOR,
    )


def sync_feed(
    feed_name: str,
    feed_type: str,
    rows: list[dict],
    *,
    allow_mass_unpublish: bool = False,
) -> int:
    """
    Load one feed from its rows of the warehouse view

    Args:
        feed_name (str): the feed, as its ETLSourceOwnership key names it
        feed_type (str): news or events
        rows (list of dict): the view's rows for the feed
        allow_mass_unpublish (bool): skip the deleted-share check

    Returns:
        int: the number of items loaded
    """
    # A backstop for a caller that skipped BaseWarehouseETLTask.run's check:
    # load_feed_sources checks nothing itself.
    if not may_write(feed_name, feed_type):
        return 0

    # A row with no date fails in load_feed_item after its FeedItem is written,
    # and the loader then prunes against what loaded, so drop it here, where
    # the delete limit sees it as missing. The loader would also delete an
    # event whose start has passed right after loading it.
    date_column = (
        "publish_date" if feed_type == FeedType.news.name else "event_datetime"
    )
    undated = [row["guid"] for row in rows if not row[date_column]]
    if undated:
        log.warning("Skipping %s rows with no %s: %s", feed_name, date_column, undated)
    rows = [
        row
        for row in rows
        if row[date_column]
        and (
            feed_type == FeedType.news.name
            or utc_timestamp(row["event_datetime"]) >= now_in_utc()
        )
    ]
    if feed_type == FeedType.news.name:
        refuse_empty(**{feed_name: rows})
    elif not rows:
        # The loader prunes nothing for an empty batch, but it still creates
        # the source, as the legacy pipeline does, and deletes the events that
        # have started
        log.info("No upcoming events in %s", feed_name)
        load_feed_sources(
            feed_type,
            [{**EVENTS_SOURCES[feed_name](), "feed_type": feed_type, "items": []}],
        )
        return 0

    source = transform_source(rows, feed_type)
    if not allow_mass_unpublish:
        _refuse_mass_delete(feed_name, source)
    loaded = load_feed_sources(feed_type, [source])
    return sum(len([item for item in items if item]) for _, items in loaded)
