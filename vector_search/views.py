import asyncio
import logging
import time
from collections import Counter
from itertools import chain

import grpc
from django.conf import settings
from django.utils.decorators import method_decorator
from drf_spectacular.utils import extend_schema, extend_schema_view
from qdrant_client import models
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from authentication.decorators import blocked_ip_exempt
from learning_resources.constants import GROUP_CONTENT_FILE_CONTENT_VIEWERS
from main.utils import cache_page_for_anonymous_users, db_sync_to_async
from main.views import AsyncAPIView
from vector_search.constants import (
    CONTENT_FILES_RETRIEVE_PAYLOAD,
    CONTENT_FILES_SEARCH_COLLECTION_NAME,
    DEFAULT_EMPTY_QUERY_ORDER_BY,
    NULLABLE_ORDER_BY_KEYS,
    ORDER_BY_MISSING_TAIL_DEFAULT,
    ORDER_BY_MISSING_TAIL_ORDER,
    RESOURCES_COLLECTION_NAME,
)
from vector_search.serializers import (
    ContentFileVectorSearchRequestSerializer,
    ContentFileVectorSearchResponseSerializer,
    LearningResourcesVectorSearchRequestSerializer,
    LearningResourcesVectorSearchResponseSerializer,
)
from vector_search.utils import (
    _content_file_vector_hits,
    _merge_dicts,
    _resource_payload_hits,
    _resource_vector_hits,
    async_qdrant_aggregations,
    async_qdrant_client,
    best_run_ids_for_resources,
    check_missing_content_file_ids,
    collection_param_map,
    content_vector,
    dense_content_vectors_supported,
    dense_encoder,
    order_by_query,
    qdrant_query_conditions,
    resource_content_sparse_vector_name,
    resource_content_vector_name,
    resources_payload_selector,
    score_formula_overrides,
    score_formula_query,
    sparse_encoder,
)

log = logging.getLogger(__name__)


# How long a check of the resources collection's content vectors is trusted
CONTENT_VECTORS_CHECK_SECONDS = 300
_content_vectors_checked = {}


class ContentVectorsUnavailableError(Exception):
    """A request asked for a content arm whose vector the collection lacks."""

    def __init__(self, field):
        super().__init__(field)
        self.field = field


async def _available_content_vectors():
    """
    Return the content vector names the resources collection has, checking at
    most every CONTENT_VECTORS_CHECK_SECONDS.

    Querying a vector the collection lacks (before update_qdrant_indexes adds
    it, or with a cloud-inference encoder) is a Qdrant error, not empty results.
    """
    wanted = (resource_content_vector_name(), resource_content_sparse_vector_name())
    now = time.monotonic()
    checked = _content_vectors_checked.get(wanted)
    if checked and now - checked[0] < CONTENT_VECTORS_CHECK_SECONDS:
        return checked[1]
    try:
        collection = await async_qdrant_client(
            RESOURCES_COLLECTION_NAME
        ).get_collection(RESOURCES_COLLECTION_NAME)
    except Exception:
        log.exception("Could not read the content vectors of the resources collection")
        return frozenset()
    params = collection.config.params
    names = set()
    for vectors in (params.vectors, params.sparse_vectors):
        if isinstance(vectors, dict):
            names.update(vectors)
    if not dense_content_vectors_supported():
        names.discard(wanted[0])
    available = frozenset(name for name in wanted if name in names)
    if missing := set(wanted) - available:
        log.warning(
            "Resources collection has no %s; skipping those content arms",
            ", ".join(sorted(missing)),
        )
    _content_vectors_checked[wanted] = (now, available)
    return available


