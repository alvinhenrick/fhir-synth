# Skills

A skill is a folder with a `SKILL.md`: YAML frontmatter plus markdown the agent reads before
writing a generator. The format follows [agentskills.io](https://agentskills.io).

## Built-in

```bash
fhir-synth skills              # list
fhir-synth skills vitals-and-labs
fhir-synth skills fhir-synth --file references/terminology.md
```

| Skill | Covers |
|---|---|
| `fhir-synth` | The workflow, generator contract, sandbox rules, FHIR field traps. Always read first. Its `references/population.md` has real-world numbers (Census age mix, NHIS prevalence by age, HbA1c control) used whenever a request doesn't give its own |
| `patient-variation` | Demographics, identifiers, US Core Patient fields |
| `vitals-and-labs`, `comorbidity`, `medications`, `allergies-immunizations`, `procedures`, `encounters` | Clinical content with LOINC, SNOMED, ICD-10, RxNorm, CVX, CPT codes |
| `careplan-goals`, `care-team`, `diagnostics-documents`, `family-history`, `sdoh` | Care coordination and context |
| `clinical-notes` | Notes whose text agrees with the coded data, with an answer key (`context.related`) and assertion status, for testing NLP extraction |
| `coverage`, `claims-eob` | Payers, claims, EOBs |
| `longitudinal`, `edge-cases`, `provenance-data-quality` | Time, unusual patients, messy data |
| `empi` | One person across several EMRs: Person → Patient links |
| `patient-story` | One patient's history around a placeholder Patient, to load onto a patient who already exists in another system: one Patient, no Person, every reference inside the set, full dates on or before `ANCHOR` |

## Writing your own

```
my-skills/
  oncology-staging/
    SKILL.md
    references/        optional supporting files
```

```markdown
---
name: oncology-staging
description: Cancer conditions with TNM staging observations and treatment. Use when the request mentions cancer, oncology, tumor, staging, TNM, chemotherapy or radiation.
resource_types: [Condition, Observation, Procedure]
---

# Oncology staging
...
```

| Field | Required | Meaning |
|---|---|---|
| `name` | yes | Lowercase, hyphens, unique. A user skill with a built-in's name replaces it |
| `description` | yes | What it covers and when to use it. This is what the agent decides on, so name the conditions, codes and resource types |
| `resource_types` | no | FHIR types it covers. Headless mode loads their spec into the prompt |
| `always` | no | Headless mode always includes it (default false) |
| `checks` | no | Checks to run when the skill is in use, e.g. `[notes]`. See [Checks](#checks) |

### Checks

Some rules only hold when a skill is in use. A request for clinical notes wants each note to
carry an answer key; a request for a scanned referral letter wants a DocumentReference without
one. The runner can't tell which was asked, so it doesn't demand these of every run. A skill
names them instead:

| Check | Used by | Fails when |
|---|---|---|
| `notes` | `clinical-notes` | there are no notes; a note lacks text, a LOINC type, a date or an encounter; a note has no answer key (`context.related`); no condition or medication request names a note's encounter; a visit's notes mention fewer than 90% of the conditions and medication requests recorded at it |
| `story` | `patient-story` | there isn't exactly one Patient; there is a Person; a date is a year or year-month, or after the generator's `ANCHOR`; the generator declares no `ANCHOR`; the Patient's name appears outside a name element (notes, narrative, other text) other than a reference's display; a resource id appears outside its `id` and references; a value is `[]`, `{}` or `""` |

`generate` runs the checks of the skills it chose and feeds failures back to the model; if
attempts run out, it keeps the valid data and lists them in `probe_problems`. With an agent,
`list_skills` shows each skill's `checks`, and the agent passes them to `run_generator`
(or `fhir-synth run --check notes`). The checks are code in `fhir_synth.validation.skill_checks`;
a name that isn't there logs a warning and is skipped. Besides the resources, a check gets the
run's context: the generator's `ANCHOR`, which `story` compares dates against.

Load them with `--skills-dir` on `mcp`, `skills` or `generate`. Write codes you have checked
against the code system. A wrong code in a skill turns into a wrong code in every generator
that reads it.
