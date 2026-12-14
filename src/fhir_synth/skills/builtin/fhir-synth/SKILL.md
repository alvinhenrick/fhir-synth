---
name: fhir-synth
description: Write a deterministic Python generator for synthetic FHIR R4B/STU3 test data (patients, conditions, labs, meds, encounters, claims, ...). Use whenever someone asks for synthetic, fake, sample or test FHIR / healthcare data. Covers the generator contract, sandbox rules, field-name traps, and how to check the result with fhir-synth.
always: true
---

# fhir-synth: write a generator, not data

You write **one Python file** that produces FHIR resources. fhir-synth runs it in a
sandbox, repairs dangling references, validates every resource, and writes NDJSON.
The file is the deliverable: it gets committed and replayed with any `n` and `seed`,
without an LLM.

## Workflow

1. Read the domain skills that match the request (list them with `fhir-synth skills`
   or the MCP `list_skills` tool). Don't read all of them. Any request with patients
   needs `patient-variation`: identifiers, demographics, US Core fields.
2. When unsure of a field name or type, look it up: `fhir-synth spec Encounter`
   (MCP: `fhir_spec`). Don't guess. Field names are where most failures come from.
3. Write `gen.py` following the contract below.
4. Run it: `fhir-synth run gen.py` (MCP: `run_generator`). Fix what it reports and
   re-run until it says `"ok": true`.
5. Check the requested counts, codes and dates for each applicable patient. Show a sample
   and return the paths to generator.py and resources.ndjson with a replay command.
   Use `--sample 3` for a CLI preview. To keep a synthetic scenario alongside the data,
   use `--prompt` (MCP: `prompt`). Avoid storing private details.

## The contract

```python
from datetime import date, datetime, timedelta, timezone
import random
import uuid

from faker import Faker
from fhir.resources.R4B.patient import Patient

ANCHOR = datetime(2025, 1, 1, tzinfo=timezone.utc)   # "today" for the dataset. Never datetime.now().


def generate_resources(n: int = 5, seed: int = 0) -> list[dict]:
    rng = random.Random(seed)
    fake = Faker()
    fake.seed_instance(seed)

    def new_id() -> str:
        return str(uuid.UUID(int=rng.getrandbits(128), version=4))

    resources: list[dict] = []
    for _ in range(n):
        patient = Patient(id=new_id(), gender=rng.choice(["male", "female"]), ...)
        resources.append(patient.model_dump(exclude_none=True, mode="json"))
    return resources
```

- **Signature:** `generate_resources(n: int = <requested count>, seed: int = 0) -> list[dict]`.
  `n` is the number of patients (or the request's top-level subject). The default is
  the count the user asked for.
- **Deterministic:** same `(n, seed)` gives identical output. Use `rng = random.Random(seed)`
  for every random choice, `fake.seed_instance(seed)`, and ids from `rng`.
  **Never** `uuid4()`, `datetime.now()`, `date.today()` or module-level `random.*`.
  Avoid Faker's relative-date helpers (`date_of_birth`, `date_between("-30y", "today")`,
  `date_time_this_year`): they depend on today's date, so the data drifts day to day.
  Derive every date from `ANCHOR` with `rng`. fhir-synth runs the script twice and
  rejects it if the outputs differ.
- **Output:** a flat `list[dict]`. Build each resource with the `fhir.resources` model,
  then `.model_dump(exclude_none=True, mode="json")`.
- **Exactly what was asked:** exactly `n` Patients. No Person, Organization or other
  extras unless the request needs them (a Claim needs an insurer Organization, for example).

## Sandbox

Imports allowed: `fhir.resources.*`, `faker`, `random`, `uuid`, `datetime`, `dateutil`,
`decimal`, `math`, `json`, `re`, `string`, `typing`, `collections`, `itertools`,
`functools`, `copy`, `enum`, `base64`, `hashlib`, `time`, `pydantic`.
No `open`, `eval`, `exec`, `__import__`, network or filesystem. No `from __future__`.
No walrus operator (`:=`): the sandbox interpreter rejects it. Avoid unpacking in literals
and assignments too: `[a, *rest]` and `(a, *rest)` silently nest the list (use `[a] + rest`),
`{**base, "id": x}` fails (use `dict(base, id=x)` or `d = dict(base); d["id"] = x`), and
`a, *b = xs` fails (slice instead). `f(*args)` is fine.

## Traps that fail validation

- **Python field names differ from JSON names** when the JSON name is a Python keyword:
  `Encounter(class_fhir=Coding(...))`, not `class_` or `class`. Check with `fhir_spec`.
