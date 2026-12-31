"""
Validate that our settings functions work
"""

import importlib
import os
import re
import sys
import tomllib
from unittest import mock

import pytest
from celery.schedules import crontab
from django.conf import settings
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.test import RequestFactory, TestCase

REQUIRED_SETTINGS = {
    "OPENSEARCH_URL": "http://localhost:9300/",
    "OPENSEARCH_INDEX": "some_index",
    "MAILGUN_SENDER_DOMAIN": "mailgun.fake.domain",
    "MAILGUN_KEY": "fake_mailgun_key",
    "MITOL_COOKIE_NAME": "cookie_monster",
    "MITOL_COOKIE_DOMAIN": "od.fake.domain",
    "MITOL_APP_BASE_URL": "http:localhost:8063/",
    "UNSUBSCRIBE_SECRET_KEY": "fake_unsubscribe_secret_key",  # pragma: allowlist-secret
    "WEBHOOK_SECRET": "fake_webhook_secret",  # pragma: allowlist-secret
}


S3_MEDIA_SETTINGS = {
    "MITOL_USE_S3": "True",
    "AWS_ACCESS_KEY_ID": "test123",
    "AWS_SECRET_ACCESS_KEY": "test456",
    "AWS_STORAGE_BUCKET_NAME": "test_bucket",
    "MEDIA_URL": "/media/",
}

# Env vars for an S3-compatible endpoint, and the storage option each becomes
S3_ENDPOINT_OPTIONS = {
    "AWS_S3_ENDPOINT_URL": "endpoint_url",
    "AWS_S3_ACCESS_KEY_ID": "access_key",
    "AWS_S3_SECRET_ACCESS_KEY": "secret_key",
    "AWS_S3_ADDRESSING_STYLE": "addressing_style",
}


