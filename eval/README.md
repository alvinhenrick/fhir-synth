# fhir-synth eval

21 cases in `cases.yaml`, scored on four axes:

- **ok**: the run passes fhir-synth's own validation: models, references, terminology
- **adherence**: right patient count, requested resource types, requested codes
- **realism**: the data behaves like the request: prevalence within range, per-patient
  trajectories, nothing before birth or after death, requested missing data and duplicates
  (`realism.py`; `temporal` runs on every case)
- **scale**: the same generator rerun at n=500 still passes. The code is the product, so it
  has to keep working when you ask it for more.

Determinism is checked on every run.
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

Terminology checks reject codes that can't be right, not real codes used for the wrong
concept; per-case `codes` cover that for the codes each prompt asks for. Realism checks are
coarse by design (ranges, not distributions) so they don't punish reasonable choices.
