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

Last full run: v2.7.4, December 11, 2026.

| Author | Model | Runs passed | Cases passing every run | Cost |
|---|---|---|---|---|
| Host (Claude Code) | Claude Sonnet | 27/27 | 27/27 | not measured |
| Headless loop | DeepSeek (`deepseek-chat`) | 66/81 (81%) | 19/27 | $0.37 for all 81 runs |

Headless runs average 1.6 attempts and about 25 seconds each; 46 of 81 pass validation on the
first attempt. Across the last three full runs (v2.7.0, v2.7.1, v2.7.4) the headless loop
passed 69, 68 and 66 of 81: flat, within what three runs per case can resolve.

Versions 2.7.1 to 2.7.4 each removed one kind of failure: ages outside the asked range, Feb 29
birthdays that crash date math, unrequested deaths that land before a visit, replies cut off at
the model's output limit, and a helper handed `new_id()` where it calls `new_id`. None of them
came back in this run. What's left is spread thin:

- **`htn-meds` (0/3).** The request names an encounter, a blood pressure and a medication but
  not a Condition, and every run recorded hypertension only as the visit's reason.
- **The note cases (2/9).** Each miss is different: a note value with no Observation behind
  it, answer-key wording missing from the note, a negation the note doesn't state, notes that
  read too alike, three crashes.
- **One-off slips elsewhere (5).** A provider taxonomy code labelled as SNOMED, a run with no
  encounters, a missing-data rate over its range, a trajectory that doesn't decline, metformin
  not started at diagnosis.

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
