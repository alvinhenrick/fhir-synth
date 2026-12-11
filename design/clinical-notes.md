# Clinical notes that agree with the coded data

**Status:** Skill and runner checks built; both arms pass every note check · **Date:** 2026-12-11

## Summary

Generated records get clinical notes (DocumentReference with plain-text content). Every fact in
a note comes from the coded resources: the same conditions, medications, lab values, name, age
and sex. Each note also carries an answer key, `context.related`, pointing to the resources it
mentions.

- **Facts first, prose second.** The generator builds the coded facts for an encounter, then
  renders the note from them. The agent writes a phrase bank once, at authoring time, so the
  model's writing ability goes into variety while the run stays seeded, free and deterministic.
- **Measure first.** Phase 0 adds note cases and offline consistency checks to the eval, and
  measures what agents already produce with today's `diagnostics-documents` skill. Phase 1 (a
  skill) happens only if that falls short.

## Result (2026-12-11)

We skipped the Phase 0 gate and wrote the skill straight away. The answer-key conventions
(`context.related` with surface forms, and refuted Conditions for negation) are invented
here, so no agent produces them unprompted and a baseline couldn't have made the skill
unnecessary. The checks were still built first, and the current skills were run once as a
"before".

Scores are from `eval/notes.py` on the three note cases, all rescored with the final checker:

| | before | skill only | skill + runner checks |
|---|---|---|---|
| host (Sonnet), cases passing every check | 0/3 | 3/3 | **3/3** |
| headless (DeepSeek), cases passing every check | 0/3 (1 invalid) | 0/3 (1 invalid) | **1/3** (3/3 valid) |
| headless, cases with no contradictions | 0/3 | 0/3 | **3/3** |

- **Host, before:** none of the three cases had an answer key. The diabetes notes put a weight
  in every note with no Observation behind it.
- **Host, after:** every check passes on all three cases.
- **Headless:** numbers and recall are fixed in the diabetes case. It still gets the answer key
  wrong (`display` re-typed rather than reused, so it doesn't match the text), sometimes states
  ages that are off, and fills one template per case (18 distinct out of 75 notes). The ED case
  produced an invalid generator in all three runs: a terminology error, a sandbox TypeError, and
  a 500-line file cut off mid-string.
- **Why headless lags:** nothing tells it. `fhir-synth run` and the headless repair loop only
  see validation errors, and the note checks live in the eval. Two host agents said the same
  thing unprompted.

What changed from the proposal:

- **Answer-key entries carry the note's exact words** in `Reference.display`. A synonym table
  could never keep up: good notes say "degenerative joint disease", "LBP" and "CVA". Extraction
  tests get gold mention strings, and the checker matches them exactly.
- **Recall is per encounter,** so an admission's H&P and discharge summary can split the facts
  between them.
- **Refuted Conditions get `clinicalStatus` inactive** and category encounter-diagnosis, which
  keeps US Core compliance at 1.0.
- **Found along the way:** three sandbox traps. `[a, *rest]` silently nests the list, and
  `{**d}` and `a, *b = xs` fail. All three are now in the meta-skill.
- **Fixed in my own checker:** "pulse oximetry 93 %" was read as a pulse of 93.

Human read (10 notes in `eval/results/sample-notes.md`, gitignored): the notes are consistent
but read assembled. Examples are "No complaints of coronary artery disease" (a diagnosis negated
as if it were a symptom), sentences starting lower-case ("fever ruled out."), and "patient's
dad". Good enough for extraction testing, not for demos.

**Runner checks (done).** `fhir_synth.validation.notes` now fails a run on contradictions:
- structure: text that won't decode, a note outside its encounter or tied to another
  patient's encounter
- identity: wrong stated age or sex, another patient's name
- numbers: values no Observation has
- answer key: a `display` missing from the text, a refuted finding not negated, a family
  entry with no relative

PDFs, notes without encounters, and answer-key entries without `display` aren't judged.
Context references (Encounter, Practitioner, ...) aren't facts. The eval reuses these checks
and adds recall, answer-key coverage and variety.

- **Headless:** with that feedback it fixed its own notes inside the retry loop. All three
  cases are valid with no contradictions, and the NLP case passes every check.
- **What was left for headless:** coverage, which only the eval measured. The ED notes listed
  no answer key at all, and the diabetes notes listed too few facts (see below).
- **Host:** the runner caught a real gap the eval's 90% threshold had let through. One
  author style wrote "Diabetes" while the answer key said "t2dm". The fresh agent hit it on
  its first run and fixed it.

Checker bugs found by running it against real output, all fixed and tested: "Neg for X" and
"-X" weren't counted as negation (a spaced "- X" is still a bullet); "pulse oximetry 93"
read as a pulse; recall demanded every fact in every note of an encounter; synonyms were
judged instead of the note's own words.

**Answer-key completeness (done).** The runner can't see whether a request asked for an
answer key, but a note shows it: once `related` lists a fact, the key must cover every
Condition and MedicationRequest of the note's encounter that the note names, by coded
display (semantic tag stripped) or, for a medication, the drug name. No synonym tables, so
it stays precise. A note with no key is never asked for one.

- **Why:** the headless diabetes gap (235/364) was entirely MedicationRequests the notes
  named but the key left out: 129 of them, "metformin" 60 times.
- **False positives:** none across all 27 saved generators per arm. The only note it flags
  is that headless diabetes run, with exactly those 129.
- **Headless rerun:** all three note cases score notes 1.0 in 2 attempts each (diabetes
  584/584, NLP 276/276, ED 144/156). The ED notes listing a key this time is model variance,
  not this check, which can't demand one.
- **Bug found by the rerun:** at n=500 two patients shared a name ("Matthew Smith") and the
  identity check called the note's own patient "another patient". It now ignores names the
  note's patient also has, and matches whole words only (so "Ann Smith" isn't found inside
  "Joann Smith").

