"""Views for learning_resources"""

import logging
from hmac import compare_digest

import rapidjson
from django.conf import settings
from django.db import transaction
from django.db.models import Count, F, Prefetch, Q, QuerySet
from django.http import Http404, HttpResponse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
    extend_schema_view,
    inline_serializer,
)
from grpc._channel import _InactiveRpcError
from rest_framework import mixins, serializers, views, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.filters import OrderingFilter
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework_nested.viewsets import NestedViewSetMixin

from authentication.decorators import blocked_ip_exempt
from channels.api import FEATURED_RESOURCES_CACHE_PREFIX, featured_page_urls
from channels.constants import ChannelType
from channels.models import Channel
from learning_resources import permissions
from learning_resources.api import (
    FEATURED_LIST_PAGE_PATHS,
    FEATURED_LISTS_CACHE_PREFIX,
)
from learning_resources.constants import (
    CONTENT_FILE_LARGE_FIELDS,
    CREDENTIAL_METADATA_RESOURCE_TYPES,
    GROUP_CONTENT_FILE_CONTENT_VIEWERS,
    PROGRAM_RELATIONSHIPS_CONTEXT_KEY,
    LearningResourceRelationTypes,
    LearningResourceType,
    PlatformType,
    PrivacyLevel,
)
from learning_resources.credentials_store import stored_credential_metadata
from learning_resources.etl.constants import ETLSource
from learning_resources.etl.podcast import generate_aggregate_podcast_rss
from learning_resources.exceptions import WebhookException
from learning_resources.filters import (
    ContentFileFilter,
    CourseProfileFilter,
    FeaturedListFilter,
    LearningResourceFilter,
    TopicFilter,
    UnitFilter,
)
from learning_resources.models import (
    ContentFile,
    CredentialMetadata,
    FeaturedList,
    LearningResource,
    LearningResourceContentTag,
    LearningResourceDepartment,
    LearningResourceOfferor,
    LearningResourcePlatform,
    LearningResourceRelationship,
    LearningResourceRun,
    LearningResourceSchool,
    LearningResourceTopic,
    ProfileClaim,
    RunProfile,
    TutorProblemFile,
    Unit,
    UnitContentFile,
    UserList,
    UserListRelationship,
)
from learning_resources.permissions import (
    HasLearningPathPermissions,
    HasUserListItemPermissions,
    HasUserListPermissions,
    is_learning_path_editor,
)
from learning_resources.serializers import (
    COURSE_PROFILE_STATUSES,
    ContentFileSerializer,
    CourseProfileSerializer,
    CourseResourceSerializer,
    CredentialMetadataRequestSerializer,
    CredentialMetadataSerializer,
    FeaturedListSerializer,
    LearningPathRelationshipCreateSerializer,
    LearningPathRelationshipSerializer,
    LearningPathResourceSerializer,
    LearningResourceContentTagSerializer,
    LearningResourceDepartmentSerializer,
    LearningResourceDisplayInfoResponseSerializer,
    LearningResourceOfferorDetailSerializer,
    LearningResourcePlatformSerializer,
    LearningResourceRelationshipSerializer,
    LearningResourceSchoolSerializer,
    LearningResourceSerializer,
    LearningResourceSummarySerializer,
    LearningResourceTopicSerializer,
    MicroLearningPathRelationshipSerializer,
    MicroUserListRelationshipSerializer,
    PodcastEpisodeResourceSerializer,
    PodcastEpisodeTranscriptSerializer,
    PodcastResourceSerializer,
    ProgramResourceSerializer,
    SetLearningPathsRequestSerializer,
    SetUserListsRequestSerializer,
    UnitDetailSerializer,
    UnitSerializer,
    UserListRelationshipSerializer,
    UserListSerializer,
    VideoPlaylistResourceSerializer,
    VideoResourceSerializer,
    program_relationships_by_parent,
)
from learning_resources.tasks import get_ocw_courses
from learning_resources.utils import (
    resource_unpublished_actions,
)
from learning_resources_search.api import get_similar_resources
from learning_resources_search.serializers import (
    serialize_learning_resource_for_update,
)
from main.constants import VALID_HTTP_METHODS
from main.filters import MultipleOptionsFilterBackend
from main.pagination import LargePagination
from main.permissions import (
    AnonymousAccessReadonlyPermission,
    IsStaffPermission,
    is_admin_user,
)
from main.utils import (
    cache_page_for_all_users,
    cache_page_for_anonymous_users,
    chunks,
    clear_views_caches_and_purge_pages,
    db_sync_to_async,
)
from main.views import AsyncAPIView
from vector_search.serializers import LearningResourcesSearchFiltersSerializer


def show_content_file_content(user):
    """
    Check if the user is allowed to view content file content
    """
    return (
        user
        and user.is_authenticated
        and (
            user.is_superuser
            or user.is_staff
            or user.groups.filter(name=GROUP_CONTENT_FILE_CONTENT_VIEWERS).first()
            is not None
        )
    )


log = logging.getLogger(__name__)


def _clean_filter_params(params: dict) -> dict:
    return {k: v for k, v in params.items() if v not in (None, [], "")}


