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
| **story** | On the patient-story cases, the run passes the `story` check: one placeholder Patient, no Person, full dates on or before `ANCHOR`, the name only in Patient.name, ids only as ids and references, nothing empty. |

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
A matching code on another patient's record cannot satisfy the rule. A rule can exempt
patients younger than `min_age_months` on the data's latest date: `peds-immunizations` wants
MMR only from 15 months, when the first dose is due. The report includes sample failing
patient IDs in `patient_failures`.

The larger run repeats the determinism, exact population count, adherence, realism and
applicable note checks. Fixed death and pregnancy counts scale proportionally, rounded
to the nearest integer. Runs that needed automatic reference repair record it in `references_repaired`
but still pass. The headless loop sends repairs back to the model as a problem to fix, and
keeps the repaired output only if attempts run out.
Runs before 2.9 were scored without these checks; the results below say which is which.

## The cases

31 requests in
[`cases.yaml`](https://github.com/alvinhenrick/fhir-synth/blob/main/eval/cases.yaml), in five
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
- **Patient stories (4).** One placeholder patient's history, to load onto a test patient who
  already exists elsewhere: a year of diabetes care, a first pregnancy through delivery, a
  9-year-old's asthma flare with an ED visit and follow-up, and a heart failure admission with
  a discharge summary. The first was added in 2.12 (runs before v2.12.0 are out of 27 cases),
  the other three after 2.12.1 (runs before then are out of 28).

## Two ways to author

**Host.** A coding agent writes the generator with the MCP tools and the skills, the way you'd
use fhir-synth from Claude Code. `eval/run_host.py` starts a fresh `claude -p` session per run
with only the fhir-synth MCP server and file tools, and without your own settings or
instructions. Every session gets the same brief: start with `get_skill("fhir-synth")`, check
with `run_generator`, stop when it reports ok, at most 4 runs. Each case runs 3 times, and the
session log records which tools each run called.

**Headless.** fhir-synth's own loop calls a model, runs the generator, feeds problems back,
and tries again, up to 3 attempts. The model writes a different generator every time, so
each case runs 3 times and the eval reports both runs passed and cases that passed all three.

## Results

### Host: Claude Sonnet over MCP

December 31, 2026, 31 cases, 3 fresh sessions each:

| | Runs passed | Cases passing every run |
|---|---|---|
| Before the fixes below | 91/93 (98%) | 29/31 |
| After | 93/93 | 31/31 |

All four patient stories passed their story checks on every run. Every session called
`run_generator`; five needed a second or third call after it flagged something. A session took
20 to 100 seconds, notes and stories the longest (two more ran long while the Mac slept), and all 93 came to about $20 at API prices.

Both failures were real:

- `prenatal` run 3 crashed at 500 patients. A pregnancy earlier than the first visit week left
  an empty list, and the next line indexed it. The agent had only checked at 15 patients.
  `run_generator` now reruns a passing generator at 200 patients with `seed + 1`, as the
  headless loop already did; on the failing generator it reports the crash, and on the other
  two it passes.
- `story-pregnancy` run 1 coded the glucose challenge as `14771-0`, a fasting glucose in
  mmol/L, with the display text of `1504-0`. Every gate passed: the code exists, and nothing
  compares display text to the code. No skill listed the gestational diabetes screening codes;
  `vitals-and-labs` now does. All three fresh runs used `1504-0`.

Both cases were rerun with fresh sessions: `prenatal` passed 3 of 3, `story-pregnancy` 2 of 3.
The third failed on the case itself: it coded the pregnancy as SNOMED `72892002` "Normal
pregnancy", which the case didn't list, and its last prenatal visit fell on the delivery day,
which a "visits on distinct dates" rule rejected. Both are clinically fine, so the case now
accepts that code and drops that rule. The old wrong-glucose generator still fails the case.

The other 87 runs came from sessions before the 200-patient rerun existed; they passed the
eval's own 500-patient rerun.

### Headless: DeepSeek

Version 2.9 changed what a pass means, so its runs aren't comparable with the earlier ones.
Every patient now has to meet the request, not just the cohort, and the 500-patient rerun
repeats those checks. A generator that gave one patient three HbA1c results and four patients
none used to pass `t2dm-a1c`; it fails now.

Under these checks, December 14, 2026:

| Author | Model | Runs passed | Cases passing every run | Cost per full run |
|---|---|---|---|---|
| Headless loop, v2.9.2 | DeepSeek (`deepseek-chat`) | 60/81 (74%) | 13/27 | $0.37 |
| Headless loop, v2.11.1 | DeepSeek (`deepseek-chat`) | 63/81 (78%) | 13/27 | $0.36 |
| Headless loop, v2.11.3 | DeepSeek (`deepseek-chat`) | 68/81 (84%) | 17/27 | $0.68 |
| Headless loop, v2.12.0 | DeepSeek (`deepseek-chat`) | 70/84 (83%) | 17/28 | $0.47 |

The v2.9.2 run scored 55/81 as it ran. Six failures were the eval's own bugs, fixed in 2.9.3: the
500-patient rerun scaled fixed counts as proportions ("5 of them have died" became exactly 125
deaths at 500), it rescored note variety at a size where variety naturally falls, and the
runner crashed on a generator that returned a Python `date`. Rescoring the kept generators
with the fixed rules gives 60; the run lost to the crash isn't counted. This is the baseline
for 2.9.

**v2.11.1** is scored with the same rules, plus a stricter trajectory check (2.9.5): each
code is its own series, and a patient with no matching data fails. Three runs more than the
baseline is inside the normal swing (below), so the total doesn't prove much. What changed
underneath does:

| | v2.9.2 | v2.11.1 |
|---|---|---|
| Model-class crashes in rejected attempts | 25 | 3 |
| Passed on the first try | 44/81 | 51/81 |
| Model calls per run | 2.63 | 2.43 |
| Clinical-note cases (9 runs) | 0 passed | 6 passed |

Three changes did that. Generators write plain dicts instead of `fhir.resources` objects, so
the runner reports every bad field at once instead of crashing on the first one (2.11). The
clinical-notes skill names its own check, so a note set with no answer key is sent back to the
model instead of passing as valid FHIR (2.10). Skill selection picks up to six skills: at
four, the diabetes progress-note request dropped clinical-notes 3 times in 8, and the model
never saw the note pattern (2.11.1).

Other cases lost runs, which is why the total barely moved. One loss was the eval's own rule:
`peds-immunizations` went from 2/3 to 0/3 because its 500-patient rerun required MMR for every
child, including 12-to-14-month-olds who aren't due yet. A per-patient rule can now
exempt children under an age (`min_age_months`). Rescored that way, two of the three runs
pass; the third still leaves 10 of 488 children over 15 months without MMR.
`legacy-dirty` is a real miss: it asks for 50 records, 3 of them duplicates, and two
generators returned 53.

**v2.11.3** adds verified code tables to the skills and fixes the codes they already had.
Every LOINC, SNOMED CT, RxNorm, ICD-10-CM, CVX and CPT code the skills write was looked up on
HL7's terminology server, and 20 were wrong: "EGD with biopsy" coded as a phobic disorder,
empagliflozin as a methotrexate injector, glipizide as glyburide, codes that don't exist.
`eval/audit_skill_codes.py` reruns that check. The skill also now says counts inside a
request are part of `n`.

| | v2.11.1 | v2.11.3 |
|---|---|---|
| Runs passed | 63/81 | 68/81 |
| Cases passing every run | 13/27 | 17/27 |
| Final run valid | 76/81 | 80/81 |
| Passed on the first try | 51/81 | 54/81 |
| Rejections for an invented code | 12 | 8 |

Eight runs over the baseline is just past the normal swing, and part of the gain is the eval,
not the generators: `peds-immunizations` went from 0 to 2 because its MMR rule stopped failing
infants who aren't due yet. `copd-trajectory` (1 to 2, FEV1 codes) and `copd-trajectory` (1 to 2, FEV1 codes) gained; `ed-admission-notes` fell from 2 to
0, each run for a different reason, a case that has swung from 0 to 3 before.

**Cost doubled** for this run, from $0.36 to $0.68, with the same 2.4 model calls per run: each
call cost about twice as much, across nearly every case. The skills grew by only a few tables,
which doesn't account for it. The eval records dollars, not tokens, so it can't yet say
whether the prompt, the reply or DeepSeek's prompt cache changed. Treat the cost column as
unexplained until it does.

**v2.12.0** adds the patient-story skill and its case. On the 27 cases it shares with v2.11.3
it passes the same 68 of 81, with 17 cases passing every run: nothing in 2.12 touches a cohort
request, and the cases that moved (t2dm-a1c up two, copd-trajectory down one) are inside the
swing. The new case passed 2 of 3. `generate` chose the patient-story skill every time, and
the third run passed the story check too, then failed at 500 patients: its notes say "Seen by
Dr. William Harris", and with 500 generated patients one of them had that name, which the
note gate reads as a note naming another patient. That's the gate mistaking a clinician for a
patient, not the story.

The run finished in two parts: the DeepSeek account ran out of credit after 17 cases, and the
other 11 were rerun once it was topped up. Cost came back down to $0.47 for 84 runs, with
calls per run unchanged (2.5): each call cost about $0.0022, against $0.0035 for v2.11.3 and
$0.0018 for v2.11.1, with prompts that only grew. That points at DeepSeek's side (pricing or
prompt caching) rather than fhir-synth, but without token counts it stays a guess.

