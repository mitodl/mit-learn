"""Authentication views"""

import hashlib
import logging
import secrets
from base64 import urlsafe_b64encode
from urllib.parse import urlparse, urlunparse

from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import urlencode
from django.views.generic.base import RedirectView
from mitol.apigateway.api import decode_x_header
from mitol.apigateway.views import (
    ApiGatewayLoginView,
    ApiGatewayLogoutView,
    get_redirect_url,
)

from authentication.api import is_sso_user
from authentication.constants import (
    ACCOUNT_ACTION_PARAM,
    ACCOUNT_ACTION_STATUS_PARAM,
    ACCOUNT_SETTINGS_PATH,
    KEYCLOAK_ACTION_STATUS_PARAM,
    KEYCLOAK_ACTION_STATUSES,
    KEYCLOAK_ACTIONS,
    AccountActionStatus,
    parse_account_action,
)
from profiles.tasks import send_welcome_email

log = logging.getLogger(__name__)


class CustomLoginView(ApiGatewayLoginView):
    """
    Redirect the user to the appropriate url after login.

    A first login goes through onboarding, unless the learner is skipping it or
    belongs to an organization. The account is reported as new either way: by
    the onboarding page, or by the destination when onboarding isn't shown.
    """

    def get(self, request, *args, **kwargs):
        """Redirect the user, ending the gateway session of one Learn refused"""
        if not request.user.is_authenticated and request.META.get(
            settings.MITOL_APIGATEWAY_USERINFO_HEADER_NAME
        ):
            # The gateway has a session, but Learn won't log that user in (e.g.
            # they're inactive). A restricted page in next would send them back
            # here without end, so log them out and drop next.
            return redirect(settings.MITOL_APIGATEWAY_LOGOUT_URL)
        return super().get(request, *args, **kwargs)

    def is_first_login(self, request):
        """Return True if the user has never logged in to Learn"""
        return not request.user.profile.has_logged_in

    def should_skip_onboarding(self, request):
        """Organization members skip onboarding, as does ?skip_onboarding=1"""
        userinfo = decode_x_header(request) or {}
        return bool(userinfo.get("organization")) or super().should_skip_onboarding(
            request
        )

    def get_onboarding_redirect_url(
        self,
        request,  # noqa: ARG002
        onboarding_url,
        next_url,
    ):
        """Return the onboarding URL with next and the new-account marker"""
        return with_query_params(onboarding_url, {"next": next_url, "is_new_user": "1"})

    def get_first_login_redirect_url(self, request, next_url):  # noqa: ARG002
        """Return next with the new-account marker"""
        return with_query_params(next_url, {"is_new_user": "1"})

    def handle_first_login(self, request):
        """Send the welcome email and record the login"""
        send_welcome_email.delay(request.user.id)
        profile = request.user.profile
        profile.has_logged_in = True
        profile.save()


class CustomLogoutView(ApiGatewayLogoutView):
    """Log the user out of Learn, the gateway and Keycloak"""

    def get_idp_logout_url(self, request, state):
        """
        Return Keycloak's logout URL, for when the gateway session has expired.

        Keycloak's own session can outlive it, and would sign the next person at
        a shared computer in as this user.
        """
        if (
            settings.MITOL_APIGATEWAY_DISABLE_MIDDLEWARE
            or not settings.KEYCLOAK_CLIENT_ID
        ):
            # No Keycloak login to end, or no client ID to end it with.
            return None
        return keycloak_url(
            "logout",
            {
                "client_id": settings.KEYCLOAK_CLIENT_ID,
                "post_logout_redirect_uri": api_url(request, reverse("logout")),
                "state": state,
            },
        )


def get_account_action_redirect_url(request):
    """
    Get the frontend URL to return the user to once an account action finishes.

    Defaults to the dashboard settings page, where the action was started from.
    """
    return get_redirect_url(
        request,
        default=f"{settings.APP_BASE_URL.removesuffix('/')}{ACCOUNT_SETTINGS_PATH}",
    )


def with_query_params(url, params):
    """Return url with params merged into its query string"""
    parsed = urlparse(url)
    query = f"{parsed.query}&{urlencode(params)}" if parsed.query else urlencode(params)
    return urlunparse(parsed._replace(query=query))


def api_url(request, path):
    """Return the absolute URL of path on the API domain"""
    return (
        f"{settings.MITOL_API_BASE_URL.removesuffix('/')}{path}"
        if settings.MITOL_API_BASE_URL
        else request.build_absolute_uri(path)
    )


def keycloak_url(endpoint, params):
    """Return the URL of one of the realm's OpenID Connect endpoints"""
    return "".join(
        [
            settings.KEYCLOAK_BASE_URL.removesuffix("/"),
            "/realms/",
            settings.KEYCLOAK_REALM_NAME,
            f"/protocol/openid-connect/{endpoint}?",
            urlencode(params),
        ]
    )