@extend_schema_view(
    list=extend_schema(
        summary="List",
        description="Get a paginated list of learning resources.",
    ),
    retrieve=extend_schema(
        summary="Retrieve",
        description="Retrieve a single learning resource.",
    ),
)
class BaseLearningResourceViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Viewset for LearningResources
    """

    permission_classes = (AnonymousAccessReadonlyPermission,)
    filter_backends = [MultipleOptionsFilterBackend]
    filterset_class = LearningResourceFilter
    lookup_field = "id"

    def _get_base_queryset(self, resource_type: str | None = None) -> QuerySet:
        """
        Return learning resources based on query parameters

        Args:
            resource_type (str): Resource type to filter by (default is None)

        Returns:
            QuerySet of LearningResource objects matching the query parameters
        """
        # Valid fields to filter by, just resource_type for now
        lr_query = LearningResource.objects.for_serialization()
        if resource_type:
            lr_query = lr_query.filter(resource_type=resource_type)
        return lr_query.distinct()

    def get_queryset(self) -> QuerySet:
        """
        Generate a QuerySet for fetching valid learning resources

        Returns:
            QuerySet of LearningResource objects
        """
        return self._get_base_queryset().filter(published=True)

    @method_decorator(
        cache_page_for_anonymous_users(
            settings.REDIS_VIEW_CACHE_DURATION,
            cache="redis",
            key_prefix="learning_resources",
        )
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)


class SummaryPagination(LargePagination):
    """
    LargePagination that keeps annotations out of the count query.

    Django keeps annotations in the count of a distinct queryset, so
    canonical_parent_ids would be evaluated once per row counted. Counting
    distinct pks is the same number for a fraction of the work.
    """

    def get_count(self, queryset):
        """Count distinct pks; .values() drops the annotation, .only() would not"""
        return queryset.values(*self.count_fields).distinct().count()


@extend_schema_view(
    list=extend_schema(
        description="Get a paginated list of learning resources.",
    ),
    retrieve=extend_schema(
        description="Retrieve a single learning resource.",
    ),
)
class LearningResourceViewSet(
    BaseLearningResourceViewSet,
):
    """
    Viewset for LearningResources
    """

    resource_type_name_plural = "Learning Resources"
    serializer_class = LearningResourceSerializer

    @property
    def filter_backends(self):
        if self.action in ("similar", "vector_similar"):
            return []
        return super().filter_backends

    @extend_schema(
        summary="Get similar resources",
        parameters=[
            OpenApiParameter(name="id", type=int, location=OpenApiParameter.PATH),
            OpenApiParameter(name="limit", type=int, location=OpenApiParameter.QUERY),
            LearningResourcesSearchFiltersSerializer,
        ],
        responses=LearningResourceSerializer(many=True),
    )
    @action(
        detail=True,
        methods=["GET"],
        name="Fetch similar learning resources for a resource by id",
        pagination_class=None,
    )
    @method_decorator(
        cache_page_for_all_users(
            settings.REDIS_VIEW_CACHE_DURATION, cache="redis", key_prefix="similar"
        )
    )
    def similar(self, request, *_, **kwargs):
        """
        Fetch similar learning resources, optionally narrowed by filters.

        Args:
        id (integer): The id of the learning resource

        Returns:
        QuerySet of similar LearningResource for the resource matching the id parameter
        """
        limit = int(request.GET.get("limit", 12))
        pk = int(kwargs.get("id"))
        filter_serializer = LearningResourcesSearchFiltersSerializer(data=request.GET)
        filter_serializer.is_valid(raise_exception=True)
        filter_params = _clean_filter_params(filter_serializer.validated_data)
        learning_resource = get_object_or_404(
            LearningResource.objects.for_search_serialization(),
            id=pk,
        )
        resource_data = serialize_learning_resource_for_update(learning_resource)
        similar = get_similar_resources(
            resource_data,
            limit,
            2,
            3,
            use_embeddings=False,
            filter_params=filter_params,
        )
        return Response(LearningResourceSerializer(list(similar), many=True).data)

    @extend_schema(
        summary="Get similar resources using vector embeddings",
        parameters=[
            OpenApiParameter(name="id", type=int, location=OpenApiParameter.PATH),
            OpenApiParameter(name="limit", type=int, location=OpenApiParameter.QUERY),
            LearningResourcesSearchFiltersSerializer,
        ],
        responses=LearningResourceSerializer(many=True),
    )
    @action(
        detail=True,
        methods=["GET"],
        name="Fetch similar resources using embeddings for a resource",
        pagination_class=None,
    )
    @method_decorator(
        cache_page_for_all_users(
            settings.REDIS_VIEW_CACHE_DURATION,
            cache="redis",
            key_prefix="vector_similar",
        )
    )
    def vector_similar(self, request, *_, **kwargs):
        """
        Fetch similar learning resources, optionally narrowed by Qdrant filters.

        Args:
        id (integer): The id of the learning resource

        Returns:
        QuerySet of similar LearningResource for the resource matching the id parameter
        """
        limit = int(request.GET.get("limit", 12))
        pk = int(kwargs.get("id"))

        filter_serializer = LearningResourcesSearchFiltersSerializer(data=request.GET)
        filter_serializer.is_valid(raise_exception=True)
        filter_params = _clean_filter_params(filter_serializer.validated_data)

        try:
            learning_resource = LearningResource.objects.for_search_serialization().get(
                id=pk
            )
        except LearningResource.DoesNotExist as dne:
            msg = f"No LearningResource matches the given id {pk}."
            raise Http404(msg) from dne
        resource_data = serialize_learning_resource_for_update(learning_resource)
        try:
            similar = get_similar_resources(
                resource_data,
                limit,
                2,
                3,
                use_embeddings=True,
                filter_params=filter_params,
            )
            return Response(LearningResourceSerializer(list(similar), many=True).data)
        except _InactiveRpcError as ircp:
            msg = f"Similar resources RPC error for resource {pk}: {ircp.details()}"
            log.warning(msg)
            raise Http404(msg) from ircp

    @extend_schema(
        summary="Get learning resources summary",
        description="Get a paginated list of learning resources with summary fields",
        responses=LearningResourceSummarySerializer(many=True),
    )
    @action(
        detail=False,
        methods=["GET"],
        name="Get learning resources summary",
        pagination_class=SummaryPagination,
    )
    def summary(self, request, **kwargs):  # noqa: ARG002
        """
        Get learning resources summary data.

        Returns:
        Paginated list of learning resources with summary fields only.
        Intended to be performant with large page sizes.
        """
        queryset = self.filter_queryset(
            # we don't use `self.get_queryset()` here because there are incomplatible
            # `select_related()` invocations and we don't need related data anyway
            LearningResource.objects.filter(published=True)
            # a deferred field the serializer reads costs a query per row.
            # learn_url needs readable_id and resource_category; platform's PK
            # *is* its code, so platform_id resolves without a join.
            .only(
                "id",
                "last_modified",
                "url",
                "title",
                "resource_type",
                "readable_id",
                "resource_category",
                "platform",
            )
            .with_canonical_parent_ids()
            .distinct()
            # Deterministic order so offset pagination has stable page
            # boundaries.
            .order_by("id")
        )
        page = self.paginate_queryset(queryset)

        serializer = LearningResourceSummarySerializer(page, many=True)
        return self.get_paginated_response(serializer.data)


@extend_schema_view(
    list=extend_schema(
        description="Get a paginated list of courses",
    ),
    retrieve=extend_schema(
        description="Retrieve a single course",
    ),
)
class CourseViewSet(
    BaseLearningResourceViewSet,
):
    """
    Viewset for Courses
    """

    lookup_url_kwarg = "id"
    resource_type_name_plural = "Courses"
    serializer_class = CourseResourceSerializer

    def get_queryset(self) -> QuerySet:
        """
        Generate a QuerySet for fetching valid Course objects

        Returns:
            QuerySet of LearningResource objects that are Courses
        """
        return self._get_base_queryset(
            resource_type=LearningResourceType.course.name
        ).filter(published=True)


@extend_schema_view(
    list=extend_schema(
        description="Get a paginated list of programs",
    ),
    retrieve=extend_schema(
        description="Retrieve a single program",
    ),
)
class ProgramViewSet(
    BaseLearningResourceViewSet,
):
    """
    Viewset for Programs
    """

    resource_type_name_plural = "Programs"

    serializer_class = ProgramResourceSerializer

    def get_queryset(self):
        """
        Generate a QuerySet for fetching valid Programs

        Returns:
            QuerySet of LearningResource objects that are Programs
        """
        return self._get_base_queryset(
            resource_type=LearningResourceType.program.name
        ).filter(published=True)


@extend_schema_view(
    list=extend_schema(
        description="Get a paginated list of podcasts",
    ),
    retrieve=extend_schema(
        description="Retrieve a single podcast",
    ),
)
class PodcastViewSet(BaseLearningResourceViewSet):
    """
    Viewset for Podcasts
    """

    serializer_class = PodcastResourceSerializer

    def get_queryset(self):
        """
        Generate a QuerySet for fetching valid Programs

        Returns:
            QuerySet of LearningResource objects that are Programs
        """
        return self._get_base_queryset(
            resource_type=LearningResourceType.podcast.name
        ).filter(published=True)


@extend_schema_view(
    list=extend_schema(
        description="Get a paginated list of podcast episodes",
    ),
    retrieve=extend_schema(
        description="Retrieve a single podcast episode",
    ),
)
class PodcastEpisodeViewSet(BaseLearningResourceViewSet):
    """
    Viewset for Podcast Episodes
    """

    serializer_class = PodcastEpisodeResourceSerializer

    def get_queryset(self):
        """
        Generate a QuerySet for fetching valid Programs

        Returns:
            QuerySet of LearningResource objects that are Programs
        """
        return self._get_base_queryset(
            resource_type=LearningResourceType.podcast_episode.name
        ).filter(published=True)

    @extend_schema(
        summary="Get a podcast episode transcript",
        parameters=[
            OpenApiParameter(name="id", type=int, location=OpenApiParameter.PATH),
        ],
        responses=PodcastEpisodeTranscriptSerializer(),
    )
    @action(
        detail=True,
        methods=["GET"],
        name="Fetch the transcript for a podcast episode by id",
        pagination_class=None,
    )
    @method_decorator(
        cache_page_for_all_users(
            settings.REDIS_VIEW_CACHE_DURATION,
            cache="redis",
            key_prefix="podcast_transcript",
        )
    )
    def transcript(self, request, *_, **kwargs):  # noqa: ARG002
        """
        Fetch one episode's transcript.

        Served separately from the episode payload because the text runs tens
        of kilobytes; `podcast_episode.has_transcript` says whether there is
        anything here to fetch.

        Args:
        id (integer): The id of the podcast episode

        Returns:
        The episode id and its transcript text
        """
        # self.get_object() rather than int(kwargs["id"]): DRF's
        # get_object_or_404 turns a ValueError from a non-numeric id into a 404,
        # where int() would raise and 500.
        resource = self.get_object()
        return Response(
            PodcastEpisodeTranscriptSerializer(instance=resource.podcast_episode).data
        )


def _clear_featured_caches_on_commit(path_resource_ids):
    """
    Clear the featured caches after commit if any of the given paths is a
    channel's featured list or fills a FeaturedList slot; best-effort, never
    raises.

    Every channel type is considered, not only units: a topic channel serves
    its own featured row from its own cached endpoint, and leaving its list
    out here would hold an editor's change for the length of the cache.

    Runs synchronously in the request (not via Celery) so the purge is done
    by the time the editor's save returns, regardless of worker backlog.
    """
    channels = list(Channel.objects.filter(featured_list_id__in=path_resource_ids))
    in_slot = FeaturedList.objects.filter(
        learning_path_id__in=path_resource_ids
    ).exists()
    if not channels and not in_slot:
        return
    # An unpublished channel has no page to purge, but an unpublished unit's
    # featured list still feeds the aggregated featured row, so it still
    # triggers the clear.
    channel_urls = [channel.channel_url for channel in channels if channel.channel_url]
    # One clear for both, so a page both show (the homepage) is purged once.
    key_prefixes, page_urls = [], []
    if channels:
        key_prefixes.append(FEATURED_RESOURCES_CACHE_PREFIX)
        page_urls.extend(featured_page_urls(channel_urls))
    if in_slot:
        key_prefixes.append(FEATURED_LISTS_CACHE_PREFIX)
        page_urls.extend(FEATURED_LIST_PAGE_PATHS)

    def _clear():
        try:
            clear_views_caches_and_purge_pages(key_prefixes, page_urls)
        except Exception:
            log.exception("Failed to clear featured caches for %s", page_urls)

    transaction.on_commit(_clear)


@extend_schema_view(
    list=extend_schema(
        summary="List", description="Get a paginated list of learning paths"
    ),
    retrieve=extend_schema(
        summary="Retrieve", description="Retrive a single learning path"
    ),
    create=extend_schema(summary="Create", description="Create a learning path"),
    destroy=extend_schema(summary="Destroy", description="Remove a learning path"),
    partial_update=extend_schema(
        summary="Update",
        description="Update individual fields of a learning path",
    ),
)
class LearningPathViewSet(BaseLearningResourceViewSet, viewsets.ModelViewSet):
    """
    Viewset for LearningPaths
    """

    serializer_class = LearningPathResourceSerializer
    permission_classes = (permissions.HasLearningPathPermissions,)
    http_method_names = VALID_HTTP_METHODS
    lookup_url_kwarg = "id"

    def get_queryset(self):
        """
        Generate a QuerySet for fetching valid Programs

        Returns:
            QuerySet of LearningResource objects that are Programs
        """
        queryset = self._get_base_queryset(
            resource_type=LearningResourceType.learning_path.name,
        )
        if not (is_learning_path_editor(self.request) or is_admin_user(self.request)):
            queryset = queryset.filter(published=True)
        return queryset

    def create(self, request, *_args, **_kwargs):
        """Create a learning path and serialize from a prefetched queryset instance."""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)

        learning_path = get_object_or_404(
            self.get_queryset(), pk=serializer.instance.pk
        )
        response_serializer = self.get_serializer(learning_path)
        headers = self.get_success_headers(response_serializer.data)
        return Response(response_serializer.data, status=201, headers=headers)

    def update(self, request, *_args, **kwargs):
        """Update a learning path and serialize from a prefetched queryset instance."""
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)

        serializer.instance = get_object_or_404(
            self.get_queryset(), pk=serializer.instance.pk
        )
        return Response(serializer.data)

    def perform_update(self, serializer):
        super().perform_update(serializer)
        _clear_featured_caches_on_commit([serializer.instance.id])

    def perform_destroy(self, instance):
        # A path in a featured list slot is protected (on_delete=PROTECT):
        # say which slots, rather than fail the delete with a 500.
        slugs = list(
            FeaturedList.objects.filter(learning_path=instance).values_list(
                "slug", flat=True
            )
        )
        if slugs:
            msg = (
                "This learning path is featured on the site"
                f" ({', '.join(slugs)}). Replace it there before deleting it."
            )
            raise ValidationError(msg)
        # Resolve channel URLs before the delete (Channel.featured_list is
        # on_delete=SET_NULL); the atomic block defers the on_commit clear
        # until after the delete commits.
        with transaction.atomic():
            _clear_featured_caches_on_commit([instance.id])
            super().perform_destroy(instance)


@extend_schema_view(
    list=extend_schema(
        summary="List", description="Get a list of all learning path items"
    ),
)
class LearningPathMembershipViewSet(viewsets.ReadOnlyModelViewSet):
    """Viewset for listing all learning path relationships"""

    serializer_class = MicroLearningPathRelationshipSerializer
    permission_classes = (permissions.HasLearningPathMembershipPermissions,)
    pagination_class = None
    http_method_names = ["get"]

    def get_queryset(self):
        """
        Generate a QuerySet for fetching all LearningResourceRelationships
        with a parent of resource type "learning_path"

        Returns:
            QuerySet of LearningResourceRelationships objects with learning path parents
        """
        return LearningResourceRelationship.objects.filter(
            child__published=True,
            parent__resource_type=LearningResourceType.learning_path.name,
        ).order_by("child", "parent")


@extend_schema_view(
    list=extend_schema(
        summary="Nested Learning Resource List",
        description="Get a list of related learning resources for a learning resource.",
    ),
    retrieve=extend_schema(
        summary="Nested Learning Resource Retrieve",
        description="Get a singe related learning resource for a learning resource.",
    ),
)
@extend_schema(
    parameters=[
        OpenApiParameter(
            name="learning_resource_id",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.PATH,
            description="id of the parent learning resource",
        )
    ]
)
class ResourceListItemsViewSet(NestedViewSetMixin, viewsets.ReadOnlyModelViewSet):
    """
    Viewset for nested learning resources.

    """

    parent_lookup_kwargs = {"learning_resource_id": "parent_id"}
    permission_classes = (AnonymousAccessReadonlyPermission,)
    serializer_class = LearningResourceRelationshipSerializer
    queryset = LearningResourceRelationship.objects.prefetch_related(
        Prefetch(
            "child",
            queryset=LearningResource.objects.for_serialization().filter(
                published=True
            ),
        )
    ).filter(child__published=True)
    filter_backends = [OrderingFilter]
    ordering = ["position", "-child__last_modified"]


@extend_schema(
    parameters=[
        OpenApiParameter(
            name="id",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.PATH,
            description="id of the learning resource",
        ),
    ],
)
class LearningResourceListRelationshipViewSet(viewsets.GenericViewSet):
    """
    Viewset for managing relationships between Learning Resources
    and User Lists / Learning Paths
    """

    permission_classes = (AnonymousAccessReadonlyPermission,)
    pagination_class = None
    filter_backends = [MultipleOptionsFilterBackend]
    queryset = LearningResourceRelationship.objects.select_related("parent", "child")
    http_method_names = ["patch"]

    def get_serializer_class(self):
        if self.action == "userlists":
            return UserListRelationshipSerializer
        elif self.action == "learning_paths":
            return LearningResourceRelationshipSerializer
        return super().get_serializer_class()

    @extend_schema(
        summary="Set User List Relationships",
        description="Set User List Relationships on a given Learning Resource.",
        parameters=[
            OpenApiParameter(
                name="userlist_id",
                type=OpenApiTypes.INT,
                many=True,
                location=OpenApiParameter.QUERY,
                description="id of the parent user list",
            ),
        ],
        responses={200: UserListRelationshipSerializer(many=True)},
    )
    @action(detail=True, methods=["patch"], name="Set User List Relationships")
    def userlists(self, request, *args, **kwargs):  # noqa: ARG002
        """
        Set User List relationships for a given Learning Resource
        """
        req_data = SetUserListsRequestSerializer().to_internal_value(
            {
                "userlist_ids": request.query_params.getlist("userlist_id"),
                "learning_resource_id": kwargs.get("pk"),
            }
        )
        learning_resource_id = req_data["learning_resource_id"]
        userlist_ids = req_data["userlist_ids"]
        if (
            UserList.objects.filter(pk__in=userlist_ids)
            .exclude(author=request.user)
            .exists()
        ):
            msg = "User does not have permission to add to the selected user list(s)"
            raise PermissionError(msg)
        current_relationships = UserListRelationship.objects.filter(
            parent__author=request.user, child_id=learning_resource_id
        )

        # Remove the resource from lists it WAS in before but is not in now
        current_relationships.exclude(parent_id__in=userlist_ids).delete()
        current_parent_lists = current_relationships.values_list("parent_id", flat=True)

        for userlist_id in userlist_ids:
            last_index = -1
            # re-number the positions for surviving items
            for index, relationship in enumerate(
                UserListRelationship.objects.filter(
                    parent__author=request.user, parent__id=userlist_id
                ).order_by("position")
            ):
                relationship.position = index
                relationship.save()
                last_index = index
            # Add new items as necessary
            if userlist_id not in list(current_parent_lists):
                UserListRelationship.objects.create(
                    parent_id=userlist_id,
                    child_id=learning_resource_id,
                    position=last_index + 1,
                )
        updated_relationships = UserListRelationship.objects.for_serialization().filter(
            parent__author=request.user, child_id=learning_resource_id
        )
        SerializerClass = self.get_serializer_class()
        serializer = SerializerClass(updated_relationships, many=True)
        return Response(serializer.data)

    @extend_schema(
        summary="Set Learning Path Relationships",
        description="Set Learning Path Relationships on a given Learning Resource.",
        parameters=[
            OpenApiParameter(
                name="learning_path_id",
                type=OpenApiTypes.INT,
                many=True,
                location=OpenApiParameter.QUERY,
                description="id of the parent learning path",
            ),
        ],
        responses={200: LearningResourceRelationshipSerializer(many=True)},
    )
    @action(
        detail=True,
        methods=["patch"],
        permission_classes=[HasLearningPathPermissions],
        name="Set Learning Path Relationships",
    )
    def learning_paths(self, request, *args, **kwargs):  # noqa: ARG002
        """
        Set Learning Path relationships for a given Learning Resource
        """
        req_data = SetLearningPathsRequestSerializer().to_internal_value(
            {
                "learning_path_ids": request.query_params.getlist("learning_path_id"),
                "learning_resource_id": kwargs.get("pk"),
            }
        )
        learning_resource_id = req_data["learning_resource_id"]
        learning_path_ids = req_data["learning_path_ids"]
        current_relationships = LearningResourceRelationship.objects.filter(
            child_id=learning_resource_id,
            relation_type=LearningResourceRelationTypes.LEARNING_PATH_ITEMS.value,
            parent__resource_type=LearningResourceType.learning_path.name,
        )
        previous_parent_ids = list(
            current_relationships.values_list("parent_id", flat=True)
        )
        # Remove the resource from lists it WAS in before but is not in now
        current_relationships.exclude(parent_id__in=learning_path_ids).delete()
        current_parent_lists = current_relationships.values_list("parent_id", flat=True)

        for learning_path_id_str in learning_path_ids:
            learning_path_id = int(learning_path_id_str)
            last_index = 0
            # re-number the positions for surviving items
            for index, relationship in enumerate(
                LearningResourceRelationship.objects.filter(
                    parent__id=learning_path_id,
                    relation_type=LearningResourceRelationTypes.LEARNING_PATH_ITEMS.value,
                ).order_by("position")
            ):
                relationship.position = index
                relationship.save()
                last_index = index

            # Add new items as necessary
            if learning_path_id not in list(current_parent_lists):
                LearningResourceRelationship.objects.create(
                    parent_id=learning_path_id,
                    child_id=learning_resource_id,
                    relation_type=LearningResourceRelationTypes.LEARNING_PATH_ITEMS.value,
                    position=last_index + 1,
                )
        _clear_featured_caches_on_commit({*previous_parent_ids, *learning_path_ids})
        current_relationships = LearningResourceRelationship.objects.prefetch_related(
            Prefetch(
                "child",
                queryset=LearningResource.objects.for_serialization().filter(
                    published=True
                ),
            )
        ).filter(
            child_id=learning_resource_id,
            child__published=True,
            relation_type=LearningResourceRelationTypes.LEARNING_PATH_ITEMS.value,
            parent__resource_type=LearningResourceType.learning_path.name,
        )
        SerializerClass = self.get_serializer_class()
        serializer = SerializerClass(current_relationships, many=True)
        return Response(serializer.data)

    @method_decorator(
        cache_page_for_anonymous_users(
            settings.REDIS_VIEW_CACHE_DURATION,
            cache="redis",
            key_prefix="learning_resource_relationships",
        )
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)


@extend_schema_view(
    create=extend_schema(
        summary="Learning Path Resource Relationship Add",
        responses={201: LearningPathRelationshipSerializer},
    ),
    destroy=extend_schema(summary="Learning Path Resource Relationship Remove"),
    partial_update=extend_schema(summary="Learning Path Resource Relationship Update"),
)
@extend_schema(
    parameters=[
        OpenApiParameter(
            name="learning_resource_id",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.PATH,
            description="The learning resource id of the learning path",
        )
    ]
)
class LearningPathItemsViewSet(ResourceListItemsViewSet, viewsets.ModelViewSet):
    """
    Viewset for LearningPath related resources
    """

    serializer_class = LearningPathRelationshipSerializer
    permission_classes = (permissions.HasLearningPathItemPermissions,)
    http_method_names = VALID_HTTP_METHODS

    @method_decorator(
        cache_page_for_anonymous_users(
            settings.REDIS_VIEW_CACHE_DURATION,
            cache="redis",
            key_prefix="learning_path_items",
        )
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_serializer_class(self):
        if self.action in {"create", "update", "partial_update"}:
            return LearningPathRelationshipCreateSerializer
        return super().get_serializer_class()

    def create(self, request, *args, **kwargs):  # noqa: ARG002
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(parent_id=self.kwargs.get("learning_resource_id"))
        _clear_featured_caches_on_commit([self.kwargs.get("learning_resource_id")])

        relationship = LearningResourceRelationship.objects.prefetch_related(
            Prefetch("child", queryset=LearningResource.objects.for_serialization())
        ).get(pk=serializer.instance.pk)

        response_serializer = LearningPathRelationshipSerializer(
            relationship, context=self.get_serializer_context()
        )
        headers = self.get_success_headers(response_serializer.data)
        return Response(response_serializer.data, status=201, headers=headers)

    def update(self, request, *args, **kwargs):
        response = super().update(request, *args, **kwargs)
        _clear_featured_caches_on_commit([self.kwargs.get("learning_resource_id")])
        return response

    def perform_destroy(self, instance):
        """Delete the relationship and update the positions of the remaining items"""
        with transaction.atomic():
            LearningResourceRelationship.objects.filter(
                parent=instance.parent,
                relation_type=instance.relation_type,
                position__gt=instance.position,
            ).update(position=F("position") - 1)
            instance.delete()
            _clear_featured_caches_on_commit([instance.parent_id])


@extend_schema_view(
    list=extend_schema(summary="List"),
    retrieve=extend_schema(summary="Retrieve"),
)
class TopicViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Topics covered by learning resources
    """

    queryset = LearningResourceTopic.objects.for_serialization().order_by("name")
    serializer_class = LearningResourceTopicSerializer
    pagination_class = LargePagination
    permission_classes = (AnonymousAccessReadonlyPermission,)
    filter_backends = [DjangoFilterBackend]
    filterset_class = TopicFilter

    def filter_queryset(self, queryset):
        queryset = queryset.exclude(channel_url__isnull=True)
        return super().filter_queryset(queryset)

    @method_decorator(
        cache_page_for_all_users(
            settings.REDIS_VIEW_CACHE_DURATION, cache="redis", key_prefix="topics"
        )
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)


