---
name: clinical-notes
description: Generate clinical notes (progress notes, history and physicals, discharge summaries, consultation and procedure notes) as DocumentReference resources whose text agrees with the coded data, with an answer key linking each note to the facts it mentions. Use when user mentions clinical notes, progress notes, H&P, discharge summary, consult note, note text, narrative, free text, unstructured text, NLP, extraction, or a test set for clinical language models.
resource_types: [DocumentReference]
always: false
---

# Clinical notes

A note is a view of the coded record, written as prose. People use these notes to test
extraction, so the coded resources are the right answer and the note is the question. A note
that says something the codes don't is a wrong answer key.

## Facts first, prose second

1. Build the encounter's coded resources first: Encounter, Conditions, Observations,
   MedicationRequests, and anything the note will negate or attribute to family.
2. Render the note *from* those resources. Never write a fact in the text that isn't a
   resource, and never let a resource that belongs to the visit go unmentioned.
3. List every resource the note mentions in `DocumentReference.context.related`, with
   `display` set to the exact words the note uses for it. That's the answer key: an
   extraction test checks a model found "degenerative joint disease" and mapped it to
   `Condition/oa-7`.

   ```python
   related.append({"reference": f"Condition/{oa['id']}", "display": "degenerative joint disease"})
   ```

   Pick the surface form first, write it into the text, and reuse the same string for
   `display`. Don't re-type it.

## What must agree

- **Identity.** State age from `birthDate` at *this note's* date (not once per patient; a
  two-year follow-up ages the patient), and sex from `gender` (`male` →
  "male"/"M", `female` → "female"/"F"). Use the patient's own name or none. Never use another
  patient's.
- **Numbers.** Write lab and vital values exactly as the Observation has them, with the same
  rounding: `valueQuantity.value` 7.4 is "7.4%", not "7.39" or "about 7". A prior value
  ("down from 8.1") must be an earlier Observation of that patient. Goals and thresholds are
  fine as text ("goal <7%"), because they aren't results.
- **The visit's facts.** Conditions diagnosed or addressed at the visit and medications
  ordered there carry `encounter: Reference(Encounter/...)`, and the note mentions each one.
  Chronic problems may be mentioned too; if they are, list them in `related`.
- **Assertion status.** Extraction is mostly about telling these apart, so code each one:

  | in the note | coded as |
  |---|---|
  | present: "has type 2 diabetes" | Condition, `verificationStatus` confirmed |
  | negated: "denies chest pain", "no history of asthma" | Condition, `verificationStatus` **refuted**, `clinicalStatus` inactive, category encounter-diagnosis |
  | family: "mother had breast cancer" | FamilyMemberHistory with the relationship and condition |

  Put the negation cue (no, denies, negative for, ruled out) in the same sentence as the
  finding, and the relative in the same sentence as the family condition. Not every
  review-of-systems line needs a resource, but every one listed in `related` must appear this
  way in the text.
- **Dates.** `date` falls inside the encounter period. A discharge summary is dated at or
  just after discharge (at most 2 days).

## What `fhir-synth run` checks

