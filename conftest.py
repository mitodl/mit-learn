"""Project conftest"""

# pylint: disable=wildcard-import, unused-wildcard-import

import pytest
from django.core import mail

from fixtures.aws import *  # noqa: F403
from fixtures.common import *  # noqa: F403
from fixtures.opensearch import *  # noqa: F403
from fixtures.users import *  # noqa: F403
from main.exceptions import DoNotUseRequestException


@pytest.fixture(autouse=True)
def prevent_requests(mocker, request):
    """Patch requests to error on request by default"""
    if "mocked_responses" in request.fixturenames:
        return
    mocker.patch(
        "requests.sessions.Session.request",
        autospec=True,
        side_effect=DoNotUseRequestException,
    )


@pytest.fixture(autouse=True)
def _use_locmem_notification_email_backend(settings):
    settings.NOTIFICATION_EMAIL_BACKEND = (
        "django.core.mail.backends.locmem.EmailBackend"
    )


@pytest.fixture(autouse=True)
def _clear_mail_outbox():
    mail.outbox = []


@pytest.fixture(autouse=True)
def _use_dummy_redis_cache_backend(settings):
    new_cache_settings = settings.CACHES.copy()
    new_cache_settings["redis"] = {
        # a DummyCache whose lock() always acquires
        "BACKEND": "main.test_utils.LockingDummyCache",
    }
    settings.CACHES = new_cache_settings


@pytest.fixture(autouse=True)
def _disable_gateway_middleware(settings):
    """
    Let client.force_login() sessions through without an X-Userinfo header.

    ApisixUserMiddleware otherwise ends a session whose request has no header.
    authentication/gateway_test.py turns it back on.
    """
    settings.MITOL_APIGATEWAY_DISABLE_MIDDLEWARE = True
