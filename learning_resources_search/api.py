"""API for general search-related functionality"""

import logging
import math
import re
from collections import Counter
from datetime import UTC, datetime
from functools import cache
from typing import Literal

from django.conf import settings
from django.db.models import QuerySet
from opensearch_dsl import Search
from opensearch_dsl.query import MoreLikeThis, Percolate
from opensearchpy.exceptions import NotFoundError

from learning_resources.constants import OCW_CONTENT_CATEGORY_OPEN_TEXTBOOKS
from learning_resources.models import LearningResource, LearningResourceTopic
from learning_resources_search.connection import (
    get_default_alias_name,
    get_vector_model_id,
)
from learning_resources_search.constants import (
    CERTIFICATION_TYPE_QUERY_FIELDS,
    CONTENT_FILE_QUERY_FIELDS,
    CONTENT_FILE_TYPE,
    COURSE_QUERY_FIELDS,
    COURSE_TYPE,
    DEPARTMENT_QUERY_FIELDS,
    HYBRID_COMBINED_INDEX,
    HYBRID_SEARCH_MODE,
    HYBRID_SEARCH_PIPELINE_NAME,
    LEARNING_MATERIAL_CONTENT_FILE_QUERY_FIELDS,
    LEARNING_RESOURCE,
    LEARNING_RESOURCE_QUERY_FIELDS,
    LEARNING_RESOURCE_SEARCH_SORTBY_OPTIONS,
    LEARNING_RESOURCE_TYPES,
    PERCOLATE_INDEX_TYPE,
    PROGRAM_TYPE,
    RUN_INSTRUCTORS_QUERY_FIELDS,
    RUN_LEVEL_QUERY_FIELDS,
    RUNS_QUERY_FIELDS,
    SEARCH_FILTERS,
    SOURCE_EXCLUDED_FIELDS,
    TOPICS_QUERY_FIELDS,
)
from learning_resources_search.models import PercolateQuery
from learning_resources_search.utils import (
    adjust_search_for_percolator,
    document_percolated_actions,
)
from main.azure_openai import strip_azure_prefix
from vector_search.constants import (
    RESOURCES_COLLECTION_NAME,
)
from vector_search.encoders.utils import dense_encoder

log = logging.getLogger(__name__)

LEARN_SUGGEST_FIELDS = ["title.trigram", "description.trigram"]
COURSENUM_SORT_FIELD = "course.course_numbers.sort_coursenum"
DEFAULT_SORT = [
    "featured_rank",
    "is_learning_material",
    "is_incomplete_or_stale",
    "-created_on",
]

# Appended after an explicitly requested sort. OpenSearch parks documents that
# are missing the sort field at the end of the results, whatever the direction,
# so every sort has a tail of documents it cannot order -- an "upcoming" sort has
# a large one, since only resources with a future run carry next_start_date. The
# tail keeps the ordering the search page falls back on when it has no other
# signal, rather than arbitrary index order, and `id` makes the ordering total so
# paging through it cannot repeat or skip a result.
SORT_TIEBREAKERS = [*DEFAULT_SORT, "id"]

HYBRID_SEARCH_KNN_K_VALUE = 5


def gen_content_file_id(content_file_id):
    """
    Generate the OpenSearch document id for a ContentFile

    Args:
        id (int): The id of a ContentFile object

    Returns:
        str: The OpenSearch document id for this object
    """
    return f"cf_{content_file_id}"


def relevant_indexes(resource_types, aggregations, endpoint, use_hybrid_search):
    """
    Return list of relevent index type for the query

    Args:
        resource_types (list): the resource type parameter for the search
        aggregations (list): the aggregations parameter for the search
        endpoint (string): the endpoint: learning_resource or content_file
        use_hybrid_search (bool): whether to use hybrid search

    Returns:
        Array(string): array of index names

    """
    if endpoint == CONTENT_FILE_TYPE:
        return [
            get_default_alias_name(COURSE_TYPE),
            get_default_alias_name(PROGRAM_TYPE),
        ]
    elif use_hybrid_search:
        return [get_default_alias_name(HYBRID_COMBINED_INDEX)]

    if aggregations and "resource_type" in aggregations:
        return map(get_default_alias_name, LEARNING_RESOURCE_TYPES)

    return map(get_default_alias_name, set(resource_types))


