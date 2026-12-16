"""Views for REST APIs for channels"""

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch, Q, QuerySet
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import ensure_csrf_cookie
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from learning_resources.models import LearningResourceTopic
from main.permissions import (
    AnonymousAccessReadonlyPermission,
    IsStaffPermission,
)
from profiles.api import ensure_profile
from profiles.models import Profile, ProgramCertificate, ProgramLetter
from profiles.permissions import HasEditPermission
from profiles.serializers import (
    CurrentUserSerializer,
    ProfileSerializer,
    ProgramCertificateSerializer,
    ProgramLetterSerializer,
    UserSerializer,
)


def user_certificates(user) -> QuerySet[ProgramCertificate]:
    """
    Return the non-revoked certificates that belong to a user.

    A certificate is the user's if its email matches theirs, or if the user
    already has a program letter for it. A letter is only ever created for a
    certificate the user matched, so it keeps the certificate theirs after
    their email changes in Keycloak while the certificate's stays the same.

    The email match ignores case (the warehouse lowercases certificate emails;
    Learn's aren't always lowercase), but only when no other Learn account has
    the same email in another case. Learn doesn't enforce unique emails, and
    for accounts that share one ignoring case only an exact match is safe.

    A blank email matches nothing, so a user without one only gets certificates
    they already have letters for.

    Both email matches go through user_email__iexact so they can use the
    UPPER(user_email) index. The lettered certificate ids are fetched first
    rather than joined or subqueried: Postgres can only combine the primary-key
    and email indexes for an OR against a plain list, and otherwise scans every
    certificate.
    """
    lettered_ids = list(
        ProgramLetter.objects.filter(user=user, certificate__isnull=False)
        .values_list("certificate_id", flat=True)
        .distinct()
    )
    match = Q(pk__in=lettered_ids)
    email = (user.email or "").strip()
    if email:
        shares_email = (
            get_user_model()
            .objects.filter(email__iexact=email)
            .exclude(pk=user.pk)
            .exists()
        )
        email_match = Q(user_email__iexact=email)
        if shares_email:
            email_match &= Q(user_email=email)
        match |= email_match
    return ProgramCertificate.objects.filter(match, is_revoked=False)


def profiles_for_serialization() -> QuerySet[Profile]:
    """Profiles with the relations ProfileSerializer reads."""
    return Profile.objects.prefetch_related(
        Prefetch(
            "topic_interests",
            queryset=LearningResourceTopic.objects.for_serialization(),
            to_attr="annotated_topic_interests",
        ),
    )


class UserViewSet(viewsets.ModelViewSet):
    """View for users"""

    permission_classes = (IsAuthenticated, IsStaffPermission)
    pagination_class = None
    serializer_class = UserSerializer

    queryset = get_user_model().objects.filter(is_active=True)
    lookup_field = "username"


@method_decorator(ensure_csrf_cookie, name="retrieve")
class CurrentUserRetrieveViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """User retrieve and update viewsets for the current user"""

    serializer_class = CurrentUserSerializer
    permission_classes = (
        AnonymousAccessReadonlyPermission,
        HasEditPermission,
    )

    def get_object(self):
        """Return the current request user"""
        # NOTE: this may be a logged in or anonymous user
        return self.request.user


# The path keeps its {user__username} parameter so the published API client's
# signature is unchanged, but only the literal "me" is routed.
_ME_ONLY = extend_schema(
    parameters=[
        OpenApiParameter(
            "user__username",
            str,
            OpenApiParameter.PATH,
            description='Only the literal "me" is accepted.',
        )
    ]
)