The runner rejects contradictions: a wrong age or sex, a value no Observation has, a
`display` not in the text, a refuted finding that isn't negated, a family entry with no
relative in its sentence, and a note dated outside its encounter. Once a note has an answer
key, the runner also rejects a visit Condition or MedicationRequest that the note names (by
its coded display, or a medication's drug name) but `related` leaves out: "metformin" in the
text means `MedicationRequest/...` in the key. It does *not* check that you mentioned
everything from the visit, or that notes vary. That's on you.

## Don't

- **Draw a value inside the note renderer.** `f"BP {rng.randint(115, 145)}/..."` puts a
  number in the text that no Observation has. Create the Observation first and pass its value in.
- **Compute age once** when you build the patient, then reuse it for every note.
- **Leave `display` off `related`,** or set it to the code's display when the text says
  something else ("HTN" in the text, "Essential hypertension" in `display`).
- **Mention a diagnosis or medication from the visit without listing it,** or list one the
  text never mentions.

```python
def age_on(birth, day):
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))
```

## Note types

| encounter | note | LOINC |
|---|---|---|
| ambulatory visit | Progress note | 11506-3 |
| admission | History and physical | 34117-2 |
| discharge | Discharge summary | 18842-5 |
| referral visit | Consultation note | 11488-4 |
| procedure | Procedure note | 28570-0 |

Section layouts (pick one per author; headers in upper case):

- Progress note: SUBJECTIVE / OBJECTIVE / ASSESSMENT AND PLAN, or a problem-oriented list.
- History and physical: CHIEF COMPLAINT / HPI / PAST MEDICAL HISTORY / MEDICATIONS / FAMILY
  HISTORY / REVIEW OF SYSTEMS / EXAM / ASSESSMENT AND PLAN.
- Discharge summary: ADMISSION DIAGNOSIS / HOSPITAL COURSE / DISCHARGE DIAGNOSES / DISCHARGE
  MEDICATIONS / FOLLOW-UP.

## Variety

One template filled with different values teaches a model the template, not the task. Write
your own phrase bank in the generator:

- 4–8 phrasings per sentence slot ("Seen for follow-up of …", "Returns for …", "Here to
  discuss …").
- Synonyms and abbreviations for the same fact: hypertension / HTN / high blood pressure,
  type 2 diabetes / T2DM / DM2.
- 2–4 author styles, drawn per encounter: terse (abbreviations, fragments), full sentences,
  problem list. Each has its own section order and phrasing.
- Shuffle the order of findings within a section, and vary which optional lines appear.
- Keep notes between about 80 and 400 words.

## The resource

```python
import base64

text = render_note(rng, patient, encounter, facts, author)  # your function
doc = {
    "resourceType": "DocumentReference",
    "id": f"note-{encounter_id}",
    "status": "current",
    "type": {
        "coding": [{"system": "http://loinc.org", "code": "11506-3", "display": "Progress note"}]
    },
    "category": [
        {
            "coding": [
                {
                    "system": "http://hl7.org/fhir/us/core/CodeSystem/us-core-documentreference-category",
                    "code": "clinical-note",
                    "display": "Clinical Note",
                }
            ]
        }
    ],
    "subject": {"reference": f"Patient/{patient_id}"},
    "date": note_datetime,  # inside the encounter period, with a timezone
    "content": [
        {
            "attachment": {
                "contentType": "text/plain; charset=utf-8",
                "data": base64.b64encode(text.encode("utf-8")).decode("ascii"),
            }
        }
    ],
    "context": {
        "encounter": [{"reference": f"Encounter/{encounter_id}"}],
        "related": [{"reference": f"{r['resourceType']}/{r['id']}"} for r in mentioned],
    },
}
```

## A rendering sketch

The *shape*, kept small on purpose. Write your own banks: copying these four lines into
every generator is the one-template problem again.

```python
OPENERS = {
    "terse": ["{age}{sx} f/u {dx}.", "{age} yo {sex}, here for {dx}."],
    "prose": [
        "{age}-year-old {sex} seen today for follow-up of {dx}.",
        "Pt is a {age} year old {sex} returning for {dx} management.",
    ],
}
NEGATED = ["Denies {x}.", "No {x}.", "Negative for {x}."]


def render_note(rng, age, sex, dx_terms, negated, author):
    lines = [
        rng.choice(OPENERS[author]).format(
            age=age, sex=sex, sx=sex[0].upper(), dx=rng.choice(dx_terms)
        )
    ]
    for x in negated:  # each one is a refuted Condition listed in related
        lines.append(rng.choice(NEGATED).format(x=x))
    return "\n".join(lines)
```

Keep everything seeded: draw from `rng`, never from the clock.