## Context

**First user: NLP extraction testing (decided 2026-12-11).** People building or testing clinical
NLP and LLM extraction: pulling conditions, medications and lab values out of text. RAG and
demo users come later, if at all. They need text with a known
right answer. Real notes can't be shared, and notes written freely by an LLM have no ground
truth, because nobody knows what's in them.

**Synthea already writes notes.** I checked its source. `ClinicalNoteExporter` fills one
Freemarker template (`templates/notes/note.ftl`) per encounter. The result is exported as a
DocumentReference typed 34117-2 (History and physical) plus a DiagnosticReport. The notes agree
with the codes by construction, but every one has the same shape ("Patient is presenting with
…", "Patient has a history of …"), a single note type, and no negation, abbreviations,
reasoning or per-author style. A model trained or tested on them learns the template.

**What we can beat it on:** consistency *with* variety, several note types, and an explicit
answer key. Consistency alone is not a differentiator.

**Where fhir-synth stands today:**

- `diagnostics-documents` lists the LOINC note types and says to use base64 `data`.
- The meta-skill shows the base64 one-liner, and `base64` is on the sandbox allowlist.
- Nothing says notes must agree with the codes, and the eval has no case that asks for notes.

## Goals and non-goals

**Goals**

- Notes never contradict the coded record: patient identity, active conditions, medications
  and numbers.
- Notes vary: section order, phrasing, abbreviations, negated findings and author style differ
  across notes and authors.
- Every note says what it is evidence for (`context.related`), so a consumer can score
  extraction without parsing.
- Generators stay seeded, offline and deterministic. Rendering 1,000 patients costs nothing.

**Non-goals**

- Notes indistinguishable from real ones, or calibrated to real abbreviation and typo rates.
- PDF, C-CDA, scanned images or non-English notes.
- Running an LLM inside the generator.

## Proposed design

### The pattern (taught in the skill)

```
facts  = build_encounter(rng, patient, date)   # Conditions, Observations, MedicationRequests
author = AUTHORS[rng.randrange(len(AUTHORS))]  # style: abbreviations, section order, terseness
text   = render(rng, facts, author, NOTE_TYPE) # phrase bank -> sections -> text
doc    = DocumentReference(type=LOINC note type, subject, context.encounter, date,
                           context.related=[refs to every fact the text mentions],
                           content=[attachment(text/plain, base64(text))])
```

- **Facts first.** The note is rendered *from* resources that already exist, never the reverse.
  If a value is in the text, it's in a resource.
- **The phrase bank is agent-written, per generator.** For example, 5–10 phrasings per section,
  synonyms (HTN / hypertension / high blood pressure), negated review-of-systems lines ("denies
  chest pain") and 2–4 author styles. fhir-synth doesn't ship the bank, because a shared one
  would collapse every user's notes into one template, which is the Synthea problem again.
- **Note types follow the encounter.** Progress note (11506-3) for ambulatory follow-up,
  History and physical (34117-2) for admission, Discharge summary (18842-5) for discharge,
  Consultation note (11488-4) for referrals.
- **Negation and family history are allowed only from facts too.** "Denies chest pain" is
  fine. "Family history of diabetes" needs a FamilyMemberHistory resource.
- **Assertion status is part of the answer key.** Extraction testing is mostly about getting
  present, absent and family-history mentions apart. So a negated finding worth testing ("no
  history of diabetes") is coded as a Condition with `verificationStatus` refuted, and a family
  mention as FamilyMemberHistory. Both are listed in `context.related` like any other fact. The
  fidelity checks already skip refuted conditions, so prevalence is unaffected.

### Checks (eval, offline, deterministic)

A new `notes` module next to `realism` and `fidelity`. For each DocumentReference:

| check | rule |
|---|---|
| structure | decodes as UTF-8; `contentType` is text/plain or text/markdown; LOINC note type; subject is the patient; `context.encounter` resolves; note date inside the encounter period |
| identity | the name in the note is the patient's name; a stated age matches birthDate at the note date; stated sex matches gender |
| numbers | every value written next to a known analyte (HbA1c, BP, HR, weight, BMI, eGFR, LDL, SpO2) equals an Observation for that patient on that encounter date |
| recall | every encounter-diagnosis Condition and every MedicationRequest authored in the encounter is mentioned (display text, drug name, or a small abbreviation table) |
| answer key | `context.related` resolves, belongs to the same patient, and covers what the recall check found; every refuted Condition and FamilyMemberHistory it lists is mentioned in the text |
| variety | after masking numbers and names, the share of distinct notes and distinct sentences across the cohort (thresholds are a guess until the baseline) |

Only the plausibility judge checks *precision*: whether the note asserts something the record
contradicts. Text-matching can't tell "diabetes" from "no diabetes" or "mother had diabetes",
and a checker that pretends it can would be worse than none.

### Phases

**Phase 0: baseline (about half a day, under $0.20)**

- Add three eval cases:
  - **diabetes follow-up:** progress notes over two years, including A1c values in the text
  - **ED visit:** an H&P on admission and a discharge summary
  - **mixed-specialty panel:** 50 patients, any note types
- Implement the checks above, then run both arms.
- **Exit:** if both arms pass, keep the checks and stop.

**Phase 1: skill (1–2 days, only if Phase 0 falls short)**

- A `clinical-notes` skill, or a rewrite of the notes half of `diagnostics-documents`. It
  teaches the facts-first pattern, a section layout per note type, how to build a phrase bank
  and author styles, `context.related` as the answer key, and size limits.
- Its example shows the *shape* of a bank, kept small on purpose so agents don't copy it.
- **Exit:** rerun the eval; both arms pass consistency, and the variety numbers clear the
  thresholds set from the Phase 0 baseline.

**Phase 2: optional LLM rewrite (not planned)**

- `fhir-synth notes --model M` would rewrite rendered notes into freer prose for a sample.
  Output is cached by bundle digest; it is reproducible only from the cache, not the seed.
- Every rewrite is re-checked with the same checks, and rejected if it breaks a fact.
- **Build only if** a real user needs human-quality prose and Phase 1's notes read too
  mechanical. For extraction testing it would hurt: a rewrite can lose facts or blur the
  answer key, so it stays unplanned.

## Alternatives considered

- **Do nothing.** The notes skill exists, and agents may already render notes from facts.
  Possible; Phase 0 is that test.
- **The LLM writes each note at generation time.** The prose would be better, but it breaks
  seeded determinism, cost grows with n, the sandbox has no network, and a free-form note can
  invent facts. Kept only as the optional, re-checked Phase 2.
- **fhir-synth ships one note template (the Synthea approach).** Consistent and cheap, but
  every user gets identical notes, so it fails the variety goal.
- **Notes first, codes extracted from them.** This inverts ground truth: extraction errors
  become the "truth". Rejected.
- **Consistency checks in the runner instead of the eval.** The structure and identity checks
  could move there later if agents keep getting them wrong. Recall, numbers and variety
  are quality judgments, so they stay in the eval like realism and fidelity.

## Tradeoffs

- **A finite phrase bank repeats at large n.** 1,000 patients from 8 phrasings per section will
  read as samey. The variety metric makes that visible; it doesn't fix it.
- **The number check covers only analytes it knows.** A note saying "troponin 0.4" isn't
  checked. The analyte list is extended as cases need it.
- **Recall depends on a synonym table,** so an unusual phrasing fails recall falsely. I'd
  rather have false failures I can read than a fuzzy matcher I can't reason about.
- **Generators get longer,** because phrase banks are code. That's accepted: the generator
  remains the single artifact, readable and seeded.

## Operability

- Checks are pure Python over the bundle, with no network. Each failure names the note, the
  fact and the rule ("note DocumentReference/dr-17 says HbA1c 7.9; Observation on 2025-03-02
  is 7.4").
- **Size:** about 1.5 KB of text per note, about 2 KB after base64. 1,000 patients × 6 notes is
  about 12 MB, which is fine for files and for `fhir-synth run`.
- **Judge cost:** cents per run on DeepSeek. The Anthropic key in `.env` currently fails
  authentication.

## Risks and open questions

- **Notes can agree and still read like forms.** The checks can't catch that; only reading
  can. Mitigation: you read 10 notes from each arm at the end of Phase 0 and again after
  Phase 1. That's a human gate, on purpose.
- **Variety thresholds are guesses** until the baseline exists. I'll set them from Phase 0 and
  Synthea-style output, not before.
- **Decided: the first user is NLP extraction testing.** The answer key and varied phrasing
  are the core, assertion status is in scope, and Phase 2 stays unplanned.
- **Open: text/plain or markdown.** I'd go with text/plain with upper-case section headers,
  which is closest to what EHR exports look like.

## Success and stop

- **Success:** both arms pass structure, identity, numbers and recall on all note cases;
  `context.related` is present and correct; variety clears the Phase 0 thresholds; the judge
  finds them plausible; and your 10-note read says "reads like a note".
- **Stop at Phase 0** if both arms already pass.
- **Don't build Phase 2** without a named user who needs it.
