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


def test_configure_ol_llm_without_system_one(settings, mock_configure):
    """No System One server leaves system-one: models unconfigured"""
    settings.OL_LLM_SYSTEMONE_BASE_URL = ""
    settings.OL_LLM_SYSTEMONE_API_KEY = ""

    llm.configure_ol_llm()

    configured = mock_configure.call_args.args[0]
    assert configured.systemone_base_url is None
    assert configured.systemone_api_key is None


def test_configure_ol_llm_with_system_one(settings, mock_configure):
    """The System One server (e.g. a local Ollama) is passed to ol-llm"""
    settings.OL_LLM_SYSTEMONE_BASE_URL = "http://host.docker.internal:11434"
    settings.OL_LLM_SYSTEMONE_API_KEY = "key"

    llm.configure_ol_llm()

    configured = mock_configure.call_args.args[0]
    assert configured.systemone_base_url == "http://host.docker.internal:11434"
    assert configured.systemone_api_key == "key"


@pytest.mark.parametrize(
    "model",
    ["azure-decision:Decision-1.1", "system-one:some-local-model"],
)
def test_decision_use_case(settings, model):
    """Decision use cases take their model from OL_LLM_DECISION_MODEL"""
    settings.OL_LLM_DECISION_MODEL = model

    use_case = llm.decision_use_case("tag-resources", profile="request")

    assert use_case.app == llm.APP_NAME
    assert use_case.name == "tag-resources"
    assert use_case.profile == "request"
    assert use_case.model == model


def test_decision_use_case_builds_for_system_one(settings):
    """A system-one: decision model builds against the configured server"""
    settings.OL_LLM_DECISION_MODEL = "system-one:some-local-model"

    model = ol_llm.build_model(
        llm.decision_use_case("smoke"),
        settings=ol_llm.Settings(
            environment="ci", systemone_base_url="http://localhost:11434"
        ),
    )

    assert model.model_name == "some-local-model"
