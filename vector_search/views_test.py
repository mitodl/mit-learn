import asyncio
from datetime import timedelta
from types import SimpleNamespace

import grpc
import pytest
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone
from qdrant_client import models
from qdrant_client.http.models.models import CountResult
from rest_framework.exceptions import (
    NotAuthenticated,
    NotFound,
    PermissionDenied,
    Throttled,
    ValidationError,
)

from learning_resources.constants import GROUP_CONTENT_FILE_CONTENT_VIEWERS
from learning_resources.factories import (
    LearningResourceFactory,
    LearningResourceRunFactory,
)
from learning_resources_search.serializers import serialize_bulk_learning_resources
from vector_search.constants import (
    COMPLETENESS_PAYLOAD_KEY,
    CONTENT_FILES_COLLECTION_NAME,
    CONTENT_FILES_RETRIEVE_PAYLOAD,
    QDRANT_CONTENT_FILE_PARAM_MAP,
    RESOURCE_AGE_DATE_PAYLOAD_KEY,
    RESOURCES_COLLECTION_NAME,
    RESOURCES_PAYLOAD_EXCLUDE,
    RESOURCES_RETRIEVE_PAYLOAD,
    SECONDS_PER_YEAR,
)
from vector_search.encoders.utils import dense_encoder, sparse_encoder
from vector_search.utils import custom_score_formula, score_formula_query
from vector_search.views import (
    QdrantView,
    _relative_score_floor,
    _retrieve_payloads,
)


@pytest.fixture
def content_file_viewer(client, django_user_model):
    """Log in a user permitted to view content-file search results."""
    user = django_user_model.objects.create()
    group, _ = Group.objects.get_or_create(name=GROUP_CONTENT_FILE_CONTENT_VIEWERS)
    group.user_set.add(user)
    client.force_login(user)
    return user


@pytest.fixture
def mock_qdrant(mocker):
    """Async Qdrant client mock wired into both views and utils.

    Defaults to an empty result set (no hits, count 0); tests needing hits
    override ``query_points`` / ``count`` on the returned mock.
    """
    qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    empty = mocker.MagicMock()
    empty.points = []
    qdrant.query_points = mocker.AsyncMock(return_value=empty)
    qdrant.query_points_groups = mocker.AsyncMock()
    qdrant.count = mocker.AsyncMock(return_value=CountResult(count=0))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=qdrant)
    mocker.patch("vector_search.utils.async_qdrant_client", return_value=qdrant)
    return qdrant


def _retrieve_from(points, collection_name=RESOURCES_COLLECTION_NAME):
    """
    Build a Qdrant ``retrieve`` side effect returning the payloads of ``points``,
    for a search of ``collection_name``.
    """
    payloads = {point.id: point.payload for point in points}

    async def retrieve(*, ids, **kwargs):
        assert kwargs["collection_name"] == collection_name
        return [
            SimpleNamespace(id=point_id, payload=payloads[point_id])
            for point_id in ids
            if point_id in payloads
        ]

    return retrieve


def test_vector_search_filters(mocker, client):
    """Test vector search with query uses query filters"""

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.query_points_groups = mocker.AsyncMock()
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))
    params = {
        "q": "test",
        "topic": ["test"],
        "offered_by": ["ocw"],
        "platform": ["edx"],
        "resource_type": ["course"],
        "resource_category": ["Course", "Practice & Assignment"],
        "free": True,
        "department": ["6", "7"],
    }

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"), data=params
    )

    assert all(
        condition in mock_qdrant.query_points.mock_calls[0].kwargs["query_filter"].must
        for condition in [
            models.FieldCondition(
                key="offered_by.code", match=models.MatchAny(any=["ocw"])
            ),
            models.FieldCondition(
                key="platform.code", match=models.MatchAny(any=["edx"])
            ),
            models.FieldCondition(
                key="resource_type", match=models.MatchAny(any=["course"])
            ),
            models.FieldCondition(
                key="resource_category",
                match=models.MatchAny(any=["Course", "Practice & Assignment"]),
            ),
            models.FieldCondition(key="free", match=models.MatchValue(value=True)),
            models.FieldCondition(
                key="departments[].department_id",
                match=models.MatchAny(any=["6", "7"]),
            ),
        ]
    )


def test_vector_search_filters_empty_query(mocker, client):
    """Test vector search filters with empty query uses scroll filters"""

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.query_points_groups = mocker.AsyncMock()
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )

    params = {
        "q": "",
        "topic": ["test"],
        "offered_by": ["ocw"],
        "platform": ["edx"],
        "resource_type": ["course"],
        "resource_category": ["Course", "Practice & Assignment"],
        "free": True,
        "department": ["6", "7"],
    }

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"), data=params
    )

    assert all(
        condition in mock_qdrant.scroll.mock_calls[0].kwargs["scroll_filter"].must
        for condition in [
            models.FieldCondition(
                key="offered_by.code", match=models.MatchAny(any=["ocw"])
            ),
            models.FieldCondition(
                key="platform.code", match=models.MatchAny(any=["edx"])
            ),
            models.FieldCondition(
                key="resource_type", match=models.MatchAny(any=["course"])
            ),
            models.FieldCondition(
                key="resource_category",
                match=models.MatchAny(any=["Course", "Practice & Assignment"]),
            ),
            models.FieldCondition(key="free", match=models.MatchValue(value=True)),
            models.FieldCondition(
                key="departments[].department_id",
                match=models.MatchAny(any=["6", "7"]),
            ),
        ]
    )


@pytest.mark.parametrize("q", ["test", ""])
@pytest.mark.parametrize("published", ["false", "False", "0", "true", None])
def test_vector_search_always_filters_published(mocker, client, q, published):
    """A caller-supplied published param must never change the published filter"""

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.query_points_groups = mocker.AsyncMock()
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=0))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    params = {"q": q}
    if published is not None:
        params["published"] = published

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"), data=params
    )

    if q:
        query_filter = mock_qdrant.query_points.mock_calls[0].kwargs["query_filter"]
    else:
        query_filter = mock_qdrant.scroll.mock_calls[0].kwargs["scroll_filter"]
    published_conditions = [c for c in query_filter.must if c.key == "published"]
    assert published_conditions == [
        models.FieldCondition(key="published", match=models.MatchValue(value=True))
    ]


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "user_role",
    [
        "anonymous",
        "normal",
        "admin",
        "group_content_file_content_viewer",
    ],
)
def test_content_file_vector_search_filters(
    mocker, client, django_user_model, user_role
):
    """Test content file vector search with query uses query filters"""

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.query_points_groups = mocker.AsyncMock()
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))
    params = {
        "q": "test",
        "offered_by": ["ocw"],
        "platform": ["edx"],
        "key": ["testfilename.pdf"],
        "edx_module_id": ["block-v1:MITx+6.00x+2T2020+type@problem+block@abc"],
        "course_number": ["test"],
        "content_feature_type": ["test_feature"],
        "run_readable_id": ["test_run_id"],
        "resource_readable_id": ["test_resource_id_1", "test_resource_id_2"],
    }

    if user_role == "admin":
        admin_user = django_user_model.objects.create_superuser(
            "admin", "admin@example.com", "pass"
        )
        client.force_login(admin_user)
    elif user_role == "group_content_file_content_viewer":
        user = django_user_model.objects.create()
        group, _ = Group.objects.get_or_create(name=GROUP_CONTENT_FILE_CONTENT_VIEWERS)
        group.user_set.add(user)
        client.force_login(user)
    elif user_role == "normal":
        user = django_user_model.objects.create()
        client.force_login(user)

    if user_role in ["admin", "group_content_file_content_viewer"]:
        client.get(reverse("vector_search:v0:vector_content_files_search"), data=params)
        assert all(
            condition
            in mock_qdrant.query_points.mock_calls[0].kwargs["query_filter"].must
            for condition in [
                models.FieldCondition(
                    key="offered_by.code", match=models.MatchAny(any=["ocw"])
                ),
                models.FieldCondition(
                    key="platform.code", match=models.MatchAny(any=["edx"])
                ),
                models.FieldCondition(
                    key="edx_module_id",
                    match=models.MatchAny(
                        any=["block-v1:MITx+6.00x+2T2020+type@problem+block@abc"]
                    ),
                ),
                models.FieldCondition(
                    key="run_readable_id", match=models.MatchAny(any=["test_run_id"])
                ),
                models.FieldCondition(
                    key="resource_readable_id",
                    match=models.MatchAny(
                        any=["test_resource_id_1", "test_resource_id_2"]
                    ),
                ),
            ]
        )

    else:
        response = client.get(
            reverse("vector_search:v0:vector_content_files_search"), data=params
        )
        # SessionAuthentication sends no WWW-Authenticate challenge, so DRF
        # answers an anonymous caller with 403 rather than 401.
        assert response.status_code == 403
        assert response.json()["error_type"] == (
            NotAuthenticated.__name__
            if user_role == "anonymous"
            else PermissionDenied.__name__
        )
        mock_qdrant.query_points.assert_not_called()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    ("exc", "status_code"),
    [
        (ValidationError({"q": ["Invalid."]}), 400),
        (NotFound(), 404),
        (Throttled(wait=30), 429),
    ],
)
def test_vector_search_drf_exceptions_get_their_status(
    mocker, client, exc, status_code
):
    """A DRF exception raised in a Qdrant view gets DRF's response, not a 500."""
    mocker.patch.object(
        QdrantView, "async_vector_search", new=mocker.AsyncMock(side_effect=exc)
    )

    response = client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={"q": "test"},
    )

    assert response.status_code == status_code
    assert response.json()["error_type"] == type(exc).__name__
    if isinstance(exc, Throttled):
        assert response["Retry-After"] == "30"


