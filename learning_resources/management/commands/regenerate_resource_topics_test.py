"""Tests for the regenerate_resource_topics management command"""

import pytest
from django.core.management import call_command

from learning_resources.factories import (
    LearningResourceFactory,
    LearningResourceTopicFactory,
    PracticeProblemFactory,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def topics():
    """Two top-level topics"""
    return {
        name: LearningResourceTopicFactory.create(name=name, parent=None)
        for name in ("Biology", "History")
    }


@pytest.fixture
def mock_model_topics(mocker):
    """Patch the decision model's answer"""
    return mocker.patch(
        "learning_resources_search.plugins.get_similar_topics_decision",
        return_value=["Biology"],
    )


@pytest.fixture
def mock_upserted(mocker):
    """Patch the search index update"""
    return mocker.patch(
        "learning_resources.management.commands.regenerate_resource_topics.resource_upserted_actions"
    )


def _names(resource):
    resource.refresh_from_db()
    return sorted(topic.name for topic in resource.topics.all())


def test_regenerate_resource_topics(topics, mock_model_topics, mock_upserted):
    """Each selected type's topics are replaced with the model's and reindexed"""
    video = LearningResourceFactory.create(is_video=True, topics=[topics["History"]])
    episode = LearningResourceFactory.create(
        is_podcast_episode=True, topics=[topics["History"]]
    )
    problem = PracticeProblemFactory.create().learning_resource
    problem.topics.set([topics["History"]])
    document = LearningResourceFactory.create(
        resource_type="document", etl_source="ocw", topics=[topics["History"]]
    )
    course = LearningResourceFactory.create(is_course=True, topics=[topics["History"]])
    podcast = LearningResourceFactory.create(
        is_podcast=True, topics=[topics["History"]]
    )

    call_command("regenerate_resource_topics")

    for resource in (video, episode, problem, document):
        assert _names(resource) == ["Biology"]
        mock_upserted.assert_any_call(
            resource, percolate=False, generate_embeddings=True
        )
    # podcasts keep the topics their podcast config gives them
    assert _names(course) == _names(podcast) == ["History"]


def test_regenerate_resource_topics_filters(topics, mock_model_topics, mock_upserted):
    """--resource-type and --limit narrow what is tagged"""
    videos = LearningResourceFactory.create_batch(
        3, is_video=True, topics=[topics["History"]]
    )
    episode = LearningResourceFactory.create(
        is_podcast_episode=True, topics=[topics["History"]]
    )

    call_command("regenerate_resource_topics", resource_types=["video"], limit=2)

    assert [_names(video) for video in sorted(videos, key=lambda v: v.id)] == [
        ["Biology"],
        ["Biology"],
        ["History"],
    ]
    assert _names(episode) == ["History"]


@pytest.mark.parametrize("dry_run", [True, False])
def test_regenerate_resource_topics_keeps_topics(
    topics, mock_model_topics, mock_upserted, dry_run
):
    """A dry run, or a model with no answer, leaves the topics alone"""
    mock_model_topics.return_value = [] if not dry_run else ["Biology"]
    video = LearningResourceFactory.create(is_video=True, topics=[topics["History"]])

    call_command("regenerate_resource_topics", dry_run=dry_run)

    assert _names(video) == ["History"]
    mock_upserted.assert_not_called()


def test_regenerate_resource_topics_model_error(
    topics, mock_model_topics, mock_upserted
):
    """A resource the model could not be asked about keeps its topics"""
    mock_model_topics.return_value = None
    video = LearningResourceFactory.create(is_video=True, topics=[topics["History"]])

    call_command("regenerate_resource_topics")

    assert _names(video) == ["History"]
    mock_upserted.assert_not_called()


def test_regenerate_resource_topics_unpublished_meanwhile(
    topics, mock_model_topics, mock_upserted
):
    """
    A resource unpublished while the model was answering stays unpublished and
    keeps its topics: the command saves onto a fresh copy of the row
    """
    video = LearningResourceFactory.create(is_video=True, topics=[topics["History"]])

    def unpublish_then_answer(*args, **kwargs):
        type(video).objects.filter(id=video.id).update(published=False)
        return ["Biology"]

    mock_model_topics.side_effect = unpublish_then_answer

    call_command("regenerate_resource_topics")

    video.refresh_from_db()
    assert video.published is False
    assert _names(video) == ["History"]
    mock_upserted.assert_not_called()


def test_regenerate_resource_topics_reindexes_after_a_concurrent_change(
    topics, mock_model_topics, mock_upserted
):
    """
    If ETL changes the topics while the model is answering, replacing them is a
    change and is reindexed, even when the model picks the topics read first
    """
    video = LearningResourceFactory.create(is_video=True, topics=[topics["Biology"]])

    def retag_then_answer(*args, **kwargs):
        type(video).objects.get(id=video.id).topics.set([topics["History"]])
        return ["Biology"]

    mock_model_topics.side_effect = retag_then_answer

    call_command("regenerate_resource_topics")

    assert _names(video) == ["Biology"]
    mock_upserted.assert_called_once()


def test_regenerate_resource_topics_documents(topics, mock_model_topics, mock_upserted):
    """
    The document type tags OCW documents such as open textbooks, and leaves
    practice problems and other sources' documents, such as MIT Climate
    articles, alone
    """
    textbook = LearningResourceFactory.create(
        resource_type="document", etl_source="ocw", topics=[]
    )
    problem = PracticeProblemFactory.create(learning_resource__etl_source="ocw")
    problem = problem.learning_resource
    problem.topics.set([topics["History"]])
    article = LearningResourceFactory.create(
        resource_type="document", etl_source="mit_climate", topics=[topics["History"]]
    )

    call_command("regenerate_resource_topics", resource_types=["document"])

    assert _names(textbook) == ["Biology"]
    assert _names(problem) == ["History"]
    assert _names(article) == ["History"]