@extend_schema_view(
    list=extend_schema(
        summary="List",
        description=(
            "Get the featured lists, each with the ids of its published"
            " resources in order. A slot with no list is left out."
        ),
    ),
    retrieve=extend_schema(
        summary="Retrieve",
        description="Get one featured list by slug; 404 if its slot has no list",
    ),
)
class FeaturedListViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Featured lists: named places on pages that show a list of resources.
    The same for every user, so cached for all; edits to a slot or its list
    clear the cache (see clear_featured_list_caches).
    """

    # Empty slots are left out, so the list omits them and retrieve 404s.
    queryset = (
        FeaturedList.objects.filter(learning_path__isnull=False)
        .select_related("learning_path")
        .prefetch_related(
            Prefetch(
                "learning_path__children",
                queryset=LearningResourceRelationship.objects.filter(
                    relation_type=LearningResourceRelationTypes.LEARNING_PATH_ITEMS.value,
                    child__published=True,
                ).order_by("position"),
                to_attr="featured_items",
            )
        )
    )
    serializer_class = FeaturedListSerializer
    pagination_class = LargePagination
    permission_classes = (AnonymousAccessReadonlyPermission,)
    filter_backends = [MultipleOptionsFilterBackend]
    filterset_class = FeaturedListFilter
    lookup_field = "slug"

    @method_decorator(
        cache_page_for_all_users(
            settings.REDIS_VIEW_CACHE_DURATION,
            cache="redis",
            key_prefix=FEATURED_LISTS_CACHE_PREFIX,
        )
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @method_decorator(
        cache_page_for_all_users(
            settings.REDIS_VIEW_CACHE_DURATION,
            cache="redis",
            key_prefix=FEATURED_LISTS_CACHE_PREFIX,
        )
    )
    def retrieve(self, request, *args, **kwargs):
        return super().retrieve(request, *args, **kwargs)


@extend_schema_view(
    list=extend_schema(summary="List"),
    retrieve=extend_schema(summary="Retrieve"),
)
@extend_schema(
    parameters=[
        OpenApiParameter(
            name="learning_resource_id",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.PATH,
            description="id of the parent learning resource",
        )
    ]
)
class ContentFileViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Viewset for ContentFiles
    """

    serializer_class = ContentFileSerializer
    permission_classes = (AnonymousAccessReadonlyPermission,)
    queryset = ContentFile.objects.for_serialization().order_by("-created_on")
    filter_backends = [MultipleOptionsFilterBackend]
    filterset_class = ContentFileFilter
    private_fields = ["content"]

    def get_queryset(self):
        """Return visible content files, ready for serialization"""
        return super().get_queryset().visible()

    def get_serializer(self, *args, **kwargs):
        """
        Dynamically modify the serializer to hide the `content` field
        for anonymous users.
        """
        serializer = ContentFileSerializer(*args, **kwargs)

        if not show_content_file_content(self.request.user):
            for field in self.private_fields:
                if hasattr(serializer, "child"):
                    serializer.child.fields.pop(field, None)
                else:
                    serializer.fields.pop(field, None)

        return serializer


