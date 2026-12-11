"""
Workaround for the litellm pin in pyproject.toml: 1.100.4 doesn't know
gpt-6-luna unless its model list download succeeds. Values are from 1.103.11.
Delete this module, its test and its two imports when the pin moves to 1.112+.
"""

import litellm

# Same limits and prices on Azure and OpenAI. RC and production use
# azure/gpt-6-luna; plain gpt-6-luna is for local testing with an OpenAI key.
GPT_6_LUNA = {
    "mode": "chat",
    "max_tokens": 128000,
    "max_input_tokens": 922000,
    "max_output_tokens": 128000,
    "input_cost_per_token": 1e-07,
    "output_cost_per_token": 5e-07,
    "cache_read_input_token_cost": 1e-08,
    # without it, drop_params drops tool_choice from claim extraction's calls
    "supports_tool_choice": True,
}

litellm.register_model(
    {
        "azure/gpt-6-luna": {**GPT_6_LUNA, "litellm_provider": "azure"},
        "gpt-6-luna": {**GPT_6_LUNA, "litellm_provider": "openai"},
    }
)