def generate_sort_clause(search_params):
    """
    Return the sort clauses for the query

    Args:
        search_params (dict): the search params
    Returns:
        list: the sort clauses, most significant first. The requested sort -- a
            dictionary for nested sort params, otherwise just the sort field --
            followed by the tiebreakers that make the ordering total.
    """

    sort = (
        LEARNING_RESOURCE_SEARCH_SORTBY_OPTIONS.get(search_params.get("sortby"), {})
        .get("sort")
        .replace("0__", "")
        .replace("__", ".")
    )

    departments = search_params.get("department")

    if "." in sort:
        if sort.startswith("-"):
            field = sort[1:]
            direction = "desc"
        else:
            field = sort
            direction = "asc"

        path = ".".join(field.split(".")[:-1])

        sort_filter = {}
        if field == COURSENUM_SORT_FIELD:
            if departments:
                sort_filter = {
                    "filter": {
                        "bool": {
                            "should": [
                                {
                                    "term": {
                                        f"{path}.department.department_id": department
                                    }
                                }
                                for department in departments
                            ]
                        }
                    }
                }
            else:
                sort_filter = {"filter": {"term": {f"{path}.primary": True}}}
        primary = {field: {"order": direction, "nested": {"path": path, **sort_filter}}}
    else:
        primary = sort

    if search_params.get("endpoint") == CONTENT_FILE_TYPE:
        # Content file documents carry none of the resource-level fields the
        # tiebreakers sort on.
        return [primary]

    # A sort is its own tiebreaker: "new" and "featured" sort on a field the
    # tiebreakers repeat.
    return [
        primary,
        *(tiebreaker for tiebreaker in SORT_TIEBREAKERS if tiebreaker != primary),
    ]


def wrap_text_clause(
    text_query,
    use_hybrid_search,
    min_score=None,
):
    """
    Wrap the text subqueries in a bool query
    Shared by generate_content_file_text_clause and
    generate_learning_resources_text_clause

    Args:
        text_query (dict): dictionary with the opensearch text clauses
        min_score (float): minimum score for function score query
        use_hybrid_search (bool): whether to use hybrid search
    Returns:
        dict: dictionary with the opensearch text clause
    """
    if not use_hybrid_search and min_score and text_query:
        text_bool_clause = [
            {"function_score": {"query": {"bool": text_query}, "min_score": min_score}}
        ]

    else:
        text_bool_clause = [{"bool": text_query}] if text_query else []

    return {
        "bool": {
            "filter": {
                "bool": {"must": text_bool_clause},
            },
            # Add multimatch text query here again to score results based on match
            **text_query,
        }
    }


def generate_content_file_text_clause(text):
    """
    Return text clause for the query

    Args:
        text (string): the text string
    Returns:
        dict: dictionary with the opensearch text clause
    """

    query_type = (
        "query_string" if text.startswith('"') and text.endswith('"') else "multi_match"
    )

    if text:
        text_query = {
            "should": [
                {query_type: {"query": text, "fields": CONTENT_FILE_QUERY_FIELDS}},
                {
                    "nested": {
                        "path": "departments",
                        "query": {
                            query_type: {
                                "query": text,
                                "fields": DEPARTMENT_QUERY_FIELDS,
                            }
                        },
                    }
                },
            ]
        }
    else:
        text_query = {}

    return wrap_text_clause(text_query, use_hybrid_search=False)


def generate_learning_resources_text_clause(
    text, search_mode, slop, content_file_score_weight, min_score
):
    """
    Return text clause for the query

    Args:
        text (string): the text string
    Returns:
        dict: dictionary with the opensearch text clause
    """

    use_hybrid_search = search_mode == HYBRID_SEARCH_MODE

    query_type = (
        "query_string" if text.startswith('"') and text.endswith('"') else "multi_match"
    )

    extra_params = {}

    if use_hybrid_search:
        text_search_mode = settings.DEFAULT_SEARCH_MODE
    else:
        text_search_mode = search_mode

    if query_type == "multi_match" and text_search_mode:
        extra_params["type"] = text_search_mode

        if text_search_mode == "phrase" and slop:
            extra_params["slop"] = slop

    if content_file_score_weight is not None:
        content_file_fields = [
            f"{field}^{content_file_score_weight}"
            for field in CONTENT_FILE_QUERY_FIELDS
        ]
    else:
        content_file_fields = CONTENT_FILE_QUERY_FIELDS

    if text:
        text_query = {
            "should": [
                {
                    query_type: {
                        "query": text,
                        "fields": LEARNING_RESOURCE_QUERY_FIELDS,
                        **extra_params,
                    }
                },
                {
                    "nested": {
                        "path": "topics",
                        "query": {
                            query_type: {
                                "query": text,
                                "fields": TOPICS_QUERY_FIELDS,
                                **extra_params,
                            }
                        },
                    }
                },
                {
                    "nested": {
                        "path": "departments",
                        "query": {
                            query_type: {
                                "query": text,
                                "fields": DEPARTMENT_QUERY_FIELDS,
                                **extra_params,
                            }
                        },
                    }
                },
                {
                    "nested": {
                        "path": "certification_type",
                        "query": {
                            query_type: {
                                "query": text,
                                "fields": CERTIFICATION_TYPE_QUERY_FIELDS,
                                **extra_params,
                            }
                        },
                    }
                },
                {
                    "nested": {
                        "path": "course.course_numbers",
                        "query": {
                            query_type: {
                                "query": text,
                                "fields": COURSE_QUERY_FIELDS,
                                **extra_params,
                            }
                        },
                    }
                },
                {
                    "nested": {
                        "path": "runs",
                        "query": {
                            query_type: {
                                "query": text,
                                "fields": RUNS_QUERY_FIELDS,
                                **extra_params,
                            }
                        },
                    }
                },
                {
                    "nested": {
                        "path": "runs",
                        "query": {
                            "nested": {
                                "path": "runs.instructors",
                                "query": {
                                    query_type: {
                                        "query": text,
                                        "fields": RUN_INSTRUCTORS_QUERY_FIELDS,
                                        **extra_params,
                                    }
                                },
                            }
                        },
                    }
                },
                {
                    "nested": {
                        "path": "runs",
                        "query": {
                            "nested": {
                                "path": "runs.level",
                                "query": {
                                    query_type: {
                                        "query": text,
                                        "fields": RUN_LEVEL_QUERY_FIELDS,
                                        **extra_params,
                                    }
                                },
                            }
                        },
                    }
                },
                {
                    "nested": {
                        "path": "content_files",
                        "query": {
                            query_type: {
                                "query": text,
                                "fields": LEARNING_MATERIAL_CONTENT_FILE_QUERY_FIELDS,
                                **extra_params,
                            }
                        },
                        "ignore_unmapped": True,
                    }
                },
            ]
        }
        # Only include has_child query if content_file_score_weight > 0
        # (None means use default/unweighted, 0 means explicitly disabled)
        if content_file_score_weight is None or content_file_score_weight:
            text_query["should"].append(
                {
                    "has_child": {
                        "type": "content_file",
                        "query": {
                            query_type: {
                                "query": text,
                                "fields": content_file_fields,
                                **extra_params,
                            }
                        },
                        "score_mode": "avg",
                    }
                }
            )
    else:
        text_query = {}

    return wrap_text_clause(text_query, use_hybrid_search, min_score)


