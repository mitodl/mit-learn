"""Tests for learning_resources APIs"""

import pytest
from django.conf import settings
from django.db import IntegrityError, transaction
from requests import RequestException

from learning_resources.api import (
    clear_featured_list_caches,
    sync_website_content_to_learning_resource,
    unpublish_website_content_learning_resource,
    website_content_readable_id,
)
from learning_resources.constants import (
    ARTICLE_RESOURCE_CATEGORY,
    LearningResourceType,
)
from learning_resources.factories import LearningResourceTopicFactory
from learning_resources.models import LearningResource
from vector_search.constants import RESOURCES_COLLECTION_NAME
from website_content.constants import WebsiteContentType
from website_content.factories import WebsiteContentFactory

pytestmark = [pytest.mark.django_db]


@pytest.fixture(autouse=True)
def mock_upserted(mocker):
    """Mock the search hand-off; that end of the sync is covered elsewhere."""
    return mocker.patch("learning_resources.api.resource_upserted_actions")


@pytest.fixture(autouse=True)
def mock_unpublished(mocker):
    """Mock the search hand-off for the removal path."""
    return mocker.patch("learning_resources.api.resource_unpublished_actions")


@pytest.fixture(autouse=True)
def mock_remove_points(mocker):
    """Mock the inline Qdrant removal; the tests about it assert on this."""
    return mocker.patch("vector_search.utils.remove_points_matching_params")


def _published_content(**kwargs):
    """Articles are the only type that gets mirrored, so default to one."""
    kwargs.setdefault("content_type", WebsiteContentType.article.name)
    return WebsiteContentFactory.create(is_published=True, **kwargs)


def test_sync_creates_a_document_resource_categorised_as_an_article(mock_upserted):
    """
    A published article becomes a published `document` resource.

    `article` is not a resource type -- 0105 folded it into `document` -- so the
    "Article" category is what distinguishes it, matching the MIT Climate ETL.
    """
    content = _published_content(title="A Topical Article", content_type="article")

    resource = sync_website_content_to_learning_resource(content)

    assert resource.resource_type == LearningResourceType.document.name
    assert resource.resource_category == ARTICLE_RESOURCE_CATEGORY
    assert resource.readable_id == website_content_readable_id(content.id)
    assert resource.title == "A Topical Article"
    assert resource.published is True
    # Editorial content has no external platform or offeror, and is not ETL'd.
    assert resource.platform is None
    assert resource.offered_by is None
    assert resource.etl_source == ""
    mock_upserted.assert_called_once()


def test_sync_stores_an_absolute_url():
    """`get_url` is relative; the resource's url has to be resolvable on its own."""
    content = _published_content(title="Linkable", content_type="article")

    resource = sync_website_content_to_learning_resource(content)

    assert content.get_url() is not None
    assert resource.url == f"{settings.APP_BASE_URL.rstrip('/')}{content.get_url()}"


def test_sync_flattens_the_content_into_the_description():
    """Body text reaches the description so the resource is keyword-searchable."""
    content = _published_content(
        content={
            "type": "doc",
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {"type": "text", "text": "Climate models"},
                        {"type": "text", "text": " and their limits"},
                    ],
                }
            ],
        },
    )

    resource = sync_website_content_to_learning_resource(content)

    assert resource.description == "Climate models and their limits"


def test_sync_expands_topics_to_their_ancestors():
    """
    The editor stores only the leaves it picked, so the resource is where the
    ancestor chain gets filled in -- that is what topic filtering searches on.
    """
    grandparent = LearningResourceTopicFactory.create(name="Science")
    parent = LearningResourceTopicFactory.create(name="Physics", parent=grandparent)
    leaf = LearningResourceTopicFactory.create(name="Optics", parent=parent)
    content = _published_content()
    content.topics.set([leaf])

    resource = sync_website_content_to_learning_resource(content)

    assert sorted(resource.topics.values_list("name", flat=True)) == [
        "Optics",
        "Physics",
        "Science",
    ]


def test_sync_is_idempotent_and_updates_in_place():
    """Re-publishing the same item must not leave a second resource behind."""
    content = _published_content(title="First title")

    first = sync_website_content_to_learning_resource(content)
    content.title = "Second title"
    content.save()
    second = sync_website_content_to_learning_resource(content)

    assert first.id == second.id
    assert second.title == "Second title"
    assert (
        LearningResource.objects.filter(
            readable_id=website_content_readable_id(content.id)
        ).count()
        == 1
    )


def test_sync_drops_a_deselected_topic():
    """Topics are replaced, not accumulated, when the editor removes one."""
    kept, removed = LearningResourceTopicFactory.create_batch(2)
    content = _published_content()
    content.topics.set([kept, removed])
    sync_website_content_to_learning_resource(content)

    content.topics.set([kept])
    resource = sync_website_content_to_learning_resource(content)

    assert list(resource.topics.values_list("id", flat=True)) == [kept.id]


def test_unpublish_marks_the_resource_unpublished(mock_unpublished):
    """The row is kept and unpublished, so republishing restores it in place."""
    content = _published_content()
    resource = sync_website_content_to_learning_resource(content)

    unpublish_website_content_learning_resource(content.id)

    resource.refresh_from_db()
    assert resource.published is False
    mock_unpublished.assert_called_once_with(resource)


