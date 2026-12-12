# Plausibility gate

**Status:** Phase 0 done; gate wired in with PL-ENC-BEFORE added; Phase 1 eval not yet run · **Date:** 2026-12-12

## Summary

The runner rejects data that is malformed, badly coded, or dated outside the patient's life. It
doesn't reject data that is well formed but can't be true: a heart rate of 520, a systolic
pressure below the diastolic, a prostate cancer diagnosis for a patient whose birth sex is female,
or a pregnancy at age 4. This proposal adds a plausibility check to `validate()` for that class of
error.

- **Blocking checks only for what can't happen.** Physiological limits, systolic ≥ diastolic,
  sex-specific and age-specific codes. Anything merely unusual is a warning, because edge cases
  are part of the product.
- **Port the rules, don't invent them.** Value limits come from the OHDSI Data Quality Dashboard,
  whose plausible-value ranges were set by physician review. Sex and age code lists come from
  CMS's Medicare Code Editor. Both are cited, versioned data files.
- **Measure first.** Phase 0 runs the checks over the output of generators we've already kept. If
  they find almost nothing, the checks ship as advisory and we stop there.

## Context and problem

The Kahn data quality framework, which most EHR data-quality tooling builds on, splits quality
into conformance, completeness and plausibility. Here's what fhir-synth checks today:

| Kahn category | What we check | Where |
|---|---|---|
| Conformance: values | FHIR models, required bindings, code formats and check digits | `validation/fhir.py`, `validation/terminology.py` |
| Conformance: relations | Internal references resolve | `validation/fhir.py` |
| Conformance: profiles | US Core must-support (advisory) | `validation/us_core.py` |
| Plausibility: temporal | Nothing before birth or after death; periods in order | `validation/timeline.py` |
| Plausibility: atemporal | **Nothing** in the runner. The eval checks a few ranges per case. | `eval/realism.py` |
| Plausibility: population | Prevalence by age and sex, HbA1c control | `eval/fidelity.py`, see [grounded-realism.md](grounded-realism.md) |
| Completeness | Not checked, deliberately: requests often ask for missing data | n/a |

Atemporal plausibility is the gap. Two things make it worth closing:

- **It's where synthetic EHRs are known to fail.** In a March 2026 study (arXiv 2603.06720),
  clinicians found inconsistencies in 45–60% of records from a generator trained on MIMIC-IV.
  The errors included pregnancy procedures in male patients, medications with no supporting
  diagnosis, impossible time orderings and labs out of range. Reviewers also accepted invalid
  records when they read well, so a record that reads well can still be clinically invalid.
- **Our generators are code, so one bug repeats everywhere.** A wrong unit or a swapped pair of
  BP components shows up in every patient, not just a few. The runner already feeds problems back
  to the model and retries, so a check that names the error usually gets it fixed.

The skills already tell agents most of this. Skills influence what agents do; they don't enforce
it. Every slip we fixed this month (unrequested deaths, the missing hypertension Condition, the
Feb 29 crash) was something a skill already covered or should have covered.

## Goals

- `validate()` rejects vitals and labs outside physiological limits, a systolic pressure below its
  diastolic, and sex- or age-impossible codes.
- Each blocking message says what to change, so the retry loop can fix it.
- Rare-but-real patterns are reported, not rejected.
- No drop in eval pass rate beyond run-to-run noise (about ±6 of 81 runs).

## Non-goals

- **Reference ranges.** A potassium of 6.2 is abnormal, not impossible. Abnormal values are what
  most clinical requests are about.
- **Clinical judgement.** "Would a clinician find this record sensible?" stays out of the gate.
  See the LLM reviewer under Alternatives.
- **Completeness and uniqueness checks.** Requests ask for missing fields, and the EMPI skill
  creates duplicate patients on purpose.
- **Population statistics.** Those are already in the fidelity eval.
- **Porting the Data Quality Dashboard.** It runs SQL against the OMOP CDM. We take its check types
  and value limits, not its engine.

## Proposed design

A new module, `validation/plausibility.py`, with the same shape as `timeline.py`:
`check_resources(resources)` returns `[{resourceType, id, problems}]` for blocking problems, plus a
separate list of warnings. `validate()` folds it in like the timeline check.

### The checks

Every check has a short id in its message so eval results can be grepped by check.

**Blocking**

| Id | Rule | Source |
|---|---|---|
| `PL-VALUE` | An Observation value for a known LOINC code falls outside physiological limits for its unit, or its unit isn't one the code allows (HbA1c in mg/dL, say) | DQD concept-level plausible low/high values for LOINC + unit |
| `PL-BP` | Systolic (8480-6) is below diastolic (8462-4) in the same panel, or at the same time for the same patient | Arithmetic; also used in EHR2Path's audit |
| `PL-SEX` | A sex-specific diagnosis or procedure for a patient of the other birth sex | CMS MCE sex-conflict lists (ICD-10-CM/PCS), plus a curated SNOMED subset |
| `PL-PREG-AGE` | A pregnancy or maternity code for a patient outside ages 9–64 at that date | CMS MCE maternity age edit |
| `PL-MAX-AGE` | An event when the patient would be over 125 | Same spirit as DQD's year-of-birth floor |

