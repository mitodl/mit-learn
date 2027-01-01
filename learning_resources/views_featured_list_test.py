"""Tests for the featured lists API and its cache clearing"""

import pytest
from django.contrib.admin import site
from django.urls import reverse

from channels.factories import ChannelFactory
from learning_resources import factories, models
from learning_resources.admin import LearningResourceAdmin
from learning_resources.utils import (
    bulk_resources_unpublished_actions,
    resource_delete_actions,
    resource_unpublished_actions,
    update_editor_group,
)

pytestmark = pytest.mark.django_db

SEEDED_SLUGS = {
    "explore",
    "learn",
    "earn",
    "explore-featured",
    "explore-watch",
    "explore-listen",
    "explore-read",
    "learn-recommended-path",
    "explore-time-2-minutes",
    "explore-time-20-minutes",
    "explore-time-hour",
    "explore-time-weekend",
    "earn-price-comparison",
}


def path_with_items(*, published_items=3, unpublished_items=0, **kwargs):
    """Create a learning path with the given items, positions out of order"""
    path = factories.LearningPathFactory.create(resources=[], **kwargs)
    items = [
        factories.LearningPathRelationshipFactory.create(
            parent=path.learning_resource,
            child=factories.CourseFactory.create(
                is_unpublished=i >= published_items
            ).learning_resource,
            position=position,
        )
        for i, position in enumerate(
            [2, 0, 1, 3, 4][: published_items + unpublished_items]
        )
    ]
    return path.learning_resource, items


def fill_slot(slug, path):
    """Point a slot, seeded or not, at a path"""
    models.FeaturedList.objects.update_or_create(
        slug=slug, defaults={"learning_path": path}
    )


def test_migration_seeds_the_slots():
    """The slots the frontend asks for exist, empty, without any setup"""
    slots = models.FeaturedList.objects.filter(slug__in=SEEDED_SLUGS)
    assert {slot.slug for slot in slots} == SEEDED_SLUGS
    assert all(slot.learning_path is None for slot in slots)
    assert all(slot.description for slot in slots)


def test_explore_slot_no_longer_claims_the_explore_page():
    """The Explore page's Featured row has its own slot now"""
    explore = models.FeaturedList.objects.get(slug="explore")
    assert explore.description == "The home page's Explore card."


def test_earn_slot_no_longer_claims_the_earn_page():
    """The Earn page's price comparison has its own slot now"""
    earn = models.FeaturedList.objects.get(slug="earn")
    assert earn.description == "The home page's Earn card."


def test_list_earn_price_comparison_slot(client):
    """The Earn page's slot serves its path's published courses, in order"""
    path, items = path_with_items(published_items=2, unpublished_items=1)
    fill_slot("earn-price-comparison", path)

    resp = client.get(
        reverse("lr:v1:featured_lists_api-detail", args=["earn-price-comparison"])
    )

    assert resp.status_code == 200
    assert resp.json()["resource_ids"] == [
        item.child_id
        for item in sorted(items, key=lambda item: item.position)
        if item.child.published
    ]


def test_list_by_slug(client):
    """Lists come back with their published items, in order"""
    learn_path, learn_items = path_with_items(published_items=3, unpublished_items=1)
    earn_path, earn_items = path_with_items(published_items=2)
    fill_slot("learn", learn_path)
    fill_slot("earn", earn_path)
    factories.FeaturedListFactory.create(slug="not-asked-for")

    resp = client.get(
        reverse("lr:v1:featured_lists_api-list"), {"slug": ["learn", "earn"]}
    )

    assert resp.status_code == 200
    results = {slot["slug"]: slot for slot in resp.json()["results"]}
    assert set(results) == {"learn", "earn"}
    by_position = lambda items: [  # noqa: E731
        item.child_id
        for item in sorted(items, key=lambda item: item.position)
        if item.child.published
    ]
    assert results["learn"] == {
        "slug": "learn",
        "resource_list_id": learn_path.id,
        "title": learn_path.title,
        "description": learn_path.description or "",
        "resource_ids": by_position(learn_items),
    }
    assert len(results["learn"]["resource_ids"]) == 3
    assert results["earn"]["resource_ids"] == by_position(earn_items)