def generate_filter_clause(
    path: str, value: str, *, case_sensitive: bool, _current_path_length=1
):
    """
    Generate search clause for a single filter path abd value.

    Args:
        path (str): Search index on which to filter
        value (str): Value of filter
        case_sensitive(bool): Whether to match value case-sensitively or not

    Returns:
        An OpenSearch query clause for use in filtering.

    NOTE: Paths with periods are assumed to be nested. E.g., path='a.b.c' will
    generate a doubly-nested query clause.
    """
    path_pieces = path.split(".")
    current_path = ".".join(path_pieces[0:_current_path_length])
    if current_path == path:
        case_sensitivity = {} if case_sensitive else {"case_insensitive": True}
        return {"term": {path: {"value": value, **case_sensitivity}}}

    return {
        "nested": {
            "path": current_path,
            "query": generate_filter_clause(
                path,
                value,
                case_sensitive=case_sensitive,
                _current_path_length=_current_path_length + 1,
            ),
        }
    }


def generate_filter_clauses(search_params):
    """
    Return the filter clauses for the query

    Args:
        search_params (dict): the query parameters for the search
    Returns:
        dict: dictionary with the opensearch filter clauses. Because the filters are
        used to generate aggregations, this function returns a dictionary with each of
        the active filters as the keys and the opensearch filter clause for that
        filter as the query
    """
    all_filter_clauses = {}

    for filter_name, filter_config in SEARCH_FILTERS.items():
        if search_params.get(filter_name):
            clauses_for_filter = [
                generate_filter_clause(
                    filter_config.path,
                    filter_value,
                    case_sensitive=filter_config.case_sensitive,
                )
                for filter_value in search_params.get(filter_name)
            ]

            all_filter_clauses[filter_name] = {"bool": {"should": clauses_for_filter}}

    if search_params.get("endpoint") == LEARNING_RESOURCE and not search_params.get(
        "show_ocw_files"
    ):
        ocw_should = [
            {
                "bool": {
                    "must_not": [
                        {
                            "nested": {
                                "path": "platform",
                                "query": {"term": {"platform.code": "ocw"}},
                            }
                        }
                    ]
                }
            },
            {"term": {"resource_type": "course"}},
            {"term": {"resource_type": "video"}},
            {"term": {"resource_category": OCW_CONTENT_CATEGORY_OPEN_TEXTBOOKS}},
        ]
        ocw_clause = {
            "bool": {
                "should": ocw_should,
                "minimum_should_match": 1,
            }
        }
        all_filter_clauses["show_ocw_files"] = ocw_clause

    return all_filter_clauses


