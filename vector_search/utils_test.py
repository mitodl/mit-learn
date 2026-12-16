import asyncio
import difflib
import importlib
import json
import math
import os
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock

import numpy as np
import pytest
from asgiref.sync import async_to_sync
from django.conf import settings
from django.contrib.auth.models import Group
from django.urls import reverse
from freezegun import freeze_time
from langchain_core.documents import Document
from qdrant_client import QdrantClient, models
from qdrant_client.http.models.models import CountResult
from qdrant_client.hybrid.fusion import reciprocal_rank_fusion
from qdrant_client.models import PointStruct

import vector_search.utils as vs_utils
from learning_resources.constants import (
    CONTENT_FILE_LARGE_FIELDS,
    GROUP_CONTENT_FILE_CONTENT_VIEWERS,
    LearningResourceType,
    PlatformType,
)
from learning_resources.etl.constants import ETLSource
from learning_resources.etl.olx import get_edx_module_id
from learning_resources.factories import (
    ContentFileFactory,
    LearningResourceFactory,
    LearningResourcePlatformFactory,
    LearningResourcePriceFactory,
    LearningResourceRunFactory,
    LearningResourceTopicFactory,
)
from learning_resources.models import ContentFile, LearningResource
from learning_resources.serializers import LearningResourceMetadataDisplaySerializer
from learning_resources_search.constants import (
    CONTENT_FILE_TYPE,
    COURSE_TYPE,
)
from learning_resources_search.serializers import (
    serialize_bulk_content_files,
    serialize_bulk_learning_resources,
)
from main import settings as main_settings
from main.utils import checksum_for_content, now_in_utc
from vector_search import constants
from vector_search.constants import (
    COMPLETENESS_PAYLOAD_KEY,
    CONTENT_FILES_COLLECTION_NAME,
    NEXT_START_DATE_PAYLOAD_KEY,
    ORDER_BY_MISSING_VALUE,
    PROGRAM_SCORE_BOOST_NAME,
    QDRANT_CONTENT_FILE_INDEXES,
    QDRANT_CONTENT_FILE_PARAM_MAP,
    QDRANT_LEARNING_RESOURCE_INDEXES,
    QDRANT_OPTIMIZER_FLUSH_INTERVAL_LARGE,
    QDRANT_OPTIMIZER_FLUSH_INTERVAL_MEDIUM,
    QDRANT_OPTIMIZER_FLUSH_INTERVAL_SMALL,
    QDRANT_OPTIMIZER_FLUSH_INTERVAL_XLARGE,
    QDRANT_OPTIMIZER_INDEXING_THRESHOLD_RATIO,
    QDRANT_OPTIMIZER_SEGMENT_LARGE,
    QDRANT_OPTIMIZER_SEGMENT_MEDIUM,
    QDRANT_OPTIMIZER_SEGMENT_SMALL,
    QDRANT_OPTIMIZER_SEGMENT_XLARGE,
    QDRANT_OPTIMIZER_THRESHOLD_LARGE,
    QDRANT_OPTIMIZER_THRESHOLD_MEDIUM,
    QDRANT_OPTIMIZER_THRESHOLD_SMALL,
    QDRANT_RESOURCE_PARAM_MAP,
    RESOURCE_AGE_DATE_PAYLOAD_KEY,
    RESOURCE_EMBEDDING_CHECKSUM_FIELD,
    RESOURCES_COLLECTION_NAME,
    RESOURCES_PAYLOAD_EXCLUDE,
    RESOURCES_RETRIEVE_PAYLOAD,
    SECONDS_PER_YEAR,
)
from vector_search.encoders.utils import dense_encoder, sparse_encoder
from vector_search.utils import (
    _chunk_documents,
    _chunk_markdown_documents,
    _content_file_vector_hits,
    _embed_course_metadata_as_contentfile,
    _generate_content_file_points,
    _get_text_splitter,
    _is_markdown_content,
    _resource_payload_hits,
    _resource_vector_hits,
    _set_payload,
    async_content_file_chunks_for_resource,
    async_qdrant_aggregations,
    check_missing_content_file_ids,
    completeness_penalty_expression,
    compute_optimizer_settings,
    create_qdrant_collections,
    custom_score_formula,
    embed_learning_resources,
    embed_topics,
    filter_existing_qdrant_points,
    order_by_query,
    qdrant_query_conditions,
    remove_qdrant_records,
    resource_embedding_checksum,
    resources_payload_selector,
    score_formula_overrides,
    score_formula_query,
    should_generate_content_embeddings,
    should_generate_resource_embeddings,
    staleness_penalty_expression,
    update_content_file_payload,
    update_featured_ranks,
    update_learning_resource_payload,
    update_qdrant_indexes,
    vector_point_id,
    vector_point_key,
)
from vector_search.utils import qdrant_client as vector_qdrant_client

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("point_count", "shard_number", "segment_size", "flush_interval"),
    [
        (
            0,
            10,
            QDRANT_OPTIMIZER_SEGMENT_SMALL,
            QDRANT_OPTIMIZER_FLUSH_INTERVAL_SMALL,
        ),
        (
            QDRANT_OPTIMIZER_THRESHOLD_SMALL - 1,
            1,
            QDRANT_OPTIMIZER_SEGMENT_SMALL,
            QDRANT_OPTIMIZER_FLUSH_INTERVAL_SMALL,
        ),
        (
            QDRANT_OPTIMIZER_THRESHOLD_SMALL,
            1,
            QDRANT_OPTIMIZER_SEGMENT_MEDIUM,
            QDRANT_OPTIMIZER_FLUSH_INTERVAL_MEDIUM,
        ),
        (
            QDRANT_OPTIMIZER_THRESHOLD_MEDIUM,
            2,
            QDRANT_OPTIMIZER_SEGMENT_MEDIUM,
            QDRANT_OPTIMIZER_FLUSH_INTERVAL_MEDIUM,
        ),
        (
            QDRANT_OPTIMIZER_THRESHOLD_MEDIUM,
            1,
            QDRANT_OPTIMIZER_SEGMENT_LARGE,
            QDRANT_OPTIMIZER_FLUSH_INTERVAL_LARGE,
        ),
        (
            QDRANT_OPTIMIZER_THRESHOLD_LARGE,
            4,
            QDRANT_OPTIMIZER_SEGMENT_LARGE,
            QDRANT_OPTIMIZER_FLUSH_INTERVAL_LARGE,
        ),
        (
            QDRANT_OPTIMIZER_THRESHOLD_LARGE,
            1,
            QDRANT_OPTIMIZER_SEGMENT_XLARGE,
            QDRANT_OPTIMIZER_FLUSH_INTERVAL_XLARGE,
        ),
    ],
)
def test_compute_optimizer_settings(
    point_count, shard_number, segment_size, flush_interval
):
    """Optimizer settings are determined by point count per shard."""
    assert compute_optimizer_settings(point_count, shard_number) == {
        "indexing_threshold": int(
            segment_size * QDRANT_OPTIMIZER_INDEXING_THRESHOLD_RATIO
        ),
        "flush_interval_sec": flush_interval,
    }


@pytest.mark.parametrize("content_type", ["course", "content_file"])
def test_vector_point_id_used_for_embed(mocker, content_type):
    # test the vector ids we generate for embedding resources and files
    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")
    mocker.patch(
        "vector_search.utils.qdrant_client",
        return_value=mock_qdrant,
    )
    if content_type == "course":
        resources = LearningResourceFactory.create_batch(5)
        mocker.patch(
            "vector_search.utils.filter_existing_qdrant_points",
            return_value=[r.readable_id for r in resources],
        )
    else:
        resources = ContentFileFactory.create_batch(5, content="test content")

    mocker.patch(
        "learning_resources.content_summarizer.ContentSummarizer.summarize_content_files_by_ids"
    )

    embed_learning_resources(
        [resource.id for resource in resources], content_type, overwrite=True
    )

    if content_type == "course":
        point_ids = [
            vector_point_id(f"{resource.platform.code}.{resource.readable_id}")
            for resource in resources
        ]
        assert sorted(
            [
                p.id
                for p in mock_qdrant.batch_update_points.mock_calls[0]
                .kwargs["update_operations"][0]
                .upsert.points
            ]
        ) == sorted(point_ids)
    else:
        point_ids = [
            vector_point_id(
                f"{resource['platform']['code']}.{resource['resource_readable_id']}.{resource['run_readable_id']}.{resource['key']}.0"
            )
            for resource in serialize_bulk_content_files([r.id for r in resources])
        ]
        assert sorted(
            [
                p.id
                for p in mock_qdrant.batch_update_points.mock_calls[0]
                .kwargs["update_operations"][0]
                .upsert.points
            ]
        ) == sorted(point_ids)


@pytest.mark.parametrize("content_type", ["course", "content_file"])
def test_embed_learning_resources_no_overwrite(mocker, content_type):
    # test when overwrite flag is false we dont re-embed existing resources
    if content_type == "course":
        resources = LearningResourceFactory.create_batch(5)
    else:
        resources = ContentFileFactory.create_batch(5, content="test content")
    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")
    mocker.patch(
        "vector_search.utils.qdrant_client",
        return_value=mock_qdrant,
    )
    if content_type == "course":
        # filter out 3 resources that are already embedded
        mocker.patch(
            "vector_search.utils.filter_existing_qdrant_points_by_ids",
            return_value=[
                vector_point_id(f"{r.platform.code}.{r.readable_id}")
                for r in resources[0:2]
            ],
        )
    else:
        # the last 2 contentfiles already have points in qdrant; the first 3 don't
        mock_qdrant.retrieve.return_value = [
            mocker.MagicMock(
                id=vector_point_id(
                    vector_point_key(doc, chunk_number=0, document_type="content_file")
                ),
                payload={"checksum": doc["checksum"]},
            )
            for doc in serialize_bulk_content_files([r.id for r in resources[3:5]])
        ]
    mocker.patch(
        "learning_resources.content_summarizer.ContentSummarizer.summarize_content_files_by_ids"
    )
    embed_learning_resources(
        [resource.id for resource in resources], content_type, overwrite=False
    )

    if content_type == "course":
        assert (
            len(
                list(
                    mock_qdrant.batch_update_points.mock_calls[0]
                    .kwargs["update_operations"][0]
                    .upsert.points
                )
            )
            == 2
        )
    else:
        assert (
            len(
                list(
                    mock_qdrant.batch_update_points.mock_calls[0]
                    .kwargs["update_operations"][0]
                    .upsert.points
                )
            )
            == 3
        )


@pytest.mark.parametrize("changed_field", ["readable_id", "platform"])
def test_embed_learning_resources_deletes_stale_points(mocker, changed_field):
    """
    Re-embedding a resource whose readable_id or platform (and so point id)
    changed leaves exactly one point for it, and other resources' points alone.
    """
    vector = [0.1, 0.2]
    client = QdrantClient(":memory:")
    client.create_collection(
        RESOURCES_COLLECTION_NAME,
        vectors_config=models.VectorParams(
            size=len(vector), distance=models.Distance.COSINE
        ),
    )
    mocker.patch("vector_search.utils.qdrant_client", return_value=client)
    mocker.patch("vector_search.utils.ensure_qdrant_collections")
    mocker.patch("vector_search.utils._embed_course_metadata_as_contentfile")
    mocker.patch(
        "vector_search.utils._process_resource_embeddings",
        side_effect=lambda docs, **_kwargs: (
            PointStruct(
                id=vector_point_id(vector_point_key(doc)),
                vector=vector,
                payload={"id": doc["id"], "readable_id": doc["readable_id"]},
            )
            for doc in docs
        ),
    )
    resource, other = LearningResourceFactory.create_batch(
        2,
        resource_type=COURSE_TYPE,
        platform=LearningResourcePlatformFactory.create(code=PlatformType.youtube.name),
    )
    embed_learning_resources([resource.id, other.id], COURSE_TYPE, overwrite=True)
    old_point_id = vector_point_id(f"{resource.platform.code}.{resource.readable_id}")

    if changed_field == "readable_id":
        resource.readable_id = "renumbered-readable-id"
    else:
        resource.platform = LearningResourcePlatformFactory.create(
            code=PlatformType.ocw.name
        )
    resource.save()
    embed_learning_resources([resource.id], COURSE_TYPE, overwrite=True)

    points = client.scroll(RESOURCES_COLLECTION_NAME, limit=10)[0]
    point_ids_by_resource = {}
    for point in points:
        point_ids_by_resource.setdefault(point.payload["id"], []).append(point.id)
    new_point_id = vector_point_id(f"{resource.platform.code}.{resource.readable_id}")
    assert new_point_id != old_point_id
    assert point_ids_by_resource == {
        resource.id: [new_point_id],
        other.id: [vector_point_id(f"{other.platform.code}.{other.readable_id}")],
    }


def test_embed_learning_resources_deletes_stale_points_when_unchanged(mocker):
    """
    A resource whose embedding context is unchanged only has its payload
    refreshed, yet its stale duplicates are still deleted -- even when nothing
    in the batch is re-embedded -- and its current point is kept.
    """
    vector = [0.1, 0.2]
    client = QdrantClient(":memory:")
    client.create_collection(
        RESOURCES_COLLECTION_NAME,
        vectors_config=models.VectorParams(
            size=len(vector), distance=models.Distance.COSINE
        ),
    )
    mocker.patch("vector_search.utils.qdrant_client", return_value=client)
    mocker.patch("vector_search.utils.ensure_qdrant_collections")
    mocker.patch("vector_search.utils._embed_course_metadata_as_contentfile")
    mocker.patch(
        "vector_search.utils._learning_resource_embedding_context",
        return_value="context",
    )
    mocker.patch(
        "vector_search.utils.should_generate_resource_embeddings",
        return_value=False,
    )
    resource, other = LearningResourceFactory.create_batch(2, resource_type=COURSE_TYPE)
    current_point_id = vector_point_id(
        f"{resource.platform.code}.{resource.readable_id}"
    )
    other_point_id = vector_point_id(f"{other.platform.code}.{other.readable_id}")
    stale_point_id = vector_point_id("stale.old-readable-id")
    client.upsert(
        RESOURCES_COLLECTION_NAME,
        points=[
            PointStruct(
                id=current_point_id, vector=vector, payload={"id": resource.id}
            ),
            PointStruct(id=stale_point_id, vector=vector, payload={"id": resource.id}),
            PointStruct(id=other_point_id, vector=vector, payload={"id": other.id}),
        ],
    )

    embed_learning_resources([resource.id], COURSE_TYPE, overwrite=True)

    point_ids = {
        point.id for point in client.scroll(RESOURCES_COLLECTION_NAME, limit=10)[0]
    }
    assert point_ids == {current_point_id, other_point_id}


def test_embed_learning_resources_leaves_unrenderable_resource_points(mocker):
    """A resource whose context failed to render has none of its points deleted"""
    mock_qdrant = mocker.patch("vector_search.utils.qdrant_client").return_value
    mocker.patch("vector_search.utils.ensure_qdrant_collections")
    mocker.patch("vector_search.utils._embed_course_metadata_as_contentfile")
    mocker.patch(
        "vector_search.utils._learning_resource_embedding_context",
        return_value=None,
    )
    resource = LearningResourceFactory.create(resource_type=COURSE_TYPE)

    embed_learning_resources([resource.id], COURSE_TYPE, overwrite=True)

    mock_qdrant.batch_update_points.assert_not_called()


def test_filter_existing_qdrant_points(mocker):
    """
    Test that filter_existing_qdrant_points filters out
    resources that are already embedded in Qdrant
    """
    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")
    mocker.patch(
        "vector_search.utils.qdrant_client",
        return_value=mock_qdrant,
    )
    resources = LearningResourceFactory.create_batch(10)
    already_embedded = resources[:3]
    mock_qdrant.scroll.return_value = [
        [
            PointStruct(
                id=resource.id,
                payload={"readable_id": resource.readable_id},
                vector=[0, 0, 0, 0],
            )
            for resource in already_embedded
        ],
        None,
    ]
    readable_ids = [r.readable_id for r in resources]
    filtered_readable_ids = filter_existing_qdrant_points(
        readable_ids, lookup_field="readable_id", collection_name="test.resources"
    )
    filtered_resources = LearningResource.objects.filter(
        readable_id__in=filtered_readable_ids
    )
    assert (
        len(
            [
                res.id
                for res in already_embedded
                if res.id in filtered_resources.values_list("id", flat=True)
            ]
        )
        == 0
    )
    assert filtered_resources.count() == 7


@pytest.mark.parametrize(
    ("platform_value", "expected_params"),
    [
        ({"code": "ocw"}, {"readable_id": "shared-readable-id", "platform": "ocw"}),
        (None, {"readable_id": "shared-readable-id"}),
    ],
)
def test_remove_qdrant_records_filters_learning_resources_by_platform(
    mocker, platform_value, expected_params
):
    """Learning resource deletes should not cross platform boundaries."""
    mocker.patch(
        "vector_search.utils.serialize_bulk_learning_resources",
        return_value=[
            {"readable_id": "shared-readable-id", "platform": platform_value}
        ],
    )
    mock_remove_points_matching_params = mocker.patch(
        "vector_search.utils.remove_points_matching_params"
    )
    mock_qdrant = mocker.patch("vector_search.utils.qdrant_client").return_value

    remove_qdrant_records([1], COURSE_TYPE)

    mock_remove_points_matching_params.assert_called_once_with(
        expected_params,
        collection_name=RESOURCES_COLLECTION_NAME,
    )
    # Stale points left under an old platform/readable_id go too
    mock_qdrant.delete.assert_called_once()
    delete_kwargs = mock_qdrant.delete.call_args.kwargs
    assert delete_kwargs["collection_name"] == RESOURCES_COLLECTION_NAME
    assert delete_kwargs["points_selector"].filter == models.Filter(
        must=[models.FieldCondition(key="id", match=models.MatchAny(any=[1]))]
    )


def test_remove_qdrant_records_removes_stale_resource_points(mocker):
    """Removing a resource also removes its points under an old readable_id"""
    vector = [0.1, 0.2]
    client = QdrantClient(":memory:")
    client.create_collection(
        RESOURCES_COLLECTION_NAME,
        vectors_config=models.VectorParams(
            size=len(vector), distance=models.Distance.COSINE
        ),
    )
    mocker.patch("vector_search.utils.qdrant_client", return_value=client)
    resource, other = LearningResourceFactory.create_batch(2)
    client.upsert(
        RESOURCES_COLLECTION_NAME,
        [
            PointStruct(
                id=vector_point_id(f"{resource.platform.code}.{readable_id}"),
                vector=vector,
                payload={
                    "id": resource.id,
                    "readable_id": readable_id,
                    "platform": {"code": resource.platform.code},
                },
            )
            for readable_id in [resource.readable_id, "renumbered-readable-id"]
        ]
        + [
            PointStruct(
                id=vector_point_id(f"{other.platform.code}.{other.readable_id}"),
                vector=vector,
                payload={"id": other.id, "readable_id": other.readable_id},
            )
        ],
    )

    remove_qdrant_records([resource.id], COURSE_TYPE)

    remaining = client.scroll(RESOURCES_COLLECTION_NAME, limit=10)[0]
    assert [point.payload["id"] for point in remaining] == [other.id]


def test_remove_qdrant_records_filters_content_files_by_platform(mocker):
    """Content file deletes should include the platform in their identity filter."""
    mocker.patch(
        "vector_search.utils.serialize_bulk_content_files",
        return_value=[
            {
                "platform": {"code": "mitxonline"},
                "run_readable_id": "shared-run-id",
                "resource_readable_id": "shared-readable-id",
                "key": "documents/syllabus.pdf",
            }
        ],
    )
    mock_remove_points_matching_params = mocker.patch(
        "vector_search.utils.remove_points_matching_params"
    )

    remove_qdrant_records([1], CONTENT_FILE_TYPE)

    mock_remove_points_matching_params.assert_called_once_with(
        {
            "platform": "mitxonline",
            "run_readable_id": "shared-run-id",
            "resource_readable_id": "shared-readable-id",
            "key": "documents/syllabus.pdf",
        },
        collection_name=CONTENT_FILES_COLLECTION_NAME,
    )


def test_force_create_qdrant_collections(mocker):
    """
    Test that the force flag will recreate collections
    even if they exist
    """
    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")
    mocker.patch(
        "vector_search.utils.qdrant_client",
        return_value=mock_qdrant,
    )
    mock_qdrant.collection_exists.return_value = True
    create_qdrant_collections(force_recreate=True)
    assert (
        mock_qdrant.create_collection.mock_calls[0].kwargs["collection_name"]
        == RESOURCES_COLLECTION_NAME
    )
    assert (
        mock_qdrant.create_collection.mock_calls[1].kwargs["collection_name"]
        == CONTENT_FILES_COLLECTION_NAME
    )
    assert (
        "dummy-embedding"
        in mock_qdrant.create_collection.mock_calls[0].kwargs["vectors_config"]
    )
    assert (
        "dummy-embedding"
        in mock_qdrant.create_collection.mock_calls[1].kwargs["vectors_config"]
    )


def test_auto_create_qdrant_collections(mocker):
    """
    Test that collections will get autocreated if they
    don't exist
    """
    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")
    mocker.patch(
        "vector_search.utils.qdrant_client",
        return_value=mock_qdrant,
    )
    mock_qdrant.collection_exists.return_value = False
    create_qdrant_collections(force_recreate=False)
    assert (
        mock_qdrant.create_collection.mock_calls[0].kwargs["collection_name"]
        == RESOURCES_COLLECTION_NAME
    )
    assert (
        mock_qdrant.create_collection.mock_calls[1].kwargs["collection_name"]
        == CONTENT_FILES_COLLECTION_NAME
    )
    assert (
        "dummy-embedding"
        in mock_qdrant.create_collection.mock_calls[0].kwargs["vectors_config"]
    )
    assert (
        "dummy-embedding"
        in mock_qdrant.create_collection.mock_calls[1].kwargs["vectors_config"]
    )


def test_skip_creating_qdrand_collections(mocker):
    """
    Test collections do not get recreated
    if they exist and force_recreate is False
    """
    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")
    mocker.patch(
        "vector_search.utils.qdrant_client",
        return_value=mock_qdrant,
    )
    mock_qdrant.collection_exists.return_value = False
    create_qdrant_collections(force_recreate=False)
    assert (
        mock_qdrant.create_collection.mock_calls[0].kwargs["collection_name"]
        == RESOURCES_COLLECTION_NAME
    )
    assert (
        mock_qdrant.create_collection.mock_calls[1].kwargs["collection_name"]
        == CONTENT_FILES_COLLECTION_NAME
    )
    assert (
        "dummy-embedding"
        in mock_qdrant.create_collection.mock_calls[0].kwargs["vectors_config"]
    )
    assert (
        "dummy-embedding"
        in mock_qdrant.create_collection.mock_calls[1].kwargs["vectors_config"]
    )


def test_create_qdrant_collections_enables_sparse_idf(mocker):
    """New collections weight their sparse terms by document frequency."""
    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")
    mocker.patch("vector_search.utils.qdrant_client", return_value=mock_qdrant)
    mock_qdrant.collection_exists.return_value = False

    create_qdrant_collections(force_recreate=False)

    for call in mock_qdrant.create_collection.mock_calls:
        sparse_vectors_config = call.kwargs.get("sparse_vectors_config")
        if sparse_vectors_config is None:
            continue
        assert sparse_vectors_config
        for params in sparse_vectors_config.values():
            assert params.modifier == models.Modifier.IDF
            # and the index config it is set alongside is unchanged
            assert params.index.on_disk is True


def test_create_qdrant_collections_keeps_payload_on_disk(mocker):
    """New collections keep their payload on disk, not preloaded into RAM."""
    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")
    mocker.patch("vector_search.utils.qdrant_client", return_value=mock_qdrant)
    mock_qdrant.collection_exists.return_value = False

    create_qdrant_collections(force_recreate=False)

    assert mock_qdrant.create_collection.mock_calls
    for call in mock_qdrant.create_collection.mock_calls:
        assert "on_disk_payload" not in call.kwargs
        assert call.kwargs["payload"] == models.PayloadStorageParams(
            memory=models.Memory.COLD
        )
    mock_qdrant.recreate_collection.assert_not_called()


def test_score_formula_query_without_penalties(mocker, settings):
    """
    An arm whose scores are not on the penalties' scale rescores with the
    boosts alone -- and needs none of the payload defaults, which exist only
    for the penalties.
    """
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    mocker.patch(
        "vector_search.utils.VECTOR_SEARCH_SCORE_BOOST",
        {RESOURCES_COLLECTION_NAME: [{"boost": 0.1, "params": {"free": True}}]},
    )

    formula_query = score_formula_query(
        RESOURCES_COLLECTION_NAME, include_penalties=False
    )

    score, boost = formula_query.formula.sum
    assert score == "$score"
    assert isinstance(boost, models.MultExpression)
    assert not formula_query.defaults


