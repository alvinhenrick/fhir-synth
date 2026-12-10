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
- **Typed.** Resources are built with [`fhir.resources`](https://github.com/nazrulworld/fhir.resources) models, so a wrong field fails while the generator runs.

## Where to go next

- [Getting started](getting-started.md): connect Claude Code, Codex, VS Code, Cursor or PyCharm.
- [Generators](guide/generators.md): the contract, `fhir-synth run`, output, sandboxing.
- [MCP server](guide/mcp.md): tools and the skills extension.
- [Skills](guide/skills.md): what ships, and how to write your own.