def _qdrant_error(code):
    """Build the gRPC error the async Qdrant client raises."""
    return grpc.aio.AioRpcError(
        code=code,
        initial_metadata=grpc.aio.Metadata(),
        trailing_metadata=grpc.aio.Metadata(),
        details="test error",
    )


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("content_file_viewer")
def test_content_file_vector_search_missing_collection_override_returns_400(
    client, mock_qdrant
):
    """A collection_name the caller named that doesn't exist gets a 400."""
    mock_qdrant.query_points.side_effect = _qdrant_error(grpc.StatusCode.NOT_FOUND)

    response = client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={"q": "test", "collection_name": "does_not_exist"},
    )

    assert response.status_code == 400
    assert response.json() == {"collection_name": ["Collection does not exist."]}


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("content_file_viewer")
@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"group_by": "does_not_exist"}, "group_by"),
        ({"group_by": "platform.code"}, "group_by"),
        ({"group_by": "key", "group_size": 0}, "group_size"),
    ],
)
def test_content_file_vector_search_rejects_bad_group_params(
    client, mock_qdrant, params, field
):
    """A group_by Qdrant can't group on, or a group_size below 1, gets a 400."""
    response = client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={"q": "test", **params},
    )

    assert response.status_code == 400
    assert list(response.json()) == [field]
    mock_qdrant.query_points_groups.assert_not_called()


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("content_file_viewer")
@pytest.mark.parametrize(
    ("params", "code"),
    [
        ({}, grpc.StatusCode.NOT_FOUND),
        ({"collection_name": "does_not_exist"}, grpc.StatusCode.UNAVAILABLE),
    ],
)
def test_content_file_vector_search_other_qdrant_errors_propagate(
    client, mock_qdrant, params, code
):
    """A missing default collection or a server error is not the caller's fault."""
    exc = _qdrant_error(code)
    mock_qdrant.query_points.side_effect = exc

    with pytest.raises(type(exc)):
        client.get(
            reverse("vector_search:v0:vector_content_files_search"),
            data={"q": "test", **params},
        )


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("content_file_viewer")
def test_content_file_vector_search_missing_named_default_collection_propagates(
    client, mock_qdrant, mocker, settings
):
    """OCW names the default collection. If it's missing, that's ours, not a 400."""
    # The constant is built at import, before conftest sets the test base name.
    mocker.patch(
        "vector_search.views.CONTENT_FILES_COLLECTION_NAME",
        f"{settings.QDRANT_BASE_COLLECTION_NAME}.content_files",
    )
    exc = _qdrant_error(grpc.StatusCode.NOT_FOUND)
    mock_qdrant.query_points.side_effect = exc

    with pytest.raises(type(exc)):
        client.get(
            reverse("vector_search:v0:vector_content_files_search"),
            data={"q": "test", "collection_name": "content_files"},
        )


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize(
    "exc",
    [
        RuntimeError("boom"),
        _qdrant_error(grpc.StatusCode.NOT_FOUND),
        _qdrant_error(grpc.StatusCode.INVALID_ARGUMENT),
        _qdrant_error(grpc.StatusCode.UNAVAILABLE),
        _qdrant_error(grpc.StatusCode.INTERNAL),
        _qdrant_error(grpc.StatusCode.DEADLINE_EXCEEDED),
    ],
)
def test_vector_search_unexpected_errors_propagate(client, mock_qdrant, exc):
    """Errors DRF doesn't know how to answer still reach Django's error handling."""
    mock_qdrant.query_points.side_effect = exc

    with pytest.raises(type(exc)):
        client.get(
            reverse("vector_search:v0:vector_learning_resources_search"),
            data={"q": "test"},
        )


@pytest.mark.django_db(transaction=True)
def test_content_file_vector_search_filters_empty_query(
    mocker, client, django_user_model
):
    """Test content file vector search with query uses query filters"""

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.query_points_groups = mocker.AsyncMock()
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))
    # omit the q param
    params = {
        "offered_by": ["ocw"],
        "platform": ["edx"],
        "key": ["testfilename.pdf"],
        "edx_module_id": ["block-v1:MITx+6.00x+2T2020+type@problem+block@abc"],
        "course_number": ["test"],
        "content_feature_type": ["test_feature"],
        "run_readable_id": ["test_run_id"],
        "resource_readable_id": ["test_resource_id_1", "test_resource_id_2"],
    }

    user = django_user_model.objects.create()
    group, _ = Group.objects.get_or_create(name=GROUP_CONTENT_FILE_CONTENT_VIEWERS)
    group.user_set.add(user)
    client.force_login(user)

    client.get(reverse("vector_search:v0:vector_content_files_search"), data=params)
    assert all(
        condition in mock_qdrant.scroll.mock_calls[0].kwargs["scroll_filter"].must
        for condition in [
            models.FieldCondition(
                key="offered_by.code", match=models.MatchAny(any=["ocw"])
            ),
            models.FieldCondition(
                key="platform.code", match=models.MatchAny(any=["edx"])
            ),
            models.FieldCondition(
                key="edx_module_id",
                match=models.MatchAny(
                    any=["block-v1:MITx+6.00x+2T2020+type@problem+block@abc"]
                ),
            ),
            models.FieldCondition(
                key="run_readable_id", match=models.MatchAny(any=["test_run_id"])
            ),
            models.FieldCondition(
                key="resource_readable_id",
                match=models.MatchAny(any=["test_resource_id_1", "test_resource_id_2"]),
            ),
        ]
    )


@pytest.mark.django_db(transaction=True)
def test_content_file_vector_search_filters_custom_collection(
    mocker, client, django_user_model
):
    """Test content file vector search uses custom collection if specified"""

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    custom_collection_name = "foo_bar_collection"
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.query_points_groups = mocker.AsyncMock()
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))

    params = {
        "offered_by": ["ocw"],
        "platform": ["edx"],
        "key": ["testfilename.pdf"],
        "course_number": ["test"],
        "content_feature_type": ["test_feature"],
        "run_readable_id": ["test_run_id"],
        "resource_readable_id": ["test_resource_id_1", "test_resource_id_2"],
        "collection_name": custom_collection_name,
    }

    user = django_user_model.objects.create()
    group, _ = Group.objects.get_or_create(name=GROUP_CONTENT_FILE_CONTENT_VIEWERS)
    group.user_set.add(user)
    client.force_login(user)

    response = client.get(
        reverse("vector_search:v0:vector_content_files_search"), data=params
    )

    assert response.status_code == 200
    assert (
        mock_qdrant.scroll.mock_calls[0]
        .kwargs["collection_name"]
        .endswith(custom_collection_name)
    )


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("extra_params", [{}, {"collection_name": "content_files"}])
def test_content_file_vector_search_uses_the_configured_collection(
    mocker, client, django_user_model, extra_params
):
    """
    Content-file search reads the configured collection through its client,
    also when the caller names content_files (as syllabus chat does)
    """
    configured = "platform_content_files"
    mocker.patch("vector_search.views.CONTENT_FILES_COLLECTION_NAME", configured)
    mocker.patch.dict(
        "vector_search.utils.COLLECTION_PARAM_MAP",
        {configured: QDRANT_CONTENT_FILE_PARAM_MAP},
    )
    mock_qdrant = mocker.AsyncMock()
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))
    client_for = mocker.patch(
        "vector_search.views.async_qdrant_client", return_value=mock_qdrant
    )
    user = django_user_model.objects.create()
    group, _ = Group.objects.get_or_create(name=GROUP_CONTENT_FILE_CONTENT_VIEWERS)
    group.user_set.add(user)
    client.force_login(user)

    response = client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={"q": "test", "offered_by": ["ocw"], **extra_params},
    )

    assert response.status_code == 200
    assert client_for.mock_calls
    assert {call.args for call in client_for.mock_calls} == {(configured,)}
    assert mock_qdrant.query_points.mock_calls[0].kwargs["collection_name"] == (
        configured
    )