# Any value but "me" 404s at routing, whether or not that user exists:
# usernames are emails, and serving other users' profiles exposed them and told
# an anonymous caller which accounts exist.
@extend_schema_view(retrieve=_ME_ONLY, update=_ME_ONLY, partial_update=_ME_ONLY)
class ProfileViewSet(
    mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet
):
    """The requesting user's own profile"""

    permission_classes = (IsAuthenticated,)
    serializer_class = ProfileSerializer
    queryset = profiles_for_serialization()
    lookup_field = "user__username"
    lookup_value_regex = "me"

    def get_object(self):
        """Get the requesting user's profile, creating it if missing"""
        ensure_profile(self.request.user)
        return get_object_or_404(profiles_for_serialization(), user=self.request.user)


class ProgramLetterViewSet(mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Detail only View for program letters"""

    authentication_classes = []
    permission_classes = []
    serializer_class = ProgramLetterSerializer
    queryset = ProgramLetter.objects.all()

    def get_object(self) -> ProgramLetter:
        """
        Return the letter, 404ing if its certificate is gone or gets no letter.

        certificate is nullable, and a certificate_id with no matching row
        raises DoesNotExist on access. Every field of the response derives from
        the certificate, so there is nothing to render without it. A certificate
        that fails has_program_letter would render a withdrawn letter or another
        program's.
        """
        letter = super().get_object()
        try:
            certificate = letter.certificate
        except ProgramCertificate.DoesNotExist as exc:
            raise Http404 from exc
        if certificate is None or not certificate.has_program_letter:
            raise Http404
        return letter


class UserProgramCertificateViewSet(viewsets.ViewSet):
    """
    View for listing program certificates for a user
    (includes program letter links)
    """

    permission_classes = (IsAuthenticated,)
    serializer_class = ProgramCertificateSerializer
    filter_backends = (DjangoFilterBackend,)
    filterset_fields = ["micromasters_program_id", "program_title"]

    queryset = ProgramCertificate.objects.none()

    def list(self, request):
        queryset = user_certificates(request.user)
        certificates = list(self.filter_queryset(queryset))
        letters = self.user_letters(request.user, certificates)
        for cert in certificates:
            cert.user_letter = letters.get(cert.pk)
        serializer = ProgramCertificateSerializer(
            certificates, many=True, context={"request": request}
        )
        return Response(serializer.data)

    @staticmethod
    def user_letters(user, certificates) -> dict:
        """
        Map certificate id to the user's ProgramLetter, creating any that don't
        exist yet. Certificates without a program letter are left out.

        Serializing a certificate has always created its letter on demand; doing
        it here in bulk keeps that behaviour without a query per certificate.
        """
        certificates = [cert for cert in certificates if cert.has_program_letter]
        letters = {
            letter.certificate_id: letter
            for letter in ProgramLetter.objects.filter(
                user=user, certificate__in=certificates
            )
        }
        missing = [cert for cert in certificates if cert.pk not in letters]
        if missing:
            letters.update(
                (letter.certificate_id, letter)
                for letter in ProgramLetter.objects.bulk_create(
                    ProgramLetter(user=user, certificate=cert) for cert in missing
                )
            )
        return letters

    def filter_queryset(self, queryset):
        for backend in list(self.filter_backends):
            queryset = backend().filter_queryset(self.request, queryset, view=self)
        return queryset


@method_decorator(login_required, name="dispatch")
class ProgramLetterInterceptView(View):
    """
    View that generates a uuid (via ProgramLetter instance)
    and then passes the user along to the shareable letter view
    """

    def get(self, request, **kwargs):
        program_id = kwargs.get("program_id")
        # Tracks of one program (e.g. Statistics and Data Science) share a
        # MicroMasters id and render the same letter, so the link resolves to one
        # certificate per program, the same one every time.
        certificate = (
            user_certificates(request.user)
            .filter(micromasters_program_id=program_id)
            .order_by("program_completion_timestamp", "record_hash")
            .first()
        )
        if certificate is None:
            raise Http404
        letter, _created = ProgramLetter.objects.get_or_create(
            user=request.user, certificate=certificate
        )
        return HttpResponseRedirect(letter.get_absolute_url())