def test_score_formula_query_without_penalties_or_boosts(mocker, settings):
    """With the boosts gone too there is nothing left to rescore."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    mocker.patch("vector_search.utils.VECTOR_SEARCH_SCORE_BOOST", {})

    assert (
        score_formula_query(RESOURCES_COLLECTION_NAME, include_penalties=False) is None
    )


@pytest.mark.parametrize(
    "collection_name", [RESOURCES_COLLECTION_NAME, CONTENT_FILES_COLLECTION_NAME]
)
def test_remove_points_matching_params(mocker, collection_name):
    """Points are deleted by platform in either collection"""
    client = mocker.patch("vector_search.utils.qdrant_client").return_value

    vs_utils.remove_points_matching_params(
        {"platform": PlatformType.edx.name}, collection_name=collection_name
    )

    call = client.delete.call_args.kwargs
    assert call["collection_name"] == collection_name
    assert call["points_selector"].filter.must == [
        models.FieldCondition(key="platform.code", match=models.MatchValue(value="edx"))
    ]


def test_remove_points_matching_params_no_params(mocker):
    """No params means no delete, rather than deleting every point"""
    client = mocker.patch("vector_search.utils.qdrant_client").return_value

    vs_utils.remove_points_matching_params({})

    client.delete.assert_not_called()


def test_qdrant_query_conditions(mocker):
    """
    Test query filter mapping to qdrant conditions
    """
    params = {
        "q": "test",
        "topic": ["test topic 1", "test topic 2"],
        "offered_by": ["ocw", "edx"],
        "platform": ["edx"],
        "resource_type": ["course", "podcast"],
        "free": True,
    }
    filter_obj = qdrant_query_conditions(params)

    assert isinstance(filter_obj, models.Filter)
    assert (
        models.FieldCondition(
            key="offered_by.code", match=models.MatchAny(any=["ocw", "edx"])
        )
        in filter_obj.must
    )
    assert (
        models.FieldCondition(key="platform.code", match=models.MatchAny(any=["edx"]))
        in filter_obj.must
    )
    assert (
        models.FieldCondition(
            key="resource_type", match=models.MatchAny(any=["course", "podcast"])
        )
        in filter_obj.must
    )
    assert (
        models.FieldCondition(
            key="topics[].name",
            match=models.MatchAny(any=["test topic 1", "test topic 2"]),
        )
        in filter_obj.must
    )
    # test that items not in the filter map are ignored
    assert not any(
        isinstance(c, models.FieldCondition) and c.key == "q" for c in filter_obj.must
    )


def test_complex_qdrant_query_conditions():
    """Test that __isnull and __isempty lookups are correctly translated"""
    params = {
        "url__isnull": True,
        "title__isnull": False,
        "readable_id": "test-id",
    }

    filter_obj = qdrant_query_conditions(
        params, collection_name=RESOURCES_COLLECTION_NAME
    )

    assert isinstance(filter_obj, models.Filter)
    # url__isnull=True -> IsNullCondition in must
    assert any(
        isinstance(c, models.IsNullCondition) and c.is_null.key == "url"
        for c in filter_obj.must
    )

    # title__isnull=False -> IsNullCondition in must_not
    assert any(
        isinstance(c, models.IsNullCondition) and c.is_null.key == "title"
        for c in filter_obj.must_not
    )

    # readable_id="test-id" -> FieldCondition with match=MatchValue("test-id") in must
    assert any(
        isinstance(c, models.FieldCondition)
        and c.key == "readable_id"
        and isinstance(c.match, models.MatchValue)
        and c.match.value == "test-id"
        for c in filter_obj.must
    )


def test_expected_document_chunks(mocker):
    """
    Test that the expected number of chunks are uploaded
    """

    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = random.randrange(10, 120)  # noqa: S311
    settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP = random.randrange(  # noqa: S311
        1, settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE
    )

    encoder = dense_encoder()
    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")
    mocker.patch(
        "vector_search.utils.qdrant_client",
        return_value=mock_qdrant,
    )

    encoder.token_encoding_name = None

    content_file = ContentFileFactory.create(
        content="this is a.  test: document. " * 1000
    )
    chunked = _chunk_documents(
        [content_file.content],
        list(serialize_bulk_content_files([content_file.id])),
    )

    embed_learning_resources([content_file.id], "content_file", overwrite=True)

    num_points_uploaded = sum(
        [
            len(mock_call.kwargs["update_operations"][0].upsert.points)
            for mock_call in mock_qdrant.batch_update_points.mock_calls
        ]
    )

    assert len(chunked) == num_points_uploaded


def test_embed_learning_resources_chunks_content_file_serialization(mocker, settings):
    """
    QDRANT_CONTENT_FILE_SERIALIZATION_CHUNK_SIZE controls how many content files are serialized at once for embedding.
    """

    settings.QDRANT_CONTENT_FILE_SERIALIZATION_CHUNK_SIZE = 2
    mocker.patch("vector_search.utils.qdrant_client", return_value=MagicMock())
    mocker.patch("vector_search.utils.ensure_qdrant_collections")
    serialize_mock = mocker.patch(
        "vector_search.utils.serialize_bulk_content_files", return_value=[]
    )

    embed_learning_resources([1, 2, 3, 4, 5], CONTENT_FILE_TYPE, overwrite=True)

    assert [mock_call.args[0] for mock_call in serialize_mock.mock_calls] == [
        [1, 2],
        [3, 4],
        [5],
    ]


def test_document_chunker_tiktoken(mocker):
    """
    Test that we use tiktoken if a token encoding is specified
    """

    settings.LITELLM_TOKEN_ENCODING_NAME = None
    encoder = dense_encoder()
    encoder.token_encoding_name = None
    mocked_splitter = mocker.patch(
        "langchain_text_splitters.RecursiveCharacterTextSplitter.from_tiktoken_encoder"
    )

    _chunk_documents(["this is a test document"], [{}])
    mocked_splitter.assert_not_called()

    # work around cache for testing
    _get_text_splitter.cache_clear()
    settings.LITELLM_TOKEN_ENCODING_NAME = "test"  # noqa: S105
    _chunk_documents(["this is a test document"], [{}])
    mocked_splitter.assert_called()


def test_text_splitter_chunk_size_override(mocker):
    """
    Test that we always use the recursive splitter if chunk size is overriden
    """
    chunk_size = 100
    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = chunk_size
    settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP = chunk_size / 10
    encoder = dense_encoder()
    mocked_splitter = mocker.patch(
        "langchain_text_splitters.RecursiveCharacterTextSplitter"
    )
    encoder.token_encoding_name = "cl100k_base"  # noqa: S105
    _chunk_documents(["this is a test document"], [{}])
    assert mocked_splitter.mock_calls[0].kwargs["chunk_size"] == 100
    mocked_splitter = mocker.patch(
        "langchain_text_splitters.RecursiveCharacterTextSplitter"
    )
    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = None
    _chunk_documents(["this is a test document"], [{}])
    assert "chunk_size" not in mocked_splitter.mock_calls[0].kwargs


@pytest.mark.parametrize(
    ("doc", "expected"),
    [
        ({"file_type": "marketing_page"}, True),
        ({"file_extension": ".md"}, True),
        ({"file_type": "marketing_page", "file_extension": ".md"}, True),
        ({"file_type": "page", "file_extension": ".html"}, False),
        ({}, False),
    ],
)
def test_is_markdown_content(doc, expected):
    assert _is_markdown_content(doc) == expected


def test_chunk_markdown_documents_preserves_headers(mocker):
    """Headers are preserved in subchunks after markdown-aware splitting"""
    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = 100
    settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP = 10
    settings.LITELLM_TOKEN_ENCODING_NAME = None

    # Clear the cached text splitter so settings take effect
    _get_text_splitter.cache_clear()

    text = "## Section A\n\nContent under A\n\n## Section B\n\nContent under B"
    metadata = {"key": "test_key", "resource_readable_id": "r1"}

    docs = _chunk_markdown_documents(text, metadata)

    assert len(docs) >= 2
    # Each chunk should carry the original metadata
    for doc in docs:
        assert doc.metadata["key"] == "test_key"
        assert doc.metadata["resource_readable_id"] == "r1"
    # Header metadata from MarkdownHeaderTextSplitter is preserved
    contents = [d.page_content for d in docs]
    assert any("Section A" in c for c in contents)
    assert any("Section B" in c for c in contents)


def test_chunk_markdown_documents_long_section_preserves_header(mocker):
    """When a section is split into multiple chunks, header text is prepended"""
    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = 50
    settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP = 5
    settings.LITELLM_TOKEN_ENCODING_NAME = None
    _get_text_splitter.cache_clear()

    long_content = " ".join(["word"] * 100)
    text = f"## My Section\n\n{long_content}"
    metadata = {"key": "k1"}

    docs = _chunk_markdown_documents(text, metadata)

    # Should produce multiple chunks
    assert len(docs) > 1
    # Every chunk should have "My Section" in its page_content,
    # either from the original heading or prepended from metadata
    for doc in docs:
        assert "My Section" in doc.page_content


def test_chunk_markdown_documents_header_text_in_body(mocker):
    """Header is prepended even when its text appears as a substring in the body."""
    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = 50
    settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP = 5
    settings.LITELLM_TOKEN_ENCODING_NAME = None
    _get_text_splitter.cache_clear()

    # The body naturally contains the heading text "Required Courses"
    long_body = " ".join(["There are 6 Required Courses for this program."] * 20)
    text = f"## Required Courses\n\n{long_body}"
    metadata = {"key": "k1"}

    docs = _chunk_markdown_documents(text, metadata)

    assert len(docs) > 1
    # Every chunk should have "Required Courses" prepended or as the heading,
    # even though the same text appears in the body content
    for doc in docs:
        assert "Required Courses" in doc.page_content


def test_chunk_markdown_documents_no_redundant_header(mocker):
    """First chunk with intact markdown header should not get a duplicate prepended."""
    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = 50
    settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP = 5
    settings.LITELLM_TOKEN_ENCODING_NAME = None
    _get_text_splitter.cache_clear()

    long_content = " ".join(["word"] * 100)
    text = f"## My Section\n\n{long_content}"
    metadata = {"key": "k1"}

    docs = _chunk_markdown_documents(text, metadata)

    assert len(docs) > 1
    # The first chunk already starts with the markdown header,
    # so "My Section" should NOT be redundantly prepended as plain text
    first = docs[0].page_content
    assert first.startswith("## My Section")
    assert not first.startswith("My Section\n\n## My Section")


def test_chunk_markdown_documents_without_headers(mocker):
    """Markdown content without headers still yields non-empty chunks."""
    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = 80
    settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP = 10
    settings.LITELLM_TOKEN_ENCODING_NAME = None
    _get_text_splitter.cache_clear()

    text = "This is markdown text without any ATX headings. " * 10
    metadata = {"key": "no_header_doc", "resource_readable_id": "r-no-header"}

    docs = _chunk_markdown_documents(text, metadata)

    assert len(docs) >= 1
    assert any(doc.page_content.strip() for doc in docs)
    for doc in docs:
        assert doc.metadata["key"] == "no_header_doc"
        assert doc.metadata["resource_readable_id"] == "r-no-header"


def test_generate_content_points_uses_markdown_chunking_for_marketing_pages(mocker):
    """marketing_page files use _chunk_markdown_documents instead of _chunk_documents"""

    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = 500
    settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP = 50

    mock_md_chunk = mocker.patch(
        "vector_search.utils._chunk_markdown_documents",
        return_value=[Document(page_content="chunk1", metadata={"key": "k1"})],
    )
    mock_chunk = mocker.patch("vector_search.utils._chunk_documents")
    mocker.patch("vector_search.utils.remove_points_matching_params")

    mock_dense = mocker.MagicMock()
    mock_dense.embed_documents.side_effect = lambda texts: [[0.1] for _ in texts]
    mock_dense.model_short_name.return_value = "dense"
    mock_sparse = mocker.MagicMock()
    mock_sparse.embed_documents.side_effect = lambda texts: [[0.2] for _ in texts]
    mock_sparse.model_short_name.return_value = "sparse"
    mocker.patch("vector_search.utils.dense_encoder", return_value=mock_dense)
    mocker.patch("vector_search.utils.sparse_encoder", return_value=mock_sparse)

    doc = {
        "content": "## Heading\n\nSome content",
        "file_type": "marketing_page",
        "file_extension": ".md",
        "platform": {"code": "x"},
        "resource_readable_id": "r1",
        "run_readable_id": "run1",
        "key": "k1",
    }

    list(_generate_content_file_points([doc], {}))
    mock_md_chunk.assert_called_once()
    mock_chunk.assert_not_called()


def test_generate_content_points_uses_standard_chunking_for_non_markdown(mocker):
    """Non-markdown files use _chunk_documents"""

    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = 500
    settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP = 50

    mock_md_chunk = mocker.patch("vector_search.utils._chunk_markdown_documents")
    mock_chunk = mocker.patch(
        "vector_search.utils._chunk_documents",
        return_value=[Document(page_content="chunk1", metadata={"key": "k1"})],
    )
    mocker.patch("vector_search.utils.remove_points_matching_params")

    mock_dense = mocker.MagicMock()
    mock_dense.embed_documents.side_effect = lambda texts: [[0.1] for _ in texts]
    mock_dense.model_short_name.return_value = "dense"
    mock_sparse = mocker.MagicMock()
    mock_sparse.embed_documents.side_effect = lambda texts: [[0.2] for _ in texts]
    mock_sparse.model_short_name.return_value = "sparse"
    mocker.patch("vector_search.utils.dense_encoder", return_value=mock_dense)
    mocker.patch("vector_search.utils.sparse_encoder", return_value=mock_sparse)

    doc = {
        "content": "Some plain text content",
        "file_type": "page",
        "file_extension": ".html",
        "platform": {"code": "x"},
        "resource_readable_id": "r1",
        "run_readable_id": "run1",
        "key": "k1",
    }

    list(_generate_content_file_points([doc], {}))
    mock_chunk.assert_called_once()
    mock_md_chunk.assert_not_called()


def test_generate_content_points_leaves_headroom_under_token_limit(mocker):
    """
    Embedding request batches must leave headroom under OpenAI's 300k
    tokens-per-request limit, since markdown header prefixes are prepended
    after the chunk-size split and inflate chunks past the nominal size
    """
    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = 500
    settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP = 50

    # 600 chunks * 500 tokens == exactly 300k if packed with no headroom
    num_chunks = 600
    mocker.patch(
        "vector_search.utils._chunk_documents",
        return_value=[
            Document(page_content=f"chunk{i}", metadata={"key": "k1"})
            for i in range(num_chunks)
        ],
    )
    mocker.patch("vector_search.utils.remove_points_matching_params")

    mock_dense = mocker.MagicMock()
    mock_dense.embed_documents.side_effect = lambda texts: [[0.1] for _ in texts]
    mock_dense.model_short_name.return_value = "dense"
    mock_sparse = mocker.MagicMock()
    mock_sparse.embed_documents.side_effect = lambda texts: [[0.2] for _ in texts]
    mock_sparse.model_short_name.return_value = "sparse"
    mocker.patch("vector_search.utils.dense_encoder", return_value=mock_dense)
    mocker.patch("vector_search.utils.sparse_encoder", return_value=mock_sparse)

    doc = {
        "content": "Some plain text content",
        "file_type": "page",
        "file_extension": ".html",
        "platform": {"code": "x"},
        "resource_readable_id": "r1",
        "run_readable_id": "run1",
        "key": "k1",
    }

    points = list(_generate_content_file_points([doc], {}))

    batch_sizes = [
        len(call.args[0]) for call in mock_dense.embed_documents.call_args_list
    ]
    assert sum(batch_sizes) == num_chunks
    assert len(points) == num_chunks
    # nominal tokens per request must stay at least ~5% under the 300k limit
    assert max(batch_sizes) * 500 <= 285000


def test_generate_content_points_request_chunk_size_never_zero(mocker):
    """
    A misconfigured (huge) chunk-size override must not make request_chunk_size 0,
    which would raise ValueError in the range() batching loop
    """
    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = 500000
    settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP = 50

    mocker.patch(
        "vector_search.utils._chunk_documents",
        return_value=[
            Document(page_content=f"chunk{i}", metadata={"key": "k1"}) for i in range(3)
        ],
    )
    mocker.patch("vector_search.utils.remove_points_matching_params")

    mock_dense = mocker.MagicMock()
    mock_dense.embed_documents.side_effect = lambda texts: [[0.1] for _ in texts]
    mock_dense.model_short_name.return_value = "dense"
    mock_sparse = mocker.MagicMock()
    mock_sparse.embed_documents.side_effect = lambda texts: [[0.2] for _ in texts]
    mock_sparse.model_short_name.return_value = "sparse"
    mocker.patch("vector_search.utils.dense_encoder", return_value=mock_dense)
    mocker.patch("vector_search.utils.sparse_encoder", return_value=mock_sparse)

    doc = {
        "content": "Some plain text content",
        "file_type": "page",
        "file_extension": ".html",
        "platform": {"code": "x"},
        "resource_readable_id": "r1",
        "run_readable_id": "run1",
        "key": "k1",
    }

    points = list(_generate_content_file_points([doc], {}))
    assert len(points) == 3


def test_course_metadata_indexed_with_learning_resources(mocker):
    # test the we embed a metadata document when embedding learning resources
    resources = LearningResourceFactory.create_batch(5)

    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")
    mock_embed_course_metadata_as_contentfile = mocker.patch(
        "vector_search.utils._embed_course_metadata_as_contentfile"
    )
    mocker.patch(
        "vector_search.utils.qdrant_client",
        return_value=mock_qdrant,
    )

    mocker.patch(
        "vector_search.utils.filter_existing_qdrant_points",
        return_value=[r.readable_id for r in resources],
    )
    embed_learning_resources(
        [resource.id for resource in resources], "course", overwrite=True
    )
    mock_embed_course_metadata_as_contentfile.assert_called()


def test_course_metadata_document_contents(mocker):
    # test the contents of the metadata document
    resource = LearningResourceFactory.create(resource_type="course")

    run = LearningResourceRunFactory.create(
        learning_resource=resource,
        published=True,
        prices=[Decimal("1.00"), Decimal("50.00")],
        resource_prices=LearningResourcePriceFactory.create_batch(
            2, amount=Decimal("1.00")
        ),
        location="Portland, OR",
        duration="7 - 9 weeks",
        min_weeks=7,
        max_weeks=9,
        languages=["en", "es"],
        time_commitment="8 - 9 hours per week",
        min_weekly_hours=8,
        max_weekly_hours=19,
    )
    resource.prices = [Decimal("1.00"), Decimal("3.00")]
    resource.resource_prices.set(
        LearningResourcePriceFactory.create_batch(2, amount=1.00)
    )
    resource.save()

    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")

    mocker.patch(
        "vector_search.utils.qdrant_client",
        return_value=mock_qdrant,
    )

    serialized_resource = next(serialize_bulk_learning_resources([resource.id]))

    _embed_course_metadata_as_contentfile([serialized_resource])
    point = next(mock_qdrant.upload_points.mock_calls[0].kwargs["points"])
    course_metadata_content = point.payload["chunk_content"]
    assert course_metadata_content.startswith("# Information about this course:")
    assert resource.title in course_metadata_content
    assert resource.description in course_metadata_content
    assert resource.full_description in course_metadata_content

    for topic in resource.topics.all():
        assert topic.name in course_metadata_content
    for run in serialized_resource["runs"]:
        for level in run["level"]:
            assert level["name"] in course_metadata_content


def _content_vector_collection(mocker, *, dense=True, sparse=True, size=None):
    """Params of a resources collection with the content vectors asked for"""
    size = size or vs_utils.resource_content_vector_dim()
    dense_name = vs_utils.resource_content_vector_name()
    sparse_name = vs_utils.resource_content_sparse_vector_name()
    return mocker.Mock(
        vectors={dense_name: mocker.Mock(size=size)} if dense else {},
        sparse_vectors={sparse_name: mocker.Mock()} if sparse else {},
    )


def _mock_resource_point(mocker, payload, **vectors):
    """Point the resources collection retrieve at a single stored payload."""
    mock_qdrant = mocker.MagicMock()
    mock_qdrant.get_collection.return_value.config.params = _content_vector_collection(
        mocker, **vectors
    )
    mock_point = mocker.MagicMock()
    mock_point.payload = payload
    mock_qdrant.retrieve.return_value = [] if payload is None else [mock_point]
    mocker.patch("vector_search.utils.qdrant_client", return_value=mock_qdrant)
    return mock_qdrant


def test_should_generate_for_changed_resource(mocker):
    """Should generate embeddings when the embedding context has changed"""
    resource = LearningResourceFactory.create()
    doc = next(iter(serialize_bulk_learning_resources([resource.id])))
    _mock_resource_point(
        mocker,
        {
            RESOURCE_EMBEDDING_CHECKSUM_FIELD: resource_embedding_checksum(
                "the context that was actually embedded"
            )
        },
    )

    assert should_generate_resource_embeddings(doc, "a different context") is True


def test_should_not_generate_for_matching_checksum(mocker):
    """A point whose stored checksum matches what we would embed is left alone"""
    resource = LearningResourceFactory.create()
    doc = next(iter(serialize_bulk_learning_resources([resource.id])))
    context = vs_utils._learning_resource_embedding_context(doc)  # noqa: SLF001
    _mock_resource_point(
        mocker,
        {RESOURCE_EMBEDDING_CHECKSUM_FIELD: resource_embedding_checksum(context)},
    )

    assert should_generate_resource_embeddings(doc, context) is False


def test_should_generate_for_resource_without_stored_checksum(mocker):
    """
    Points embedded before the checksum existed have no stored value, so they
    are re-embedded once. This is what pulls the existing catalog onto the
    metadata-document context instead of leaving it on its old vectors.
    """
    resource = LearningResourceFactory.create()
    doc = next(iter(serialize_bulk_learning_resources([resource.id])))
    context = vs_utils._learning_resource_embedding_context(doc)  # noqa: SLF001
    _mock_resource_point(mocker, {"title": doc["title"]})

    assert should_generate_resource_embeddings(doc, context) is True


def test_should_generate_for_missing_resource_point(mocker):
    """A resource with no point at all is always embedded"""
    resource = LearningResourceFactory.create()
    doc = next(iter(serialize_bulk_learning_resources([resource.id])))
    _mock_resource_point(mocker, None)

    assert should_generate_resource_embeddings(doc, "any context") is True


def test_resource_embedding_checksum_tracks_the_version(mocker):
    """
    Bumping RESOURCE_EMBEDDING_VERSION changes the checksum of unchanged text,
    so a format change that renders the same data differently still invalidates
    every stored point.
    """
    before = resource_embedding_checksum("unchanged context")
    mocker.patch(
        "vector_search.utils.RESOURCE_EMBEDDING_VERSION",
        vs_utils.RESOURCE_EMBEDDING_VERSION + 1,
    )

    assert resource_embedding_checksum("unchanged context") != before


def test_resource_embedding_checksum_tracks_content_text():
    """Any change to the content text changes the checksum"""
    metadata_only = resource_embedding_checksum("context")
    with_text = resource_embedding_checksum("context", "chunk a ... z")

    assert with_text != metadata_only
    assert resource_embedding_checksum("context", "") == metadata_only
    assert with_text != resource_embedding_checksum("context", "chunk a .. z")
    assert with_text == resource_embedding_checksum("context", "chunk a ... z")


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("QDRANT_RESOURCE_CONTENT_VECTOR_DIM", 4),
        ("QDRANT_RESOURCE_CONTENT_MAX_CHUNKS", 3),
        ("CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE", 77),
        ("CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP", 5),
        ("LITELLM_TOKEN_ENCODING_NAME", "o200k_base"),
        ("QDRANT_RESOURCE_CONTENT_SPARSE_MAX_TERMS", 10),
    ],
)
def test_resource_embedding_checksum_tracks_content_vector_settings(
    settings, setting, value
):
    """
    The checksum covers the text, not the chunks, so the settings that turn
    the text into content vectors must re-embed when they change
    """
    with_content = resource_embedding_checksum("context", "content text")
    metadata_only = resource_embedding_checksum("context")
    setattr(settings, setting, value)

    assert resource_embedding_checksum("context", "content text") != with_content
    # Without content text there is nothing for them to change
    assert resource_embedding_checksum("context") == metadata_only


def test_process_resource_embeddings_skips_chunking_unchanged(mocker):
    """The embed gate checksums the content text without chunking it"""
    resource = LearningResourceFactory.create()
    ContentFileFactory.create(
        direct_learning_resource=resource, content="chunk text", published=True
    )
    doc = next(iter(serialize_bulk_learning_resources([resource.id])))
    mocker.patch(
        "vector_search.utils.should_generate_resource_embeddings",
        return_value=False,
    )
    mocker.patch("vector_search.utils.update_learning_resource_payload")
    chunker = mocker.patch("vector_search.utils._resource_content_chunks")

    assert vs_utils._process_resource_embeddings([doc]) is None  # noqa: SLF001
    chunker.assert_not_called()


@pytest.fixture
def serialized_course():
    """Serialize a course the way the embedding pipeline sees it."""
    resource = LearningResourceFactory.create(resource_type=COURSE_TYPE, published=True)
    LearningResourceRunFactory.create(learning_resource=resource, published=True)
    return next(iter(serialize_bulk_learning_resources([resource.id])))


def test_embedding_context_is_the_course_metadata_document(serialized_course):
    """
    The course metadata document -- the markdown rendering of the resource
    drawer -- is the embedding context, so instructors, topics and dates are
    all searchable.
    """
    context = vs_utils._learning_resource_embedding_context(serialized_course)  # noqa: SLF001

    assert context.startswith("# Information about this course:")
    assert serialized_course["title"] in context
    assert serialized_course["description"] in context
    assert serialized_course["full_description"] in context
    assert "**Instructors**" in context
    for run in serialized_course["runs"]:
        for instructor in run["instructors"]:
            assert instructor["full_name"] in context
    for topic in serialized_course["topics"]:
        assert topic["name"] in context


def test_embedding_context_leaves_out_offering_sections(serialized_course):
    """Price and link sections are left out; platform and certificate stay"""
    serialized_course["free"] = True
    serialized_course["certification_type"] = {
        "code": "completion",
        "name": "Certificate of Completion",
    }
    metadata_document = LearningResourceMetadataDisplaySerializer(
        serialized_course,
        context=vs_utils._metadata_serializer_context(),  # noqa: SLF001
    ).render_markdown()

    context = vs_utils._learning_resource_embedding_context(serialized_course)  # noqa: SLF001

    # The drawer's document keeps them
    assert "**Website**" in metadata_document
    assert "**Free**" in metadata_document
    for heading in (
        "**Website**",
        "**Free**",
        "**Price**",
    ):
        assert heading not in context
    # Both are OpenSearch query fields too
    assert serialized_course["platform"]["name"] in context
    serialized_course["free"] = False
    context = vs_utils._learning_resource_embedding_context(serialized_course)  # noqa: SLF001
    assert "Certificate of Completion" in context
    assert serialized_course["title"] in context


def test_embedding_context_converts_html_and_drops_empty_sections(serialized_course):
    """HTML becomes markdown and empty sections are dropped"""
    serialized_course["description"] = (
        "<p>Intro to circuits.</p><ul><li>Python</li><li>Robots</li></ul>"
    )
    serialized_course["topics"] = []

    context = vs_utils._learning_resource_embedding_context(serialized_course)  # noqa: SLF001

    assert "<p>" not in context
    assert "<li>" not in context
    assert "Intro to circuits." in context
    assert "* Python" in context
    assert "**Topics**" not in context


def test_embedding_context_is_none_when_the_document_cannot_render(
    mocker, serialized_course
):
    """
    A document the display serializer chokes on yields no context at all,
    rather than a degraded one.
    """
    mocker.patch.object(
        LearningResourceMetadataDisplaySerializer,
        "render_markdown",
        side_effect=KeyError("delivery"),
    )

    assert vs_utils._learning_resource_embedding_context(serialized_course) is None  # noqa: SLF001


def test_unrenderable_resource_is_skipped_not_embedded(mocker, serialized_course):
    """
    A render failure leaves the existing point completely alone -- no embedding
    from a degraded context, and no payload refresh either, since that would
    overwrite the checksum of the vector the point still holds. The next run
    retries and repairs it.
    """
    mocker.patch.object(
        LearningResourceMetadataDisplaySerializer,
        "render_markdown",
        side_effect=KeyError("delivery"),
    )
    mock_qdrant = _mock_resource_point(mocker, None)

    assert vs_utils._process_resource_embeddings([serialized_course]) is None  # noqa: SLF001
    mock_qdrant.overwrite_payload.assert_not_called()


def test_unchanged_resource_is_not_re_embedded_on_the_next_run(mocker):
    """
    The checksum the first run stores comes back through Qdrant as JSON -- the
    serialized doc carries real datetimes and Decimals, the stored payload
    carries strings -- and still matches, so the second run refreshes the
    payload instead of re-embedding. Comparing rendered documents instead would
    re-embed the whole catalog every run.
    """
    resource = LearningResourceFactory.create(resource_type=COURSE_TYPE, published=True)
    LearningResourceRunFactory.create(learning_resource=resource, published=True)
    mock_qdrant = _mock_resource_point(mocker, None)

    points = list(
        vs_utils._process_resource_embeddings(  # noqa: SLF001
            serialize_bulk_learning_resources([resource.id])
        )
    )
    assert len(points) == 1
    stored_payload = json.loads(json.dumps(points[0].payload, default=str))
    assert stored_payload[RESOURCE_EMBEDDING_CHECKSUM_FIELD]

    stored_point = mocker.MagicMock()
    stored_point.payload = stored_payload
    mock_qdrant.retrieve.return_value = [stored_point]

    assert (
        vs_utils._process_resource_embeddings(  # noqa: SLF001
            serialize_bulk_learning_resources([resource.id])
        )
        is None
    )
    # ...and the refresh writes the checksum back, rather than blanking the key
    # and re-embedding on every subsequent run.
    refreshed = mock_qdrant.overwrite_payload.call_args.kwargs["payload"]
    assert (
        refreshed[RESOURCE_EMBEDDING_CHECKSUM_FIELD]
        == stored_payload[RESOURCE_EMBEDDING_CHECKSUM_FIELD]
    )


def test_embedding_context_leaves_out_content_files(serialized_course):
    """Content file text goes to the content chunks, not the context"""
    serialized_course["content_files"] = [
        {"content": "The first content file text"},
        {"content": None},
        {"content": "The second content file text"},
    ]

    context = vs_utils._learning_resource_embedding_context(serialized_course)  # noqa: SLF001

    assert "content file text" not in context
    assert "## Content" not in context
    assert vs_utils._resource_content_chunks(serialized_course) == [  # noqa: SLF001
        "The first content file text\n\nThe second content file text"
    ]


def test_serialized_content_files_become_content_chunks():
    """Content from a real serialized document resource ends up in its chunks"""
    resource = LearningResourceFactory.create(resource_type="document", published=True)
    ContentFileFactory.create(
        direct_learning_resource=resource, content="sentinel text", published=True
    )
    serialized = next(iter(serialize_bulk_learning_resources([resource.id])))

    assert "sentinel text" not in vs_utils._learning_resource_embedding_context(  # noqa: SLF001
        serialized
    )
    assert vs_utils._resource_content_chunks(serialized) == ["sentinel text"]  # noqa: SLF001


def test_resource_content_chunks_are_capped_evenly(mocker, settings):
    """Past the cap, chunks are sampled evenly across the text"""
    settings.QDRANT_RESOURCE_CONTENT_MAX_CHUNKS = 4
    mocker.patch(
        "vector_search.utils._chunk_documents",
        return_value=[mocker.Mock(page_content=f"c{i}") for i in range(10)],
    )

    chunks = vs_utils._resource_content_chunks({"content_files": [{"content": "x"}]})  # noqa: SLF001

    assert chunks == ["c0", "c2", "c5", "c7"]


@pytest.mark.parametrize(
    ("max_chunks", "content_files"),
    [
        (0, [{"content": "some content"}]),
        (64, []),
        (64, [{"content": None}, {"content": ""}]),
    ],
)
def test_resource_content_chunks_empty(settings, max_chunks, content_files):
    """No content, or content vectors turned off, means no chunks"""
    settings.QDRANT_RESOURCE_CONTENT_MAX_CHUNKS = max_chunks

    assert vs_utils._resource_content_chunks({"content_files": content_files}) == []  # noqa: SLF001


def test_content_vector_shortens_and_normalizes(settings):
    """Content vectors are truncated to the configured size and renormalized"""
    settings.QDRANT_RESOURCE_CONTENT_VECTOR_DIM = 0
    assert vs_utils.content_vector(np.ones((10, 1))) == [1.0] * 10

    # More dimensions than the encoder has keeps its full size
    settings.QDRANT_RESOURCE_CONTENT_VECTOR_DIM = 512
    assert vs_utils.resource_content_vector_dim() == 10
    assert vs_utils.content_vector(np.ones((10, 1))) == [1.0] * 10

    settings.QDRANT_RESOURCE_CONTENT_VECTOR_DIM = 2
    assert vs_utils.content_vector([3, 4, 5, 6, 7, 8, 9, 10, 11, 12]) == pytest.approx(
        [0.6, 0.8]
    )


def test_embed_content_chunks_maps_vectors_back_to_resources(mocker, settings):
    """Chunks are embedded together and split back out, one multivector each"""
    settings.QDRANT_RESOURCE_CONTENT_VECTOR_DIM = 0
    encoder = mocker.MagicMock(requires_cloud_inferencing=False)
    encoder.embed_documents.side_effect = lambda texts: [[len(t)] for t in texts]
    mocker.patch("vector_search.utils.dense_encoder", return_value=encoder)

    multivectors = vs_utils._embed_content_chunks([["a", "bb"], [], ["ccc"]])  # noqa: SLF001

    assert multivectors == [[[1.0], [2.0]], None, [[3.0]]]

    # No chunks at all means no embedding call
    encoder.embed_documents.reset_mock()
    assert vs_utils._embed_content_chunks([[], []]) == [None, None]  # noqa: SLF001
    encoder.embed_documents.assert_not_called()


def test_embed_content_chunks_skips_cloud_inference(mocker):
    """Cloud-inference encoders return documents, not vectors to shorten"""
    encoder = mocker.MagicMock(requires_cloud_inferencing=True)
    mocker.patch("vector_search.utils.dense_encoder", return_value=encoder)

    assert vs_utils._embed_content_chunks([["a"], ["b"]]) == [None, None]  # noqa: SLF001
    encoder.embed_documents.assert_not_called()


def test_content_vector_does_not_ask_the_encoder(mocker, settings):
    """Search shortens the query vector without an encoder size lookup"""
    settings.QDRANT_RESOURCE_CONTENT_VECTOR_DIM = 2
    encoder = mocker.patch("vector_search.utils.dense_encoder").return_value

    assert vs_utils.content_vector([3, 4, 5]) == pytest.approx([0.6, 0.8])
    encoder.dim.assert_not_called()


def test_resource_content_vector_dim_asks_the_encoder_once(mocker, settings):
    """The encoder's size is looked up once (LiteLLM's is an embedding call)"""
    settings.QDRANT_RESOURCE_CONTENT_VECTOR_DIM = 0
    encoder = mocker.patch("vector_search.utils.dense_encoder").return_value
    encoder.dim.return_value = 8

    assert vs_utils.resource_content_vector_dim() == 8
    assert vs_utils.resource_content_vector_dim() == 8
    encoder.dim.assert_called_once()


def test_cap_sparse_terms():
    """Only the highest-weight terms are kept, in index order"""
    vector = models.SparseVector(indices=[1, 5, 9, 12], values=[0.1, -0.9, 0.5, 0.2])

    capped = vs_utils._cap_sparse_terms(vector, 2)  # noqa: SLF001

    assert capped.indices == [5, 9]
    assert capped.values == [-0.9, 0.5]
    assert vs_utils._cap_sparse_terms(vector, 0) is vector  # noqa: SLF001
    assert vs_utils._cap_sparse_terms(vector, 4) is vector  # noqa: SLF001


def test_embed_content_sparse_caps_terms(settings):
    """Long content keeps at most QDRANT_RESOURCE_CONTENT_SPARSE_MAX_TERMS terms"""
    settings.QDRANT_RESOURCE_CONTENT_SPARSE_MAX_TERMS = 3
    text = "alpha bravo charlie delta echo foxtrot golf hotel"

    (vector, missing) = vs_utils._embed_content_sparse([text, ""])  # noqa: SLF001

    assert len(vector.indices) == 3
    assert missing is None


def test_points_generator_adds_content_vectors():
    """Only points with content carry the content vectors"""
    content_name = vs_utils.resource_content_vector_name()
    content_sparse_name = vs_utils.resource_content_sparse_vector_name()
    content_sparse = {"indices": [7], "values": [2.0]}

    with_content, without_content = vs_utils.points_generator(
        ["id-1", "id-2"],
        [{"id": 1}, {"id": 2}],
        dense_encoded_docs=[[0.1, 0.2], [0.3, 0.4]],
        sparse_encoded_docs=[{"indices": [1], "values": [1.0]}] * 2,
        content_encoded_docs=[[[0.5, 0.6], [0.7, 0.8]], None],
        content_sparse_encoded_docs=[content_sparse, None],
    )

    assert with_content.vector[content_name] == [[0.5, 0.6], [0.7, 0.8]]
    assert with_content.vector[content_sparse_name] == models.SparseVector(
        **content_sparse
    )
    assert content_name not in without_content.vector
    assert content_sparse_name not in without_content.vector


def test_process_resource_embeddings_embeds_content_chunks(mocker):
    """Content files produce both content vectors and are checksummed"""
    _mock_resource_point(mocker, None)
    resource = LearningResourceFactory.create(resource_type="document", published=True)
    ContentFileFactory.create(
        direct_learning_resource=resource, content="chunk text", published=True
    )
    serialized = next(iter(serialize_bulk_learning_resources([resource.id])))
    context = vs_utils._learning_resource_embedding_context(serialized)  # noqa: SLF001

    (point,) = vs_utils._process_resource_embeddings([serialized])  # noqa: SLF001

    content_multivector = point.vector[vs_utils.resource_content_vector_name()]
    assert len(content_multivector) == 1
    assert (
        point.vector[vs_utils.resource_content_sparse_vector_name()]
        == (vs_utils.sparse_encoder().embed_documents(["chunk text"])[0])
    )
    assert point.payload[RESOURCE_EMBEDDING_CHECKSUM_FIELD] == (
        resource_embedding_checksum(context, "chunk text")
    )


@pytest.mark.parametrize(
    ("vectors", "has_dense", "has_sparse"),
    [
        ({"size": 99999}, False, True),
        ({"dense": False}, False, True),
        ({"sparse": False}, True, False),
    ],
)
def test_process_resource_embeddings_skips_unusable_content_vectors(
    mocker, vectors, has_dense, has_sparse
):
    """
    A content vector that is missing or another size is left off the point,
    which would otherwise be rejected, and added once the collection can take it
    """
    _mock_resource_point(mocker, None, **vectors)
    resource = LearningResourceFactory.create(resource_type="document", published=True)
    ContentFileFactory.create(
        direct_learning_resource=resource, content="chunk text", published=True
    )
    serialized = next(iter(serialize_bulk_learning_resources([resource.id])))

    (point,) = vs_utils._process_resource_embeddings([serialized])  # noqa: SLF001

    assert (vs_utils.resource_content_vector_name() in point.vector) is has_dense
    assert (
        vs_utils.resource_content_sparse_vector_name() in point.vector
    ) is has_sparse

    stored_payload = json.loads(json.dumps(point.payload, default=str))
    # Unchanged while the collection is, re-embedded once it has both
    _mock_resource_point(mocker, stored_payload, **vectors)
    assert vs_utils._process_resource_embeddings([serialized]) is None  # noqa: SLF001
    _mock_resource_point(mocker, stored_payload)
    (point,) = vs_utils._process_resource_embeddings([serialized])  # noqa: SLF001
    assert vs_utils.resource_content_vector_name() in point.vector
    assert vs_utils.resource_content_sparse_vector_name() in point.vector


def test_process_resource_embeddings_without_content(mocker):
    """A resource without content files gets neither content vector"""
    _mock_resource_point(mocker, None)
    resource = LearningResourceFactory.create(resource_type="document", published=True)
    serialized = next(iter(serialize_bulk_learning_resources([resource.id])))

    (point,) = vs_utils._process_resource_embeddings([serialized])  # noqa: SLF001

    assert vs_utils.resource_content_vector_name() not in point.vector
    assert vs_utils.resource_content_sparse_vector_name() not in point.vector


def test_embed_content_sparse_encodes_only_resources_with_content(mocker):
    """Each content text is sparse-encoded whole; empty ones get None"""
    encoder = mocker.patch("vector_search.utils.sparse_encoder").return_value
    encoder.embed_documents.side_effect = lambda texts: [
        {"indices": [len(text)], "values": [1.0]} for text in texts
    ]

    assert vs_utils._embed_content_sparse(["abc", "", "de"]) == [  # noqa: SLF001
        {"indices": [3], "values": [1.0]},
        None,
        {"indices": [2], "values": [1.0]},
    ]
    encoder.embed_documents.assert_called_once_with(["abc", "de"])

    # No content at all means no encoding call
    encoder.embed_documents.reset_mock()
    assert vs_utils._embed_content_sparse(["", ""]) == [None, None]  # noqa: SLF001
    encoder.embed_documents.assert_not_called()


def _collection_client(mocker, **params):
    """Return a client whose collection has the given vectors/sparse_vectors"""
    client = mocker.MagicMock()
    client.get_collection.return_value.config.params = mocker.Mock(**params)
    return client


def test_ensure_resource_content_sparse_vector_creates_it(mocker):
    """A missing content sparse vector is added with IDF and an on-disk index"""
    client = _collection_client(mocker, sparse_vectors={"sparse": mocker.Mock()})

    vs_utils.ensure_resource_content_sparse_vector(client)

    vector_name = vs_utils.resource_content_sparse_vector_name()
    create_kwargs = client.create_vector_name.call_args.kwargs
    assert create_kwargs["vector_name"] == vector_name
    assert create_kwargs["vector_name_config"].sparse.modifier == (models.Modifier.IDF)
    params = client.update_collection.call_args.kwargs["sparse_vectors_config"][
        vector_name
    ]
    assert params.index.on_disk is True
    assert params.modifier == models.Modifier.IDF


def test_ensure_resource_content_sparse_vector_keeps_existing(mocker):
    """An existing content sparse vector with an on-disk index is left alone"""
    client = _collection_client(
        mocker,
        sparse_vectors={
            vs_utils.resource_content_sparse_vector_name(): models.SparseVectorParams(
                index=models.SparseIndexParams(on_disk=True),
                modifier=models.Modifier.IDF,
            )
        },
    )

    vs_utils.ensure_resource_content_sparse_vector(client)

    client.create_vector_name.assert_not_called()
    client.update_collection.assert_not_called()


def test_ensure_resource_content_sparse_vector_moves_index_to_disk(mocker):
    """An existing content sparse vector with an in-memory index is moved to disk"""
    vector_name = vs_utils.resource_content_sparse_vector_name()
    client = _collection_client(
        mocker, sparse_vectors={vector_name: models.SparseVectorParams()}
    )

    vs_utils.ensure_resource_content_sparse_vector(client)

    client.create_vector_name.assert_not_called()
    params = client.update_collection.call_args.kwargs["sparse_vectors_config"][
        vector_name
    ]
    assert params.index.on_disk is True


def test_ensure_resource_content_vector_creates_it(mocker):
    """A missing content multivector is added unindexed and on disk"""
    client = _collection_client(mocker, vectors={"dense": mocker.Mock(size=10)})

    vs_utils.ensure_resource_content_vector(client)

    create_kwargs = client.create_vector_name.call_args.kwargs
    vector_name = vs_utils.resource_content_vector_name()
    assert create_kwargs["vector_name"] == vector_name
    config = create_kwargs["vector_name_config"].dense
    assert config.size == vs_utils.resource_content_vector_dim()
    assert config.multivector_config.comparator == models.MultiVectorComparator.MAX_SIM
    assert config.datatype == models.VectorStorageDatatype.TURBO4
    diff = client.update_collection.call_args.kwargs["vectors_config"][vector_name]
    assert diff.hnsw_config.m == 0
    assert diff.on_disk is True
    assert diff.quantization_config.binary.always_ram is False


_ON_DISK_BINARY = models.BinaryQuantization(
    binary=models.BinaryQuantizationConfig(always_ram=False)
)


def _content_vector_params(  # noqa: PLR0913
    mocker,
    *,
    m=0,
    on_disk=True,
    quantization=_ON_DISK_BINARY,
    datatype=models.Datatype.TURBO4,
    size=None,
):
    return mocker.Mock(
        size=size or vs_utils.resource_content_vector_dim(),
        datatype=datatype,
        hnsw_config=models.HnswConfigDiff(m=m),
        on_disk=on_disk,
        quantization_config=quantization,
    )


@pytest.mark.parametrize(
    ("overrides", "warns"),
    [
        ({}, False),
        ({"datatype": models.Datatype.FLOAT16}, True),
        ({"size": 99999}, True),
    ],
)
def test_ensure_resource_content_vector_keeps_existing(mocker, overrides, warns):
    """An existing content vector is left alone, with a warning if it's wrong"""
    mock_log = mocker.patch("vector_search.utils.logger")
    vector_name = vs_utils.resource_content_vector_name()
    client = _collection_client(
        mocker, vectors={vector_name: _content_vector_params(mocker, **overrides)}
    )

    vs_utils.ensure_resource_content_vector(client)

    client.create_vector_name.assert_not_called()
    client.update_collection.assert_not_called()
    warnings = [call.args[0] for call in mock_log.warning.call_args_list]
    assert ["delete_vector_name" in message for message in warnings] == [True] * warns