@extend_schema_view(
    list=extend_schema(summary="List"),
    retrieve=extend_schema(summary="Retrieve"),
)
class UnitViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Units, for admins only, unpublished runs and hidden content files
    included. A unit's detail lists its content files in unit order.
    """

    permission_classes = (IsStaffPermission,)
    filter_backends = [MultipleOptionsFilterBackend]
    filterset_class = UnitFilter

    def get_serializer_class(self):
        if self.action == "retrieve":
            return UnitDetailSerializer
        return UnitSerializer

    def get_queryset(self):
        """All units, in run order"""
        queryset = (
            Unit.objects.select_related("run__learning_resource")
            .with_content_file_count()
            .order_by("run_id", "position", "id")
        )
        if self.action == "retrieve":
            content_files = ContentFile.objects.prefetch_related("content_tags").defer(
                *CONTENT_FILE_LARGE_FIELDS
            )
            queryset = queryset.prefetch_related(
                Prefetch(
                    "unitcontentfile_set",
                    queryset=UnitContentFile.objects.order_by(
                        "position", "content_file_id"
                    ).prefetch_related(
                        Prefetch("content_file", queryset=content_files)
                    ),
                )
            )
        return queryset


@extend_schema_view(
    list=extend_schema(
        summary="List",
        description="Get the profiles of learning resources, filtered by"
        " readable id and platform. Only profiles that are ready, or stale"
        " because a rebuild failed, are listed.",
    ),
)
class CourseProfileViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """
    Course profiles: what a course's best run teaches and assumes, for the
    syllabus bot. Limited to staff and content file viewers, as content file
    search is, since the profile quotes and summarizes content files.
    """

    serializer_class = CourseProfileSerializer
    permission_classes = (permissions.IsAdminOrContentFileContentViewer,)
    filter_backends = [MultipleOptionsFilterBackend]
    filterset_class = CourseProfileFilter

    def get_queryset(self):
        """Ready and stale profiles, newest first, with their claims in order"""
        return (
            RunProfile.objects.filter(status__in=COURSE_PROFILE_STATUSES)
            .select_related("run__learning_resource")
            .prefetch_related(
                Prefetch(
                    "claims",
                    queryset=ProfileClaim.objects.select_related("unit").order_by("id"),
                    to_attr="ordered_claims",
                )
            )
            .order_by("-updated_on", "-id")
        )


@extend_schema_view(
    list=extend_schema(
        summary="Learning Resource Content File List",
    ),
    retrieve=extend_schema(
        summary="Learning Resource Content File Retrieve",
    ),
)
class LearningResourceContentFilesViewSet(NestedViewSetMixin, ContentFileViewSet):
    """
    Show content files for a learning resource
    """

    parent_lookup_kwargs = {"learning_resource_id": "run__learning_resource"}


@extend_schema_view(
    list=extend_schema(summary="List"),
    retrieve=extend_schema(summary="Retrieve"),
    create=extend_schema(summary="Create"),
    destroy=extend_schema(summary="Destroy"),
    partial_update=extend_schema(summary="Update"),
)
class UserListViewSet(viewsets.ModelViewSet):
    """
    Viewset for UserLists
    """

    serializer_class = UserListSerializer
    permission_classes = (HasUserListPermissions,)
    http_method_names = VALID_HTTP_METHODS
    lookup_url_kwarg = "id"

    def get_queryset(self):
        """Return a queryset for this user"""
        return UserList.objects.for_serialization().annotate(
            item_count=Count("children", filter=Q(children__child__published=True))
        )

    def list(self, request, **kwargs):  # noqa: ARG002
        queryset = self.get_queryset().filter(author_id=self.request.user.id)
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    def retrieve(self, request, id=None, **kwargs):  # noqa: A002,ARG002
        queryset = self.get_queryset().filter(
            Q(author_id=self.request.user.id)
            | Q(privacy_level=PrivacyLevel.unlisted.value)
        )
        userlist = get_object_or_404(queryset, pk=id)
        serializer = self.get_serializer(userlist)
        return Response(serializer.data)

    def create(self, request, *_args, **_kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)

        userlist = self.get_queryset().get(pk=serializer.instance.pk)
        response_serializer = self.get_serializer(userlist)
        headers = self.get_success_headers(response_serializer.data)
        return Response(response_serializer.data, status=201, headers=headers)

    def update(self, request, *_args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)

        userlist = self.get_queryset().get(pk=instance.pk)
        return Response(self.get_serializer(userlist).data)

    def perform_destroy(self, instance):
        instance.delete()


@extend_schema_view(
    list=extend_schema(summary="User List Resources List"),
    retrieve=extend_schema(summary="User List Resources Retrieve"),
    create=extend_schema(summary="User List Resource Relationship Add"),
    destroy=extend_schema(summary="User List Resource Relationship Remove"),
    partial_update=extend_schema(summary="User List Resource Relationship Update"),
)
@extend_schema(
    parameters=[
        OpenApiParameter(
            name="userlist_id",
            type=OpenApiTypes.INT,
            location=OpenApiParameter.PATH,
            description="id of the parent user list",
        )
    ]
)
class UserListItemViewSet(NestedViewSetMixin, viewsets.ModelViewSet):
    """
    Viewset for UserListRelationships
    """

    queryset = UserListRelationship.objects.for_serialization().order_by("position")
    serializer_class = UserListRelationshipSerializer
    permission_classes = (HasUserListItemPermissions,)
    http_method_names = VALID_HTTP_METHODS
    parent_lookup_kwargs = {"userlist_id": "parent"}

    def get_queryset(self):
        """Hide unpublished children from read actions only.

        Create/update/destroy still see all relationships so users can manage
        items whose child resource was unpublished after being added.
        """
        queryset = super().get_queryset()
        if self.action in ("list", "retrieve"):
            queryset = queryset.filter(child__published=True)
        return queryset

    def create(self, request, *args, **kwargs):  # noqa: ARG002
        data = request.data.copy()
        data["parent"] = kwargs.get("userlist_id")

        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)

        relationship = self.get_queryset().get(pk=serializer.instance.pk)
        response_serializer = self.get_serializer(relationship)
        headers = self.get_success_headers(response_serializer.data)
        return Response(response_serializer.data, status=201, headers=headers)

    def update(self, request, *args, **kwargs):  # noqa: ARG002
        data = request.data.copy()
        data["parent"] = kwargs.get("userlist_id")

        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)

        relationship = self.get_queryset().get(pk=instance.pk)
        return Response(self.get_serializer(relationship).data)

    def perform_destroy(self, instance):
        instance.delete()
        UserListRelationship.objects.filter(
            parent=instance.parent,
            position__gt=instance.position,
        ).update(position=F("position") - 1)


@cache_page(60 * settings.RSS_FEED_CACHE_MINUTES)
def podcast_rss_feed(request):  # noqa: ARG001
    """
    View to display the combined podcast rss file
    """

    rss = generate_aggregate_podcast_rss()
    return HttpResponse(
        rss.prettify(), content_type="application/rss+xml; charset=utf-8"
    )


@extend_schema_view(
    list=extend_schema(
        summary="List", description="Get a list of all userlist items for a user"
    ),
)
class UserListMembershipViewSet(viewsets.ReadOnlyModelViewSet):
    """Viewset for all user list relationships"""

    serializer_class = MicroUserListRelationshipSerializer
    permission_classes = (IsAuthenticated,)
    pagination_class = None
    http_method_names = ["get"]

    def get_queryset(self):
        """
        Generate a QuerySet for fetching all UserListRelationships for the user

        Returns:
            QuerySet of UserListRelationship objects authored by the user
        """
        return UserListRelationship.objects.filter(
            child__published=True,
            parent__author=self.request.user,
        ).order_by("child", "parent")


def _redact_webhook_key(body: bytes) -> str:
    """
    Return a safe-to-log version of a JSON request body, with any
    webhook_key value redacted.

    Parses the body the same way the view does and redacts based on the
    decoded member name, rather than pattern-matching the raw text -- JSON
    allows a member name to be spelled with \\uXXXX escapes (e.g.
    "webhook\\u005fkey" decodes to "webhook_key"), so a raw-text match on
    the literal key would miss a real key that's merely spelled that way,
    letting the actual secret through unredacted. A body that can't be
    parsed as a JSON object is redacted in full instead of assumed safe.
    """
    try:
        parsed = rapidjson.loads(body.decode())
    except (ValueError, UnicodeDecodeError):
        return "<unparseable body, redacted>"
    if not isinstance(parsed, dict):
        return "<non-object body, redacted>"
    if "webhook_key" in parsed:
        parsed["webhook_key"] = "[redacted]"
    return rapidjson.dumps(parsed)


@method_decorator(blocked_ip_exempt, name="dispatch")
class WebhookOCWView(views.APIView):
    """
    Handle webhooks coming from the OCW Next bucket
    """

    permission_classes = ()
    authentication_classes = ()

    def handle_exception(self, exc):
        """
        Raise any exception with request info instead of returning response
        with error status/message
        """
        safe_body = _redact_webhook_key(self.request.body)
        msg = f"Error ({exc}). BODY: {safe_body}, META: {self.request.META}"
        raise WebhookException(msg) from exc

    @extend_schema(exclude=True)
    def post(self, request):
        """Process webhook request"""
        content = rapidjson.loads(request.body.decode())

        if not compare_digest(content.get("webhook_key", ""), settings.OCW_WEBHOOK_KEY):
            msg = "Incorrect webhook key"
            raise WebhookException(msg)

        version = content.get("version")
        prefix = content.get("prefix")
        prefixes = content.get("prefixes", [prefix] if prefix else None)
        site_uid = content.get("site_uid")
        unpublished = content.get("unpublished", False)
        status = 200

        if version == "live":
            if prefixes is not None:
                # Index the course(s)
                prefixes = (
                    prefixes
                    if isinstance(prefixes, list)
                    else [prefix.strip() for prefix in prefixes.split(",")]
                )
                for url_paths in chunks(
                    prefixes, chunk_size=settings.OCW_ITERATOR_CHUNK_SIZE
                ):
                    get_ocw_courses.delay(
                        url_paths=url_paths,
                        force_overwrite=False,
                    )
                message = f"OCW courses queued for indexing: {prefixes}"
            elif site_uid is not None and unpublished is True:
                # Remove the course from the search index
                run = LearningResourceRun.objects.filter(
                    run_id=site_uid,
                    learning_resource__platform__code=PlatformType.ocw.name,
                ).first()
                if run:
                    resource = run.learning_resource
                    resource.published = False
                    resource.save()
                    resource_unpublished_actions(resource)
                    message = f"OCW course {site_uid} queued for unpublishing"
                else:
                    message = (
                        f"OCW course {site_uid} not found, so nothing to unpublish"
                    )
            else:
                message = (
                    f"Could not determine appropriate action from request: {content}"
                )
                status = 400

        else:
            message = "Not a live version, ignoring"
        return Response(data={"message": message}, status=status)


@extend_schema_view(
    list=extend_schema(summary="List"),
    retrieve=extend_schema(summary="Retrieve", parameters=[]),
)
class ContentTagViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Course Features and Content Feature Types
    """

    queryset = LearningResourceContentTag.objects.all().order_by("id")
    serializer_class = LearningResourceContentTagSerializer
    pagination_class = LargePagination
    permission_classes = (AnonymousAccessReadonlyPermission,)

    @method_decorator(
        cache_page_for_all_users(
            settings.REDIS_VIEW_CACHE_DURATION, cache="redis", key_prefix="content_tags"
        )
    )
    def list(self, *args, **kwargs):
        return super().list(*args, **kwargs)