Earlier runs, under the cohort-level checks, December 11–12:

| Author | Model | Runs passed | Cases passing every run | Cost per full run |
|---|---|---|---|---|
| Host (Claude Code, CLI) | Claude Sonnet | 27/27, one run each | 27/27 | not measured |
| Headless loop, v2.7.0 | DeepSeek | 69/81 (85%) | 17/27 | $0.33 |
| Headless loop, v2.7.1 | DeepSeek | 68/81 (84%) | 17/27 | $0.35 |
| Headless loop, v2.7.4 | DeepSeek | 66/81 (81%) | 19/27 | $0.37 |
| Headless loop, v2.7.5 | DeepSeek | 78/81 (96%) | 24/27 | $0.36 |
| Headless loop, v2.8.0 | DeepSeek | 70/81 (86%) | 20/27 | $0.36 |
| Headless loop, v2.8.1 | DeepSeek | 66/81 (81%) | 16/27 | $0.36 |
| Headless loop, v2.8.2 | DeepSeek | 68/81 (84%) | 19/27 | $0.33 |

Read those as a range, 81–96%, not as any one run. A single full run moves by about six runs
out of 81 on its own: `ed-admission-notes` passed 3, 0, 0, 3, 1, 2 and 3 runs with little in
its path changing. A change has to beat that swing before one run can show it.

