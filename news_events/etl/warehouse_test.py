"""Tests for the warehouse-pull loading of the news and events feeds"""

import json
from datetime import UTC, datetime, timedelta

import pytest

from learning_resources.etl.exceptions import ExtractException
from learning_resources.etl.ownership import Pipeline, writing_as
from learning_resources.factories import ETLSourceOwnershipFactory
from main.utils import now_in_utc
from news_events import tasks
from news_events.constants import FeedType
from news_events.etl import warehouse
from news_events.models import FeedEventDetail, FeedItem, FeedNewsDetail, FeedSource

pytestmark = pytest.mark.django_db

MITPE_NEWS_URL = "https://professional.mit.edu/news"
OL_EVENTS_URL = "https://openlearning.mit.edu/events/"


def _owned(feed_name, feed_type, owner=Pipeline.WAREHOUSE):
    ETLSourceOwnershipFactory.create(
        etl_source=feed_name, resource_type=feed_type, owner=owner
    )


def news_row(guid, feed_name="mitpe_news", **overrides):
    """Return a row of integrations__learn__news_feed_items, arrays as JSON text"""
    return {
        "feed_name": feed_name,
        "feed_source_title": "MIT Professional Education News",
        "feed_source_url": MITPE_NEWS_URL,
        "feed_source_description": "News and updates.",
        "feed_source_image_url": None,
        "feed_source_image_alt": None,
        "feed_source_image_description": None,
        "feed_type": "news",
        "guid": guid,
        "title": f"Story {guid}",
        "url": f"https://professional.mit.edu/news/{guid}",
        "summary": "<p>Summary <script>alert(1)</script></p>",
        "content": "<p>Body</p><script>alert(1)</script>",
        "image_url": "https://professional.mit.edu/img.png",
        "image_alt": "An image",
        "image_description": "An image",
        "authors": json.dumps(["Jane Doe", "John Roe"]),
        "topics": json.dumps([]),
        "publish_date": "2026-11-30T05:00:00.000Z",
        **overrides,
    }


def event_row(guid, start, end=None, **overrides):
    """Return a row of integrations__learn__event_feed_items"""
    return {
        "feed_name": "ol_events",
        "feed_source_title": "Open Learning Events",
        "feed_source_url": OL_EVENTS_URL,
        "feed_source_description": "Open Learning hosts events.",
        "feed_source_image_url": None,
        "feed_source_image_alt": None,
        "feed_source_image_description": None,
        "feed_type": "events",
        "guid": guid,
        "title": f"Event {guid}",
        "url": f"https://openlearning.mit.edu/events/{guid}",
        "summary": "<p>Event</p>",
        "content": "<p>Event</p>",
        "image_url": None,
        "image_alt": None,
        "image_description": None,
        "audience": json.dumps(["Public"]),
        "location": json.dumps(["Online"]),
        "event_type": json.dumps(["Webinar"]),
        "event_datetime": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "event_end_datetime": end.strftime("%Y-%m-%dT%H:%M:%SZ") if end else None,
        **overrides,
    }


def _sync(feed_name, feed_type, rows, **kwargs):
    with writing_as(Pipeline.WAREHOUSE):
        return warehouse.sync_feed(feed_name, feed_type, rows, **kwargs)


def test_transform_item_news_sanitizes_and_parses():
    """A news row becomes the item a feed transform returns, sanitized as Learn does"""
    item = warehouse.transform_item(news_row("a"), FeedType.news.name)

    assert item["summary"] == "<p>Summary </p>"
    assert item["content"] == "<p>Body</p>"
    assert item["image"] == {
        "url": "https://professional.mit.edu/img.png",
        "alt": "An image",
        "description": "An image",
    }
    assert item["detail"] == {
        "authors": ["Jane Doe", "John Roe"],
        "topics": [],
        "publish_date": datetime(2026, 11, 30, 5, tzinfo=UTC),
    }


def test_transform_item_medium_summary_is_plain_text():
    """The Medium transform strips every tag from the summary, and only there"""
    row = news_row(
        "m", feed_name=warehouse.MEDIUM_FEED, summary="<p>Hello <b>world</b></p>"
    )

    item = warehouse.transform_item(row, FeedType.news.name)

    assert item["summary"] == "Hello world"
    assert item["content"] == "<p>Body</p>"


def test_transform_item_event_without_image_or_end():
    """An event row with no image has none, and a missing end stays None"""
    start = datetime(2027, 1, 5, 17, tzinfo=UTC)

    item = warehouse.transform_item(event_row("e", start), FeedType.events.name)

    assert item["image"] is None
    assert item["detail"] == {
        "audience": ["Public"],
        "location": ["Online"],
        "event_type": ["Webinar"],
        "event_datetime": start,
        "event_end_datetime": None,
    }