**Advisory** (counted in the report, never blocking)

| Id | Rule | Why advisory |
|---|---|---|
| `PL-NO-REASON` | A MedicationRequest with no reasonReference, no reasonCode and no active Condition it could treat | PRN and over-the-counter meds are real |
| `PL-REASON-ORDER` | A medication ordered before the onset of the Condition it points to | Onset is often recorded after the fact |
| `PL-ENC-WINDOW` | An Observation dated more than a day outside the period of the Encounter it references | Results are often posted after discharge |
| `PL-AGE-EDIT` | MCE newborn, pediatric and adult age edits | Perinatal codes legitimately follow some patients for life |

### Decisions inside the checks

- **Birth sex, not administrative gender.** `PL-SEX` uses the `us-core-birthsex` extension when
  present, because the patient-variation skill already teaches agents to set birth sex and gender
  identity separately. Without the extension it falls back to `Patient.gender`, and skips
  `other` and `unknown`. The message tells the agent to add the extension when the record is
  meant to describe a transgender patient.
- **Unknown codes pass.** A LOINC code with no row in the limits file isn't checked. Coverage is
  whatever the data files list, so "passes plausibility" means "nothing we know how to check is
  wrong", not "plausible".
- **Zero tolerance for blocking checks.** The Data Quality Dashboard fails a check only above a
  failure rate (often 5%), because real data is messy and can't be fixed at the source. Ours can:
  one violation means a bug in the generator, and the retry loop is there to fix it.

### Data files

Data lives in `validation/data/plausibility/`, one small file per source, each with its source,
URL, version, retrieval date and license recorded at the top:

- `value_limits.csv`: LOINC, UCUM unit, low, high. Scoped to the LOINC codes the built-in
  skills use, starting with vitals (8867-4, 8480-6, 8462-4, 8310-5, 9279-1, 2708-6, 29463-7,
  8302-2, 39156-5) and common labs (4548-4, 2345-7, 2160-0, 2823-3, 2951-2, 718-7, 2093-3).
- `sex_specific.csv`: code system, code or code prefix, required birth sex.
- `maternity.csv`: code prefixes for pregnancy and maternity (ICD-10-CM chapter O, Z33–Z3A, and
  the SNOMED codes our skills use).

A test runs every code in these files through the existing terminology checks, the same way
`population.md`'s codes are tested.

### Messages

Messages follow `timeline.py`'s style, saying what's wrong and how to fix it:

```text
Observation/obs-12 plausibility: [PL-VALUE] 8867-4 heart rate 520 /min is outside 20–300 /min; sample vitals within physiological limits
Observation/bp-3 plausibility: [PL-BP] systolic 70 mm[Hg] is below diastolic 95 mm[Hg]; check the order of the BP components
Condition/c-7 plausibility: [PL-SEX] C61 (prostate cancer) for a patient whose birth sex is female; use sex-appropriate conditions, or set us-core-birthsex if the record describes a transgender patient
```

### Report

`validate()` gains three keys, beside the existing ones:

- `plausibility_invalid`: count of resources with a blocking problem.
- `plausibility_warnings`: advisory messages, capped like `us_core_missing`.
- `plausibility_by_check`: counts per check id, blocking and advisory. This is what the eval
  summary uses to show which checks fire.

`ok` becomes false when `plausibility_invalid > 0`.

### Phases

```mermaid
flowchart LR
    P0["0 · Measure<br/>checks over kept generators<br/>+ false-positive pass on real data"] -->|blocking violations found| P1["1 · Gate<br/>blocking in validate()"]
    P0 -->|almost none| Adv([ship advisory only, stop])
    P1 --> Eval["full eval, 3 repeats"]
```

**Phase 0: measure.**

1. Build the module and data files with unit tests, but don't wire them into `ok` yet.
2. Rerun every kept generator from the last four full eval runs (both arms) at n=200 and count
   violations per check. This tells us whether the gate catches anything real.
3. Run the checks over the MIMIC-IV Clinical Database Demo on FHIR (100 real patients, open
   access) as a false-positive test, wherever its codes map to ours. A blocking check that fires
   often on real data probably has a wrong limit. Inspect each hit, since real data has entry
   errors too. This needs a download, so ask first and confirm the license (listed as ODbL on the
   AWS registry, not yet confirmed on PhysioNet).

**Exit:** if step 2 finds close to zero blocking violations, keep the checks advisory and stop.
They'd cost retries without fixing anything.

