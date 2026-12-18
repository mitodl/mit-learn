"""URL configurations for profiles"""

from django.urls import include, re_path
from rest_framework.routers import DefaultRouter

from profiles.views import (
    CurrentUserRetrieveViewSet,
    ProfileViewSet,
    ProgramLetterInterceptView,
    ProgramLetterViewSet,
    UserProgramCertificateViewSet,
    UserViewSet,
)

v0_router = DefaultRouter()
v0_router.register(r"users", UserViewSet, basename="user_api")
v0_router.register(r"profiles", ProfileViewSet, basename="profile_api")
v0_router.register(
    r"program_certificates",
    UserProgramCertificateViewSet,
    basename="user_program_certificates_api",
)

v0_urls = [
    re_path(
        r"^users/me/$",
        CurrentUserRetrieveViewSet.as_view({"get": "retrieve"}),
        name="users_api-me",
    ),
    *v0_router.urls,
]

v1_router = DefaultRouter()
v1_router.register(
    r"program_letters", ProgramLetterViewSet, basename="program_letters_api"
)

v1_urls = [
    *v1_router.urls,
]


app_name = "profile"
urlpatterns = [
    re_path("^api/v0/", include((v0_urls, "v0"))),
    re_path("^api/v1/", include((v1_urls, "v1"))),
    re_path(
        r"^program_letter/(?P<program_id>[0-9]+)/",
        ProgramLetterInterceptView.as_view(),
        name="program-letter-intercept",
    ),
]