@pytest.mark.django_db(transaction=True)
def test_content_file_vector_search_group_parameters(mocker, client, django_user_model):
    """Test content file vector search uses custom collection if specified"""

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    custom_collection_name = "foo_bar_collection"

    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.query_points_groups = mocker.AsyncMock()
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))
    contentfile_keys = ["somefile.pdf", "trest.csv", "newfile.txt", "presentation.pptx"]

    mock_groups = []

    for i in range(4):
        mock_group = mocker.MagicMock()
        hits = []
        key = contentfile_keys[i % len(contentfile_keys)]
        for j in range(i + 1):
            mock_point = mocker.MagicMock()
            mock_point.payload = {
                "key": key,
                "course_number": f"course-{j}",
                "common_attribute_1": "common",
                "common_attribute_2": "common2",
                "common_attribute_different_value": f"different-{j}",
                "chunk_content": "test",
                "content_feature_type": "test_feature",
                "run_readable_id": f"run-{j}",
                "resource_readable_id": f"resource-{j}",
            }
            hits.append(mock_point)
        mock_group.hits = hits
        mock_groups.append(mock_group)
    mock_group_result = mocker.MagicMock()
    mock_group_result.groups = mock_groups
    mock_qdrant.query_points_groups = mocker.AsyncMock(return_value=mock_group_result)
    params = {
        "group_by": "key",
        "resource_readable_id": ["test_resource_id_1", "test_resource_id_2"],
        "collection_name": custom_collection_name,
        "q": "test",
    }
    user = django_user_model.objects.create()
    group, _ = Group.objects.get_or_create(name=GROUP_CONTENT_FILE_CONTENT_VIEWERS)
    group.user_set.add(user)
    client.force_login(user)

    response = client.get(
        reverse("vector_search:v0:vector_content_files_search"), data=params
    )
    response_json = response.json()

    assert response.status_code == 200
    for i in range(len(response_json["results"])):
        result = response_json["results"][i]
        assert result["key"] in contentfile_keys
        assert result["common_attribute_1"] == "common"
        assert result["common_attribute_2"] == "common2"
        assert len(result["chunks"]) == i + 1
        if i > 1:
            assert "common_attribute_different_value" not in result
    assert len(response_json["results"]) == len(contentfile_keys)
    assert (
        mock_qdrant.query_points_groups.mock_calls[0]
        .kwargs["collection_name"]
        .endswith(custom_collection_name)
    )


def test_qdrant_view_format_order_by():
    view = QdrantView()

    order_by = view._format_order_by("views")  # noqa: SLF001
    assert order_by.key == "views"
    assert order_by.direction == models.Direction.ASC

    order_by = view._format_order_by("-views")  # noqa: SLF001
    assert order_by.key == "views"
    assert order_by.direction == models.Direction.DESC

    order_by = view._format_order_by("-")  # noqa: SLF001
    assert order_by.key == "-"
    assert order_by.direction == models.Direction.ASC


@pytest.mark.parametrize("query_string", ["", "test"])
@pytest.mark.parametrize("hybrid_search", [True, False])
@pytest.mark.parametrize("min_score", [0.0, 0.1, None])
@pytest.mark.parametrize("sortby", ["-views", "views", None])
def test_vector_search_sortby_parameter(  # noqa: PLR0913
    mocker, client, query_string, hybrid_search, min_score, sortby
):
    """Test vector search properly passes sortby parameter to qdrant client"""

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )

    params = {
        "q": query_string,
        "sortby": sortby,
        "hybrid_search": hybrid_search,
        "score_cutoff": min_score,
    }
    view = QdrantView()
    asyncio.run(
        view.async_vector_search(
            query_string,
            params,
            order_by=sortby,
            score_cutoff=min_score,
            hybrid_search=hybrid_search,
        )
    )

    if query_string:
        call_kwargs = mock_qdrant.query_points.mock_calls[0].kwargs
        if hybrid_search:
            if sortby and min_score is None:
                assert isinstance(call_kwargs["query"], models.OrderByQuery)
                assert call_kwargs["query"].order_by.key == "views"
            else:
                assert isinstance(call_kwargs["query"], models.FusionQuery)

    else:
        call_kwargs = mock_qdrant.scroll.mock_calls[0].kwargs
        if sortby:
            assert "order_by" in call_kwargs
            assert call_kwargs["order_by"].key == "views"
            if sortby.startswith("-"):
                assert call_kwargs["order_by"].direction == models.Direction.DESC
            else:
                assert call_kwargs["order_by"].direction == models.Direction.ASC


@pytest.mark.parametrize("hybrid_search", [True, False])
def test_vector_search_nullable_sortby_keeps_results(mocker, client, hybrid_search):
    """
    Ordering by next_start_date goes through a formula: Qdrant's order_by would
    drop every resource without an upcoming run -- every learning material, and
    most courses -- instead of ordering them last.
    """
    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )

    view = QdrantView()
    asyncio.run(
        view.async_vector_search(
            "test",
            {"q": "test", "sortby": "next_start_date"},
            order_by="next_start_date",
            hybrid_search=hybrid_search,
        )
    )

    query = mock_qdrant.query_points.mock_calls[0].kwargs["query"]
    assert isinstance(query, models.FormulaQuery)
    assert list(query.defaults) == ["next_start_date"]


def _scroll_page_mock(mocker, dated, undated):
    """
    Build an async client whose ordered scroll returns `dated` points and
    whose is_empty scroll returns `undated`, each labelled by readable_id.
    """
    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    dated_points = [
        mocker.MagicMock(payload={"readable_id": f"dated-{index}"})
        for index in range(dated)
    ]
    undated_points = [
        mocker.MagicMock(payload={"readable_id": f"undated-{index}"})
        for index in range(undated)
    ]
    mock_qdrant.scroll = mocker.AsyncMock(
        side_effect=[(dated_points, None), (undated_points, None)]
    )
    mock_qdrant.retrieve = mocker.AsyncMock(
        side_effect=_retrieve_from(dated_points + undated_points)
    )
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )
    return mock_qdrant


@pytest.mark.parametrize(
    ("sortby", "expected_scrolls"),
    [
        # nothing to rank an unqueried scroll by, so the points order_by leaves
        # out are appended in a second scroll
        ("next_start_date", 2),
        # on every payload -- order_by leaves nothing out
        ("-created_on", 1),
    ],
)
def test_vector_search_nullable_sortby_scroll(mocker, client, sortby, expected_scrolls):
    """An ordered scroll is topped up with the points it cannot order"""
    mock_qdrant = _scroll_page_mock(mocker, dated=1, undated=1)

    view = QdrantView()
    results = asyncio.run(
        view.async_vector_search(
            "", {"sortby": sortby}, order_by=sortby, limit=20, offset=0
        )
    )

    assert len(mock_qdrant.scroll.mock_calls) == expected_scrolls
    if expected_scrolls == 1:
        assert [hit["readable_id"] for hit in results["hits"]] == ["dated-0"]
        return

    assert [hit["readable_id"] for hit in results["hits"]] == ["dated-0", "undated-0"]
    call_kwargs = mock_qdrant.scroll.mock_calls[1].kwargs
    # only the rest of the requested window is left to fill
    assert call_kwargs["limit"] == 19
    assert call_kwargs["order_by"] == models.OrderBy(
        key="created_on", direction=models.Direction.DESC
    )
    assert (
        models.IsEmptyCondition(is_empty=models.PayloadField(key="next_start_date"))
        in call_kwargs["scroll_filter"].must
    )


@pytest.mark.parametrize(
    ("params", "expected_order_by"),
    [
        # an empty search leads with the featured resources
        ({"q": ""}, "featured_rank"),
        ({}, "featured_rank"),
        # filters alone are still an empty search
        ({"q": "", "resource_type": ["course"]}, "featured_rank"),
        # an explicit sort wins
        ({"q": "", "sortby": "-views"}, "-views"),
        # a query ranks by relevance
        ({"q": "robotics"}, None),
        ({"q": "robotics", "sortby": "-created_on"}, "-created_on"),
    ],
)
def test_vector_search_empty_query_orders_by_featured_rank(
    mocker, client, params, expected_order_by
):
    """Only a search with no query string and no sortby defaults to featured"""
    mock_search = mocker.patch.object(
        QdrantView,
        "async_vector_search",
        new=mocker.AsyncMock(return_value={"hits": [], "total": {"value": 0}}),
    )

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"), data=params
    )

    assert mock_search.await_args.kwargs["order_by"] == expected_order_by


@pytest.mark.parametrize("sortby", ["featured_rank", "-featured_rank"])
def test_vector_search_featured_rank_is_not_a_sortby(mocker, client, sortby):
    """
    featured_rank is left out of the response payload, so a query sorted on it
    would read None for every hit. It is only the empty-search default.
    """
    mock_search = mocker.patch.object(
        QdrantView, "async_vector_search", new=mocker.AsyncMock()
    )

    response = client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={"q": "robotics", "sortby": sortby},
    )

    assert response.status_code == 400
    mock_search.assert_not_awaited()


def test_vector_search_featured_rank_scroll(mocker, client):
    """
    The featured scroll is ascending by rank, then topped up with every resource
    that is not featured, most popular first
    """
    mock_qdrant = _scroll_page_mock(mocker, dated=2, undated=2)

    view = QdrantView()
    results = asyncio.run(
        view.async_vector_search("", {}, order_by="featured_rank", limit=10, offset=0)
    )

    assert [hit["readable_id"] for hit in results["hits"]] == [
        "dated-0",
        "dated-1",
        "undated-0",
        "undated-1",
    ]
    featured_kwargs, tail_kwargs = (
        call.kwargs for call in mock_qdrant.scroll.mock_calls
    )
    assert featured_kwargs["order_by"] == models.OrderBy(
        key="featured_rank", direction=models.Direction.ASC
    )
    assert tail_kwargs["order_by"] == models.OrderBy(
        key="views", direction=models.Direction.DESC
    )
    assert (
        models.IsEmptyCondition(is_empty=models.PayloadField(key="featured_rank"))
        in tail_kwargs["scroll_filter"].must
    )


