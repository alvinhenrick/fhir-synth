# fhir-synth eval

28 cases in `cases.yaml`, built on [Pydantic Evals](https://ai.pydantic.dev/evals/): each case
is a `Case`, the arm is the task, and the scores are evaluators.

- **valid**: the run passes fhir-synth's own validation: models, references, terminology,
  timeline, plausibility and note consistency
- **deterministic**: two runs with the same seed give the same output
- **adherence**: right patient count, requested resource types, requested codes
- **realism**: the data behaves like the request: prevalence within range, per-patient
  trajectories, nothing before birth or after death, requested missing data and duplicates
  (`realism.py`; `temporal` runs on every case)
- **scales**: the same generator rerun bigger still passes. The code is the product, so it
  has to keep working when you ask it for more.
- **fidelity**: on cases that leave things unspecified, the n=1,000 rerun matches real-world
  references: Census age × sex mix, NHIS diagnosed prevalence by age band, NHANES HbA1c
  control (`fidelity.py`, `reference.yaml`). Gaps count only beyond 3 standard errors.
- **notes**: on clinical-note cases, the notes agree with the coded data, mention the
  encounter's conditions and medications, carry a complete answer key, and don't all read
  the same (`notes.py`).
- **story**: on the patient-story case, the run passes the package's `story` check: one
  placeholder Patient, no Person, full dates on or before `ANCHOR`, the name only in
  Patient.name, ids only as ids and references, nothing empty. Scored at the requested n,
  whether or not `generate` chose the patient-story skill.
- **plausible** (optional, `--judge MODEL`): an LLM judge reads one sampled patient per case.
  It's advisory only: judges drift, so it never gates anything.

Every value in `reference.yaml` cites the source it was read from. A number that hasn't
been read in a primary source goes under `unverified`, where it's reported but not scored.

## Arms

**generate**: fhir-synth's headless LLM loop.

```bash
uv sync --all-extras --group eval
python eval/run_eval.py --arm generate --model deepseek/deepseek-chat
```

Each case runs 3 times (`--repeat 3`, the default), because the model writes a different
generator every time and one run hides that. A run *passes* when every gate does: valid,
deterministic, adherence and realism 1.0, holds at scale, and fidelity, notes and story 1.0
where the case has them. `summarize.py` reports runs passed and the cases that passed every run.
Each run's generator is kept as `results/generate/<case>/gen-<k>.py`.

**host**: a coding agent (Claude Code, Codex, Cursor, ...) writes the generator using
only the CLI and skills. Give the agent this brief once per case, in a fresh session,
from a scratch directory:

> Use fhir-synth to write `eval/results/host/<case-id>/gen.py` for this request:
> "<prompt from cases.yaml>". Start with `fhir-synth skills fhir-synth`, and check your
> work with `fhir-synth run <path>`. Stop when it reports ok, after at most 4 runs.

Then score what the agents wrote. Each gen.py is scored once, since rescoring a file gives
the same result; measuring the host arm's variance means briefing fresh agents again.

```bash
python eval/run_eval.py --arm host --model <agent-and-model>
python eval/summarize.py
```

## Contract experiment

`contract_experiment.py` asks whether a model can write a case's checks from the prompt alone,
and scores the kept generators with both sets. It doesn't gate anything; the result (no, not
yet) is in `design/skill-checks.md`.

## Known limits

Terminology checks reject codes that can't be right, not real codes used for the wrong
concept; per-case `codes` cover that for the codes each prompt asks for. Realism checks are
coarse by design (ranges, not distributions) so they don't punish reasonable choices.
