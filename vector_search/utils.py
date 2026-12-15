import asyncio
import gc
import itertools
import logging
import math
import re
import uuid
from datetime import UTC, datetime, timedelta
from functools import cache
from textwrap import dedent

import numpy as np
from asgiref.sync import sync_to_async
from django.conf import settings
from django.db.models import Prefetch, Q
from django.db.models.functions import Coalesce
from qdrant_client import AsyncQdrantClient, QdrantClient, models

from learning_resources.constants import (
    CONTENT_FILE_LARGE_FIELDS,
    PROGRAM_COURSE_CACHE_KEY_TEST_MODE,
    PROGRAM_RELATIONSHIPS_CONTEXT_KEY,
)
from learning_resources.models import (
    ASSESSMENT_Q,
    ContentFile,
    LearningResource,
    LearningResourceRun,
    LearningResourceTopic,
)
from learning_resources.serializers import (
    ContentFileSerializer,
    LearningResourceMetadataDisplaySerializer,
    LearningResourceSerializer,
    program_relationships_by_parent,
)
from learning_resources.utils import (
    html_to_markdown,
    is_loggable_missing_content_id,
    log_missing_content_file,
    present_edx_module_ids,
)
from learning_resources_search.constants import (
    CONTENT_FILE_TYPE,
    LEARNING_RESOURCE_TYPES,
)
from learning_resources_search.serializers import (
    serialize_bulk_content_files,
    serialize_bulk_learning_resources,
)
from main.utils import checksum_for_content, chunks, db_sync_to_async
from vector_search.constants import (
    COLLECTION_INDEX_MAP,
    COLLECTION_PARAM_MAP,
    COMPLETENESS_PAYLOAD_KEY,
    CONTENT_FILES_COLLECTION_NAME,
    CONTENT_FILES_RETRIEVE_PAYLOAD,
    CONTENT_FILES_SEARCH_COLLECTION_NAME,
    COURSE_NUMBER_INDEXING_ONLY_FIELDS,
    EMBEDDING_EXCLUDED_METADATA_FIELDS,
    FEATURED_RANK_PAYLOAD_KEY,
    NEXT_START_DATE_PAYLOAD_KEY,
    NULLABLE_ORDER_BY_KEYS,
    ORDER_BY_MISSING_VALUE,
    PROGRAM_SCORE_BOOST_NAME,
    QDRANT_CONTENT_FILE_PARAM_MAP,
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
    RESOURCE_AGE_DATE_PAYLOAD_KEY,
    RESOURCE_CONTENT_VECTOR_SUFFIX,
    RESOURCE_EMBEDDING_CHECKSUM_FIELD,
    RESOURCE_EMBEDDING_VERSION,
    RESOURCES_COLLECTION_NAME,
    RESOURCES_PAYLOAD_EXCLUDE,
    RESOURCES_RETRIEVE_PAYLOAD,
    SECONDS_PER_YEAR,
    TOPICS_COLLECTION_NAME,
    VECTOR_SEARCH_SCORE_BOOST,
)
from vector_search.encoders.utils import (
    dense_encoder,
    sparse_encoder,
    top_sparse_terms,
    truncate_to_model_limit,
)

logger = logging.getLogger(__name__)

MARKDOWN_HEADERS_TO_SPLIT_ON = [
    ("#", "Header 1"),
    ("##", "Header 2"),
    ("###", "Header 3"),
    ("####", "Header 4"),
]


@cache
def _build_client(client_class, url, api_key):
    enable_cloud_inference = (
        dense_encoder().requires_cloud_inferencing
        or sparse_encoder().requires_cloud_inferencing
    )

    return client_class(
        url=url,
        api_key=api_key,
        grpc_port=6334,
        prefer_grpc=True,
        cloud_inference=enable_cloud_inference,
        timeout=settings.QDRANT_CLIENT_TIMEOUT,
    )


def _cluster(collection_name):
    """
    Return the (host, API key) of the cluster that holds a collection. Only a
    content-file search collection other than Learn's own can be elsewhere
    (QDRANT_CONTENT_FILES_SEARCH_HOST).
    """
    if (
        collection_name == CONTENT_FILES_SEARCH_COLLECTION_NAME
        and collection_name != CONTENT_FILES_COLLECTION_NAME
    ):
        return (
            settings.QDRANT_CONTENT_FILES_SEARCH_HOST or settings.QDRANT_HOST,
            settings.QDRANT_CONTENT_FILES_SEARCH_API_KEY or settings.QDRANT_API_KEY,
        )
    return settings.QDRANT_HOST, settings.QDRANT_API_KEY


def qdrant_client(collection_name=None):
    """
    Return the client for the cluster that holds ``collection_name``, or for
    the main cluster if none is named. One client per cluster: with the
    default settings every collection shares one.
    """
    return _build_client(QdrantClient, *_cluster(collection_name))


def async_qdrant_client(collection_name=None):
    """Return the async client for the cluster that holds ``collection_name``"""
    return _build_client(AsyncQdrantClient, *_cluster(collection_name))


def collection_param_map(collection_name):
    """
    Return the request-param to payload-key map for a collection. A name the
    map doesn't know can only come from the content-file search endpoint's
    collection_name (e.g. a platform collection compared side by side), so it
    gets the content-file map.
    """
    return COLLECTION_PARAM_MAP.get(collection_name, QDRANT_CONTENT_FILE_PARAM_MAP)


# The collections Learn creates, indexes and tunes. A content-file search
# collection set in QDRANT_CONTENT_FILES_SEARCH_* is someone else's (or an
# alias), so Learn only reads it.
MANAGED_COLLECTIONS = (
    RESOURCES_COLLECTION_NAME,
    CONTENT_FILES_COLLECTION_NAME,
    TOPICS_COLLECTION_NAME,
)


def points_generator(  # noqa: PLR0913
    ids,
    metadata,
    dense_encoded_docs,
    sparse_encoded_docs,
    *,
    content_encoded_docs=None,
    content_sparse_encoded_docs=None,
):
    """
    Get a generator for embedding points to store in Qdrant

    Args:
        ids (list): list of unique point ids
        metadata (list): list of metadata dictionaries
        dense_encoded_docs (list): list of vectorized documents
        sparse_encoded_docs
        content_encoded_docs (list or None): per point, its content chunk
            multivector, or None for a point without one (resources only)
        content_sparse_encoded_docs (list or None): per point, the sparse
            vector of its full content text, or None (resources only)
    Returns:
        generator:
            A generator of PointStruct objects
    """
    dense_vector_name = dense_encoder().model_short_name()
    sparse_vector_name = sparse_encoder().model_short_name()
    if ids is None:
        ids = iter(lambda: uuid.uuid4().hex, None)
    if metadata is None:
        metadata = iter(dict, None)
    if content_encoded_docs is None:
        content_encoded_docs = itertools.repeat(None)
    if content_sparse_encoded_docs is None:
        content_sparse_encoded_docs = itertools.repeat(None)
    content_vector_name = resource_content_vector_name()
    content_sparse_vector_name = resource_content_sparse_vector_name()
    for (
        idx,
        meta,
        dense_vector,
        sparse_vector,
        content_multivector,
        content_sparse_vector,
    ) in zip(
        ids,
        metadata,
        dense_encoded_docs,
        sparse_encoded_docs,
        content_encoded_docs,
        content_sparse_encoded_docs,
    ):
        payload = meta
        point_data = {"id": idx, "payload": payload}
        if any(dense_vector):
            point_vector: dict[str, models.Vector] = {
                dense_vector_name: dense_vector,
                sparse_vector_name: sparse_vector,
            }
            if content_multivector:
                point_vector[content_vector_name] = content_multivector
            if content_sparse_vector is not None:
                point_vector[content_sparse_vector_name] = content_sparse_vector
            point_data["vector"] = point_vector
        yield models.PointStruct(**point_data)


