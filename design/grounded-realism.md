# Grounded realism

**Status:** Phase 2a done: fidelity 1.00 on both arms; stopped before 2b · **Date:** 2026-12-10

## Summary

Generators invent their numbers today. When a prompt doesn't say how common hypertension
is, or what an uncontrolled diabetic's HbA1c looks like, the agent guesses, and the guess
is often wrong. This proposal gives the agent real reference data to draw on (prevalence by
age and sex, lab distributions, comorbidity rates, verified codes) and adds an eval that
measures how close the output lands to those references.

The rule it sets: **the request wins; the reference fills in what the request doesn't say.**

It deliberately does not try to become Synthea. We measure first, try the cheapest
grounding first, and stop if the numbers don't move.

## Context and problem

fhir-synth makes the cohort you ask for, plus the seeded generator that produced it. v2.1
validates structure, references and terminology. The eval checks adherence (count, types,
codes) and coarse realism: ranges, dates in order, requested messiness.

What's missing is fidelity: when a request leaves something unspecified, does the data
look like the real world? Current evidence:

- DeepSeek produced 18% hypertension when asked for about 30%. With no target at all, there's
  nothing to anchor it.
- The built-in skills contained 8 invented LOINC and SNOMED codes until v2.1's terminology
  checks caught them. Codes are now checked. Numbers aren't.
- `eval/realism.py` checks ranges ("20 to 40% hypertension"). It can't tell a realistic
  age pyramid, lab distribution or comorbidity pattern from an invented one.

Synthea is the reference point people will compare us to. It's Apache-2.0, has 90+
clinician-reviewed disease modules backed by census and CDC data, and its output is public
domain. We won't out-Synthea Synthea. Our edge is targeting: "50 women with gestational
diabetes, 10% missing phone numbers" in one request, with a generator you can rerun.
Grounding makes that targeted output trustworthy.

## Goals

- Unspecified properties of a cohort come out close to real-world reference values.
- Fidelity is measured, so "more realistic" becomes a number we can move.
- Generated data stays deterministic: same generator, same seed, same output, across releases.
- No regression in validity, adherence or first-try success.

## Non-goals

- Simulating whole lives from birth to death the way Synthea does.
- Interpreting Synthea's module format.
- Clinical notes. That's a likely follow-up, where LLMs beat Synthea, but out of scope here.
- Matching real distributions when the request asks for something else. A request for 30%
  hypertension in 25-year-olds gets 30%.
- More than five conditions until the eval shows the approach works.

## Proposed design

Four phases. Each phase ends with an eval run, and the next one starts only if that run
justifies it.

```mermaid
flowchart LR
    P1["1 · Measure<br/>fidelity eval + baseline"] --> P2a["2a · Reference tables<br/>in skills"]
    P2a -->|gap remains| P2b["2b · fhir_synth.world<br/>importable library"]
    P2a -->|gap closed| Stop([stop])
    P2b -->|longitudinal gaps| P3["3 · Timeline helper"]
    P2b -->|gap closed| Stop
```

Scope for every phase: hypertension, type 2 diabetes, CKD, COPD, pregnancy.

### Phase 1: measure

Port the eval to Pydantic Evals and add fidelity checks.

