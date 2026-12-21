# Design

## The idea

You ask for a cohort and get the data right away, along with the **generator** that produced it: a
small, seeded Python script that the agent writes and fhir-synth runs. The agent brings the
reasoning. fhir-synth brings FHIR knowledge and a strict judge. No LLM runs inside fhir-synth.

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

Why the data comes with a generator:

- **Reproducible.** Same `n` and `seed` give the same bytes, so a bug found against the data can be replayed.
- **Reviewable.** A short script is easier to check than thousands of JSON resources.
- **Cheap at scale.** The model is involved once. 10 patients or 100,000 is the same script.
- **One model, one bill.** The agent you already use writes the code. There's no second LLM and no API key in the tool config.

## The contract

```python
def generate_resources(n: int = 10, seed: int = 0) -> list[dict]: ...
```

- `n` is the number of patients (or the top-level entity the request is about).
- All randomness comes from `random.Random(seed)` and a seeded Faker. IDs come from that RNG, and dates
  from a fixed anchor.
- Resources are written as plain FHIR JSON dicts; the runner validates each against its
  `fhir.resources` model.

## Components

| Component | Role |
|---|---|
| **Skills** | Markdown knowledge the agent reads: the `fhir-synth` meta-skill (workflow, contract, FHIR traps) plus domain skills (labs, meds, claims, SDOH, EMPI, ...) |
| **Spec** | Field names, types, cardinality and exact import paths for any resource type |
| **Runner** | The judge: checks, runs, checks determinism, repairs references, validates, runs any skill checks asked for |
| **Sandbox** | Where generator code runs |
| **Validation** | Model validity, reference integrity, offline terminology (required value sets, LOINC/SNOMED/NPI check digits, code formats), a timeline check (nothing before birth or after death), plausibility (values outside physiological limits, systolic below diastolic, sex- or age-impossible codes, an observation dated before its encounter), and clinical notes that contradict the coded data. US Core coverage and plausibility warnings are reported but advisory |
| **Output** | NDJSON, optional per-patient transaction Bundles, and `run.json` |
| **Surfaces** | MCP server, CLI, Python API, and an optional headless mode |

Every surface calls the same runner and returns the same report, so the MCP tool, the CLI and CI
all agree on what "ok" means.

## The runner

```mermaid
flowchart LR
    G["gen.py"] --> C["checks"] --> E["execute<br/>n, seed"] --> D["execute again<br/>same digest?"] --> V["repair refs<br/>validate"] --> S["skill checks<br/>if asked"] --> OK(["ok: true<br/>write run dir"])
    C & E & D & V & S -- fail --> F(["ok: false<br/>stage + problems"])
    F -. "agent fixes, reruns" .-> G
```

A failure reports the stage it stopped at and a list of problems, each written so the agent can fix
it without guessing: the line, what's wrong, and what to use instead. Determinism is enforced twice.
A static check catches the usual culprits (`uuid4()`, `datetime.now()`, the global `random`), and a
second execution with the same seed catches anything that slips through.

## Skills over MCP

Skills are plain folders with a `SKILL.md`, so they work everywhere:

- **MCP clients with the skills extension** ([SEP-2640](https://github.com/modelcontextprotocol/ext-skills))
  get `skills/list`, `skills/get` and `skill://` resources with content digests for caching.
- **Other MCP clients** use the `list_skills` and `get_skill` tools.
- **Agents without MCP** use `fhir-synth skills` on the command line.

## Sandboxing

The generator is code an LLM wrote. The default executor guards against accidents: a generator
that reaches for the filesystem, the network or an unlisted import fails instead of doing it.
It isn't a security boundary against a hostile author. Use `docker` for that.

| Executor | Trust | Isolation |
|---|---|---|
| `local` (default) | Everyday use, guards against accidents | AST interpreter with an import allowlist. No filesystem, network or subprocess. Not a security boundary |
| `docker` | Untrusted generators | No network, read-only filesystem, memory/CPU/PID limits, non-root |
| `process` | Reviewed scripts only | None, plain Python, fastest |

## Operability

- **Everything is a flag.** No environment variables configure fhir-synth. The one exception is
  headless mode, which reads the model provider's API key from its usual variable or a `.env` file.
- **Every run leaves a record.** `run.json` holds the stage, problems, counts, determinism result,
  code hash, `n`, `seed`, the generator's `ANCHOR` and duration, next to the exact `generator.py`
  that produced the data.
- **CI-friendly.** `fhir-synth run` exits non-zero on failure.
- **Optional headless mode.** `fhir-synth generate` runs the same loop with any LiteLLM model, for
  pipelines with no agent. It's an extra (`[llm]`), not part of the core.

## Limits

- Nothing checks the data against the request. The runner judges validity and consistency; whether
  the data has the mix or trajectory asked for is only measured by the eval, with hand-written
  checks. Model-written checks were tried and failed good data about half the time
  (`design/skill-checks.md`).
- Terminology checks are offline: they reject codes that can't be right, not real codes used for the
  wrong concept.
- Plausibility only covers the codes and units in its tables, and note checks match text; neither
  judges clinical correctness.
- US Core coverage is advisory.
- R4B and STU3; no R5.