def compute_optimizer_settings(point_count: int, shard_number: int):
    points_per_shard = max(point_count // shard_number, 1)

    # Determine target segment size
    if points_per_shard < QDRANT_OPTIMIZER_THRESHOLD_SMALL:
        target_segment = QDRANT_OPTIMIZER_SEGMENT_SMALL
        flush_interval = QDRANT_OPTIMIZER_FLUSH_INTERVAL_SMALL
    elif points_per_shard < QDRANT_OPTIMIZER_THRESHOLD_MEDIUM:
        target_segment = QDRANT_OPTIMIZER_SEGMENT_MEDIUM
        flush_interval = QDRANT_OPTIMIZER_FLUSH_INTERVAL_MEDIUM
    elif points_per_shard < QDRANT_OPTIMIZER_THRESHOLD_LARGE:
        target_segment = QDRANT_OPTIMIZER_SEGMENT_LARGE
        flush_interval = QDRANT_OPTIMIZER_FLUSH_INTERVAL_LARGE
    else:
        target_segment = QDRANT_OPTIMIZER_SEGMENT_XLARGE
        flush_interval = QDRANT_OPTIMIZER_FLUSH_INTERVAL_XLARGE

    indexing_threshold = int(target_segment * QDRANT_OPTIMIZER_INDEXING_THRESHOLD_RATIO)

    return {
        "indexing_threshold": indexing_threshold,
        "flush_interval_sec": flush_interval,
    }


def tune_collection(client, collection_name):
    info = client.get_collection(collection_name)
    point_count = info.points_count
    shard_number = info.config.params.shard_number
    desired = compute_optimizer_settings(point_count, shard_number)
    current = info.config.optimizer_config
    if (
        current.indexing_threshold == desired["indexing_threshold"]
        and current.flush_interval_sec == desired["flush_interval_sec"]
    ):
        return
    client.update_collection(
        collection_name=collection_name,
        optimizers_config=models.OptimizersConfigDiff(**desired),
    )


@cache
def ensure_qdrant_collections() -> None:
    """Ensure Qdrant collections exist, at most once per worker process."""
    create_qdrant_collections(force_recreate=False)


def create_qdrant_collections(force_recreate):
    """
    Create or recreate QDrant collections

    Args:
        force_recreate (bool): Whether to recreate the collections
        even if they already exist
    """
    for collection_name in MANAGED_COLLECTIONS:
        create_qdrant_collection(collection_name, force_recreate)

    update_qdrant_indexes()


def tune_qdrant_collections():
    """Tune optimizer settings for Qdrant collections."""
    if not all([settings.QDRANT_HOST, settings.QDRANT_BASE_COLLECTION_NAME]):
        logger.warning(
            "Skipping Qdrant collection tuning: "
            "QDRANT_HOST and QDRANT_BASE_COLLECTION_NAME must be set"
        )
        return

    for collection_name in MANAGED_COLLECTIONS:
        client = qdrant_client(collection_name)
        if not client.collection_exists(collection_name=collection_name):
            continue
        tune_collection(client, collection_name)


def create_qdrant_collection(collection_name, force_recreate):
    """
    Create or recreate a QDrant collection
    """
    client = qdrant_client(collection_name)
    encoder_dense = dense_encoder()
    encoder_sparse = sparse_encoder()
    # True if either of the collections were recreated
    if not client.collection_exists(collection_name=collection_name) or force_recreate:
        client.delete_collection(collection_name)
        client.create_collection(
            collection_name=collection_name,
            # Replaces the deprecated on_disk_payload=True: payload stays on disk
            # and is read into RAM on demand.
            payload=models.PayloadStorageParams(memory=models.Memory.COLD),
            vectors_config={
                encoder_dense.model_short_name(): models.VectorParams(
                    size=encoder_dense.dim(), distance=models.Distance.COSINE
                ),
            },
            sparse_vectors_config={
                encoder_sparse.model_short_name(): models.SparseVectorParams(
                    index=models.SparseIndexParams(on_disk=True),
                    # Without IDF a corpus-wide term ("class") outweighs the one
                    # that identifies the topic. Only new collections get it
                    # here; an existing one takes update_collection alone, no
                    # reindex. The live ones were switched over by hand.
                    modifier=models.Modifier.IDF,
                )
            },
            replication_factor=2,
            shard_number=6,
            strict_mode_config=models.StrictModeConfig(
                enabled=True,
                unindexed_filtering_retrieve=False,
                unindexed_filtering_update=False,
            ),
            optimizers_config=models.OptimizersConfigDiff(
                default_segment_number=2, prevent_unoptimized=True
            ),
            quantization_config=models.BinaryQuantization(
                binary=models.BinaryQuantizationConfig(
                    always_ram=True,
                ),
            ),
            hnsw_config=models.HnswConfigDiff(on_disk=False),
        )
    if collection_name == RESOURCES_COLLECTION_NAME:
        if dense_content_vectors_supported():
            ensure_resource_content_vector(client)
        ensure_resource_content_sparse_vector(client)


def ensure_resource_content_vector(client):
    """
    Add the content chunk multivector (MaxSim) to the resources collection, or
    re-apply its settings if they drifted.

    It only rescores, so it has no HNSW graph and lives on disk as turbo4. Its
    quantized copy stays on disk too: a per-vector Disabled would just inherit
    the collection's in-RAM quantization.
    """
    vector_name = resource_content_vector_name()
    dim = resource_content_vector_dim()
    vectors = client.get_collection(RESOURCES_COLLECTION_NAME).config.params.vectors
    existing = vectors.get(vector_name) if isinstance(vectors, dict) else None
    if existing is not None:
        if existing.size != dim:
            logger.warning(
                "Content vector %s has %s dimensions but %s are configured; "
                "delete it with delete_vector_name to have it recreated",
                vector_name,
                existing.size,
                dim,
            )
            return
        if existing.datatype != _CONTENT_VECTOR_DATATYPE:
            logger.warning(
                "Content vector %s is stored as %s, not %s; delete it with "
                "delete_vector_name to have it recreated",
                vector_name,
                existing.datatype,
                _CONTENT_VECTOR_DATATYPE,
            )
        if _content_vector_params_applied(existing):
            return
    else:
        _create_resource_content_vector(client, vector_name, dim)
    client.update_collection(
        collection_name=RESOURCES_COLLECTION_NAME,
        vectors_config={
            vector_name: models.VectorParamsDiff(
                hnsw_config=models.HnswConfigDiff(m=0),
                on_disk=True,
                quantization_config=_CONTENT_VECTOR_QUANTIZATION,
            )
        },
    )


# 4 bits per dimension; set at creation only (VectorParamsDiff has no datatype).
_CONTENT_VECTOR_DATATYPE = models.VectorStorageDatatype.TURBO4

_CONTENT_VECTOR_QUANTIZATION = models.BinaryQuantization(
    binary=models.BinaryQuantizationConfig(always_ram=False)
)


def ensure_resource_content_sparse_vector(client):
    """
    Add the content sparse vector (full content text, IDF) to the resources
    collection, with its index on disk.
    """
    vector_name = resource_content_sparse_vector_name()
    sparse_vectors = (
        client.get_collection(RESOURCES_COLLECTION_NAME).config.params.sparse_vectors
        or {}
    )
    existing = sparse_vectors.get(vector_name)
    if existing is None:
        client.create_vector_name(
            collection_name=RESOURCES_COLLECTION_NAME,
            vector_name=vector_name,
            vector_name_config=models.SparseVectorNameConfig(
                sparse=models.SparseVectorConfig(modifier=models.Modifier.IDF)
            ),
        )
    elif existing.index is not None and existing.index.on_disk is True:
        return
    client.update_collection(
        collection_name=RESOURCES_COLLECTION_NAME,
        sparse_vectors_config={
            vector_name: models.SparseVectorParams(
                index=models.SparseIndexParams(on_disk=True),
                modifier=models.Modifier.IDF,
            )
        },
    )


def _content_vector_params_applied(params):
    """Return whether the content vector is unindexed and its storage on disk."""
    quantization = params.quantization_config
    return (
        params.hnsw_config is not None
        and params.hnsw_config.m == 0
        and params.on_disk is True
        and isinstance(quantization, models.BinaryQuantization)
        and quantization.binary.always_ram is False
    )


def _create_resource_content_vector(client, vector_name, dim):
    """Add the content chunk multivector to the resources collection."""
    client.create_vector_name(
        collection_name=RESOURCES_COLLECTION_NAME,
        vector_name=vector_name,
        vector_name_config=models.DenseVectorNameConfig(
            dense=models.DenseVectorConfig(
                size=dim,
                distance=models.Distance.COSINE,
                multivector_config=models.MultiVectorConfig(
                    comparator=models.MultiVectorComparator.MAX_SIM
                ),
                datatype=_CONTENT_VECTOR_DATATYPE,
            )
        ),
    )


def update_qdrant_indexes():
    """
    Create or update Qdrant indexes based on mapping in constants
    """
    for collection_name in MANAGED_COLLECTIONS:
        indexes = COLLECTION_INDEX_MAP[collection_name]
        client = qdrant_client(collection_name)
        collection = client.get_collection(collection_name=collection_name)
        for index_field in indexes:
            if (
                index_field not in collection.payload_schema
                or indexes[index_field]
                != collection.payload_schema[index_field].dict()["data_type"]
            ):
                client.create_payload_index(
                    collection_name=collection_name,
                    field_name=index_field,
                    field_schema=indexes[index_field],
                )


def vector_point_id(readable_id):
    """
    Generate a consistent unique id for a learning resource

    Args:
        readable_id (str): Readable id of learning resource
    Returns:
        str:
            A unique id (UUID5) for the learning resource
    """
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, readable_id))


def embed_topics():
    """
    Embed and store new (sub)topics and remove non-existent ones from Qdrant
    """
    client = qdrant_client(TOPICS_COLLECTION_NAME)
    create_qdrant_collections(force_recreate=False)
    indexed_count = client.count(collection_name=TOPICS_COLLECTION_NAME).count

    topic_names = set(
        LearningResourceTopic.objects.filter(
            Q(parent=None) | Q(parent__isnull=False)
        ).values_list("name", flat=True)
    )

    if indexed_count > 0:
        existing_points = []
        next_page_offset = None
        while True:
            points, next_page_offset = client.scroll(
                collection_name=TOPICS_COLLECTION_NAME,
                offset=next_page_offset,
            )
            existing_points.extend(points)
            if not next_page_offset:
                break
        indexed_topic_names = {point.payload["name"] for point in existing_points}
    else:
        indexed_topic_names = set()

    new_topics = topic_names - indexed_topic_names
    remove_topics = indexed_topic_names - topic_names
    for remove_topic in remove_topics:
        remove_points_matching_params(
            {"name": remove_topic}, collection_name=TOPICS_COLLECTION_NAME
        )

    docs = []
    metadata = []
    ids = []

    filtered_topics = LearningResourceTopic.objects.filter(name__in=new_topics)

    for topic in filtered_topics:
        docs.append(topic.name)
        metadata.append(
            {
                "name": topic.name,
            }
        )
        ids.append(str(topic.topic_uuid))
    if len(docs) > 0:
        encoder_dense = dense_encoder()
        encoder_sparse = sparse_encoder()
        embeddings = encoder_dense.embed_documents(docs)
        sparse_embeddings = encoder_sparse.embed_documents(docs)

        points = points_generator(
            ids,
            metadata,
            dense_encoded_docs=embeddings,
            sparse_encoded_docs=sparse_embeddings,
        )
        client.upload_points(TOPICS_COLLECTION_NAME, points=points, wait=False)


@cache
def _get_text_splitter(**kwargs):
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    if settings.LITELLM_TOKEN_ENCODING_NAME:
        kwargs["encoding_name"] = settings.LITELLM_TOKEN_ENCODING_NAME
        return RecursiveCharacterTextSplitter.from_tiktoken_encoder(**kwargs)
    return RecursiveCharacterTextSplitter(**kwargs)


def _chunk_documents(texts, metadatas):
    # chunk the documents
    chunk_params = {
        "chunk_overlap": settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP,
    }

    if settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE:
        chunk_params["chunk_size"] = settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE

    recursive_splitter = _get_text_splitter(**chunk_params)
    return recursive_splitter.create_documents(texts=texts, metadatas=metadatas)


def _is_markdown_content(doc):
    """Check if a content file document is markdown content."""
    return (
        doc.get("file_type") == "marketing_page" or doc.get("file_extension") == ".md"
    )


def _chunk_markdown_documents(text, metadata):
    """Chunk markdown text using header-aware splitting.

    First splits by markdown headers to preserve section context,
    then sub-splits with RecursiveCharacterTextSplitter to stay
    within chunk size limits. After sub-splitting, any chunk that
    lost its heading is prepended with the header context from
    metadata so every chunk's page_content is self-describing
    for embedding.
    """
    from langchain_text_splitters import MarkdownHeaderTextSplitter

    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=MARKDOWN_HEADERS_TO_SPLIT_ON,
        strip_headers=False,
    )
    header_docs = header_splitter.split_text(text)

    chunk_params = {
        "chunk_overlap": settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP,
    }
    if settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE:
        chunk_params["chunk_size"] = settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE

    recursive_splitter = _get_text_splitter(**chunk_params)
    split_docs = recursive_splitter.split_documents(header_docs)

    # Prepend header context to sub-chunks that lost their heading
    # after recursive splitting, using metadata from the header split.
    # Build a map from metadata key to markdown prefix (e.g. "Header 2" -> "##")
    header_prefix_map = {key: prefix for prefix, key in MARKDOWN_HEADERS_TO_SPLIT_ON}
    for doc in split_docs:
        header_parts = [
            doc.metadata[key]
            for key in header_prefix_map
            if key in doc.metadata
            and not doc.page_content.startswith(
                f"{header_prefix_map[key]} {doc.metadata[key]}"
            )
        ]
        if header_parts:
            prefix = " > ".join(header_parts)
            doc.page_content = f"{prefix}\n\n{doc.page_content}"

    # Merge the original content file metadata into each chunk
    for doc in split_docs:
        doc.metadata.update(metadata)

    return split_docs


def _metadata_serializer_context(serialized_resources=()):
    """
    Context for the metadata display serializer, including the per-batch
    cache the program course lookups populate and the relationships of the
    programs among serialized_resources, loaded in one query.
    """
    return {
        PROGRAM_COURSE_CACHE_KEY_TEST_MODE: {},
        "include_test_mode_children": True,
        PROGRAM_RELATIONSHIPS_CONTEXT_KEY: program_relationships_by_parent(
            serialized_resources
        ),
    }


_HTML_TAG_RE = re.compile(r"<[a-zA-Z/][^>]*>")