class TestSettings(TestCase):
    """Validate that settings work as expected."""

    def tearDown(self):
        """Clean up after each test by reloading settings with base environment."""
        if hasattr(sys.modules["main.settings"], "STORAGES"):
            delattr(sys.modules["main.settings"], "STORAGES")
        clean_env = {**REQUIRED_SETTINGS, "MITOL_USE_S3": "False"}
        with mock.patch.dict("os.environ", clean_env, clear=True):
            importlib.reload(sys.modules["main.settings"])

    def reload_settings(self, module: str = "main.settings"):
        """
        Reload settings module with cleanup to restore it.

        Returns:
            dict: dictionary of the newly reloaded settings ``vars``
        """
        importlib.reload(sys.modules[module])
        # Restore settings to original settings after test
        self.addCleanup(importlib.reload, sys.modules[module])
        return vars(sys.modules[module])

    def test_s3_settings(self):
        """Verify that we enable and configure S3 with a variable"""
        # Unset, we don't do S3
        with mock.patch.dict(
            "os.environ",
            {**REQUIRED_SETTINGS, "MITOL_USE_S3": "False"},
            clear=True,
        ):
            settings_vars = self.reload_settings()
            storages = settings_vars.get("STORAGES", {})
            assert (
                storages.get("default", {}).get("BACKEND")
                != "storages.backends.s3boto3.S3Boto3Storage"
            )

        with pytest.raises(ImproperlyConfigured):  # noqa: SIM117
            with mock.patch.dict("os.environ", {"MITOL_USE_S3": "True"}, clear=True):
                self.reload_settings()

        # Verify it all works with it enabled and configured 'properly'
        with mock.patch.dict(
            "os.environ",
            {
                **REQUIRED_SETTINGS,
                "MITOL_USE_S3": "True",
                "AWS_ACCESS_KEY_ID": "1",
                "AWS_SECRET_ACCESS_KEY": "2",
                "AWS_STORAGE_BUCKET_NAME": "3",
            },
            clear=True,
        ):
            settings_vars = self.reload_settings()
            assert (
                settings_vars["STORAGES"]["default"]["BACKEND"]
                == "storages.backends.s3boto3.S3Boto3Storage"
            )

    def test_admin_settings(self):
        """Verify that we configure email with environment variable"""

        with mock.patch.dict(
            "os.environ",
            {**REQUIRED_SETTINGS, "MITOL_ADMIN_EMAIL": ""},
            clear=True,
        ):
            settings_vars = self.reload_settings()
            assert not settings_vars.get("ADMINS", False)

        test_admin_email = "cuddle_bunnies@example.com"
        with mock.patch.dict(
            "os.environ",
            {**REQUIRED_SETTINGS, "MITOL_ADMIN_EMAIL": test_admin_email},
            clear=True,
        ):
            settings_vars = self.reload_settings()
            assert (("Admins", test_admin_email),) == settings_vars["ADMINS"]
        # Manually set ADMIN to our test setting and verify e-mail
        # goes where we expect
        settings.ADMINS = (("Admins", test_admin_email),)
        mail.mail_admins("Test", "message")
        assert test_admin_email in mail.outbox[0].to

    def test_db_ssl_enable(self):
        """Verify that we can enable/disable database SSL with a var"""

        # Check default state is SSL on
        with mock.patch.dict("os.environ", REQUIRED_SETTINGS, clear=True):
            settings_vars = self.reload_settings()
            assert settings_vars["DATABASES"]["default"]["OPTIONS"] == {
                "sslmode": "require"
            }

        # Check enabling the setting explicitly
        with mock.patch.dict(
            "os.environ",
            {**REQUIRED_SETTINGS, "MITOL_DB_DISABLE_SSL": "True"},
            clear=True,
        ):
            settings_vars = self.reload_settings()
            assert settings_vars["DATABASES"]["default"]["OPTIONS"] == {}

        # Disable it
        with mock.patch.dict(
            "os.environ",
            {**REQUIRED_SETTINGS, "MITOL_DB_DISABLE_SSL": "False"},
            clear=True,
        ):
            settings_vars = self.reload_settings()
            assert settings_vars["DATABASES"]["default"]["OPTIONS"] == {
                "sslmode": "require"
            }

    def test_secure_proxy_ssl_header(self):
        """SECURE_PROXY_SSL_HEADER is set by default and removable with the env var"""

        with mock.patch.dict("os.environ", REQUIRED_SETTINGS, clear=True):
            settings_vars = self.reload_settings()
            assert settings_vars["SECURE_PROXY_SSL_HEADER"] == (
                "HTTP_X_FORWARDED_PROTO",
                "https",
            )

        # reload() doesn't remove attributes the gated-off module no longer sets
        delattr(sys.modules["main.settings"], "SECURE_PROXY_SSL_HEADER")
        with mock.patch.dict(
            "os.environ",
            {**REQUIRED_SETTINGS, "MITOL_SECURE_PROXY_SSL_HEADER": "False"},
            clear=True,
        ):
            settings_vars = self.reload_settings()
            assert "SECURE_PROXY_SSL_HEADER" not in settings_vars

    def test_session_cookie_secure(self):
        """SESSION_COOKIE_SECURE is on by default and can be turned off for local dev"""
        with mock.patch.dict("os.environ", REQUIRED_SETTINGS, clear=True):
            assert self.reload_settings()["SESSION_COOKIE_SECURE"] is True

        with mock.patch.dict(
            "os.environ",
            {**REQUIRED_SETTINGS, "SESSION_COOKIE_SECURE": "False"},
            clear=True,
        ):
            assert self.reload_settings()["SESSION_COOKIE_SECURE"] is False

    def test_x_forwarded_proto_makes_request_secure(self):
        """Only X-Forwarded-Proto: https marks a request as secure"""
        factory = RequestFactory()
        assert factory.get("/", HTTP_X_FORWARDED_PROTO="https").is_secure() is True
        assert factory.get("/", HTTP_X_FORWARDED_PROTO="http").is_secure() is False
        assert factory.get("/").is_secure() is False

    @pytest.mark.skip(
        reason="The version format does not yet match until the Concourse pipeline takes over from Doof"
    )
    def test_bump_my_version_format(self):
        """Verify VERSION is in sync with pyproject.toml and matches a version format."""
        with open("pyproject.toml", "rb") as f:  # noqa: PTH123
            pyproject = tomllib.load(f)
        version_pattern = pyproject["tool"]["bumpversion"]["parse"]
        package_version = pyproject["project"]["version"]
        assert package_version == settings.VERSION
        semver_pattern = r"[0-9]+\.[0-9]+\.[0-9]+"
        assert re.fullmatch(version_pattern, settings.VERSION) or re.fullmatch(
            semver_pattern, settings.VERSION
        ), f'VERSION "{settings.VERSION}" does not match calver or semver format'

    def test_required_settings(self):
        """
        Assert that an exception is raised if any of the required settings are missing
        """
        for key in REQUIRED_SETTINGS:
            required_settings = {**REQUIRED_SETTINGS}
            del required_settings[key]
            with (
                mock.patch.dict("os.environ", required_settings, clear=True),
                pytest.raises(ImproperlyConfigured),
            ):
                self.reload_settings()

    def test_webhook_secret_rejects_legacy_default(self):
        """
        Assert that an exception is raised if WEBHOOK_SECRET is explicitly
        set to the legacy hardcoded default, not just when it's unset
        """
        with (
            mock.patch.dict(
                "os.environ",
                {**REQUIRED_SETTINGS, "WEBHOOK_SECRET": "please-change-this"},
                clear=True,
            ),
            pytest.raises(ImproperlyConfigured),
        ):
            self.reload_settings()

    def test_server_side_cursors_disabled(self):
        """DISABLE_SERVER_SIDE_CURSORS should be true by default"""
        with mock.patch.dict("os.environ", REQUIRED_SETTINGS):
            settings_vars = self.reload_settings()
            assert (
                settings_vars["DEFAULT_DATABASE_CONFIG"]["DISABLE_SERVER_SIDE_CURSORS"]
                is True
            )

    def test_server_side_cursors_enabled(self):
        """DISABLE_SERVER_SIDE_CURSORS should be false if MITOL_DB_DISABLE_SS_CURSORS is false"""
        with mock.patch.dict(
            "os.environ",
            {**REQUIRED_SETTINGS, "MITOL_DB_DISABLE_SS_CURSORS": "False"},
        ):
            settings_vars = self.reload_settings()
            assert (
                settings_vars["DEFAULT_DATABASE_CONFIG"]["DISABLE_SERVER_SIDE_CURSORS"]
                is False
            )

    def test_cookie_tombstone_middleware_enabled(self):
        """Cookie tombstone middleware should be enabled when tombstones are configured."""
        with mock.patch.dict(
            "os.environ",
            {
                **REQUIRED_SETTINGS,
                "COOKIE_TOMBSTONES": (
                    '[{"name":"csrftoken","domain":".learn.mit.edu","path":"/"}]'
                ),
            },
            clear=True,
        ):
            settings_vars = self.reload_settings()
            assert (
                "main.middleware.cookie_tombstones.CookieTombstoneMiddleware"
                in (settings_vars["MIDDLEWARE"])
            )

    def test_cookie_tombstone_middleware_disabled(self):
        """Cookie tombstone middleware should be disabled when tombstones are unset."""
        with mock.patch.dict("os.environ", REQUIRED_SETTINGS, clear=True):
            settings_vars = self.reload_settings()
            assert (
                "main.middleware.cookie_tombstones.CookieTombstoneMiddleware"
                not in (settings_vars["MIDDLEWARE"])
            )

    def test_cookie_tombstone_middleware_ordering(self):
        """
        Cookie tombstone middleware should follow CachePolicyMiddleware.

        Response phases run bottom-up, so the deletion cookies it adds are only
        on the response in time for the cache policy if it is listed after the
        middleware deciding that policy. First in the stack -- the obvious
        placement -- it runs last instead, and an anonymous public response
        leaves carrying a Set-Cookie with no no-store.

        It still has the last word over SessionMiddleware and
        CsrfViewMiddleware, which are listed after it either way.
        """
        with mock.patch.dict(
            "os.environ",
            {
                **REQUIRED_SETTINGS,
                "COOKIE_TOMBSTONES": (
                    '[{"name":"csrftoken","domain":".learn.mit.edu","path":"/"}]'
                ),
            },
            clear=True,
        ):
            settings_vars = self.reload_settings()
            middleware = list(settings_vars["MIDDLEWARE"])

            tombstone = middleware.index(
                "main.middleware.cookie_tombstones.CookieTombstoneMiddleware"
            )
            assert (
                middleware.index("main.middleware.cache_policy.CachePolicyMiddleware")
                < tombstone
            )
            for cookie_setter in (
                "django.contrib.sessions.middleware.SessionMiddleware",
                "django.middleware.csrf.CsrfViewMiddleware",
            ):
                assert tombstone < middleware.index(cookie_setter)

    def test_celery_beat_disabled(self):
        """Test that we can disable celery beat with an env var"""
        with mock.patch.dict(
            "os.environ",
            {
                **REQUIRED_SETTINGS,
                "CELERY_BEAT_DISABLED": "True",
            },
            clear=True,
        ):
            settings_vars = self.reload_settings(module="main.settings_celery")
            assert settings_vars["CELERY_BEAT_DISABLED"] is True
            assert settings_vars["CELERY_BEAT_SCHEDULE"] == {}

    def test_celery_beat_enabled(self):
        """Test celery beat is enabled by default"""
        with mock.patch.dict(
            "os.environ",
            REQUIRED_SETTINGS,  # Don't set CELERY_DISABLE_BEAT - test default
            clear=True,
        ):
            settings_vars = self.reload_settings(module="main.settings_celery")
            assert settings_vars["CELERY_BEAT_DISABLED"] is False
            assert (
                "update_next-start-date-every-1-days"
                in settings_vars["CELERY_BEAT_SCHEDULE"]
            )

    def test_celery_result_expires_default(self):
        """Celery result expiry defaults to 1 hour"""
        with mock.patch.dict("os.environ", REQUIRED_SETTINGS, clear=True):
            settings_vars = self.reload_settings(module="main.settings_celery")
            assert settings_vars["CELERY_RESULT_EXPIRES"] == 60 * 60

    def test_celery_result_expires_override(self):
        """Celery result expiry is configurable via an env var"""
        with mock.patch.dict(
            "os.environ",
            {
                **REQUIRED_SETTINGS,
                "CELERY_RESULT_EXPIRES": "120",
            },
            clear=True,
        ):
            settings_vars = self.reload_settings(module="main.settings_celery")
            assert settings_vars["CELERY_RESULT_EXPIRES"] == 120

    def test_sweep_empty_ovs_playlists_beat_entry(self):
        """The OVS playlist sweep runs daily"""
        with mock.patch.dict("os.environ", REQUIRED_SETTINGS, clear=True):
            settings_vars = self.reload_settings(module="main.settings_celery")
            entry = settings_vars["CELERY_BEAT_SCHEDULE"][
                "sweep-empty-ovs-playlists-every-1-days"
            ]
            assert entry["task"] == "learning_resources.tasks.sweep_empty_ovs_playlists"
            assert entry["schedule"] == crontab(minute=45, hour=9)

    def test_ovs_playlist_sweep_unpublish_floor(self):
        """The sweep's floor defaults to 1 and is read from the environment"""
        with mock.patch.dict("os.environ", REQUIRED_SETTINGS, clear=True):
            settings_vars = self.reload_settings(module="main.settings_course_etl")
            assert settings_vars["OVS_PLAYLIST_SWEEP_UNPUBLISH_FLOOR"] == 1
        with mock.patch.dict(
            "os.environ",
            {**REQUIRED_SETTINGS, "OVS_PLAYLIST_SWEEP_UNPUBLISH_FLOOR": "3"},
            clear=True,
        ):
            settings_vars = self.reload_settings(module="main.settings_course_etl")
            assert settings_vars["OVS_PLAYLIST_SWEEP_UNPUBLISH_FLOOR"] == 3

    def test_program_certificates_beat_entry_absent_without_starrocks_host(self):
        """The certificate-sync beat entry isn't registered when StarRocks
        isn't configured, so it can't fail on every tick in an environment
        without warehouse connectivity.
        """
        with mock.patch.dict("os.environ", REQUIRED_SETTINGS, clear=True):
            settings_vars = self.reload_settings(module="main.settings_celery")
            assert (
                "warehouse-sync-program-certificates-every-1-days"
                not in settings_vars["CELERY_BEAT_SCHEDULE"]
            )

    def test_program_certificates_beat_entry_absent_with_only_starrocks_host(self):
        """STARROCKS_HOST alone isn't enough — _connect_starrocks also
        requires STARROCKS_USER, so gating on host alone would schedule a
        task that fails every run with ImproperlyConfigured.
        """
        with mock.patch.dict(
            "os.environ",
            {**REQUIRED_SETTINGS, "STARROCKS_HOST": "starrocks.example.com"},
            clear=True,
        ):
            settings_vars = self.reload_settings(module="main.settings_celery")
            assert (
                "warehouse-sync-program-certificates-every-1-days"
                not in settings_vars["CELERY_BEAT_SCHEDULE"]
            )

    def test_program_certificates_beat_entry_present_with_starrocks_configured(self):
        """The certificate-sync beat entry is registered once StarRocks is
        fully configured (host and user), pointing at
        profiles.tasks.SyncProgramCertificatesTask.
        """
        with mock.patch.dict(
            "os.environ",
            {
                **REQUIRED_SETTINGS,
                "STARROCKS_HOST": "starrocks.example.com",
                "STARROCKS_USER": "testuser",
            },
            clear=True,
        ):
            settings_vars = self.reload_settings(module="main.settings_celery")
            entry = settings_vars["CELERY_BEAT_SCHEDULE"][
                "warehouse-sync-program-certificates-every-1-days"
            ]
            assert entry["task"] == "profiles.tasks.SyncProgramCertificatesTask"
            assert entry["kwargs"] == {"full_refresh": True}

    def test_media_warehouse_sync_beat_entries_follow_starrocks_config(self):
        """The warehouse syncs are scheduled only when StarRocks is
        configured, as full refreshes.
        """
        names = {
            "warehouse-sync-podcasts-every-1-days": (
                "learning_resources.tasks.SyncPodcastsTask"
            ),
            "warehouse-sync-youtube-every-1-days": (
                "learning_resources.tasks.SyncYouTubeTask"
            ),
            "warehouse-sync-xpro-courses-every-1-days": (
                "learning_resources.tasks.SyncXproCoursesTask"
            ),
            "warehouse-sync-xpro-programs-every-1-days": (
                "learning_resources.tasks.SyncXproProgramsTask"
            ),
            "warehouse-sync-mitxonline-courses-every-1-days": (
                "learning_resources.tasks.SyncMITxOnlineCoursesTask"
            ),
            "warehouse-sync-mitxonline-programs-every-1-days": (
                "learning_resources.tasks.SyncMITxOnlineProgramsTask"
            ),
            "warehouse-sync-ocw-courses-every-1-days": (
                "learning_resources.tasks.SyncOCWCoursesTask"
            ),
            "warehouse-sync-xpro-content-files-every-1-days": (
                "learning_resources.tasks.SyncXproContentFilesTask"
            ),
            "warehouse-sync-ocw-content-files-every-1-days": (
                "learning_resources.tasks.SyncOCWContentFilesTask"
            ),
            "warehouse-sync-mitxonline-content-files-every-1-days": (
                "learning_resources.tasks.SyncMITxOnlineContentFilesTask"
            ),
            "warehouse-sync-canvas-content-files-every-1-days": (
                "learning_resources.tasks.SyncCanvasContentFilesTask"
            ),
            "warehouse-sync-medium-mit-news-every-1-days": (
                "news_events.tasks.SyncMediumMITNewsTask"
            ),
            "warehouse-sync-mitpe-news-every-1-days": (
                "news_events.tasks.SyncMITPENewsTask"
            ),
            "warehouse-sync-ol-events-every-1-days": (
                "news_events.tasks.SyncOLEventsTask"
            ),
            "warehouse-sync-mitpe-events-every-1-days": (
                "news_events.tasks.SyncMITPEEventsTask"
            ),
            "warehouse-sync-view-counts-every-3-hours": (
                "learning_resources.tasks.SyncViewCountsTask"
            ),
        }
        with mock.patch.dict("os.environ", REQUIRED_SETTINGS, clear=True):
            settings_vars = self.reload_settings(module="main.settings_celery")
            assert not names.keys() & settings_vars["CELERY_BEAT_SCHEDULE"].keys()

        with mock.patch.dict(
            "os.environ",
            {
                **REQUIRED_SETTINGS,
                "STARROCKS_HOST": "starrocks.example.com",
                "STARROCKS_USER": "testuser",
            },
            clear=True,
        ):
            schedule = self.reload_settings(module="main.settings_celery")[
                "CELERY_BEAT_SCHEDULE"
            ]
            for name, task in names.items():
                assert schedule[name]["task"] == task
                assert schedule[name]["kwargs"] == {"full_refresh": True}

    def test_credential_metadata_beat_entry(self):
        """
        The credential metadata sweep is scheduled, and fills gaps only.

        An overwriting sweep regenerates the whole MITx Online catalogue at
        full LLM cost every day, so `overwrite` being False here is the thing
        worth pinning. No `resource_types`, so the sweep covers every type
        credential metadata is generated for.
        """
        with mock.patch.dict("os.environ", REQUIRED_SETTINGS, clear=True):
            settings_vars = self.reload_settings(module="main.settings_celery")
            entry = settings_vars["CELERY_BEAT_SCHEDULE"][
                "generate-credential-metadata-every-1-days"
            ]
            assert (
                entry["task"]
                == "learning_resources.tasks.generate_all_credential_metadata"
            )
            assert entry["kwargs"] == {"overwrite": False}

    def _assert_s3_storage_config(
        self,
        storages_dict,
        use_s3,
        custom_domain=None,
        s3_prefix=None,
        endpoint_options=None,
    ):
        """
        Validate STORAGES configuration.

        Args:
            storages_dict: The STORAGES dict from settings (None if MITOL_USE_S3 is False)
            use_s3: Whether S3 is enabled
            custom_domain: Expected custom domain value
            s3_prefix: Expected S3 prefix value
            endpoint_options: Expected S3-compatible endpoint options, keyed by
                option name; any option left out is expected to be absent
        """
        if not use_s3:
            # When S3 is disabled, STORAGES may not be defined or should not use S3 backend
            if storages_dict:
                assert storages_dict.get("default", {}).get("BACKEND") != (
                    "storages.backends.s3boto3.S3Boto3Storage"
                )
        else:
            # When S3 is enabled, verify the backend
            assert storages_dict["default"]["BACKEND"] == (
                "storages.backends.s3boto3.S3Boto3Storage"
            )
            assert storages_dict["staticfiles"]["BACKEND"] == (
                "django.contrib.staticfiles.storage.StaticFilesStorage"
            )

            # Verify OPTIONS are set correctly based on custom_domain and s3_prefix
            options = storages_dict["default"].get("OPTIONS", {})

            if custom_domain:
                assert options.get("custom_domain") == custom_domain
            else:
                assert "custom_domain" not in options

            if s3_prefix:
                assert options.get("location") == s3_prefix
            else:
                assert "location" not in options

            # An endpoint option is passed through only when its env var is set
            endpoint_options = endpoint_options or {}
            for option in S3_ENDPOINT_OPTIONS.values():
                if option in endpoint_options:
                    assert options.get(option) == endpoint_options[option]
                else:
                    assert option not in options

            # With nothing configured, OPTIONS should be empty or absent
            if not custom_domain and not s3_prefix and not endpoint_options:
                assert not options

    def test_s3_credential_validation(self):
        """A complete pair of credentials and a bucket are enough to start"""
        s3_base = {**REQUIRED_SETTINGS, "MITOL_USE_S3": "True"}
        legacy_pair = {
            "AWS_ACCESS_KEY_ID": "aws123",
            "AWS_SECRET_ACCESS_KEY": "aws456",
        }
        storage_pair = {
            "AWS_S3_ACCESS_KEY_ID": "rustfs123",
            "AWS_S3_SECRET_ACCESS_KEY": "rustfs456",
        }
        bucket = {"AWS_STORAGE_BUCKET_NAME": "test_bucket"}

        test_cases = [
            ("legacy pair and bucket", {**legacy_pair, **bucket}, False),
            (
                "storage pair and bucket, no legacy pair",
                {**storage_pair, **bucket},
                False,
            ),
            ("both pairs and bucket", {**legacy_pair, **storage_pair, **bucket}, False),
            ("storage pair but no bucket", storage_pair, True),
            ("legacy pair but no bucket", legacy_pair, True),
            ("bucket but no credentials", bucket, True),
            (
                "storage key id without its secret",
                {"AWS_S3_ACCESS_KEY_ID": "rustfs123", **bucket},
                True,
            ),
            (
                "storage secret without its key id, legacy pair complete",
                {"AWS_S3_SECRET_ACCESS_KEY": "rustfs456", **legacy_pair, **bucket},
                True,
            ),
        ]

        for name, env_vars, raises in test_cases:
            with (
                self.subTest(name),
                mock.patch.dict("os.environ", {**s3_base, **env_vars}, clear=True),
            ):
                if raises:
                    with pytest.raises(ImproperlyConfigured):
                        self.reload_settings()
                else:
                    settings_vars = self.reload_settings()
                    assert settings_vars["STORAGES"]["default"]["BACKEND"] == (
                        "storages.backends.s3boto3.S3Boto3Storage"
                    )

    def test_storages_configuration_with_s3_disabled(self):
        """Verify STORAGES is not configured for S3 when MITOL_USE_S3 is False"""
        with mock.patch.dict(
            "os.environ",
            {**REQUIRED_SETTINGS, "MITOL_USE_S3": "False"},
            clear=True,
        ):
            settings_vars = self.reload_settings()
            self._assert_s3_storage_config(
                storages_dict=settings_vars.get("STORAGES", {}),
                use_s3=False,
            )

    def test_storages_configuration_combinations(self):
        """Test STORAGES configuration with all combinations of AWS_S3_CUSTOM_DOMAIN and AWS_S3_PREFIX"""
        test_cases = [
            {
                "name": "S3 enabled, no custom domain, no prefix",
                "custom_domain": None,
                "s3_prefix": None,
            },
            {
                "name": "S3 enabled, custom domain set, no prefix",
                "custom_domain": "cdn.example.com",
                "s3_prefix": None,
            },
            {
                "name": "S3 enabled, no custom domain, prefix set",
                "custom_domain": None,
                "s3_prefix": "media/uploads",
            },
            {
                "name": "S3 enabled, custom domain and prefix both set",
                "custom_domain": "cdn.example.com",
                "s3_prefix": "media/uploads",
            },
            {
                "name": "S3 enabled, S3-compatible endpoint set",
                "custom_domain": None,
                "s3_prefix": None,
                "endpoint_env": {
                    "AWS_S3_ENDPOINT_URL": "https://s3.mit.test",
                    "AWS_S3_ACCESS_KEY_ID": "rustfs123",
                    "AWS_S3_SECRET_ACCESS_KEY": "rustfs456",
                    "AWS_S3_ADDRESSING_STYLE": "path",
                },
            },
            {
                "name": "S3 enabled, S3-compatible endpoint vars empty",
                "custom_domain": None,
                "s3_prefix": None,
                "endpoint_env": dict.fromkeys(S3_ENDPOINT_OPTIONS, ""),
            },
            {
                "name": "S3 enabled, endpoint URL only, alongside domain and prefix",
                "custom_domain": "cdn.example.com",
                "s3_prefix": "media/uploads",
                "endpoint_env": {"AWS_S3_ENDPOINT_URL": "https://s3.mit.test"},
            },
        ]

        for test_case in test_cases:
            with self.subTest(test_case["name"]):
                env_vars = {**REQUIRED_SETTINGS, **S3_MEDIA_SETTINGS}

                # Only add env vars if they have values (simulating None/unset)
                if test_case["custom_domain"]:
                    env_vars["AWS_S3_CUSTOM_DOMAIN"] = test_case["custom_domain"]

                if test_case["s3_prefix"]:
                    env_vars["AWS_S3_PREFIX"] = test_case["s3_prefix"]

                endpoint_env = test_case.get("endpoint_env", {})
                env_vars.update(endpoint_env)

                with mock.patch.dict("os.environ", env_vars, clear=True):
                    settings_vars = self.reload_settings()
                    self._assert_s3_storage_config(
                        storages_dict=settings_vars["STORAGES"],
                        use_s3=True,
                        custom_domain=test_case["custom_domain"],
                        s3_prefix=test_case["s3_prefix"],
                        endpoint_options={
                            S3_ENDPOINT_OPTIONS[env_name]: value
                            for env_name, value in endpoint_env.items()
                            if value
                        },
                    )


