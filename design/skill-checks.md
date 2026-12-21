# Skill checks: a skill's own rules, run in the loop

Status: built, December 14, 2026.

## Summary

A skill can name deterministic checks that only make sense when that skill is in use. When
`generate()` picks the skill, it runs those checks after a run passes and sends the failures
back to the model, the same way it already handles the n=200 probe and repaired references.
The first one is `notes`: every note has an encounter, an answer key, and mentions what was
recorded at its visit. The checks are static code; which ones run follows from the skills the
model chose. That keeps the boundary we agreed on: infrastructure is static, scenario logic
is generated.

## Problem

Clinical notes are the largest failure class left. In the v2.9.2 eval, dm-progress-notes
failed 3 of 3, and none of its three generators used the answer-key pattern at all: no
`context.related`, no `say()`, one note template for 60 notes. The clinical-notes skill was
selected for that prompt every time we checked (twice per case, three notes cases).

The loop never told the model. The runner's notes gate checks contradictions: a stated age
that doesn't match the patient, a value no Observation has, a `display` that isn't in the
text. A note with no answer key has nothing to contradict, so it passes the runner. Only the
eval, after the loop has finished, checks that the key exists, covers the visit, and that
notes differ (`eval/notes.py`: structure, recall, answer_key, variety).

The runner can't simply demand an answer key from every DocumentReference. A request for
"patients with a scanned referral letter attached" wants a DocumentReference and no key.
Whether a key is required depends on what was asked, and the skill choice is our signal
for that.

## Goals and non-goals

Goals:
- The headless loop feeds back the clinical-notes skill's own rules: structure, answer key,
  recall.
- One implementation, used by the loop and the eval, so they can't drift.
- A host agent (Claude Code over MCP) can ask for the same checks.