@pytest.mark.parametrize(
    "drift",
    [
        {"m": 16},
        {"on_disk": False},
        {
            "quantization": models.BinaryQuantization(
                binary=models.BinaryQuantizationConfig(always_ram=True)
            )
        },
        # Inheriting the collection's (in-RAM) quantization
        {"quantization": None},
    ],
)
def test_ensure_resource_content_vector_reapplies_settings(mocker, drift):
    """Drifted content vector settings are re-applied without recreating it"""
    vector_name = vs_utils.resource_content_vector_name()
    client = _collection_client(
        mocker, vectors={vector_name: _content_vector_params(mocker, **drift)}
    )

    vs_utils.ensure_resource_content_vector(client)

    client.create_vector_name.assert_not_called()
    diff = client.update_collection.call_args.kwargs["vectors_config"][vector_name]
    assert diff.hnsw_config.m == 0
    assert diff.on_disk is True
    assert diff.quantization_config.binary.always_ram is False


def test_embedding_context_without_content_files(serialized_course):
    """Resources without content files should just use the metadata document."""
    serialized_course["content_files"] = []

    context = vs_utils._learning_resource_embedding_context(serialized_course)  # noqa: SLF001

    assert "## Content" not in context


def test_embedding_context_truncates_content(mocker, serialized_course):
    """The context should be truncated to the embedding model's limit."""
    encoder = mocker.MagicMock(
        model_name="test-model",
        token_encoding_name="test-encoding",  # noqa: S106
    )
    mocker.patch("vector_search.utils.dense_encoder", return_value=encoder)
    truncate_mock = mocker.patch(
        "vector_search.utils.truncate_to_model_limit",
        side_effect=lambda text, *_args, **_kwargs: text[:10],
    )
    context = vs_utils._learning_resource_embedding_context(serialized_course)  # noqa: SLF001

    assert context == "# Informat"
    untruncated, model = truncate_mock.call_args.args
    assert untruncated.startswith("# Information about this course:")
    assert model == "test-model"
    assert truncate_mock.call_args.kwargs == {"token_encoding_name": "test-encoding"}


def test_embedding_context_includes_course_code(serialized_course):
    """A resource without course numbers falls back to its readable_id."""
    serialized_course["course_numbers"] = None
    serialized_course["course"] = None
    serialized_course["readable_id"] = "18.06"

    context = vs_utils._learning_resource_embedding_context(serialized_course)  # noqa: SLF001

    assert "**Course number:** 18.06" in context


@pytest.mark.parametrize(
    ("course_numbers", "expected"),
    [
        (
            [{"value": "18.06"}, {"value": "18.061"}],
            "**Course numbers:**\n\n- 18.06\n- 18.061",
        ),
        (["18.06", "18.061"], "**Course numbers:**\n\n- 18.06\n- 18.061"),
        ([{"value": "18.06"}], "**Course numbers:** 18.06"),
        (["18.06"], "**Course numbers:** 18.06"),
    ],
)
def test_embedding_context_includes_course_numbers(
    serialized_course, course_numbers, expected
):
    """Multiple course_numbers render as a markdown list, a single one inline."""
    serialized_course["course_numbers"] = course_numbers

    context = vs_utils._learning_resource_embedding_context(serialized_course)  # noqa: SLF001

    assert expected in context


@pytest.mark.parametrize(
    ("description", "full_description"),
    [
        ("A short description", "A full description"),
        (None, "A full description"),
        ("A short description", None),
        (None, None),
    ],
)
def test_embedding_context_omits_missing_descriptions(
    serialized_course, description, full_description
):
    """Missing description fields should be dropped rather than rendered as None."""
    serialized_course["description"] = description
    serialized_course["full_description"] = full_description

    context = vs_utils._learning_resource_embedding_context(serialized_course)  # noqa: SLF001

    for value in (description, full_description):
        if value:
            assert value in context
    assert "None" not in context


def test_should_generate_for_changed_content_file(mocker):
    """Should generate embeddings when content file checksum has changed"""

    content_file = ContentFileFactory.create(content="Test content")
    serialized_files = list(serialize_bulk_content_files([content_file.id]))

    mock_qdrant = mocker.MagicMock()
    mock_point = mocker.MagicMock()
    # return record with different checksum
    mock_point.payload = {"checksum": "different-checksum"}
    mock_qdrant.retrieve.return_value = [mock_point]
    mocker.patch("vector_search.utils.qdrant_client", return_value=mock_qdrant)
    result = should_generate_content_embeddings(serialized_files[0])
    assert result is True


def test_stored_content_payloads_batches_and_maps(mocker, settings):
    """One retrieve per id-chunk; existing points map to their stored payload."""
    settings.QDRANT_POINT_UPLOAD_BATCH_SIZE = 2
    present = mocker.MagicMock(id="p1", payload={"checksum": "abc"})
    no_checksum = mocker.MagicMock(id="p2", payload={})
    mock_qdrant = mocker.MagicMock()
    # p3 does not exist in Qdrant
    mock_qdrant.retrieve.side_effect = [[present, no_checksum], []]
    mocker.patch("vector_search.utils.qdrant_client", return_value=mock_qdrant)

    stored = vs_utils._stored_content_payloads(  # noqa: SLF001
        ["p1", "p2", "p3"], fields=("checksum", "title")
    )

    assert stored == {"p1": {"checksum": "abc"}, "p2": {}}
    assert mock_qdrant.retrieve.call_count == 2  # ceil(3 ids / batch size 2)
    for call in mock_qdrant.retrieve.call_args_list:
        assert call.kwargs["collection_name"] == CONTENT_FILES_COLLECTION_NAME
        assert call.kwargs["with_payload"] == ["checksum", "title"]


@pytest.mark.parametrize(
    ("stored_entry", "expect_regenerate"),
    [
        ("missing", True),  # no point in Qdrant (new file or failed prior embed)
        (None, True),  # point exists but has no stored checksum
        ("stale-checksum", True),  # stored checksum differs
        ("current-checksum", False),  # matches -> payload-only update
    ],
)  # stored_entry is the checksum in the stored payload dict
def test_generate_content_points_checksum_gate(mocker, stored_entry, expect_regenerate):
    """Docs are re-embedded unless their stored Qdrant checksum matches."""
    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = 500
    settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP = 50

    mocker.patch(
        "vector_search.utils._chunk_documents",
        return_value=[Document(page_content="chunk1", metadata={"key": "k1"})],
    )
    mocker.patch("vector_search.utils.remove_points_matching_params")
    update_payload_mock = mocker.patch(
        "vector_search.utils.update_content_file_payload"
    )
    mock_dense = mocker.MagicMock()
    mock_dense.embed_documents.side_effect = lambda texts: [[0.1] for _ in texts]
    mock_dense.model_short_name.return_value = "dense"
    mock_sparse = mocker.MagicMock()
    mock_sparse.embed_documents.side_effect = lambda texts: [[0.2] for _ in texts]
    mock_sparse.model_short_name.return_value = "sparse"
    mocker.patch("vector_search.utils.dense_encoder", return_value=mock_dense)
    mocker.patch("vector_search.utils.sparse_encoder", return_value=mock_sparse)

    doc = {
        "content": "Some plain text content",
        "file_type": "page",
        "file_extension": ".html",
        "platform": {"code": "x"},
        "resource_readable_id": "r1",
        "run_readable_id": "run1",
        "key": "k1",
        "checksum": "current-checksum",
    }
    point_id = vector_point_id(
        vector_point_key(doc, chunk_number=0, document_type="content_file")
    )
    stored = {} if stored_entry == "missing" else {point_id: {"checksum": stored_entry}}

    points = list(_generate_content_file_points([doc], stored))

    if expect_regenerate:
        assert len(points) == 1
        update_payload_mock.assert_not_called()
    else:
        assert points == []
        update_payload_mock.assert_called_once_with(doc)


def test_should_not_generate_for_unchanged_content_file(mocker):
    """Should not generate embeddings when content file hasn't changed"""

    content_file = ContentFileFactory.create(content="Test content")
    serialized_files = list(serialize_bulk_content_files([content_file.id]))

    mock_qdrant = mocker.MagicMock()
    mock_point = mocker.MagicMock()
    # return record with same checksum
    mock_point.payload = {"checksum": serialized_files[0]["checksum"]}
    mock_qdrant.retrieve.return_value = [mock_point]
    mocker.patch("vector_search.utils.qdrant_client", return_value=mock_qdrant)
    result = should_generate_content_embeddings(serialized_files[0])
    assert result is False