def test_list_explore_slots(client):
    """The Explore page's request for its four slots gets each filled one, in order"""
    explore_slugs = [
        "explore-featured",
        "explore-watch",
        "explore-listen",
        "explore-read",
    ]
    filled = {}
    for slug in explore_slugs[:3]:
        path, items = path_with_items(published_items=2, unpublished_items=1)
        fill_slot(slug, path)
        filled[slug] = [
            item.child_id
            for item in sorted(items, key=lambda item: item.position)
            if item.child.published
        ]

    resp = client.get(reverse("lr:v1:featured_lists_api-list"), {"slug": explore_slugs})

    assert resp.status_code == 200
    results = {slot["slug"]: slot["resource_ids"] for slot in resp.json()["results"]}
    # explore-read has no path, so it is left out.
    assert results == filled


def test_unpublished_path_still_serves_its_published_items(client):
    """Staff keep these paths unpublished; only their items must be published"""
    path, items = path_with_items(published_items=2, unpublished_items=1)
    path.published = False
    path.save()
    fill_slot("explore", path)

    resp = client.get(reverse("lr:v1:featured_lists_api-detail", args=["explore"]))

    assert resp.status_code == 200
    assert resp.json()["resource_list_id"] == path.id
    assert sorted(resp.json()["resource_ids"]) == sorted(
        item.child_id for item in items if item.child.published
    )


def test_empty_slots_are_left_out(client):
    """A slot with no list is missing from the list and a 404 on its own"""
    path, _ = path_with_items()
    fill_slot("learn", path)

    list_resp = client.get(
        reverse("lr:v1:featured_lists_api-list"), {"slug": ["learn", "explore"]}
    )
    detail_resp = client.get(
        reverse("lr:v1:featured_lists_api-detail", args=["explore"])
    )

    assert [slot["slug"] for slot in list_resp.json()["results"]] == ["learn"]
    assert detail_resp.status_code == 404


def test_retrieve_unknown_slug(client):
    """A slug with no slot is a 404"""
    resp = client.get(reverse("lr:v1:featured_lists_api-detail", args=["nope"]))
    assert resp.status_code == 404


def test_delete_featured_path_is_refused(client, user):
    """A path in a slot can't be deleted; the response names the slot"""
    update_editor_group(user, True)  # noqa: FBT003
    path, _ = path_with_items(author=user)
    fill_slot("learn", path)
    client.force_login(user)

    resp = client.delete(reverse("lr:v1:learningpaths_api-detail", args=[path.id]))

    assert resp.status_code == 400
    assert "(learn)" in resp.json()[0]
    assert models.LearningResource.objects.filter(id=path.id).exists()


@pytest.fixture
def slotted_path(client, user):
    """Put a learning path in a slot (and no channel), logging in an editor"""
    update_editor_group(user, True)  # noqa: FBT003
    path, items = path_with_items(author=user)
    fill_slot("learn", path)
    client.force_login(user)
    return path, items


def test_path_edit_clears_featured_list_caches(
    client,
    slotted_path,
    mock_featured_clear,
    django_capture_on_commit_callbacks,
):
    """Editing a slot's path clears the featured list caches, not the channels'"""
    path, _ = slotted_path

    with django_capture_on_commit_callbacks(execute=True):
        resp = client.patch(
            reverse("lr:v1:learningpaths_api-detail", args=[path.id]),
            data={"title": "New title"},
            format="json",
        )

    assert resp.status_code == 200
    mock_featured_clear.assert_called_once_with(
        ["featured_lists"], ["/", "/explore", "/learn", "/earn"]
    )


def test_path_featured_by_a_channel_and_a_slot_clears_both_at_once(
    client,
    slotted_path,
    mock_featured_clear,
    django_capture_on_commit_callbacks,
):
    """A path both a channel and a slot feature clears both caches in one call"""
    path, _ = slotted_path
    channel = ChannelFactory.create(is_unit=True, featured_list=path)

    with django_capture_on_commit_callbacks(execute=True):
        resp = client.patch(
            reverse("lr:v1:learningpaths_api-detail", args=[path.id]),
            data={"title": "New title"},
            format="json",
        )

    assert resp.status_code == 200
    mock_featured_clear.assert_called_once_with(
        ["featured_resources", "featured_lists"],
        [channel.channel_url, "/", "/", "/explore", "/learn", "/earn"],
    )