@extend_schema_view(
    list=extend_schema(summary="List"),
    retrieve=extend_schema(summary="Retrieve", parameters=[]),
)
class DepartmentViewSet(viewsets.ReadOnlyModelViewSet):
    """
    MIT academic departments
    """

    queryset = LearningResourceDepartment.objects.for_serialization(
        prefetch_school=True
    ).order_by("department_id")
    serializer_class = LearningResourceDepartmentSerializer
    pagination_class = LargePagination
    permission_classes = (AnonymousAccessReadonlyPermission,)
    lookup_url_kwarg = "department_id"
    lookup_field = "department_id__iexact"

    @method_decorator(
        cache_page_for_all_users(
            settings.REDIS_VIEW_CACHE_DURATION, cache="redis", key_prefix="departments"
        )
    )
    def list(self, *args, **kwargs):
        return super().list(*args, **kwargs)


@extend_schema_view(
    list=extend_schema(summary="List"),
    retrieve=extend_schema(summary="Retrieve", parameters=[]),
)
class SchoolViewSet(viewsets.ReadOnlyModelViewSet):
    """
    MIT schools
    """

    queryset = LearningResourceSchool.objects.for_serialization().order_by("id")
    serializer_class = LearningResourceSchoolSerializer
    pagination_class = LargePagination
    permission_classes = (AnonymousAccessReadonlyPermission,)

    @method_decorator(
        cache_page_for_all_users(
            settings.REDIS_VIEW_CACHE_DURATION, cache="redis", key_prefix="schools"
        )
    )
    def list(self, *args, **kwargs):
        return super().list(*args, **kwargs)