def test_update_payload_learning_resource(mocker):
    """Should overwrite the point payload with the full serialized document"""
    resource = LearningResourceFactory.create()
    doc = next(iter(serialize_bulk_learning_resources([resource.id])))
    mock_qdrant = mocker.MagicMock()
    mocker.patch("vector_search.utils.qdrant_client", return_value=mock_qdrant)
    update_learning_resource_payload(doc)
    mock_qdrant.overwrite_payload.assert_called_once()
    call_args = mock_qdrant.overwrite_payload.call_args[1]
    assert call_args["collection_name"] == RESOURCES_COLLECTION_NAME
    assert call_args["points"] == [vector_point_id(vector_point_key(doc))]
    # The whole serialized doc is written. Topics in particular must propagate;
    # the old param-map projection keyed on `topic` (not `topics`) silently
    # dropped them, hiding resources from topic filters (mitodl/hq#11786).
    assert call_args["payload"] == doc
    assert doc["topics"]
    assert call_args["payload"]["topics"] == doc["topics"]


def test_update_payload_content_file(mocker):
    """Should update payload for content files"""
    content_file = ContentFileFactory.create(content="Test content")
    serialized_files = list(serialize_bulk_content_files([content_file.id]))
    mock_qdrant = mocker.MagicMock()
    mocker.patch("vector_search.utils.qdrant_client", return_value=mock_qdrant)

    # Mock retrieve_points_matching_params to return points
    mock_point = mocker.MagicMock()
    mock_point.id = "test-point-id"
    mocker.patch(
        "vector_search.utils.retrieve_points_matching_params", return_value=[mock_point]
    )
    update_content_file_payload(serialized_files[0])
    mock_qdrant.set_payload.assert_called_once()
    call_args = mock_qdrant.set_payload.call_args[1]
    assert call_args["collection_name"] == CONTENT_FILES_COLLECTION_NAME
    assert call_args["points"] == ["test-point-id"]

    # Verify payload contains the mapped values
    for src_key, dest_key in QDRANT_CONTENT_FILE_PARAM_MAP.items():
        if src_key in serialized_files[0]:
            assert dest_key in call_args["payload"]
            assert call_args["payload"][dest_key] == serialized_files[0][src_key]


def test_update_payload_no_points(mocker):
    """Should not update payload when no points are found"""

    content_file = ContentFileFactory.create(content="Test content")
    serialized_files = list(serialize_bulk_content_files([content_file.id]))
    mock_qdrant = mocker.MagicMock()
    mocker.patch("vector_search.utils.qdrant_client", return_value=mock_qdrant)
    mocker.patch("vector_search.utils.retrieve_points_matching_params", return_value=[])
    update_content_file_payload(serialized_files[0])
    # Verify set_payload not called
    mock_qdrant.set_payload.assert_not_called()


def test_generate_content_points_runless_run_readable_id_fallback(mocker):
    """
    Run-less content files (e.g. scraped marketing pages) must get a
    run_readable_id payload equal to the resource readable_id: the content-file
    search API rewrites resource_readable_id filters into run_readable_id
    filters, so points without the field are unreachable. Files with a real
    run keep the run's id.
    """
    settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE = 500
    settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP = 50
    mocker.patch("vector_search.utils.remove_points_matching_params")
    mock_dense = mocker.MagicMock()
    mock_dense.embed_documents.side_effect = lambda texts: [[0.1] for _ in texts]
    mock_dense.model_short_name.return_value = "dense"
    mock_sparse = mocker.MagicMock()
    mock_sparse.embed_documents.side_effect = lambda texts: [[0.2] for _ in texts]
    mock_sparse.model_short_name.return_value = "sparse"
    mocker.patch("vector_search.utils.dense_encoder", return_value=mock_dense)
    mocker.patch("vector_search.utils.sparse_encoder", return_value=mock_sparse)

    runless_doc = {
        "content": "# Marketing page\n\nSome marketing content",
        "file_type": "marketing_page",
        "file_extension": ".md",
        "platform": {"code": "xpro"},
        "resource_readable_id": "program-v1:xPRO+Test",
        "key": "https://xpro.mit.edu/programs/program-v1:xPRO+Test/",
        "checksum": "abc",
    }
    run_doc = {
        "content": "Some plain text content",
        "file_type": "page",
        "file_extension": ".html",
        "platform": {"code": "x"},
        "resource_readable_id": "r1",
        "run_readable_id": "run1",
        "key": "k1",
        "checksum": "def",
    }

    points = list(_generate_content_file_points([runless_doc, run_doc], {}))

    runless_payloads = [
        point.payload for point in points if point.payload["key"] == runless_doc["key"]
    ]
    run_payloads = [point.payload for point in points if point.payload["key"] == "k1"]
    assert runless_payloads
    assert run_payloads
    assert all(
        payload["run_readable_id"] == "program-v1:xPRO+Test"
        for payload in runless_payloads
    )
    assert all(payload["run_readable_id"] == "run1" for payload in run_payloads)


def test_update_payload_content_file_runless_backfills_run_readable_id(mocker):
    """
    Payload refresh for a run-less content file writes the resource readable_id
    into run_readable_id (healing pre-fix points without re-embedding), while
    the point lookup keeps using the raw document so points stored without the
    field are still found.
    """
    resource = LearningResourceFactory.create(is_program=True)
    content_file = ContentFileFactory.create(
        learning_resource=resource, content="Test content"
    )
    serialized = next(iter(serialize_bulk_content_files([content_file.id])))
    assert "run_readable_id" not in serialized

    mock_qdrant = mocker.MagicMock()
    mocker.patch("vector_search.utils.qdrant_client", return_value=mock_qdrant)
    mock_point = mocker.MagicMock()
    mock_point.id = "test-point-id"
    retrieve_mock = mocker.patch(
        "vector_search.utils.retrieve_points_matching_params", return_value=[mock_point]
    )

    update_content_file_payload(serialized)

    assert "run_readable_id" not in retrieve_mock.call_args[0][0]
    payload = mock_qdrant.set_payload.call_args[1]["payload"]
    assert payload["run_readable_id"] == resource.readable_id


def test_content_file_vector_hits_hydrates_runless_files():
    """
    Search hits for run-less content files (e.g. marketing pages) are hydrated
    with the serialized DB record, matched via the resource readable_id their
    payloads carry in run_readable_id.
    """
    resource = LearningResourceFactory.create(is_program=True)
    content_file = ContentFileFactory.create(
        learning_resource=resource,
        content="marketing content",
        file_type="marketing_page",
    )
    run_content_file = ContentFileFactory.create(content="run file content")
    hits = [
        PointStruct(
            id=1,
            payload={
                "run_readable_id": resource.readable_id,
                "key": content_file.key,
                "chunk_content": "marketing content",
            },
            vector=[],
        ),
        PointStruct(
            id=2,
            payload={
                "run_readable_id": run_content_file.run.run_id,
                "key": run_content_file.key,
                "chunk_content": "run file content",
            },
            vector=[],
        ),
    ]

    results = _content_file_vector_hits(hits)

    assert results[0]["id"] == content_file.id
    assert results[0]["resource_readable_id"] == resource.readable_id
    assert "content" not in results[0]
    assert results[1]["id"] == run_content_file.id


@pytest.mark.django_db
def test_embed_learning_resources_summarizes_only_contentfiles_with_summary(mocker):
    """
    Test that embedding overwrites don't overwrite existing summaries.
    """
    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")
    mock_qdrant.retrieve.return_value = []
    mocker.patch("vector_search.utils.qdrant_client", return_value=mock_qdrant)
    mocker.patch("vector_search.utils.create_qdrant_collections")
    mocker.patch("vector_search.utils.remove_qdrant_records")

    learning_resource = LearningResourceFactory.create(
        resource_type="video", create_video=False, create_runs=False
    )
    # Create ContentFiles, some with summary, some without
    contentfiles_with_summary = ContentFileFactory.create_batch(
        2,
        content="abc",
        learning_resource=learning_resource,
        summary="summary text",
    )
    contentfiles_without_summary = ContentFileFactory.create_batch(
        3, content="def", learning_resource=learning_resource, summary=""
    )
    all_contentfiles = contentfiles_with_summary + contentfiles_without_summary

    # Patch serialize_bulk_content_files to return dicts with/without summary
    serialized = []
    for cf in all_contentfiles:
        d = {
            "id": cf.id,
            "resource_readable_id": getattr(cf, "resource_readable_id", "resid"),
            "run_id": cf.id,
            "run_readable_id": getattr(cf, "run_readable_id", "runid"),
            "key": getattr(cf, "key", "key"),
            "summary": cf.summary,
            "content": cf.content,
            "checksum": "checksum",
        }
        serialized.append(d)
    mocker.patch(
        "vector_search.utils.serialize_bulk_content_files", return_value=serialized
    )

    summarize_mock = mocker.patch(
        "learning_resources.content_summarizer.ContentSummarizer.summarize_content_files_by_ids"
    )
    embed_learning_resources(
        [cf.id for cf in all_contentfiles], "content_file", overwrite=True
    )

    # Only contentfiles with summary should be passed
    expected_ids = [cf.id for cf in contentfiles_with_summary]
    summarize_mock.assert_called_once_with(expected_ids, overwrite=False)


@pytest.mark.django_db
def test_embed_learning_resources_overwrites_summaries_for_changed_content(mocker):
    """Embedding overwrites regenerate summaries only when content changed."""
    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")
    mocker.patch("vector_search.utils.qdrant_client", return_value=mock_qdrant)
    mocker.patch("vector_search.utils.create_qdrant_collections")
    mocker.patch("vector_search.utils.remove_qdrant_records")

    learning_resource = LearningResourceFactory.create(
        resource_type="video", create_video=False, create_runs=False
    )
    unchanged_content_file = ContentFileFactory.create(
        content="unchanged content",
        learning_resource=learning_resource,
        summary="summary text",
    )
    changed_content_file = ContentFileFactory.create(
        content="changed content",
        learning_resource=learning_resource,
        summary="old summary text",
    )
    all_contentfiles = [unchanged_content_file, changed_content_file]

    serialized = [
        {
            "id": cf.id,
            "resource_readable_id": "resid",
            "run_id": cf.id,
            "run_readable_id": "runid",
            "key": cf.key,
            "summary": cf.summary,
            "content": cf.content,
            "checksum": f"current-{cf.id}",
        }
        for cf in all_contentfiles
    ]

    mocker.patch(
        "vector_search.utils.serialize_bulk_content_files", return_value=serialized
    )
    # The unchanged file takes the payload-only path (covered by its own tests)
    mocker.patch("vector_search.utils.update_content_file_payload")
    # Stored Qdrant checksum matches for the unchanged file, differs for the changed
    mock_qdrant.retrieve.return_value = [
        mocker.MagicMock(
            id=vector_point_id(
                vector_point_key(doc, chunk_number=0, document_type="content_file")
            ),
            payload={
                "checksum": doc["checksum"]
                if doc["id"] == unchanged_content_file.id
                else "stale-checksum"
            },
        )
        for doc in serialized
    ]

    summarize_mock = mocker.patch(
        "learning_resources.content_summarizer.ContentSummarizer.summarize_content_files_by_ids"
    )

    def summarize_before_upsert(content_file_ids, *, overwrite):
        mock_qdrant.batch_update_points.assert_not_called()
        return [
            f"Summarization succeeded for CONTENT_FILE_ID: {content_file_id}"
            for content_file_id in content_file_ids
        ]

    summarize_mock.side_effect = summarize_before_upsert
    embed_learning_resources(
        [cf.id for cf in all_contentfiles], "content_file", overwrite=True
    )

    assert summarize_mock.mock_calls == [
        mocker.call([unchanged_content_file.id], overwrite=False),
        mocker.call([changed_content_file.id], overwrite=True),
    ]


@pytest.mark.django_db
def test_embed_learning_resources_keeps_old_checksum_when_summary_fails(mocker):
    """A failed changed-content summary should be retried on the next embedding run."""
    mock_qdrant = mocker.patch("qdrant_client.QdrantClient")
    mocker.patch("vector_search.utils.qdrant_client", return_value=mock_qdrant)
    mocker.patch("vector_search.utils.create_qdrant_collections")

    learning_resource = LearningResourceFactory.create(
        resource_type="video", create_video=False, create_runs=False
    )
    content_file = ContentFileFactory.create(
        content="changed content",
        learning_resource=learning_resource,
        summary="old summary text",
    )
    serialized = [
        {
            "id": content_file.id,
            "resource_readable_id": "resid",
            "run_id": content_file.id,
            "run_readable_id": "runid",
            "key": content_file.key,
            "summary": content_file.summary,
            "content": content_file.content,
            "checksum": "current-checksum",
        }
    ]
    mocker.patch(
        "vector_search.utils.serialize_bulk_content_files", return_value=serialized
    )
    # Stored Qdrant checksum differs, so the summary must be regenerated
    mock_qdrant.retrieve.return_value = [
        mocker.MagicMock(
            id=vector_point_id(
                vector_point_key(
                    serialized[0], chunk_number=0, document_type="content_file"
                )
            ),
            payload={"checksum": "previous-checksum"},
        )
    ]
    summarize_mock = mocker.patch(
        "learning_resources.content_summarizer.ContentSummarizer.summarize_content_files_by_ids",
        return_value=[
            f"Summary generation failed for CONTENT_FILE_ID: {content_file.id}"
        ],
    )

    embed_learning_resources([content_file.id], "content_file", overwrite=True)

    summarize_mock.assert_called_once_with([content_file.id], overwrite=True)
    mock_qdrant.batch_update_points.assert_not_called()


@pytest.mark.django_db(transaction=True)
def test_vector_search_group_by(mocker, client, django_user_model):
    """
    Test that async_vector_search with group_by parameter returns grouped results
    where chunks are merged on common fields
    """
    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )
    mock_encoder = mocker.patch("vector_search.utils.dense_encoder")()
    mock_encoder.embed_query.return_value = [0.1, 0.2, 0.3]
    mock_encoder.model_short_name.return_value = "test-encoder"

    group_by_field = "resource_readable_id"
    resource_id_1 = "resource1"
    resource_id_2 = "resource2"

    mock_group1_hit1 = mocker.MagicMock()
    mock_group1_hit1.payload = {
        group_by_field: resource_id_1,
        "chunk_content": "First part.",
        "common_field": "value1",
    }
    mock_group1_hit2 = mocker.MagicMock()
    mock_group1_hit2.payload = {
        group_by_field: resource_id_1,
        "chunk_content": "Second part.",
        "common_field": "value1",
    }

    mock_group2_hit1 = mocker.MagicMock()
    mock_group2_hit1.payload = {
        group_by_field: resource_id_2,
        "chunk_content": "Only part.",
        "common_field": "value2",
    }

    mock_group1 = mocker.MagicMock()
    mock_group1.hits = [mock_group1_hit1, mock_group1_hit2]
    mock_group2 = mocker.MagicMock()
    mock_group2.hits = [mock_group2_hit1]

    mock_group_result = mocker.MagicMock()
    mock_group_result.groups = [mock_group1, mock_group2]
    mock_qdrant.query_points_groups.return_value = mock_group_result
    mock_qdrant.count.return_value = models.CountResult(count=2)

    mocker.patch(
        "vector_search.utils._content_file_vector_hits", side_effect=lambda x: x
    )

    # Content files endpoint requires authentication
    user = django_user_model.objects.create()
    group, _ = Group.objects.get_or_create(name=GROUP_CONTENT_FILE_CONTENT_VIEWERS)
    group.user_set.add(user)
    client.force_login(user)

    params = {
        "q": "test query",
        "group_by": group_by_field,
        "group_size": 2,
        "offset": 0,
    }

    response = client.get(
        reverse("vector_search:v0:vector_content_files_search"), data=params
    )

    assert response.status_code == 200
    response_json = response.json()
    assert response_json["count"] == 2
    assert len(response_json["results"]) == 2
    grouped_results = {
        result[group_by_field]: result for result in response_json["results"]
    }
    assert grouped_results[resource_id_1] == {
        group_by_field: resource_id_1,
        "common_field": "value1",
        "chunks": ["First part.", "Second part."],
        "chunk_content": None,
    }
    assert grouped_results[resource_id_2] == {
        group_by_field: resource_id_2,
        "common_field": "value2",
        "chunks": ["Only part."],
        "chunk_content": None,
    }
    hit1 = next(
        h for h in response_json["results"] if h[group_by_field] == resource_id_1
    )
    hit2 = next(
        h for h in response_json["results"] if h[group_by_field] == resource_id_2
    )

    assert hit1["chunk_content"] is None
    assert hit1["common_field"] == "value1"
    assert hit1["chunks"] == ["First part.", "Second part."]

    assert hit2["chunk_content"] is None
    assert hit2["common_field"] == "value2"
    assert hit2["chunks"] == ["Only part."]

    mock_qdrant.query_points_groups.assert_called_once()
    call_args = mock_qdrant.query_points_groups.call_args.kwargs
    assert call_args["group_by"] == group_by_field
    assert call_args["group_size"] == 2


@pytest.mark.django_db
def test_embed_course_metadata_as_contentfile_uploads_points_on_change(mocker):
    """
    Test that _embed_course_metadata_as_contentfile uploads points to Qdrant
    if any property of a serialized_resource has changed
    """

    mock_client = mocker.patch("vector_search.utils.qdrant_client").return_value
    mock_encoder = mocker.patch("vector_search.utils.dense_encoder").return_value
    mock_encoder.model_short_name.return_value = "test-model"
    mock_encoder.embed_documents.return_value = [[0.1, 0.2, 0.3]]
    resource = LearningResourceFactory.create()
    serialized_resource = next(serialize_bulk_learning_resources([resource.id]))
    serializer = LearningResourceMetadataDisplaySerializer(serialized_resource)
    rendered_document = serializer.render_document()
    resource_checksum = checksum_for_content(str(rendered_document))

    """
    Simulate qdrant returning a checksum for existing
    record that matches the checksum of metadata doc
    """
    mock_point = mocker.Mock()
    mock_point.payload = {"checksum": "checksum2"}
    mock_client.retrieve.return_value = [mock_point]

    _embed_course_metadata_as_contentfile([serialized_resource])

    # Assert upload_points was called
    assert mock_client.upload_points.called
    args, kwargs = mock_client.upload_points.call_args
    assert args[0] == CONTENT_FILES_COLLECTION_NAME
    points = list(kwargs["points"])
    assert len(points) == 1
    assert points[0].payload["resource_readable_id"] == resource.readable_id
    assert points[0].payload["checksum"] == resource_checksum
    assert points[0].payload["url"] == resource.url

    # simulate qdrant returning the same checksum for the metadata doc
    mock_point.payload = {"checksum": resource_checksum}
    mock_client.upload_points.reset_mock()
    _embed_course_metadata_as_contentfile([serialized_resource])

    # nothing has changed - no updates to make
    assert not mock_client.upload_points.called


@pytest.mark.parametrize(
    ("serialized_document", "expected_params"),
    [
        (
            {"resource_readable_id": "r1", "key": "k1", "run_readable_id": "run1"},
            {"resource_readable_id": "r1", "key": "k1", "run_readable_id": "run1"},
        ),
        (
            {"resource_readable_id": "r2", "key": "k2"},
            {"resource_readable_id": "r2", "key": "k2"},
        ),
        (
            {"run_readable_id": "run3"},
            {"run_readable_id": "run3"},
        ),
        ({"test": "run3"}, None),
    ],
)
def test_update_content_file_payload_only_includes_existing_keys(
    mocker, serialized_document, expected_params
):
    """
    Test that params only includes keys
    that are defined in the input document
    """
    mock_retrieve = mocker.patch(
        "vector_search.utils.retrieve_points_matching_params", return_value=[]
    )
    mocker.patch("vector_search.utils._set_payload")

    update_content_file_payload(serialized_document)
    if expected_params:
        # Check that retrieve_points_matching_params was called with only the expected keys
        mock_retrieve.assert_called_once_with(
            expected_params,
            collection_name=CONTENT_FILES_COLLECTION_NAME,
        )
    else:
        mock_retrieve.assert_not_called()


@pytest.mark.django_db
def test_embed_learning_resources_contentfile_summarization_filter(mocker):
    """
    Test that the summarizer runs for a content file if another content file
    in the parent learning run also has a summary.
    """
    settings.OPENAI_API_KEY = "test"
    settings.QDRANT_ENABLE_INDEXING_PLUGIN_HOOKS = True
    mock_content_summarizer = mocker.patch(
        "learning_resources.content_summarizer.ContentSummarizer.summarize_content_files_by_ids"
    )
    mock_chat_llm = mocker.patch(
        "learning_resources.content_summarizer.ChatLiteLLM", autospec=True
    )
    mock_instance = mock_chat_llm.return_value
    mock_summary_response = mocker.MagicMock()
    mock_summary_response.content = "mocked summary"
    mock_instance.invoke.return_value = mock_summary_response
    mock_instance.with_structured_output.return_value.invoke.return_value = {
        "flashcards": [
            {
                "question": "Generated Question",
                "answer": "Generated Answer",
            }
        ]
    }

    run = LearningResourceRunFactory.create(published=True)
    ContentFileFactory.create_batch(
        2, content="test content", summary="summary text", run=run
    )
    new_content_files = ContentFileFactory.create_batch(
        2, content="new content", summary="", run=run
    )
    cf_ids = [cf.id for cf in new_content_files]
    embed_learning_resources(cf_ids, resource_type=CONTENT_FILE_TYPE, overwrite=False)

    # Assert that the summarizer was called with the correct content file IDs
    assert sorted(mock_content_summarizer.mock_calls[0].args[0]) == sorted(cf_ids)


@pytest.mark.django_db
def test_update_qdrant_indexes_adds_missing_index(mocker):
    """
    Test that update_qdrant_indexes adds an index if it doesn't already exist
    """
    mock_client = mocker.patch("vector_search.utils.qdrant_client").return_value
    mock_client.get_collection.return_value.payload_schema = {}

    update_qdrant_indexes()

    # Ensure create_payload_index is called for missing indexes
    expected_calls = [
        mocker.call(
            collection_name=RESOURCES_COLLECTION_NAME,
            field_name=index_field,
            field_schema=QDRANT_LEARNING_RESOURCE_INDEXES[index_field],
        )
        for index_field in QDRANT_LEARNING_RESOURCE_INDEXES
    ] + [
        mocker.call(
            collection_name=CONTENT_FILES_COLLECTION_NAME,
            field_name=index_field,
            field_schema=QDRANT_CONTENT_FILE_INDEXES[index_field],
        )
        for index_field in QDRANT_CONTENT_FILE_INDEXES
    ]
    mock_client.create_payload_index.assert_has_calls(expected_calls, any_order=True)


@pytest.mark.django_db
def test_update_qdrant_indexes_updates_mismatched_field_type(mocker):
    """
    Test that update_qdrant_indexes updates the index if the field types mismatch
    """
    mock_client = mocker.patch("vector_search.utils.qdrant_client").return_value
    mock_client.get_collection.return_value.payload_schema = {
        index_field: mocker.MagicMock(data_type="wrong_type")
        for index_field in QDRANT_LEARNING_RESOURCE_INDEXES
    }

    update_qdrant_indexes()

    # Ensure create_payload_index is called for mismatched field types
    expected_calls = [
        mocker.call(
            collection_name=RESOURCES_COLLECTION_NAME,
            field_name=index_field,
            field_schema=QDRANT_LEARNING_RESOURCE_INDEXES[index_field],
        )
        for index_field in QDRANT_LEARNING_RESOURCE_INDEXES
    ] + [
        mocker.call(
            collection_name=CONTENT_FILES_COLLECTION_NAME,
            field_name=index_field,
            field_schema=QDRANT_CONTENT_FILE_INDEXES[index_field],
        )
        for index_field in QDRANT_CONTENT_FILE_INDEXES
    ]
    mock_client.create_payload_index.assert_has_calls(expected_calls, any_order=True)


def _mock_topic_points(mocker, topic_names):
    """Create mock Qdrant points with topic name payloads."""
    points = []
    for name in topic_names:
        point = mocker.MagicMock()
        point.payload = {"name": name}
        points.append(point)
    return points


def test_embed_topics_no_new_topics(mocker):
    """
    Test embed_topics when there are no new topics to embed
    """
    mock_client = MagicMock()
    mock_qdrant_client = mocker.patch("vector_search.utils.qdrant_client")
    mock_qdrant_client.return_value = mock_client
    mock_client.count.return_value.count = 1
    mock_client.scroll.return_value = (
        _mock_topic_points(mocker, ["topic1"]),
        None,
    )
    LearningResourceTopicFactory.create(name="topic1", parent=None)
    mock_remove_points_matching_params = mocker.patch(
        "vector_search.utils.remove_points_matching_params"
    )
    embed_topics()
    mock_remove_points_matching_params.assert_not_called()
    mock_client.upload_points.assert_not_called()


def test_embed_topics_new_topics(mocker):
    """
    Test embed_topics when there are new topics
    """
    mock_client = MagicMock()
    mock_qdrant_client = mocker.patch("vector_search.utils.qdrant_client")
    mock_qdrant_client.return_value = mock_client
    mock_client.count.return_value.count = 1
    mock_client.scroll.return_value = (
        _mock_topic_points(mocker, ["topic1"]),
        None,
    )
    LearningResourceTopicFactory.create(name="topic1", parent=None)
    LearningResourceTopicFactory.create(name="topic2", parent=None)
    LearningResourceTopicFactory.create(name="topic3", parent=None)
    mocker.patch("vector_search.utils.remove_points_matching_params")
    embed_topics()
    mock_client.upload_points.assert_called_once()
    assert len(list(mock_client.upload_points.mock_calls[0][2]["points"])) == 2


def test_embed_topics_remove_topics(mocker):
    """
    Test embed_topics when there are topics to remove
    """
    mock_client = MagicMock()
    mock_qdrant_client = mocker.patch("vector_search.utils.qdrant_client")
    mock_qdrant_client.return_value = mock_client
    mock_client.count.return_value.count = 1
    mock_client.scroll.return_value = (
        _mock_topic_points(mocker, ["remove-topic"]),
        None,
    )

    LearningResourceTopicFactory.create(name="topic2", parent=None)
    LearningResourceTopicFactory.create(name="topic3", parent=None)
    mock_remove_points_matching_params = mocker.patch(
        "vector_search.utils.remove_points_matching_params"
    )
    embed_topics()
    mock_remove_points_matching_params.assert_called_once()
    assert (
        mock_remove_points_matching_params.mock_calls[0][1][0]["name"] == "remove-topic"
    )


