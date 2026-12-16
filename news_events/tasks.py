"""Tasks for news_events"""

from learning_resources.lib.warehouse import BaseWarehouseETLTask, iter_rows
from main.celery import app
from news_events.constants import FeedType
from news_events.etl import pipelines, warehouse


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_medium_mit_news():
    """Run the Medium MIT News ETL pipeline"""
    pipelines.medium_mit_news_etl()


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_ol_events():
    """Run the Open Learning Events ETL pipeline"""
    pipelines.ol_events_etl()


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_mitpe_news():
    """Run the MIT Professional Education news ETL pipeline"""
    pipelines.mitpe_news_etl()


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_mitpe_events():
    """Run the MIT Professional Education events ETL pipeline"""
    pipelines.mitpe_events_etl()


@app.task(acks_late=True, reject_on_worker_lost=True)
def get_website_content_news():
    """Run the website content news ETL pipeline"""

    pipelines.articles_news_etl()


@app.task(name="news_events.tasks.get_articles_news")
def get_articles_news():
    """Backward-compatible alias for get_website_content_news."""
    pipelines.articles_news_etl()


@app.task(
    bind=True,
    autoretry_for=(Exception,),
    retry_kwargs={"max_retries": 3, "countdown": 5},
)
def delete_website_content_from_news(self, content_id: int):
    """
    Remove a website content item's entry from the news feed.

    The counterpart to `sync_website_content_to_news`, run when an item is
    unpublished. The deletion is keyed on the feed guid rather than on a loaded
    WebsiteContent, so it still cleans up after content that has since been
    removed, and is a safe no-op when there is nothing to delete.

    Args:
        content_id (int): The ID of the WebsiteContent item to remove

    Retry policy:
        - Retries up to 3 times on any exception
        - 5 second delay between retries
    """
    import logging

    from news_events.etl.articles_news import delete_website_content_news_from_news
    from website_content.models import WebsiteContent

    logger = logging.getLogger(__name__)

    # Queued work can run late. If the item was republished in the meantime, a
    # stale delete would strip the feed entry the republish just (re)created, so
    # bail out -- the mirror of the sync task only loading a published row.
    # `objects` hides soft-deleted rows, so a row that is gone or soft-deleted
    # still falls through and gets cleaned up.
    if WebsiteContent.objects.filter(id=content_id, is_published=True).exists():
        logger.info(
            "WebsiteContent %s is published again, skipping news feed removal",
            content_id,
        )
        return

    try:
        deleted = delete_website_content_news_from_news(content_id)
    except Exception:
        logger.exception(
            "Failed to remove content %s from news feed (retry %s/%s)",
            content_id,
            self.request.retries,
            self.max_retries,
        )
        raise
    else:
        logger.info(
            "Removed %s news feed item(s) for content %s",
            deleted,
            content_id,
        )


@app.task(
    bind=True,
    autoretry_for=(Exception,),
    retry_kwargs={"max_retries": 3, "countdown": 5},
)
def sync_website_content_to_news(self, content_id: int):
    """
    Sync a single website content news item to the news feed.

    Args:
        content_id (int): The ID of the WebsiteContent item to sync

    Retry policy:
        - Retries up to 3 times on any exception
        - 5 second delay between retries
    """
    import logging

    from news_events.etl.articles_news import (
        delete_website_content_news_from_news,
        sync_single_website_content_news_to_news,
    )
    from website_content.models import WebsiteContent

    logger = logging.getLogger(__name__)

    try:
        content = WebsiteContent.objects.filter(
            id=content_id, is_published=True
        ).first()
        if content is None:
            # Unpublished or gone since this was queued. Remove any entry
            # rather than simply skipping: an earlier attempt of this task may
            # have created one before the row changed -- including an attempt
            # whose reconciliation below failed, which is what a retry lands
            # here. Deleting by guid is a no-op when there is nothing to
            # delete, so the ordinary "queued, then unpublished" case is free.
            logger.warning(
                "WebsiteContent %s not found or not published, removing any feed entry",
                content_id,
            )
            delete_website_content_news_from_news(content_id)
            return

        sync_single_website_content_news_to_news(content)

        # The published check above is a read, and the row can change under it:
        # unpublishing runs in the request, so it can land between that read
        # and this write and then have nothing queued behind it to notice --
        # leaving the story in the feed after it was taken down. Whoever writes
        # last reconciles, so re-read the row and undo if it has moved on.
        if not WebsiteContent.objects.filter(id=content_id, is_published=True).exists():
            logger.info(
                "WebsiteContent %s was unpublished while syncing, undoing the sync",
                content_id,
            )
            delete_website_content_news_from_news(content_id)
            return

        logger.info(
            "Successfully synced content %s to news feed",
            content_id,
        )
    except Exception:
        logger.exception(
            "Failed to sync content %s to news feed (retry %s/%s)",
            content_id,
            self.request.retries,
            self.max_retries,
        )
        raise