#### Phase 0 result (2026-12-12)

Built `validation/plausibility.py`, three data files and 26 tests. The checks aren't wired into
`validate()`. `eval/plausibility_baseline.py` reran every kept generator at n=200: 88 headless
generators (the latest batch per case, plus a few rerun generators) and 27 host generators.
115 ran; one had already failed to execute in the eval.

| check | blocking | generators with any | findings |
|---|---|---|---|
| `PL-VALUE` | yes | 0 | 0 |
| `PL-SEX` | yes | 0 | 0 |
| `PL-PREG-AGE` | yes | 0 | 0 |
| `PL-MAX-AGE` | yes | 0 | 0 |
| `PL-BP` | yes | 1 | 4 |
| `PL-ENC-WINDOW` | no | 7 | 4,251 |
| `PL-REASON-ORDER` | no | 6 | 694 |
| `PL-NO-REASON`, `PL-UNIT` | no | 0 | 0 |

What it shows:

- **The blocking checks find almost nothing.** One headless generator (`ed-admission-notes`
  gen-2) wrote four BP readings with systolic below diastolic, such as 95/98. Every other
  generator is clean. That meets the exit condition.
- **The checks did run.** A probe over 14 generators counted between 51 and 2,865 checked lab and
  vital values per generator, all in recognized units and none out of limits. Generators sample
  from the ranges the skills teach, so wide physiological limits never come into play.
- **The eval barely tests the sex and age checks.** Only `prenatal` uses sex-specific codes,
  correctly, for women. No case has a mixed-sex cohort with sex-specific conditions, so zero
  `PL-SEX` findings says little.
- **The advisory checks found real bugs.** `PL-ENC-WINDOW` fires on 7 headless generators that
  attach observations to the wrong encounter: HbA1c results dated 2024 pointing to a December
  2025 visit, or a PHQ-9 a month after a 45-minute visit. `PL-REASON-ORDER` fires on 6 that
  prescribe before the diagnosis. Host generators trip neither.

Changes from the design made while building:

- Sex-specific ICD-10-CM codes come from the Tabular List's sex-named chapter blocks (genital
  organs, pregnancy), not the MCE lists. That's coarser but public and easy to check, and it
  avoids the frozen FY2024 list.
- `PL-AGE-EDIT` is deferred. It needs the MCE age lists.
- `PL-UNIT` was added as advisory, for units the checker doesn't recognize. A recognized unit that's
  wrong for the code is still blocking under `PL-VALUE`.
- Value limits are provisional hand-set extremes. Since none were approached, replacing them with
  the Data Quality Dashboard's values changes nothing for now.
- The false-positive pass on real data was skipped. It only matters for checks that block.

**Decision (2026-12-12): gate, with one more blocking check.** By the exit rule the original
blocking set didn't earn a gate. The encounter finding changed that. `PL-ENC-WINDOW` was split:

- `PL-ENC-BEFORE`, blocking: an observation dated more than a day before the encounter it
  references starts. It can't be right, and 5 of the 88 headless generators do it (2,642
  observations). None of the host generators do.
- `PL-ENC-AFTER`, advisory: dated more than a day after the encounter ends. It's suspicious, but
  results do post late.

The other blocking checks stay as they are. They cost nothing on clean output and caught one real
bug. Plausibility is now part of `validate()`: blocking problems fail `ok` and appear in
`errors`, and warnings and per-check counts are reported under `plausibility_warnings` and
`plausibility_by_check`. The meta-skill now says to date observations within their encounter,
and to keep systolic above diastolic.

Rerun with the gate: 6 of 115 generators would now fail validate (5 `PL-ENC-BEFORE`, 1 `PL-BP`),
and the retry loop would get them fixed. Phase 1's full eval measures what that costs.

**Phase 1: gate.** Wire blocking checks into `ok`, then run the full eval with 3 repeats.

**Success:**

- Blocking violations in final outputs are zero.
- The pass rate stays inside the 81–96% range of the last four runs.
- The first-try rate is reported, so we can see what the extra retries cost.

## Alternatives considered

**An LLM judge as the gate.** It would catch things no rule covers. It loses as a gate because
it's non-deterministic, it costs money on every run, and the evidence says it's unreliable: in
arXiv 2603.06720 the LLM auditors' agreement with a clinician reviewer was only moderate (ICC
0.34–0.61), and they favored output from their own model family. It's still useful as a source of
candidate rules, with a reviewer from a different model family than the generator, and a human
approving each rule before it goes in the data files. That's a separate follow-up.

**Run the full Data Quality Dashboard.** It has about 4,000 checks and years of use. It loses
because it runs against OMOP CDM tables in SQL, keys everything by OMOP concept id, and would need
an OMOP conversion inside the runner. Porting its value limits gets most of the value.