def test_set_payload_batched(mocker):
    """
    Test that _set_payload processes points in batches
    """
    batch_size = 2
    settings.QDRANT_POINT_UPLOAD_BATCH_SIZE = batch_size
    mock_client = mocker.patch("vector_search.utils.qdrant_client").return_value

    points = [f"point_{i}" for i in range(5)]
    document = {"key1": "val1", "key2": "val2", "ignored": "val3"}
    param_map = {"key1": "payload_key1", "key2": "payload_key2"}
    collection_name = "test_collection"

    _set_payload(points, document, param_map, collection_name)

    assert mock_client.set_payload.call_count == 3

    # Check first batch
    call1_kwargs = mock_client.set_payload.mock_calls[0].kwargs
    assert call1_kwargs["collection_name"] == collection_name
    assert call1_kwargs["payload"] == {"payload_key1": "val1", "payload_key2": "val2"}
    assert call1_kwargs["points"] == ["point_0", "point_1"]

    # Check second batch
    call2_kwargs = mock_client.set_payload.mock_calls[1].kwargs
    assert call2_kwargs["points"] == ["point_2", "point_3"]

    # Check third batch
    call3_kwargs = mock_client.set_payload.mock_calls[2].kwargs
    assert call3_kwargs["points"] == ["point_4"]


@pytest.fixture
def fresh_qdrant_clients():
    """Build the per-cluster clients again, and drop them after the test"""
    vs_utils._build_client.cache_clear()  # noqa: SLF001
    yield
    vs_utils._build_client.cache_clear()  # noqa: SLF001


@pytest.mark.usefixtures("fresh_qdrant_clients")
def test_qdrant_cloud_inference_client(mocker, settings):
    """
    Test that cloud inferencing is enabled in the qdrant client
    if one of the encoders requires it
    """
    # Patch the QdrantClient symbol used inside vector_search.utils
    mock_qdrant_client_cls = mocker.patch("vector_search.utils.QdrantClient")
    settings.QDRANT_SPARSE_ENCODER = (
        "vector_search.encoders.qdrant_cloud.QdrantCloudEncoder"
    )
    sparse_encoder.cache_clear()
    dense_encoder.cache_clear()
    vector_qdrant_client()
    # Verify that cloud inference is enabled when using the cloud encoder
    first_call_kwargs = mock_qdrant_client_cls.call_args.kwargs
    assert first_call_kwargs.get("cloud_inference") is True

    # Switch to a non-cloud encoder and verify cloud inference is disabled
    settings.QDRANT_SPARSE_ENCODER = (
        "vector_search.encoders.sparse_hash.SparseHashEncoder"
    )
    mock_qdrant_client_cls.reset_mock()
    vs_utils._build_client.cache_clear()  # noqa: SLF001
    sparse_encoder.cache_clear()
    dense_encoder.cache_clear()
    vector_qdrant_client()
    second_call_kwargs = mock_qdrant_client_cls.call_args.kwargs
    assert second_call_kwargs.get("cloud_inference", False) is False


PLATFORM_COLLECTION = "test.platform_content_files"


@pytest.fixture
def platform_search_collection(mocker):
    """Search reads a content-file collection other than Learn's own"""
    mocker.patch(
        "vector_search.utils.CONTENT_FILES_SEARCH_COLLECTION_NAME", PLATFORM_COLLECTION
    )


@pytest.mark.usefixtures("fresh_qdrant_clients")
def test_qdrant_client_defaults_share_one_client(mocker, settings):
    """Unset, search reads Learn's content-file collection, on the one shared client"""
    client_cls = mocker.patch("vector_search.utils.QdrantClient")
    async_cls = mocker.patch("vector_search.utils.AsyncQdrantClient")

    assert CONTENT_FILES_COLLECTION_NAME.endswith(".content_files")
    assert constants.CONTENT_FILES_SEARCH_COLLECTION_NAME == (
        CONTENT_FILES_COLLECTION_NAME
    )
    assert (
        vector_qdrant_client(CONTENT_FILES_COLLECTION_NAME)
        is vector_qdrant_client(RESOURCES_COLLECTION_NAME)
        is vector_qdrant_client()
    )
    client_cls.assert_called_once()
    assert client_cls.call_args.kwargs["url"] == settings.QDRANT_HOST
    assert vs_utils.async_qdrant_client(
        CONTENT_FILES_COLLECTION_NAME
    ) is vs_utils.async_qdrant_client(RESOURCES_COLLECTION_NAME)
    async_cls.assert_called_once()
    assert vs_utils.MANAGED_COLLECTIONS == (
        RESOURCES_COLLECTION_NAME,
        CONTENT_FILES_COLLECTION_NAME,
        vs_utils.TOPICS_COLLECTION_NAME,
    )


@pytest.mark.usefixtures("fresh_qdrant_clients", "platform_search_collection")
def test_qdrant_client_search_collection_on_another_cluster(mocker, settings):
    """QDRANT_CONTENT_FILES_SEARCH_HOST/_API_KEY serve only the search collection"""
    settings.QDRANT_CONTENT_FILES_SEARCH_HOST = "https://platform"
    settings.QDRANT_CONTENT_FILES_SEARCH_API_KEY = "platform-key"
    settings.QDRANT_API_KEY = "learn-key"
    client_cls = mocker.patch("vector_search.utils.QdrantClient")
    async_cls = mocker.patch("vector_search.utils.AsyncQdrantClient")

    for build, cls in (
        (vector_qdrant_client, client_cls),
        (vs_utils.async_qdrant_client, async_cls),
    ):
        build(PLATFORM_COLLECTION)
        assert cls.call_args.kwargs["url"] == "https://platform"
        assert cls.call_args.kwargs["api_key"] == "platform-key"
        for collection in (CONTENT_FILES_COLLECTION_NAME, RESOURCES_COLLECTION_NAME):
            build(collection)
            assert cls.call_args.kwargs["url"] == settings.QDRANT_HOST
            assert cls.call_args.kwargs["api_key"] == "learn-key"


@pytest.mark.usefixtures("fresh_qdrant_clients", "platform_search_collection")
def test_qdrant_client_search_host_alone_keeps_the_api_key(mocker, settings):
    """A search host with no key of its own uses QDRANT_API_KEY"""
    settings.QDRANT_CONTENT_FILES_SEARCH_HOST = "https://platform"
    settings.QDRANT_API_KEY = "learn-key"
    client_cls = mocker.patch("vector_search.utils.QdrantClient")

    vector_qdrant_client(PLATFORM_COLLECTION)

    assert client_cls.call_args.kwargs["api_key"] == "learn-key"


@pytest.mark.usefixtures("fresh_qdrant_clients")
def test_qdrant_client_search_host_without_a_search_collection(mocker, settings):
    """A search host alone moves nothing: Learn's own collection stays on QDRANT_HOST"""
    settings.QDRANT_CONTENT_FILES_SEARCH_HOST = "https://platform"
    client_cls = mocker.patch("vector_search.utils.QdrantClient")

    vector_qdrant_client(CONTENT_FILES_COLLECTION_NAME)

    assert client_cls.call_args.kwargs["url"] == settings.QDRANT_HOST


def test_content_files_search_collection_name_setting(settings):
    """QDRANT_CONTENT_FILES_SEARCH_COLLECTION_NAME names the search collection only"""
    original_name = settings.QDRANT_CONTENT_FILES_SEARCH_COLLECTION_NAME
    try:
        settings.QDRANT_CONTENT_FILES_SEARCH_COLLECTION_NAME = "platform_content_files"
        reloaded = importlib.reload(constants)
        assert reloaded.CONTENT_FILES_SEARCH_COLLECTION_NAME == "platform_content_files"
        assert (
            f"{settings.QDRANT_BASE_COLLECTION_NAME}.content_files"
        ) == reloaded.CONTENT_FILES_COLLECTION_NAME
        assert "platform_content_files" in reloaded.COLLECTION_PARAM_MAP
        assert "platform_content_files" in reloaded.COLLECTION_INDEX_MAP

        settings.QDRANT_CONTENT_FILES_SEARCH_COLLECTION_NAME = ""
        reloaded = importlib.reload(constants)
        assert reloaded.CONTENT_FILES_SEARCH_COLLECTION_NAME == (
            reloaded.CONTENT_FILES_COLLECTION_NAME
        )
    finally:
        settings.QDRANT_CONTENT_FILES_SEARCH_COLLECTION_NAME = original_name
        importlib.reload(constants)


@pytest.mark.usefixtures("platform_search_collection")
def test_search_collection_is_not_managed(mocker, settings):
    """Learn manages its own content-file collection and never the search one"""
    settings.QDRANT_CONTENT_FILES_SEARCH_HOST = "https://platform"
    mock_client = mocker.patch("vector_search.utils.qdrant_client").return_value
    mock_client.collection_exists.return_value = True
    mock_client.get_collection.return_value.payload_schema = {}

    create_qdrant_collections(force_recreate=True)
    vs_utils.tune_qdrant_collections()

    touched = {
        call.kwargs.get("collection_name", call.args[0] if call.args else None)
        for call in mock_client.mock_calls
        if call[0]
        in (
            "delete_collection",
            "create_collection",
            "create_payload_index",
            "update_collection",
            "get_collection",
            "collection_exists",
        )
    }
    assert PLATFORM_COLLECTION not in touched
    assert CONTENT_FILES_COLLECTION_NAME in touched
    assert RESOURCES_COLLECTION_NAME in touched


@pytest.mark.django_db
@pytest.mark.usefixtures("platform_search_collection")
def test_content_file_chunks_for_resource_read_the_search_collection(mocker):
    """The credential lookup's content-file chunks come from the search collection"""
    qdrant = mocker.AsyncMock()
    qdrant.query_points.return_value = MagicMock(points=[])
    client_for = mocker.patch(
        "vector_search.utils.async_qdrant_client", return_value=qdrant
    )
    resource = LearningResourceFactory.create()

    chunks = async_to_sync(vs_utils.async_content_file_chunks_for_resource)(
        resource, "what will I learn"
    )

    assert chunks == []
    client_for.assert_called_once_with(PLATFORM_COLLECTION)
    assert qdrant.query_points.call_args.kwargs["collection_name"] == (
        PLATFORM_COLLECTION
    )


def test_query_conditions_on_an_unmapped_collection_use_the_content_file_map():
    """A collection named through the content-file endpoint keeps its filters"""
    conditions = qdrant_query_conditions(
        {"course_number": ["6.00"]}, collection_name="test.platform_content_files"
    )

    assert [condition.key for condition in conditions.must] == [
        QDRANT_CONTENT_FILE_PARAM_MAP["course_number"]
    ]


def test_embed_resources_retry_writes_course_metadata(mocker):
    """
    overwrite=False: a run whose course-metadata write failed writes it on the
    retry, which skips resources whose points exist
    """
    resource_client = mocker.patch("vector_search.utils.qdrant_client").return_value
    mocker.patch("vector_search.utils.ensure_qdrant_collections")
    mocker.patch(
        "vector_search.utils.filter_existing_qdrant_points_by_ids",
        side_effect=lambda point_ids, **_: (
            [] if resource_client.batch_update_points.called else point_ids
        ),
    )
    metadata = mocker.patch(
        "vector_search.utils._embed_course_metadata_as_contentfile",
        side_effect=[RuntimeError("content-file write failed"), None],
    )
    course = LearningResourceFactory.create(resource_type=COURSE_TYPE)

    with pytest.raises(RuntimeError):
        embed_learning_resources([course.id], COURSE_TYPE, overwrite=False)
    embed_learning_resources([course.id], COURSE_TYPE, overwrite=False)

    retried = metadata.call_args_list[1].args[0]
    assert [resource["id"] for resource in retried] == [course.id]


@pytest.mark.usefixtures("platform_search_collection")
def test_embed_content_files_writes_to_learns_collection(mocker):
    """Content-file embeddings go to Learn's collection, whatever search reads"""
    # the text splitter tests leave a mocked splitter in this cache
    _get_text_splitter.cache_clear()
    clients = {}

    def client_for(collection_name=None):
        return clients.setdefault(collection_name, MagicMock())

    mocker.patch("vector_search.utils.qdrant_client", side_effect=client_for)
    mocker.patch("vector_search.utils.ensure_qdrant_collections")
    mocker.patch(
        "learning_resources.content_summarizer.ContentSummarizer.summarize_content_files_by_ids"
    )
    content_file = ContentFileFactory.create(content="test content")

    embed_learning_resources([content_file.id], CONTENT_FILE_TYPE, overwrite=True)

    (update,) = clients[CONTENT_FILES_COLLECTION_NAME].batch_update_points.mock_calls
    assert update.kwargs["collection_name"] == CONTENT_FILES_COLLECTION_NAME
    assert PLATFORM_COLLECTION not in clients
    assert RESOURCES_COLLECTION_NAME not in clients


def _mock_content_vectors(mocker, mock_qdrant, **vectors):
    """Give the mock resources collection the content vectors asked for"""
    mock_qdrant.get_collection.return_value.config.params = _content_vector_collection(
        mocker, **vectors
    )


def _hybrid_search(mocker, client, params=None, **vectors):
    """Run a hybrid resource search; return the response and the mock Qdrant"""
    mock_qdrant = mocker.AsyncMock()
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)
    _mock_content_vectors(mocker, mock_qdrant, **vectors)
    mock_qdrant.query_points.return_value = mocker.MagicMock(points=[])
    mock_qdrant.count.return_value = models.CountResult(count=1)
    response = client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={"q": "test hybrid query", "hybrid_search": True, **(params or {})},
    )
    return response, mock_qdrant


def test_vector_search_hybrid(mocker, client, settings):
    """Hybrid search fuses sparse, dense and content rescore arms"""
    settings.VECTOR_SEARCH_CONTENT_RESCORE_WEIGHT = 0.5
    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )
    _mock_content_vectors(mocker, mock_qdrant)

    mock_search_result = mocker.MagicMock()
    mock_search_result.points = []
    mock_qdrant.query_points.return_value = mock_search_result
    mock_qdrant.count.return_value = models.CountResult(count=1)
    mock_dense_encoder = mocker.patch("vector_search.views.dense_encoder")()
    mock_dense_encoder.clear_cache()

    mock_sparse_encoder = mocker.patch("vector_search.views.sparse_encoder")()
    mock_sparse_encoder.clear_cache()

    mock_dense_encoder.embed_query.return_value = [0.1, 0.2, 0.3]
    mock_dense_encoder.model_short_name.return_value = "dense-test-encoder"

    # Sparse encoder expects dict like {"indices": [...], "values": [...]} for SparseVector kwargs
    mock_sparse_encoder.embed.return_value = {"indices": [1, 2], "values": [0.5, 0.6]}
    mock_sparse_encoder.model_short_name.return_value = "sparse-test-encoder"

    params = {
        "q": "test hybrid query",
        "hybrid_search": True,
    }

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"), data=params
    )

    mock_qdrant.query_points.assert_called_once()
    call_args = mock_qdrant.query_points.call_args.kwargs

    # Weighted RRF over the sparse, dense and content arms
    assert isinstance(call_args["query"], models.RrfQuery)
    assert call_args["query"].rrf.weights == [1.0, 1.0, 0.5]

    prefetches = call_args["prefetch"]
    assert len(prefetches) == 3

    sparse_prefetch, dense_prefetch, content_prefetch = prefetches

    assert sparse_prefetch.prefetch[0].using == "sparse-test-encoder"
    assert isinstance(sparse_prefetch.prefetch[0].query, models.SparseVector)
    assert sparse_prefetch.prefetch[0].query.indices == [1, 2]
    assert sparse_prefetch.prefetch[0].query.values == [0.5, 0.6]
    assert dense_prefetch.prefetch[0].using == "dense-test-encoder"
    assert dense_prefetch.prefetch[0].query == [0.1, 0.2, 0.3]

    # The content arm rescores both metadata arms' candidates with the query as
    # a one-vector multivector, against the stored (unquantized) chunks
    assert content_prefetch.using == vs_utils.resource_content_vector_name()
    assert content_prefetch.query == [[0.1, 0.2, 0.3]]
    assert content_prefetch.prefetch == [sparse_prefetch, dense_prefetch]
    assert content_prefetch.params.quantization.ignore is True
    assert content_prefetch.score_threshold == settings.VECTOR_SEARCH_CONTENT_MIN_SCORE


@pytest.mark.parametrize("arm", ["rescore", "keyword"])
@pytest.mark.parametrize(
    ("setting_weight", "request_weight", "expected_weight"),
    [
        (0.5, None, 0.5),
        (0.5, 0.25, 0.25),
        (0.5, 0, None),
        (0, None, None),
        (0, 0.25, 0.25),
    ],
)
def test_vector_search_hybrid_content_weights(  # noqa: PLR0913
    mocker, client, settings, arm, setting_weight, request_weight, expected_weight
):
    """An arm's weight comes from the request, else the setting; 0 drops it"""
    setattr(settings, f"VECTOR_SEARCH_CONTENT_{arm.upper()}_WEIGHT", setting_weight)
    params = {}
    if request_weight is not None:
        params[f"content_{arm}_weight"] = request_weight

    _, mock_qdrant = _hybrid_search(mocker, client, params)

    call_args = mock_qdrant.query_points.call_args.kwargs
    if expected_weight is None:
        assert isinstance(call_args["query"], models.FusionQuery)
        assert len(call_args["prefetch"]) == 2
        return
    assert call_args["query"].rrf.weights == [1.0, 1.0, expected_weight]
    content_arm = call_args["prefetch"][2]
    if arm == "rescore":
        assert content_arm.using == vs_utils.resource_content_vector_name()
    else:
        assert (
            content_arm.prefetch[0].using
            == vs_utils.resource_content_sparse_vector_name()
        )


def test_vector_search_content_does_not_outrank_title_match(mocker, client, settings):
    """
    With the default weights, a resource that leads both metadata arms stays
    ahead of the runner-up, even when the runner-up leads both content arms
    """
    settings.VECTOR_SEARCH_CONTENT_RESCORE_WEIGHT = (
        main_settings.VECTOR_SEARCH_CONTENT_RESCORE_WEIGHT
    )
    settings.VECTOR_SEARCH_CONTENT_KEYWORD_WEIGHT = (
        main_settings.VECTOR_SEARCH_CONTENT_KEYWORD_WEIGHT
    )
    _, mock_qdrant = _hybrid_search(mocker, client)
    rrf = mock_qdrant.query_points.call_args.kwargs["query"].rrf

    def ranked(*ids):
        return [models.ScoredPoint(id=id_, version=0, score=0) for id_ in ids]

    title_match, transcript_match = 1, 2
    metadata_arm = (title_match, transcript_match)
    # Courses have no content files, so the title match is in neither content arm
    fused = reciprocal_rank_fusion(
        [
            ranked(*metadata_arm),
            ranked(*metadata_arm),
            ranked(transcript_match),
            ranked(transcript_match),
        ],
        ranking_constant_k=rrf.k,
        weights=rrf.weights,
    )

    assert [point.id for point in fused] == [title_match, transcript_match]


def test_vector_search_hybrid_content_keyword_arm(mocker, client, settings):
    """The content keyword arm is a filtered, boosted sparse search"""
    settings.VECTOR_SEARCH_CONTENT_KEYWORD_WEIGHT = 0.3
    settings.VECTOR_SEARCH_CONTENT_RESCORE_WEIGHT = 0.5

    _, mock_qdrant = _hybrid_search(mocker, client)

    call_args = mock_qdrant.query_points.call_args.kwargs
    assert call_args["query"].rrf.weights == [1.0, 1.0, 0.3, 0.5]
    sparse_prefetch, dense_prefetch, keyword_prefetch, rescore_prefetch = call_args[
        "prefetch"
    ]
    keyword_search = keyword_prefetch.prefetch[0]
    metadata_sparse_search = sparse_prefetch.prefetch[0]
    assert keyword_search.using == vs_utils.resource_content_sparse_vector_name()
    assert keyword_search.query == metadata_sparse_search.query
    assert keyword_search.filter == metadata_sparse_search.filter
    assert keyword_search.limit == metadata_sparse_search.limit
    # Boosted like the metadata sparse arm
    assert keyword_prefetch.query == sparse_prefetch.query
    assert rescore_prefetch.prefetch == [
        sparse_prefetch,
        dense_prefetch,
        keyword_prefetch,
    ]
    assert rescore_prefetch.limit == 3 * metadata_sparse_search.limit


@pytest.mark.parametrize(("min_score", "expected"), [(0, None), (2.5, 2.5)])
def test_vector_search_content_keyword_min_score(
    mocker, client, settings, min_score, expected
):
    """The minimum score applies to the content keyword search only; 0 is off"""
    settings.VECTOR_SEARCH_CONTENT_KEYWORD_WEIGHT = 0.1
    settings.VECTOR_SEARCH_CONTENT_KEYWORD_MIN_SCORE = min_score

    _, mock_qdrant = _hybrid_search(mocker, client)

    sparse_arm, dense_arm, keyword_arm = mock_qdrant.query_points.call_args.kwargs[
        "prefetch"
    ]
    assert keyword_arm.prefetch[0].score_threshold == expected
    assert keyword_arm.score_threshold is None
    assert sparse_arm.prefetch[0].score_threshold is None
    assert dense_arm.prefetch[0].score_threshold is None


@pytest.mark.parametrize(
    ("setting", "vectors"),
    [
        ("VECTOR_SEARCH_CONTENT_RESCORE_WEIGHT", {"dense": False}),
        ("VECTOR_SEARCH_CONTENT_RESCORE_WEIGHT", {"size": 99999}),
        ("VECTOR_SEARCH_CONTENT_KEYWORD_WEIGHT", {"sparse": False}),
    ],
)
def test_vector_search_skips_configured_arm_without_its_vector(
    mocker, client, settings, setting, vectors
):
    """A server-enabled content arm is dropped until its vector is usable"""
    setattr(settings, setting, 0.5)

    response, mock_qdrant = _hybrid_search(mocker, client, {}, **vectors)

    assert response.status_code == 200
    call_args = mock_qdrant.query_points.call_args.kwargs
    assert isinstance(call_args["query"], models.FusionQuery)
    assert len(call_args["prefetch"]) == 2


@pytest.mark.parametrize(
    ("param", "vectors"),
    [
        ("content_rescore_weight", {"dense": False}),
        ("content_rescore_weight", {"size": 99999}),
        ("content_keyword_weight", {"sparse": False}),
    ],
)
def test_vector_search_rejects_requested_arm_without_its_vector(
    mocker, client, param, vectors
):
    """Asking for a content arm whose vector is missing is a 400, not a 500"""
    response, mock_qdrant = _hybrid_search(mocker, client, {param: 0.5}, **vectors)

    assert response.status_code == 400
    assert list(response.json()) == [param]
    mock_qdrant.query_points.assert_not_called()


def test_vector_search_skips_rescore_for_cloud_inference(mocker, client, settings):
    """Cloud-inference encoders have no content multivector to rescore with"""
    settings.VECTOR_SEARCH_CONTENT_RESCORE_WEIGHT = 0.5
    mocker.patch(
        "vector_search.utils.dense_content_vectors_supported", return_value=False
    )

    response, mock_qdrant = _hybrid_search(mocker, client, {})

    assert response.status_code == 200
    assert len(mock_qdrant.query_points.call_args.kwargs["prefetch"]) == 2


def test_vector_search_checks_content_vectors_once(mocker, client, settings):
    """The collection's content vectors are looked up once, not per search"""
    settings.VECTOR_SEARCH_CONTENT_RESCORE_WEIGHT = 0.5
    mock_qdrant = mocker.AsyncMock()
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)
    mock_search_result = mocker.MagicMock()
    mock_search_result.points = []
    mock_qdrant.query_points.return_value = mock_search_result
    mock_qdrant.count.return_value = models.CountResult(count=1)
    _mock_content_vectors(mocker, mock_qdrant)

    for query in ("first query", "second query"):
        client.get(
            reverse("vector_search:v0:vector_learning_resources_search"),
            data={"q": query, "hybrid_search": True},
        )

    assert mock_qdrant.get_collection.await_count == 1
    assert len(mock_qdrant.query_points.call_args.kwargs["prefetch"]) == 3


@pytest.mark.parametrize("use_group_by", [True, False])
@pytest.mark.django_db(transaction=True)
def test_vector_search_group_by_offset_behavior(
    mocker, client, django_user_model, use_group_by
):
    """
    Test that async_vector_search passes 'offset' to query_points when no
    group_by is provided, and drops 'offset' and calls query_points_groups
    when group_by is provided.
    """
    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )

    mock_group_result = mocker.MagicMock()
    mock_group_result.groups = []
    mock_qdrant.query_points_groups.return_value = mock_group_result

    mock_search_result = mocker.MagicMock()
    mock_search_result.points = []
    mock_qdrant.query_points.return_value = mock_search_result

    mock_qdrant.count.return_value = models.CountResult(count=0)

    mocker.patch("vector_search.views._content_file_vector_hits", return_value=[])

    # Content files endpoint requires authentication
    user = django_user_model.objects.create()
    group, _ = Group.objects.get_or_create(name=GROUP_CONTENT_FILE_CONTENT_VIEWERS)
    group.user_set.add(user)
    client.force_login(user)

    params = {"q": "test query", "offset": 15}
    if use_group_by:
        params["group_by"] = "resource_readable_id"

    client.get(reverse("vector_search:v0:vector_content_files_search"), data=params)

    if use_group_by:
        mock_qdrant.query_points_groups.assert_called_once()
        mock_qdrant.query_points.assert_not_called()
        call_args = mock_qdrant.query_points_groups.call_args.kwargs
        assert "offset" not in call_args
        assert call_args.get("group_by") == "resource_readable_id"
    else:
        mock_qdrant.query_points.assert_called_once()
        mock_qdrant.query_points_groups.assert_not_called()
        call_args = mock_qdrant.query_points.call_args.kwargs
        assert call_args.get("offset") == 15
        assert "group_by" not in call_args


def test_resource_vector_hits_preserves_qdrant_score_order():
    """Results should be returned in the same order as the search_result (qdrant score order)."""
    resources = LearningResourceFactory.create_batch(4)
    resources.append(LearningResourceFactory.create(platform=None))
    # Shuffle to create a non-alphabetical, non-pk order (simulating qdrant ranking)
    shuffled = random.sample(resources, len(resources))

    # Build mock ScoredPoints with readable_ids in the shuffled order
    search_result = [
        MagicMock(
            payload={
                "readable_id": r.readable_id,
                "platform": {"code": r.platform.code} if r.platform else None,
            }
        )
        for r in shuffled
    ]

    result = _resource_vector_hits(search_result)

    expected_readable_ids = [r.readable_id for r in shuffled]
    actual_readable_ids = [r["readable_id"] for r in result]
    assert actual_readable_ids == expected_readable_ids