def generate_suggest_clause(text):
    """
    Return the suggest clause for the query

    Args:
        text (string): the text string
    Returns:
        dict: dictionary with the opensearch suggest clause
    """

    suggest = {"text": text}

    for field in LEARN_SUGGEST_FIELDS:
        suggest[field] = {
            "phrase": {
                "field": field,
                "size": 5,
                "gram_size": 1,
                "confidence": 0.0001,
                "max_errors": 3,
                "collate": {
                    "query": {
                        "source": {"match_phrase": {"{{field_name}}": "{{suggestion}}"}}
                    },
                    "params": {"field_name": field},
                    "prune": True,
                },
            }
        }

    return suggest


def generate_aggregation_clause(
    aggregation_name: str, path: str, _current_path_length=1
):
    """
    Generate a search aggregation clause for a search query.

    Args:
        aggregation_name (str): name of aggregation
        path (str): Search index on which to aggregate

    Returns:
        An OpenSearch query clause for use in aggregation.

    NOTE: Properties with periods are assumed to be nested. E.g., path='a.b.c'
    will generate a doubly-nested query clause.
    """
    path_pieces = path.split(".")
    current_path = ".".join(path_pieces[0:_current_path_length])

    if current_path == path:
        bucket_agg = {"terms": {"field": path, "size": 10000}}
        if _current_path_length == 1:
            return bucket_agg
        else:
            # In case of nested aggregations, use reverse_nested to return the
            # root document count to avoid overcounting. For example, a resource
            # with 5 runs all with level high_school would otherwise count 5
            # times toward a level aggregation.
            #
            # Strictly speaking, this is only necessary for fields that may
            # contain arrays with duplicated field values.
            return {**bucket_agg, "aggs": {"root": {"reverse_nested": {}}}}

    return {
        "nested": {"path": current_path},
        "aggs": {
            aggregation_name: generate_aggregation_clause(
                aggregation_name, path, _current_path_length + 1
            )
        },
    }


def generate_aggregation_clauses(search_params, filter_clauses):
    """
    Return the aggregations for the query

    Args:
        search_params (dict): the query parameters for the search
        filter_clauses(dict): the filter clauses generated by generate_filter_clauses
    Returns:
        dict: dictionary with the opensearch aggregation clause
    """
    aggregation_clauses = {}
    if search_params.get("aggregations"):
        for aggregation in search_params.get("aggregations"):
            # Each aggregation clause contains a filter which includes all the filters
            # except it's own
            path = SEARCH_FILTERS[aggregation].path
            unfiltered_aggs = generate_aggregation_clause(aggregation, path)
            other_filters = [
                filter_clauses[key] for key in filter_clauses if key != aggregation
            ]

            if other_filters:
                aggregation_clauses[aggregation] = {
                    "aggs": {aggregation: unfiltered_aggs},
                    "filter": {"bool": {"must": other_filters}},
                }
            else:
                aggregation_clauses[aggregation] = unfiltered_aggs

    return aggregation_clauses


def order_params(params):
    """
    Order params dict by keys and sorts all contained lists.
    """
    if isinstance(params, dict):
        return {k: order_params(v) for k, v in sorted(params.items())}
    elif isinstance(params, list):
        return sorted(order_params(item) for item in params)
    else:
        return params


def adjust_query_for_percolator(query_params):
    search = construct_search(query_params.copy())
    return adjust_search_for_percolator(search).to_dict()["query"]


def adjust_original_query_for_percolate(query):
    """
    Remove keys that are irrelevent when storing original queries
    for percolate uniqueness such as "limit" and "offset"
    """
    for key in [
        "limit",
        "offset",
        "sortby",
        "yearly_decay_percent",
        "dev_mode",
        "use_dfs_query_then_fetch",
        "max_incompleteness_penalty",
        "min_score",
        "search_mode",
        "slop",
        "use_dfs_query_then_fetch",
        "show_ocw_files",
    ]:
        query.pop(key, None)
    return order_params(query)


def percolate_matches_for_document(document_id):
    """
    Percolate matching queries for a given learning resource
    and call signal handler with matches
    """
    resource = LearningResource.objects.get(id=document_id)
    index = get_default_alias_name(resource.resource_type)
    search = Search(index=get_default_alias_name(PERCOLATE_INDEX_TYPE))
    percolate_ids = []
    try:
        results = search.query(
            Percolate(field="query", index=index, id=str(document_id))
        ).scan()
        percolate_ids = [result.id for result in results]
    except NotFoundError:
        log.info("document %s not found in index", document_id)
    percolated_queries = PercolateQuery.objects.filter(id__in=percolate_ids)
    if len(percolate_ids) > 0:
        document_percolated_actions(resource, percolated_queries)
    return percolated_queries


