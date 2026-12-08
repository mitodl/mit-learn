"""ol-llm configuration shared by mit-learn's LLM call sites."""

from functools import cache

import ol_llm
from django.conf import settings

from main.azure_openai import azure_ad_token_provider


@cache
def configure_ol_llm() -> None:
    """
    Configure ol-llm for this process, once.

    Import this module only where ol-llm is used: importing ol_llm loads opik,
    which main/boot_imports_test.py keeps off the boot path. Call it before any
    ol-llm model call: without it ol-llm falls back to Settings.from_env(), which
    has no Azure token provider.
    """
    decision_endpoint = settings.OL_LLM_AZURE_DECISION_ENDPOINT or None
    ol_llm.configure(
        ol_llm.Settings(
            environment=settings.OL_LLM_ENVIRONMENT,
            azure_decision_endpoint=decision_endpoint,
            # ol-llm's own azure: and azure-decision: models authenticate with it.
            # Built only when either Azure endpoint is configured, so local and CI
            # runs without Azure never construct a credential.
            azure_ad_token_provider=azure_ad_token_provider()
            if decision_endpoint or settings.AZURE_OPENAI_ENDPOINT
            else None,
        )
    )
    ol_llm.configure_tracing(
        None if settings.OPIK_URL_OVERRIDE else ol_llm.TracingConfig(enabled=False)
    )
