---
name: empi
description: Enterprise Master Patient Index (EMPI) / master patient linkage data — one real person represented as several Patient records across source systems (EMRs), linked by a Person resource. Use for identity resolution, record linkage, duplicate-patient, or multi-system test data.
resource_types: [Person, Patient, Organization]
---

# EMPI linkage

Model one real person as one `Person` plus one `Patient` per source system.

- `n` counts **Persons**, not Patients. With systems `["emr1", "emr2"]`, `n=3` gives
  3 Persons, 6 Patients and 2 Organizations.
- One `Organization` per source system. Each Patient sets `managingOrganization` to its
  system's Organization.
- Each Patient has an MRN identifier with `system = "urn:emr:<system_id>"`, and a
  different MRN value per system.
- Demographics (name, gender, birthDate) are **identical** across one person's Patients,
  because they're the same human. For a harder matching dataset, introduce controlled
  discrepancies on purpose (a nickname, a transposed DOB digit, a moved address) and say
  so in a comment.
- `Person.link[]` lists one entry per Patient: `target = Reference("Patient/<id>")`,
  `assurance = "level4"` for confirmed links and `level2`/`level3` for probabilistic ones.
- Create in order: Organization → Patient → Person.
- Clinical resources (Condition, Observation, ...) attach to the **primary** system's
  Patient only. Don't duplicate them across systems.
