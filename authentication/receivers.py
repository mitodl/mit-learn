"""Receivers for the API gateway's signals"""

from django.conf import settings
from django.dispatch import receiver
from mitol.apigateway.backends import ApisixRemoteUserBackend
from mitol.apigateway.signals import user_synced
from posthog import Posthog

from authentication.hooks import get_plugin_manager
from main.constants import PostHogEvents

# user_synced is sent on every authenticated request, not only at login, so
# anything here that isn't limited to new users has to be cheap.


@receiver(user_synced, sender=ApisixRemoteUserBackend)
def run_user_created_plugins(sender, *, user, created, **kwargs):  # noqa: ARG001
    """Run the user_created plugins for a user the gateway just created"""
    if not created:
        return
    get_plugin_manager().hook.user_created(user=user, user_data={})


@receiver(user_synced, sender=ApisixRemoteUserBackend)
def capture_account_created(
    sender,  # noqa: ARG001
    *,
    request,
    user,
    created,
    **kwargs,  # noqa: ARG001
):
    """Report a user the gateway just created to PostHog"""
    if not created or not settings.POSTHOG_PROJECT_API_KEY:
        return
    posthog = Posthog(settings.POSTHOG_PROJECT_API_KEY, host=settings.POSTHOG_API_HOST)
    # Identify by global_id, not user.id: this posthog project is shared with
    # other MIT applications that use their own integer user ids, so integer ids
    # collide across applications.
    posthog.capture(
        event=PostHogEvents.ACCOUNT_CREATED.value,
        distinct_id=user.global_id,
        properties={
            "$current_url": request.build_absolute_uri(),
            "global_id": user.global_id,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
        },
    )
