# fhir-synth eval

15 cases in `cases.yaml`. Each one has checkable expectations: exact patient count,
required resource types, and required codes. Every arm is scored the same way:

- **quality**: fhir-synth's own validation (model validity + reference integrity)
- **deterministic**: two runs with `seed=0` give identical output
- **adherence**: right patient count, types present, codes present

## Arms

**generate**: fhir-synth's headless LLM loop.

```bash
uv sync --all-extras
python eval/run_eval.py --arm generate --model deepseek/deepseek-chat
```

**host**: a coding agent (Claude Code, Codex, Cursor, ...) writes the generator using
only the CLI and skills. Give the agent this brief once per case, in a fresh session,
from a scratch directory:

> Use fhir-synth to write `eval/results/host/<case-id>/gen.py` for this request:
> "<prompt from cases.yaml>". Start with `fhir-synth skills fhir-synth`, and check your
> work with `fhir-synth run <path>`. Stop when it reports ok, after at most 4 runs.

Then score what the agents wrote:

```bash
python eval/run_eval.py --arm host --model <agent-and-model>
python eval/summarize.py
```

## Known limits

The suite saturates: valid, on-request data is the bar it measures. It doesn't measure
clinical realism (distributions, longitudinal consistency). `fhir.resources` checks types
but not value-set bindings, so `gender: "robot"` passes. Terminology validation is a gap.