@pytest.mark.parametrize(
    ("offset", "limit", "expected"),
    [
        # wholly inside the ordered points
        (0, 2, ["dated-0", "dated-1"]),
        # straddling the join, so the slice has to count the appended tail
        (2, 2, ["dated-2", "undated-0"]),
        # wholly inside the tail
        (4, 2, ["undated-1", "undated-2"]),
    ],
)
def test_vector_search_nullable_sortby_scroll_pages(
    mocker, client, offset, limit, expected
):
    """The topped-up scroll is sliced as one ordered set, tail included"""
    mock_qdrant = _scroll_page_mock(mocker, dated=3, undated=3)

    view = QdrantView()
    results = asyncio.run(
        view.async_vector_search(
            "",
            {"sortby": "next_start_date"},
            order_by="next_start_date",
            limit=limit,
            offset=offset,
        )
    )

    assert [hit["readable_id"] for hit in results["hits"]] == expected
    # payloads are fetched for the page only, not the whole scrolled window
    mock_qdrant.retrieve.assert_awaited_once()
    assert len(mock_qdrant.retrieve.await_args.kwargs["ids"]) == len(expected)


def test_vector_search_sortby_pagination(mocker, client):
    """Test that sortby with offset uses client-side slicing instead of Qdrant offset.

    Qdrant's query_points does not support offset with OrderByQuery, so
    we must fetch offset+limit results and slice on the client side.
    """

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()

    # Create 80 mock points to simulate a large result set
    mock_points = []
    for i in range(80):
        mock_point = mocker.MagicMock()
        mock_point.payload = {"readable_id": f"resource-{i}"}
        mock_points.append(mock_point)

    mock_result = mocker.MagicMock()
    mock_result.points = mock_points
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=100))
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )

    params = {
        "sortby": "-created_on",
        "limit": 20,
        "offset": 60,
    }

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"), data=params
    )

    call_kwargs = mock_qdrant.scroll.mock_calls[0].kwargs

    # Should request offset+limit results, not just limit
    assert call_kwargs["limit"] == 80  # 60 + 20

    # Should NOT pass offset to Qdrant when using OrderByQuery
    assert "offset" not in call_kwargs


def test_vector_search_with_score_cutoff_enforces_max_limit(mocker, client, settings):
    """A query with a score cutoff should enforce VECTOR_SEARCH_PAGE_MAX_LIMIT."""

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()

    settings.VECTOR_SEARCH_PAGE_MAX_LIMIT = 5

    mock_result = mocker.MagicMock()
    mock_result.points = []
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    # count is no longer called in this branch
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )

    params = {
        "q": "test",
        "hybrid_search": True,
        "limit": 10,
        "offset": 20,
        "score_cutoff": 0.6,
    }

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"), data=params
    )

    call_kwargs = mock_qdrant.query_points.mock_calls[0].kwargs
    assert call_kwargs["limit"] == 5
    assert call_kwargs["offset"] == 0
    assert call_kwargs["score_threshold"] == 0.6


def test_vector_search_sortby_scroll_pagination(mocker, client):
    """Test that sortby with offset on scroll (no query) uses client-side slicing.

    Qdrant disables scroll pagination (next_page_offset) when order_by
    is used.  We must fetch offset+limit in one call and slice.
    """

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()

    # Create 80 mock points to simulate a large result set
    mock_points = []
    for i in range(80):
        mock_point = mocker.MagicMock()
        mock_point.payload = {"readable_id": f"resource-{i}"}
        mock_points.append(mock_point)

    # scroll returns (points, next_page_offset=None) when order_by is used
    mock_qdrant.scroll = mocker.AsyncMock(return_value=(mock_points, None))
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=100))
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )

    params = {
        "q": "",
        "sortby": "-created_on",
        "limit": 20,
        "offset": 60,
    }

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"), data=params
    )

    call_kwargs = mock_qdrant.scroll.mock_calls[0].kwargs

    # Should request offset+limit in a single call
    assert call_kwargs["limit"] == 80  # 60 + 20

    # Should NOT pass a page offset (no cursor-based pagination with order_by)
    assert "offset" not in call_kwargs or call_kwargs.get("offset") is None

    # query_points should not be called (no query string)
    assert mock_qdrant.query_points.call_count == 0


def test_async_vector_resource_counts_aggregation_buckets():
    """
    _async_vector_resource_counts should compute correct aggregation
    buckets from hydrated hits that contain multi-valued fields
    (topics, delivery) and scalar fields (free).
    """
    view = QdrantView()

    # Simulate hydrated hits (dicts keyed by payload field paths)
    hits = [
        {
            "readable_id": "course-1",
            "topics": [{"name": "Mathematics"}, {"name": "Physics"}],
            "delivery": [{"code": "online"}, {"code": "in_person"}],
            "free": True,
        },
        {
            "readable_id": "course-2",
            "topics": [{"name": "Mathematics"}, {"name": "Social Science"}],
            "delivery": [{"code": "online"}],
            "free": False,
        },
        {
            "readable_id": "course-3",
            "topics": [{"name": "Physics"}],
            "delivery": [{"code": "in_person"}],
            "free": True,
        },
    ]

    params = {"aggregations": ["topic", "delivery", "free"]}

    result = asyncio.run(
        view._async_vector_resource_counts(hits, params)  # noqa: SLF001
    )

    assert result["total"]["value"] == 3

    # Build lookup dicts for easier assertions
    topic_buckets = {b["key"]: b["doc_count"] for b in result["aggregations"]["topic"]}
    delivery_buckets = {
        b["key"]: b["doc_count"] for b in result["aggregations"]["delivery"]
    }
    free_buckets = {b["key"]: b["doc_count"] for b in result["aggregations"]["free"]}

    # topic: Mathematics appears in 2 hits, Physics in 2, Social Science in 1
    assert topic_buckets == {
        "Mathematics": 2,
        "Physics": 2,
        "Social Science": 1,
    }

    # delivery: online in 2 hits, in_person in 2
    assert delivery_buckets == {"online": 2, "in_person": 2}

    # free: True (→ "true") in 2 hits, False (→ "false") in 1
    assert free_buckets == {"true": 2, "false": 1}


@pytest.mark.django_db(transaction=True)
def test_vector_search_no_score_cutoff_omits_score_threshold(
    mocker, client, django_user_model
):
    """Test that if score_cutoff is not explicitly passed, score_threshold is omitted from qdrant query"""
    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()

    mock_result = mocker.MagicMock()
    mock_result.points = []
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=42))
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )
    user = django_user_model.objects.create()
    group, _ = Group.objects.get_or_create(name=GROUP_CONTENT_FILE_CONTENT_VIEWERS)
    group.user_set.add(user)
    client.force_login(user)

    params = {
        "q": "test",
        "limit": 10,
        "offset": 20,
    }

    client.get(reverse("vector_search:v0:vector_content_files_search"), data=params)

    call_kwargs = mock_qdrant.query_points.mock_calls[0].kwargs
    assert "score_threshold" not in call_kwargs


def test_vector_search_sortby_with_score_cutoff_manually_sorted(mocker, client):
    """
    Test that when a request is made with q, hybrid_search=True, and sortby,
    and it hits the score cutoff branch, results are manually sorted by the sortby param.
    """
    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()

    mock_result = mocker.MagicMock()
    mock_point_1 = mocker.MagicMock(score=0.6)
    mock_point_1.payload = {"readable_id": "course-1", "views": 100}
    mock_point_2 = mocker.MagicMock(score=0.55)
    mock_point_2.payload = {"readable_id": "course-2", "views": 50}
    mock_point_3 = mocker.MagicMock(score=0.5)
    mock_point_3.payload = {"readable_id": "course-3", "views": 200}

    mock_result.points = [mock_point_1, mock_point_2, mock_point_3]
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.retrieve = mocker.AsyncMock(
        side_effect=_retrieve_from(mock_result.points)
    )
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )

    # Test descending sort: sortby=-views
    params = {
        "hybrid_search": "true",
        "q": "test",
        "sortby": "-views",
    }

    response = client.get(
        reverse("vector_search:v0:vector_learning_resources_search"), data=params
    )

    assert response.status_code == 200
    results = response.json()["results"]
    assert [r["views"] for r in results] == [200, 100, 50]

    # Test ascending sort: sortby=views
    params["sortby"] = "views"

    response = client.get(
        reverse("vector_search:v0:vector_learning_resources_search"), data=params
    )

    assert response.status_code == 200
    results = response.json()["results"]
    assert [r["views"] for r in results] == [50, 100, 200]


