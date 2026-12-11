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

Load them with `--skills-dir` on `mcp`, `skills` or `generate`. Write codes you have checked
against the code system. A wrong code in a skill turns into a wrong code in every generator
that reads it.