def add_text_query_to_search(
    search, text, search_params, query_type_query, use_hybrid_search
):
    if search_params.get("endpoint") == CONTENT_FILE_TYPE:
        text_query = generate_content_file_text_clause(text)
    else:
        text_query = generate_learning_resources_text_clause(
            text,
            search_params.get("search_mode"),
            search_params.get("slop"),
            search_params.get("content_file_score_weight"),
            search_params.get("min_score"),
        )

    yearly_decay_percent = search_params.get("yearly_decay_percent")
    max_incompleteness_penalty = (
        search_params.get("max_incompleteness_penalty", 0) / 100
    )

    if not use_hybrid_search and (yearly_decay_percent or max_incompleteness_penalty):
        script_query = {
            "function_score": {
                "query": {"bool": {"must": [text_query], "filter": query_type_query}}
            }
        }

        source = []
        params = {}

        if max_incompleteness_penalty:
            completeness_term = (
                "(doc['completeness'].value * params.max_incompleteness_penalty + "
                "(1-params.max_incompleteness_penalty))"
            )
            source.append(completeness_term)
            params["max_incompleteness_penalty"] = max_incompleteness_penalty

        if yearly_decay_percent:
            staleness_term = (
                "(doc['resource_age_date'].size() == 0 ? 1 : "
                "decayDateLinear(params.origin, params.scale, params.offset, "
                "params.decay, doc['resource_age_date'].value))"
            )
            source.append(staleness_term)
            params["decay"] = 1 - (yearly_decay_percent / 100)
            params["offset"] = "0"
            params["scale"] = "365d"
            params["origin"] = datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

        script_query["function_score"]["script_score"] = {}
        script_query["function_score"]["script_score"]["script"] = {
            "source": "*".join(source),
            "params": params,
        }

        text_query = script_query
    else:
        text_query = {"bool": {"must": [text_query], "filter": query_type_query}}

    if use_hybrid_search:
        if (
            strip_azure_prefix(settings.QDRANT_DENSE_MODEL)
            not in settings.OPEN_AI_EMBEDDING_MODELS
        ):
            error_message = "hybrid search only supported with OpenAI models"
            raise ValueError(error_message)

        model_id = get_vector_model_id()

        if not model_id:
            log.error("Vector model not found. Cannot perform hybrid search.")
            error_message = "Vector model not found."
            raise ValueError(error_message)

        vector_query = {
            "neural": {
                "vector_embedding": {
                    "query_text": text,
                    "model_id": model_id,
                    "k": HYBRID_SEARCH_KNN_K_VALUE,
                }
            }
        }

        pagination_depth = search_params.get("limit", 10) * 3
        search = search.extra(
            query={
                "hybrid": {
                    "pagination_depth": pagination_depth,
                    "queries": [text_query, vector_query],
                }
            }
        )
    else:
        search = search.query(text_query)

    return search


def construct_search(search_params):  # noqa: C901, PLR0912
    """
    Construct a learning resources search based on the query


    Args:
        search_params (dict): The opensearch query params returned from
        LearningResourcesSearchRequestSerializer

    Returns:
        opensearch_dsl.Search: an opensearch search instance
    """

    if (
        not search_params.get("resource_type")
        and search_params.get("endpoint") != CONTENT_FILE_TYPE
    ):
        search_params["resource_type"] = list(LEARNING_RESOURCE_TYPES)

    use_hybrid_search = search_params.get("search_mode") == HYBRID_SEARCH_MODE

    indexes = relevant_indexes(
        search_params.get("resource_type"),
        search_params.get("aggregations"),
        search_params.get("endpoint"),
        use_hybrid_search,
    )

    search = Search(index=",".join(indexes))

    search = search.source(fields={"excludes": SOURCE_EXCLUDED_FIELDS})

    program_index_boost = settings.SEARCH_PROGRAM_INDEX_BOOST

    if (
        program_index_boost
        and program_index_boost != 1
        and search_params.get("endpoint") != CONTENT_FILE_TYPE
        and not use_hybrid_search
        and search_params.get("q")
    ):
        search = search.extra(
            indices_boost=[{get_default_alias_name(PROGRAM_TYPE): program_index_boost}]
        )

    if (
        search_params.get("q")
        and not search_params.get("sortby")
        and not use_hybrid_search
    ):
        # Only use DFS for keyword search, sorting by relevance (no explicit sort)
        search = search.params(search_type="dfs_query_then_fetch")
    if search_params.get("offset"):
        search = search.extra(from_=search_params.get("offset"))

    if search_params.get("limit"):
        search = search.extra(size=search_params.get("limit"))

    if search_params.get("sortby"):
        search = search.sort(*generate_sort_clause(search_params))
    elif not search_params.get("q"):
        search = search.sort(*DEFAULT_SORT)

    if search_params.get("endpoint") == CONTENT_FILE_TYPE:
        query_type_query = {"exists": {"field": "content_type"}}
    else:
        query_type_query = {"exists": {"field": "resource_type"}}

    if search_params.get("q"):
        text = re.sub("[\u201c\u201d]", '"', search_params.get("q"))

        search = add_text_query_to_search(
            search, text, search_params, query_type_query, use_hybrid_search
        )

    else:
        search = search.query(query_type_query)

    filter_clauses = generate_filter_clauses(search_params)

    search = search.post_filter("bool", must=list(filter_clauses.values()))

    if search_params.get("aggregations"):
        aggregation_clauses = generate_aggregation_clauses(
            search_params, filter_clauses
        )
        search = search.extra(aggs=aggregation_clauses)

    if search_params.get("dev_mode"):
        search = search.extra(explain=True)

    return search