def _embedding_metadata_document(rendered_document):
    """Drop empty sections and convert HTML values to markdown."""
    cleaned = {}
    for label, value in rendered_document.items():
        if value in ("", [], {}):
            continue
        if isinstance(value, str) and _HTML_TAG_RE.search(value):
            value = html_to_markdown(value).strip()  # noqa: PLW2901
        cleaned[label] = value
    return cleaned


def _resource_metadata_markdown(document, serializer_context=None):
    """
    Render the resource's metadata document as markdown for embedding, or None
    if the display serializer cannot render it.

    A render failure skips the resource rather than substituting a degraded
    context: whatever we embed gets checksummed and stored as if it were the
    real thing, so a partial context would look up to date forever after. The
    next run retries from scratch and repairs it.
    """
    serializer = LearningResourceMetadataDisplaySerializer(
        document,
        context=(
            serializer_context
            if serializer_context is not None
            else _metadata_serializer_context()
        ),
    )
    try:
        return serializer.render_markdown(
            _embedding_metadata_document(
                serializer.render_document(
                    exclude_fields=EMBEDDING_EXCLUDED_METADATA_FIELDS
                )
            )
        )
    except Exception:
        logger.exception(
            "Failed to render metadata document for %s",
            document.get("readable_id"),
        )
        return None


def _learning_resource_embedding_context(document, serializer_context=None):
    """
    Get the embedding context for a learning resource (its metadata document,
    truncated to the model's input limit), or None if it cannot be rendered.

    Content file text is left out so it can't drown out the metadata; it gets
    its own vectors (see _resource_content_chunks).
    """
    metadata_markdown = _resource_metadata_markdown(document, serializer_context)
    if metadata_markdown is None:
        return None
    parts = [metadata_markdown]
    course_numbers = document.get("course_numbers") or (
        document.get("course", {}).get("course_numbers")
        if isinstance(document.get("course"), dict)
        else None
    )
    if course_numbers:
        formatted_numbers = [
            num.get("value") if isinstance(num, dict) else str(num)
            for num in course_numbers
            if (num.get("value") if isinstance(num, dict) else num)
        ]
        if len(formatted_numbers) > 1:
            numbers_list = "\n".join(f"- {num}" for num in formatted_numbers)
            parts.append(f"**Course numbers:**\n\n{numbers_list}")
        elif formatted_numbers:
            parts.append(f"**Course numbers:** {formatted_numbers[0]}")
    elif document.get("resource_type_group") == "course" and document.get(
        "readable_id"
    ):
        parts.append(f"**Course number:** {document.get('readable_id')}")

    context = dedent("\n\n".join(filter(None, parts)))
    encoder = dense_encoder()
    return truncate_to_model_limit(
        context,
        encoder.model_name,
        token_encoding_name=getattr(encoder, "token_encoding_name", None),
    )


def _resource_content_text(document):
    """Return the text of a resource's content files, in order, or ''."""
    return "\n\n".join(
        content_file["content"]
        for content_file in document.get("content_files") or []
        if content_file.get("content")
    )


def _resource_content_chunks(document):
    """
    Split a resource's content text into chunks, keeping at most
    QDRANT_RESOURCE_CONTENT_MAX_CHUNKS sampled evenly across the text.
    """
    max_chunks = settings.QDRANT_RESOURCE_CONTENT_MAX_CHUNKS
    content = _resource_content_text(document)
    if not content or max_chunks <= 0:
        return []
    chunk_texts = [
        chunk.page_content
        for chunk in _chunk_documents([content], [{}])
        if chunk.page_content.strip()
    ]
    if len(chunk_texts) <= max_chunks:
        return chunk_texts
    step = len(chunk_texts) / max_chunks
    return [chunk_texts[math.floor(i * step)] for i in range(max_chunks)]


def _content_file_embedding_context(document):
    """
    Get the embedding context for a content file
    """
    return document.get("content", "")


def _with_run_readable_id_fallback(serialized_document):
    """
    Return the document with run_readable_id defaulted to the resource
    readable_id for run-less content files (e.g. scraped marketing pages).

    The content-file search API rewrites resource_readable_id filters into
    run_readable_id filters (see ContentFilesVectorSearchView), so every point
    payload must carry a run_readable_id to stay reachable -- course-metadata
    points already follow this convention. Only the Qdrant payload gets the
    fallback; point ids still derive from the raw serialized document.
    """
    if serialized_document.get("run_readable_id") or not serialized_document.get(
        "resource_readable_id"
    ):
        return serialized_document
    return {
        **serialized_document,
        "run_readable_id": serialized_document["resource_readable_id"],
    }


def _process_resource_embeddings(serialized_resources, refreshed_point_ids=None):
    """
    Embed the resources whose embedding context changed, and refresh the payload
    of the rest.

    Args:
        serialized_resources (iterable of dict): serialized learning resources
        refreshed_point_ids (dict or None): when given, filled with
            {resource id: point id} for every resource whose existing point had
            its payload refreshed instead of being re-embedded
    Returns:
        generator of PointStruct or None: the points to upsert, if any
    """
    docs = []
    metadata = []
    ids = []
    encoder_dense = dense_encoder()
    encoder_sparse = sparse_encoder()
    serialized_resources = list(serialized_resources)
    serializer_context = _metadata_serializer_context(serialized_resources)

    content_chunks = []
    content_texts = []
    content_vectors = None

    for doc in serialized_resources:
        embedding_context = _learning_resource_embedding_context(
            doc, serializer_context
        )
        if embedding_context is None:
            # Rendering failed and was logged. Leave the point untouched --
            # refreshing the payload here would overwrite the checksum of the
            # vector it still holds.
            continue
        content_text = _resource_content_text(doc)
        if content_text and content_vectors is None:
            content_vectors = _writable_content_vectors()
        # Set before the gate so both branches persist it: the skip branch
        # overwrites the whole payload, and the value it writes is the one
        # already stored (that is why it is skipping).
        doc[RESOURCE_EMBEDDING_CHECKSUM_FIELD] = resource_embedding_checksum(
            embedding_context, content_text, content_vectors
        )
        if not should_generate_resource_embeddings(
            doc, embedding_context, content_text, content_vectors
        ):
            update_learning_resource_payload(doc)
            if refreshed_point_ids is not None and doc.get("id") is not None:
                refreshed_point_ids[doc["id"]] = vector_point_id(vector_point_key(doc))
            continue
        metadata.append(doc)
        ids.append(vector_point_id(vector_point_key(doc)))
        docs.append(embedding_context)
        # Chunk only what is being re-embedded; the gate needs just the text.
        stored = content_vectors or ()
        content_chunks.append(
            _resource_content_chunks(doc)
            if resource_content_vector_name() in stored
            else []
        )
        content_texts.append(
            content_text if resource_content_sparse_vector_name() in stored else ""
        )
    if len(docs) > 0:
        embeddings = encoder_dense.embed_documents(docs)
        sparse_embeddings = encoder_sparse.embed_documents(docs)
        return points_generator(
            ids,
            metadata,
            dense_encoded_docs=embeddings,
            sparse_encoded_docs=sparse_embeddings,
            content_encoded_docs=_embed_content_chunks(content_chunks),
            content_sparse_encoded_docs=_embed_content_sparse(content_texts),
        )
    return None


def _embed_content_sparse(content_texts):
    """
    Sparse-encode each full content text; None where there is none.

    The text is not truncated to the model's input limit, as the metadata
    context is: the keyword arm is there to match words anywhere in the
    content. QDRANT_RESOURCE_CONTENT_SPARSE_MAX_TERMS bounds the size instead.
    """
    indexes = [idx for idx, text in enumerate(content_texts) if text]
    vectors = [None] * len(content_texts)
    if indexes:
        encoded = sparse_encoder().embed_documents(
            [content_texts[idx] for idx in indexes]
        )
        for idx, vector in zip(indexes, encoded):
            vectors[idx] = _cap_sparse_terms(
                vector, settings.QDRANT_RESOURCE_CONTENT_SPARSE_MAX_TERMS
            )
    return vectors


def _cap_sparse_terms(vector, max_terms):
    """
    Keep a sparse vector's max_terms highest-weight terms (0 = all). Anything
    else (a cloud-inference Document) is left for Qdrant to encode.
    """
    if (
        not max_terms
        or not isinstance(vector, models.SparseVector)
        or len(vector.indices) <= max_terms
    ):
        return vector
    kept = sorted(top_sparse_terms(list(zip(vector.indices, vector.values)), max_terms))
    return models.SparseVector(
        indices=[index for index, _ in kept], values=[value for _, value in kept]
    )


def resource_content_sparse_vector_name():
    """Return the name of the resources collection's content sparse vector."""
    return f"{sparse_encoder().model_short_name()}_{RESOURCE_CONTENT_VECTOR_SUFFIX}"


def resource_content_vector_name():
    """Return the name of the resources collection's content multivector."""
    return f"{dense_encoder().model_short_name()}_{RESOURCE_CONTENT_VECTOR_SUFFIX}"


@cache
def _encoder_dim(encoder):
    """Return an encoder's output size, asked once (LiteLLM's dim() embeds)."""
    return encoder.dim()


def dense_content_vectors_supported():
    """
    Whether the dense encoder returns vectors we can shorten into content
    chunks. Cloud-inference encoders return documents for Qdrant to embed.
    """
    return not dense_encoder().requires_cloud_inferencing


def supported_content_vectors():
    """Return the names of the content vectors the encoders can produce."""
    names = {resource_content_sparse_vector_name()}
    if dense_content_vectors_supported():
        names.add(resource_content_vector_name())
    return frozenset(names)


def usable_content_vectors(collection_params):
    """
    Return the content vectors that can be queried and written, given the
    resources collection's params: those that exist and, for the dense one, are
    the configured size. Qdrant rejects a query or upsert that names any other.
    """
    vectors = collection_params.vectors
    sparse_vectors = collection_params.sparse_vectors
    usable = set()
    for name in supported_content_vectors():
        if name == resource_content_vector_name():
            existing = vectors.get(name) if isinstance(vectors, dict) else None
            if existing is not None and existing.size == resource_content_vector_dim():
                usable.add(name)
        elif name in (sparse_vectors or {}):
            usable.add(name)
    return frozenset(usable)


def _writable_content_vectors():
    """
    Return the content vectors resource points can carry right now.

    Read from the collection rather than cached: ensure_qdrant_collections runs
    once per process, so a vector deleted since then would not be recreated and
    every upsert naming it would fail.
    """
    usable = usable_content_vectors(
        qdrant_client(RESOURCES_COLLECTION_NAME)
        .get_collection(RESOURCES_COLLECTION_NAME)
        .config.params
    )
    if unusable := supported_content_vectors() - usable:
        logger.warning(
            "Embedding resources without %s: missing from the collection, or "
            "not the configured size",
            ", ".join(sorted(unusable)),
        )
    return usable


def resource_content_vector_dim():
    """Return the configured content vector size if below the encoder's."""
    encoder_dim = _encoder_dim(dense_encoder())
    configured = settings.QDRANT_RESOURCE_CONTENT_VECTOR_DIM
    return configured if configured and configured < encoder_dim else encoder_dim


