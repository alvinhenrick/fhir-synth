"""Note scoring: do clinical notes agree with, and cover, the coded data they sit next to?

Used two ways: the eval scores note cases with `notes`, and the clinical-notes skill's `notes`
check (fhir_synth.validation.skill_checks) feeds `notes_problems` back to the model.

Contradictions are checked by the runner itself (fhir_synth.validation.notes): a stated age or
sex that doesn't match the Patient, a lab value no Observation has, an answer-key `display`
that isn't in the text, a refuted finding that isn't negated, a note outside its encounter.
A note case reuses those and adds what a validator shouldn't demand of every document:

- structure:  there are notes; each is text with a LOINC note type, a date and an encounter;
              plus the runner's structure contradictions
- identity, numbers: the runner's checks
- recall:     conditions and medication requests recorded in an encounter are mentioned in at
              least one of its notes (an admission's H&P and discharge summary split them)
- answer_key: the runner's checks, plus coverage: every fact listed is mentioned (by synonym
              when no `display` is given) and every encounter fact is listed by one of its notes
- variety:    with numbers, names and coded terms masked, how many notes differ

Text matching can't judge whether a note asserts something false ("no diabetes" vs
"diabetes"), so precision is left to the plausibility judge. Thresholds marked "guess" are
provisional until baselines exist.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .notes import (
    FAMILY,
    NEGATION,
    TEXT_TYPES,
    codes_of,
    note_problems,
    note_text,
    patient_of,
    ref_id,
    sentence_at,
    to_date,
)

Resources = list[dict[str, Any]]

RECALL_MIN = 0.9  # guess
ANSWER_KEY_MIN = 0.9  # guess
VARIETY_MIN = 0.5  # guess: share of distinct note skeletons
LOINC = "http://loinc.org"
CATEGORIES = ("structure", "identity", "numbers")

# Abbreviations and lay terms worth accepting as a mention, keyed by code or code prefix.
SYNONYMS: dict[str, list[str]] = {
    "44054006": ["diabetes", "t2dm", "dm2", "dm"],
    "E11": ["diabetes", "t2dm", "dm2", "dm"],
    "73211009": ["diabetes", "dm"],
    "38341003": ["hypertension", "htn", "high blood pressure"],
    "59621000": ["hypertension", "htn", "high blood pressure"],
    "I10": ["hypertension", "htn", "high blood pressure"],
    "13645005": ["copd"],
    "J44": ["copd"],
    "55822004": ["hyperlipidemia", "hld", "dyslipidemia", "high cholesterol"],
    "E78": ["hyperlipidemia", "hld", "dyslipidemia", "high cholesterol"],
    "709044004": ["ckd"],
    "N18": ["ckd"],
    "84114007": ["heart failure", "chf", "hfref", "hfpef"],
    "42343007": ["heart failure", "chf", "hfref", "hfpef"],
    "I50": ["heart failure", "chf", "hfref", "hfpef"],
    "49436004": ["atrial fibrillation", "afib", "a-fib", "af"],
    "I48": ["atrial fibrillation", "afib", "a-fib", "af"],
    "53741008": ["cad", "coronary artery disease"],
    "I25": ["cad", "coronary artery disease"],
    "22298006": ["myocardial infarction", "mi", "stemi", "nstemi", "heart attack"],
    "I21": ["myocardial infarction", "mi", "stemi", "nstemi", "heart attack"],
    "35489007": ["depression", "mdd"],
    "F32": ["depression", "mdd"],
    "F33": ["depression", "mdd"],
    "233604007": ["pneumonia", "cap"],
    "J18": ["pneumonia", "cap"],
    "230690007": ["stroke", "cva"],
    "I63": ["stroke", "cva"],
    "68566005": ["uti", "urinary tract infection"],
    "N39": ["uti", "urinary tract infection"],
}
GENERIC = {
    "disorder", "chronic", "acute", "mellitus", "without", "complications", "complication",
    "unspecified", "essential", "primary", "secondary", "disease", "syndrome", "history",
    "finding", "situation", "other", "specified", "stage", "severe", "moderate", "bilateral",
    "condition", "status", "due", "with", "type", "left", "right", "obstructive", "tablet",
    "tablets", "capsule", "oral", "injection", "solution", "extended", "release", "daily",
}  # fmt: skip
WORD = re.compile(r"[a-z][a-z0-9\-]+")


def _labels(r: dict[str, Any]) -> list[str]:
    cc = r.get("code") or r.get("medicationCodeableConcept") or {}
    out = [cc.get("text", "")] + [c.get("display", "") for c in cc.get("coding") or []]
    return [s.lower() for s in out if s]


def _terms(r: dict[str, Any]) -> set[str]:
    """Strings whose presence in a note counts as mentioning this resource."""
    terms: set[str] = set()
    for code in codes_of(r):
        for key, syns in SYNONYMS.items():
            if code == key or code.startswith(key):
                terms.update(syns)
    for label in _labels(r):
        label = re.sub(r"\(.*?\)", "", label)
        words = [w for w in WORD.findall(label) if w not in GENERIC and not w.isdigit()]
        if r.get("resourceType") == "MedicationRequest":
            words = words[:1]  # the drug name
        terms.update(w for w in words if len(w) >= 4)
    return terms


def _mentioned_at(text: str, terms: set[str]) -> list[int]:
    out = []
    for t in terms:
        out += [m.start() for m in re.finditer(rf"(?<![a-z]){re.escape(t)}(?![a-z])", text)]
    return out


def _spots(text: str, r: dict[str, Any], surface: str) -> list[int]:
    """Where the note mentions r: at its stated surface form if the answer key gives one,
    else wherever a synonym or label word appears (or, for an Observation, its value)."""
    if surface:
        return [m.start() for m in re.finditer(re.escape(surface), text)]
    terms = _terms(r)
    if r.get("resourceType") == "FamilyMemberHistory":
        terms |= {
            w
            for c in r.get("condition") or []
            for label in _labels(c)
            for w in WORD.findall(re.sub(r"\(.*?\)", "", label))
            if w not in GENERIC and len(w) >= 4
        }
    spots = _mentioned_at(text, terms)
    if r.get("resourceType") == "Observation":
        v = (r.get("valueQuantity") or {}).get("value")
        if isinstance(v, int | float):
            spots += [
                m.start() for m in re.finditer(rf"(?<![\d.]){re.escape(f'{v:g}')}(?!\d)", text)
            ]
    return spots


def _is_refuted(r: dict[str, Any]) -> bool:
    vs = r.get("verificationStatus") or {}
    return any(c.get("code") == "refuted" for c in vs.get("coding") or [])


@dataclass
class _Analysis:
    docs: Resources
    problems: dict[str, list[str]]  # structure, identity, numbers, answer_key contradictions
    seen: dict[tuple[str, str, str], bool]  # (encounter, type, id) -> mentioned in some note
    listed: dict[tuple[str, str, str], bool]  # encounter fact -> in some note's answer key
    key_hit: int
    key_all: int
    key_missing: list[str]
    no_key: list[str]  # notes with an empty answer key
    skeletons: list[str]


def _analyze(res: Resources) -> _Analysis:
    by_id = {(r.get("resourceType"), r.get("id")): r for r in res}
    in_encounter: dict[str, Resources] = {}
    for r in res:
        if r.get("resourceType") in ("Condition", "MedicationRequest"):
            if eid := ref_id(r.get("encounter"), "Encounter"):
                in_encounter.setdefault(eid, []).append(r)
    mask_words: set[str] = set()
    for r in res:
        if r.get("resourceType") in ("Condition", "MedicationRequest", "Observation"):
            for label in _labels(r):
                mask_words.update(WORD.findall(label))
        if r.get("resourceType") == "Patient":
            for n in r.get("name") or []:
                mask_words.update(w.lower() for w in [n.get("family") or "", *n.get("given", [])])

    problems: dict[str, list[str]] = {k: [] for k in (*CATEGORIES, "answer_key")}
    for did, category, problem in note_problems(res):
        problems[category].append(f"DocumentReference/{did}: {problem}")

    docs = [r for r in res if r.get("resourceType") == "DocumentReference"]
    seen: dict[tuple[str, str, str], bool] = {}
    listed: dict[tuple[str, str, str], bool] = {}
    key_hit = key_all = 0
    key_missing: list[str] = []
    no_key: list[str] = []
    skeletons: list[str] = []
    for doc in docs:
        did = f"DocumentReference/{doc.get('id')}"
        raw, ctype = note_text(doc)
        ctx = doc.get("context") or {}
        encs = ctx.get("encounter") or []
        eid = ref_id(encs[0] if encs else None, "Encounter")
        missing = []
        if raw is None or not ctype.startswith(TEXT_TYPES):
            missing.append(f"no text attachment ({ctype or 'no contentType'})")
        if not any(c.get("system") == LOINC for c in (doc.get("type") or {}).get("coding") or []):
            missing.append("type is not a LOINC note type")
        if eid is None or ("Encounter", eid) not in by_id:
            missing.append("context.encounter missing or unresolved")
        if not (to_date(doc.get("date")) or to_date((ctx.get("period") or {}).get("start"))):
            missing.append("no date")
        if missing:
            problems["structure"].append(f"{did}: {'; '.join(missing)}")
        if not ctx.get("related"):
            no_key.append(did)
        if raw is None or patient_of(doc) is None:
            continue
        text = raw.lower()

        related: dict[tuple[str, str], str] = {}  # (type, id) -> surface form, "" if none given
        for ref in ctx.get("related") or []:
            rt, _, rid = str(ref.get("reference") or "").partition("/")
            related[(rt, rid)] = str(ref.get("display") or "").strip().lower()
        for fact in in_encounter.get(eid or "", []):
            fkey = (eid or "", fact["resourceType"], fact.get("id", ""))
            surface = related.get(fkey[1:], "")
            seen[fkey] = seen.get(fkey, False) or bool(_spots(text, fact, surface))
            listed[fkey] = listed.get(fkey, False) or fkey[1:] in related

        for (rt, rid), surface in related.items():
            target = by_id.get((rt, rid))
            if target is None or rt in ("Encounter", "Patient", "Practitioner", "Organization"):
                continue
            key_all += 1
            spots = _spots(text, target, surface)
            if rt == "Condition" and _is_refuted(target):
                ok = any(NEGATION.search(sentence_at(text, s)) for s in spots)
            elif rt == "FamilyMemberHistory":
                ok = any(FAMILY.search(sentence_at(text, s)) for s in spots)
            else:
                ok = bool(spots)
            key_hit += ok
            if not ok:
                key_missing.append(f"{did}: {rt}/{rid} not mentioned as listed")

        tokens = [w for w in WORD.findall(re.sub(r"\d", " ", text)) if w not in mask_words]
        skeletons.append(" ".join(tokens))

    return _Analysis(docs, problems, seen, listed, key_hit, key_all, key_missing, no_key, skeletons)


def notes(res: Resources, _: dict[str, Any] | None = None) -> dict[str, Any]:
    """The eval's note score: share of structure, identity, numbers, recall, answer_key and
    variety that pass, with a detail line for each."""
    a = _analyze(res)
    recall_all, recall_hit = len(a.seen), sum(a.seen.values())
    recall_missing = [f"Encounter/{e}: {t}/{i}" for (e, t, i), ok in a.seen.items() if not ok]
    key_all = a.key_all + len(a.listed)
    key_hit = a.key_hit + sum(a.listed.values())

    results: dict[str, tuple[bool, str]] = {}
    if not a.docs:
        results["structure"] = (False, "no DocumentReference resources")
    else:
        for k in CATEGORIES:
            probs = a.problems[k]
            results[k] = (
                not probs,
                f"{len(probs)} problem(s)" + (f", e.g. {probs[0]}" if probs else ""),
            )
        results["recall"] = (
            recall_all > 0 and recall_hit / recall_all >= RECALL_MIN,
            f"{recall_hit}/{recall_all} encounter facts mentioned"
            + (f", e.g. {recall_missing[0]}" if recall_missing else "")
            if recall_all
            else "no conditions or medication requests linked to note encounters",
        )
        contradictions = a.problems["answer_key"]
        results["answer_key"] = (
            not contradictions and key_all > 0 and key_hit / key_all >= ANSWER_KEY_MIN,
            (
                f"{len(contradictions)} contradiction(s), e.g. {contradictions[0]}; "
                if contradictions
                else ""
            )
            + (f"{key_hit}/{key_all} listed and mentioned" if key_all else "no context.related")
            + (f", e.g. {a.key_missing[0]}" if a.key_missing and not contradictions else ""),
        )
        distinct = len(set(a.skeletons)) / len(a.skeletons) if a.skeletons else 0.0
        results["variety"] = (
            distinct >= VARIETY_MIN,
            f"{len(set(a.skeletons))}/{len(a.skeletons)} distinct note skeletons",
        )
    passed = sum(ok for ok, _ in results.values())
    return {
        "notes": round(passed / len(results), 4),
        "notes_detail": {k: d for k, (_, d) in results.items()},
        "notes_failed": [k for k, (ok, _) in results.items() if not ok],
        "notes_count": len(a.docs),
    }


def _examples(items: list[str], k: int = 3) -> str:
    more = f" (and {len(items) - k} more)" if len(items) > k else ""
    return "; ".join(items[:k]) + more


_FACT_TYPES = ("Condition", "MedicationRequest")


def notes_problems(res: Resources) -> list[str]:
    """What the clinical-notes skill requires, worded for the model: notes exist and are
    structured, each carries an answer key, and a visit's notes mention what was recorded at
    it. Contradictions are the runner's own gate, and variety is scored but not required (its
    threshold is a guess)."""
    a = _analyze(res)
    if not a.docs:
        return [
            "The request asks for clinical notes, but there are no DocumentReference resources. "
            "Write one per note, as the clinical-notes skill shows."
        ]
    out = []
    if a.problems["structure"]:
        out.append(
            f"{len(a.problems['structure'])} note(s) are missing parts. Each needs text in "
            "content.attachment (data, base64), a LOINC note type, a date and "
            f"context.encounter naming an Encounter you create: {_examples(a.problems['structure'])}"
        )
    if a.no_key:
        out.append(
            f"{len(a.no_key)} of {len(a.docs)} notes have no answer key. Set context.related to "
            "the resources the note mentions, each with the exact words used in the text as "
            'display, e.g. {"reference": "Condition/<id>", "display": "type 2 diabetes"}; '
            f"the skill's say() helper builds both: {_examples(a.no_key)}"
        )
    if not a.seen and any(r.get("resourceType") in _FACT_TYPES for r in res):
        out.append(
            "No condition or medication request names a note's encounter, so nothing ties what "
            "was recorded at a visit to its notes. Set encounter on the conditions and "
            "medication requests recorded at each visit (Condition.encounter, "
            "MedicationRequest.encounter) and mention them in that visit's notes."
        )
    elif a.seen:
        missed = [f"Encounter/{e}: {t}/{i}" for (e, t, i), ok in a.seen.items() if not ok]
        if len(a.seen) - len(missed) < RECALL_MIN * len(a.seen):
            out.append(
                f"Notes mention {len(a.seen) - len(missed)} of {len(a.seen)} conditions and "
                "medication requests recorded at their encounter. A visit's notes should name "
                "every diagnosis and medication recorded at that visit (assessment and plan): "
                f"{_examples(missed)}"
            )
    return out