async def _content_arm_weights(search_collection, keyword_weight, rescore_weight):
    """
    Return the RRF weights of the content keyword and rescore arms, 0 for an
    arm that won't run. A weight of None comes from the server setting.

    An arm whose vector the collection lacks is dropped if the setting turned
    it on, and refused (ContentVectorsUnavailableError) if the request did.
    """
    if search_collection != RESOURCES_COLLECTION_NAME:
        return 0, 0
    arms = {
        "content_keyword_weight": (
            keyword_weight,
            settings.VECTOR_SEARCH_CONTENT_KEYWORD_WEIGHT,
            resource_content_sparse_vector_name(),
        ),
        "content_rescore_weight": (
            rescore_weight,
            settings.VECTOR_SEARCH_CONTENT_RESCORE_WEIGHT,
            resource_content_vector_name(),
        ),
    }
    weights = {}
    available = None
    for field, (requested, configured, vector_name) in arms.items():
        weight = configured if requested is None else requested
        if field == "content_rescore_weight" and (
            settings.QDRANT_RESOURCE_CONTENT_MAX_CHUNKS <= 0
        ):
            # No chunks are embedded, so there is nothing to rescore with
            weight = 0
        if weight > 0:
            if available is None:
                available = await _available_content_vectors()
            if vector_name not in available:
                if requested is not None:
                    raise ContentVectorsUnavailableError(field)
                weight = 0
        weights[field] = weight
    return weights["content_keyword_weight"], weights["content_rescore_weight"]


def _normalize_score_cutoff(value, hybrid_search_enabled):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    min_score_cutoff = (
        settings.HYBRID_VECTOR_SEARCH_MIN_SCORE
        if hybrid_search_enabled
        else settings.DENSE_VECTOR_SEARCH_MIN_SCORE
    )
    return max(value, min_score_cutoff)


def _relative_score_floor(points, hybrid_search_enabled, ratio_override=None):
    """
    Trim a score-ordered result set to the hits that scored close enough to the
    query's own best hit.

    `ratio_override` replaces the search mode's configured ratio when it is not
    None, so the cutoff can be swept per request like the formula weights are
    (see score_formula_overrides).
    """
    ratio = (
        ratio_override
        if ratio_override is not None
        else (
            settings.HYBRID_VECTOR_SEARCH_MIN_SCORE_RATIO
            if hybrid_search_enabled
            else settings.DENSE_VECTOR_SEARCH_MIN_SCORE_RATIO
        )
    )
    ranked = list(points)
    if not ratio or not ranked:
        return points
    best_score = ranked[0].score
    # A fraction of a negative best score is above it, which would trim the
    # best hit. The penalties can put a whole result set under zero.
    if best_score <= 0:
        return points
    floor = best_score * ratio
    exempt = max(settings.VECTOR_SEARCH_MIN_CANDIDATES or 0, 1)
    # Scores descend, so this keeps a prefix
    return [
        point
        for rank, point in enumerate(ranked)
        if rank < exempt or point.score >= floor
    ]


def _payload_selector(collection_name):
    """Return the payload fields a search of `collection_name` hands back."""
    if collection_name == RESOURCES_COLLECTION_NAME:
        return resources_payload_selector()
    return CONTENT_FILES_RETRIEVE_PAYLOAD


async def _retrieve_payloads(client, collection_name, points, with_payload):
    """
    Attach payloads to the points of a query or scroll run with
    `with_payload=False`.

    Records are matched to points by id, so the points keep their scores and
    order. A point deleted since the query has no record and drops out, as it
    does when Qdrant fills payloads itself.
    """
    if not points:
        return points
    records = await client.retrieve(
        collection_name=collection_name,
        ids=[point.id for point in points],
        with_payload=with_payload,
        with_vectors=False,
    )
    payloads = {record.id: record.payload for record in records}
    hits = []
    for point in points:
        if point.id in payloads:
            point.payload = payloads[point.id]
            hits.append(point)
    return hits


def _sort_key(x, field):
    descending = isinstance(field, str) and field.startswith("-")
    field_name = field[1:] if descending else field
    value = x.get(field_name)

    present_bucket = 1 if descending else 0
    missing_bucket = 0 if descending else 1

    if value is None:
        return (missing_bucket, 0, 0)

    if isinstance(value, (int, float)):
        return (present_bucket, 0, value)

    if isinstance(value, str):
        return (present_bucket, 1, value.lower())

    return (present_bucket, 1, str(value).lower())