@pytest.mark.parametrize("name", ["OPIK_SENTRY_ENABLE", "OPIK_ANALYTICS_ENABLE"])
def test_opik_reporting_disabled(name):
    """The Opik SDK's Sentry client and Comet analytics stay off unless set"""
    from opik.config import OpikConfig

    with mock.patch.dict("os.environ", REQUIRED_SETTINGS, clear=True):
        importlib.reload(sys.modules["main.settings"])
        assert os.environ[name] == "false"
        config = OpikConfig()
        assert config.sentry_enable is False
        assert config.analytics_enable is False

    with mock.patch.dict("os.environ", {**REQUIRED_SETTINGS, name: "true"}, clear=True):
        importlib.reload(sys.modules["main.settings"])
        assert os.environ[name] == "true"

    importlib.reload(sys.modules["main.settings"])


@pytest.mark.parametrize("name", ["o200k_base", "cl100k_base"])
def test_tiktoken_encodings_load_without_download(name):
    """Settings point tiktoken at encodings litellm bundles, so none download"""
    import tiktoken
    import tiktoken.load
    import tiktoken.registry

    with (
        mock.patch.dict("os.environ", REQUIRED_SETTINGS, clear=True),
        mock.patch.dict(tiktoken.registry.ENCODINGS, clear=True),
        mock.patch.object(tiktoken.load, "read_file", side_effect=AssertionError),
    ):
        importlib.reload(sys.modules["main.settings"])
        assert tiktoken.get_encoding(name).encode("hello world")

    importlib.reload(sys.modules["main.settings"])
