# Headless mode

For a pipeline with no agent in the loop, `fhir-synth generate` writes the generator itself
with any [LiteLLM](https://docs.litellm.ai/docs/providers) model.

```bash
uv tool install "git+https://github.com/alvinhenrick/fhir-synth[llm]"

fhir-synth generate "5 patients with asthma and an albuterol prescription" \
  --model anthropic/claude-sonnet-4-5 -n 5 --seed 0 --out runs/asthma
```

What it does:

1. Asks the model to pick up to four relevant skills from the catalog.
2. Builds a system prompt from the `fhir-synth` skill, its references, the chosen skills,
   and the spec for their resource types.
3. Writes a generator, runs it through the same pipeline as `fhir-synth run`, and feeds
   any problems back. It stops when the run is ok or after `--max-attempts` (default 3).

The run directory gets `prompt.txt` too.

## Models and keys

The model string is LiteLLM's: `openai/gpt-5`, `anthropic/claude-sonnet-4-5`,
`bedrock/<model-id>`, `vertex_ai/gemini-2.5-pro`, `ollama/qwen3-coder`, `deepseek/deepseek-chat`.
Keys come from each provider's usual environment variables. A `.env` file in the working
directory is loaded.

## Python

```python
from fhir_synth.generate import generate

result = generate("3 patients with CKD stage 3", model="deepseek/deepseek-chat", n=3)
result.code, result.report.ok, result.attempts, result.skills
```