@extend_schema_view(
    list=extend_schema(summary="List"),
    retrieve=extend_schema(summary="Retrieve"),
)
class PlatformViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Platforms on which learning resources are hosted
    """

    queryset = LearningResourcePlatform.objects.all().order_by("code")
    serializer_class = LearningResourcePlatformSerializer
    pagination_class = LargePagination
    permission_classes = (AnonymousAccessReadonlyPermission,)

    @method_decorator(
        cache_page_for_all_users(
            settings.REDIS_VIEW_CACHE_DURATION, cache="redis", key_prefix="platforms"
        )
    )
    def list(self, *args, **kwargs):
        return super().list(*args, **kwargs)


@extend_schema_view(
    list=extend_schema(summary="List"),
    retrieve=extend_schema(summary="Retrieve"),
)
class OfferedByViewSet(viewsets.ReadOnlyModelViewSet):
    """
    MIT organizations that offer learning resources
    """

    queryset = LearningResourceOfferor.objects.for_serialization().order_by("code")
    serializer_class = LearningResourceOfferorDetailSerializer
    pagination_class = LargePagination
    permission_classes = (AnonymousAccessReadonlyPermission,)
    lookup_field = "code"

    @method_decorator(
        cache_page_for_anonymous_users(
            settings.REDIS_VIEW_CACHE_DURATION, cache="redis", key_prefix="offerors"
        )
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)


@extend_schema_view(
    list=extend_schema(
        description="Get a paginated list of videos",
    ),
    retrieve=extend_schema(
        description="Retrieve a single video",
    ),
)
class VideoViewSet(BaseLearningResourceViewSet):
    """
    Viewset for Videos
    """

    resource_type_name_plural = "Videos"

    serializer_class = VideoResourceSerializer

    def get_queryset(self):
        """
        Generate a QuerySet for fetching valid Videos

        Returns:
            QuerySet of LearningResource objects that are Videos
        """
        return self._get_base_queryset(
            resource_type=LearningResourceType.video.name
        ).filter(published=True)


@extend_schema_view(
    list=extend_schema(
        description="Get a paginated list of video playlists",
    ),
    retrieve=extend_schema(
        description="Retrieve a single video playlist",
    ),
)
class VideoPlaylistViewSet(BaseLearningResourceViewSet):
    """
    Viewset for VideoPlaylists
    """

    resource_type_name_plural = "Video Playlists"

    serializer_class = VideoPlaylistResourceSerializer

    def get_queryset(self):
        """
        Generate a QuerySet for fetching valid Video Playlists

        Returns:
            QuerySet of LearningResource objects that are Video Playlists
        """
        return self._get_base_queryset(
            resource_type=LearningResourceType.video_playlist.name
        ).filter(published=True)


@extend_schema_view(
    retrieve=extend_schema(
        description="Retrieve a single featured resource",
    ),
)
class FeaturedViewSet(
    BaseLearningResourceViewSet,
):
    """
    Viewset for Featured Resources
    """

    lookup_url_kwarg = "id"
    resource_type_name_plural = "Featured Resources"
    serializer_class = LearningResourceSerializer

    def get_queryset(self) -> QuerySet:
        """
        Generate a QuerySet for fetching featured LearningResource objects

        Returns:
            QuerySet of LearningResource objects that are in
            featured learning paths from certain offerors
        """
        featured_list_ids = Channel.objects.filter(
            channel_type=ChannelType.unit.name
        ).values_list("featured_list", flat=True)

        return (
            self._get_base_queryset()
            .filter(parents__parent_id__in=featured_list_ids)
            .filter(published=True)
            .annotate(position=F("parents__position"))
            .order_by("position")
            .distinct()
        )

    @method_decorator(
        cache_page_for_anonymous_users(
            settings.REDIS_VIEW_CACHE_DURATION,
            cache="redis",
            key_prefix="featured_resources",
        )
    )
    @extend_schema(
        summary="List",
        description="Get a paginated list of featured resources",
    )
    def list(self, request, *args, **kwargs):  # noqa: ARG002
        """Get a paginated list of featured resources"""
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


@extend_schema_view(
    list=extend_schema(
        summary="List",
        description="Get a paginated list of learning resource display info",
        responses=LearningResourceDisplayInfoResponseSerializer(many=True),
    ),
    retrieve=extend_schema(
        summary="Retrieve",
        description="Retrieve display info for a learning resource.",
        responses=LearningResourceDisplayInfoResponseSerializer(),
    ),
)
class LearningResourceDisplayInfoViewSet(BaseLearningResourceViewSet):
    """
    Viewset for LearningResourceDisplayInfo
    """

    serializer_class = LearningResourceDisplayInfoResponseSerializer

    @method_decorator(
        cache_page_for_anonymous_users(
            settings.REDIS_VIEW_CACHE_DURATION,
            cache="redis",
            key_prefix="learning_resource_display_info",
        )
    )
    def list(self, *_args, **_kwargs):
        """Get paginated list of display info"""
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            return self.get_paginated_response(self._display_info(page))
        return Response(self._display_info(queryset))

    def retrieve(self, *_args, **_kwargs):
        instance = self.get_object()
        serializer = LearningResourceSerializer(instance)
        return Response(self.get_serializer(serializer.data).data)

    def _display_info(self, resources):
        """Serialize display info, loading every program's relationships at once"""
        serialized = LearningResourceSerializer(resources, many=True).data
        context = {
            **self.get_serializer_context(),
            PROGRAM_RELATIONSHIPS_CONTEXT_KEY: program_relationships_by_parent(
                serialized
            ),
        }
        return self.get_serializer(serialized, many=True, context=context).data


