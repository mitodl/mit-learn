"""Tests for the model entries registered with litellm"""

import importlib

import litellm
import pytest
from litellm.litellm_core_utils.get_model_cost_map import GetModelCostMap

from learning_resources import litellm_models


@pytest.mark.parametrize("model", ["azure/gpt-6-luna", "gpt-6-luna"])
def test_gpt_6_luna_without_remote_model_list(mocker, model):
    """gpt-6-luna's limits and prices resolve from litellm's bundled list alone"""
    mocker.patch.object(
        litellm, "model_cost", GetModelCostMap.load_local_model_cost_map()
    )
    importlib.reload(litellm_models)

    assert litellm.get_max_tokens(model) == 128000
    assert litellm.model_cost[model]["input_cost_per_token"] > 0
    assert litellm.model_cost[model]["supports_tool_choice"] is True
