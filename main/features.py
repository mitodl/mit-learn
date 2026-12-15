"""MIT Learn feature flags"""

import hashlib
import json
import logging
from enum import StrEnum
from functools import wraps

import posthog
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import caches

log = logging.getLogger()
User = get_user_model()
durable_cache = caches["durable"]


class Features(StrEnum):
    """Enum for feature flags"""


def configure():
    """
    Configure the posthog default_client.

    The posthog library normally takes care of this but it doesn't
    expose all the client config options.
    """
    if settings.POSTHOG_PROJECT_API_KEY:
        posthog.default_client = posthog.Client(
            project_api_key=settings.POSTHOG_PROJECT_API_KEY,
            host=settings.POSTHOG_API_HOST,
            debug=settings.DEBUG,
            on_error=None,
            send=None,
            sync_mode=False,
            poll_interval=30,
            disable_geoip=True,
            feature_flags_request_timeout_seconds=3,
        )


def default_unique_id() -> str:
    """Get the default unique_id if it's not provided"""
    return settings.HOSTNAME


def _get_person_properties(unique_id: str) -> dict:
    """
    Get posthog person_properties based on unique_id
    """
    return {
        "environment": settings.ENVIRONMENT,
        "user_id": unique_id,
    }


def generate_cache_key(key: str, unique_id: str, person_properties: dict) -> str:
    """
    Generate a cache key for the feature flag.

    To prevent collisions, we take the unique_id and person_properties that get
    passed to the feature flag functions below, combine them, and hash them.
    Append the flag key to this to store the value in the cache.
    """

    return "{}_{}".format(
        str(
            hashlib.sha256(
                json.dumps((unique_id, person_properties)).encode("utf-8")
            ).hexdigest()
        ),
        key,
    )


def get_all_feature_flags(opt_unique_id: str | None = None):
    """
    Get the set of all feature flags
    """
    unique_id = opt_unique_id or default_unique_id()
    person_properties = _get_person_properties(unique_id)

    flag_data = posthog.get_all_flags(
        unique_id,
        person_properties=person_properties,
    )

    [
        durable_cache.set(generate_cache_key(k, unique_id, person_properties), v)
        for k, v in flag_data.items()
    ]

    return flag_data


def is_enabled(
    name: str,
    *,
    default: bool | None = None,
    opt_unique_id: str | None = None,
) -> bool:
    """
    Return True if the feature flag is enabled

    Args:
        name (str): feature flag name
        default (bool): value when neither PostHog nor settings.FEATURES has
            one. None falls back to MITOL_FEATURES_DEFAULT.
        unique_id (str):
            person identifier passed back to posthog which is the display value for
            person. For logged-in users this should be the Keycloak global id
            (user.global_id): this posthog project is shared with other MIT
            applications that use their own integer user ids, so a Django pk
            would collide across applications. For anonymous users, a persistent
            ID will help with troubleshooting and tracking efforts.

    Returns:
        bool: True if the feature flag is enabled
    """
    unique_id = opt_unique_id or default_unique_id()
    person_properties = _get_person_properties(unique_id)

    cache_key = generate_cache_key(name, unique_id, person_properties)
    cached_value = durable_cache.get(cache_key)

    if cached_value is not None:
        log.debug("Retrieved %s from the cache", name)
        return cached_value
    else:
        log.debug("Retrieving %s from Posthog", name)

    # value will be None if either there is no value or we can't get a response back
    value = (
        posthog.get_feature_flag(
            name,
            unique_id,
            person_properties=person_properties,
        )
        if settings.POSTHOG_PROJECT_API_KEY
        else None
    )

    durable_cache.set(cache_key, value) if value is not None else None

    if value is not None:
        return value
    return settings.FEATURES.get(
        name, settings.MITOL_FEATURES_DEFAULT if default is None else default
    )


def if_feature_enabled(name: str, *, default: bool | None = None):
    """
    Wrapper that results in a no-op if the given feature isn't enabled, and otherwise
    runs the wrapped function as normal.

    Args:
        name (str): Feature flag name
        default (bool): passed to is_enabled; None falls back to
            MITOL_FEATURES_DEFAULT
    """  # noqa: D401

    def if_feature_enabled_inner(func):
        @wraps(func)
        def wrapped_func(*args, **kwargs):
            if not is_enabled(name, default=default):
                # If the given feature name is not enabled, do nothing (no-op).
                return None
            else:
                # If the given feature name is enabled, call the function and return as normal.  # noqa: E501
                return func(*args, **kwargs)

        return wrapped_func

    return if_feature_enabled_inner