@pytest.mark.parametrize("hybrid_search", [True, False])
def test_vector_search_with_score_cutoff_enforces_min_score(
    mocker, client, settings, hybrid_search
):
    """A query with a score cutoff should clamp score_threshold to the configured minimum score and enforce the page max limit."""

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()

    settings.VECTOR_SEARCH_PAGE_MAX_LIMIT = 5

    mock_result = mocker.MagicMock()
    mock_result.points = []
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    # count is no longer called in this branch
    mocker.patch(
        "vector_search.views.async_qdrant_client",
        return_value=mock_qdrant,
    )

    params = {
        "q": "test",
        "hybrid_search": hybrid_search,
        "limit": 10,
        "offset": 20,
    }

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"), data=params
    )

    call_kwargs = mock_qdrant.query_points.mock_calls[0].kwargs
    assert call_kwargs["limit"] == 5
    assert call_kwargs["offset"] == 0
    if hybrid_search:
        assert call_kwargs["score_threshold"] == settings.HYBRID_VECTOR_SEARCH_MIN_SCORE
    else:
        # Dense search rescores a prefetch with the score formula, so the cutoff
        # sits on the prefetch and keeps applying to the raw similarity score.
        assert "score_threshold" not in call_kwargs
        assert (
            call_kwargs["prefetch"].score_threshold
            == settings.DENSE_VECTOR_SEARCH_MIN_SCORE
        )


def _penalty(formula_query):
    """Pull the trailing penalty term out of a resource score formula."""
    return formula_query.formula.sum[-1]


def _penalty_weight(expression):
    """Return the weight a penalty term multiplies by."""
    return expression.neg.mult[0]


def _penalty_decay(expression):
    """
    Return the decay inside a penalty's age ramp. Located by type, so
    assertions ignore what else the product carries.
    """
    [ramp] = [
        factor
        for factor in expression.neg.mult
        if isinstance(factor, models.SumExpression)
    ]
    return ramp.sum[1].neg


def _formula_queries(call_kwargs, hybrid_search):
    """Return the score formulas a query_points call rescores with, by arm."""
    if hybrid_search:
        # One rescored prefetch per vector arm, fused afterwards
        assert isinstance(call_kwargs["query"], models.FusionQuery)
        arms = {}
        for prefetch in call_kwargs["prefetch"]:
            [vector_prefetch] = prefetch.prefetch
            arm = (
                "dense"
                if vector_prefetch.using == dense_encoder().model_short_name()
                else "sparse"
            )
            arms[arm] = prefetch.query
        assert sorted(arms) == ["dense", "sparse"]
        return arms
    assert call_kwargs["prefetch"].using == dense_encoder().model_short_name()
    return {"dense": call_kwargs["query"]}


@pytest.mark.parametrize("hybrid_search", [True, False])
def test_vector_search_applies_completeness_penalty(
    mocker, client, settings, hybrid_search
):
    """Both modes apply the completeness penalty, on the dense arm only."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_result = mocker.MagicMock()
    mock_result.points = []
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={"q": "test", "hybrid_search": hybrid_search},
    )

    call_kwargs = mock_qdrant.query_points.mock_calls[0].kwargs
    expected_penalty = _penalty(score_formula_query(RESOURCES_COLLECTION_NAME))
    formula_queries = _formula_queries(call_kwargs, hybrid_search)

    dense_formula_query = formula_queries["dense"]
    assert isinstance(dense_formula_query, models.FormulaQuery)
    assert dense_formula_query.defaults == {COMPLETENESS_PAYLOAD_KEY: 1.0}
    assert _penalty(dense_formula_query) == expected_penalty


@pytest.mark.parametrize("hybrid_search", [True, False])
def test_vector_search_applies_staleness_penalty(
    mocker, client, settings, hybrid_search
):
    """Both modes apply the staleness penalty, on the dense arm only."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_result = mocker.MagicMock()
    mock_result.points = []
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={"q": "test", "hybrid_search": hybrid_search},
    )

    formula_queries = _formula_queries(
        mock_qdrant.query_points.mock_calls[0].kwargs, hybrid_search
    )

    dense_formula_query = formula_queries["dense"]
    assert isinstance(dense_formula_query, models.FormulaQuery)
    # resources with no age date -- those with an upcoming run -- are scored
    # as if published at query time, so they take no penalty
    assert list(dense_formula_query.defaults) == [RESOURCE_AGE_DATE_PAYLOAD_KEY]
    staleness = _penalty(dense_formula_query)
    assert _penalty_weight(staleness) == settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT
    decay = _penalty_decay(staleness).lin_decay
    assert decay.x.datetime_key == RESOURCE_AGE_DATE_PAYLOAD_KEY
    # half the horizon at the default midpoint -- see
    # staleness_penalty_expression, which cannot use a midpoint of 0
    assert decay.scale == (
        settings.VECTOR_SEARCH_STALENESS_HORIZON_YEARS * SECONDS_PER_YEAR / 2
    )
    assert decay.midpoint == 0.5


def test_hybrid_vector_search_penalizes_only_the_dense_arm(mocker, client, settings):
    """
    The penalties' weights are set against the dense arm's bounded scores, so
    they are left off the BM25-scored sparse arm. The boosts go on both.
    """
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_result = mocker.MagicMock()
    mock_result.points = []
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={"q": "test", "hybrid_search": True},
    )

    formula_queries = _formula_queries(
        mock_qdrant.query_points.mock_calls[0].kwargs, hybrid_search=True
    )
    boosts = custom_score_formula(RESOURCES_COLLECTION_NAME)
    assert boosts

    sparse_formula_query = formula_queries["sparse"]
    assert sparse_formula_query.formula.sum == ["$score", *boosts]
    # no payload defaults either, since only the penalties need them
    assert not sparse_formula_query.defaults

    dense_formula_query = formula_queries["dense"]
    dense_terms = dense_formula_query.formula.sum
    assert dense_terms[: 1 + len(boosts)] == ["$score", *boosts]
    penalties = dense_terms[1 + len(boosts) :]
    assert len(penalties) == 2
    assert all(isinstance(penalty, models.NegExpression) for penalty in penalties)


def _scored(*scores):
    """Score-ordered stand-ins for Qdrant ScoredPoints."""
    return [models.ScoredPoint(id=i, version=0, score=s) for i, s in enumerate(scores)]


def test_retrieve_payloads_keeps_rank_order_and_drops_missing_points(mocker):
    """Records are matched to points by id, not by position."""
    points = _scored(1.0, 0.9, 0.5, 0.2)
    client = mocker.AsyncMock()
    client.retrieve.return_value = [
        SimpleNamespace(id=point_id, payload={"readable_id": f"r{point_id}"})
        for point_id in (3, 1, 0)
    ]

    hits = asyncio.run(_retrieve_payloads(client, "resources", points, ["readable_id"]))

    assert [hit.payload for hit in hits] == [
        {"readable_id": "r0"},
        {"readable_id": "r1"},
        {"readable_id": "r3"},
    ]
    assert client.retrieve.await_args.kwargs == {
        "collection_name": "resources",
        "ids": [0, 1, 2, 3],
        "with_payload": ["readable_id"],
        "with_vectors": False,
    }


@pytest.fixture
def _no_min_candidates(settings):
    """Turn off the minimum-candidates exemption, to test the ratio alone."""
    settings.VECTOR_SEARCH_MIN_CANDIDATES = 0


@pytest.mark.usefixtures("_no_min_candidates")
def test_relative_score_floor_trims_to_the_best_hit(settings):
    """Hits far below the query's best hit are dropped."""
    settings.DENSE_VECTOR_SEARCH_MIN_SCORE_RATIO = 0.8

    kept = _relative_score_floor(
        _scored(0.51, 0.48, 0.43, 0.2), hybrid_search_enabled=False
    )

    # 0.8 * 0.51 = 0.408
    assert [point.score for point in kept] == [0.51, 0.48, 0.43]


@pytest.mark.usefixtures("_no_min_candidates")
@pytest.mark.parametrize("scale", [0.02, 1, 50])
def test_relative_score_floor_keeps_the_same_count_at_any_scale(settings, scale):
    """
    How many hits survive depends on how fast relevance falls off within the
    query, not where its scores sit -- the ~50x swing an absolute floor gave.
    """
    settings.DENSE_VECTOR_SEARCH_MIN_SCORE_RATIO = 0.8
    shape = [1.0, 0.95, 0.9, 0.85, 0.7, 0.4]

    kept = _relative_score_floor(
        _scored(*[score * scale for score in shape]), hybrid_search_enabled=False
    )

    assert len(kept) == 4


@pytest.mark.usefixtures("_no_min_candidates")
@pytest.mark.parametrize("ratio", [0.1, 0.8, 0.99, 1.0])
def test_relative_score_floor_never_empties_a_result_set(settings, ratio):
    """
    The best hit always clears a floor derived from itself, so a query that
    matched anything cannot come back empty -- the q="dance" direction.
    """
    settings.DENSE_VECTOR_SEARCH_MIN_SCORE_RATIO = ratio

    kept = _relative_score_floor(_scored(0.28, 0.27, 0.05), hybrid_search_enabled=False)

    assert kept
    assert kept[0].score == 0.28


def test_relative_score_floor_keeps_a_minimum_of_candidates(settings):
    """A query with one standout hit still returns a usable page."""
    settings.DENSE_VECTOR_SEARCH_MIN_SCORE_RATIO = 0.8
    settings.VECTOR_SEARCH_MIN_CANDIDATES = 3

    kept = _relative_score_floor(
        _scored(0.9, 0.3, 0.29, 0.28), hybrid_search_enabled=False
    )

    assert [point.score for point in kept] == [0.9, 0.3, 0.29]