def execute_learn_search(search_params):
    """
    Execute a learning resources search based on the query


    Args:
        search_params (dict): The opensearch query params returned from
        LearningResourcesSearchRequestSerializer

    Returns:
        dict: The opensearch response dict
    """
    if search_params.get("endpoint") != CONTENT_FILE_TYPE:
        if search_params.get("yearly_decay_percent") is None:
            search_params["yearly_decay_percent"] = (
                settings.DEFAULT_SEARCH_STALENESS_PENALTY
            )

        if search_params.get("search_mode") is None:
            search_params["search_mode"] = settings.DEFAULT_SEARCH_MODE
        if search_params.get("slop") is None:
            search_params["slop"] = settings.DEFAULT_SEARCH_SLOP
        if search_params.get("min_score") is None:
            search_params["min_score"] = settings.DEFAULT_SEARCH_MINIMUM_SCORE_CUTOFF
        if search_params.get("max_incompleteness_penalty") is None:
            search_params["max_incompleteness_penalty"] = (
                settings.DEFAULT_SEARCH_MAX_INCOMPLETENESS_PENALTY
            )
    search = construct_search(search_params)

    if search_params.get("search_mode") == HYBRID_SEARCH_MODE:
        search = search.extra(search_pipeline=HYBRID_SEARCH_PIPELINE_NAME)

    results = search.execute().to_dict()
    if results.get("_shards", {}).get("failures"):
        log.error(
            "Search encountered shard failures: %s",
            results.get("_shards").get("failures"),
        )
    return results


def subscribe_user_to_search_query(
    user, search_params, source_type=PercolateQuery.SEARCH_SUBSCRIPTION_TYPE
):
    """
    Subscribe a user to a search query


    Args:
        user: The User to subscribe
        search_params (dict): The opensearch query params returned from
        LearningResourcesSearchRequestSerializer

    Returns:
        dict: The opensearch response dict
    """
    adjusted_original_query = adjust_original_query_for_percolate(search_params)
    percolate_query, _ = PercolateQuery.objects.get_or_create(
        source_type=source_type,
        original_query=adjusted_original_query,
        query=adjust_query_for_percolator(adjusted_original_query),
    )
    if not percolate_query.users.filter(id=user.id).exists():
        percolate_query.users.add(user)
    return percolate_query


def unsubscribe_user_from_search_query(
    user, search_params, source_type=PercolateQuery.SEARCH_SUBSCRIPTION_TYPE
):
    """
    Unsubscribe a user to a search query


    Args:
        user: The User to unsubscribe
        search_params (dict): The opensearch query params returned from
        LearningResourcesSearchRequestSerializer

    Returns:
        dict: The opensearch response dict
    """
    adjusted_original_query = adjust_original_query_for_percolate(search_params)

    percolate_query = PercolateQuery.objects.filter(
        source_type=source_type,
        original_query=adjusted_original_query,
        query=adjust_query_for_percolator(adjusted_original_query),
    ).first()
    return unsubscribe_user_from_percolate_query(user, percolate_query)


def unsubscribe_user_from_percolate_query(user, percolate_query):
    """
    Unsubscribe a user to a search percolate query


    Args:
        user: The User to unsubscribe
        percolate_query: The PercolateQuery object to unsub from
    Returns:
        dict: The percolate query
    """
    if percolate_query.users.filter(id=user.id).exists():
        percolate_query.users.remove(user)
    return percolate_query


def user_subscribed_to_query(
    user, search_params, source_type=PercolateQuery.SEARCH_SUBSCRIPTION_TYPE
):
    """
    Check if a user is subscribed to a search query


    Args:
        user: The User to check
        search_params (dict): The opensearch query params returned from
        LearningResourcesSearchRequestSerializer

    Returns:
        bool: Whether or not the user has subscribed to the query
    """
    adjusted_original_query = adjust_original_query_for_percolate(search_params)
    percolate_query = PercolateQuery.objects.filter(
        source_type=source_type,
        original_query=adjusted_original_query,
    ).first()
    return (
        percolate_query.users.filter(id=user.id).exists() if percolate_query else False
    )


@cache
def _topic_decision_model():
    """
    Build the decision model that tags resources with topics, once per process.

    ol_llm is imported here rather than at module level: importing it loads opik,
    which main/boot_imports_test.py keeps off the boot path.
    """
    import ol_llm

    from main.llm import configure_ol_llm, decision_use_case

    configure_ol_llm()
    return ol_llm.build_model(decision_use_case("resource-topics", profile="batch"))