def content_vector(vector):
    """
    Truncate and renormalize a dense embedding to the content vector size
    (Matryoshka shortening). Applied to both stored chunks and queries.

    Uses the vector's own length, so search never asks the encoder its size.
    """
    values = np.asarray(vector, dtype=float).ravel()
    dim = settings.QDRANT_RESOURCE_CONTENT_VECTOR_DIM
    if dim and values.size > dim:
        values = values[:dim]
        norm = np.linalg.norm(values)
        if norm:
            values = values / norm
    return values.tolist()


def _embedding_request_size():
    """
    Return how many chunks to embed per request, to stay under OpenAI's limits:
    300,000 tokens per request, max array size 2048
    (https://platform.openai.com/docs/guides/rate-limits).

    The 0.9 factor leaves headroom: markdown header prefixes are prepended
    after the chunk-size split, so real chunks can exceed the nominal size.
    """
    chunk_size = settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE or 512
    return max(1, min(2048, int(300000 * 0.9 / chunk_size)))


def _embed_content_chunks(chunk_lists):
    """
    Embed each resource's content chunks into its content multivector.

    Args:
        chunk_lists (list of list of str): content chunks, one list per resource
    Returns:
        list: per resource, a list of chunk vectors, or None if it has no chunks
    """
    flat = [chunk for chunk_list in chunk_lists for chunk in chunk_list]
    if not flat or not dense_content_vectors_supported():
        return [None] * len(chunk_lists)
    encoder_dense = dense_encoder()
    request_size = _embedding_request_size()
    vectors = []
    for start in range(0, len(flat), request_size):
        vectors.extend(
            content_vector(vector)
            for vector in encoder_dense.embed_documents(
                flat[start : start + request_size]
            )
        )
    multivectors = []
    position = 0
    for chunk_list in chunk_lists:
        multivectors.append(vectors[position : position + len(chunk_list)] or None)
        position += len(chunk_list)
    return multivectors


def update_learning_resource_payload(serialized_document):
    """
    Refresh a resource's Qdrant payload without re-embedding.
    """
    point_id = vector_point_id(vector_point_key(serialized_document))
    qdrant_client(RESOURCES_COLLECTION_NAME).overwrite_payload(
        collection_name=RESOURCES_COLLECTION_NAME,
        payload=serialized_document,
        points=[point_id],
        wait=False,
    )


def update_featured_ranks(featured_ranks):
    """
    Write featured ranks to the resources collection, and drop the rank from
    every point that is no longer featured, so the empty-search order follows
    the featured lists rather than whatever they were at embedding time.

    Points are selected by filter rather than by id: set_payload rejects ids
    that do not exist, and a featured resource may not be embedded yet.

    Args:
        featured_ranks (dict): featured rank by LearningResource
    """
    client = qdrant_client(RESOURCES_COLLECTION_NAME)
    point_ids = []
    for resource, rank in featured_ranks.items():
        point_id = vector_point_id(
            vector_point_key(
                {
                    "platform": {
                        "code": resource.platform.code if resource.platform else ""
                    },
                    "readable_id": resource.readable_id,
                }
            )
        )
        point_ids.append(point_id)
        client.set_payload(
            collection_name=RESOURCES_COLLECTION_NAME,
            payload={FEATURED_RANK_PAYLOAD_KEY: rank},
            points=models.Filter(must=[models.HasIdCondition(has_id=[point_id])]),
            wait=False,
        )
    client.delete_payload(
        collection_name=RESOURCES_COLLECTION_NAME,
        keys=[FEATURED_RANK_PAYLOAD_KEY],
        points=models.Filter(
            must_not=[
                models.IsEmptyCondition(
                    is_empty=models.PayloadField(key=FEATURED_RANK_PAYLOAD_KEY)
                ),
                *([models.HasIdCondition(has_id=point_ids)] if point_ids else []),
            ]
        ),
        wait=False,
    )


def update_content_file_payload(serialized_document):
    search_keys = ["resource_readable_id", "key", "run_readable_id"]
    params = {}
    for key in search_keys:
        if key in serialized_document:
            params[key] = serialized_document[key]
    if not params:
        return
    points = [
        point.id
        for point in retrieve_points_matching_params(
            params,
            collection_name=CONTENT_FILES_COLLECTION_NAME,
        )
    ]

    _set_payload(
        points,
        _with_run_readable_id_fallback(serialized_document),
        param_map=QDRANT_CONTENT_FILE_PARAM_MAP,
        collection_name=CONTENT_FILES_COLLECTION_NAME,
    )


def _set_payload(points, document, param_map, collection_name):
    """
    Set the payload for a list of points in Qdrant
    Args:
        points (list): List of point ids
        document (dict): Document to set the payload for
        param_map (dict): Mapping of document fields to Qdrant payload fields
        collection_name (str): Name of the Qdrant collection
    """
    client = qdrant_client(collection_name)
    payload = {}
    for key in param_map:
        if key in document:
            payload[param_map[key]] = document[key]
    if not all([points, payload]):
        return
    for point_batch in [
        points[i : i + settings.QDRANT_POINT_UPLOAD_BATCH_SIZE]
        for i in range(0, len(points), settings.QDRANT_POINT_UPLOAD_BATCH_SIZE)
    ]:
        client.set_payload(
            collection_name=collection_name,
            payload=payload,
            points=point_batch,
            wait=False,
        )


def _content_vectors_signature(content_vectors):
    """
    Return what, with the content text, determines a resource's content
    vectors: which of them are stored, how the text is chunked, how many chunks
    are kept, their vector size, and the sparse term cap.
    """
    return "\x1f".join(
        str(value)
        for value in (
            resource_content_vector_name() in content_vectors
            and resource_content_vector_dim(),
            resource_content_sparse_vector_name() in content_vectors,
            settings.QDRANT_RESOURCE_CONTENT_MAX_CHUNKS,
            settings.CONTENT_FILE_EMBEDDING_CHUNK_SIZE_OVERRIDE,
            settings.CONTENT_FILE_EMBEDDING_CHUNK_OVERLAP,
            settings.LITELLM_TOKEN_ENCODING_NAME,
            settings.QDRANT_RESOURCE_CONTENT_SPARSE_MAX_TERMS,
        )
    )


def resource_embedding_checksum(
    embedding_context, content_text="", content_vectors=None
):
    """
    Checksum the text a resource point's vectors were generated from: the
    metadata context and the content text, with the settings that turn the
    content text into vectors. Chunks follow from those, so the embed gate
    never has to chunk a resource it then skips.

    content_vectors names the content vectors being stored (default: all the
    encoders support). One skipped because the collection can't take it changes
    the checksum, so the resource is re-embedded once the collection can.

    Stored alongside the point under RESOURCE_EMBEDDING_CHECKSUM_FIELD so the
    embed gate can compare what was actually embedded against what we would
    embed now. Re-rendering the stored payload cannot answer that question: the
    display serializer pulls program children from current database rows, so a
    changed child title renders identically on both sides and the parent's
    vector stays stale -- and any change to the rendering itself is invisible
    for the same reason. RESOURCE_EMBEDDING_VERSION covers the latter.
    """
    text = f"{RESOURCE_EMBEDDING_VERSION}\n{embedding_context}"
    if content_text:
        if content_vectors is None:
            content_vectors = supported_content_vectors()
        signature = _content_vectors_signature(content_vectors)
        text += f"\n\x1f{signature}\x1e{content_text}"
    return checksum_for_content(text)


def should_generate_resource_embeddings(
    serialized_document, embedding_context, content_text="", content_vectors=None
):
    """
    Determine if we should generate embeddings for a learning resource

    embedding_context, content_text and content_vectors are what the caller is
    about to embed -- rendering them is not cheap, so the caller passes the
    ones it already has.

    Points embedded before the checksum existed carry no stored value and are
    re-embedded once, which is what pulls the existing catalog onto a new
    context format.
    """
    client = qdrant_client(RESOURCES_COLLECTION_NAME)
    point_id = vector_point_id(vector_point_key(serialized_document))
    response = client.retrieve(
        collection_name=RESOURCES_COLLECTION_NAME,
        ids=[point_id],
        with_payload=[RESOURCE_EMBEDDING_CHECKSUM_FIELD],
    )
    if not response:
        return True
    stored_checksum = (response[0].payload or {}).get(RESOURCE_EMBEDDING_CHECKSUM_FIELD)
    return stored_checksum != resource_embedding_checksum(
        embedding_context, content_text, content_vectors
    )


def _retrieve_content_file_point(
    serialized_document: dict, point_id: str | None = None
):
    client = qdrant_client(CONTENT_FILES_COLLECTION_NAME)
    if not point_id:
        # we just need metadata from the first chunk
        point_id = vector_point_id(
            vector_point_key(
                serialized_document, chunk_number=0, document_type="content_file"
            )
        )
    response = client.retrieve(
        collection_name=CONTENT_FILES_COLLECTION_NAME,
        ids=[point_id],
    )
    if len(response) > 0:
        return response[0]
    return None


def _stored_content_payloads(
    point_ids: list[str], fields: tuple[str, ...] = ("checksum",)
) -> dict[str, dict]:
    """
    Batch-retrieve stored payload fields for content-file points.

    Returns {point_id: partial payload dict} for points that exist in Qdrant;
    absent points are absent from the map. One lookup per batch replaces the
    per-file retrieves for the existence filter, summary-change check, and
    embed gate.
    """
    client = qdrant_client(CONTENT_FILES_COLLECTION_NAME)
    stored = {}
    for id_batch in chunks(
        point_ids, chunk_size=settings.QDRANT_POINT_UPLOAD_BATCH_SIZE
    ):
        for record in client.retrieve(
            collection_name=CONTENT_FILES_COLLECTION_NAME,
            ids=id_batch,
            with_payload=list(fields),
        ):
            stored[record.id] = record.payload or {}
    return stored


def should_generate_content_embeddings(
    serialized_document: dict, point_id: str | None = None
) -> bool:
    """
    Determine if we should generate embeddings for a content file
    """
    point = _retrieve_content_file_point(serialized_document, point_id=point_id)
    if not point:
        return True
    qdrant_checksum = (point.payload or {}).get("checksum")
    return qdrant_checksum != serialized_document["checksum"]


