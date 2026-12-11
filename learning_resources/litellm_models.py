"""
Workaround: model entries missing from the pinned litellm's bundled model list.

litellm 1.100.4 predates gpt-6-luna, so its output limit (get_max_tokens) and
prices (litellm.model_cost) are only known if litellm's fetch of its remote
model list succeeds when a process starts. The values are from litellm
1.103.11's bundled list. Import this module wherever litellm's model info is read.

Delete this module, its test and its two imports (content_summarizer.py,
converters/utils.py) once litellm is bumped to 1.112+, which has gpt-6-luna
built in. That bump waits on opik (through ol-llm), which caps litellm below
1.106; 1.103 to 1.111 import fastapi on every cache hit. See the litellm pin in
pyproject.toml.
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
}

litellm.register_model(
    {
        "azure/gpt-6-luna": {**GPT_6_LUNA, "litellm_provider": "azure"},
        "gpt-6-luna": {**GPT_6_LUNA, "litellm_provider": "openai"},
    }
)
