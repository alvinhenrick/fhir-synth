# fhir-synth eval

31 cases in `cases.yaml`, built on [Pydantic Evals](https://ai.pydantic.dev/evals/): each case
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
- **story**: on the patient-story cases, the run passes the package's `story` check: one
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

**host**: a coding agent writes the generator over MCP. `run_host.py` starts one fresh
`claude -p` session per run, in a scratch directory, with only the fhir-synth MCP server and
Read/Write/Edit, and without your settings or CLAUDE.md. Each gets this brief:

> Use the fhir-synth MCP tools to write `gen.py` for this request: "<prompt from cases.yaml>".
> Start with get_skill("fhir-synth"), and check your work with run_generator(path="gen.py").
> Stop when it reports ok, after at most 4 runs.

It needs `claude` signed in (`claude auth login`). The generator is saved as
`results/host/<case>/gen-<k>.py`, and one line per session goes to `results/host/sessions.jsonl`:
seconds, turns, cost, and the tools it called. Rerunning skips runs already saved, so an
interrupted run picks up where it stopped. Then score what the agents wrote:

```bash
python eval/run_host.py --model sonnet          # 3 sessions per case; --only CASE ... for some
python eval/run_eval.py --arm host --model claude-code-sonnet-mcp
python eval/summarize.py
```

For another agent, brief it the same way and save its generators as `gen-<k>.py`; a lone
`gen.py` counts as run 1.

## Contract experiment

`contract_experiment.py` asks whether a model can write a case's checks from the prompt alone,
and scores the kept generators with both sets. It doesn't gate anything; the result (no, not
yet) is in `design/skill-checks.md`.

## Known limits

Terminology checks reject codes that can't be right, not real codes used for the wrong
concept; per-case `codes` cover that for the codes each prompt asks for. Realism checks are
coarse by design (ranges, not distributions) so they don't punish reasonable choices.
