---
name: patient-story
description: Generate a patient story, a self-contained set of clinical records written around one placeholder Patient, to be loaded onto a patient who already exists in another system. Use when user asks for data for an existing patient, a story to load onto a test patient, records to attach to a patient we already have, a clinical history to drop into a sandbox patient, or one patient's history to replay onto real or test patient records.
resource_types: [Patient, Organization, Practitioner, Encounter]
always: false
checks: [story]
---

# Patient story

A story is one patient's clinical history, written so a loader can attach it to a patient who
already exists somewhere else. The loader drops the generated Patient, points every reference
at the real patient, gives every resource a fresh id on each load, and moves every date by its
offset from the generator's `ANCHOR`. So the generator writes the story once, and each rule
below keeps that load from going wrong.

## Rules

1. **Exactly one Patient, n = 1.** The Patient is a placeholder the loader replaces. A second
   Patient has nowhere to go.
2. **No Person.** Identity belongs to the system the story is loaded into, which already has
   its own.
3. **Self-contained.** Every reference points to a resource the generator returns. The clinic
   (Organization) and the clinicians (Practitioner) are part of the story: create them, don't
   point at ids you expect to exist.
4. **Full dates, on or before ANCHOR.** Every date is a full date (`2024-03-01`) or dateTime,
   computed from a module-level `ANCHOR = datetime(...)`. A year (`2024`) or year-month
   (`2024-03`) can't be moved to a new anchor, and a date after ANCHOR lands in the real
   patient's future. ANCHOR stands for the day the story is loaded.
5. **The name stays in Patient.name.** The placeholder's name appears only in Patient.name and
   in the display of a reference to that Patient. The loader replaces the Patient, not free
   text, so notes, narrative and comments say "the patient".
6. **An id is only an id.** A resource's id appears as its `id` and inside references to it,
   nowhere else: not in `identifier.value`, a URL or note text. The loader rewrites ids and
   references only, so a copy goes stale.
7. **Nothing empty.** No `[]`, `{}` or `""`: omit the field instead. Some servers reject
   empty values, and an empty field says nothing.

## Shape

```python
ANCHOR = datetime(2025, 1, 1, tzinfo=UTC)


def generate_resources(n: int = 1, seed: int = 0) -> list[dict]:
    rng = random.Random(seed)
    out = []
    for _ in range(n):  # n = 1 is one story
        patient = {"resourceType": "Patient", "id": new_id(), "name": [...], ...}
        subject = {"reference": f"Patient/{patient['id']}", "display": "Ada Quist"}
        clinic = {"resourceType": "Organization", "id": new_id(), "name": "Riverside Clinic"}
        start = ANCHOR - timedelta(days=rng.randint(30, 365))  # never after ANCHOR
        note = "The patient reports good adherence."  # never the name
        ...
    return out
```

Keep the usual `for _ in range(n)` loop rather than writing one patient by hand: a story is
asked for with n = 1, and fhir-synth also tries the generator at a bigger n, expecting n
Patients there.

Write the history in order, oldest first, so it reads as a story: diagnosis, treatment,
follow-up. The other skills say what each resource holds; this one says how the set is shaped.
`examples/patient_story.py` is a complete story that passes the check.

## Check

This skill's check, `story`, fails a run that has other than one Patient, a Person, a partial
date, a date after ANCHOR or no ANCHOR at all, the placeholder's name outside a name, an id
copied outside `id` and references, or an empty value. Each problem names the resource and the
field.