def _embed_course_metadata_as_contentfile(serialized_resources):
    """
    Embed general course info as a document in the contentfile collection
    """
    client = qdrant_client(CONTENT_FILES_COLLECTION_NAME)
    encoder_dense = dense_encoder()
    encoder_sparse = sparse_encoder()
    serialized_resources = list(serialized_resources)
    serializer_context = _metadata_serializer_context(serialized_resources)
    metadata = []
    ids = []
    docs = []
    for doc in serialized_resources:
        resource_vector_point_id = str(vector_point_id(vector_point_key(doc)))
        serializer = LearningResourceMetadataDisplaySerializer(
            doc, context=serializer_context
        )
        serialized_document = serializer.render_document()
        checksum = checksum_for_content(str(serialized_document))
        key = (
            f"{(doc.get('platform') or {}).get('code', '')}."
            f"{doc['readable_id']}.course_metadata"
        )
        serialized_document["checksum"] = checksum
        serialized_document["key"] = key
        document_point_id = vector_point_id(
            vector_point_key(doc, document_type="course_information")
        )
        if not should_generate_content_embeddings(
            serialized_document, document_point_id
        ):
            continue

        # remove existing course info docs
        remove_points_matching_params(
            {"key": key}, collection_name=CONTENT_FILES_COLLECTION_NAME
        )
        split_texts = serializer.render_chunks()
        split_metadatas = [
            {
                "resource_point_id": str(resource_vector_point_id),
                "chunk_number": chunk_id,
                "chunk_content": chunk_content,
                "resource_readable_id": doc["readable_id"],
                "run_readable_id": doc["readable_id"],
                "file_extension": ".txt",
                "file_type": "course_metadata",
                "key": key,
                "checksum": checksum,
                **{key: doc[key] for key in ["offered_by", "platform", "url"]},
            }
            for chunk_id, chunk_content in enumerate(split_texts)
        ]
        split_ids = [
            vector_point_id(
                vector_point_key(
                    doc,
                    document_type="course_information",
                    chunk_number=md["chunk_number"],
                )
            )
            for md in split_metadatas
        ]
        metadata.extend(split_metadatas)
        docs.extend(split_texts)
        ids.extend(split_ids)
    if len(docs) > 0:
        embeddings = encoder_dense.embed_documents(docs)
        sparse_embeddings = encoder_sparse.embed_documents(docs)
        points = points_generator(
            ids,
            metadata,
            dense_encoded_docs=embeddings,
            sparse_encoded_docs=sparse_embeddings,
        )
        client.upload_points(CONTENT_FILES_COLLECTION_NAME, points=points, wait=False)


def _generate_content_file_points(serialized_content, stored_payloads):
    """
    Chunk and embed content file documents, yielding PointStructs.

    stored_payloads maps chunk-0 point ids to stored Qdrant payload fields
    (see _stored_content_payloads); docs whose stored checksum matches get a
    payload-only refresh instead of re-embedding.
    """
    encoder_dense = dense_encoder()
    encoder_sparse = sparse_encoder()

    request_chunk_size = _embedding_request_size()

    for doc in serialized_content:
        embedding_context = _content_file_embedding_context(doc)
        if not embedding_context:
            continue
        # Point ids are content-key-derived and stable, so recompute per doc;
        # summarization replaces the doc dicts between here and process_batch.
        point_id = vector_point_id(
            vector_point_key(doc, chunk_number=0, document_type="content_file")
        )
        # Missing point or differing/missing stored checksum -> regenerate
        # (self-heals failed or purged points on the next load).
        should_generate = (
            point_id not in stored_payloads
            or stored_payloads[point_id].get("checksum") != doc["checksum"]
        )
        if not should_generate:
            """
            Just update the payload and continue
            """
            update_content_file_payload(doc)
            continue
        """
        if we are generating embeddings then
        the content and number of chunk have changed
        so we need to remove all old points
        """
        # Remove old points directly to prevent re-fetching content
        remove_params = {
            "key": doc["key"],
            "resource_readable_id": doc["resource_readable_id"],
            "platform": (doc.get("platform") or {}).get("code"),
        }
        if doc.get("run_readable_id"):
            remove_params["run_readable_id"] = doc["run_readable_id"]

        remove_points_matching_params(
            remove_params, collection_name=CONTENT_FILES_COLLECTION_NAME
        )

        if _is_markdown_content(doc):
            split_docs = _chunk_markdown_documents(embedding_context, doc)
        else:
            split_docs = _chunk_documents([embedding_context], [doc])

        # Identify non-empty chunks and their original indices
        valid_chunks = [(i, d) for i, d in enumerate(split_docs) if d.page_content]

        if not valid_chunks:
            continue

        split_texts = [d.page_content for _, d in valid_chunks]
        resource_vector_point_id = vector_point_id(vector_point_key(doc))

        for i in range(0, len(split_texts), request_chunk_size):
            chunk_texts = split_texts[i : i + request_chunk_size]
            dense_chunk_embeddings = encoder_dense.embed_documents(chunk_texts)
            sparse_chunk_embeddings = encoder_sparse.embed_documents(chunk_texts)

            for j, dense_embedding in enumerate(dense_chunk_embeddings):
                # Map back to the original valid_chunk index
                relative_index = i + j
                if relative_index >= len(valid_chunks):
                    break
                chunk_id, split_doc = valid_chunks[relative_index]

                metadata = _with_run_readable_id_fallback(
                    {
                        "resource_point_id": str(resource_vector_point_id),
                        "chunk_number": chunk_id,
                        "chunk_content": split_doc.page_content,
                        **{
                            key: split_doc.metadata[key]
                            for key in QDRANT_CONTENT_FILE_PARAM_MAP
                            if key in split_doc.metadata
                        },
                    }
                )

                point_id = vector_point_id(
                    vector_point_key(
                        doc, chunk_number=chunk_id, document_type="content_file"
                    )
                )

                yield models.PointStruct(
                    id=point_id,
                    payload=metadata,
                    vector={
                        encoder_dense.model_short_name(): dense_embedding,
                        encoder_sparse.model_short_name(): sparse_chunk_embeddings[j],
                    },
                )
            # Explicitly free memory for large chunks
            del chunk_texts
            del dense_chunk_embeddings
            del sparse_chunk_embeddings
            gc.collect()


def _iter_serialized_content_files(ids):
    for id_batch in chunks(
        ids, chunk_size=settings.QDRANT_CONTENT_FILE_SERIALIZATION_CHUNK_SIZE
    ):
        yield from serialize_bulk_content_files(id_batch)


def _summarize_content_files_for_embedding(
    docs_batch, fill_summary_content_ids, changed_summary_content_ids
):
    if not fill_summary_content_ids and not changed_summary_content_ids:
        return docs_batch

    from learning_resources.content_summarizer import ContentSummarizer

    summarizer = ContentSummarizer()
    if fill_summary_content_ids:
        summarizer.summarize_content_files_by_ids(
            fill_summary_content_ids, overwrite=False
        )

    failed_changed_ids = set()
    if changed_summary_content_ids:
        statuses = summarizer.summarize_content_files_by_ids(
            changed_summary_content_ids, overwrite=True
        )
        failed_changed_ids = {
            content_file_id
            for content_file_id, status in zip(
                changed_summary_content_ids, statuses or []
            )
            if "failed" in str(status).lower()
        }

    refreshed_docs = list(
        _iter_serialized_content_files([doc["id"] for doc in docs_batch])
    )
    if failed_changed_ids:
        # Keep the old Qdrant checksum so the next run retries summary generation.
        refreshed_docs = [
            doc for doc in refreshed_docs if doc["id"] not in failed_changed_ids
        ]
    return refreshed_docs


def embed_learning_resources(ids, resource_type, overwrite):  # noqa: PLR0915, C901
    """
    Embed learning resources

    Args:
        ids (list of int): Ids of learning resources to embed
        resource_type (str): Type of learning resource to embed
    """

    if (
        resource_type not in LEARNING_RESOURCE_TYPES
        and resource_type != CONTENT_FILE_TYPE
    ):
        return

    ensure_qdrant_collections()
    if resource_type != CONTENT_FILE_TYPE:
        serialized_resources = list(serialize_bulk_learning_resources(ids))
        points = [
            (vector_point_id(vector_point_key(serialized)), serialized)
            for serialized in serialized_resources
        ]
        if not overwrite:
            filtered_point_ids = filter_existing_qdrant_points_by_ids(
                [point[0] for point in points],
                collection_name=RESOURCES_COLLECTION_NAME,
            )
            serialized_resources = [
                point[1] for point in points if point[0] in filtered_point_ids
            ]

        collection_name = RESOURCES_COLLECTION_NAME
        client = qdrant_client(collection_name)

        # A resource's current point is either upserted below or already exists
        # and had its payload refreshed; any other point carrying its database
        # id is stale, whether or not the resource was re-embedded this run.
        current_point_ids = {}
        points = _process_resource_embeddings(
            serialized_resources, refreshed_point_ids=current_point_ids
        )
        points = list(points) if points else None
        for point in points or []:
            if (point.payload or {}).get("id") is not None:
                current_point_ids[point.payload["id"]] = point.id
        stale_points_filter = _stale_resource_points_filter(current_point_ids)
        # Before the resource batch: a retry or the next run skips resources
        # whose points exist, so the metadata chunks have to be written first
        _embed_course_metadata_as_contentfile(serialized_resources)
    else:
        serialized_resources = _iter_serialized_content_files(ids)

        # Batching parameters
        current_batch_docs = []
        current_batch_size = 0

        collection_name = CONTENT_FILES_COLLECTION_NAME
        client = qdrant_client(collection_name)

        def process_batch(docs_batch):
            """Process a batch of documents"""
            fill_summary_content_ids = []
            changed_summary_content_ids = []

            contentfile_points = [
                (
                    vector_point_id(
                        vector_point_key(
                            doc, chunk_number=0, document_type="content_file"
                        )
                    ),
                    doc,
                )
                for doc in docs_batch
            ]
            # One batched lookup serves the existence filter, the summary-change
            # check, and the embed gate in _generate_content_file_points.
            stored_payloads = _stored_content_payloads(
                [point[0] for point in contentfile_points]
            )
            if not overwrite:
                docs_batch = [
                    doc
                    for point_id, doc in contentfile_points
                    if point_id not in stored_payloads
                ]
                contentfile_points = [
                    point
                    for point in contentfile_points
                    if point[0] not in stored_payloads
                ]
            for point_id, resource in contentfile_points:
                if (
                    resource.get("summary")
                    or resource.get("require_summaries")
                    or ContentFile.objects.exclude(summary="")
                    .filter(run__id=resource.get("run_id"))
                    .exists()
                ):
                    stored_checksum = stored_payloads.get(point_id, {}).get("checksum")
                    # A missing point or missing stored checksum must not force
                    # an expensive summary rewrite by itself; the embed gate
                    # still regenerates embeddings for those.
                    if (
                        overwrite
                        and stored_checksum is not None
                        and stored_checksum != resource.get("checksum")
                    ):
                        changed_summary_content_ids.append(resource["id"])
                    else:
                        fill_summary_content_ids.append(resource["id"])

            docs_batch = _summarize_content_files_for_embedding(
                docs_batch,
                fill_summary_content_ids,
                changed_summary_content_ids,
            )

            points_generator_iter = _generate_content_file_points(
                docs_batch, stored_payloads
            )
            points_upload_batch = []

            for point in points_generator_iter:
                points_upload_batch.append(point)
                if len(points_upload_batch) >= settings.QDRANT_POINT_UPLOAD_BATCH_SIZE:
                    client.batch_update_points(
                        collection_name=collection_name,
                        update_operations=[
                            models.UpsertOperation(
                                upsert=models.PointsList(
                                    points=points_upload_batch,
                                )
                            ),
                        ],
                        wait=False,
                    )
                    points_upload_batch = []

            if points_upload_batch:
                client.batch_update_points(
                    collection_name=collection_name,
                    update_operations=[
                        models.UpsertOperation(
                            upsert=models.PointsList(
                                points=points_upload_batch,
                            )
                        ),
                    ],
                    wait=False,
                )

            # Explicit deletions to help GC
            del points_generator_iter
            del points_upload_batch

        # We don't delete docs_batch here because it's a reference passed in,
        # but the caller clears the list.

        for doc in serialized_resources:
            current_batch_docs.append(doc)
            current_batch_size += len(doc.get("content", "") or "")

            if current_batch_size >= settings.QDRANT_BATCH_SIZE_BYTES:
                process_batch(current_batch_docs)
                current_batch_docs = []
                current_batch_size = 0
                gc.collect()

        # Process remaining
        if current_batch_docs:
            process_batch(current_batch_docs)
            current_batch_docs = []
            gc.collect()

        points = None  # Handled inside the loop
        stale_points_filter = None
    update_operations = []
    if points:
        update_operations.append(
            models.UpsertOperation(
                upsert=models.PointsList(
                    points=points,
                )
            )
        )
    if stale_points_filter:
        # Runs even when nothing was re-embedded, so duplicates of resources
        # whose payload was only refreshed are cleaned up too.
        update_operations.append(
            models.DeleteOperation(
                delete=models.FilterSelector(filter=stale_points_filter)
            )
        )
    if update_operations:
        client.batch_update_points(
            collection_name=collection_name,
            update_operations=update_operations,
            wait=False,
        )


