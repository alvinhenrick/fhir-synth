# Generators

## The contract

A generator is a Python file with one top-level function:

```python
from datetime import datetime, timedelta, timezone
import random
import uuid

from faker import Faker

ANCHOR = datetime(2025, 1, 1, tzinfo=timezone.utc)


def generate_resources(n: int = 10, seed: int = 0) -> list[dict]:
    rng = random.Random(seed)
    fake = Faker()
    fake.seed_instance(seed)

    def new_id() -> str:
        return str(uuid.UUID(int=rng.getrandbits(128), version=4))

    resources: list[dict] = []
    for _ in range(n):
        resources.append(
            {"resourceType": "Patient", "id": new_id(), "gender": rng.choice(["male", "female"])}
        )
    return resources
```

Rules:

- `n` is the number of patients (or the top-level entity the request is about).
- Same `n` and `seed` must give identical output. Use `rng` and `fake` only, never the
  global `random`, `uuid4()`, `datetime.now()`, `date.today()` or Faker's relative-date
  helpers. Derive dates from a fixed `ANCHOR`.
- Return plain FHIR JSON dicts. fhir-synth validates each against its `fhir.resources` model
  after the run and reports every bad field with its path. Model objects still work if you
  `.model_dump(exclude_none=True, mode="json")` them, but they stop at the first bad field.

The full guidance the agent reads, including FHIR field-name traps and the sandbox import
list, is the built-in `fhir-synth` skill: `fhir-synth skills fhir-synth`.

## `fhir-synth run`

```bash
fhir-synth run gen.py [-n N] [--seed S] [-v R4B|STU3] [-e local|docker|process]
                      [--out DIR] [--bundles] [--meta meta.yaml]
                      [--no-determinism-check] [--timeout SECONDS]
                      [--check NAME ...] [--probe-n N]
```

The pipeline, and the `stage` a failure reports:

```mermaid
flowchart LR
    G["gen.py"] --> C["checks"] --> E["execute<br/>n, seed"] --> D["execute again<br/>same digest?"] --> V["repair refs<br/>validate"] --> S["skill checks<br/>if asked"] --> P["rerun at 200<br/>seed + 1"] --> OK(["ok: true<br/>write run dir"])
    C & E & D & V & S & P -- fail --> F(["ok: false<br/>stage + problems"])
    F -. "agent fixes, reruns" .-> G
```

| Stage | What happens |
|---|---|
| `checks` | Parse; require `generate_resources(n, seed)`; flag non-deterministic calls, bad `fhir.resources` import paths, and `helper(new_id())` where `helper` calls its `new_id` parameter, each with a fix |
| `execute` | Run in the chosen executor with `n` and `seed` |
| `determinism` | Run again; fail if the output digest differs |
| `validate` | Repair dangling references; validate every resource against its model, reference integrity, the offline terminology checks, the timeline check, the plausibility checks and the note checks. US Core gaps and plausibility warnings are reported but don't fail the run |
| `skill checks` | Only with `--check`: the named checks of the skills the generator follows, e.g. `--check notes` for clinical-notes (every note has an encounter and an answer key, and mentions what was recorded at its visit). See [skill checks](skills.md#checks) |
| rerun | A run below `--probe-n` patients (default 200) that passed runs again at that size with `seed + 1`, without the determinism check. Code in a branch only some patients reach, such as an empty list or a made-up code, passes a small run and fails a big one. Its failure reports the stage it reached there, e.g. `stage 'execute' when run with n=200, seed=1 (it passed with n=15, seed=0)`, and the data asked for is still written. `--probe-n 0` turns it off |
| `done` | Write the run directory |

Exit code is 1 on failure, so it works in CI.

## Terminology checks

`validate` rejects codes that can't be right, offline:

| Check | Catches |
|---|---|
| Required value sets | `gender: "robot"`, `status: "done"`, `telecom.use: "cell"`, with the allowed values in the message |
| Check digits | Invented LOINC and SNOMED CT codes, fake NPIs like `1234567890` |
| Code formats | ICD-10-CM, RxNorm, CVX, CPT, HCPCS, NDC values that aren't shaped like codes |
| System URIs | `http://www.loinc.org` and other near-misses, with the canonical URI |

A real code used for the wrong concept still passes. Catching that needs a terminology server.

## Timeline check

Nothing a patient has can be dated before their `birthDate` or after their
`deceasedDateTime`: onsets, recorded and authored dates, effective, occurrence and performed
dates, and period starts and ends. A period can't end before it starts. Partial dates are
compared at the shared precision, so an onset of "1970" isn't before a birthDate of
"1970-06-01".

## Note checks

For every DocumentReference with a text attachment, `validate` rejects note text that
contradicts the coded data:

| Check | Catches |
|---|---|
| Identity | "40-year-old female" when the Patient is a 75-year-old man on the note's date; another patient's full name |
| Numbers | "HbA1c 8.2%", "BP 148/92", HR, weight, BMI, eGFR, LDL or SpO2 values that match none of the patient's Observations on or before the note. Goals ("goal <7%") are skipped |
| Answer key | A `context.related` entry for another patient; a `display` that isn't in the text; a refuted Condition that isn't negated; a family history entry with no relative in its sentence; once a key is started, a Condition or MedicationRequest of the encounter that the note names (coded display or drug name) but the key leaves out |
| Encounter | A note dated outside its encounter (discharge notes may trail by 2 days), or linked to another patient's encounter |

PDFs and links aren't read, and a note without an encounter or answer key isn't required to
have one: the runner can't see whether the request asked for a key, so it only asks that a
key it finds be complete. Whether a note mentions everything it should is a quality question, measured by
the eval, not enforced here. See the `clinical-notes` skill.

## Output

```
runs/brave-phoenix/
  generator.py        the exact script
  prompt.txt          with --prompt: the request it was written for
  resources.ndjson    one resource per line
  run.json            ok, stage, problems, validation summary, deterministic,
                      code_sha256, n, seed, anchor, seconds
  bundles/            with --bundles: patient_001.json, ... transaction Bundles
```

`anchor` is the generator's module-level `ANCHOR` as an ISO date (`"2025-01-01"`), read inside
the sandbox after the script runs, or `null` when the script declares none. Every date a
generator writes is computed from it, so a loader can shift the data to a new anchor; the CLI's
and MCP `run_generator`'s summaries carry it too.

Bundle entries use `PUT Type/id`, so loading them twice into a FHIR server is safe.
The exporter follows local references such as `Task.for` and `Provenance.target` to find
each patient. Unlinked reference data such as Organization and Practitioner goes into every bundle.
When patients are present, the exporter rejects duplicate or missing IDs, conflicting patient
links, and clinical resources with no identifiable patient. Use local `Patient/id` references.
For multi-patient relationships or external links, use NDJSON instead.

## Executors

| Executor | Isolation | Notes |
|---|---|---|
| `local` (default) | smolagents AST interpreter with an import allowlist. No filesystem, network or subprocess | Guards against accidents, not a hostile author: use `docker` for code you don't trust. Slower per operation than plain Python; fine up to thousands of patients |
| `docker` | `docker run --network none --read-only --memory 1g --cpus 1 --pids-limit 128`, non-root | Builds a small image pinned to your `fhir.resources` and `faker` versions on first use |
| `process` | None | A plain subprocess. Only for generators you've read |

## Validate data you already have

```bash
fhir-synth validate data.ndjson   # or a Bundle, a JSON list, one resource
```