def test_resource_vector_hits_duplicate_readable_ids_different_platforms():
    """
    Ensure results with duplicate readable_ids but different platform codes
    get aligned or discarded appropriately.
    """
    platform_xpro = LearningResourcePlatformFactory.create(code="xpro")
    platform_ocw = LearningResourcePlatformFactory.create(code="ocw")

    # Create two resources with the SAME readable_id but DIFFERENT platforms
    r_xpro = LearningResourceFactory.create(
        readable_id="duplicate-id", platform=platform_xpro
    )
    r_ocw = LearningResourceFactory.create(
        readable_id="duplicate-id", platform=platform_ocw
    )

    # And a third resource that is completely separate
    r_other = LearningResourceFactory.create(
        readable_id="other-id", platform=platform_ocw
    )

    # Case 1: Search results return only the xpro platform for the duplicate id
    search_result_1 = [
        MagicMock(
            payload={
                "readable_id": "duplicate-id",
                "platform": {"code": "xpro"},
            }
        ),
        MagicMock(
            payload={
                "readable_id": "other-id",
                "platform": {"code": "ocw"},
            }
        ),
    ]

    result_1 = _resource_vector_hits(search_result_1)
    # It should match the xpro resource and the other resource, and discard the OCW resource with "duplicate-id"
    assert len(result_1) == 2
    assert result_1[0]["id"] == r_xpro.id
    assert result_1[0]["platform"]["code"] == "xpro"
    assert result_1[1]["id"] == r_other.id

    # Case 2: Search results return both platforms for the duplicate id
    search_result_2 = [
        MagicMock(
            payload={
                "readable_id": "duplicate-id",
                "platform": {"code": "ocw"},
            }
        ),
        MagicMock(
            payload={
                "readable_id": "duplicate-id",
                "platform": {"code": "xpro"},
            }
        ),
    ]

    result_2 = _resource_vector_hits(search_result_2)
    # It should match and return both in the correct ranking order
    assert len(result_2) == 2
    assert result_2[0]["id"] == r_ocw.id
    assert result_2[0]["platform"]["code"] == "ocw"
    assert r_xpro.id == result_2[1]["id"]
    assert result_2[1]["platform"]["code"] == "xpro"


def test_resource_vector_hits_dedupes_on_database_id():
    """
    A resource whose platform or readable_id changed can have a stale point
    alongside its current one. Both carry the same database id, so they hydrate
    to one result -- the current row, even for the stale hit -- rather than a
    duplicate or a dropped hit.
    """
    resource, other = LearningResourceFactory.create_batch(2)
    search_result = [
        MagicMock(
            payload={
                "id": resource.id,
                "readable_id": "renumbered-readable-id",
                "platform": {"code": "youtube"},
            }
        ),
        MagicMock(
            payload={
                "id": other.id,
                "readable_id": other.readable_id,
                "platform": {"code": other.platform.code},
            }
        ),
        MagicMock(
            payload={
                "id": resource.id,
                "readable_id": resource.readable_id,
                "platform": {"code": resource.platform.code},
            }
        ),
    ]

    result = _resource_vector_hits(search_result)

    assert [hit["id"] for hit in result] == [resource.id, other.id]
    assert result[0]["readable_id"] == resource.readable_id


def test_resource_vector_hits_without_payload_id_falls_back_to_readable_id():
    """
    A point with no database id (e.g. loaded from an external system) is looked
    up by platform:readable_id, and dedupes against a hit for the same row
    that does carry an id.
    """
    resource, other = LearningResourceFactory.create_batch(2)
    search_result = [
        MagicMock(
            payload={
                "readable_id": resource.readable_id,
                "platform": {"code": resource.platform.code},
            }
        ),
        MagicMock(
            payload={
                "readable_id": other.readable_id,
                "platform": {"code": other.platform.code},
            }
        ),
        MagicMock(
            payload={
                "id": resource.id,
                "readable_id": resource.readable_id,
                "platform": {"code": resource.platform.code},
            }
        ),
    ]

    result = _resource_vector_hits(search_result)

    assert [hit["id"] for hit in result] == [resource.id, other.id]


def test_resource_vector_hits_empty():
    """No hits, no query"""
    assert _resource_vector_hits([]) == []


def test_resources_payload_selector_excludes_indexing_fields(settings):
    """The selector should ask for the whole payload minus indexing-only keys"""
    settings.VECTOR_SEARCH_RESOURCES_FROM_PAYLOAD = True
    selector = resources_payload_selector()
    assert isinstance(selector, models.PayloadSelectorExclude)
    assert selector.exclude == RESOURCES_PAYLOAD_EXCLUDE


def test_resources_payload_selector_kill_switch(settings):
    """With payload hits disabled we only fetch the DB hydration lookup fields"""
    settings.VECTOR_SEARCH_RESOURCES_FROM_PAYLOAD = False
    assert resources_payload_selector() == RESOURCES_RETRIEVE_PAYLOAD


def test_resource_payload_hits_preserves_order_and_dedupes():
    """Hits come straight from the payloads, in Qdrant order, deduped by platform:id"""
    search_result = [
        MagicMock(
            payload={
                "readable_id": "course-2",
                "platform": {"code": "ocw"},
                "title": "Second",
            }
        ),
        MagicMock(
            payload={
                "readable_id": "course-1",
                "platform": {"code": "ocw"},
                "title": "First",
            }
        ),
        # same readable_id as the first hit, different platform: kept
        MagicMock(
            payload={
                "readable_id": "course-2",
                "platform": {"code": "xpro"},
                "title": "Second on xpro",
            }
        ),
        # exact duplicate of the first hit: dropped
        MagicMock(
            payload={
                "readable_id": "course-2",
                "platform": {"code": "ocw"},
                "title": "Second",
            }
        ),
        # unusable without a readable_id: dropped
        MagicMock(payload={"platform": {"code": "ocw"}, "title": "No readable id"}),
    ]

    hits = _resource_payload_hits(search_result)

    assert [(hit["readable_id"], hit["platform"]["code"]) for hit in hits] == [
        ("course-2", "ocw"),
        ("course-1", "ocw"),
        ("course-2", "xpro"),
    ]
    assert hits[0]["title"] == "Second"


def test_resource_payload_hits_dedupes_on_database_id():
    """
    Points sharing a database id are the same resource, even when one is a stale
    point left under an old platform/readable_id: only the higher-ranked is kept.
    Points with no id still dedupe on platform:readable_id.
    """
    search_result = [
        MagicMock(
            payload={
                "id": 4767,
                "readable_id": "21T.150+spring_2005",
                "platform": {"code": "ocw"},
            }
        ),
        MagicMock(
            payload={
                "id": 4767,
                "readable_id": "21M.604+spring_2005",
                "platform": {"code": "ocw"},
            }
        ),
        MagicMock(
            payload={"id": 4767, "readable_id": "video-1", "platform": {"code": "yt"}}
        ),
        MagicMock(payload={"readable_id": "external", "platform": {"code": "ocw"}}),
        MagicMock(payload={"readable_id": "external", "platform": {"code": "ocw"}}),
    ]

    hits = _resource_payload_hits(search_result)

    assert [hit["readable_id"] for hit in hits] == [
        "21T.150+spring_2005",
        "external",
    ]


def test_resource_payload_hits_handles_null_platform():
    """A resource indexed without a platform should still produce a hit"""
    hits = _resource_payload_hits(
        [MagicMock(payload={"readable_id": "course-1", "platform": None})]
    )
    assert [hit["readable_id"] for hit in hits] == ["course-1"]


def test_resource_payload_hits_trims_indexing_only_course_number_fields():
    """
    Qdrant payload selectors cannot descend into lists of objects, so the extra
    course number fields the indexing serializer adds are trimmed in Python.
    """
    payload = {
        "readable_id": "course-1",
        "platform": {"code": "ocw"},
        "course": {
            "course_numbers": [
                {
                    "value": "6.006",
                    "listing_type": "Primary",
                    "department": {"department_id": "6"},
                    "primary": True,
                    "sort_coursenum": "06.006",
                }
            ]
        },
    }

    hits = _resource_payload_hits([MagicMock(payload=payload)])

    assert hits[0]["course"]["course_numbers"] == [
        {
            "value": "6.006",
            "listing_type": "Primary",
            "department": {"department_id": "6"},
        }
    ]
    # the payload dict Qdrant handed us is not mutated
    assert "sort_coursenum" in payload["course"]["course_numbers"][0]


@pytest.mark.parametrize(
    "course",
    [None, {}, {"course_numbers": None}],
)
def test_resource_payload_hits_tolerates_missing_course_numbers(course):
    """Non-course resources pass through the course number trim untouched"""
    hits = _resource_payload_hits(
        [MagicMock(payload={"readable_id": "video-1", "course": course})]
    )
    assert hits[0]["course"] == course


def _add_direct_content_files(resource, count=2, **kwargs):
    """
    Attach the direct content files that video/document responses nest.

    ContentFileFactory._create always fills in run or learning_resource, but the
    model's check constraint requires a direct content file to have neither, so
    the foreign key is moved after creation.
    """
    content_files = ContentFileFactory.create_batch(
        count, learning_resource=resource, **kwargs
    )
    ContentFile.objects.filter(id__in=[cf.id for cf in content_files]).update(
        learning_resource=None, direct_learning_resource=resource
    )
    return content_files


def _payload_as_search_sees_it(resource_id):
    """
    Return the indexed payload minus what PayloadSelectorExclude strips,
    i.e. exactly what _resource_payload_hits receives from a search.
    """
    payload = next(iter(serialize_bulk_learning_resources([resource_id])))
    for excluded in RESOURCES_PAYLOAD_EXCLUDE:
        top_level, _, nested = excluded.partition(".")
        if nested:
            if isinstance(payload.get(top_level), dict):
                payload[top_level].pop(nested, None)
        else:
            payload.pop(top_level, None)
    return payload


def test_content_files_is_not_excluded_from_the_payload():
    """
    content_files must stay in the payload: document and video responses declare
    it, and search cards fall back to content_files[0].image_src for the
    thumbnail. Its large text fields are trimmed in Python instead, because a
    Qdrant payload selector cannot descend into a list of objects.
    """
    assert "content_files" not in RESOURCES_PAYLOAD_EXCLUDE


def test_children_is_excluded_from_the_payload():
    """
    Children is no longer serialized, but payloads embedded before it was
    removed still have it until the resource is re-embedded.
    """
    assert "children" in RESOURCES_PAYLOAD_EXCLUDE


@pytest.mark.parametrize(
    ("factory_kwargs", "has_content_files"),
    [
        ({"is_course": True}, False),
        ({"is_video": True}, True),
        ({"resource_type": LearningResourceType.document.name}, True),
    ],
)
def test_resource_payload_hits_matches_hydrated_hits(factory_kwargs, has_content_files):
    """
    The payload path should return what the database hydration path returns,
    modulo the fields the indexing serializer adds on top of the API shape --
    including the nested content_files that document and video responses
    declare.
    """
    resource = LearningResourceFactory.create(**factory_kwargs)
    if has_content_files:
        _add_direct_content_files(
            resource, image_src="https://img.youtube.com/thumb.jpg"
        )

    payload = _payload_as_search_sees_it(resource.id)
    hydrated = _resource_vector_hits(
        [
            MagicMock(
                payload={
                    "readable_id": resource.readable_id,
                    "platform": {
                        "code": resource.platform.code if resource.platform else ""
                    },
                }
            )
        ]
    )
    from_payload = _resource_payload_hits([MagicMock(payload=payload)])

    assert len(from_payload) == 1
    assert set(from_payload[0]) == set(hydrated[0])

    if has_content_files:
        # the nested field must carry the API's shape, not the indexing shape
        assert from_payload[0]["content_files"]
        assert {frozenset(cf) for cf in from_payload[0]["content_files"]} == {
            frozenset(cf) for cf in hydrated[0]["content_files"]
        }


@pytest.mark.parametrize(
    "resource_type",
    [LearningResourceType.video.name, LearningResourceType.document.name],
)
def test_resource_payload_hits_keeps_content_files_thumbnail_fallback(resource_type):
    """
    Search cards use content_files[0].image_src as the thumbnail when the
    resource has no image, so the payload path must keep the nested content
    files -- minus the large text the indexing serializer re-adds.
    """
    payload = {
        "readable_id": f"{resource_type}-1",
        "platform": {"code": "youtube"},
        "resource_type": resource_type,
        "image": None,
        "content_files": [
            {
                "id": 1,
                "key": "lecture.pdf",
                "title": "Lecture",
                "image_src": "https://img.youtube.com/thumb.jpg",
                "content": "the full extracted text, many kilobytes of it",
                "summary": "a generated summary",
                "flashcards": [{"question": "q", "answer": "a"}],
            }
        ],
    }

    hits = _resource_payload_hits([MagicMock(payload=payload)])
    content_file = hits[0]["content_files"][0]

    assert content_file["image_src"] == "https://img.youtube.com/thumb.jpg"
    assert content_file["key"] == "lecture.pdf"
    assert content_file["title"] == "Lecture"
    assert set(CONTENT_FILE_LARGE_FIELDS).isdisjoint(content_file)
    # the payload dict Qdrant handed us is not mutated
    assert "content" in payload["content_files"][0]


@pytest.mark.parametrize("content_files", [None, [], "not-a-list"])
def test_resource_payload_hits_tolerates_odd_content_files(content_files):
    """Resources without nested content files pass through untouched"""
    hits = _resource_payload_hits(
        [MagicMock(payload={"readable_id": "c-1", "content_files": content_files})]
    )
    assert hits[0]["content_files"] == content_files


def _make_facet_hit(count=0, value="test"):
    """Build a minimal mock that looks like a Qdrant FacetHit."""
    hit = MagicMock()
    hit.value = value
    hit.count = count
    return hit


def _make_facet_response(hits):
    """Build a minimal mock that looks like a Qdrant FacetResponse."""
    resp = MagicMock()
    resp.hits = hits
    return resp


def test_async_qdrant_aggregations_empty_keys(mocker):
    """Should return {} immediately without calling Qdrant when aggregation_keys is empty."""
    mock_client = mocker.AsyncMock()
    mocker.patch(
        "vector_search.utils.async_qdrant_client",
        return_value=mock_client,
    )
    result = asyncio.run(async_qdrant_aggregations([], {}))
    assert result == {}
    mock_client.facet.assert_not_called()


def test_async_qdrant_aggregations_unknown_key(mocker):
    """An aggregation key not present in the param map should return an empty list."""
    mock_client = mocker.AsyncMock()
    mocker.patch(
        "vector_search.utils.async_qdrant_client",
        return_value=mock_client,
    )
    result = asyncio.run(
        async_qdrant_aggregations(
            ["nonexistent_field"],
            {},
            collection_name=RESOURCES_COLLECTION_NAME,
        )
    )
    assert result == {"nonexistent_field": []}
    mock_client.facet.assert_not_called()


def test_async_qdrant_aggregations_single_key(mocker):
    """A valid single aggregation key should query Qdrant and return correctly shaped data."""
    mock_client = mocker.AsyncMock()
    mocker.patch(
        "vector_search.utils.async_qdrant_client",
        return_value=mock_client,
    )

    mock_client.facet.return_value = _make_facet_response(
        [
            _make_facet_hit(42, value="course"),
            _make_facet_hit(7, value="podcast"),
        ]
    )

    result = asyncio.run(
        async_qdrant_aggregations(
            ["resource_type"],
            {},
            collection_name=RESOURCES_COLLECTION_NAME,
        )
    )

    assert "resource_type" in result
    hits = result["resource_type"]
    # Should be sorted descending by doc_count
    assert hits[0] == {"key": "course", "doc_count": 42}
    assert hits[1] == {"key": "podcast", "doc_count": 7}

    mock_client.facet.assert_awaited_once()
    call_kwargs = mock_client.facet.call_args.kwargs
    assert call_kwargs["collection_name"] == RESOURCES_COLLECTION_NAME
    assert call_kwargs["key"] == QDRANT_RESOURCE_PARAM_MAP["resource_type"]
    assert call_kwargs["limit"] == 100


def test_async_qdrant_aggregations_multiple_keys(mocker):
    """Multiple valid keys should each issue a concurrent Qdrant facet call."""
    mock_client = mocker.AsyncMock()
    mocker.patch(
        "vector_search.utils.async_qdrant_client",
        return_value=mock_client,
    )

    # Return different data depending on the 'key' kwarg
    def _facet_side_effect(**kwargs):
        if kwargs["key"] == QDRANT_RESOURCE_PARAM_MAP["resource_type"]:
            return _make_facet_response([_make_facet_hit(10, value="course")])
        if kwargs["key"] == QDRANT_RESOURCE_PARAM_MAP["platform"]:
            return _make_facet_response(
                [_make_facet_hit(30, value="ocw"), _make_facet_hit(20, value="edx")]
            )
        return _make_facet_response([])

    mock_client.facet.side_effect = _facet_side_effect

    result = asyncio.run(
        async_qdrant_aggregations(
            ["resource_type", "platform"],
            {},
            collection_name=RESOURCES_COLLECTION_NAME,
        )
    )

    assert set(result.keys()) == {"resource_type", "platform"}
    assert result["resource_type"] == [{"key": "course", "doc_count": 10}]
    # Descending sort
    assert result["platform"][0] == {"key": "ocw", "doc_count": 30}
    assert result["platform"][1] == {"key": "edx", "doc_count": 20}
    assert mock_client.facet.await_count == 2


def test_async_qdrant_aggregations_excludes_own_param_from_filter(mocker):
    """
    When building the per-facet filter, the aggregation key's own param
    must be excluded so that all values for that facet are counted.
    """
    mock_client = mocker.AsyncMock()
    mocker.patch(
        "vector_search.utils.async_qdrant_client",
        return_value=mock_client,
    )
    mock_client.facet.return_value = _make_facet_response([])

    params = {
        "resource_type": ["course"],
        "platform": ["ocw"],
    }

    asyncio.run(
        async_qdrant_aggregations(
            ["resource_type"],
            params,
            collection_name=RESOURCES_COLLECTION_NAME,
        )
    )

    mock_client.facet.assert_awaited_once()
    call_kwargs = mock_client.facet.call_args.kwargs

    # The facet_filter should NOT contain a condition for resource_type
    # (it was stripped out so we get all resource_type facet values),
    # but it SHOULD still filter by platform.
    facet_filter = call_kwargs.get("facet_filter")
    # facet_filter is a qdrant models.Filter with must conditions
    assert facet_filter is not None
    condition_keys = [c.key for c in facet_filter.must if hasattr(c, "key")]
    assert QDRANT_RESOURCE_PARAM_MAP["platform"] in condition_keys
    assert QDRANT_RESOURCE_PARAM_MAP["resource_type"] not in condition_keys


def test_async_qdrant_aggregations_bool_values_lowercased(mocker):
    """Boolean hit values must be returned as lowercase strings ('true'/'false')."""
    mock_client = mocker.AsyncMock()
    mocker.patch(
        "vector_search.utils.async_qdrant_client",
        return_value=mock_client,
    )

    mock_client.facet.return_value = _make_facet_response(
        [
            _make_facet_hit(5, value=True),
            _make_facet_hit(3, value=False),
        ]
    )

    result = asyncio.run(
        async_qdrant_aggregations(
            ["free"],
            {},
            collection_name=RESOURCES_COLLECTION_NAME,
        )
    )

    keys = {hit["key"] for hit in result["free"]}
    assert "true" in keys
    assert "false" in keys
    # Verify no raw booleans slipped through
    assert True not in keys
    assert False not in keys


def test_async_qdrant_aggregations_sorted_by_doc_count_desc(mocker):
    """Results must be sorted by doc_count in descending order."""
    mock_client = mocker.AsyncMock()
    mocker.patch(
        "vector_search.utils.async_qdrant_client",
        return_value=mock_client,
    )

    mock_client.facet.return_value = _make_facet_response(
        [
            _make_facet_hit(5, value="edx"),
            _make_facet_hit(100, value="ocw"),
            _make_facet_hit(20, value="xpro"),
        ]
    )

    result = asyncio.run(
        async_qdrant_aggregations(
            ["platform"],
            {},
            collection_name=RESOURCES_COLLECTION_NAME,
        )
    )

    counts = [hit["doc_count"] for hit in result["platform"]]
    assert counts == sorted(counts, reverse=True)


def test_async_qdrant_aggregations_uses_content_file_param_map(mocker):
    """
    When collection_name is CONTENT_FILES_COLLECTION_NAME the function must
    use QDRANT_CONTENT_FILE_PARAM_MAP to resolve the Qdrant field name.
    """
    mock_client = mocker.AsyncMock()
    mocker.patch(
        "vector_search.utils.async_qdrant_client",
        return_value=mock_client,
    )
    mock_client.facet.return_value = _make_facet_response(
        [_make_facet_hit(8, value=".pdf")]
    )

    result = asyncio.run(
        async_qdrant_aggregations(
            ["file_extension"],
            {},
            collection_name=CONTENT_FILES_COLLECTION_NAME,
        )
    )

    assert "file_extension" in result
    call_kwargs = mock_client.facet.call_args.kwargs
    assert call_kwargs["collection_name"] == CONTENT_FILES_COLLECTION_NAME
    # The Qdrant field for 'file_extension' should come from the content-file map
    assert call_kwargs["key"] == QDRANT_CONTENT_FILE_PARAM_MAP["file_extension"]


def test_custom_score_formula_empty(mocker):
    """
    If there are no score_params for the collection in VECTOR_SEARCH_SCORE_BOOST,
    custom_score_formula must return an empty list.
    """

    mocker.patch("vector_search.utils.VECTOR_SEARCH_SCORE_BOOST", {})
    assert custom_score_formula("non_existent_collection") == []


def test_custom_score_formula_with_boosts(mocker):
    """
    custom_score_formula must boost scores based on VECTOR_SEARCH_SCORE_BOOST,
    as a proportion of each matching point's own score.
    """

    mock_boosts = {
        RESOURCES_COLLECTION_NAME: [
            {"boost": 0.5, "params": {"resource_type": ["course"]}},
            {"boost": 0.2, "params": {"offered_by": ["ocw"]}},
        ]
    }
    mocker.patch("vector_search.utils.VECTOR_SEARCH_SCORE_BOOST", mock_boosts)

    results = custom_score_formula(RESOURCES_COLLECTION_NAME)

    assert len(results) == 2

    # Check first boost expression
    assert isinstance(results[0], models.MultExpression)
    assert results[0].mult[0] == 0.5
    # The second element in mult should be the Filter for resource_type=course
    filter_1 = results[0].mult[1]
    assert isinstance(filter_1, models.Filter)
    assert any(
        isinstance(c, models.FieldCondition)
        and c.key == "resource_type"
        and isinstance(c.match, models.MatchAny)
        and c.match.any == ["course"]
        for c in filter_1.must
    )

    # Check second boost expression
    assert isinstance(results[1], models.MultExpression)
    assert results[1].mult[0] == 0.2
    filter_2 = results[1].mult[1]
    assert isinstance(filter_2, models.Filter)
    assert any(
        isinstance(c, models.FieldCondition)
        and c.key == "offered_by.code"
        and isinstance(c.match, models.MatchAny)
        and c.match.any == ["ocw"]
        for c in filter_2.must
    )

    # each boost multiplies the score rather than adding a fixed amount
    assert results[0].mult[2] == "$score"
    assert results[1].mult[2] == "$score"


def test_custom_score_formula_defaults(mocker):
    """
    If the boost key is missing, custom_score_formula should default the boost amount to 0.
    """

    mock_boosts = {
        RESOURCES_COLLECTION_NAME: [{"params": {"resource_type": ["course"]}}]
    }
    mocker.patch("vector_search.utils.VECTOR_SEARCH_SCORE_BOOST", mock_boosts)

    results = custom_score_formula(RESOURCES_COLLECTION_NAME)

    assert len(results) == 1

    assert isinstance(results[0], models.MultExpression)
    assert results[0].mult[0] == 0
    assert isinstance(results[0].mult[1], models.Filter)

    assert results[0].mult[2] == "$score"


# Payloads for the two sides of the program boost, for the formula evaluator
# below. Only the keys the boost's conditions look at need to be present.
PROGRAM_PAYLOAD = {"resource_type_group": "program"}
COURSE_PAYLOAD = {"resource_type_group": "course"}


def _formula_condition_matches(condition, payload):
    if isinstance(condition, models.IsEmptyCondition):
        return payload.get(condition.is_empty.key) is None
    value = payload.get(condition.key)
    match = condition.match
    if isinstance(match, models.MatchAny):
        return value in match.any
    return value == match.value


def _formula_filter_matches(query_filter, payload):
    return all(
        _formula_condition_matches(condition, payload)
        for condition in query_filter.must or []
    ) and not any(
        _formula_condition_matches(condition, payload)
        for condition in query_filter.must_not or []
    )


def _seconds_between(a, b):
    """Absolute distance between two datetimes, parsed from ISO strings."""
    parse = lambda v: v if isinstance(v, datetime) else datetime.fromisoformat(v)  # noqa: E731
    return abs((parse(a) - parse(b)).total_seconds())


def _score_with_formula(formula_query, score, payload):  # noqa: C901
    """
    Evaluate a FormulaQuery the way Qdrant would, so ranking can be asserted on
    the arithmetic rather than on the formula's shape. `defaults` fill in keys
    the payload is missing or holds null for, as Qdrant does.

    Gaussian decay is handled too, though nothing builds one now, so a
    reintroduced score-damped boost fails on the ranking rather than on an
    unevaluatable expression.
    """
    resolved = dict(payload)
    for key, default in (formula_query.defaults or {}).items():
        if resolved.get(key) is None:
            resolved[key] = default

    def evaluate(expression):  # noqa: PLR0911
        if isinstance(expression, str):
            return score if expression == "$score" else resolved[expression]
        if isinstance(expression, (int, float)):
            return float(expression)
        if isinstance(expression, models.SumExpression):
            return sum(evaluate(part) for part in expression.sum)
        if isinstance(expression, models.MultExpression):
            return math.prod(evaluate(part) for part in expression.mult)
        if isinstance(expression, models.NegExpression):
            return -evaluate(expression.neg)
        if isinstance(expression, models.GaussDecayExpression):
            decay = expression.gauss_decay
            return math.exp(
                math.log(decay.midpoint)
                * ((evaluate(decay.x) - decay.target) / decay.scale) ** 2
            )
        if isinstance(expression, models.LinDecayExpression):
            decay = expression.lin_decay
            distance = _seconds_between(
                resolved[decay.x.datetime_key], decay.target.datetime
            )
            return max(0.0, 1 - (1 - decay.midpoint) * distance / decay.scale)
        if isinstance(expression, models.Filter):
            # A condition scores 1 for a matching point and 0 for every other
            return 1.0 if _formula_filter_matches(expression, resolved) else 0.0
        msg = f"formula evaluator does not handle {expression!r}"
        raise AssertionError(msg)

    return evaluate(formula_query.formula)