def _stale_resource_points_filter(current_point_ids):
    """
    Return a filter matching the stale points of the given resources.

    A resource point's id derives from its platform and readable_id, so a change
    to either embeds the resource under a new id and leaves the old point
    behind. A stale point carries the same database id in its payload but is not
    the resource's current point, which is excluded so it is never the one
    deleted.

    Args:
        current_point_ids (dict): {resource id: current point id}
    Returns:
        Filter or None: None when there are no resources
    """
    conditions = [
        models.Filter(
            must=[
                models.FieldCondition(
                    key="id", match=models.MatchValue(value=resource_id)
                )
            ],
            must_not=[models.HasIdCondition(has_id=[point_id])],
        )
        for resource_id, point_id in current_point_ids.items()
    ]
    # An empty `should` matches every point -- never return one.
    return models.Filter(should=conditions) if conditions else None


def qdrant_content_files(resources):
    """
    Select the visible content files of every run of, or attached directly
    to, the published or test_mode resources in the `resources` queryset.
    Unlike OpenSearch (see learning_resources_search.utils.opensearch_runs),
    Qdrant carries every run, not just the best one.
    Assessments are left out.
    """
    eligible = resources.filter(Q(published=True) | Q(test_mode=True))
    return (
        ContentFile.objects.visible()
        .filter(
            Q(run__learning_resource__in=eligible) | Q(learning_resource__in=eligible)
        )
        .exclude(ASSESSMENT_Q)
    )


def resources_payload_selector():
    """
    Return the `with_payload` value to use for the resources collection.

    When hits are served from the payload we want everything the API response
    needs, minus the indexing-only keys. Otherwise we only need the two fields
    the database hydration path looks resources up by.
    """
    if settings.VECTOR_SEARCH_RESOURCES_FROM_PAYLOAD:
        return models.PayloadSelectorExclude(exclude=RESOURCES_PAYLOAD_EXCLUDE)
    return RESOURCES_RETRIEVE_PAYLOAD


def _without_keys(items, drop_keys):
    """Drop drop_keys from every dict in a list, leaving non-dicts alone"""
    return [
        {key: value for key, value in item.items() if key not in drop_keys}
        if isinstance(item, dict)
        else item
        for item in items
    ]


def _trim_indexing_only_list_fields(payload):
    """
    Drop indexing-only keys the Qdrant payload selector cannot reach.

    Selectors descend into objects but not into lists of objects, so anything
    the indexing serializer adds *inside* a list survives the exclude and has
    to be removed here:

    - course.course_numbers[] carries sort_coursenum and primary, which
      SearchCourseNumberSerializer adds on top of CourseNumberSerializer.
    - content_files[] is re-serialized with the full ContentFileSerializer for
      nested search, so it carries the large text fields that the API's
      NestedContentFileSerializer omits. The rest of the field must survive:
      document and video responses declare it, and search cards use
      content_files[0].image_src as the thumbnail fallback.
    """
    trimmed = payload

    course = payload.get("course")
    if isinstance(course, dict) and isinstance(course.get("course_numbers"), list):
        trimmed = {
            **trimmed,
            "course": {
                **course,
                "course_numbers": _without_keys(
                    course["course_numbers"], COURSE_NUMBER_INDEXING_ONLY_FIELDS
                ),
            },
        }

    content_files = payload.get("content_files")
    if isinstance(content_files, list):
        trimmed = {
            **trimmed,
            "content_files": _without_keys(content_files, CONTENT_FILE_LARGE_FIELDS),
        }

    return trimmed


def _resource_payload_hits(search_result):
    """
    Build resource hits from the Qdrant payloads themselves.

    The payload is the resource as the indexing serializer wrote it, so no
    database hydration is required -- but a payload written before a field was
    added carries no such key until it is reindexed, which the response
    serializer makes up for. Dedupes on the resource and preserves the Qdrant
    ranking, the same way the hydrated path does.
    """
    hits = []
    seen = set()
    for hit in search_result:
        payload = hit.payload or {}
        if not payload.get("readable_id"):
            continue
        key = _resource_hit_key(payload)
        platform_key = (
            "platform_readable_id",
            _resource_platform_key(
                (payload.get("platform") or {}).get("code"), payload["readable_id"]
            ),
        )
        if key in seen or platform_key in seen:
            continue
        seen.update((key, platform_key))
        hits.append(_trim_indexing_only_list_fields(payload))
    return hits


def _resource_platform_key(platform_code, readable_id):
    return f"{platform_code or ''}:{readable_id}"


def _resource_hit_key(payload):
    """
    Return the key a resource hit is deduped on.

    The database id is stable across platform and readable_id changes, which
    alter the point id and can leave a stale point for the same resource behind.
    Points loaded from external systems may carry no id, so those fall back to
    platform:readable_id.
    """
    if payload.get("id") is not None:
        return ("id", payload["id"])
    return (
        "platform_readable_id",
        _resource_platform_key(
            (payload.get("platform") or {}).get("code"), payload.get("readable_id")
        ),
    )


def _resource_vector_hits(search_result):
    """
    Hydrate resource hits from the database, deduped and in Qdrant ranking order.

    Resources are looked up by the payload's database id, which survives
    platform and readable_id changes. Points with no id (e.g. loaded from an
    external system) are looked up by platform:readable_id instead.
    """
    keys = list(
        dict.fromkeys(
            _resource_hit_key(hit.payload)
            for hit in search_result
            if hit.payload and hit.payload.get("readable_id")
        )
    )
    resource_ids = [value for kind, value in keys if kind == "id"]
    readable_ids = [
        hit.payload["readable_id"]
        for hit in search_result
        if hit.payload
        and hit.payload.get("readable_id")
        and hit.payload.get("id") is None
    ]
    resources = (
        LearningResource.objects.for_serialization().filter(
            Q(id__in=resource_ids) | Q(readable_id__in=readable_ids)
        )
        if keys
        else []
    )
    resources_by_key = {}
    for resource in resources:
        resources_by_key[("id", resource.id)] = resource
        resources_by_key[
            (
                "platform_readable_id",
                _resource_platform_key(
                    resource.platform.code if resource.platform else "",
                    resource.readable_id,
                ),
            )
        ] = resource

    # Re-order to match the Qdrant ranking. A point with an id and one without
    # can still resolve to the same resource, so dedupe on the row as well.
    ordered_resources = []
    seen = set()
    for key in keys:
        resource = resources_by_key.get(key)
        if resource is None or resource.id in seen:
            continue
        seen.add(resource.id)
        ordered_resources.append(resource)

    return LearningResourceSerializer(ordered_resources, many=True).data


async def check_missing_content_file_ids(edx_module_ids, collection_name):
    """
    Log requested edx_module_ids missing from the DB (not_in_db) or present in
    the DB but absent from the Qdrant index (not_in_index). Probes existence
    directly, independent of q/other request filters.
    """
    # Trim edge whitespace so the exact-match DB/Qdrant probes below can't
    # produce false misses for ids that differ only by transport junk.
    edx_module_ids = [
        eid
        for eid in ((eid or "").strip() for eid in edx_module_ids)
        if is_loggable_missing_content_id(eid)
    ]
    if not edx_module_ids:
        return
    present = await sync_to_async(present_edx_module_ids)(edx_module_ids)
    for missing in set(edx_module_ids) - present:
        log_missing_content_file(
            missing, reason="not_in_db", source="vector_content_files_search"
        )
    if not present:
        return
    client = async_qdrant_client(collection_name)

    async def _check_index(edx_module_id):
        count_filter = qdrant_query_conditions(
            {"edx_module_id": [edx_module_id]}, collection_name=collection_name
        )
        if count_filter is None:
            # Can't scope a count to this id on this collection (e.g. a
            # collection_name override) -> skip rather than count the whole
            # collection, which would mask a real not_in_index gap.
            return
        # exact=True: an approximate 0 would create a false not_in_index alert.
        result = await client.count(
            collection_name=collection_name, count_filter=count_filter, exact=True
        )
        if result.count == 0:
            log_missing_content_file(
                edx_module_id,
                reason="not_in_index",
                source="vector_content_files_search",
            )

    await asyncio.gather(*(_check_index(eid) for eid in present))


def _content_file_vector_hits(search_result):
    run_readable_ids = [hit.payload.get("run_readable_id") for hit in search_result]
    keys = [hit.payload.get("key") for hit in search_result]

    serialized_content_files = ContentFileSerializer(
        ContentFile.objects.for_serialization()
        .filter(key__in=keys)
        .filter(
            Q(run__run_id__in=run_readable_ids)
            | Q(run__isnull=True, learning_resource__readable_id__in=run_readable_ids)
        ),
        many=True,
    ).data
    results = []
    contentfiles_dict = {}
    # Run-less content files (e.g. marketing pages) serialize without a
    # run_readable_id; their Qdrant payloads carry the resource readable_id
    # in that field instead, so key them the same way here.
    [
        contentfiles_dict.update(
            {
                (
                    cf.get("run_readable_id") or cf.get("resource_readable_id"),
                    cf["key"],
                ): cf
            }
        )
        for cf in serialized_content_files
    ]
    results = []
    for hit in search_result:
        payload = hit.payload
        serialized = contentfiles_dict.get(
            (payload.get("run_readable_id"), payload.get("key"))
        )
        if serialized:
            if "content" in serialized:
                serialized.pop("content")
            payload.update(serialized)
        results.append(payload)
    return results


def _merge_dicts(dicts):
    """
    Return a dictionary with keys and values that are common across all input dicts
    """
    if not dicts:
        return {}
    common_keys = set.intersection(*(set(d.keys()) for d in dicts))
    result = {}
    for key in common_keys:
        values = [d[key] for d in dicts]
        if all(v == values[0] for v in values):
            result[key] = values[0]
    return result


def vector_point_key(
    serialized_document, chunk_number=0, document_type="learning_resource"
):
    """
    Generate a consistent unique id for a vector point based on the document type

    Args:
        serialized_document (dict): The serialized document
        to generate the key for
        chunk_number (int): The chunk number for content files
        document_type (str): The type of document
    Returns:
        str: A unique key for the vector point
    """
    platform = (serialized_document.get("platform") or {}).get("code", "")
    if document_type == "learning_resource":
        readable_id = serialized_document.get("readable_id") or serialized_document.get(
            "resource_readable_id"
        )
        return f"{platform}.{readable_id}"
    elif document_type == "course_information":
        return (
            f"{platform}."
            f"{serialized_document['readable_id']}."
            f"course_information.{chunk_number}"
        )
    elif document_type == "content_file":
        return (
            f"{platform}."
            f"{serialized_document['resource_readable_id']}."
            f"{serialized_document.get('run_readable_id', '')}."
            f"{serialized_document['key']}."
            f"{chunk_number}"
        )
    else:
        msg = "Invalid document type for vector point key"
        raise ValueError(msg)