@pytest.mark.usefixtures("_no_min_candidates")
def test_relative_score_floor_uses_the_ratio_for_the_search_mode(settings):
    """Fused scores are on their own scale and get their own ratio."""
    settings.DENSE_VECTOR_SEARCH_MIN_SCORE_RATIO = 0.8
    settings.HYBRID_VECTOR_SEARCH_MIN_SCORE_RATIO = 0.1
    points = _scored(1.0, 0.5, 0.2, 0.05)

    assert len(_relative_score_floor(points, hybrid_search_enabled=False)) == 1
    assert len(_relative_score_floor(points, hybrid_search_enabled=True)) == 3


@pytest.mark.usefixtures("_no_min_candidates")
def test_relative_score_floor_ratio_override(settings):
    """A request can replace the configured ratio, so it can be swept."""
    settings.DENSE_VECTOR_SEARCH_MIN_SCORE_RATIO = 0.8
    points = _scored(1.0, 0.5, 0.2, 0.05)

    assert len(_relative_score_floor(points, hybrid_search_enabled=False)) == 1
    kept = _relative_score_floor(
        points, hybrid_search_enabled=False, ratio_override=0.1
    )
    assert [point.score for point in kept] == [1.0, 0.5, 0.2]
    # 0 disables the cutoff rather than falling back to the setting
    assert (
        _relative_score_floor(points, hybrid_search_enabled=False, ratio_override=0)
        == points
    )


@pytest.mark.usefixtures("_no_min_candidates")
def test_vector_search_score_cutoff_ratio_parameter(mocker, client, settings):
    """The relative cutoff is overridable per request, like the weights are."""
    settings.DENSE_VECTOR_SEARCH_MIN_SCORE_RATIO = 0.8

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_result = mocker.MagicMock()
    mock_result.points = _scored(1.0, 0.5, 0.2, 0.05)
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.count = mocker.AsyncMock(return_value=mocker.MagicMock(count=4))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)
    floor = mocker.patch(
        "vector_search.views._relative_score_floor",
        side_effect=lambda points, *_args, **_kwargs: points,
    )

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={"q": "test", "hybrid_search": False, "score_cutoff_ratio": 0.1},
    )

    assert floor.mock_calls[0].kwargs["ratio_override"] == 0.1


def test_relative_score_floor_leaves_negative_scores_alone(settings):
    """A fraction of a negative best score is above it, trimming the best hit."""
    settings.DENSE_VECTOR_SEARCH_MIN_SCORE_RATIO = 0.8
    points = _scored(-0.01, -0.02, -0.5)

    assert _relative_score_floor(points, hybrid_search_enabled=False) == points


def test_relative_score_floor_disabled_by_a_zero_ratio(settings):
    """A ratio of 0 leaves the result set as retrieved."""
    settings.DENSE_VECTOR_SEARCH_MIN_SCORE_RATIO = 0
    points = _scored(0.9, 0.1, 0.01)

    assert _relative_score_floor(points, hybrid_search_enabled=False) == points


@pytest.mark.usefixtures("_no_min_candidates")
def test_async_vector_search_relative_score_floor_scoping(mocker, settings):
    """
    Verify relative_score_floor applies to unpaginated resource search
    (with score_cutoff) but does not apply to paginated searches (score_cutoff=None).
    """
    settings.DENSE_VECTOR_SEARCH_MIN_SCORE_RATIO = 0.8

    mock_qdrant = mocker.patch(
        "vector_search.views.async_qdrant_client", return_value=mocker.AsyncMock()
    )()
    points = _scored(1.0, 0.9, 0.5, 0.2)
    mock_result = mocker.MagicMock()
    mock_result.points = points
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.retrieve = mocker.AsyncMock(side_effect=_retrieve_from(points))
    mock_qdrant.count = mocker.AsyncMock(
        return_value=mocker.MagicMock(count=len(points))
    )

    mocker.patch(
        "vector_search.views._resource_payload_hits", side_effect=lambda pts: pts
    )
    mocker.patch(
        "vector_search.views._content_file_vector_hits", side_effect=lambda pts: pts
    )

    view = QdrantView()

    res_resource = asyncio.run(
        view.async_vector_search(
            "query", params={}, score_cutoff=0.0, hybrid_search=False
        )
    )
    assert [p.score for p in res_resource["hits"]] == [1.0, 0.9]
    # only the hits that pass the floor have their payloads fetched
    mock_qdrant.retrieve.assert_awaited_once()
    assert mock_qdrant.retrieve.await_args.kwargs["ids"] == [0, 1]

    res_paginated = asyncio.run(
        view.async_vector_search(
            "query",
            params={},
            offset=0,
            limit=10,
            score_cutoff=None,
            hybrid_search=False,
        )
    )
    assert [p.score for p in res_paginated["hits"]] == [1.0, 0.9, 0.5, 0.2]


@pytest.mark.parametrize("hybrid_search", [True, False])
def test_vector_search_score_tuning_parameters(mocker, client, settings, hybrid_search):
    """The score formula weights are overridable per request."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_result = mocker.MagicMock()
    mock_result.points = []
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={
            "q": "test",
            "hybrid_search": hybrid_search,
            "program_boost": 0.4,
            "staleness_penalty": 0.2,
            "staleness_horizon_years": 5,
            "completeness_penalty": 0.1,
        },
    )

    formula_queries = _formula_queries(
        mock_qdrant.query_points.mock_calls[0].kwargs, hybrid_search
    )

    boost, completeness, staleness = formula_queries["dense"].formula.sum[1:]
    assert boost.mult[0] == 0.4
    assert _penalty_weight(completeness) == 0.1
    assert _penalty_weight(staleness) == 0.2
    decay = _penalty_decay(staleness).lin_decay
    # half the horizon at the default midpoint -- see
    # staleness_penalty_expression
    assert decay.scale == 5 * SECONDS_PER_YEAR / 2

    if hybrid_search:
        # the boost applies to both arms; neither penalty does
        [sparse_boost] = formula_queries["sparse"].formula.sum[1:]
        assert sparse_boost.mult[0] == 0.4


@pytest.mark.parametrize("hybrid_search", [True, False])
def test_vector_search_score_tuning_parameters_disable_scoring(
    mocker, client, settings, hybrid_search
):
    """Zeroing every weight leaves the raw similarity scores alone."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_result = mocker.MagicMock()
    mock_result.points = []
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={
            "q": "test",
            "hybrid_search": hybrid_search,
            "program_boost": 0,
            "staleness_penalty": 0,
            "completeness_penalty": 0,
        },
    )

    call_kwargs = mock_qdrant.query_points.mock_calls[0].kwargs
    if hybrid_search:
        # The zeroed program boost is still a term, but contributes nothing
        for prefetch in call_kwargs["prefetch"]:
            assert prefetch.query.formula.sum[1].mult[0] == 0
            assert not prefetch.query.defaults
    else:
        assert call_kwargs["query"].formula.sum[1].mult[0] == 0
        assert not call_kwargs["query"].defaults


@pytest.mark.parametrize(
    "param",
    [
        "program_boost",
        "staleness_penalty",
        "staleness_horizon_years",
        "completeness_penalty",
        "score_cutoff_ratio",
    ],
)
def test_vector_search_score_tuning_parameters_reject_negatives(
    client, mock_qdrant, param
):
    """The weights are magnitudes -- a negative one is a bad request."""
    response = client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={"q": "test", param: -1},
    )

    assert response.status_code == 400
    assert param in response.json()