def test_path_item_add_clears_featured_list_caches(
    client,
    slotted_path,
    mock_featured_clear,
    django_capture_on_commit_callbacks,
):
    """Adding an item to a slot's path clears the featured list caches"""
    path, _ = slotted_path

    with django_capture_on_commit_callbacks(execute=True):
        resp = client.post(
            reverse("lr:v1:learningpathitems_api-list", args=[path.id]),
            data={"child": factories.CourseFactory.create().learning_resource.id},
            format="json",
        )

    assert resp.status_code == 201
    mock_featured_clear.assert_called_once_with(
        ["featured_lists"], ["/", "/explore", "/learn", "/earn"]
    )


def test_edit_of_unslotted_path_clears_nothing(
    client, user, mock_featured_clear, django_capture_on_commit_callbacks
):
    """A path in no slot leaves the featured list caches alone"""
    update_editor_group(user, True)  # noqa: FBT003
    path, _ = path_with_items(author=user)
    client.force_login(user)

    with django_capture_on_commit_callbacks(execute=True):
        resp = client.patch(
            reverse("lr:v1:learningpaths_api-detail", args=[path.id]),
            data={"title": "New title"},
            format="json",
        )

    assert resp.status_code == 200
    mock_featured_clear.assert_not_called()


@pytest.fixture
def mock_api_list_clear(mocker):
    """Mock the featured list cache clear the shared resource actions call,
    and the search plugins those actions also trigger
    """
    mocker.patch("learning_resources.utils.get_plugin_manager")
    return mocker.patch("learning_resources.api.clear_featured_list_caches")


@pytest.mark.parametrize("slotted", [True, False])
def test_item_unpublish_clears_featured_list_caches(
    mock_api_list_clear, django_capture_on_commit_callbacks, slotted
):
    """Unpublishing an item of a slot's path, as the ETL and webhooks do, clears
    the featured list caches; an item of an unslotted path doesn't
    """
    path, items = path_with_items()
    if slotted:
        fill_slot("learn", path)
    item = items[0].child
    item.published = False
    item.save()

    with django_capture_on_commit_callbacks(execute=True):
        resource_unpublished_actions(item)

    assert mock_api_list_clear.call_count == (1 if slotted else 0)


def test_bulk_unpublish_clears_featured_list_caches(
    mock_api_list_clear, django_capture_on_commit_callbacks
):
    """A bulk unpublish that includes a slot's item clears the caches once"""
    path, items = path_with_items()
    fill_slot("learn", path)
    other = factories.CourseFactory.create().learning_resource

    with django_capture_on_commit_callbacks(execute=True):
        bulk_resources_unpublished_actions(
            [items[0].child.id, items[1].child.id, other.id], "course"
        )

    mock_api_list_clear.assert_called_once_with()


def test_item_delete_clears_featured_list_caches(
    mock_api_list_clear, django_capture_on_commit_callbacks
):
    """Deleting a slot's item clears the caches, though the delete cascades
    the item out of the path
    """
    path, items = path_with_items()
    fill_slot("learn", path)

    with django_capture_on_commit_callbacks(execute=True):
        resource_delete_actions(items[0].child)

    mock_api_list_clear.assert_called_once_with()


@pytest.mark.parametrize("edited", ["path", "item"])
def test_admin_save_clears_featured_list_caches(
    rf, admin_user, mock_api_list_clear, django_capture_on_commit_callbacks, edited
):
    """Saving a slot's path, or an item of it, in the resource admin clears
    the caches
    """
    path, items = path_with_items()
    fill_slot("learn", path)
    resource = path if edited == "path" else items[0].child
    resource.published = False
    request = rf.post("/")
    request.user = admin_user

    with django_capture_on_commit_callbacks(execute=True):
        LearningResourceAdmin(models.LearningResource, site).save_model(
            request, resource, form=None, change=True
        )

    mock_api_list_clear.assert_called_once_with()


def test_admin_item_delete_clears_featured_list_caches(
    admin_client, mock_api_list_clear, django_capture_on_commit_callbacks
):
    """Deleting a slot's item in the resource admin clears the caches"""
    path, items = path_with_items()
    fill_slot("learn", path)
    item = items[0].child

    with django_capture_on_commit_callbacks(execute=True):
        resp = admin_client.post(
            reverse("admin:learning_resources_learningresource_delete", args=[item.id]),
            data={"post": "yes"},
        )

    assert resp.status_code == 302
    assert not models.LearningResource.objects.filter(id=item.id).exists()
    mock_api_list_clear.assert_called_once_with()