def document_exists(document, collection_name=RESOURCES_COLLECTION_NAME):
    client = qdrant_client(collection_name)
    count_result = client.count(
        collection_name=collection_name,
        count_filter=qdrant_query_conditions(document, collection_name=collection_name),
    )
    return count_result.count > 0


async def async_qdrant_aggregations(
    aggregation_keys: list,
    params: dict,
    collection_name: str = RESOURCES_COLLECTION_NAME,
) -> dict:
    """
    Compute facet aggregations from Qdrant for each requested field.
    Issues one concurrent facet query per aggregation key and returns results
    in the same shape used by the OpenSearch aggregation API:
    ``{"delivery": [{"key": "online", "doc_count": 24}, ...], ...}``
    Args:
        aggregation_keys: list of aggregation parameter names.
            Must be valid keys in the collection's param map
            (e.g. ``QDRANT_RESOURCE_PARAM_MAP``).
        params: dict of all search parameters, which are used to construct
            a Qdrant ``models.Filter`` for each facet query.
        collection_name: name of the Qdrant collection to query.
    Returns:
        dict mapping each requested aggregation name to a list of
        ``{"key": str, "doc_count": int}`` dicts sorted by
        ``doc_count`` descending.
    """
    if not aggregation_keys:
        return {}

    param_map = collection_param_map(collection_name)
    client = async_qdrant_client(collection_name)

    async def _get_facet(agg_key: str):
        qdrant_field = param_map.get(agg_key)
        if not qdrant_field:
            return agg_key, []

        filtered_params = {
            k: v for k, v in params.items() if k.partition("__")[0] != agg_key
        }
        facet_filter = qdrant_query_conditions(
            filtered_params, collection_name=collection_name
        )

        result = await client.facet(
            collection_name=collection_name,
            key=qdrant_field,
            facet_filter=facet_filter,
            limit=100,
        )
        hits = [
            {
                "key": str(hit.value).lower()
                if isinstance(hit.value, bool)
                else str(hit.value),
                "doc_count": hit.count,
            }
            for hit in result.hits
        ]
        hits.sort(key=lambda x: x["doc_count"], reverse=True)
        return agg_key, hits

    results = await asyncio.gather(*[_get_facet(key) for key in aggregation_keys])
    return dict(results)


def best_run_ids_for_resources(readable_ids):
    """
    Resolve the run_id values a resource_readable_id content-file query should
    be restricted to.

    Non-test_mode course -> its best run only.
    test_mode course     -> all its published runs (matches OpenSearch indexing).
    Course with no published run -> contributes nothing.

    Args:
        readable_ids (list[str]): resource readable_id values from the request

    Returns:
        list[str]: LearningResourceRun.run_id values to filter on
    """
    # Prefetch published runs into _published_runs so both best_run and the
    # test_mode branch resolve without a per-resource query (avoids an N+1).
    resources = LearningResource.objects.filter(
        readable_id__in=readable_ids
    ).prefetch_related(
        Prefetch(
            "runs",
            queryset=LearningResourceRun.objects.filter(published=True).order_by(
                "start_date", "enrollment_start", "id"
            ),
            to_attr="_published_runs",
        )
    )
    run_ids = []
    for resource in resources:
        if resource.test_mode:
            run_ids.extend(run.run_id for run in resource.published_runs)
        elif resource.best_run:
            run_ids.append(resource.best_run.run_id)
    return run_ids


def best_run_id_for_resource(resource_id):
    """
    Resolve the single run_id a one-resource content-file query should be
    restricted to.

    Args:
        resource_id (int): the resource primary key

    Returns:
        str | None: the best run's run_id, or None if the resource has no
            published run (or does not exist)
    """
    resource = LearningResource.objects.filter(id=resource_id).first()
    best_run = resource.best_run if resource else None
    return best_run.run_id if best_run else None


async def async_content_file_chunks_for_resource(
    resource: LearningResource, query_string: str, limit: int = 50
):
    """
    Dense vector search over one resource's content-file chunks.

    Args:
        resource (LearningResource): the resolved resource to retrieve chunks
            for
        query_string (str): the retrieval query
        limit (int): maximum number of chunks to return

    Returns:
        list[dict]: chunk payloads, highest scoring first, each with the
            Qdrant point id added as "point_id"
    """
    client = async_qdrant_client(CONTENT_FILES_SEARCH_COLLECTION_NAME)
    encoder_dense = dense_encoder()
    encoder_dense.cache = True

    readable_id = resource.readable_id
    run_id = await db_sync_to_async(best_run_id_for_resource)(resource.id)
    search_filter = qdrant_query_conditions(
        {"run_readable_id": [run_id, readable_id] if run_id else [readable_id]},
        collection_name=CONTENT_FILES_SEARCH_COLLECTION_NAME,
    )
    dense_query = await db_sync_to_async(encoder_dense.embed_query)(query_string)
    result = await client.query_points(
        collection_name=CONTENT_FILES_SEARCH_COLLECTION_NAME,
        query=dense_query,
        using=encoder_dense.model_short_name(),
        query_filter=search_filter,
        with_vectors=False,
        with_payload=CONTENT_FILES_RETRIEVE_PAYLOAD,
        limit=limit,
    )
    return [
        {**(point.payload or {}), "point_id": str(point.id)} for point in result.points
    ]


def qdrant_query_conditions(params, collection_name=RESOURCES_COLLECTION_NAME):
    """
    Return a list of Qdrant FieldCondition objects based on params
    """

    qdrant_param_map = collection_param_map(collection_name)
    if not params or not qdrant_param_map:
        return None
    must = []
    must_not = []

    for param, value in params.items():
        if value is None:
            continue

        base_param, _, lookup = param.partition("__")

        if base_param not in qdrant_param_map:
            continue

        qdrant_key = qdrant_param_map[base_param]

        if lookup == "isnull":
            condition = models.IsNullCondition(
                is_null=models.PayloadField(key=qdrant_key)
            )
            (must if value is True else must_not).append(condition)

        elif lookup == "isempty":
            key = qdrant_key.replace("[].name", "")
            condition = models.IsEmptyCondition(is_empty=models.PayloadField(key=key))
            (must if value is True else must_not).append(condition)

        elif isinstance(value, list):
            # Single-item bool lists must use MatchValue; all others use MatchAny
            match_condition = (
                models.MatchValue(value=value[0])
                if len(value) == 1 and isinstance(value[0], bool)
                else models.MatchAny(any=value)
            )
            must.append(models.FieldCondition(key=qdrant_key, match=match_condition))

        else:
            must.append(
                models.FieldCondition(
                    key=qdrant_key, match=models.MatchValue(value=value)
                )
            )

    if must or must_not:
        return models.Filter(must=must, must_not=must_not)

    return None


def filter_existing_qdrant_points_by_ids(
    point_ids, collection_name=RESOURCES_COLLECTION_NAME
):
    """
    Return only points that dont exist in qdrant
    """
    client = qdrant_client(collection_name)
    # existence check only: payloads/vectors would be fetched and discarded, and for
    # content files the payload carries the chunked text
    response = client.retrieve(
        collection_name=collection_name,
        ids=point_ids,
        with_payload=False,
        with_vectors=False,
    )
    existing = {record.id for record in response}
    return [point_id for point_id in point_ids if point_id not in existing]


def filter_existing_qdrant_points(
    values,
    lookup_field="readable_id",
    collection_name=RESOURCES_COLLECTION_NAME,
):
    """
    Return only values that dont exist in qdrant
    """
    client = qdrant_client(collection_name)
    results = client.scroll(
        collection_name=collection_name,
        scroll_filter=models.Filter(
            must=models.FieldCondition(
                key=lookup_field, match=models.MatchAny(any=values)
            )
        ),
    )
    next_page_offset = results[1]
    existing_values = [point.payload[lookup_field] for point in results[0]]
    # go page by page to fetch all existing readable ids
    while next_page_offset:
        results = client.scroll(
            collection_name=collection_name,
            scroll_filter=models.Filter(
                must=models.FieldCondition(
                    key=lookup_field, match=models.MatchAny(any=values)
                )
            ),
            offset=next_page_offset,
        )
        existing_values.extend([point.payload[lookup_field] for point in results[0]])
        next_page_offset = results[1]
    return [value for value in values if value not in existing_values]


def assessment_point_groups(key_batch_size=500):
    """
    Yield (platform, resource_readable_id, run_readable_id, keys) for every
    assessment content file, whatever its state, with at most key_batch_size
    keys per tuple. Reads identity columns only; the resource is picked the
    way ContentFileSerializer.get_learning_resource picks it, and a run-less
    file's run_readable_id is its resource's, as in its payload
    (_with_run_readable_id_fallback).
    """
    resource_readable_id = Coalesce(
        "run__learning_resource__readable_id",
        "learning_resource__readable_id",
        "direct_learning_resource__readable_id",
    )
    rows = (
        ContentFile.objects.assessments()
        .annotate(
            platform_code=Coalesce(
                "run__learning_resource__platform__code",
                "learning_resource__platform__code",
                "direct_learning_resource__platform__code",
            ),
            resource_readable_id=resource_readable_id,
            run_readable_id=Coalesce("run__run_id", resource_readable_id),
        )
        .order_by("platform_code", "resource_readable_id", "run_readable_id", "key")
        .values_list("platform_code", "resource_readable_id", "run_readable_id", "key")
        .iterator(chunk_size=5000)
    )
    group, keys = None, []
    for platform, resource_readable_id, run_readable_id, key in rows:
        current = (platform, resource_readable_id, run_readable_id)
        if keys and (current != group or len(keys) >= key_batch_size):
            yield (*group, keys)
            keys = []
        group = current
        keys.append(key)
    if keys:
        yield (*group, keys)


def assessment_points_filter(platform, resource_readable_id, run_readable_id, keys):
    """
    Return the Qdrant filter for the points of these files of one run, matched
    on the fields a content file point's identity is built from (vector_point_key).
    Both counting and deleting use it, so they match the same points.
    """
    if not keys or not run_readable_id:
        # Without either the filter would reach other files or other runs
        msg = "keys and run_readable_id are required"
        raise ValueError(msg)
    params = {
        "platform": platform,
        "resource_readable_id": resource_readable_id,
        "run_readable_id": run_readable_id,
        "key": list(keys),
    }
    return qdrant_query_conditions(
        params, collection_name=CONTENT_FILES_COLLECTION_NAME
    )


def remove_qdrant_records(ids, resource_type):
    if resource_type != CONTENT_FILE_TYPE:
        serialized_documents = serialize_bulk_learning_resources(ids)
        collection_name = RESOURCES_COLLECTION_NAME
        lookup_keys = ["readable_id", "platform"]
    else:
        serialized_documents = serialize_bulk_content_files(ids)
        collection_name = CONTENT_FILES_COLLECTION_NAME
        lookup_keys = ["platform", "run_readable_id", "resource_readable_id", "key"]
    for doc in serialized_documents:
        params = {}
        for key in lookup_keys:
            if key in doc:
                value = doc[key]
                if key == "platform" and isinstance(value, dict):
                    value = value.get("code")
                if value is not None:
                    params[key] = value
        if params:
            remove_points_matching_params(params, collection_name=collection_name)
    if resource_type != CONTENT_FILE_TYPE and ids:
        # Also catch stale points the resources left behind under an old
        # platform or readable_id, which the current values above cannot match.
        qdrant_client(collection_name).delete(
            collection_name=collection_name,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="id", match=models.MatchAny(any=list(ids))
                        )
                    ]
                )
            ),
            wait=False,
        )


