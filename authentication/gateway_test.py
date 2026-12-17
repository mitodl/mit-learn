"""
Tests for Learn's API gateway authentication (mitol-django-apigateway).

These send the X-Userinfo header through the middleware stack and the real
session, which conftest otherwise switches off.
"""

import json
from base64 import b64encode
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from django.contrib.auth import BACKEND_SESSION_KEY, get_user_model
from django.urls import reverse

from learning_resources.constants import FAVORITES_TITLE
from main.constants import PostHogEvents
from main.factories import UserFactory
from profiles.models import Profile

User = get_user_model()

pytestmark = pytest.mark.django_db

GATEWAY_BACKEND = "mitol.apigateway.backends.ApisixRemoteUserBackend"


@pytest.fixture(autouse=True)
def _gateway_settings(settings):
    """Turn the middleware on, with the create/update flags Learn deploys with"""
    settings.MITOL_APIGATEWAY_DISABLE_MIDDLEWARE = False
    settings.MITOL_APIGATEWAY_USERINFO_CREATE = True
    settings.MITOL_APIGATEWAY_USERINFO_UPDATE = False


@pytest.fixture(autouse=True)
def mock_posthog(mocker, settings):
    """Mock the PostHog client the account-created receiver builds"""
    settings.POSTHOG_PROJECT_API_KEY = "fake-key"  # pragma: allowlist secret
    return mocker.patch("authentication.receivers.Posthog", autospec=True)


@pytest.fixture
def userinfo():
    """Return the Keycloak userinfo of a learner Learn hasn't seen"""
    return {
        "sub": str(uuid4()),
        "preferred_username": "learner",
        "email": "learner@example.edu",
        "given_name": "Ada",
        "family_name": "Learner",
        "name": "Ada B. Learner",
        "email_optin": "1",
    }


@pytest.fixture
def get_me(client, django_capture_on_commit_callbacks):
    """Return a function that calls users/me, with userinfo in the header if given"""

    def _get_me(userinfo=None):
        headers = {}
        if userinfo is not None:
            headers["HTTP_X_USERINFO"] = encode(userinfo)
        with django_capture_on_commit_callbacks(execute=True):
            return client.get(reverse("profile:v0:users_api-me"), **headers).json()

    return _get_me


def encode(userinfo):
    """Encode userinfo the way APISIX's openid-connect plugin sends it"""
    return b64encode(json.dumps(userinfo).encode()).decode()


def test_unknown_user_is_created(client, get_me, userinfo, mock_posthog):
    """An unknown sub creates the user, profile and favorites list, once"""
    for _ in range(2):
        assert get_me(userinfo)["is_authenticated"] is True

    user = User.objects.get(global_id=userinfo["sub"])
    assert (user.username, user.email, user.first_name, user.last_name) == (
        userinfo["preferred_username"],
        userinfo["email"],
        userinfo["given_name"],
        userinfo["family_name"],
    )
    assert user.is_active
    assert not user.has_usable_password()
    assert user.profile.name == userinfo["name"]
    assert user.profile.email_optin is None
    assert user.user_lists.filter(title=FAVORITES_TITLE).count() == 1
    assert client.session[BACKEND_SESSION_KEY] == GATEWAY_BACKEND

    mock_posthog.return_value.capture.assert_called_once()
    capture = mock_posthog.return_value.capture.call_args.kwargs
    assert capture["event"] == PostHogEvents.ACCOUNT_CREATED.value
    assert capture["distinct_id"] == userinfo["sub"]
    assert capture["properties"]["email"] == userinfo["email"]


def test_failing_plugin_does_not_block_login(mocker, get_me, userinfo, mock_posthog):
    """A user_created plugin that raises leaves the new user logged in"""
    mocker.patch(
        "authentication.receivers.get_plugin_manager", side_effect=ValueError("boom")
    )

    assert get_me(userinfo)["is_authenticated"] is True
    mock_posthog.return_value.capture.assert_called_once()


def test_creation_disabled(settings, get_me, userinfo, mock_posthog):
    """With creation off, an unknown sub stays anonymous"""
    settings.MITOL_APIGATEWAY_USERINFO_CREATE = False

    assert get_me(userinfo)["is_authenticated"] is False
    assert not User.objects.filter(global_id=userinfo["sub"]).exists()
    mock_posthog.assert_not_called()


def test_known_user_is_not_updated(get_me, userinfo, mock_posthog):
    """SCIM owns a known user's data, so the header logs them in and writes nothing"""
    user = UserFactory.create(global_id=userinfo["sub"], no_profile=True)

    assert get_me(userinfo)["is_authenticated"] is True

    stored = User.objects.get(pk=user.pk)
    assert (stored.email, stored.username) == (user.email, user.username)
    assert not Profile.objects.filter(user=user).exists()
    assert not user.user_lists.exists()
    mock_posthog.assert_not_called()


def test_known_user_is_updated_when_enabled(settings, get_me, userinfo):
    """With updates on, the header's values reach the user and profile"""
    settings.MITOL_APIGATEWAY_USERINFO_UPDATE = True
    user = UserFactory.create(global_id=userinfo["sub"], profile__email_optin=False)

    get_me(userinfo)

    user = User.objects.get(pk=user.pk)
    assert user.email == userinfo["email"]
    assert user.first_name == userinfo["given_name"]
    assert user.profile.name == userinfo["name"]
    # A stale claim must not undo an unsubscribe.
    assert user.profile.email_optin is False