class QdrantView(AsyncAPIView):
    """
    Parent class for views that execute Qdrant searches.

    Inherits `AsyncAPIView`'s async dispatch, so handlers may be coroutines and
    must not touch the ORM directly -- wrap sync work in `db_sync_to_async`.
    """

    def _format_order_by(self, order_by_parameter):
        sort = models.Direction.ASC
        if order_by_parameter.startswith("-") and len(order_by_parameter) > 1:
            order_by_parameter = order_by_parameter.lstrip("-")
            sort = models.Direction.DESC
        return models.OrderBy(key=order_by_parameter, direction=sort)

    async def _build_search_params(  # noqa: PLR0913, PLR0917
        self,
        query_string: str,
        search_collection: str,
        search_filter,
        limit: int,
        prefetch_limit: int,
        order_by: str,
        encoder_dense,
        encoder_sparse,
        hybrid_search,
        score_cutoff: float | None,
        score_overrides: dict | None = None,
        content_weight: float | None = None,
        content_keyword_weight: float | None = None,
    ):
        search_params = {
            "collection_name": search_collection,
            "query_filter": search_filter,
            "with_vectors": False,
            # A root fusion query (hybrid search) is merged on the node that
            # combines the shards, so every shard sends it each prefetch's
            # candidates, with payloads if asked. Qdrant's own deferral guard
            # counts only limit + offset, so it doesn't fire at offset 0
            # (https://github.com/qdrant/qdrant/blob/v1.20.0/lib/collection/src/collection/query.rs#L217-L242).
            # _async_vector_hits retrieves the final page's payloads; grouped
            # searches set their own (_execute_group_search).
            "with_payload": False,
            "search_params": models.SearchParams(
                quantization=models.QuantizationSearchParams(
                    ignore=False,
                    rescore=True,
                    oversampling=1,
                ),
                hnsw_ef=64,
                indexed_only=True,
                exact=False,
            ),
            "limit": limit,
        }
        normalized_score = _normalize_score_cutoff(score_cutoff, hybrid_search)
        if normalized_score is not None:
            search_params["score_threshold"] = normalized_score

        # Boosts and the completeness penalty, or None when neither applies to
        # this collection.
        formula_query = score_formula_query(
            search_collection, **(score_overrides or {})
        )

        if hybrid_search:
            sparse_query, dense_query = await asyncio.gather(
                db_sync_to_async(encoder_sparse.embed)(query_string),
                db_sync_to_async(encoder_dense.embed_query)(query_string),
            )
            # Each arm is rescored before fusion, so the formula shapes the
            # ranks RRF sees. With nothing to apply it is an identity rescore,
            # which keeps the prefetch nesting the same either way.
            identity_formula_query = models.FormulaQuery(
                formula=models.SumExpression(sum=["$score"])
            )
            # The sparse arm gets the boosts only -- the penalties' weights
            # are not on its scale (see score_formula_query). Overrides go to
            # both arms so a program_boost override reaches each.
            dense_formula_query = formula_query or identity_formula_query
            sparse_formula_query = (
                score_formula_query(
                    search_collection,
                    **(score_overrides or {}),
                    include_penalties=False,
                )
                or identity_formula_query
            )
            prefetch_params = [
                models.Prefetch(
                    query=sparse_formula_query,
                    limit=prefetch_limit,
                    prefetch=[
                        models.Prefetch(
                            filter=search_filter,
                            query=sparse_query,
                            using=encoder_sparse.model_short_name(),
                            limit=prefetch_limit,
                        )
                    ],
                ),
                models.Prefetch(
                    query=dense_formula_query,
                    limit=prefetch_limit,
                    prefetch=[
                        models.Prefetch(
                            filter=search_filter,
                            query=dense_query,
                            using=encoder_dense.model_short_name(),
                            limit=prefetch_limit,
                        )
                    ],
                ),
            ]
            fusion_weights = [1.0, 1.0]
            content_keyword_weight, content_weight = await _content_arm_weights(
                search_collection, content_keyword_weight, content_weight
            )
            if content_keyword_weight:
                # Keyword search over full content text; can find resources
                # the metadata arms missed.
                prefetch_params.append(
                    models.Prefetch(
                        query=sparse_formula_query,
                        limit=prefetch_limit,
                        prefetch=[
                            models.Prefetch(
                                filter=search_filter,
                                query=sparse_query,
                                using=resource_content_sparse_vector_name(),
                                limit=prefetch_limit,
                            )
                        ],
                    )
                )
                fusion_weights.append(content_keyword_weight)
            if content_weight:
                # Rescore every other arm's candidates by their best content
                # chunk (MaxSim). It only reorders; it can't add candidates.
                prefetch_params.append(
                    models.Prefetch(
                        prefetch=list(prefetch_params),
                        query=[content_vector(dense_query)],
                        using=resource_content_vector_name(),
                        limit=len(prefetch_params) * prefetch_limit,
                        score_threshold=settings.VECTOR_SEARCH_CONTENT_MIN_SCORE,
                        # Score the stored vectors, not the binary-quantized copy
                        params=models.SearchParams(
                            quantization=models.QuantizationSearchParams(ignore=True)
                        ),
                    )
                )
                fusion_weights.append(content_weight)
            fusion_query = (
                models.FusionQuery(fusion=models.Fusion.RRF)
                if len(fusion_weights) == 2  # noqa: PLR2004
                else models.RrfQuery(rrf=models.Rrf(weights=fusion_weights))
            )
            if order_by and "score_threshold" not in search_params:
                # Nest: vector prefetches → fusion prefetch → order_by query
                search_params["prefetch"] = models.Prefetch(
                    prefetch=prefetch_params,
                    query=fusion_query,
                    limit=prefetch_limit,
                )
                search_params["query"] = order_by_query(
                    self._format_order_by(order_by), search_collection
                )
            else:
                search_params["prefetch"] = prefetch_params
                search_params["query"] = fusion_query
        else:
            dense_query = await db_sync_to_async(encoder_dense.embed_query)(
                query_string
            )
            if order_by and "score_threshold" not in search_params:
                # Nest: dense vector prefetch → order_by query
                search_params["prefetch"] = models.Prefetch(
                    query=dense_query,
                    using=encoder_dense.model_short_name(),
                    limit=prefetch_limit,
                )
                search_params["query"] = order_by_query(
                    self._format_order_by(order_by), search_collection
                )
            elif formula_query:
                # Nest: dense vector prefetch → formula rescore. The score
                # threshold and search params move onto the prefetch so the
                # cutoff keeps applying to the raw similarity score rather than
                # the rescored one, and the vector search stays tuned.
                search_params["prefetch"] = models.Prefetch(
                    query=dense_query,
                    using=encoder_dense.model_short_name(),
                    limit=prefetch_limit,
                    filter=search_filter,
                    params=search_params["search_params"],
                    score_threshold=search_params.pop("score_threshold", None),
                )
                search_params["query"] = formula_query
            else:
                search_params["using"] = encoder_dense.model_short_name()
                search_params["query"] = dense_query

        return search_params

    async def _execute_group_search(self, client, search_params, params):
        search_params.pop("search_params", None)
        search_params["group_by"] = params.get("group_by")
        search_params["group_size"] = params.get("group_size", 1)
        search_params["with_payload"] = True
        group_result = await client.query_points_groups(**search_params)
        search_result = []
        for group in group_result.groups:
            payloads = [hit.payload for hit in group.hits]
            response_hit = _merge_dicts(payloads)
            chunks = [payload.get("chunk_content") for payload in payloads]
            response_hit["chunk_content"] = None
            response_hit["chunks"] = chunks
            response_row = {
                "id": response_hit[search_params["group_by"]],
                "payload": response_hit,
                "vector": [],
            }
            search_result.append(models.PointStruct(**response_row))
        return search_result

    async def _scroll_missing_order_by_key(self, client, scroll_kwargs, key, limit):
        """
        Scroll the points an ordered scroll leaves out: those with no value for
        the sort key, ordered by popularity for the featured rank and by recency
        otherwise.
        """
        search_filter = scroll_kwargs.get("scroll_filter")
        missing_filter = models.Filter(
            must=[
                *([search_filter] if search_filter else []),
                models.IsEmptyCondition(is_empty=models.PayloadField(key=key)),
            ]
        )
        page_points, _ = await client.scroll(
            **{
                **scroll_kwargs,
                "scroll_filter": missing_filter,
                "order_by": ORDER_BY_MISSING_TAIL_ORDER.get(
                    key, ORDER_BY_MISSING_TAIL_DEFAULT
                ),
            },
            limit=limit,
        )
        return page_points

    async def _execute_scroll_search(  # noqa: PLR0913, PLR0917
        self,
        client,
        search_collection,
        search_filter,
        limit,
        offset,
        order_by,
    ):
        # Build common scroll kwargs
        scroll_kwargs = {
            "collection_name": search_collection,
            "scroll_filter": search_filter,
            "with_vectors": False,
            # Payloads are retrieved for the page afterwards (_async_vector_hits);
            # with payloads here, each shard would send them for the whole window
            # (offset + limit), skipped points included.
            "with_payload": False,
        }

        if order_by:
            # Qdrant disables pagination (next_page_offset) when order_by
            # is used.  Fetch offset+limit results in one call and slice
            # on the client side.
            formatted_order_by = self._format_order_by(order_by)
            scroll_kwargs["order_by"] = formatted_order_by
            window = offset + limit
            scroll_res = await client.scroll(
                **scroll_kwargs,
                limit=window,
            )
            page_points, _ = scroll_res
            if (
                formatted_order_by.key in NULLABLE_ORDER_BY_KEYS
                and len(page_points) < window
            ):
                # An ordered scroll only walks the payload index, so the
                # points with no value for the key are missing from it rather
                # than ordered last. Fetch and append them, so the result set
                # stays whole however deep the paging goes.
                page_points += await self._scroll_missing_order_by_key(
                    client,
                    scroll_kwargs,
                    formatted_order_by.key,
                    window - len(page_points),
                )
            return page_points[offset : offset + limit]

        # Standard pagination loop for non-ordered scrolls
        remaining_to_skip = offset
        next_page_offset = None
        search_result = []

        while True:
            fetch_size = min(max(remaining_to_skip, limit), 1000)
            scroll_res = await client.scroll(
                **scroll_kwargs,
                limit=fetch_size,
                offset=next_page_offset,
            )
            page_points, next_page_offset = scroll_res
            if remaining_to_skip > 0:
                skipped = min(remaining_to_skip, len(page_points))
                page_points = page_points[skipped:]
                remaining_to_skip -= skipped
            search_result.extend(page_points)
            if len(search_result) >= limit or not next_page_offset:
                break
        return search_result[:limit]

    async def _async_vector_hits(  # noqa: PLR0913, PLR0917
        self,
        query_string: str,
        params: dict,
        order_by: str | None = None,
        limit: int = 10,
        offset: int = 0,
        search_collection=RESOURCES_COLLECTION_NAME,
        score_cutoff: float | None = None,
        *,
        hybrid_search: bool = False,
    ):
        """
        Execute vector search and return hydrated hits
        """
        client = async_qdrant_client(search_collection)
        encoder_dense = dense_encoder()
        encoder_sparse = sparse_encoder()

        # enable caching
        encoder_dense.cache = True

        search_filter = qdrant_query_conditions(
            params, collection_name=search_collection
        )
        grouped = bool(query_string) and "group_by" in params

        if query_string:
            prefetch_multiplier = getattr(
                settings, "VECTOR_HYBRID_SEARCH_PREFETCH_MULTIPLIER", 20
            )
            prefetch_limit = (offset + limit) * prefetch_multiplier
            prefetch_max_limit = getattr(
                settings, "VECTOR_HYBRID_SEARCH_PREFETCH_MAX_LIMIT", None
            )
            if prefetch_max_limit is not None:
                prefetch_limit = min(prefetch_limit, prefetch_max_limit)
            prefetch_limit = max(prefetch_limit, offset + limit)

            search_params = await self._build_search_params(
                query_string,
                search_collection,
                search_filter,
                limit,
                prefetch_limit,
                order_by,
                encoder_dense,
                encoder_sparse,
                hybrid_search,
                score_cutoff,
                score_formula_overrides(params),
                content_weight=params.get("content_rescore_weight"),
                content_keyword_weight=params.get("content_keyword_weight"),
            )

            if grouped:
                # Qdrant's group_by fetches candidates with only the group_by
                # field and fills payloads for the final groups only.
                search_result = await self._execute_group_search(
                    client, search_params, params
                )
            else:
                if order_by:
                    # Qdrant's query_points does not support offset with
                    # OrderByQuery.  Fetch offset+limit results and slice
                    # manually on the client side.
                    search_params["limit"] = offset + limit
                    result_obj = await client.query_points(**search_params)
                    search_result = result_obj.points[offset : offset + limit]
                else:
                    search_params["offset"] = offset
                    result_obj = await client.query_points(**search_params)
                    search_result = result_obj.points
                if score_cutoff is not None:
                    search_result = _relative_score_floor(
                        search_result,
                        hybrid_search,
                        ratio_override=params.get("score_cutoff_ratio"),
                    )
        else:
            # No query string — use scroll API
            search_result = await self._execute_scroll_search(
                client,
                search_collection,
                search_filter,
                limit,
                offset,
                order_by,
            )

        if not grouped:
            # Queries and scrolls run without payloads (_build_search_params,
            # _execute_scroll_search), so nothing above may read them.
            search_result = await _retrieve_payloads(
                client,
                search_collection,
                search_result,
                _payload_selector(search_collection),
            )

        if search_collection == RESOURCES_COLLECTION_NAME:
            if settings.VECTOR_SEARCH_RESOURCES_FROM_PAYLOAD:
                # Payloads are already the serialized resources -- no database
                # round trip, so no thread hop either.
                return _resource_payload_hits(search_result)
            return await db_sync_to_async(_resource_vector_hits)(search_result)
        else:
            return await db_sync_to_async(_content_file_vector_hits)(search_result)

    def _extract_values(self, obj, qdrant_field):
        """
        Extract values from a nested dictionary based on a path like 'topics[].name'
        """
        if not qdrant_field:
            return []

        parts = qdrant_field.split(".")
        values = [obj]

        for part in parts:
            is_array = part.endswith("[]")
            key = part[:-2] if is_array else part

            next_values = []
            for v in values:
                if not isinstance(v, dict):
                    continue
                item = v.get(key)
                if item is None:
                    continue

                if isinstance(item, list):
                    next_values.extend(item)
                else:
                    next_values.append(item)
            values = next_values

        return values

    async def _async_vector_resource_counts(
        self, hits, params, search_collection=RESOURCES_COLLECTION_NAME
    ):
        """
        Compute total count and aggregations/facets based on
        hits returned from the vector search. This is a fallback
        for when the aggregation counts are inaccurate
        due to Qdrant's approximate search.
        """
        total_count = len(hits)
        aggregation_keys = params.get("aggregations") or []
        aggregations = {}

        if not aggregation_keys or not hits:
            return {
                "total": {"value": total_count},
                "aggregations": aggregations,
            }

        param_map = collection_param_map(search_collection)

        for agg_key in aggregation_keys:
            qdrant_field = param_map.get(agg_key)
            if not qdrant_field:
                continue

            counter = Counter()
            for hit in hits:
                seen = set()
                for val in self._extract_values(hit, qdrant_field):
                    if isinstance(val, (str, int, float, bool)):
                        key = str(val).lower() if isinstance(val, bool) else str(val)
                        if key not in seen:
                            seen.add(key)
                            counter[key] += 1

            aggregations[agg_key] = [
                {"key": k, "doc_count": v} for k, v in counter.most_common()
            ]

        return {
            "total": {"value": total_count},
            "aggregations": aggregations,
        }

    async def _async_vector_counts(
        self,
        params: dict,
        search_collection=RESOURCES_COLLECTION_NAME,
    ):
        """
        Compute total count and aggregations/facets
        """
        client = async_qdrant_client(search_collection)
        search_filter = qdrant_query_conditions(
            params, collection_name=search_collection
        )
        aggregation_keys = params.get("aggregations") or []

        count_result, aggregations = await asyncio.gather(
            # This total drives pagination, and Qdrant's approximate count
            # overestimates a filtered collection -- which advertises pages
            # that return no results. Exact counting fixes that but scales with
            # the number of matched points (measured at ~60ms per million), so
            # we only set exact=True for the resources collection (~1 point per
            # resource). We do not set it for the contentfiles collection due to
            # the number (millions) of points; its totals stay approximate,
            # which is invisible while nothing paginates them.
            client.count(
                collection_name=search_collection,
                count_filter=search_filter,
                exact=search_collection == RESOURCES_COLLECTION_NAME,
            ),
            async_qdrant_aggregations(
                aggregation_keys,
                params,
                collection_name=search_collection,
            ),
        )

        return {
            "total": {"value": count_result.count},
            "aggregations": aggregations or {},
        }

    async def async_vector_search(  # noqa: PLR0913, PLR0917
        self,
        query_string: str,
        params: dict,
        order_by: str | None = None,
        limit: int = 10,
        offset: int = 0,
        search_collection=RESOURCES_COLLECTION_NAME,
        score_cutoff: float | None = None,
        *,
        hybrid_search: bool = False,
    ):
        normalized_score = _normalize_score_cutoff(score_cutoff, hybrid_search)
        if query_string and normalized_score is not None:
            hits = await self._async_vector_hits(
                query_string,
                params,
                order_by=order_by,
                limit=settings.VECTOR_SEARCH_PAGE_MAX_LIMIT,
                offset=0,
                search_collection=search_collection,
                score_cutoff=normalized_score,
                hybrid_search=hybrid_search,
            )
            if order_by:
                # in addition to fetching all results unpaginated,
                # manually apply the sorting since
                # Qdrant does not support sorting with score cutoffs
                descending = order_by.startswith("-")
                order_by_field = order_by.lstrip("-")
                hits = sorted(
                    hits,
                    key=lambda x: _sort_key(x, order_by_field),
                    reverse=descending,
                )
            counts = await self._async_vector_resource_counts(
                hits, params, search_collection=search_collection
            )

            return {
                "hits": hits,
                **counts,
            }

        hits, counts = await asyncio.gather(
            self._async_vector_hits(
                query_string,
                params,
                order_by=order_by,
                limit=limit,
                offset=offset,
                search_collection=search_collection,
                score_cutoff=score_cutoff,
                hybrid_search=hybrid_search,
            ),
            self._async_vector_counts(
                params,
                search_collection=search_collection,
            ),
        )

        return {
            "hits": hits,
            **counts,
        }