def test_dense_vector_search_without_formula_queries_vectors_directly(
    mocker, client, settings
):
    """With nothing to rescore, dense search skips the prefetch entirely."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0
    mocker.patch("vector_search.utils.VECTOR_SEARCH_SCORE_BOOST", {})

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_result = mocker.MagicMock()
    mock_result.points = []
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={"q": "test", "hybrid_search": False},
    )

    call_kwargs = mock_qdrant.query_points.mock_calls[0].kwargs
    assert "prefetch" not in call_kwargs
    assert call_kwargs["using"] == dense_encoder().model_short_name()
    assert call_kwargs["score_threshold"] == settings.DENSE_VECTOR_SEARCH_MIN_SCORE


@pytest.mark.django_db(transaction=True)
def test_content_file_search_has_no_resource_penalties(
    mocker, client, settings, content_file_viewer
):
    """Content file payloads carry neither completeness nor an age date."""
    settings.VECTOR_SEARCH_INCOMPLETENESS_PENALTY_WEIGHT = 0.05
    settings.VECTOR_SEARCH_STALENESS_PENALTY_WEIGHT = 0.05

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_result = mocker.MagicMock()
    mock_result.points = []
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=0))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={"q": "test", "hybrid_search": False},
    )

    call_kwargs = mock_qdrant.query_points.mock_calls[0].kwargs
    assert "prefetch" not in call_kwargs
    assert call_kwargs["using"] == dense_encoder().model_short_name()


@pytest.mark.parametrize("query_string", ["", "test"])
@pytest.mark.parametrize("hybrid_search", [True, False])
@pytest.mark.parametrize("min_score", [0.0, 0.1, None])
@pytest.mark.parametrize("sortby", ["-views", "views", None])
def test_build_search_params_sort_with_cutoff_score(
    settings, query_string, hybrid_search, min_score, sortby
):
    """
    Test that _build_search_params returns correct search parameters when sortby and score_cutoff are both provided.
    """
    view = QdrantView()

    search_params = asyncio.run(
        view._build_search_params(  # noqa: SLF001
            query_string=query_string,
            search_collection=None,
            limit=10,
            prefetch_limit=100,
            search_filter=None,
            order_by=sortby,
            encoder_dense=dense_encoder(),
            encoder_sparse=sparse_encoder(),
            hybrid_search=hybrid_search,
            score_cutoff=min_score,
        )
    )
    assert not (
        isinstance(search_params["query"], models.OrderByQuery)
        and "score_cutoff" in search_params
    ), (
        "OrderByQuery query should never be used with a score_cutoff, because Qdrant does not support score_threshold with OrderByQuery.  If both are provided, the view should fall back to a FusionQuery and do manual sorting on the client side."
    )

    if query_string and min_score is not None:
        if sortby and hybrid_search:
            assert isinstance(search_params["query"], models.FusionQuery)

        assert search_params["score_threshold"] == max(
            min_score,
            settings.HYBRID_VECTOR_SEARCH_MIN_SCORE
            if hybrid_search
            else settings.DENSE_VECTOR_SEARCH_MIN_SCORE,
        )

    if sortby and min_score is None:
        assert isinstance(search_params["query"], models.OrderByQuery)
        if sortby.startswith("-"):
            assert search_params["query"].order_by.direction == models.Direction.DESC
        else:
            assert search_params["query"].order_by.direction == models.Direction.ASC


def test_prefetch_limit_at_least_offset_plus_limit(mocker, settings):
    """Ensure prefetch_limit is at least offset + limit even when prefetch_max_limit is smaller."""
    settings.VECTOR_HYBRID_SEARCH_PREFETCH_MAX_LIMIT = 500

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_result = mocker.MagicMock()
    mock_result.points = []
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    view = QdrantView()
    view_spy = mocker.spy(view, "_build_search_params")

    asyncio.run(
        view._async_vector_hits(  # noqa: SLF001
            query_string="test",
            params={},
            limit=10,
            offset=600,
            hybrid_search=True,
        )
    )

    assert view_spy.call_count == 1
    # offset + limit = 610, which exceeds max cap 500, so prefetch_limit must be clamped to 610
    # positional arg index 4 of bound _build_search_params is prefetch_limit (0: query, 1: collection, 2: filter, 3: limit, 4: prefetch_limit)
    prefetch_limit_arg = view_spy.call_args.args[4]
    assert prefetch_limit_arg == 610


@pytest.mark.django_db(transaction=True)
def test_content_file_search_restricts_resource_query_to_best_run(
    mocker, client, django_user_model
):
    """resource_readable_id with no run filter is pinned to the best run."""
    course = LearningResourceFactory.create(is_course=True, test_mode=False)
    course.runs.all().delete()
    # end_date=None is load-bearing: prevents both runs from looking currently-enrollable,
    # which would cause best_run to pick earliest start_date (OLD_RUN) instead of latest.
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

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.query_points_groups = mocker.AsyncMock()
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    admin = django_user_model.objects.create_superuser(
        "admin", "admin@example.com", "pass"
    )
    client.force_login(admin)

    client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={"q": "topics", "resource_readable_id": [course.readable_id]},
    )

    must = mock_qdrant.query_points.mock_calls[0].kwargs["query_filter"].must
    # Allowed runs are the best run PLUS the resource readable_id itself (which
    # matches the run-less course-metadata point).
    run_conditions = [c for c in must if getattr(c, "key", None) == "run_readable_id"]
    assert len(run_conditions) == 1
    assert set(run_conditions[0].match.any) == {best.run_id, course.readable_id}
    # resource_readable_id is replaced by the run filter, not AND-ed with it
    # (a single-field filter keeps Qdrant's approximate count accurate).
    assert not any(getattr(c, "key", None) == "resource_readable_id" for c in must)


@pytest.mark.django_db(transaction=True)
def test_content_file_search_test_mode_not_restricted(
    mocker, client, django_user_model
):
    """A test_mode course allows all its published runs."""
    course = LearningResourceFactory.create(is_course=True, test_mode=True)
    course.runs.all().delete()
    run_a = LearningResourceRunFactory.create(
        learning_resource=course, run_id="RUN_A", published=True
    )
    run_b = LearningResourceRunFactory.create(
        learning_resource=course, run_id="RUN_B", published=True
    )

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.query_points_groups = mocker.AsyncMock()
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    admin = django_user_model.objects.create_superuser(
        "admin", "admin@example.com", "pass"
    )
    client.force_login(admin)

    client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={"q": "topics", "resource_readable_id": [course.readable_id]},
    )

    must = mock_qdrant.query_points.mock_calls[0].kwargs["query_filter"].must
    run_conditions = [c for c in must if getattr(c, "key", None) == "run_readable_id"]
    assert len(run_conditions) == 1
    # All published runs plus the resource readable_id (for the metadata point).
    assert set(run_conditions[0].match.any) == {
        run_a.run_id,
        run_b.run_id,
        course.readable_id,
    }


@pytest.mark.django_db
def test_content_file_search_explicit_run_not_overridden(
    mocker, client, django_user_model
):
    """An explicit run_readable_id filter is left untouched."""
    course = LearningResourceFactory.create(is_course=True, test_mode=False)
    course.runs.all().delete()
    LearningResourceRunFactory.create(
        learning_resource=course, run_id="BEST_RUN", published=True
    )

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.query_points_groups = mocker.AsyncMock()
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    admin = django_user_model.objects.create_superuser(
        "admin", "admin@example.com", "pass"
    )
    client.force_login(admin)

    client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={
            "q": "topics",
            "resource_readable_id": [course.readable_id],
            "run_readable_id": ["EXPLICIT_RUN"],
        },
    )

    must = mock_qdrant.query_points.mock_calls[0].kwargs["query_filter"].must
    assert (
        models.FieldCondition(
            key="run_readable_id", match=models.MatchAny(any=["EXPLICIT_RUN"])
        )
        in must
    )
    assert not any(
        getattr(c, "key", None) == "run_readable_id" and c.match.any == ["BEST_RUN"]
        for c in must
    )


@pytest.mark.django_db(transaction=True)
def test_content_file_search_no_best_run_metadata_only(
    mocker, client, django_user_model
):
    """A resource with no published run resolves to the resource metadata point only.

    best_run_ids_for_resources returns [], so the allowed run set is just the
    resource readable_id (which matches the course-metadata point). No real run's
    content files leak in.
    """
    course = LearningResourceFactory.create(is_course=True, test_mode=False)
    course.runs.all().delete()
    # Only an unpublished run, so best_run is None and best_run_ids_for_resources -> [].
    LearningResourceRunFactory.create(
        learning_resource=course,
        run_id="UNPUB_RUN",
        published=False,
        start_date=timezone.now() - timedelta(days=10),
        enrollment_start=None,
        enrollment_end=None,
        end_date=None,
    )

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.query_points = mocker.AsyncMock()
    mock_qdrant.query_points_groups = mocker.AsyncMock()
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=10))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    admin = django_user_model.objects.create_superuser(
        "admin", "admin@example.com", "pass"
    )
    client.force_login(admin)

    client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={"q": "topics", "resource_readable_id": [course.readable_id]},
    )

    must = mock_qdrant.query_points.mock_calls[0].kwargs["query_filter"].must
    run_conditions = [c for c in must if getattr(c, "key", None) == "run_readable_id"]
    assert len(run_conditions) == 1
    assert set(run_conditions[0].match.any) == {course.readable_id}


@pytest.mark.django_db(transaction=True)
def test_content_file_vector_search_logs_missing_edx_module_id(
    mocker, client, mock_qdrant, content_file_viewer
):
    """Vector search for an edx_module_id with no ContentFile logs not_in_db."""
    mock_log = mocker.patch("vector_search.utils.log_missing_content_file")
    absent_id = "block-v1:MITx+6.00x+2T2020+type@problem+block@absent"

    client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={"q": "test", "edx_module_id": [absent_id]},
    )

    mock_log.assert_any_call(
        absent_id, reason="not_in_db", source="vector_content_files_search"
    )


@pytest.mark.django_db(transaction=True)
def test_content_file_vector_search_probe_failure_does_not_break_search(
    mocker, client, mock_qdrant, content_file_viewer
):
    """A failing observability probe must not propagate and return a 500."""
    mocker.patch(
        "vector_search.views.check_missing_content_file_ids",
        new=mocker.AsyncMock(side_effect=Exception("qdrant down")),
    )

    response = client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={
            "q": "test",
            "edx_module_id": ["block-v1:MITx+6.00x+2T2020+type@problem+block@absent"],
        },
    )

    assert response.status_code == 200


@pytest.mark.django_db(transaction=True)
def test_content_file_vector_search_skips_probe_when_results_present(
    mocker, client, mock_qdrant, content_file_viewer
):
    """Probe is skipped when the search returns at least one hit."""
    # A single point with the minimum payload needed by _content_file_vector_hits.
    mock_point = mocker.MagicMock(score=0.6)
    mock_point.payload = {
        "run_readable_id": "run-present",
        "key": "present.pdf",
        "edx_module_id": "block-v1:MITx+6.00x+2T2020+type@problem+block@present",
    }
    non_empty_result = mocker.MagicMock()
    non_empty_result.points = [mock_point]
    mock_qdrant.query_points = mocker.AsyncMock(return_value=non_empty_result)
    mock_qdrant.retrieve = mocker.AsyncMock(
        side_effect=_retrieve_from([mock_point], CONTENT_FILES_COLLECTION_NAME)
    )
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=1))

    mock_probe = mocker.patch(
        "vector_search.views.check_missing_content_file_ids",
        new=mocker.AsyncMock(),
    )

    response = client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={
            "q": "test",
            "edx_module_id": ["block-v1:MITx+6.00x+2T2020+type@problem+block@present"],
        },
    )

    assert response.status_code == 200
    mock_probe.assert_not_awaited()


@pytest.mark.django_db(transaction=True)
def test_content_file_vector_search_all_invalid_ids_returns_empty(
    mocker, client, mock_qdrant, content_file_viewer
):
    """If every requested edx_module_id is invalid, return empty results
    without querying Qdrant or probing for missing content.
    """
    mock_probe = mocker.patch(
        "vector_search.views.check_missing_content_file_ids",
        new=mocker.AsyncMock(),
    )

    response = client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={
            "q": "test",
            "edx_module_id": [
                "block-v1:X+type@discussion+block@y",
                "block_xpro",
            ],
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["results"] == []
    assert data["count"] == 0
    mock_qdrant.query_points.assert_not_called()
    mock_probe.assert_not_awaited()


@pytest.mark.django_db(transaction=True)
def test_content_file_vector_search_partial_invalid_ids_searches_survivors(
    mocker, client, mock_qdrant, content_file_viewer
):
    """Invalid ids are dropped from the Qdrant filter; valid ones searched."""
    valid_id = "block-v1:MITx+6.00x+2T2020+type@problem+block@abc"

    response = client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={
            "q": "test",
            "edx_module_id": [valid_id, "block-v1:X+type@discussion+block@y"],
        },
    )

    assert response.status_code == 200
    must = mock_qdrant.query_points.mock_calls[0].kwargs["query_filter"].must
    id_conditions = [c for c in must if getattr(c, "key", None) == "edx_module_id"]
    assert len(id_conditions) == 1
    assert list(id_conditions[0].match.any) == [valid_id]


@pytest.mark.django_db(transaction=True)
def test_vector_search_count_is_exact(client, mock_qdrant):
    """The result total must be an exact count.

    Qdrant's approximate count overestimates filtered collections, which made
    the paginator advertise pages that returned no results.
    """
    response = client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={
            "topic": "Art, Design & Architecture",
            "resource_type_group": "learning_material",
        },
    )

    assert response.status_code == 200

    mock_qdrant.count.assert_awaited()
    assert mock_qdrant.count.await_args.kwargs["exact"] is True


@pytest.mark.django_db(transaction=True)
def test_content_file_vector_search_count_is_approximate(
    client, mock_qdrant, content_file_viewer
):
    """Content-file totals must stay approximate.

    Exact counting scales with matched points, and this collection holds
    millions of chunks, so an exact count here would cost most of a second.
    Nothing paginates content files, so the imprecision is invisible.
    """
    response = client.get(
        reverse("vector_search:v0:vector_content_files_search"),
        data={"q": "test"},
    )

    assert response.status_code == 200

    mock_qdrant.count.assert_awaited()
    assert mock_qdrant.count.await_args.kwargs["exact"] is False


@pytest.mark.parametrize("from_payload", [True, False])
def test_vector_search_payload_selector(mocker, client, settings, from_payload):
    """
    Resource searches query without payloads, then retrieve the trimmed full
    payload of the hits when payload hits are enabled, and only the two
    hydration lookup fields when they are not.
    """
    settings.VECTOR_SEARCH_RESOURCES_FROM_PAYLOAD = from_payload
    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    result = mocker.MagicMock()
    result.points = [mocker.MagicMock(score=0.6)]
    mock_qdrant.query_points = mocker.AsyncMock(return_value=result)
    mock_qdrant.retrieve = mocker.AsyncMock(return_value=[])
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=0))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={"q": "test"},
    )

    assert mock_qdrant.query_points.mock_calls[0].kwargs["with_payload"] is False
    with_payload = mock_qdrant.retrieve.mock_calls[0].kwargs["with_payload"]
    if from_payload:
        assert with_payload == models.PayloadSelectorExclude(
            exclude=RESOURCES_PAYLOAD_EXCLUDE
        )
    else:
        assert with_payload == RESOURCES_RETRIEVE_PAYLOAD


@pytest.mark.parametrize("from_payload", [True, False])
def test_vector_search_scroll_payload_selector(mocker, client, settings, from_payload):
    """
    The scroll path (no query string) scrolls without payloads, then retrieves
    the page's payloads with the same selector as the query path.
    """
    settings.VECTOR_SEARCH_RESOURCES_FROM_PAYLOAD = from_payload
    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([mocker.MagicMock()], None))
    mock_qdrant.retrieve = mocker.AsyncMock(return_value=[])
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=0))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={"q": ""},
    )

    assert mock_qdrant.scroll.mock_calls[0].kwargs["with_payload"] is False
    with_payload = mock_qdrant.retrieve.mock_calls[0].kwargs["with_payload"]
    if from_payload:
        assert with_payload == models.PayloadSelectorExclude(
            exclude=RESOURCES_PAYLOAD_EXCLUDE
        )
    else:
        assert with_payload == RESOURCES_RETRIEVE_PAYLOAD


@pytest.mark.django_db(transaction=True)
def test_content_file_vector_search_scroll_retrieves_full_payload(
    mocker, client, content_file_viewer
):
    """Content file search retrieves the whole payload of its scrolled page"""
    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([mocker.MagicMock()], None))
    mock_qdrant.retrieve = mocker.AsyncMock(return_value=[])
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=0))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)

    client.get(reverse("vector_search:v0:vector_content_files_search"), data={"q": ""})

    assert mock_qdrant.scroll.mock_calls[0].kwargs["with_payload"] is False
    assert mock_qdrant.retrieve.mock_calls[0].kwargs["collection_name"] == (
        CONTENT_FILES_COLLECTION_NAME
    )
    assert (
        mock_qdrant.retrieve.mock_calls[0].kwargs["with_payload"]
        == CONTENT_FILES_RETRIEVE_PAYLOAD
    )


@pytest.mark.django_db(transaction=True)
def test_vector_search_returns_payload_is_not_hydrated(mocker, client):
    """
    With payload hits enabled the response is built from the Qdrant payload
    rather than re-fetched from the database.
    """
    resource = LearningResourceFactory.create(is_course=True)
    payload = next(iter(serialize_bulk_learning_resources([resource.id])))

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_result = mocker.MagicMock()
    point = mocker.MagicMock(score=0.6)
    point.payload = payload
    mock_result.points = [point]
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.retrieve = mocker.AsyncMock(side_effect=_retrieve_from([point]))
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=1))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)
    hydrate = mocker.patch("vector_search.views._resource_vector_hits")

    response = client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={"q": "test"},
    )

    assert response.status_code == 200
    results = response.json()["results"]
    assert [result["readable_id"] for result in results] == [resource.readable_id]
    assert results[0]["title"] == resource.title
    hydrate.assert_not_called()


@pytest.mark.django_db(transaction=True)
def test_vector_search_kill_switch_hydrates_from_database(mocker, client, settings):
    """Turning the setting off restores database hydration"""
    settings.VECTOR_SEARCH_RESOURCES_FROM_PAYLOAD = False
    resource = LearningResourceFactory.create(is_course=True)

    mock_qdrant = mocker.patch(
        "qdrant_client.AsyncQdrantClient", return_value=mocker.AsyncMock()
    )()
    mock_result = mocker.MagicMock()
    point = mocker.MagicMock(score=0.6)
    point.payload = {
        "readable_id": resource.readable_id,
        "platform": {"code": resource.platform.code},
    }
    mock_result.points = [point]
    mock_qdrant.query_points = mocker.AsyncMock(return_value=mock_result)
    mock_qdrant.retrieve = mocker.AsyncMock(side_effect=_retrieve_from([point]))
    mock_qdrant.scroll = mocker.AsyncMock(return_value=([], None))
    mock_qdrant.count = mocker.AsyncMock(return_value=CountResult(count=1))
    mocker.patch("vector_search.views.async_qdrant_client", return_value=mock_qdrant)
    payload_hits = mocker.patch("vector_search.views._resource_payload_hits")

    response = client.get(
        reverse("vector_search:v0:vector_learning_resources_search"),
        data={"q": "test"},
    )

    assert response.status_code == 200
    assert [result["id"] for result in response.json()["results"]] == [resource.id]
    payload_hits.assert_not_called()
