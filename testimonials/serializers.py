"""Serializers for testimonials."""

from drf_spectacular.utils import extend_schema_field
from mitol.common.serializers import BaseSerializer
from rest_framework import serializers

from learning_resources.models import LearningResource
from learning_resources.utils import learn_page_url
from testimonials.models import Attestation


class AttestationResourceSerializer(serializers.ModelSerializer):
    """A resource linked from a learner story."""

    page_url = serializers.SerializerMethodField(
        help_text="The resource's own page on Learn, or null if it has none"
    )

    def get_page_url(self, resource) -> str | None:
        """
        Get the resource's own page on Learn, or null if it has none.

        Needs the `canonical_parent_ids` annotation from
        `LearningResource.objects.with_canonical_parent_ids()`.
        """
        return learn_page_url(resource, resource.canonical_parent_ids)

    class Meta:
        """Meta options for the serializer"""

        model = LearningResource
        fields = ["id", "title", "resource_type", "page_url"]


class AttestationSerializer(BaseSerializer):
    """Serializer for attestations."""

    required_prefetches: list[str] = ["resource"]

    avatar = serializers.SerializerMethodField()
    avatar_small = serializers.SerializerMethodField()
    avatar_medium = serializers.SerializerMethodField()
    cover = serializers.SerializerMethodField()
    resource = serializers.SerializerMethodField()

    def get_avatar(self, attestation) -> str | None:
        """Get the avatar image URL"""
        return attestation.avatar.url if attestation.avatar else None

    def get_avatar_small(self, attestation) -> str | None:
        """Get the avatar_small image URL"""
        return attestation.avatar_small.url if attestation.avatar_small else None

    def get_avatar_medium(self, attestation) -> str | None:
        """Get the avatar_medium image URL"""
        return attestation.avatar_medium.url if attestation.avatar_medium else None

    def get_cover(self, attestation) -> str | None:
        """Get the cover image URL"""
        return attestation.cover.url if attestation.cover else None

    @extend_schema_field(AttestationResourceSerializer(allow_null=True))
    def get_resource(self, attestation):
        """Get the linked resource, or null once the resource is unpublished"""
        resource = attestation.resource
        if resource is None or not resource.published:
            return None
        return AttestationResourceSerializer(resource).data

    class Meta:
        """Meta options for the serializer"""

        model = Attestation
        fields = "__all__"