def test_sync_feed_loads_and_deletes_what_the_feed_dropped():
    """Items are loaded with their source and details, and one the view dropped is deleted"""
    _owned("mitpe_news", FeedType.news.name)
    _sync("mitpe_news", FeedType.news.name, [news_row("a"), news_row("b")])

    loaded = _sync("mitpe_news", FeedType.news.name, [news_row("a")])

    assert loaded == 1
    source = FeedSource.objects.get()
    assert (source.feed_type, source.url, source.title) == (
        "news",
        MITPE_NEWS_URL,
        "MIT Professional Education News",
    )
    assert list(FeedItem.objects.values_list("guid", flat=True)) == ["a"]
    detail = FeedNewsDetail.objects.get()
    assert detail.authors == ["Jane Doe", "John Roe"]


def test_sync_feed_does_nothing_unless_the_warehouse_owns_the_feed():
    """With no ownership row the legacy pipeline owns the feed, and nothing is written"""
    _owned("mitpe_news", FeedType.events.name)

    assert _sync("mitpe_news", FeedType.news.name, [news_row("a")]) == 0
    assert not FeedItem.objects.exists()


def test_sync_feed_refuses_an_empty_news_feed():
    """An empty news feed is a failed build, so it is refused"""
    _owned("mitpe_news", FeedType.news.name)

    with pytest.raises(ExtractException, match="no rows in mitpe_news"):
        _sync("mitpe_news", FeedType.news.name, [])


def test_sync_feed_loads_only_upcoming_events():
    """An events feed loads the events that haven't started, and may be empty"""
    _owned("ol_events", FeedType.events.name)
    now = now_in_utc()
    rows = [
        event_row("past", now - timedelta(hours=1)),
        event_row("next", now + timedelta(days=1), now + timedelta(days=1, hours=2)),
    ]

    assert _sync("ol_events", FeedType.events.name, rows) == 1
    detail = FeedEventDetail.objects.get()
    assert detail.feed_item.guid == "next"
    assert detail.event_end_datetime is not None

    assert _sync("ol_events", FeedType.events.name, rows[:1]) == 0
    assert list(FeedItem.objects.values_list("guid", flat=True)) == ["next"]


@pytest.mark.parametrize(
    ("feed_name", "source_url"),
    [
        ("ol_events", OL_EVENTS_URL),
        ("mitpe_events", "https://professional.mit.edu/events"),
    ],
)
def test_sync_feed_empty_events_feed_deletes_past_events(
    settings, feed_name, source_url
):
    """With no upcoming events the feed's started events are still deleted"""
    settings.MITPE_BASE_URL = "https://professional.mit.edu/"
    _owned(feed_name, FeedType.events.name)
    now = now_in_utc()
    _sync(
        feed_name,
        FeedType.events.name,
        [
            event_row(
                "a",
                now + timedelta(days=1),
                feed_name=feed_name,
                feed_source_url=source_url,
            ),
            event_row(
                "b",
                now + timedelta(days=2),
                feed_name=feed_name,
                feed_source_url=source_url,
            ),
        ],
    )
    other = FeedSource.objects.create(
        feed_type=FeedType.events.name, url="https://example.com/events", title="X"
    )
    # Past, so only the source__url filter keeps the delete off it
    FeedEventDetail.objects.create(
        feed_item=FeedItem.objects.create(
            source=other, guid="other", title="Other", url="https://example.com/1"
        ),
        audience=[],
        location=[],
        event_type=[],
        event_datetime=now - timedelta(hours=1),
    )
    FeedEventDetail.objects.filter(feed_item__guid="a").update(
        event_datetime=now - timedelta(hours=1)
    )

    assert _sync(feed_name, FeedType.events.name, []) == 0
    assert sorted(FeedItem.objects.values_list("guid", flat=True)) == ["b", "other"]


@pytest.mark.parametrize(
    ("feed_name", "source_url", "title"),
    [
        ("ol_events", OL_EVENTS_URL, "Open Learning Events"),
        (
            "mitpe_events",
            "https://professional.mit.edu/events",
            "MIT Professional Education Events",
        ),
    ],
)
def test_sync_feed_empty_events_feed_creates_its_source(
    settings, feed_name, source_url, title
):
    """An events feed with no rows still gets its source, as the legacy one does"""
    settings.MITPE_BASE_URL = "https://professional.mit.edu/"
    _owned(feed_name, FeedType.events.name)

    assert _sync(feed_name, FeedType.events.name, []) == 0
    source = FeedSource.objects.get()
    assert (source.feed_type, source.url, source.title) == (
        FeedType.events.name,
        source_url,
        title,
    )
    assert not FeedItem.objects.exists()