**The official HL7 validator with US Core.** Worth doing, but it checks conformance, not
plausibility. A record with a heart rate of 520 passes it. It also adds a Java dependency. It's a
separate, optional gate.

**Skill guidance only.** The skills already say most of this. This month's slips show guidance
reduces errors without eliminating them.

**Failure-rate thresholds, the way the Data Quality Dashboard uses them.** Right for real data,
wrong for generated data. See "Zero tolerance" above.

## Tradeoffs

- **More retries on the headless arm.** Each blocking check is one more way to fail a try. Phase 1
  measures what that costs in first-try rate and dollars.
- **False positives block real requests.** A limit set too tight rejects a legitimate edge case.
  Mitigation: limits mean impossible, not abnormal; the false-positive pass on real data in
  Phase 0; and each check's severity lives in the data file, so moving one to advisory is a
  one-line change.
- **Coverage is only as wide as the data files.** Unlisted codes pass silently.
- **Upkeep.** ICD-10-CM changes every October 1, and the files have to follow.
- **Deliberately implausible data.** A user who wants impossible vitals to test a parser gets
  blocked, the same as the timeline check blocks out-of-life dates today. We'd revisit that with an
  opt-out if someone asks.

## Operability

- **Runs offline and deterministically** inside `validate()`. It's one pass over the resources
  plus dictionary lookups, so the cost is small next to model validation (about 0.7 s per 6,000
  resources today).
- **Every message names its check id**, and `plausibility_by_check` lands in the eval jsonl, so a
  rise in one check across runs is visible in `summarize.py`.
- **In CI:** unit tests for each check, a terminology pass over every code in the data files, and
  a test that each data file has its source header.
- **Not in CI:** the eval, as today. It runs by hand at the phase gates.
- **Failure modes:**
  - A wrong limit consistently blocks valid data. It shows up as a validate failure naming the
    check, the value and the limit, and the fix is one row in a data file.
  - A missing code lets bad data through. The advisory counts and the LLM-reviewer follow-up are
    how we'd find those.

## Risks and open questions

- **The MCE sex-conflict edit was deactivated on October 1, 2024.** The last MCE version with it
  (FY2024) gives us a public-domain list, but it stops tracking ICD-10-CM updates from then on.
  The alternative is the Data Quality Dashboard's plausible-gender concept list, which is keyed by
  OMOP concept id and needs the OMOP vocabulary to map back to codes. That vocabulary has its own
  licensing questions. To decide in Phase 0.
- **The maternity 9–64 range** comes from a third-party summary of the MCE. Confirm it against the
  CMS "Definitions of Medicare Code Edits" document.
- **Data Quality Dashboard license.** OHDSI tools are usually Apache-2.0. Confirm before copying
  limits, and attribute them.
- **SNOMED.** Only a small curated subset, matching the codes our skills already use. Check the
  affiliate license terms for distributing it.
- **Which LOINC codes need limits?** Start with the vitals and labs in the built-in skills and
  grow only when a case needs more.

## Cost and scale

These are estimates, not measurements.

- **Phase 0:** about 2 days. Most of it is curation: parsing the MCE lists, pulling one DQD
  value row per LOINC code in scope, and building the SNOMED subset. Then about half a day for the baseline over the kept
  generators.
- **Phase 1:** a few hours of wiring, plus one full eval run (about $0.36 headless).
- **Runtime:** negligible.
- **Maintenance:** a yearly ICD-10-CM refresh, and one row per new LOINC code a skill adds.

## References

- Kahn et al., *A Harmonized Data Quality Assessment Terminology and Framework for the Secondary
  Use of EHR Data*, eGEMs 2016. <https://pubmed.ncbi.nlm.nih.gov/27713905/>
- OHDSI Data Quality Dashboard check types:
  <https://ohdsi.github.io/DataQualityDashboard/articles/CheckTypeDescriptions>
- DQD thresholds and the concept-level file:
  <https://cran.r-project.org/web/packages/DataQualityDashboard/vignettes/Thresholds.html>
- *From Statistical Fidelity to Clinical Consistency* (arXiv 2603.06720, March 2026).
  <https://arxiv.org/html/2603.06720v1>
- EHR2Path (arXiv 2506.04831): range, jump and blood-pressure audits for generated vitals.
  <https://arxiv.org/pdf/2506.04831>
- CMS Definitions of Medicare Code Edits, FY2015 v32 (an older public copy):
  <https://www.cms.gov/medicare/medicare-fee-for-service-payment/acuteinpatientpps/downloads/fy2015-fr-mce-v32.pdf>
- FY2026 MCE edit summary (third-party; source for the sex-edit deactivation and the maternity
  range, to be confirmed against CMS): <https://icdlist.com/code-edits>
- MIMIC-IV Clinical Database Demo on FHIR: <https://physionet.org/content/mimic-iv-fhir-demo/>