def test_unpublish_removes_the_embeddings_in_the_request(settings, mock_remove_points):
    """
    The Qdrant points go before the response, not when a worker gets to them.

    `resource_unpublished_actions` queues that removal, but vector search
    answers from the payloads themselves, and a payload still reads as
    published because unpublishing deletes the point rather than rewriting it.
    Queued alone, the unpublished article stays a search hit meanwhile.
    """
    settings.QDRANT_ENABLE_INDEXING_PLUGIN_HOOKS = True
    content = _published_content()
    sync_website_content_to_learning_resource(content)

    unpublish_website_content_learning_resource(content.id)

    # Keyed on the readable_id rather than re-serializing the resource to
    # derive the same filter, which is all `remove_embeddings` would add.
    mock_remove_points.assert_called_once_with(
        {"readable_id": website_content_readable_id(content.id)},
        collection_name=RESOURCES_COLLECTION_NAME,
    )


def test_unpublish_survives_an_unreachable_qdrant(settings, mock_remove_points):
    """
    The queued removal is the one carrying retries, so a failure here is
    logged and dropped: the editor's unpublish cannot fail over the index.
    """
    settings.QDRANT_ENABLE_INDEXING_PLUGIN_HOOKS = True
    mock_remove_points.side_effect = ConnectionError("qdrant is unreachable")
    content = _published_content()
    resource = sync_website_content_to_learning_resource(content)

    unpublish_website_content_learning_resource(content.id)

    resource.refresh_from_db()
    assert resource.published is False


def test_unpublish_leaves_qdrant_alone_when_the_hooks_are_off(
    settings, mock_remove_points
):
    """With the indexing hooks off, nothing wrote the points to begin with."""
    settings.QDRANT_ENABLE_INDEXING_PLUGIN_HOOKS = False
    content = _published_content()
    sync_website_content_to_learning_resource(content)

    unpublish_website_content_learning_resource(content.id)

    assert mock_remove_points.called is False


def test_unpublish_without_a_resource_is_a_noop(mock_unpublished):
    """A draft never had a resource; unpublishing it must not raise."""
    content = WebsiteContentFactory.create(is_published=False)

    unpublish_website_content_learning_resource(content.id)

    assert mock_unpublished.called is False


def test_republishing_restores_the_same_resource():
    """The unpublished row is reused rather than a second one created."""
    content = _published_content()
    original = sync_website_content_to_learning_resource(content)
    unpublish_website_content_learning_resource(content.id)

    restored = sync_website_content_to_learning_resource(content)

    assert restored.id == original.id
    assert restored.published is True


def test_a_second_resource_for_the_same_content_is_rejected():
    """
    Two concurrent syncs of one item must not each insert a row.

    `unique_together` spans `platform`, which these rows leave NULL, and
    Postgres treats NULLs in a unique index as distinct -- so it rejects
    nothing here. Only the partial index on the readable_id prefix does, and
    without it every later sync for the item would fail with
    MultipleObjectsReturned.
    """
    content = _published_content()
    sync_website_content_to_learning_resource(content)

    with pytest.raises(IntegrityError), transaction.atomic():
        LearningResource.objects.create(
            platform=None,
            readable_id=website_content_readable_id(content.id),
            resource_type=LearningResourceType.document.name,
            title="duplicate",
            resource_category=ARTICLE_RESOURCE_CATEGORY,
            published=True,
        )

    assert (
        LearningResource.objects.filter(
            readable_id=website_content_readable_id(content.id)
        ).count()
        == 1
    )


def test_the_unique_index_does_not_catch_lookalike_ids():
    """
    `_` is a single-character wildcard in LIKE, so an unescaped prefix would
    index ids such as `websiteXcontent:1` too and reject duplicates of rows
    this has no business constraining.
    """
    shared = {
        "platform": None,
        "readable_id": "websiteXcontent:1",
        "resource_type": LearningResourceType.document.name,
        "resource_category": ARTICLE_RESOURCE_CATEGORY,
        "published": True,
    }
    LearningResource.objects.create(title="one", **shared)
    # Raises IntegrityError if the index predicate is not escaped.
    LearningResource.objects.create(title="two", **shared)

    assert LearningResource.objects.filter(readable_id="websiteXcontent:1").count() == 2


def test_clear_featured_list_caches(mocker):
    """Clears the endpoint's Redis prefix, then purges the pages that show a list"""
    manager = mocker.Mock()
    manager.attach_mock(
        mocker.patch("learning_resources.api.clear_views_cache"), "clear_views_cache"
    )
    manager.attach_mock(
        mocker.patch("learning_resources.api.call_fastly_purge_surrogate_keys"),
        "purge_keys",
    )

    clear_featured_list_caches()

    assert manager.mock_calls == [
        mocker.call.clear_views_cache(key_prefix="featured_lists"),
        mocker.call.purge_keys(["path:/"], timeout=5),
    ]


def test_clear_featured_list_caches_never_raises(mocker):
    """A Redis or Fastly failure is logged; the purge still runs after Redis fails"""
    mocker.patch(
        "learning_resources.api.clear_views_cache", side_effect=Exception("redis down")
    )
    mock_purge = mocker.patch(
        "learning_resources.api.call_fastly_purge_surrogate_keys",
        side_effect=RequestException("fastly down"),
    )

    clear_featured_list_caches()

    mock_purge.assert_called_once()