def test_sync_feed_skips_an_undated_news_item():
    """A post with no publish date is skipped, as the feed transforms skip it"""
    _owned("mitpe_news", FeedType.news.name)

    loaded = _sync(
        "mitpe_news",
        FeedType.news.name,
        [news_row("a", publish_date=None), news_row("b")],
    )

    assert loaded == 1
    assert list(FeedItem.objects.values_list("guid", flat=True)) == ["b"]


def test_sync_feed_drops_undated_rows_before_loading():
    """A feed of only undated posts is empty, and no item is half-written"""
    _owned("mitpe_news", FeedType.news.name)

    with pytest.raises(ExtractException, match="no rows in mitpe_news"):
        _sync("mitpe_news", FeedType.news.name, [news_row("a", publish_date=None)])
    assert not FeedItem.objects.exists()


def test_sync_feed_skips_an_event_with_no_start():
    """An event row with no start is skipped, as the MIT PE transform skips it"""
    _owned("ol_events", FeedType.events.name)
    start = now_in_utc() + timedelta(days=1)
    rows = [
        event_row("a", start, event_datetime=None),
        event_row("b", start),
    ]

    assert _sync("ol_events", FeedType.events.name, rows) == 1
    assert list(FeedItem.objects.values_list("guid", flat=True)) == ["b"]


@pytest.mark.parametrize(
    ("stored", "kept", "refused"),
    [
        (10, 0, False),  # within the floor, e.g. Medium's ten newest posts replaced
        (100, 90, False),  # 10% of a larger feed
        (100, 89, True),
        (12, 1, True),
    ],
)
def test_sync_feed_refuses_to_delete_more_than_the_limit(stored, kept, refused):
    """A load that would delete over 10% of the feed's items, and over ten, is refused"""
    _owned("mitpe_news", FeedType.news.name)
    _sync(
        "mitpe_news",
        FeedType.news.name,
        [news_row(f"old-{n}") for n in range(stored)],
    )
    rows = [news_row(f"old-{n}") for n in range(kept)] + [news_row("new")]

    if refused:
        with pytest.raises(ExtractException, match="would be unpublished"):
            _sync("mitpe_news", FeedType.news.name, rows)
        assert FeedItem.objects.count() == stored
        _sync("mitpe_news", FeedType.news.name, rows, allow_mass_unpublish=True)
    else:
        _sync("mitpe_news", FeedType.news.name, rows)

    assert FeedItem.objects.count() == kept + 1


def test_sync_feed_does_not_count_past_events_as_deleted():
    """Events that started are deleted by the loader anyway, so they don't count"""
    _owned("ol_events", FeedType.events.name)
    now = now_in_utc()
    _sync(
        "ol_events",
        FeedType.events.name,
        [event_row(f"e-{n}", now + timedelta(days=1)) for n in range(20)],
    )
    FeedEventDetail.objects.update(event_datetime=now - timedelta(hours=1))

    assert (
        _sync("ol_events", FeedType.events.name, [event_row("new", now + timedelta(1))])
        == 1
    )
    assert list(FeedItem.objects.values_list("guid", flat=True)) == ["new"]


@pytest.mark.parametrize(
    ("task", "view", "feed_name", "feed_type"),
    [
        (tasks.SyncMediumMITNewsTask, warehouse.NEWS_VIEW, "medium_mit_news", "news"),
        (tasks.SyncMITPENewsTask, warehouse.NEWS_VIEW, "mitpe_news", "news"),
        (tasks.SyncOLEventsTask, warehouse.EVENTS_VIEW, "ol_events", "events"),
        (tasks.SyncMITPEEventsTask, warehouse.EVENTS_VIEW, "mitpe_events", "events"),
    ],
)
def test_sync_feed_task_reads_its_feeds_rows(  # noqa: PLR0913
    mocker, settings, task, view, feed_name, feed_type
):
    """Each feed's task reads its own rows of its view and loads them as its feed"""
    settings.WAREHOUSE_CATALOG = "cat"
    settings.WAREHOUSE_SCHEMA = "sch"
    rows = [{"guid": "x"}]
    mock_iter = mocker.patch("news_events.tasks.iter_rows", return_value=iter(rows))
    mock_sync = mocker.patch(
        "news_events.tasks.warehouse.sync_feed", return_value=len(rows)
    )
    conn = object()

    assert task.fetch_and_upsert(conn, allow_mass_unpublish=True) == 1

    mock_iter.assert_called_once_with(
        conn, f"cat.sch.{view}", where={"feed_name": feed_name}
    )
    mock_sync.assert_called_once_with(
        feed_name, feed_type, rows, allow_mass_unpublish=True
    )


def test_sync_feed_task_skips_without_ownership(mocker):
    """Under legacy ownership the task returns before connecting to the warehouse"""
    mock_connect = mocker.patch("learning_resources.lib.warehouse.connect_to_warehouse")

    assert tasks.SyncMITPENewsTask.run() == 0
    mock_connect.assert_not_called()