@app.task(
    name="news_events.tasks.sync_article_to_news",
    autoretry_for=(Exception,),
    retry_kwargs={"max_retries": 3, "countdown": 5},
)
def sync_article_to_news(article_id: int):
    """Backward-compatible alias for sync_website_content_to_news."""
    sync_website_content_to_news.apply(args=[article_id], throw=True)


class SyncFeedTask(BaseWarehouseETLTask):
    """
    Warehouse-pull sync of one external news or events feed, replacing its
    news_events pipeline once ETLSourceOwnership names the warehouse for the
    feed's (feed name, feed type) key. Each feed has its own subclass, because
    ownership is per feed and ``writes`` names one.

    Always a full sync of the feed, whatever ``since`` is: load_feed_sources
    deletes the items the batch leaves out. Feed items have no shadow
    comparison, so a run writes or skips.

    A run that would delete more than warehouse_guards.MAX_UNPUBLISH_SHARE of
    the feed's stored items, and more than warehouse.DELETE_FLOOR, fails before
    writing. Queue it with ``allow_mass_unpublish=True`` when the removal is
    real.
    """

    abstract = True
    writes = None

    def fetch_and_upsert(
        self,
        conn,
        *,
        since=None,  # noqa: ARG002
        allow_mass_unpublish: bool = False,
    ) -> int:
        """Read the feed's rows from its view and load them."""
        feed_name, (feed_type,) = self.writes
        return warehouse.sync_feed(
            feed_name,
            feed_type,
            list(iter_rows(conn, self.view_name, where={"feed_name": feed_name})),
            allow_mass_unpublish=allow_mass_unpublish,
        )


class SyncMediumMITNewsTask(SyncFeedTask):
    """Replaces get_medium_mit_news."""

    name = "news_events.tasks.SyncMediumMITNewsTask"
    table_name = warehouse.NEWS_VIEW
    writes = ("medium_mit_news", [FeedType.news.name])


SyncMediumMITNewsTask = app.register_task(SyncMediumMITNewsTask())


class SyncMITPENewsTask(SyncFeedTask):
    """Replaces get_mitpe_news."""

    name = "news_events.tasks.SyncMITPENewsTask"
    table_name = warehouse.NEWS_VIEW
    writes = ("mitpe_news", [FeedType.news.name])


SyncMITPENewsTask = app.register_task(SyncMITPENewsTask())


class SyncOLEventsTask(SyncFeedTask):
    """Replaces get_ol_events."""

    name = "news_events.tasks.SyncOLEventsTask"
    table_name = warehouse.EVENTS_VIEW
    writes = ("ol_events", [FeedType.events.name])


SyncOLEventsTask = app.register_task(SyncOLEventsTask())


class SyncMITPEEventsTask(SyncFeedTask):
    """Replaces get_mitpe_events."""

    name = "news_events.tasks.SyncMITPEEventsTask"
    table_name = warehouse.EVENTS_VIEW
    writes = ("mitpe_events", [FeedType.events.name])


SyncMITPEEventsTask = app.register_task(SyncMITPEEventsTask())