**Harness.** Each entry in `cases.yaml` becomes a `Case`. The task is the arm (headless
generate, or score a host agent's `gen.py`). The current scores become evaluators:
validity, adherence, realism, scale, plus new ones for fidelity. This replaces most of
`run_eval.py`, `score.py` and `summarize.py`, roughly 300 lines, and gives us run comparison
and reports for free. An `LLMJudge` rubric ("would a clinician find this patient record
plausible?") runs on a sample of patients. It's advisory only, because judges drift.

**Fidelity cases.** Prompts that leave things unspecified on purpose. For example: "adults
18 to 85 representative of the US population, with their conditions, medications and recent
labs." Fidelity is scored on a rerun of the generator at n=1,000. That's the existing scale
rerun, which also gives enough patients per age band for the statistics to mean something.

**Fidelity checks**, compared against reference values:

| Check | Measure | Pass when |
|---|---|---|
| Prevalence by age band and sex | observed rate vs reference | within 3 standard errors at that band's n |
| Comorbidity | e.g. P(hypertension \| type 2 diabetes) | same rule |
| Lab distributions per condition state | mean and SD vs reference | within tolerance (TBD) |
| Age and sex mix | total variation distance vs census | below threshold (TBD) |

The tolerance tied to standard error means small cohorts aren't punished for sampling noise.
The lab and demographic thresholds are guesses until the baseline shows what's achievable.

**Exit:** a baseline fidelity score for both arms. If both already pass, stop. The problem
is smaller than it looks.

#### Phase 1 result (2026-12-10)

Three fidelity cases, each scored on an n=1,000 rerun against `eval/reference.yaml`
(Census Vintage 2025, NHIS 2025, NHANES 2015–2018):

| check | headless (DeepSeek) | host (Sonnet) |
|---|---|---|
| us-adults: age × sex mix | ✓ 0.077 | ✓ 0.035 |
| us-adults: hypertension by age | ✗ flat ~10% at every age | ✓ |
| us-adults: diabetes by age | ✗ 11% at 18–44 vs 3% | ✗ 31% at 65–74 vs 19% |
| us-adults: COPD by age | ✗ 10–15% under 65 vs 1–5% | ✓ |
| us-adults: HbA1c < 7% | ✗ 84% vs 50% | ✗ 31% vs 50% |
| older-adults: age × sex mix | ✗ 0.208 | ✗ 0.097 |
| older-adults: hypertension | ✗ 21% vs 55–64% | ✗ 77% at 75+ vs 64% |
| older-adults: diabetes | ✓ | ✗ 36% at 75+ vs 20% |
| older-adults: COPD | ✗ 24% at 65–74 vs 10% | ✓ |
| older-adults: HbA1c < 7% | ✗ 19% vs 50% | ✗ 38% vs 50% |
| diabetes-panel: HbA1c < 7% | ✗ 17% vs 50% | ✗ 38% vs 50% |
| **fidelity** | **0.13** | **0.27** |

Every other axis held at the same time: 24/24 valid, deterministic and scalable on both
arms; adherence 0.99 and 1.00.

What it shows:

- **The gap is real.** Neither arm passes, so the exit condition ("both already pass, stop")
  isn't met. Phase 2a goes ahead.
- **The headless arm doesn't model age at all.** Its prevalence is flat across age bands, as
  if each condition were a coin flip.
- **Sonnet knows the shape but overshoots.** Disease rises with age, but too steeply at 75+.
- **Both miss HbA1c control, mostly toward too sick:** 17–38% of diabetics under 7%, against
  50%. The headless us-adults run goes the other way, at 84%. Neither arm produces textbook
  numbers. They produce sick-patient caricatures, or no pattern at all.
- **Side finding:** the sandbox rejects the walrus operator (`:=`). One host agent lost a
  run to it. That should go in the meta-skill.

### Phase 2a: reference tables in skills (the cheap try)

Add tables to the skills' `references/` folders: prevalence by age and sex, lab
distributions, comorbidity rates, codes and first-line medications for the five conditions.
Each table cites its source. The agent reads them and copies the numbers it needs into
`gen.py`.

Why first: no change to the sandbox, the Docker image or the generator contract. Generators
stay self-contained, and determinism across releases comes free because the numbers live
inside the generator. Cost is a few days of curation and some prompt tokens.

**Exit:** rerun the eval. If fidelity now passes, stop here.

#### Phase 2a result (2026-12-10)

The tables went into `references/population.md` as a Python block agents copy as is. The
meta-skill points to it, and the always-on patient-variation skill no longer teaches an
invented age mix. A test holds the block to `eval/reference.yaml`, runs it in the real
sandbox, and checks that its output passes fidelity.

| | Phase 1 | Phase 2a |
|---|---|---|
| fidelity, headless (DeepSeek) | 0.13 | **1.00** |
| fidelity, host (Sonnet) | 0.27 | **1.00** |
| valid / deterministic / scales, headless | 24/24 | 24/24 |
| adherence, headless | 0.99 | 0.99 |
| ok first try, headless | 14/24 | 17/24 |
| host | 24/24 on every axis | 24/24 on every axis |

- **Every fidelity check passes on both arms.** For example, older-adult hypertension is now
  52–64% against NHIS's 55–64%. In Phase 1 it was 21% from DeepSeek and 77% from Sonnet.
  HbA1c control is 47–50% against 50%.
- **The request still wins.** `htn-prevalence` ("about 30%") kept its 30%, scoring realism
  1.0 on the host arm.
- **Two headless regressions were noise.** `medicare-claims` (a Practitioner modelling error)
  and `legacy-dirty` (22% missing addresses against a 20% maximum) both passed on rerun.
  DeepSeek varies between runs, so a single run proves little either way.
- **Host agents read the file.** All three fidelity agents named `population.md` as what
  shaped their output.

**Decision: stop at 2a.** The exit condition is met, so Phase 2b (an importable library) and
Phase 3 (a timeline helper) aren't needed for these five conditions. Generators stay
self-contained, and determinism across releases stays free.

Two caveats:

- **The result is partly circular.** The eval scores against the same numbers the skill
  teaches. It shows agents apply the references; it says nothing about whether the
  references are right. That's covered by the cited sources, not the eval.
- **Comorbidity overlap is still unmeasured.** Conditions are drawn independently, and the
  diabetes–hypertension overlap stays unverified.

Next, if anything: more conditions, at about a day each, added only when someone needs them.

### Phase 2b: `fhir_synth.world` (only if 2a falls short)

If agents mis-copy the numbers, skip tables, or the tables are too big for the context
window, make them importable:

```python
from fhir_synth.world.v1 import conditions, labs, demographics

htn = conditions["hypertension"]
htn.prevalence(age=55, sex="female")          # from the table, cited
htn.codes                                      # verified SNOMED / ICD-10-CM
htn.first_line_meds                            # verified RxNorm
labs.sample("4548-4", rng, condition="type-2-diabetes", controlled=False)
demographics.sample(rng, ages=(18, 85))        # age, sex, race, ethnicity
```

Rules:

- **Pure and seeded.** Every sampler takes the generator's `rng`. No module-level state, no
  clock.
- **Versioned and frozen.** `world.v1` never changes after release. New or corrected data
  ships as `v2`. A test pins a digest of every `v1` data file, so an accidental edit fails CI.
  This is what keeps "rerun the generator" true across fhir-synth upgrades.
- **Data is files, not code.** JSON under `world/v1/data/`, each with a source, URL, retrieval
  date and license recorded next to it.

Plumbing:

- Add `fhir_synth.world` to `ALLOWED_MODULE_PREFIXES` in `sandbox/checks.py`.
- The Docker image installs `fhir-synth` itself at the running version, and the image tag
  includes that version. Today the image only has `fhir.resources`, Faker and dateutil.
- Generators that import `world` now need `pip install fhir-synth` to run elsewhere. Document
  it.

**Exit:** rerun the eval. Pass, or decide whether the remaining gap is worth Phase 3.

### Phase 3: timeline helper (only if longitudinal gaps remain)

A small helper, about 300 lines, for what agents get wrong over time: onset ages drawn from
incidence, encounter cadence per condition, labs that trend, medications started at
diagnosis, deaths drawn from mortality tables with nothing recorded afterwards. It sits on
top of `world` and stays far short of a module engine.

## Alternatives considered

**Prompt only: trust the model's own knowledge.** LLMs know what a diabetic's chart looks
like: plausible medications, typical visits, labs that trend. That's why the agent writes
the generator at all. Where they're unreliable is calibrated numbers and exact identifiers.
Our own runs show it:
- 18% hypertension when about 30% was asked for
- invented SNOMED codes, and invented NPIs on 3 of 21 host cases before the skill gave a
  helper
- 8 made-up codes in skills we wrote by hand with LLM help

When nothing anchors them, models also drift toward the typical case: textbook patients,
data that's too clean. Phase 2a is still the prompt approach, just with real numbers in the
prompt instead of the model's memory. If the model's memory turns out to be good enough,
Phase 1's baseline will show it and we stop there.

**Do nothing.** Agents keep guessing. Validity and adherence are already high, so for many
users this is fine. It loses because "realistic" is the first question people ask about
synthetic data, and right now we can't answer it with a number.

**Synthea as the base population.** Run Synthea, then let the agent filter and add to its
output. It borrows a decade of curated realism almost for free. It loses for now because it
adds a Java dependency, Synthea writes whole lifetimes (hundreds of resources per patient),
rare cohorts mean simulating large populations and throwing most away, and the result is
no longer one small generator you can read. It's worth reconsidering as an optional mode if
users ask for it.

**Interpret Synthea's modules in Python.** Reuse 90+ modules directly. It loses because the
module format has many state types and its own semantics. We'd end up maintaining a second
Synthea, which is the exact trap this proposal avoids.

**Start with the library.** It's cleaner than tables in skills, but it costs a sandbox change,
a Docker change, a new public API we must keep frozen, and a dependency in every generator
that uses it. Phase 2a tells us whether we need any of that.

## Tradeoffs

- **Phase 2a costs tokens.** Tables in skills make prompts longer, and the agent can copy
  numbers wrong. The eval will show both.
- **Phase 2b costs portability.** Generators that import `world` stop being standalone
  scripts.
- **Frozen data means errors can't be fixed in place.** A wrong number in `v1` is fixed in
  `v2`. `v1` keeps the error for anyone pinned to it.
- **References reflect their sources.** US national surveys over-represent some populations
  and miss others. That's the same census bias critics point out in Synthea. We cite sources
  instead of pretending the data is neutral.
- **The eval is partly circular.** Scoring against the same tables the generator used shows
  the agent applied the references correctly, not that the references are right. The tables
  are checked separately: cited sources and a review of each.

## Operability

- **In CI:** unit tests for samplers and checks, the `v1` digest test, and terminology checks
  run against every code in the tables. All offline.
- **Not in CI:** the eval. It costs money and is noisy. It runs by hand at each phase gate,
  results are archived under `eval/results-*`, and a summary goes in the PR.
- **Failure modes:**
  - A wrong table makes every generator that uses it wrong in the same direction. That's
    worse than random guessing because it's consistent. Mitigation: a cited source for every
    table, review before release, and the fidelity eval run against a known-good fixture.
  - Agents ignore the references. The eval shows it. The fix goes in the skills, not the
    library.
- **Debugging:** each table has a version and a source, so any number in a generated record
  can be traced to the table it came from.

## Risks and open questions

- **Licensing (needs checking before release):**
  - NHANES (from NCHS) is US government data with age and sex breakdowns, but I didn't find an explicit license statement. Check the terms.
  - CDC PLACES is public domain but has no age or sex breakdowns, so it's not enough on its own.
  - SNOMED CT redistribution is restricted. Bundle small subsets, as Synthea does.
  - ICD-10-CM and RxNorm are fine to bundle; LOINC needs an attribution notice.
- **Tolerances are guesses.** The lab and demographic thresholds are placeholders until
  Phase 1's baseline.
- **Fidelity at n=1,000 doesn't prove anything for small cohorts.** That's intended: a
  10-patient request doesn't need perfect epidemiology. It does mean the eval says little
  about tiny cohorts.
- **Will host agents read the references?** Unknown until measured. Skills influence
  behaviour; they don't enforce it.
- **Which census table for race, ethnicity and age mix?** Decide in Phase 2a. Default to the
  most recent ACS national estimates.

## Cost and scale

- **Build** (estimates, not measured):
  - Phase 1 takes about 3 to 4 days.
  - Phase 2a takes about 3 days, mostly curation.
  - Phase 2b takes about 4 days.
  - Phase 3 takes about a week.
  - Curating more conditions costs about a day each after the first five.
- **Eval runs:** the headless arm costs about $0.10 per run of 21 cases with DeepSeek. The
  host arm uses agent-subscription tokens, about 70k per case.
- **Runtime:** table lookups and sampling are negligible next to validation, which takes about
  0.7 seconds per 6,000 resources today.
- **Maintenance:** this is the real cost. Every table is a promise to keep it sourced and
  correct. Stay at five conditions until the eval earns more.

## Success and stopping

- **Success:** both arms pass the fidelity checks on the five conditions at n=1,000, and
  validity, adherence and first-try success don't drop.
- **Stop:** if Phase 2a passes, don't build 2b. If neither 2a nor 2b moves fidelity clearly,
  stop and write down why before trying anything bigger.