@extend_schema_view(
    list_problems=extend_schema(
        summary="Retrieve problem list",
        description="Retrieve a list of problem names for a course run",
        operation_id="list_problems",
        responses={
            200: inline_serializer(
                name="ProblemListResponse",
                fields={
                    "problem_set_titles": serializers.ListField(
                        child=serializers.CharField()
                    )
                },
            )
        },
    ),
    retrieve_problem=extend_schema(
        summary="Retrieve Problem",
        description="Retrieve a specific problem and its solution for a course run",
        operation_id="retrieve_problem",
        responses={
            200: inline_serializer(
                name="RetrieveProblemResponse",
                fields={
                    "problem_set": serializers.CharField(),
                    "solution_set": serializers.CharField(),
                },
            )
        },
    ),
)
class CourseRunProblemsViewSet(viewsets.ViewSet):
    """Viewset for all tutorbot problems and solutions for a course run"""

    permission_classes = ()

    http_method_names = ["get"]
    lookup_field = "run_readable_id"
    lookup_url_kwarg = "run_readable_id"

    @action(
        detail=False,
        methods=["get"],
        url_path=r"(?P<run_readable_id>[^/]+)",
        permission_classes=[AnonymousAccessReadonlyPermission],
    )
    def list_problems(self, request, run_readable_id):  # noqa: ARG002
        """
        Fetch Tutorbot problem titles for a course run

        Returns:
            Array of strings of problem titles from TutorProblemFile objects for a
            course run
        """
        run = LearningResourceRun.objects.filter(
            run_id=run_readable_id,
            learning_resource__platform=PlatformType.canvas.name,
        ).first()
        problem_list = (
            TutorProblemFile.objects.filter(run=run)
            .order_by("problem_title")
            .values_list("problem_title", flat=True)
            .distinct()
        )
        return Response({"problem_set_titles": list(problem_list)})

    @action(
        detail=False,
        methods=["get"],
        url_path=r"(?P<run_readable_id>[^/]+)/(?P<problem_title>[^/]+)",
        permission_classes=[permissions.IsAdminOrTutorProblemViewer],
    )
    def retrieve_problem(self, request, run_readable_id, problem_title):  # noqa: ARG002
        """
        Fetch Tutorbot problem and solution content for a course run

        Returns:
            json object with problem and solution content for a specific problem
        """
        run = LearningResourceRun.objects.filter(
            run_id=run_readable_id, learning_resource__platform=PlatformType.canvas.name
        ).first()

        problem_files = TutorProblemFile.objects.filter(
            run=run, problem_title=problem_title, type="problem"
        )
        solution_files = TutorProblemFile.objects.filter(
            run=run, problem_title=problem_title, type="solution"
        )

        return Response(
            {
                "problem_set_files": [
                    problem_set_file_output(problem_file)
                    for problem_file in problem_files
                ],
                "solution_set_files": [
                    problem_set_file_output(solution_file)
                    for solution_file in solution_files
                ],
            }
        )