def test_missing_header_ends_session(client, get_me, userinfo):
    """The Django session ends with the gateway session"""
    get_me(userinfo)

    assert get_me()["is_authenticated"] is False
    assert BACKEND_SESSION_KEY not in client.session


def test_header_for_another_user_switches_user(client, get_me, userinfo):
    """The gateway's user replaces the session's"""
    get_me(
        {**userinfo, "sub": str(uuid4()), "preferred_username": "x", "email": "x@x.x"}
    )
    get_me(userinfo)

    user = User.objects.get(global_id=userinfo["sub"])
    assert client.session["_auth_user_id"] == str(user.pk)


def test_pre_cutover_session_is_dropped(client, get_me, userinfo):
    """
    Learn's previous middleware stored sessions under ModelBackend. Those aren't
    honored on their own, so they can't outlive the gateway session.
    """
    user = UserFactory.create(global_id=userinfo["sub"])
    client.force_login(user, backend="django.contrib.auth.backends.ModelBackend")

    assert get_me()["is_authenticated"] is False
    assert get_me(userinfo)["is_authenticated"] is True
    assert client.session[BACKEND_SESSION_KEY] == GATEWAY_BACKEND


def test_inactive_user_is_anonymous(get_me, userinfo):
    """A deactivated user isn't logged in or reactivated by the header"""
    user = UserFactory.create(global_id=userinfo["sub"], is_active=False)

    assert get_me(userinfo)["is_authenticated"] is False
    user.refresh_from_db()
    assert not user.is_active


def test_login_ends_gateway_session_of_refused_user(client, userinfo, settings):
    """
    A user Learn refuses is logged out of the gateway, not sent on to next. A
    restricted page would send them straight back to /login, without end.
    """
    UserFactory.create(global_id=userinfo["sub"], is_active=False)

    response = client.get(
        reverse("login"), {"next": "/dashboard"}, HTTP_X_USERINFO=encode(userinfo)
    )

    assert response.url == settings.MITOL_APIGATEWAY_LOGOUT_URL


def test_disabled_middleware_ignores_forged_header(settings, get_me, userinfo):
    """Local dev has no gateway to verify the header, so it must not log anyone in"""
    settings.MITOL_APIGATEWAY_DISABLE_MIDDLEWARE = True

    assert get_me(userinfo)["is_authenticated"] is False
    assert not User.objects.filter(global_id=userinfo["sub"]).exists()


@pytest.mark.parametrize(
    ("next_url", "expected"),
    [
        ("/search", "/search"),
        ("https://learn.example.edu/c", "https://learn.example.edu/c"),
        ("https://malicious.example.com/", "/app"),
        ("", "/app"),
    ],
)
def test_logout_round_trip_keeps_next(  # noqa: PLR0913
    client, get_me, userinfo, settings, next_url, expected
):
    """Logging out goes through the gateway, then on to next"""
    settings.MITOL_APIGATEWAY_ALLOWED_REDIRECT_HOSTS = ["learn.example.edu"]
    get_me(userinfo)

    response = client.get(
        reverse("logout"), {"next": next_url}, HTTP_X_USERINFO=encode(userinfo)
    )
    assert response.url == settings.MITOL_APIGATEWAY_LOGOUT_URL
    assert BACKEND_SESSION_KEY not in client.session

    # Keycloak returns to the gateway's static post_logout_redirect_uri, without
    # next and without a gateway session.
    response = client.get(reverse("logout"))
    assert response.url == expected


def test_logout_without_gateway_session(client, user, settings):
    """With no gateway session, logout ends Keycloak's session, then goes to next"""
    settings.KEYCLOAK_BASE_URL = "https://sso.example.edu/"
    settings.KEYCLOAK_REALM_NAME = "olapps"
    settings.KEYCLOAK_CLIENT_ID = "learn-client"
    settings.MITOL_API_BASE_URL = "https://api.learn.example.edu"
    client.force_login(user)

    response = client.get(reverse("logout"), {"next": "/search"})

    url = urlsplit(response.url)
    params = parse_qs(url.query)
    assert url.netloc == "sso.example.edu"
    assert url.path == "/realms/olapps/protocol/openid-connect/logout"
    assert params["client_id"] == ["learn-client"]
    assert params["post_logout_redirect_uri"] == [
        "https://api.learn.example.edu/logout"
    ]
    assert BACKEND_SESSION_KEY not in client.session

    # Keycloak sends state back, with no gateway session.
    response = client.get(reverse("logout"), {"state": params["state"][0]})
    assert response.url == "/search"


@pytest.mark.parametrize(
    ("client_id", "middleware_off"), [(None, False), ("learn-client", True)]
)
def test_logout_without_keycloak(client, user, settings, client_id, middleware_off):
    """Where users don't log in through Keycloak, logout goes straight to next"""
    settings.KEYCLOAK_CLIENT_ID = client_id
    settings.MITOL_APIGATEWAY_DISABLE_MIDDLEWARE = middleware_off
    client.force_login(user)

    response = client.get(reverse("logout"), {"next": "/search"})

    assert response.url == "/search"
    assert BACKEND_SESSION_KEY not in client.session