@method_decorator(blocked_ip_exempt, name="dispatch")
@extend_schema_view(
    get=extend_schema(
        parameters=[LearningResourcesVectorSearchRequestSerializer()],
        responses=LearningResourcesVectorSearchResponseSerializer(),
    ),
)
@action(methods=["GET"], detail=False, name="Search Learning Resources")
class LearningResourcesVectorSearchView(QdrantView):
    """
    Vector Search for learning resources
    """

    permission_classes = ()

    @method_decorator(
        cache_page_for_anonymous_users(
            settings.REDIS_VIEW_CACHE_DURATION,
            cache="redis",
            key_prefix="vector_search",
        )
    )
    @extend_schema(summary="Vector Search")
    async def get(self, request):
        request_data = LearningResourcesVectorSearchRequestSerializer(data=request.GET)

        if request_data.is_valid():
            query_text = request_data.data.get("q", "")
            hybrid_search = request_data.data.get("hybrid_search", False)
            limit = request_data.data.get("limit", 10)
            offset = request_data.data.get("offset", 0)
            # Featured resources lead an empty search, as they do in OpenSearch.
            order_by = request_data.data.get("sortby") or (
                None if query_text else DEFAULT_EMPTY_QUERY_ORDER_BY
            )
            score_cutoff = request_data.data.get("score_cutoff")

            try:
                response = await self.async_vector_search(
                    query_text,
                    order_by=order_by,
                    limit=limit,
                    offset=offset,
                    # Anonymous callers may only ever see published resources
                    # (test_mode resources are embedded but kept published=False)
                    params={**request_data.data, "published": True},
                    hybrid_search=hybrid_search,
                    score_cutoff=score_cutoff,
                )
            except ContentVectorsUnavailableError as exc:
                message = (
                    "Content vectors are not available on this collection "
                    "yet; omit this or set it to 0."
                )
                return Response({exc.field: [message]}, status=400)
            if request_data.data.get("dev_mode"):
                return Response(response)
            else:

                def serialize():
                    return LearningResourcesVectorSearchResponseSerializer(
                        response, context={"request": request}
                    ).data

                response_data = await db_sync_to_async(serialize)()
                response_data["results"] = list(response_data["results"])
                return Response(response_data)
        else:
            errors = {}
            for key, errors_obj in request_data.errors.items():
                if isinstance(errors_obj, list):
                    errors[key] = errors_obj
                else:
                    errors[key] = list(set(chain(*errors_obj.values())))
            return Response(errors, status=400)