# How much of a resource's text the decision model judges. Every topic is its own
# question about the same text, so the text's length is paid once per topic.
DECISION_TOPICS_MAX_CHARS = 4000


def _topic_probabilities(text: str, topic_names: list[str]) -> dict[str, float]:
    """
    Ask the decision model how likely the text is about each topic.

    Each topic is one yes/no question. A System One server caps the questions in
    one request (Ollama at 64), so the topics go in batches of at most
    DECISION_TOPICS_MAX_QUESTIONS. Their sizes differ by at most one, so no batch
    is a single topic (with a cap of 3 or more), which the model can't answer as
    a list of options.

    Returns:
        dict: the probability of yes for each topic name
    """
    from pydantic import Field, create_model
    from pydantic_ai import Agent

    model = _topic_decision_model()
    probabilities = {}
    count = len(topic_names)
    batch_count = math.ceil(count / settings.DECISION_TOPICS_MAX_QUESTIONS)
    for index in range(batch_count):
        batch = tuple(
            topic_names[
                index * count // batch_count : (index + 1) * count // batch_count
            ]
        )
        output_type = create_model(
            "ResourceTopics",
            topics=(
                list[Literal[batch]],
                Field(description="The subject topics this resource covers"),
            ),
        )
        agent = Agent(
            model,
            output_type=output_type,
            instructions="Which subject topics is this MIT learning resource about?",
        )
        result = agent.run_sync(text)
        probabilities |= result.response.provider_details["probabilities"]["topics"]
    return probabilities


def get_similar_topics_decision(value_doc: dict, num_topics: int) -> list[str]:
    """
    Get the topics a resource is about, as judged by a decision model.

    Every topic is offered to the model (OL_LLM_DECISION_MODEL) as a yes/no
    question about the resource's text. The topics it is likeliest about are
    returned, if at least DECISION_TOPICS_MIN_PROBABILITY likely.

    Args:
        value_doc (dict):
            the resource's text fields, e.g. title and description
        num_topics (int):
            the most topics to return
    Returns:
        list of str:
            topic names, likeliest first. Empty if the model can't be reached.
    """
    text = "\n".join(
        f"{key.replace('_', ' ').capitalize()}: {value}"
        for key, value in value_doc.items()
        if value
    )[:DECISION_TOPICS_MAX_CHARS]
    topic_names = list(
        LearningResourceTopic.objects.values_list("name", flat=True)
        .distinct()
        .order_by("name")
    )
    if not text or not topic_names:
        return []
    try:
        probabilities = _topic_probabilities(text, topic_names)
    except Exception:
        # Topics are optional: a resource still loads without them
        log.exception("Could not get topics from the decision model")
        return []
    likely = [
        (name, probability)
        for name, probability in probabilities.items()
        if probability >= settings.DECISION_TOPICS_MIN_PROBABILITY
    ]
    likely.sort(key=lambda item: item[1], reverse=True)
    return [name for name, _ in likely[:num_topics]]


def get_similar_topics(
    value_doc: dict, num_topics: int, min_term_freq: int, min_doc_freq: int
) -> list[str]:
    """
    Get a list of similar topics based on text values

    Args:
        value_doc (dict):
            a document representing the data fields we want to search with
        num_topics (int):
            number of topics to return
        min_term_freq (int):
            minimum times a term needs to show up in input
        min_doc_freq (int):
            minimum times a term needs to show up in docs

    Returns:
        list of str:
            list of topic values
    """
    indexes = relevant_indexes(
        [COURSE_TYPE], [], endpoint=LEARNING_RESOURCE, use_hybrid_search=False
    )
    search = Search(index=",".join(indexes))
    search = search.filter("term", resource_type=COURSE_TYPE)
    search = search.query(
        MoreLikeThis(
            like=[{"doc": value_doc, "fields": list(value_doc.keys())}],
            fields=[
                "course.course_numbers.value",
                "title",
                "description",
                "full_description",
            ],
            min_term_freq=min_term_freq,
            min_doc_freq=min_doc_freq,
        )
    )
    search = search.source(includes="topics")

    response = search.execute()

    topics = [topic.to_dict()["name"] for hit in response.hits for topic in hit.topics]

    counter = Counter(topics)
    return list(dict(counter.most_common(num_topics)).keys())