Non-goals:
- A general rules engine, or checks written by the model. The contract experiment showed
  model-written checks fail good data about half the time. Version 2 (2026-12-20: two scorer
  gaps fixed, codes limited to the skills' tables, clearer per-patient wording) still agreed
  with the hand-written checks on only 48 of 90 runs. Most misses named one exact code where
  valid data used another for the same concept; hand checks accept a group (prefixes plus
  alternatives), which a model doesn't do reliably.
- Judging whether a note is clinically right ("no diabetes" vs "diabetes"). Text matching
  can't; that stays with the plausibility judge.
- Checks for other skills now. The mechanism allows them; each needs its own evidence first.

## Design

**Skills name checks.** A new optional frontmatter field, an fhir-synth extension like
`resource_types` and `always`:

```yaml
name: clinical-notes
resource_types: [DocumentReference]
checks: [notes]
```

The loader reads it into `Skill.checks: list[str]`. An unknown name is a load-time warning,
not an error, so a user skill can't break generation.

**Checks are code in the package.** `src/fhir_synth/validation/skill_checks.py` holds a
registry, `CHECKS: dict[str, Callable[[list[dict]], list[str]]]`. Each check takes the
resources and returns problems worded for the model, the way every other gate does. `notes`
moves the logic out of `eval/notes.py` into the package and reuses `validation/notes.py`
helpers. The eval then imports it from the package, so the loop and the eval judge notes the
same way.

**What `notes` blocks on**, per note set:

| Rule | Blocking | Why |
|---|---|---|
| Each DocumentReference has text, a LOINC note type, a date, an encounter | yes | Already in the eval's `structure`; cheap and unambiguous |
| Each note has a non-empty `context.related` | yes | The failure we saw: no key at all |
| At least 90% of the Conditions and MedicationRequests recorded in a note's encounter are mentioned by one of its notes | yes | The eval's `recall`; misses were mostly medications |
| Some Condition or MedicationRequest names a note's encounter (when there are any) | yes | The eval fails recall when nothing is linked; found in the first real runs, below |
| Notes differ (at least 50% distinct skeletons) | advisory at first | The 50% threshold is a guess; forcing variety on a bad threshold makes the model churn |

**Where it runs.**
- `generate()`: after a run passes, run the checks of every chosen skill. Failures join the
  late problems (repairs, probe) and are fed back; if attempts run out, the loop keeps the
  output and lists the problems in `probe_problems`. A check can't make the result worse than
  today: the fallback is the same valid data.
- `fhir-synth run --check notes` and MCP `run_generator(checks=["notes"])`: opt-in, because
  the runner doesn't know which skills a host agent read. The clinical-notes skill tells the
  agent to pass it. Failures there make the run fail, like any other gate.
- Not inferred from the output. Seeing a DocumentReference doesn't tell us a key was wanted.

## Alternatives considered

- **Runner always requires an answer key on DocumentReference.** Simplest, and wrong for
  requests that want documents without one. Rejected.
- **Leave it to the eval (today).** The model never learns; dm-progress-notes stays at 0/3.
- **Stronger skill wording only.** The skill already says to build the key, with a sketch.
  The model had it and skipped it. Text without a check doesn't hold.
- **An LLM judge in the loop.** Costs a call per run, drifts, and isn't deterministic.
  Rejected for gating; fine as advisory later.
- **Model-written checks from the prompt.** Measured: 35 to 48 of 85 verdicts agreed with
  hand-written checks. Not usable as a gate.

## Tradeoffs

- Up to one extra model call on runs whose notes fail, only when the clinical-notes skill is
  chosen.
- The recall threshold (90%) is provisional. Too strict and the loop spends attempts chasing
  it; the fallback caps the damage at three calls.
- A frontmatter field is a small public contract for user skills. Unknown names warn instead
  of failing, so it can grow without breaking anyone.
- Skill selection becomes load-bearing for notes. If the model doesn't pick clinical-notes,
  the checks don't run, which is today's behavior, not a regression.

## Operability

- Each rejected attempt already records its stage and problems (`attempt_history`); skill
  check failures show up there as `stage 'skill check: notes'`, so the eval and `run.json`
  say which rule fired and how often.
- Problems carry the resource id and an example ("Encounter/x: MedicationRequest/y not
  mentioned"), so a failure is debuggable from the summary alone.
- No new dependencies, services or files at runtime.

## Verification

- Unit tests per rule: a note set missing a key, missing encounter, missing a medication;
  one that passes.
- The eval imports the package check; `eval/notes.py` scores stay the same on the kept
  generators (a refactor check).
- Rerun the three notes cases, 3 runs each, before and after. Success: dm-progress-notes
  goes from 0/3 to at least 2/3 without the other two notes cases dropping. Then a full eval.

## Open questions

- Variety: make it blocking after we see its numbers in the loop, or keep it advisory?
- Should `generate()` also run the checks of skills it didn't choose when the output clearly
  needs them? Not now: that's the inference we rejected above.
- Which skill is next? Candidates with evidence: none yet. Longitudinal trajectories depend on
  the request's numbers, so they don't fit a fixed skill check.

## Results (December 14, 2026)

Built as designed, plus the linking rule above. 341 tests pass.

Rerun of the three notes cases with deepseek-chat (batch 20261214T100504, 3 runs each):
8 of 9 passed, and dm-progress-notes went 3/3 against 0/3 in the v2.9.2 eval. **The check never
fired**: every generator used the answer-key pattern on its first try. So that run doesn't show
the check moving anything; the swing is run-to-run variance in whether the model follows the
skill.

Three more dm-progress-notes runs: 0 of 3. Two crashed on all three attempts (model-class
validation errors, a date compared with a datetime, code indexing a model as a dict). The third
passed the runner with full answer keys but linked no condition or medication to any encounter.
The eval failed it on recall, and the check, as first built, skipped recall when nothing was
linked, so it let the run through. That's the drift this design is meant to prevent; the check
now reports it, and on the kept generators the check and the eval agree on every one that runs.

What this says:
- The mechanism works and closes a real blind spot, but in 12 real runs it caught one failure,
  on the last attempt, too late to help.
- Most notes failures in this sample are crashes, not missing keys: model-class errors and
  helpers that index a FHIR model like a dict (the skill's `say()` handles both; models write
  their own). That's the generic crash class, not something a notes check can fix.
- Known gap: the eval's `answer_key` also wants 90% of listed facts mentioned; the check only
  wants a key to exist. Add coverage if it shows up as the reason a run fails.