- **Choice types `[x]`:** use the suffixed name (`valueQuantity`, `effectiveDateTime`,
  `onsetDateTime`, `medicationCodeableConcept`) and set exactly one variant per group.
- **Lists:** any field typed `list[...]` takes a list, even for one item
  (`category=[CodeableConcept(...)]`).
- **Exact types:** where the spec says `Age`, `Duration` or `Money`, use that class, not `Quantity`.
- **Timezones:** every dateTime or instant with a time part needs a timezone.
  Date-only fields (`birthDate`) use `date(...).isoformat()`.
- **Attachments:** `Attachment.data` is base64 (`base64.b64encode(text.encode()).decode()`).
- **References:** every `Reference(reference="Type/id")` must point to a resource you
  returned. Create in dependency order: Organization/Practitioner → Patient → Coverage →
  Encounter → clinical resources → CarePlan/Goal → Claim → EOB → Provenance.

## Realism

- Use real codes only: ICD-10-CM and SNOMED CT for conditions, LOINC for observations,
  RxNorm for meds, CVX for vaccines, CPT for procedures and claims, UCUM for units.
  System URIs and common codes are in `references/terminology.md`.
- Codes are checked. `fhir-synth run` rejects LOINC, SNOMED CT and NPI values with a bad check
  digit, malformed ICD-10/RxNorm/CVX/CPT codes, misspelled system URIs, and `code` fields
  outside their required value set (`gender`, `status`, `intent`, ...). Take codes from the
  skills; don't invent them. For NPIs, compute the check digit:

  ```python
  def npi(rng):
      base = str(rng.randint(100000000, 999999999))
      total = 0
      for i, ch in enumerate(reversed("80840" + base)):
          d = int(ch) * (2 if i % 2 == 0 else 1)
          total += d - 9 if d > 9 else d
      return base + str((10 - total % 10) % 10)
  ```
- Dates are checked against the patient's life: nothing before `birthDate`, nothing after
  `deceasedDateTime`, and no period ending before it starts. Compute event dates forward
  from birthDate (birth + age at onset), not back from today. Don't add deceased patients
  the request didn't ask for; when it does, set `deceasedDateTime` after the patient's last
  event, not at random.
- Notes are checked too. When a DocumentReference carries text, `fhir-synth run` rejects a
  stated age or sex that doesn't match the Patient, lab and vital values no Observation has,
  answer-key `display` strings missing from the text, and visit diagnoses or drugs the note
  names but its answer key leaves out. Read the `clinical-notes` skill
  before writing notes.
- **Ages:** an age or range in the request is the age on `ANCHOR`. Build `birthDate` with
  this helper (also in `references/population.md`), copied as is:

  ```python
  def birth_date(rng, age, anchor):
      """A birthDate exactly `age` years before `anchor` (a date), never Feb 29."""
      last_birthday = anchor.replace(year=anchor.year - age, day=min(anchor.day, 28))
      born = last_birthday - timedelta(days=rng.randint(0, 360))
      if (born.month, born.day) == (2, 29):  # born.year + 18 would have no Feb 29
          born -= timedelta(days=1)
      return born
  ```

  Call it as `birth_date(rng, age, ANCHOR.date())`. `date(ANCHOR.year - age, rng.randint(1, 12), d)`
  makes most patients a year younger than `age`, so "aged 18 to 45" gets 17-year-olds. Adding
  years to any other date that might be Feb 29 fails the same way: use
  `d.replace(year=y, day=min(d.day, 28))`.
- **Populations:** when the request doesn't give an age mix, prevalence or lab control,
  read `fhir-synth skills fhir-synth --file references/population.md` and copy its block:
  Census age x sex mix, diagnosed prevalence by age (hypertension, diabetes, COPD), HbA1c
  control. The request's own numbers always win.
- Vary demographics, dates and values with `rng`. Keep values clinically consistent
  (HbA1c tracks diabetes control, meds match the conditions, systolic above diastolic).
- An observation that references an encounter is dated within that encounter: create the
  encounter, then its observations, from the same date. Don't attach a series of results
  spread over months to one visit.
- **Diagnoses:** a patient the request describes as having a disease ("patients with
  hypertension") gets an active Condition for it, even when the request lists only other
  resources. A `reasonCode` on an encounter or medication isn't a diagnosis; point it at the
  Condition with `reasonReference` too.
- Reference fields by resource: `references/reference-map.md`.
- Fill the US Core must-support fields `fhir-synth run` reports as missing (Patient
  identifier/MRN, Condition category, MedicationRequest requester). They're advisory,
  but real test data has them.