def problem_set_file_output(problem_set_file):
    if problem_set_file.file_extension == ".csv":
        csv_lines = problem_set_file.content.splitlines()
        return {
            "file_name": problem_set_file.file_name,
            "file_extension": ".csv",
            "truncated_content": "\n".join(csv_lines[0:5]),
            "number_of_records": len(csv_lines) - 1,
            "note": "The content of the data file has been truncated to the column headers and first 4 rows.",  # noqa: E501
        }
    return {
        "file_name": problem_set_file.file_name,
        "content": problem_set_file.content,
        "file_extension": problem_set_file.file_extension,
    }


async def credential_metadata_resource(readable_id: str) -> LearningResource:
    """
    Resolve the MITx Online resource a credential metadata request names.

    Courses and programs both, matching what the sweep generates for -- see
    CREDENTIAL_METADATA_RESOURCE_TYPES.

    Args:
        readable_id (str): the readable id the request asked for

    Returns:
        LearningResource: the matching MITx Online course or program

    Raises:
        NotFound: no resource anywhere has that readable_id
        ValidationError: a resource has it, but is not one credential
            metadata is generated for
    """
    resource = await db_sync_to_async(
        lambda: LearningResource.objects.filter(
            readable_id=readable_id,
            platform=PlatformType.mitxonline.name,
            resource_type__in=CREDENTIAL_METADATA_RESOURCE_TYPES,
            etl_source=ETLSource.mitxonline.name,
        ).first()
    )()
    if not resource:
        exists = await db_sync_to_async(
            LearningResource.objects.filter(readable_id=readable_id).exists
        )()
        if not exists:
            msg = f"No learning resource with readable_id {readable_id}"
            raise NotFound(msg)
        types = " or ".join(CREDENTIAL_METADATA_RESOURCE_TYPES)
        msg = (
            f"Credential metadata is only generated for"
            f" {ETLSource.mitxonline.name} {types} resources;"
            f" {readable_id} is not one"
        )
        raise ValidationError(msg)
    return resource


def _stored_credential_metadata_body(
    readable_id: str, stored: CredentialMetadata | None
) -> dict:
    """
    Shape a stored credential metadata row into a response body.

    Shared by both handlers so that a read straight after a write cannot
    disagree with itself. A generation stores only the fields it produced and
    leaves the rest of the row in force, so answering a POST with the
    generated fields alone reports a field as absent when it is stored and a
    GET a moment later will return it. A form prepopulated from that response
    shows nothing for the field until it is reloaded.

    Args:
        readable_id (str): the resource the metadata belongs to
        stored (CredentialMetadata | None): the stored row, or None when
            nothing has ever been generated for the resource

    Returns:
        dict: the readable id, plus each stored field that has a value. An
            empty field is left out rather than sent empty -- the same rule
            the store applies when deciding what to write.
    """
    return {
        "resource_readable_id": readable_id,
        **(
            {"description": stored.description} if stored and stored.description else {}
        ),
        **({"criteria": stored.criteria} if stored and stored.criteria else {}),
    }


@extend_schema_view(
    get=extend_schema(
        # A parameter, not a request serializer: a serializer renders as a
        # request body, which a GET does not have.
        parameters=[
            OpenApiParameter(
                name="resource_readable_id",
                type=str,
                location=OpenApiParameter.QUERY,
                required=True,
                description=(
                    "The readable id of the learning resource to fetch"
                    " stored metadata for"
                ),
            )
        ],
        responses=CredentialMetadataSerializer(),
    ),
    post=extend_schema(
        request=CredentialMetadataRequestSerializer(),
        responses=CredentialMetadataSerializer(),
    ),
)
class CredentialMetadataView(AsyncAPIView):
    """
    Read or generate Open Badges credential metadata for a learning resource.

    Limited to MITx Online courses.
    """

    permission_classes = (permissions.IsAdminOrCourseAuthorOrReadOnly,)

    @extend_schema(summary="Get stored credential metadata")
    async def get(self, request):

        readable_id = request.query_params.get("resource_readable_id")
        if not readable_id:
            msg = "resource_readable_id is required"
            raise ValidationError(msg)

        resource = await credential_metadata_resource(readable_id)
        stored = await db_sync_to_async(stored_credential_metadata)(resource)
        if not stored:
            msg = f"No credential metadata has been generated for {readable_id}"
            raise NotFound(msg)

        return Response(
            CredentialMetadataSerializer(
                _stored_credential_metadata_body(readable_id, stored)
            ).data
        )

    @extend_schema(summary="Generate credential metadata")
    async def post(self, request):
        from learning_resources.credentials import (
            generate_and_save_credential_metadata,
        )

        request_data = CredentialMetadataRequestSerializer(data=request.data)
        if not request_data.is_valid():
            return Response(request_data.errors, status=400)

        readable_id = request_data.data["resource_readable_id"]
        resource = await credential_metadata_resource(readable_id)

        generated = await generate_and_save_credential_metadata(
            resource, user=request.user
        )

        stored = await db_sync_to_async(stored_credential_metadata)(resource)
        return Response(
            CredentialMetadataSerializer(
                {
                    **_stored_credential_metadata_body(readable_id, stored),
                    **({"errors": generated.errors} if generated.errors else {}),
                }
            ).data
        )
