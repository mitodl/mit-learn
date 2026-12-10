"""Tests for loaders module"""

from copy import deepcopy
from unittest.mock import ANY

import pytest

from news_events.constants import FeedType
from news_events.etl import loaders
from news_events.factories import (
    FeedImageFactory,
    FeedItemFactory,
    FeedSourceFactory,
)
from news_events.models import FeedImage, FeedItem, FeedSource

pytestmark = [pytest.mark.django_db]


@pytest.mark.parametrize("feed_type", FeedType.names())
def test_load_feed_sources(sources_data, feed_type):
    """Tests that laod_sources creates appropriate sources, items, images, topics, details"""
    is_news = feed_type == FeedType.news.name
    original_data = sources_data.news if is_news else sources_data.events
    loaded_data = deepcopy(original_data)
    results = loaders.load_feed_sources(feed_type, loaded_data)
    for idx, result in enumerate(results):
        assert result[0].url == original_data[idx]["url"]
        assert len(result[1]) == len(original_data[idx]["items"])
    assert FeedSource.objects.count() == 2
    for source_idx, source in enumerate(FeedSource.objects.all().order_by("url")):
        for attr in ["url", "title", "description"]:
            assert getattr(source, attr) == original_data[source_idx][attr]
        source_items = source.feed_items.order_by("id")
        assert source_items.count() == len(original_data[source_idx]["items"])
        for item_idx, item in enumerate(source_items):
            if original_data[source_idx]["items"][item_idx]["image"]:
                assert (
                    item.image.url
                    == original_data[source_idx]["items"][item_idx]["image"]["url"]
                )
            else:
                assert item.image is None
            if is_news:
                assert (
                    item.news_details.authors
                    == original_data[source_idx]["items"][item_idx]["detail"]["authors"]
                )
                assert len(item.news_details.topics) == len(
                    original_data[source_idx]["items"][item_idx]["detail"]["topics"]
                )
                assert len(item.news_details.topics) > 0
            else:
                for attr in ("location", "audience", "event_type"):
                    assert (
                        getattr(item.event_details, attr)
                        == original_data[source_idx]["items"][item_idx]["detail"][attr]
                    )


def test_load_feed_sources_bad_item(mocker, sources_data):
    """Error should be logged for a bad feed item"""
    mock_log = mocker.patch("news_events.etl.loaders.log.exception")
    original_data = sources_data.news
    original_data[0]["items"].append({"bad": "item"})
    loaders.load_feed_sources(FeedType.news.name, original_data)
    mock_log.assert_called_once_with(
        "Error loading item %s for %s", {"bad": "item"}, ANY
    )


def test_load_feed_sources_bad_item_skips_prune(sources_data):
    """
    An item that fails to load is still in the feed, so nothing the batch left
    out is deleted, and the failed item leaves no half-written row
    """
    source_data = sources_data.news
    source = FeedSourceFactory.create(
        url=source_data[0]["url"], feed_type=FeedType.news.name
    )
    omitted_item = FeedItemFactory.create(is_news=True, source=source)
    # Fails on its detail, after its FeedItem is written
    undated = deepcopy(source_data[0]["items"][0])
    undated["guid"] = "undated"
    undated["detail"]["publish_date"] = None
    source_data[0]["items"].append(undated)
    loaded_guids = [item["guid"] for item in source_data[0]["items"][:-1]]

    loaders.load_feed_sources(FeedType.news.name, source_data)

    assert FeedItem.objects.filter(pk=omitted_item.pk).exists()
    assert not FeedItem.objects.filter(guid="undated").exists()
    assert set(
        FeedItem.objects.filter(source=source).values_list("guid", flat=True)
    ) == {omitted_item.guid, *loaded_guids}


@pytest.mark.parametrize("empty_data", [True, False])
def test_load_feed_sources_delete_old_items(sources_data, empty_data):
    """Tests that load_sources deletes old items and images"""
    source_data = sources_data.events
    source = FeedSourceFactory.create(
        url=source_data[0]["url"], feed_type=FeedType.events.name
    )
    omitted_event_item = FeedItemFactory.create(is_event=True, source=source)

    expired_event_item = FeedItemFactory.create(is_event=True, source=source)
    expired_event_item.event_details.event_datetime = "2000-01-01T00:00:00Z"
    expired_event_item.event_details.save()

    other_source_item = FeedItemFactory.create(is_event=True)
    orphaned_image = FeedImageFactory.create()  # no source or item

    if empty_data:
        source_data[0]["items"] = []
    loaders.load_feed_sources(FeedType.events.name, source_data)

    # Existing feed items with future dates should be removed only if source data exists
    assert FeedItem.objects.filter(pk=omitted_event_item.pk).exists() is empty_data
    assert (
        FeedImage.objects.filter(pk=omitted_event_item.image.pk).exists() is empty_data
    )

    # Events from other sources should be unaffected
    assert FeedItem.objects.filter(pk=other_source_item.pk).exists() is True

    # Old events and orphaned images should always be removed
    assert FeedItem.objects.filter(pk=expired_event_item.pk).exists() is False
    assert FeedImage.objects.filter(pk=expired_event_item.image.pk).exists() is False
    assert FeedImage.objects.filter(pk=orphaned_image.pk).exists() is False

    assert FeedItem.objects.filter(source=source).count() == 1 if empty_data else 2


def test_load_item_null_data():
    """None should be returned from load_item if input data is None"""
    assert loaders.load_feed_item(FeedSourceFactory.create(), None) is None


def test_load_source_null_data():
    """None should be returned from load_feed_source if input data is None"""
    assert loaders.load_feed_source(FeedType.news.name, None) is None


def test_load_image_null_data():
    """Test that"""

    assert (
        loaders.load_image(FeedItemFactory.create(), {"url": None, "description": None})
        is None
    )
    assert (
        loaders.load_image(
            FeedItemFactory.create(),
            {"url": "http://learn.mit.edu/test-image.png", "description": None},
        )
        is not None
    )