@pytest.fixture
def boost_only_formula(settings):
    """Return the shipped formula, penalties off, so only the boost moves."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0
    return score_formula_query(RESOURCES_COLLECTION_NAME)


def test_program_boost_term_is_proportional_to_score(boost_only_formula):
    """The term is `amount * condition * $score`, with nothing damping it."""
    score, boost = boost_only_formula.formula.sum

    assert score == "$score"
    amount, conditions, boosted_score = boost.mult
    assert amount > 0
    assert isinstance(conditions, models.Filter)
    assert boosted_score == "$score"


def test_program_boost_does_not_outrank_a_more_relevant_course(boost_only_formula):
    """
    A weakly matched program must not take the head of the page from a course
    the query matched well. Scores are the production bands for
    q="dance classes from MIT", where the fixed boost put programs first.
    """
    program = _score_with_formula(boost_only_formula, 0.43, PROGRAM_PAYLOAD)
    course = _score_with_formula(boost_only_formula, 0.51, COURSE_PAYLOAD)

    assert program < course


def test_program_boost_still_breaks_near_ties(boost_only_formula):
    """A program that matched as well as a course should still come first."""
    program = _score_with_formula(boost_only_formula, 0.505, PROGRAM_PAYLOAD)
    course = _score_with_formula(boost_only_formula, 0.51, COURSE_PAYLOAD)

    assert program > course


@pytest.mark.parametrize("score", [0.05, 0.3, 0.8, 12.0])
def test_program_boost_is_the_same_proportion_at_every_score(boost_only_formula, score):
    """
    The boost scales with the score rather than decaying around a target. The
    gaussian it replaces gave the most relevant programs almost none of it, and
    collapsed to zero on the BM25-scaled sparse arm (the 12.0 case).
    """
    reference = 0.43
    reference_ratio = (
        _score_with_formula(boost_only_formula, reference, PROGRAM_PAYLOAD) / reference
    )
    ratio = _score_with_formula(boost_only_formula, score, PROGRAM_PAYLOAD) / score

    assert ratio > 1
    assert ratio == pytest.approx(reference_ratio)
    # and nothing at all happens to a point the boost does not match
    assert _score_with_formula(
        boost_only_formula, score, COURSE_PAYLOAD
    ) == pytest.approx(score)


def _penalty_weight(expression):
    """Return the weight a penalty term multiplies by."""
    return expression.neg.mult[0]


def _penalty_ramp(expression):
    """
    Return the `1 - x` factor scaling a penalty by incompleteness or age.
    Located by type, so assertions ignore what else the product carries.
    """
    [ramp] = [
        factor
        for factor in expression.neg.mult
        if isinstance(factor, models.SumExpression)
    ]
    return ramp


def _penalty_decay(expression):
    """Return the decay inside a penalty's age ramp."""
    return _penalty_ramp(expression).sum[1].neg


def _penalty_is_proportional(expression):
    """Whether the penalty is a share of the score rather than a fixed amount."""
    return "$score" in expression.neg.mult


# Payloads taken from production rows for the two resources that swapped places
# in the bug report: an archival OCW course that is the correct answer to
# "dance courses from MIT", and a program that was outranking it.
STALE_COURSE_PAYLOAD = {
    "resource_type_group": "course",
    "completeness": 0.08,
    "resource_age_date": "2003-09-01T00:00:00+00:00",
    "next_start_date": None,
}
UNDATED_PROGRAM_PAYLOAD = {
    "resource_type_group": "program",
    "completeness": 1.0,
    # get_resource_age_date dates courses and learning materials only
    "resource_age_date": None,
    "next_start_date": None,
}
UPCOMING_PROGRAM_PAYLOAD = {**UNDATED_PROGRAM_PAYLOAD, "next_start_date": "2027-01-01"}


@pytest.fixture
def shipped_formula(settings):
    """Return the score formula as shipped, with real weights."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS = 20
    return score_formula_query(RESOURCES_COLLECTION_NAME)


def test_penalties_cannot_outrank_relevance(shipped_formula):
    """
    An old, patchily complete OCW course paid a fixed ~0.1 while an undated,
    complete program paid nothing and took the boost on top -- a bigger swing
    than the topical gap between them. Scores are the production cosines.
    """
    course = _score_with_formula(shipped_formula, 0.6876, STALE_COURSE_PAYLOAD)
    program = _score_with_formula(shipped_formula, 0.4720, UNDATED_PROGRAM_PAYLOAD)

    assert course > program


@pytest.mark.parametrize("score", [0.2, 0.5, 0.9])
def test_penalties_cost_a_bounded_share_of_the_score(shipped_formula, score):
    """
    Both penalties together cost at most the sum of their weights as a fraction
    of the score, so at the shipped weights nothing can be overtaken by a
    resource more than ~11% below it.
    """
    # no content, well past the horizon, nothing coming up
    worst_case = {
        "resource_type_group": "course",
        "completeness": 0.0,
        "resource_age_date": "1990-01-01T00:00:00+00:00",
        "next_start_date": None,
    }
    worst = _score_with_formula(shipped_formula, score, worst_case)

    assert worst == pytest.approx(score * (1 - (0.05 + 0.05)))


def test_staleness_penalty_exempts_a_resource_with_an_upcoming_run(shipped_formula):
    """An upcoming run earns the exemption, not the absence of a date."""
    undated = _score_with_formula(shipped_formula, 0.5, UNDATED_PROGRAM_PAYLOAD)
    upcoming = _score_with_formula(shipped_formula, 0.5, UPCOMING_PROGRAM_PAYLOAD)

    # both are complete programs, so only staleness separates them
    assert upcoming == pytest.approx(0.5 * 1.1)
    assert undated == pytest.approx(0.5 * 1.1 - 0.5 * 0.05)
    assert undated < upcoming


def test_undated_resource_is_not_treated_as_current(shipped_formula):
    """
    An undated resource takes the full penalty, same as one demonstrably past
    the horizon. Defaulting it to `now` exempted every program in the index.
    """
    undated = _score_with_formula(shipped_formula, 0.5, UNDATED_PROGRAM_PAYLOAD)
    ancient = _score_with_formula(
        shipped_formula,
        0.5,
        {**UNDATED_PROGRAM_PAYLOAD, "resource_age_date": "1990-01-01T00:00:00+00:00"},
    )

    assert undated == pytest.approx(ancient)


def test_staleness_penalty_gate_is_on_the_upcoming_run_key(settings):
    """The gate reads next_start_date, the key the payload actually carries."""
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS = 20

    expression = staleness_penalty_expression(
        RESOURCES_COLLECTION_NAME, datetime.now(tz=UTC)
    )

    [gate] = [f for f in expression.neg.mult if isinstance(f, models.Filter)]
    [condition] = gate.must
    assert isinstance(condition, models.IsEmptyCondition)
    assert condition.is_empty.key == NEXT_START_DATE_PAYLOAD_KEY


def test_completeness_penalty_expression(settings):
    """The penalty subtracts weight * (1 - completeness) from the score."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05

    expression = completeness_penalty_expression(RESOURCES_COLLECTION_NAME)

    assert isinstance(expression, models.NegExpression)
    assert _penalty_weight(expression) == 0.05
    # 1 - completeness
    incompleteness = _penalty_ramp(expression)
    assert incompleteness.sum[0] == 1
    assert incompleteness.sum[1].neg == COMPLETENESS_PAYLOAD_KEY
    # a share of the resource's own score, not a fixed number of score units
    assert _penalty_is_proportional(expression)


@pytest.mark.parametrize("weight", [0, None, -1])
def test_completeness_penalty_expression_disabled(settings, weight):
    """A weight of 0, unset, or negative leaves scores alone."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = weight

    assert completeness_penalty_expression(RESOURCES_COLLECTION_NAME) is None


def test_completeness_penalty_expression_other_collections(settings):
    """Only resource payloads carry completeness, so only they are penalized."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05

    assert completeness_penalty_expression(CONTENT_FILES_COLLECTION_NAME) is None


def test_score_formula_query_combines_boosts_and_penalty(mocker, settings):
    """Boosts add to the score and the penalty subtracts from it."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0
    mocker.patch(
        "vector_search.utils.VECTOR_SEARCH_SCORE_BOOST",
        {RESOURCES_COLLECTION_NAME: [{"boost": 0.15, "params": {"free": True}}]},
    )

    formula_query = score_formula_query(RESOURCES_COLLECTION_NAME)

    assert formula_query.defaults == {COMPLETENESS_PAYLOAD_KEY: 1.0}
    score, boost, penalty = formula_query.formula.sum
    assert score == "$score"
    assert isinstance(boost, models.MultExpression)
    assert penalty == completeness_penalty_expression(RESOURCES_COLLECTION_NAME)


def test_score_formula_query_penalty_only(mocker, settings):
    """With no boosts configured the formula is the score minus the penalty."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0
    mocker.patch("vector_search.utils.VECTOR_SEARCH_SCORE_BOOST", {})

    formula_query = score_formula_query(RESOURCES_COLLECTION_NAME)

    score, penalty = formula_query.formula.sum
    assert score == "$score"
    assert penalty == completeness_penalty_expression(RESOURCES_COLLECTION_NAME)


def test_score_formula_query_boosts_only(mocker, settings):
    """With the penalty disabled the formula keeps the boosts and no defaults."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0
    mocker.patch(
        "vector_search.utils.VECTOR_SEARCH_SCORE_BOOST",
        {RESOURCES_COLLECTION_NAME: [{"boost": 0.15, "params": {"free": True}}]},
    )

    formula_query = score_formula_query(RESOURCES_COLLECTION_NAME)

    assert not formula_query.defaults
    score, boost = formula_query.formula.sum
    assert score == "$score"
    assert isinstance(boost, models.MultExpression)


def test_staleness_penalty_expression(settings):
    """The penalty decays linearly over resource_age_date, from now."""
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS = 20
    now = datetime(2026, 1, 1, tzinfo=UTC)

    expression = staleness_penalty_expression(RESOURCES_COLLECTION_NAME, now)

    assert isinstance(expression, models.NegExpression)
    assert _penalty_weight(expression) == 0.05
    # 1 - decay
    assert _penalty_ramp(expression).sum[0] == 1
    assert _penalty_is_proportional(expression)
    decay = _penalty_decay(expression).lin_decay
    assert decay.x.datetime_key == RESOURCE_AGE_DATE_PAYLOAD_KEY
    assert decay.target.datetime == now.isoformat()
    # Qdrant rejects a midpoint of 0, so the horizon is expressed as the default
    # midpoint over half the scale -- the same line, bottoming out at the horizon
    # rather than halfway to it.
    assert decay.scale == 20 * SECONDS_PER_YEAR / 2
    assert decay.midpoint == 0.5
    assert 0 < decay.midpoint < 1


@pytest.mark.parametrize("age_years", [0, 5, 20, 40])
def test_staleness_penalty_ramps_linearly_to_the_horizon(settings, age_years):
    """
    The emitted decay params subtract weight * age / horizon, saturating at the
    weight once a resource is at least a horizon old.
    """
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS = 20
    now = datetime(2026, 1, 1, tzinfo=UTC)

    expression = staleness_penalty_expression(RESOURCES_COLLECTION_NAME, now)
    weight = _penalty_weight(expression)
    decay_params = _penalty_decay(expression).lin_decay

    # Qdrant's linear decay, evaluated for a resource of this age
    age_seconds = age_years * SECONDS_PER_YEAR
    decay = max(0, 1 - (1 - decay_params.midpoint) * age_seconds / decay_params.scale)
    penalty = weight * (1 - decay)

    assert penalty == pytest.approx(0.05 * min(age_years / 20, 1))


@pytest.mark.parametrize("weight", [0, None, -1])
def test_staleness_penalty_expression_disabled(settings, weight):
    """A weight of 0, unset, or negative leaves scores alone."""
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = weight

    assert (
        staleness_penalty_expression(RESOURCES_COLLECTION_NAME, datetime.now(tz=UTC))
        is None
    )


@pytest.mark.parametrize("horizon_years", [0, None, -1])
def test_staleness_penalty_expression_without_horizon(settings, horizon_years):
    """A horizon of 0, unset, or negative has no ramp to penalize along."""
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS = horizon_years

    assert (
        staleness_penalty_expression(RESOURCES_COLLECTION_NAME, datetime.now(tz=UTC))
        is None
    )


def test_staleness_penalty_expression_other_collections(settings):
    """Only resource payloads carry an age date, so only they are penalized."""
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05

    assert (
        staleness_penalty_expression(
            CONTENT_FILES_COLLECTION_NAME, datetime.now(tz=UTC)
        )
        is None
    )


def test_score_formula_query_combines_both_penalties(mocker, settings):
    """Incompleteness and staleness both subtract from the score."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS = 20
    mocker.patch("vector_search.utils.VECTOR_SEARCH_SCORE_BOOST", {})
    now = datetime(2026, 1, 1, tzinfo=UTC)

    with freeze_time(now):
        formula_query = score_formula_query(RESOURCES_COLLECTION_NAME)

    score, completeness_penalty, staleness = formula_query.formula.sum
    assert score == "$score"
    assert completeness_penalty == completeness_penalty_expression(
        RESOURCES_COLLECTION_NAME
    )
    assert staleness == staleness_penalty_expression(RESOURCES_COLLECTION_NAME, now)
    # An undated resource is aged from the horizon, so it takes the full
    # penalty; the current ones are exempted by the upcoming-run condition.
    assert formula_query.defaults == {
        COMPLETENESS_PAYLOAD_KEY: 1.0,
        RESOURCE_AGE_DATE_PAYLOAD_KEY: (
            now - timedelta(seconds=20 * SECONDS_PER_YEAR)
        ).isoformat(),
    }


def test_score_formula_query_staleness_penalty_only(mocker, settings):
    """With incompleteness disabled, only the age date needs a default."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    mocker.patch("vector_search.utils.VECTOR_SEARCH_SCORE_BOOST", {})

    formula_query = score_formula_query(RESOURCES_COLLECTION_NAME)

    assert list(formula_query.defaults) == [RESOURCE_AGE_DATE_PAYLOAD_KEY]
    score, staleness = formula_query.formula.sum
    assert score == "$score"
    assert isinstance(_penalty_decay(staleness), models.LinDecayExpression)


def test_score_formula_query_nothing_to_apply(mocker, settings):
    """Nothing to boost and nothing to penalize means no rescoring stage."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    mocker.patch("vector_search.utils.VECTOR_SEARCH_SCORE_BOOST", {})

    assert score_formula_query(CONTENT_FILES_COLLECTION_NAME) is None


@pytest.mark.django_db
def test_best_run_ids_for_resources_non_test_mode():
    """A normal course resolves to only its best run's run_id."""
    from datetime import timedelta

    from django.utils import timezone

    from vector_search.utils import best_run_ids_for_resources

    course = LearningResourceFactory.create(is_course=True, test_mode=False)
    course.runs.all().delete()
    LearningResourceRunFactory.create(
        learning_resource=course,
        run_id="OLD_RUN",
        published=True,
        start_date=timezone.now() - timedelta(days=60),
        enrollment_start=None,
        enrollment_end=None,
        end_date=None,
    )
    best = LearningResourceRunFactory.create(
        learning_resource=course,
        run_id="NEW_RUN",
        published=True,
        start_date=timezone.now() - timedelta(days=10),
        enrollment_start=None,
        enrollment_end=None,
        end_date=None,
    )
    # best_run falls back to the latest start_date among published runs
    assert course.best_run.run_id == best.run_id

    run_ids = best_run_ids_for_resources([course.readable_id])

    assert run_ids == [best.run_id]


@pytest.mark.django_db
def test_best_run_ids_for_resources_test_mode_returns_all_published():
    """A test_mode course resolves to every published run_id."""
    from vector_search.utils import best_run_ids_for_resources

    course = LearningResourceFactory.create(is_course=True, test_mode=True)
    course.runs.all().delete()
    run_a = LearningResourceRunFactory.create(
        learning_resource=course, run_id="RUN_A", published=True
    )
    run_b = LearningResourceRunFactory.create(
        learning_resource=course, run_id="RUN_B", published=True
    )
    LearningResourceRunFactory.create(
        learning_resource=course, run_id="RUN_UNPUB", published=False
    )

    run_ids = best_run_ids_for_resources([course.readable_id])

    assert set(run_ids) == {run_a.run_id, run_b.run_id}


@pytest.mark.django_db
def test_best_run_ids_for_resources_union_across_resources():
    """Multiple resources yield the union of their resolved run_ids."""
    from datetime import timedelta

    from django.utils import timezone

    from vector_search.utils import best_run_ids_for_resources

    course1 = LearningResourceFactory.create(is_course=True, test_mode=False)
    course1.runs.all().delete()
    best1 = LearningResourceRunFactory.create(
        learning_resource=course1,
        run_id="C1_BEST",
        published=True,
        start_date=timezone.now() - timedelta(days=10),
        enrollment_start=None,
        enrollment_end=None,
        end_date=None,
    )
    course2 = LearningResourceFactory.create(is_course=True, test_mode=False)
    course2.runs.all().delete()
    best2 = LearningResourceRunFactory.create(
        learning_resource=course2,
        run_id="C2_BEST",
        published=True,
        start_date=timezone.now() - timedelta(days=10),
        enrollment_start=None,
        enrollment_end=None,
        end_date=None,
    )

    run_ids = best_run_ids_for_resources([course1.readable_id, course2.readable_id])

    assert set(run_ids) == {best1.run_id, best2.run_id}


@pytest.mark.django_db
def test_best_run_ids_for_resources_no_published_run():
    """A course with no published run contributes nothing (no error)."""
    from vector_search.utils import best_run_ids_for_resources

    course = LearningResourceFactory.create(is_course=True, test_mode=False)
    course.runs.all().delete()
    LearningResourceRunFactory.create(
        learning_resource=course, run_id="UNPUB", published=False
    )

    assert best_run_ids_for_resources([course.readable_id]) == []


def test_ensure_qdrant_collections_runs_once(mocker):
    create = mocker.patch("vector_search.utils.create_qdrant_collections")
    vs_utils.ensure_qdrant_collections()
    vs_utils.ensure_qdrant_collections()
    create.assert_called_once_with(force_recreate=False)


def test_embed_learning_resources_uses_collection_guard(mocker):
    """embed_learning_resources delegates collection-ensuring to the guard
    (not a direct create_qdrant_collections call).
    """
    ensure = mocker.patch("vector_search.utils.ensure_qdrant_collections")
    mocker.patch("vector_search.utils.qdrant_client")
    mocker.patch("vector_search.utils.serialize_bulk_content_files", return_value=[])
    vs_utils.embed_learning_resources([1], CONTENT_FILE_TYPE, overwrite=True)
    ensure.assert_called_once()


@pytest.mark.django_db
def test_check_missing_content_file_ids_not_in_db(mocker):
    """An edx_module_id with no ContentFile row is logged not_in_db."""
    absent_id = "block-v1:MITx+6.00x+2T2020+type@problem+block@absent"
    mock_log = mocker.patch("vector_search.utils.log_missing_content_file")
    mock_client = mocker.AsyncMock()
    mock_client.count = mocker.AsyncMock(return_value=CountResult(count=5))
    mocker.patch("vector_search.utils.async_qdrant_client", return_value=mock_client)

    async_to_sync(check_missing_content_file_ids)(
        [absent_id], CONTENT_FILES_COLLECTION_NAME
    )

    mock_log.assert_called_once_with(
        absent_id, reason="not_in_db", source="vector_content_files_search"
    )
    mock_client.count.assert_not_called()


@pytest.mark.django_db
def test_check_missing_content_file_ids_trims_edge_whitespace(mocker):
    """Edge whitespace is trimmed before probing, and the trimmed id is logged."""
    absent_id = "block-v1:MITx+6.00x+2T2020+type@problem+block@absent"
    mock_log = mocker.patch("vector_search.utils.log_missing_content_file")
    mock_client = mocker.AsyncMock()
    mock_client.count = mocker.AsyncMock(return_value=CountResult(count=5))
    mocker.patch("vector_search.utils.async_qdrant_client", return_value=mock_client)

    async_to_sync(check_missing_content_file_ids)(
        [f" {absent_id} "], CONTENT_FILES_COLLECTION_NAME
    )

    mock_log.assert_called_once_with(
        absent_id, reason="not_in_db", source="vector_content_files_search"
    )


@pytest.mark.django_db
def test_check_missing_content_file_ids_not_in_index(mocker):
    """An edx_module_id present in the DB but with zero Qdrant points -> not_in_index."""
    present_id = "block-v1:MITx+6.00x+2T2020+type@problem+block@present"
    ContentFileFactory.create(edx_module_id=present_id)
    mock_log = mocker.patch("vector_search.utils.log_missing_content_file")
    mock_client = mocker.AsyncMock()
    mock_client.count = mocker.AsyncMock(return_value=CountResult(count=0))
    mocker.patch("vector_search.utils.async_qdrant_client", return_value=mock_client)

    async_to_sync(check_missing_content_file_ids)(
        [present_id], CONTENT_FILES_COLLECTION_NAME
    )

    mock_log.assert_called_once_with(
        present_id, reason="not_in_index", source="vector_content_files_search"
    )
    assert mock_client.count.call_args.kwargs["exact"] is True


@pytest.mark.django_db
def test_check_missing_content_file_ids_present_and_indexed_silent(mocker):
    """An id present in DB and present in Qdrant logs nothing."""
    present_id = "block-v1:MITx+6.00x+2T2020+type@problem+block@ok"
    ContentFileFactory.create(edx_module_id=present_id)
    mock_log = mocker.patch("vector_search.utils.log_missing_content_file")
    mock_client = mocker.AsyncMock()
    mock_client.count = mocker.AsyncMock(return_value=CountResult(count=3))
    mocker.patch("vector_search.utils.async_qdrant_client", return_value=mock_client)

    async_to_sync(check_missing_content_file_ids)(
        [present_id], CONTENT_FILES_COLLECTION_NAME
    )

    mock_log.assert_not_called()


@pytest.mark.django_db
def test_check_missing_content_file_ids_skips_unimportant_block_types(mocker):
    """Unimportant block types are filtered out before any DB or Qdrant probe."""
    mock_present = mocker.patch("vector_search.utils.present_edx_module_ids")
    mock_log = mocker.patch("vector_search.utils.log_missing_content_file")
    mock_client = mocker.AsyncMock()
    mock_client.count = mocker.AsyncMock(return_value=CountResult(count=0))
    mocker.patch("vector_search.utils.async_qdrant_client", return_value=mock_client)

    async_to_sync(check_missing_content_file_ids)(
        [
            "block-v1:MITx+6.00x+2T2020+type@discussion+block@abc",
            "does-not-exist",
        ],
        CONTENT_FILES_COLLECTION_NAME,
    )

    mock_present.assert_not_called()
    mock_client.count.assert_not_called()
    mock_log.assert_not_called()


@pytest.mark.parametrize("direction", [models.Direction.ASC, models.Direction.DESC])
def test_order_by_query_nullable_key_orders_by_formula(direction):
    """
    A key a point can have no value for is ordered by a formula, so those points
    are ordered last instead of dropped from the results by order_by
    """
    query = order_by_query(
        models.OrderBy(key="next_start_date", direction=direction),
        RESOURCES_COLLECTION_NAME,
    )

    assert isinstance(query, models.FormulaQuery)
    assert query.defaults == {
        "next_start_date": ORDER_BY_MISSING_VALUE[models.PayloadSchemaType.DATETIME][
            direction
        ]
    }
    if direction == models.Direction.DESC:
        # a higher score ranks first, so descending is the score's own direction
        assert query.formula == models.DatetimeKeyExpression(
            datetime_key="next_start_date"
        )
    else:
        assert query.formula == models.NegExpression(
            neg=models.DatetimeKeyExpression(datetime_key="next_start_date")
        )


@pytest.mark.parametrize("direction", [models.Direction.ASC, models.Direction.DESC])
def test_order_by_query_nullable_key_orders_missing_last(direction):
    """
    Run the formula for real: whichever direction is asked for, the point with
    no date lands last rather than first or nowhere.

    The in-memory client raises on a payload holding an explicit
    `"next_start_date": None`, so only the missing-key case is covered here.
    Real Qdrant orders a null value and an absent key the same way.
    """
    dated_first = "2026-01-01T00:00:00Z"
    dated_second = "2027-01-01T00:00:00Z"
    vector = [0.1, 0.2]
    client = QdrantClient(":memory:")
    client.create_collection(
        "test",
        vectors_config=models.VectorParams(
            size=len(vector), distance=models.Distance.COSINE
        ),
    )
    # No payload index: the local client ignores them, and the formula reads the
    # payload value directly rather than walking an index the way order_by does.
    client.upsert(
        "test",
        [
            PointStruct(id=0, vector=vector, payload={"next_start_date": dated_first}),
            PointStruct(id=1, vector=vector, payload={"next_start_date": dated_second}),
            PointStruct(id=2, vector=vector, payload={}),
        ],
    )

    points = client.query_points(
        "test",
        prefetch=[models.Prefetch(query=vector, limit=10)],
        query=order_by_query(
            models.OrderBy(key="next_start_date", direction=direction),
            RESOURCES_COLLECTION_NAME,
        ),
        limit=10,
    ).points

    assert [point.id for point in points] == (
        [0, 1, 2] if direction == models.Direction.ASC else [1, 0, 2]
    )