def build_account_action_callback_url(request, *, next_url, action):
    """
    Build the callback URL Keycloak returns the user to.

    It is sent as `redirect_uri` in the authorization request, and Keycloak
    checks it against the client's registered redirect URIs.

    Keycloak returns the user to the API domain, which is where APISIX (and so
    the OIDC client's registered redirect URIs) lives.
    """
    return with_query_params(
        api_url(request, reverse("account-action-complete")),
        {"next": next_url, ACCOUNT_ACTION_PARAM: action},
    )


class AccountActionStartView(RedirectView):
    """
    Send the user to Keycloak to update their email or password.

    Keycloak calls these "application initiated actions": we start a normal
    authorization code flow with a `kc_action` param, Keycloak walks the user
    through the relevant form, and then returns them to our callback.
    """

    def get_redirect_url(self, *args, **kwargs):  # noqa: ARG002
        """Get the Keycloak URL for the requested action"""
        action = kwargs["action"]
        next_url = get_account_action_redirect_url(self.request)

        if action not in KEYCLOAK_ACTIONS:
            log.error("Received unexpected account action: %s", action)
            return with_query_params(
                next_url,
                {
                    ACCOUNT_ACTION_PARAM: action,
                    ACCOUNT_ACTION_STATUS_PARAM: AccountActionStatus.ERROR,
                },
            )

        if not settings.KEYCLOAK_CLIENT_ID:
            # Nothing to build an authorization request with. Send the user back
            # with an error rather than raising: KEYCLOAK_CLIENT_ID has no
            # default, so an environment that hasn't set it would otherwise
            # 500 on every click.
            log.error(
                "KEYCLOAK_CLIENT_ID is not configured; cannot start account action %s",
                action,
            )
            return with_query_params(
                next_url,
                {
                    ACCOUNT_ACTION_PARAM: action,
                    ACCOUNT_ACTION_STATUS_PARAM: AccountActionStatus.ERROR,
                },
            )

        if self.request.user.is_authenticated and is_sso_user(self.request.user):
            # SSO users have no local Keycloak credentials to change. The UI
            # hides these actions from them, so this is the backstop for a
            # hand-crafted or stale URL.
            return with_query_params(
                next_url,
                {
                    ACCOUNT_ACTION_PARAM: action,
                    ACCOUNT_ACTION_STATUS_PARAM: AccountActionStatus.UNAVAILABLE,
                },
            )

        callback_url = build_account_action_callback_url(
            self.request, next_url=next_url, action=action
        )

        # Keycloak's pkce-enforcer client policy rejects an authorization
        # request without an S256 challenge. The callback never redeems the
        # code (it only reads kc_action_status), so the verifier isn't kept.
        code_verifier = secrets.token_urlsafe(64)
        code_challenge = (
            urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )

        qs = {
            "client_id": settings.KEYCLOAK_CLIENT_ID,
            "response_type": "code",
            "redirect_uri": callback_url,
            "scope": "openid email",
            "kc_action": KEYCLOAK_ACTIONS[action],
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }

        return keycloak_url("auth", qs)


class AccountActionCompleteView(RedirectView):
    """
    Land the user back on the frontend after a Keycloak account action.

    Keycloak appends `kc_action_status`, which tells us whether the action
    succeeded so the frontend can show an alert. Getting a changed address into
    Learn is Keycloak's job, pushed over SCIM.
    """

    def get_redirect_url(self, *args, **kwargs):  # noqa: ARG002
        """Get the frontend URL, annotated with the outcome of the action"""
        next_url = get_account_action_redirect_url(self.request)
        raw_action = self.request.GET.get(ACCOUNT_ACTION_PARAM)
        keycloak_status = self.request.GET.get(KEYCLOAK_ACTION_STATUS_PARAM)

        action = parse_account_action(raw_action)
        status = KEYCLOAK_ACTION_STATUSES.get(keycloak_status)

        if action is None or status is None:
            # Not something we can report on, so redirect without an alert
            # rather than guess at an outcome.
            log.warning(
                "Account action callback with unusable params: action=%s, %s=%s "
                "(params present: %s)",
                raw_action,
                KEYCLOAK_ACTION_STATUS_PARAM,
                keycloak_status,
                # Names only — these carry authorization codes and addresses.
                ",".join(sorted(self.request.GET.keys())),
            )
            return next_url

        return with_query_params(
            next_url,
            {
                ACCOUNT_ACTION_PARAM: action,
                ACCOUNT_ACTION_STATUS_PARAM: status,
            },
        )