Headless runs average about 2.6 model calls and a full run costs under 40 cents. Versions 2.7
and 2.8 removed whole kinds of failure: ages outside the asked range, Feb 29 birthdays, replies
cut off at the output limit, clinically impossible values (the plausibility gate), answer keys
that don't match the note, and sandbox errors with no line number.

**Why first attempts fail.** Since 2.9.1 each rejected attempt is recorded. In the v2.9.2 run,
36 of 81 first attempts were rejected: 29 crashed while running, mostly building
`fhir.resources` classes with a wrong field (a dict where `Claim.total` needs Money,
`lifeCycleStatus` for `lifecycleStatus`); 3 used an invalid code; the rest were static checks,
plausibility and the bigger-run probe. Almost all were fixed on a retry. None were IDs,
references or dates, and no run needed its references repaired. In v2.11.1, 30 first attempts
were rejected; model-class errors, the biggest group before, dropped to 2 of the 27 with a
recorded reason.

**What still fails most** (v2.12.0):

- **Fixed counts.** "5 of them have died" and "5 pregnant women" came back as 0 in three runs
  (`deceased-elderly` once, `prenatal` twice).
- **Notes.** 5 of the 14 failures: an invented SNOMED code that survived three tries, a recall
  miss, two runs that ended invalid, and the clinician-named-like-a-patient case above.
- **Per-patient rules and population mix at scale.** 36 of 475 children without a due vaccine,
  56 of 1,000 diabetes patients without a medication, and one US-adults run off the age mix
  and hypertension prevalence.
- **Trajectories.** Two `copd-trajectory` runs with 5 and 8 of 10 patients off the required
  direction.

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
- **Host runs are scored against a case set that passed them.** Three runs per case found two
  real bugs and one case rule of mine that was wrong. 93 of 93 says the path is solid on these
  31 requests, not that a fourth run couldn't fail.
- **Self-graded.** The cases and the realism checks were written by the same project they
  score. The population figures are external; everything else is the author's judgment of
  what a request means.
- **Coarse on purpose.** Realism checks ranges, not distributions, so reasonable choices
  aren't punished. Data that passes can still be clinically odd in ways no check looks for.
- **Offline terminology.** A code that can't be right fails. A real code used for the wrong
  concept passes, unless the case names the codes it expects.