@pytest.mark.parametrize("direction", [models.Direction.ASC, models.Direction.DESC])
def test_order_by_query_featured_rank_orders_by_formula(direction):
    """featured_rank is a nullable float, read straight off the payload"""
    query = order_by_query(
        models.OrderBy(key="featured_rank", direction=direction),
        RESOURCES_COLLECTION_NAME,
    )

    assert isinstance(query, models.FormulaQuery)
    assert query.defaults == {
        "featured_rank": ORDER_BY_MISSING_VALUE[models.PayloadSchemaType.FLOAT][
            direction
        ]
    }
    if direction == models.Direction.DESC:
        assert query.formula == "featured_rank"
    else:
        assert query.formula == models.NegExpression(neg="featured_rank")


@pytest.mark.parametrize("direction", [models.Direction.ASC, models.Direction.DESC])
def test_order_by_query_featured_rank_orders_missing_last(direction):
    """Run the formula for real: resources that are not featured land last"""
    vector = [0.1, 0.2]
    client = QdrantClient(":memory:")
    client.create_collection(
        "test",
        vectors_config=models.VectorParams(
            size=len(vector), distance=models.Distance.COSINE
        ),
    )
    client.upsert(
        "test",
        [
            PointStruct(id=0, vector=vector, payload={"featured_rank": 0.3}),
            PointStruct(id=1, vector=vector, payload={"featured_rank": 1.7}),
            PointStruct(id=2, vector=vector, payload={}),
        ],
    )

    points = client.query_points(
        "test",
        prefetch=[models.Prefetch(query=vector, limit=10)],
        query=order_by_query(
            models.OrderBy(key="featured_rank", direction=direction),
            RESOURCES_COLLECTION_NAME,
        ),
        limit=10,
    ).points

    assert [point.id for point in points] == (
        [0, 1, 2] if direction == models.Direction.ASC else [1, 0, 2]
    )


def test_update_featured_ranks(mocker):
    """
    Featured points get their new rank, points no longer featured lose theirs,
    and a featured resource with no point yet is not an error
    """
    vector = [0.1, 0.2]
    client = QdrantClient(":memory:")
    client.create_collection(
        RESOURCES_COLLECTION_NAME,
        vectors_config=models.VectorParams(
            size=len(vector), distance=models.Distance.COSINE
        ),
    )
    mocker.patch("vector_search.utils.qdrant_client", return_value=client)
    still_featured, no_longer_featured, never_featured, not_embedded = (
        LearningResourceFactory.create_batch(4)
    )

    def point_id(resource):
        return vector_point_id(
            vector_point_key(
                {
                    "platform": {"code": resource.platform.code},
                    "readable_id": resource.readable_id,
                }
            )
        )

    client.upsert(
        RESOURCES_COLLECTION_NAME,
        [
            PointStruct(
                id=point_id(still_featured),
                vector=vector,
                payload={"featured_rank": 5.2},
            ),
            PointStruct(
                id=point_id(no_longer_featured),
                vector=vector,
                payload={"featured_rank": 0.7},
            ),
            PointStruct(
                id=point_id(never_featured),
                vector=vector,
                payload={"featured_rank": None},
            ),
        ],
    )

    update_featured_ranks({still_featured: 0.4, not_embedded: 1.1})

    payloads = {
        point.id: point.payload
        for point in client.retrieve(
            RESOURCES_COLLECTION_NAME,
            ids=[
                point_id(still_featured),
                point_id(no_longer_featured),
                point_id(never_featured),
            ],
        )
    }
    assert payloads[point_id(still_featured)] == {"featured_rank": 0.4}
    assert payloads[point_id(no_longer_featured)] == {}
    assert payloads[point_id(never_featured)] == {"featured_rank": None}
    assert client.count(RESOURCES_COLLECTION_NAME).count == 3


def test_update_featured_ranks_none_featured(mocker):
    """With nothing featured, every rank is dropped"""
    vector = [0.1, 0.2]
    client = QdrantClient(":memory:")
    client.create_collection(
        RESOURCES_COLLECTION_NAME,
        vectors_config=models.VectorParams(
            size=len(vector), distance=models.Distance.COSINE
        ),
    )
    mocker.patch("vector_search.utils.qdrant_client", return_value=client)
    client.upsert(
        RESOURCES_COLLECTION_NAME,
        [PointStruct(id=0, vector=vector, payload={"featured_rank": 0.7})],
    )

    update_featured_ranks({})

    assert client.retrieve(RESOURCES_COLLECTION_NAME, ids=[0])[0].payload == {}


@pytest.mark.parametrize("key", ["views", "created_on"])
def test_order_by_query_keeps_order_by_for_keys_always_present(key):
    """Keys on every payload keep the exact ordering order_by gives them"""
    order_by = models.OrderBy(key=key, direction=models.Direction.DESC)

    assert order_by_query(order_by, RESOURCES_COLLECTION_NAME) == models.OrderByQuery(
        order_by=order_by
    )


def test_order_by_query_keeps_order_by_for_other_collections():
    """Only the resources collection carries next_start_date"""
    order_by = models.OrderBy(key="next_start_date", direction=models.Direction.ASC)

    assert order_by_query(
        order_by, CONTENT_FILES_COLLECTION_NAME
    ) == models.OrderByQuery(order_by=order_by)


# Rendered in a subprocess by test_resource_embedding_checksum_is_process_stable.
# Reads a serialized resource document as JSON on stdin, writes the rendered
# markdown and its embedding checksum as JSON on stdout. Kept free of database
# and network access so it needs nothing but django.setup().
_CHECKSUM_PROBE = """
import json, os, sys

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "main.settings")
import django

django.setup()

from learning_resources.serializers import LearningResourceMetadataDisplaySerializer
from vector_search.utils import resource_embedding_checksum

document = json.load(sys.stdin)
markdown = LearningResourceMetadataDisplaySerializer(document).render_markdown()
sys.stdout.write(
    json.dumps(
        {"checksum": resource_embedding_checksum(markdown), "markdown": markdown}
    )
)
"""

# Multiple runs contributing overlapping instructors, languages and levels, so
# every field that de-duplicates through a set has more than one element to
# order. A course (not a program) keeps get_program_courses off the database.
_CHECKSUM_PROBE_DOCUMENT = {
    "readable_id": "course-v1:MITxT+6.3710.5x",
    "resource_type": LearningResourceType.course.name,
    "title": "Probability: Multiple Random Variables",
    "description": "Discrete and continuous random variables.",
    "url": "https://example.edu/6.3710.5x",
    "free": True,
    "professional": False,
    "certification_type": {"code": "completion", "name": "Certificate of Completion"},
    "prices": ["0.00"],
    "topics": [{"name": "Mathematics"}, {"name": "Data Science"}],
    "departments": [
        {"name": "Electrical Engineering", "school": {"name": "Engineering"}}
    ],
    "platform": {"name": "edX"},
    "offered_by": {"name": "MITx"},
    "delivery": [{"code": "online", "name": "Online"}],
    "availability": "dated",
    "runs": [
        {
            "run_id": 1,
            "start_date": "2024-02-01T00:00:00Z",
            "languages": ["en-us", "es-es"],
            "level": [{"name": "Advanced"}, {"name": "Graduate"}],
            "delivery": [{"code": "online", "name": "Online"}],
            "resource_prices": [{"currency": "USD", "amount": "0.00"}],
            "prices": ["0.00"],
            "instructors": [
                {"full_name": "Devavrat Shah"},
                {"full_name": "John Tsitsiklis"},
                {"full_name": "Yury Polyanskiy"},
            ],
        },
        {
            "run_id": 2,
            "start_date": "2024-09-01T00:00:00Z",
            "languages": ["fr-fr", "zh-cn", "en-us"],
            "level": [{"name": "Undergraduate"}, {"name": "Advanced"}],
            "delivery": [{"code": "online", "name": "Online"}],
            "resource_prices": [{"currency": "USD", "amount": "0.00"}],
            "prices": ["0.00"],
            "instructors": [
                {"full_name": "Patrick Jaillet"},
                {"full_name": "Guy Bresler"},
                {"full_name": "Devavrat Shah"},
            ],
        },
    ],
}

# Enough seeds that an accidental set ordering is very unlikely to match sorted
# order in all of them (five instructors order 120 ways).
_CHECKSUM_PROBE_HASH_SEEDS = ("1", "2", "3", "4")


def _render_checksum_probe(hash_seed):
    """Render the probe document in a subprocess under the given hash seed"""
    completed = subprocess.run(  # noqa: S603
        [sys.executable, "-c", _CHECKSUM_PROBE],
        input=json.dumps(_CHECKSUM_PROBE_DOCUMENT),
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PYTHONHASHSEED": hash_seed},
    )
    if completed.returncode != 0:
        pytest.fail(
            f"checksum probe failed under PYTHONHASHSEED={hash_seed}:\n"
            f"{completed.stderr[-2000:]}"
        )
    return json.loads(completed.stdout)


def test_resource_embedding_checksum_is_process_stable():
    """
    The same resource must checksum identically in every process.

    resource_embedding_checksum is the resource's embedding identity: the embed
    gate re-embeds whenever the stored checksum differs from the one computed
    now. Anything in the rendered document ordered by a set makes that identity
    depend on the interpreter's hash seed, so every celery pod computes a
    different checksum for the same resource and they re-embed each other's
    work on every scheduled run -- real spend, and invisible locally because
    prefork workers share their parent's seed.

    Rendering in subprocesses is what gives the seeds a chance to differ; a
    single process would render identically all day with the bug present.
    """
    # Each probe pays for its own django.setup(); run them concurrently so the
    # test costs one startup rather than four.
    with ThreadPoolExecutor(max_workers=len(_CHECKSUM_PROBE_HASH_SEEDS)) as pool:
        renders = list(pool.map(_render_checksum_probe, _CHECKSUM_PROBE_HASH_SEEDS))

    baseline = renders[0]
    for seed, render in zip(_CHECKSUM_PROBE_HASH_SEEDS[1:], renders[1:]):
        assert render["markdown"] == baseline["markdown"], (
            f"rendered document differs under PYTHONHASHSEED={seed}; sort the "
            "field that changed order (see get_instructors)\n"
            + "\n".join(
                difflib.unified_diff(
                    baseline["markdown"].splitlines(),
                    render["markdown"].splitlines(),
                    fromfile=f"seed={_CHECKSUM_PROBE_HASH_SEEDS[0]}",
                    tofile=f"seed={seed}",
                    lineterm="",
                )
            )
        )
        assert render["checksum"] == baseline["checksum"]


def test_custom_score_formula_boost_override(mocker):
    """A boost override replaces the configured amount for that entry only."""
    mock_boosts = {
        RESOURCES_COLLECTION_NAME: [
            {
                "name": PROGRAM_SCORE_BOOST_NAME,
                "boost": 0.15,
                "params": {"resource_type_group": ["program"]},
            },
            {"name": "free", "boost": 0.2, "params": {"free": True}},
        ]
    }
    mocker.patch("vector_search.utils.VECTOR_SEARCH_SCORE_BOOST", mock_boosts)

    program, free = custom_score_formula(
        RESOURCES_COLLECTION_NAME,
        boost_overrides={PROGRAM_SCORE_BOOST_NAME: 0.5},
    )

    assert program.mult[0] == 0.5
    assert free.mult[0] == 0.2


@pytest.mark.parametrize("override", [0, 0.5])
def test_custom_score_formula_boost_override_zero(mocker, override):
    """An override of 0 zeroes the boost rather than falling back to config."""
    mocker.patch(
        "vector_search.utils.VECTOR_SEARCH_SCORE_BOOST",
        {
            RESOURCES_COLLECTION_NAME: [
                {
                    "name": PROGRAM_SCORE_BOOST_NAME,
                    "boost": 0.15,
                    "params": {"resource_type_group": ["program"]},
                }
            ]
        },
    )

    boosts = custom_score_formula(
        RESOURCES_COLLECTION_NAME,
        boost_overrides={PROGRAM_SCORE_BOOST_NAME: override},
    )

    assert boosts[0].mult[0] == override


def test_custom_score_formula_unnamed_boost_not_overridden(mocker):
    """An entry with no name keeps its configured amount."""
    mocker.patch(
        "vector_search.utils.VECTOR_SEARCH_SCORE_BOOST",
        {RESOURCES_COLLECTION_NAME: [{"boost": 0.15, "params": {"free": True}}]},
    )

    boosts = custom_score_formula(
        RESOURCES_COLLECTION_NAME,
        boost_overrides={PROGRAM_SCORE_BOOST_NAME: 0.5, None: 0.9},
    )

    assert boosts[0].mult[0] == 0.15


def test_completeness_penalty_expression_weight_override(settings):
    """An explicit weight overrides the setting."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05

    expression = completeness_penalty_expression(RESOURCES_COLLECTION_NAME, weight=0.2)

    assert _penalty_weight(expression) == 0.2


@pytest.mark.parametrize("weight", [0, -1])
def test_completeness_penalty_expression_override_disables(settings, weight):
    """A weight of 0 or negative disables an otherwise configured penalty."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05

    assert (
        completeness_penalty_expression(RESOURCES_COLLECTION_NAME, weight=weight)
        is None
    )


def test_staleness_penalty_expression_weight_override(settings):
    """An explicit weight overrides the setting."""
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS = 20

    expression = staleness_penalty_expression(
        RESOURCES_COLLECTION_NAME, datetime.now(tz=UTC), weight=0.2
    )

    assert _penalty_weight(expression) == 0.2


@pytest.mark.parametrize("weight", [0, -1])
def test_staleness_penalty_expression_override_disables(settings, weight):
    """A weight of 0 or negative disables an otherwise configured penalty."""
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05

    assert (
        staleness_penalty_expression(
            RESOURCES_COLLECTION_NAME, datetime.now(tz=UTC), weight=weight
        )
        is None
    )


def test_score_formula_query_applies_overrides(mocker, settings):
    """Every weight in the formula can be overridden per request."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS = 20
    mocker.patch(
        "vector_search.utils.VECTOR_SEARCH_SCORE_BOOST",
        {
            RESOURCES_COLLECTION_NAME: [
                {
                    "name": PROGRAM_SCORE_BOOST_NAME,
                    "boost": 0.15,
                    "params": {"resource_type_group": ["program"]},
                }
            ]
        },
    )

    formula_query = score_formula_query(
        RESOURCES_COLLECTION_NAME,
        program_boost=0.4,
        completeness_penalty=0.1,
        staleness_penalty=0.2,
    )

    score, boost, completeness, staleness = formula_query.formula.sum
    assert score == "$score"
    assert boost.mult[0] == 0.4
    assert _penalty_weight(completeness) == 0.1
    assert _penalty_weight(staleness) == 0.2


def test_score_formula_query_overrides_can_disable_penalties(mocker, settings):
    """Zeroed penalties drop out of the formula, defaults included."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    mocker.patch("vector_search.utils.VECTOR_SEARCH_SCORE_BOOST", {})

    formula_query = score_formula_query(
        RESOURCES_COLLECTION_NAME,
        completeness_penalty=0,
        staleness_penalty=0,
    )

    assert formula_query is None


def test_score_formula_overrides():
    """Only the score formula weights are pulled out of the request params."""
    assert score_formula_overrides(
        {
            "q": "test",
            "program_boost": 0.4,
            "staleness_penalty": 0.2,
            "score_cutoff": 0.1,
        }
    ) == {
        "program_boost": 0.4,
        "staleness_penalty": 0.2,
        "staleness_horizon_years": None,
        "completeness_penalty": None,
    }


def test_staleness_penalty_expression_horizon_override(settings):
    """An explicit horizon overrides the setting's ramp length."""
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS = 20

    expression = staleness_penalty_expression(
        RESOURCES_COLLECTION_NAME, datetime.now(tz=UTC), horizon_years=5
    )

    decay = _penalty_decay(expression).lin_decay
    # half the horizon at the default midpoint -- see staleness_penalty_expression
    assert decay.scale == 5 * SECONDS_PER_YEAR / 2


@pytest.mark.parametrize("horizon_years", [0, -1])
def test_staleness_penalty_expression_horizon_override_disables(
    settings, horizon_years
):
    """A horizon of 0 or negative has no ramp to penalize along."""
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS = 20

    assert (
        staleness_penalty_expression(
            RESOURCES_COLLECTION_NAME,
            datetime.now(tz=UTC),
            horizon_years=horizon_years,
        )
        is None
    )


def test_score_formula_query_applies_horizon_override(mocker, settings):
    """The horizon override reaches the formula's decay params."""
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS = 20
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0
    mocker.patch("vector_search.utils.VECTOR_SEARCH_SCORE_BOOST", {})

    formula_query = score_formula_query(
        RESOURCES_COLLECTION_NAME, staleness_horizon_years=5
    )

    _, staleness = formula_query.formula.sum
    decay = _penalty_decay(staleness).lin_decay
    assert decay.scale == 5 * SECONDS_PER_YEAR / 2


@pytest.mark.django_db(transaction=True)
def test_async_content_file_chunks_for_resource(mocker):
    """Chunks come back highest scoring first, tagged with their point id"""
    resource = LearningResourceFactory.create(is_course=True)
    mock_client = mocker.AsyncMock()
    mock_client.query_points = mocker.AsyncMock(
        return_value=mocker.Mock(
            points=[
                PointStruct(
                    id="00000000000000000000000000000001",
                    payload={"chunk_content": "first", "key": "a.html"},
                    vector={},
                ),
                PointStruct(
                    id="00000000000000000000000000000002",
                    payload={"chunk_content": "second", "key": "b.html"},
                    vector={},
                ),
            ]
        )
    )
    mocker.patch("vector_search.utils.async_qdrant_client", return_value=mock_client)

    chunks = asyncio.run(
        async_content_file_chunks_for_resource(resource, "syllabus", limit=5)
    )

    assert [chunk["chunk_content"] for chunk in chunks] == ["first", "second"]
    assert [chunk["point_id"] for chunk in chunks] == [
        "00000000000000000000000000000001",
        "00000000000000000000000000000002",
    ]
    call_kwargs = mock_client.query_points.mock_calls[0].kwargs
    assert call_kwargs["collection_name"] == CONTENT_FILES_COLLECTION_NAME
    assert call_kwargs["limit"] == 5
    # Restricted to the resource's best run, plus the resource readable_id
    # itself, which is what the run-less course metadata point carries.
    assert call_kwargs["query_filter"].must == [
        models.FieldCondition(
            key="run_readable_id",
            match=models.MatchAny(any=[resource.best_run.run_id, resource.readable_id]),
        )
    ]


@pytest.mark.django_db(transaction=True)
def test_async_content_file_chunks_for_resource_test_mode(mocker):
    """A test_mode resource is restricted to its best run, not every run"""
    resource = LearningResourceFactory.create(is_course=True, test_mode=True)
    resource.runs.all().delete()
    LearningResourceRunFactory.create(
        learning_resource=resource, run_id="RUN_A", published=True
    )
    LearningResourceRunFactory.create(
        learning_resource=resource, run_id="RUN_B", published=True
    )
    mock_client = mocker.AsyncMock()
    mock_client.query_points = mocker.AsyncMock(return_value=mocker.Mock(points=[]))
    mocker.patch("vector_search.utils.async_qdrant_client", return_value=mock_client)

    asyncio.run(async_content_file_chunks_for_resource(resource, "syllabus"))

    call_kwargs = mock_client.query_points.mock_calls[0].kwargs
    assert call_kwargs["query_filter"].must == [
        models.FieldCondition(
            key="run_readable_id",
            match=models.MatchAny(any=[resource.best_run.run_id, resource.readable_id]),
        )
    ]


@pytest.mark.django_db(transaction=True)
def test_async_content_file_chunks_for_resource_duplicate_readable_id(mocker):
    """The best run comes from the resource passed in, not another platform's"""
    readable_id = "course-v1:MITx+6.002x"
    other = LearningResourceFactory.create(
        is_course=True,
        readable_id=readable_id,
        platform=LearningResourcePlatformFactory.create(code=PlatformType.edx.name),
    )
    other.runs.all().delete()
    LearningResourceRunFactory.create(
        learning_resource=other, run_id="EDX_RUN", published=True
    )
    resource = LearningResourceFactory.create(
        is_course=True,
        readable_id=readable_id,
        platform=LearningResourcePlatformFactory.create(
            code=PlatformType.mitxonline.name
        ),
    )
    resource.runs.all().delete()
    LearningResourceRunFactory.create(
        learning_resource=resource, run_id="MITXONLINE_RUN", published=True
    )
    mock_client = mocker.AsyncMock()
    mock_client.query_points = mocker.AsyncMock(return_value=mocker.Mock(points=[]))
    mocker.patch("vector_search.utils.async_qdrant_client", return_value=mock_client)

    asyncio.run(async_content_file_chunks_for_resource(resource, "syllabus"))

    call_kwargs = mock_client.query_points.mock_calls[0].kwargs
    assert call_kwargs["query_filter"].must == [
        models.FieldCondition(
            key="run_readable_id",
            match=models.MatchAny(any=["MITXONLINE_RUN", readable_id]),
        )
    ]


@pytest.mark.django_db(transaction=True)
def test_async_content_file_chunks_for_resource_no_published_run(mocker):
    """With no published run the filter falls back to the resource itself"""
    resource = LearningResourceFactory.create(is_course=True)
    resource.runs.update(published=False)
    mock_client = mocker.AsyncMock()
    mock_client.query_points = mocker.AsyncMock(return_value=mocker.Mock(points=[]))
    mocker.patch("vector_search.utils.async_qdrant_client", return_value=mock_client)

    assert (
        asyncio.run(async_content_file_chunks_for_resource(resource, "syllabus")) == []
    )
    call_kwargs = mock_client.query_points.mock_calls[0].kwargs
    assert call_kwargs["query_filter"].must == [
        models.FieldCondition(
            key="run_readable_id",
            match=models.MatchAny(any=[resource.readable_id]),
        )
    ]


def _course_with_content_files(**kwargs):
    """Create a course with a file per run and a direct file, plus hidden ones"""
    course = LearningResourceFactory.create(is_course=True, create_runs=False, **kwargs)
    runs = [
        LearningResourceRunFactory.create(learning_resource=course, published=True),
        LearningResourceRunFactory.create(
            learning_resource=course, published=True, is_variant=True
        ),
        LearningResourceRunFactory.create(learning_resource=course, published=False),
    ]
    files = {ContentFileFactory.create(run=run, published=True) for run in runs}
    files.add(ContentFileFactory.create(learning_resource=course, published=True))
    ContentFileFactory.create(run=runs[0], published=False)
    ContentFileFactory.create(
        run=runs[0], published=True, release_date=now_in_utc() + timedelta(days=1)
    )
    return course, files


def test_qdrant_content_files_every_run():
    """Qdrant gets visible files of every run and direct files, but no hidden ones"""
    course, files = _course_with_content_files()

    selected = vs_utils.qdrant_content_files(
        LearningResource.objects.filter(id=course.id)
    )

    assert set(selected) == files


def test_qdrant_content_files_unpublished_course_has_none():
    """Unpublished courses aren't embedded unless test_mode, which includes Canvas"""
    course, _ = _course_with_content_files(published=False)
    test_course, test_files = _course_with_content_files(
        published=False, test_mode=True, etl_source=ETLSource.canvas.name
    )

    selected = vs_utils.qdrant_content_files(
        LearningResource.objects.filter(id__in=[course.id, test_course.id])
    )

    assert set(selected) == test_files


def _edx_problem(run):
    key = get_edx_module_id("problem/p1.xml", run)
    return ContentFileFactory.create(run=run, key=key, edx_module_id=key)


def _canvas_quiz(run):
    source_path = "course/1234/assessment_qti.xml"
    key = get_edx_module_id(source_path, run)
    return ContentFileFactory.create(
        run=run, key=key, edx_module_id=key, source_path=source_path
    )


@pytest.mark.parametrize(
    "platform", [PlatformType.mitxonline.name, PlatformType.oll.name]
)
def test_qdrant_content_files_excludes_assessments(platform):
    """
    Qdrant gets no edX problems or Canvas quizzes, on any platform, but keeps
    other edX blocks and OCW problem sets
    """
    course = LearningResourceFactory.create(
        is_course=True,
        create_runs=False,
        platform=LearningResourcePlatformFactory.create(code=platform),
    )
    run = LearningResourceRunFactory.create(learning_resource=course)
    _edx_problem(run)
    _canvas_quiz(run)
    html_key = get_edx_module_id("html/h1.xml", run)
    kept = {
        ContentFileFactory.create(run=run, key=html_key, edx_module_id=html_key),
        ContentFileFactory.create(run=run, key="resources/problem-set-1.pdf"),
    }

    selected = vs_utils.qdrant_content_files(
        LearningResource.objects.filter(id=course.id)
    )

    assert set(selected) == kept


def test_assessment_point_groups():
    """
    Groups hold an assessment's point identity, batch keys, and give a
    run-less file its resource readable_id as run_readable_id
    """
    run = LearningResourceRunFactory.create()
    problems = [_edx_problem(run)]
    for name in ("p2", "p3"):
        key = get_edx_module_id(f"problem/{name}.xml", run)
        problems.append(ContentFileFactory.create(run=run, key=key, edx_module_id=key))
    ContentFileFactory.create(run=run, key="static/video-en.srt")
    resource = run.learning_resource
    runless = ContentFileFactory.create(
        learning_resource=LearningResourceFactory.create(is_program=True),
        key="course/9/assessment_qti.xml",
    )
    runless_resource = runless.learning_resource

    groups = list(vs_utils.assessment_point_groups(key_batch_size=2))

    keys = sorted(problem.key for problem in problems)
    identity = (resource.platform.code, resource.readable_id, run.run_id)
    assert sorted(groups) == sorted(
        [
            (*identity, keys[:2]),
            (*identity, keys[2:]),
            (
                runless_resource.platform.code,
                runless_resource.readable_id,
                runless_resource.readable_id,
                [runless.key],
            ),
        ]
    )


def test_assessment_points_filter():
    """The filter matches one run's points by platform, readable ids and keys"""
    point_filter = vs_utils.assessment_points_filter("mitxonline", "c1", "r1", ["k"])

    assert {(c.key, str(c.match)) for c in point_filter.must} == {
        ("platform.code", str(models.MatchValue(value="mitxonline"))),
        ("resource_readable_id", str(models.MatchValue(value="c1"))),
        ("run_readable_id", str(models.MatchValue(value="r1"))),
        ("key", str(models.MatchAny(any=["k"]))),
    }
    for keys, run_readable_id in (([], "r1"), (["k"], None)):
        with pytest.raises(ValueError, match="required"):
            vs_utils.assessment_points_filter("mitxonline", "c1", run_readable_id, keys)