def remove_points_matching_params(
    params,
    collection_name=RESOURCES_COLLECTION_NAME,
):
    """
    Delete points from Qdrant matching the provided params
    """
    client = qdrant_client(collection_name)
    qdrant_conditions = qdrant_query_conditions(params, collection_name=collection_name)
    if qdrant_conditions:
        """
        Make sure the conditions have at least one
        condition otherwise all records are dropped
        """
        client.delete(
            collection_name=collection_name,
            points_selector=models.FilterSelector(
                filter=qdrant_conditions,
            ),
            wait=False,
        )


def retrieve_points_matching_params(
    params,
    collection_name=RESOURCES_COLLECTION_NAME,
    *,
    with_vectors=False,
):
    """
    Retrieve points from Qdrant matching params and yield them one by one.
    """
    client = qdrant_client(collection_name)
    search_filter = qdrant_query_conditions(params, collection_name=collection_name)
    if not search_filter:
        return

    next_page_offset = None

    while True:
        results = client.scroll(
            collection_name=collection_name,
            scroll_filter=search_filter,
            offset=next_page_offset,
            with_vectors=with_vectors,
        )
        points, next_page_offset = results

        yield from points

        if not next_page_offset:
            break


def custom_score_formula(
    collection_name: str, boost_overrides: dict[str, float] | None = None
) -> list[models.MultExpression]:
    """
    Build the boost terms from VECTOR_SEARCH_SCORE_BOOST, to be added to the
    score.

    Each term is `boost * condition * $score`, so summing it in multiplies a
    matching point's score by (1 + boost). Proportional rather than a fixed
    number of score units: a point can then only overtake one it was already
    within (1 + boost) of, and the same weight works on either arm's score
    scale.

    boost_overrides maps a boost entry's "name" to a replacement amount, on the
    same terms, so a request can tune a boost without a deploy.
    """
    score_params = VECTOR_SEARCH_SCORE_BOOST.get(collection_name)
    score_expressions = []
    if score_params:
        for score_param in score_params:
            name = score_param.get("name")
            override = (boost_overrides or {}).get(name) if name else None
            amount = override if override is not None else score_param.get("boost", 0)
            conditions = qdrant_query_conditions(
                score_param.get("params"), collection_name=collection_name
            )
            if conditions is None:
                continue
            score_expressions.append(
                # A condition is 1 for a matching point, 0 for every other
                models.MultExpression(mult=[amount, conditions, "$score"])
            )
    return score_expressions


def completeness_penalty_expression(
    collection_name: str,
    weight: float | None = None,
) -> models.NegExpression | None:
    """
    Build the incompleteness penalty term: -weight * (1 - completeness) *
    $score, to be added to the score.

    Proportional for the same reason the boost is (see custom_score_formula):
    it can cost a resource at most `weight` of its own score.

    None when the penalty is disabled or the collection has no completeness.
    `weight` overrides the setting when it is not None.
    """
    if collection_name != RESOURCES_COLLECTION_NAME:
        return None
    if weight is None:
        weight = settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT
    weight = max(weight or 0, 0)
    if not weight:
        return None
    return models.NegExpression(
        neg=models.MultExpression(
            mult=[
                weight,
                models.SumExpression(
                    sum=[1, models.NegExpression(neg=COMPLETENESS_PAYLOAD_KEY)]
                ),
                "$score",
            ]
        )
    )


def staleness_penalty_expression(
    collection_name: str,
    now: datetime,
    weight: float | None = None,
    horizon_years: float | None = None,
) -> models.NegExpression | None:
    """
    Build the staleness penalty term: -weight * (1 - decay) * $score, where
    decay ramps linearly from 1 at `now` to 0 at
    VECTOR_SEARCH_STALENESS_HORIZON_YEARS, so the penalty saturates at `weight`
    of the resource's own score. Proportional for the reason given in
    completeness_penalty_expression.

    Applied only where NEXT_START_DATE is absent. An upcoming run is what
    exempts a resource, not a missing age date -- see
    RESOURCE_AGE_DATE_PAYLOAD_KEY for why those are not the same thing.

    None when the penalty is disabled or the collection has no resource age.
    `weight` and `horizon_years` override their settings when they are not None.
    """
    if collection_name != RESOURCES_COLLECTION_NAME:
        return None
    if weight is None:
        weight = settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT
    weight = max(weight or 0, 0)
    if horizon_years is None:
        horizon_years = settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS
    horizon_years = horizon_years or 0
    if not weight or horizon_years <= 0:
        return None
    return models.NegExpression(
        neg=models.MultExpression(
            mult=[
                weight,
                # 1 with no upcoming run, 0 with one
                models.Filter(
                    must=[
                        models.IsEmptyCondition(
                            is_empty=models.PayloadField(
                                key=NEXT_START_DATE_PAYLOAD_KEY
                            )
                        )
                    ]
                ),
                models.SumExpression(
                    sum=[
                        1,
                        models.NegExpression(
                            neg=models.LinDecayExpression(
                                lin_decay=models.DecayParamsExpression(
                                    x=models.DatetimeKeyExpression(
                                        datetime_key=RESOURCE_AGE_DATE_PAYLOAD_KEY
                                    ),
                                    target=models.DatetimeExpression(
                                        datetime=now.isoformat()
                                    ),
                                    # Qdrant's linear decay is
                                    # 1 - (1 - midpoint) * age / scale, and it
                                    # rejects a midpoint of exactly 0 (it must be
                                    # in the open interval 0..1). Halving the
                                    # scale at the default midpoint gives the
                                    # same line -- 1 - age / horizon -- so decay
                                    # still reaches 0, a full penalty, at the
                                    # horizon rather than halfway to it.
                                    scale=horizon_years * SECONDS_PER_YEAR / 2,
                                    midpoint=0.5,
                                )
                            )
                        ),
                    ]
                ),
                "$score",
            ]
        )
    )


# Search parameters that override a score formula weight for a single request.
SCORE_FORMULA_OVERRIDE_PARAMS = (
    "program_boost",
    "staleness_penalty",
    "staleness_horizon_years",
    "completeness_penalty",
)


def score_formula_overrides(params: dict) -> dict[str, float | None]:
    """
    Pull the per-request score formula weight overrides out of request params,
    as keyword arguments for score_formula_query. A parameter the request left
    out is None, which keeps that weight at its setting.
    """
    return {key: params.get(key) for key in SCORE_FORMULA_OVERRIDE_PARAMS}


def score_formula_query(  # noqa: PLR0913
    collection_name: str,
    *,
    program_boost: float | None = None,
    staleness_penalty: float | None = None,
    staleness_horizon_years: float | None = None,
    completeness_penalty: float | None = None,
    include_penalties: bool = True,
) -> models.FormulaQuery | None:
    """
    Build a collection's rescoring formula: the score, plus the
    VECTOR_SEARCH_SCORE_BOOST boosts, minus the incompleteness and staleness
    penalties. None when none of them apply, so callers can skip rescoring
    entirely.

    Each weight falls back to its setting when passed None, so a request can
    override any of them individually (see score_formula_overrides).

    `include_penalties=False` drops the penalties, overrides and all, for an
    arm whose $score is not on the scale their weights were set against -- the
    sparse arm's BM25 scores. The boosts are proportional and need no such
    exclusion.
    """
    now = datetime.now(tz=UTC)
    boost_expressions = custom_score_formula(
        collection_name, boost_overrides={PROGRAM_SCORE_BOOST_NAME: program_boost}
    )
    penalties = []
    # Payload values to fall back on, so that a point missing one -- indexed
    # before the key existed, or a resource type that never carries it -- is
    # penalized for neither.
    defaults = {}

    completeness_expression = (
        completeness_penalty_expression(collection_name, weight=completeness_penalty)
        if include_penalties
        else None
    )
    if completeness_expression is not None:
        penalties.append(completeness_expression)
        defaults[COMPLETENESS_PAYLOAD_KEY] = 1.0

    staleness_expression = (
        staleness_penalty_expression(
            collection_name,
            now,
            weight=staleness_penalty,
            horizon_years=staleness_horizon_years,
        )
        if include_penalties
        else None
    )
    if staleness_expression is not None:
        penalties.append(staleness_expression)
        # Aged from the horizon, so an undated resource takes the full
        # penalty. Defaulting to `now` read "undatable" as "brand new".
        horizon_years = (
            staleness_horizon_years
            if staleness_horizon_years is not None
            else settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS
        )
        defaults[RESOURCE_AGE_DATE_PAYLOAD_KEY] = (
            now - timedelta(seconds=(horizon_years or 0) * SECONDS_PER_YEAR)
        ).isoformat()

    if not boost_expressions and not penalties:
        return None
    return models.FormulaQuery(
        formula=models.SumExpression(sum=["$score", *boost_expressions, *penalties]),
        defaults=defaults,
    )


def order_by_query(
    order_by: models.OrderBy, collection_name: str
) -> models.OrderByQuery | models.FormulaQuery:
    """
    Build the query that orders a prefetch's hits by a payload key.

    A plain OrderByQuery, unless the key is one a point can have no value for
    (see NULLABLE_ORDER_BY_KEYS), which order_by would drop rather than order
    last. Those are expressed as a rescoring formula instead: the score becomes
    the value itself -- negated to sort ascending, since a higher score ranks
    first either way -- and `defaults` gives a point missing the key a value
    beyond every real one (ORDER_BY_MISSING_VALUE), so it lands at the end with
    the rest of them.

    Scores are 32-bit, so dates within a couple of minutes of each other can
    order as equals. Start dates are hours apart at the very least, and the
    alternative is dropping most of the collection.

    Every valueless point ties at the sentinel score, so this tail comes back in
    point-id order, where the scroll path's equivalent tail (see
    QdrantView._scroll_missing_order_by_key) is ordered by created_on
    descending. The same request can therefore order its tail differently
    depending on whether a query string sends it down the formula path.
    """
    schema = COLLECTION_INDEX_MAP.get(collection_name, {}).get(order_by.key)
    if (
        order_by.key not in NULLABLE_ORDER_BY_KEYS
        # A nullable key of any other type would need its own sentinel value.
        or schema not in ORDER_BY_MISSING_VALUE
    ):
        return models.OrderByQuery(order_by=order_by)
    value = (
        models.DatetimeKeyExpression(datetime_key=order_by.key)
        if schema == models.PayloadSchemaType.DATETIME
        # A bare payload key reads a numeric value in a formula.
        else order_by.key
    )
    return models.FormulaQuery(
        formula=value
        if order_by.direction == models.Direction.DESC
        else models.NegExpression(neg=value),
        defaults={
            order_by.key: ORDER_BY_MISSING_VALUE[schema][
                order_by.direction or models.Direction.ASC
            ]
        },
    )
