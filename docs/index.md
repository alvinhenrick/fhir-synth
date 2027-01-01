# fhir-synth

Synthetic FHIR test data you can describe in a sentence and reproduce byte for byte.

Ask for a cohort and you get two things: the FHIR data, validated and ready to load, and the
small Python generator that produced it. Your coding agent writes the generator. fhir-synth gives
it the FHIR knowledge to write it well, then checks, runs and validates it. Keep the generator:
rerun it with a different `n` or `seed` whenever you need more data, without the agent.

```mermaid
flowchart TB
    U(["You: '20 patients with CKD stage 3, eGFR and creatinine over 2 years'"])
    A["Your coding agent<br/>Claude Code, Codex, Cursor, PyCharm"]
    F["fhir-synth (MCP or CLI, no LLM)<br/>skills · FHIR spec · run_generator"]
    O[("runs/&lt;name&gt;/<br/>generator.py · resources.ndjson · run.json")]
    U --> A
    A -- "1 · read skills + spec" --> F
    A -- "2 · run gen.py" --> F
    F -- "problems + fixes" --> A
    F -- "3 · ok" --> O
    O -. "rerun at any n, seed — no agent" .-> F
```

No LLM runs inside fhir-synth unless you ask for one ([headless mode](guide/headless.md)).

## Why the data comes with a generator

- **Reproducible.** Same `n` and `seed` give the same bytes. Bugs found against the data can be replayed.
- **Reviewable.** A 150-line script is easier to check than 10,000 JSON resources.
- **Cheap at scale.** The LLM is involved once. Going from 10 patients to 10,000 is a rerun.
- **Validated.** Every resource is checked against its [`fhir.resources`](https://github.com/nazrulworld/fhir.resources) model, and every bad field is reported with its path.

## How well does it work?

The repo's [`eval/`](https://github.com/alvinhenrick/fhir-synth/tree/main/eval) has 31 cases
with checkable expectations: diabetes labs, Medicare claims, pediatric immunizations,
longitudinal COPD, care teams, clinical notes with an answer key, patient stories (diabetes,
pregnancy, a child's asthma flare, a heart failure admission) to load onto an existing patient, and population mixes scored
against published prevalence and lab-control figures. A run passes only if it's valid,
deterministic, on request, clinically consistent (ages, event order, trajectories), holds up
at 500–1,000 patients, and, where the case has them, matches the population figures and has
notes that agree with the coded data.

- **A coding agent with the skills** (Claude Sonnet in Claude Code, over MCP, 3 runs per case):
  93 of 93 runs pass on 31 cases, as of the 200-patient rerun in `run_generator` (December 31,
  2026). Before that rerun it was 91 of 93.
- **The headless loop** (DeepSeek, 3 runs per case): under the patient-level checks added
  in 2.9, 70 of 84 runs pass (83%) as of 2.12.0, with 17 of 28 cases passing all three.
  Fixed counts and clinical notes fail most often.

[Evaluation](evaluation.md) covers what each check means, how to rerun it, and what the
numbers don't tell you.

## Where to go next

- [Getting started](getting-started.md): connect Claude Code, Codex, VS Code, Cursor or PyCharm, or try the example generator.
- [Generators](guide/generators.md): the contract, `fhir-synth run`, the checks, output, sandboxing.
- [MCP server](guide/mcp.md): tools and the skills extension.
- [Skills](guide/skills.md): what ships, and how to write your own.
- [Metadata](guide/metadata.md): stamp security labels, tags and `source` on every resource.
- [Headless mode](guide/headless.md): let fhir-synth call a model itself, for pipelines with no agent.
- [Python API](guide/python.md): the same runner from your own code.