def get_similar_resources(  # noqa: PLR0913, PLR0917
    value_doc: dict,
    num_resources: int,
    min_term_freq: int,
    min_doc_freq: int,
    use_embeddings,
    filter_params=None,
) -> QuerySet[LearningResource]:
    """
    Get a list of similar resources based on another resource

    Args:
        value_doc (dict):
            a document representing the data fields we want to search with
        num_resources (int):
            number of resources to return
        min_term_freq (int):
            minimum times a term needs to show up in input
        min_doc_freq (int):
            minimum times a term needs to show up in docs
        use_embeddings (bool):
            use vector embeddings to retrieve results
        filter_params (dict):
            optional filter parameters (validated serializer data); each
            backend translates these to its own filter format

    Returns:
        QuerySet[LearningResource]:
            queryset of learning resources
    """
    if use_embeddings:
        return get_similar_resources_qdrant(
            value_doc, num_resources, filter_params=filter_params
        )
    return get_similar_resources_opensearch(
        value_doc,
        num_resources,
        min_term_freq,
        min_doc_freq,
        filter_params=filter_params,
    )


def _qdrant_similar_results(
    input_query,
    num_resources=6,
    collection_name=RESOURCES_COLLECTION_NAME,
    score_threshold=0,
    query_filter=None,
):
    """
    Get similar resources from qdrant

    Args:
        input_query:
            query input for Qdrant similarity search; may be either a point id
            or a raw embedding vector, depending on the caller
        num_resources (int):
            number of resources to return
        collection_name (str):
            qdrant collection name
        score_threshold (float):
            minimum similarity score
        query_filter:
            optional Qdrant filter to apply alongside the similarity search

    Returns:
        list of dict:
            list of serialized resources
    """
    from vector_search.utils import (
        qdrant_client,
    )

    encoder = dense_encoder()
    client = qdrant_client(collection_name)
    return [
        hit.payload
        for hit in client.query_points(
            collection_name=collection_name,
            query=input_query,
            limit=num_resources,
            using=encoder.model_short_name(),
            score_threshold=score_threshold,
            query_filter=query_filter,
        ).points
    ]


def get_similar_resources_qdrant(
    value_doc: dict, num_resources: int, filter_params=None
) -> QuerySet[LearningResource]:
    """
    Get a list of similar resources from qdrant

    Args:
        value_doc (dict):
            a document representing the data fields we want to search with
        num_resources (int):
            number of resources to return
        filter_params (dict):
            optional filter parameters (validated serializer data) to narrow
            the similarity search

    Returns:
        list of learning resources
    """
    from vector_search.utils import (
        qdrant_query_conditions,
        vector_point_id,
        vector_point_key,
    )

    query_filter = qdrant_query_conditions(filter_params) if filter_params else None
    hits = _qdrant_similar_results(
        input_query=vector_point_id(vector_point_key(value_doc)),
        num_resources=num_resources,
        query_filter=query_filter,
    )
    return (
        LearningResource.objects.for_search_serialization()
        .filter(
            readable_id__in=[
                resource["readable_id"] for resource in hits if resource["published"]
            ]
        )
        .exclude(id=value_doc["id"])
    )


def get_similar_resources_opensearch(
    value_doc: dict,
    num_resources: int,
    min_term_freq: int,
    min_doc_freq: int,
    filter_params=None,
) -> QuerySet[LearningResource]:
    """
    Get a list of similar resources from opensearch

    Args:
        value_doc (dict):
            a document representing the data fields we want to search with
        num_resources (int):
            number of resources to return
        min_term_freq (int):
            minimum times a term needs to show up in input
        min_doc_freq (int):
            minimum times a term needs to show up in docs
        filter_params (dict):
            optional filter parameters (validated serializer data) to narrow
            the similarity search

    Returns:
        list of learning resources
    """
    indexes = relevant_indexes(
        LEARNING_RESOURCE_TYPES, [], endpoint=LEARNING_RESOURCE, use_hybrid_search=False
    )
    search = Search(index=",".join(indexes))
    if num_resources:
        # adding +1 to num_resources since we filter out existing resource.id
        search = search.extra(size=num_resources + 1)
    mlt_query = MoreLikeThis(
        like=[{"doc": value_doc, "fields": list(value_doc.keys())}],
        fields=[
            "course.course_numbers.value",
            "title",
            "description",
            "full_description",
        ],
        min_term_freq=min_term_freq,
        min_doc_freq=min_doc_freq,
    )
    # generate_filter_clauses expects list values; scalar booleans (from
    # ArrayWrappedBoolean validated_data) must be wrapped before iterating.
    normalized_params = {
        k: [v] if isinstance(v, bool) else v for k, v in (filter_params or {}).items()
    }
    filter_clauses = generate_filter_clauses(normalized_params)
    # Wrap all filters in a bool/must so opensearch-dsl serializes them as a
    # single AND'd filter dict rather than a bare list (which it may not handle).
    combined_filter = {
        "bool": {
            "must": [{"exists": {"field": "resource_type"}}, *filter_clauses.values()]
        }
    }
    # return only learning_resources
    search = search.query("bool", must=[mlt_query], filter=combined_filter)
    response = search.execute()
    return LearningResource.objects.for_search_serialization().filter(
        id__in=[
            resource.id for resource in response.hits if resource.id != value_doc["id"]
        ],
        published=True,
    )
