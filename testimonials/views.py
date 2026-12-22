"""Views for testimonials."""

from django.db.models import Prefetch, Q
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework.viewsets import ReadOnlyModelViewSet

from learning_resources.models import LearningResource
from main.filters import MultipleOptionsFilterBackend
from main.pagination import LargePagination
from main.permissions import AnonymousAccessReadonlyPermission
from main.utils import now_in_utc
from testimonials.filters import AttestationFilter
from testimonials.models import Attestation
from testimonials.serializers import AttestationSerializer


@extend_schema_view(
    list=extend_schema(
        summary="List",
        description="List all testimonials.",
        responses=AttestationSerializer(),
    ),
    retrieve=extend_schema(
        summary="Retrieve",
        description="Retrieve a testimonial.",
        responses=AttestationSerializer(),
    ),
)
class AttestationViewSet(ReadOnlyModelViewSet):
    """Viewset for attestations."""

    serializer_class = AttestationSerializer
    queryset = Attestation.objects.order_by("position", "-updated_on").prefetch_related(
        Prefetch(
            "resource",
            queryset=LearningResource.objects.with_canonical_parent_ids(),
        ),
        "channels",
        "offerors",
    )
    pagination_class = LargePagination
    filter_backends = [MultipleOptionsFilterBackend]
    filterset_class = AttestationFilter
    permission_classes = [AnonymousAccessReadonlyPermission]

    def get_queryset(self):
        """Return published attestations, as of the time of each request"""
        return (
            super()
            .get_queryset()
            .filter(Q(publish_date__isnull=True) | Q(publish_date__lte=now_in_utc()))
        )
