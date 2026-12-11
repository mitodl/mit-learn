"""Tests for main.llm"""

import ol_llm
import pytest

from main import llm


@pytest.fixture
def mock_configure(mocker):
    """Mock ol-llm's process-wide configuration and run configure_ol_llm afresh"""
    llm.configure_ol_llm.cache_clear()
    mocker.patch.object(ol_llm, "configure_tracing")
    yield mocker.patch.object(ol_llm, "configure")
    llm.configure_ol_llm.cache_clear()


def test_configure_ol_llm_without_azure(settings, mocker, mock_configure):
    """No Azure endpoint means no Azure credential is built"""
    settings.OL_LLM_ENVIRONMENT = "ci"
    settings.OL_LLM_AZURE_DECISION_ENDPOINT = ""
    settings.AZURE_OPENAI_ENDPOINT = ""
    token_provider = mocker.patch("main.llm.azure_ad_token_provider")

    llm.configure_ol_llm()

    configured = mock_configure.call_args.args[0]
    assert configured.environment == "ci"
    assert configured.azure_decision_endpoint is None
    assert configured.azure_ad_token_provider is None
    token_provider.assert_not_called()


def test_configure_ol_llm_with_decision_endpoint(settings, mocker, mock_configure):
    """The decision endpoint is passed with the Entra token provider"""
    endpoint = "https://ol-decision-mitlearn-ci.cognitiveservices.azure.com/"
    settings.OL_LLM_AZURE_DECISION_ENDPOINT = endpoint

    def provider():
        return "token"

    mocker.patch("main.llm.azure_ad_token_provider", return_value=provider)

    llm.configure_ol_llm()

    configured = mock_configure.call_args.args[0]
    assert configured.azure_decision_endpoint == endpoint
    assert configured.azure_ad_token_provider is provider


def test_configure_ol_llm_with_only_azure_openai(settings, mocker, mock_configure):
    """ol-llm's own azure: models get the token provider without a decision endpoint"""
    settings.OL_LLM_AZURE_DECISION_ENDPOINT = ""
    settings.AZURE_OPENAI_ENDPOINT = "https://ol-openai-mitlearn-ci.openai.azure.com/"

    def provider():
        return "token"

    mocker.patch("main.llm.azure_ad_token_provider", return_value=provider)

    llm.configure_ol_llm()

    configured = mock_configure.call_args.args[0]
    assert configured.azure_decision_endpoint is None
    assert configured.azure_ad_token_provider is provider