@method_decorator(blocked_ip_exempt, name="dispatch")
@extend_schema_view(
    get=extend_schema(
        parameters=[ContentFileVectorSearchRequestSerializer()],
        responses=ContentFileVectorSearchResponseSerializer(),
    ),
)
@action(methods=["GET"], detail=False, name="Search Content Files")
class ContentFilesVectorSearchView(QdrantView):
    """
    Vector Search for content
    """

    class IsAdminOrContentFileContentViewer(BasePermission):
        def has_permission(self, request, view):  # noqa: ARG002
            user = request.user
            if not user or not user.is_authenticated:
                return False
            if user.is_staff or user.is_superuser:
                return True
            return user.groups.filter(name=GROUP_CONTENT_FILE_CONTENT_VIEWERS).exists()

    permission_classes = (IsAdminOrContentFileContentViewer,)

    @method_decorator(
        cache_page_for_anonymous_users(
            settings.REDIS_VIEW_CACHE_DURATION,
            cache="redis",
            key_prefix="vector_search",
        )
    )
    @extend_schema(summary="Content File Vector Search")
    async def get(self, request):  # noqa: C901, PLR0912
        request_data = ContentFileVectorSearchRequestSerializer(data=request.GET)

        if request_data.is_valid():
            query_text = request_data.data.get("q", "")
            hybrid_search = request_data.data.get("hybrid_search", False)
            limit = request_data.data.get("limit", 10)
            offset = request_data.data.get("offset", 0)
            collection_name_override = request_data.data.get("collection_name")
            collection_name = CONTENT_FILES_SEARCH_COLLECTION_NAME
            # Syllabus chat names "content_files" explicitly: that means the
            # configured content-file search collection, wherever it is
            if collection_name_override and collection_name_override != "content_files":
                collection_name = (
                    f"{settings.QDRANT_BASE_COLLECTION_NAME}.{collection_name_override}"
                )

            params = dict(request_data.data)
            if "edx_module_id" in params and not params["edx_module_id"]:
                # Every requested edx_module_id failed validation ("sent
                # but stripped", as opposed to "not sent"): nothing can
                # match, so skip Qdrant and return the same shape an
                # empty search produces.
                response = {"hits": [], "total": {"value": 0}, "aggregations": {}}
            else:
                resource_ids = params.get("resource_readable_id")
                has_run_filter = (
                    "run_readable_id" in params or "edx_module_id" in params
                )
                if resource_ids and not has_run_filter:
                    # Restrict resource-scoped queries to each resource's best run.
                    # Replace resource_readable_id with a single run_readable_id filter
                    # (don't AND them: compound filters break Qdrant's approximate
                    # count). The resource readable_ids are included to match each
                    # resource's run-less course-metadata point.

                    best_run_ids = await db_sync_to_async(best_run_ids_for_resources)(
                        resource_ids
                    )
                    del params["resource_readable_id"]
                    params["run_readable_id"] = best_run_ids + list(resource_ids)

                try:
                    response = await self.async_vector_search(
                        query_text,
                        limit=limit,
                        offset=offset,
                        params=params,
                        search_collection=collection_name,
                        hybrid_search=hybrid_search,
                    )
                except grpc.aio.AioRpcError as exc:
                    # Only a collection the caller named is their mistake. A
                    # missing default collection is ours and stays a 500, even
                    # when named (OCW sends collection_name=content_files).
                    if (
                        collection_name != CONTENT_FILES_SEARCH_COLLECTION_NAME
                        and exc.code() == grpc.StatusCode.NOT_FOUND
                    ):
                        return Response(
                            {"collection_name": ["Collection does not exist."]},
                            status=400,
                        )
                    raise

            if params.get("edx_module_id") and not response.get("hits"):
                try:
                    await check_missing_content_file_ids(
                        params["edx_module_id"], collection_name
                    )
                except Exception:
                    log.exception(
                        "check_missing_content_file_ids failed; continuing search"
                    )

            if request_data.data.get("dev_mode"):
                return Response(response)
            else:

                def serialize():
                    return ContentFileVectorSearchResponseSerializer(
                        response, context={"request": request}
                    ).data

                response_data = await db_sync_to_async(serialize)()
                response_data["results"] = list(response_data["results"])
                return Response(response_data)
        else:
            errors = {}
            for key, errors_obj in request_data.errors.items():
                if isinstance(errors_obj, list):
                    errors[key] = errors_obj
                else:
                    errors[key] = list(set(chain(*errors_obj.values())))
            return Response(errors, status=400)
