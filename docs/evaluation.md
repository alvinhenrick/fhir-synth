# Evaluation

fhir-synth's product is the generator, not one batch of output. So the eval scores generators:
it hands a request to an author (a coding agent, or the headless loop), takes the
`generate_resources(n, seed)` it writes, runs it, and checks the result the way you'd check
data before trusting it in a test suite.

The cases, checks and reference figures are in the repo's
[`eval/`](https://github.com/alvinhenrick/fhir-synth/tree/main/eval). Everything on this page
can be rerun from there.

## What a pass means

Each case is a plain-English request with expectations attached. The generator runs at the
case's own `n` with `seed=0`, then again at 500 patients, or 1,000 for population cases. A run
passes only when every gate holds:

| Gate | What it checks |
|---|---|
| **valid** | fhir-synth's own validation passes: models, references, offline terminology, timeline. |
| **deterministic** | Two runs with the same seed give the same bytes. |
| **adherence** | The right patient count, the resource types the request asked for, the codes it named. |
| **realism** | The data behaves like the request: prevalence inside the asked range, ages inside the asked band, per-patient trajectories (an FEV1 that declines, an HbA1c every 6 months), nothing before birth or after death, the requested missing data and duplicates. |
| **scales** | The same generator, rerun at 500 or 1,000 patients, still passes. |
| **fidelity** | Where the request leaves the population unspecified, the 1,000-patient run matches published figures: Census age × sex mix, NHIS diagnosed prevalence by age band, NHANES HbA1c control. A gap counts only beyond 3 standard errors. |
| **notes** | On clinical-note cases, notes agree with the coded data, mention the encounter's conditions and medications, carry a complete answer key, and don't all read the same. |

Every reference value in
[`reference.yaml`](https://github.com/alvinhenrick/fhir-synth/blob/main/eval/reference.yaml)
cites the source it was read from. A number that hasn't been checked against a primary source
sits under `unverified`: it's reported but not scored.

An optional LLM judge (`--judge MODEL`) reads one sampled patient per case. It's advisory and
never gates a run, because judges drift.

## Patient-level checks

Cases with `per_patient` rules require every patient to satisfy each listed rule.
For example, `t2dm-a1c` requires a matching diagnosis and exactly three LOINC 4548-4
observations on distinct dates within 365 days of the latest clinical date in the data.
A matching code on another patient's record cannot satisfy the rule. The report includes
sample failing patient IDs in `patient_failures`.

The larger run repeats the determinism, exact population count, adherence, realism and
applicable note checks. Fixed death and pregnancy counts scale proportionally, rounded
to the nearest integer. Runs that needed automatic reference repair record it in `references_repaired`
but still pass. The headless loop sends repairs back to the model as a problem to fix, and
keeps the repaired output only if attempts run out.
The historical scores below predate these stricter checks.

## The cases

27 requests in
[`cases.yaml`](https://github.com/alvinhenrick/fhir-synth/blob/main/eval/cases.yaml), in four
groups:

- **Clinical scenarios (14).** Diabetes labs, hypertension meds, pediatric immunizations,
  penicillin allergy, Medicare claims, CKD labs, inpatient pneumonia, asthma care plans, food
  insecurity screening, family history, vitals, PHQ-9, care teams, a mixed cohort.
- **Behaves like the request (7).** Prevalence targets, a 5-year COPD trajectory, diabetes
  follow-up since diagnosis, deceased patients with nothing recorded after death, pregnancy
  within an age band, a dirty legacy-EHR export with gaps and duplicates.
- **Population fidelity (3).** "A representative sample of US adults", the same for 65 and
  over, and a diabetes panel. The request says nothing about age mix, prevalence or HbA1c
  control, so the generator has to get them from the skills' reference tables.
- **Clinical notes (3).** Diabetes progress notes, ED admission and discharge notes, and notes
  written for NLP testing with an answer key.

## Two ways to author

**Host.** A coding agent writes the generator with only the CLI and the skills, the way you'd
use fhir-synth from Claude Code or Codex. Each case gets a fresh session and the same brief:
start with `fhir-synth skills fhir-synth`, check with `fhir-synth run`, stop when it reports
ok, at most 4 runs. Each generator is scored once.

**Headless.** fhir-synth's own loop calls a model, runs the generator, feeds problems back,
and tries again, up to 3 attempts. The model writes a different generator every time, so
each case runs 3 times and the eval reports both runs passed and cases that passed all three.

## Results

Last seven full runs, December 11–12, 2026:

| Author | Model | Runs passed | Cases passing every run | Cost per full run |
|---|---|---|---|---|
| Host (Claude Code) | Claude Sonnet | 27/27 | 27/27 | not measured |
| Headless loop, v2.7.0 | DeepSeek (`deepseek-chat`) | 69/81 (85%) | 17/27 | $0.33 |
| Headless loop, v2.7.1 | DeepSeek | 68/81 (84%) | 17/27 | $0.35 |
| Headless loop, v2.7.4 | DeepSeek | 66/81 (81%) | 19/27 | $0.37 |
| Headless loop, v2.7.5 | DeepSeek | 78/81 (96%) | 24/27 | $0.36 |
| Headless loop, v2.8.0 | DeepSeek | 70/81 (86%) | 20/27 | $0.36 |
| Headless loop, v2.8.1 | DeepSeek | 66/81 (81%) | 16/27 | $0.36 |
| Headless loop, v2.8.2 | DeepSeek | 68/81 (84%) | 19/27 | $0.33 |

Read the headless numbers as a range, 81–96%, not as any one run. A single full run moves by
about six runs out of 81 on its own: `ed-admission-notes` has passed 3, 0, 0, 3, 1, 2 and 3
runs with little in its path changing, and v2.7.5's 96% now looks like a lucky high. A change
has to beat that swing before one run can show it.

Headless runs average 1.6 attempts and about 25 seconds each, and a full run costs under 40
cents. Versions 2.7.1 to 2.7.5 removed six kinds of failure: ages outside the asked range,
Feb 29 birthdays that crash date math, unrequested deaths that land before a visit, replies cut
off at the model's output limit, a helper handed `new_id()` where it calls `new_id`, and a
disease recorded only as a visit reason with no Condition.

Version 2.8 made the runner stricter and its feedback clearer:

- **2.8.0** rejects clinically impossible data: vitals and labs outside physiological limits,
  systolic below diastolic, sex- or age-impossible codes, observations dated before their
  encounter. It catches real bugs (5 of 88 kept headless generators dated observations months
  before their visit) at the cost of an occasional run that can't fix one in three tries.
- **2.8.1** builds each note's answer key while writing the note. Answer-key wording failures
  fell from three runs to one.
- **2.8.2** names the generator line in sandbox errors and gives the import for common FHIR
  class mistakes. Runs ending in a crash fell from five to two, and first-try passes rose to
  47 of 81.

What still fails most: clinical notes (4 of 9 runs in the latest), mostly answer-key wording
and visit facts missing from a note, and lab trajectories in `copd-trajectory`.

`summarize.py` prints every miss with its reason, and the generator that caused it is kept for
replay.

## Reproduce it

```bash
git clone https://github.com/alvinhenrick/fhir-synth && cd fhir-synth
uv sync --all-extras --group eval
python eval/run_eval.py --arm generate --model deepseek/deepseek-chat   # headless, needs a key
python eval/summarize.py
```

`--only <case-id> ...` runs a subset, `--repeat` changes runs per case, and `--no-scale` skips
the bigger rerun. Each headless generator is kept as `eval/results/generate/<case>/gen-<k>.py`,
so a failure can be read and replayed. The host brief and scoring steps are in
[`eval/README.md`](https://github.com/alvinhenrick/fhir-synth/blob/main/eval/README.md).

## What this doesn't tell you

- **One model per arm.** Host is Claude Sonnet in Claude Code; headless is DeepSeek. Other
  models will score differently, and the eval doesn't say by how much.
- **Small samples.** Three runs per case is enough to see a pattern, not to rank two close
  versions. After one fix, a rerun of 7 cases saw a case the fix couldn't touch drop from
  3/3 to 2/3.
- **Host variance isn't measured.** Each host generator is scored once. Measuring spread
  means briefing fresh agents again.
- **Self-graded.** The cases and the realism checks were written by the same project they
  score. The population figures are external; everything else is the author's judgment of
  what a request means.
- **Coarse on purpose.** Realism checks ranges, not distributions, so reasonable choices
  aren't punished. Data that passes can still be clinically odd in ways no check looks for.
- **Offline terminology.** A code that can't be right fails. A real code used for the wrong
  concept passes, unless the case names the codes it expects.
