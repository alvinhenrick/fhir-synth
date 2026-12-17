"""Clinical notes that contradict the coded data next to them.

Checks every DocumentReference with a text attachment for things that are plainly wrong,
not matters of style:

- structure:  text that doesn't decode; an encounter that belongs to another patient; a note
              dated outside its encounter (discharge notes may trail by 2 days)
- identity:   a stated age or sex ("62-year-old female", "62 yo F") that doesn't match the
              Patient at the note date; another patient's full name in the text (unless a
              Practitioner in the output has that name: "Dr. William Harris" is the clinician)
- numbers:    a value written next to a known analyte (HbA1c 7.4%, BP 132/84, HR, weight, BMI,
              eGFR, LDL, SpO2) that matches none of the patient's Observations dated on or
              before the note. Goals and thresholds ("goal <7%") are skipped
- answer_key: a `context.related` entry that doesn't resolve or belongs to another patient;
              a `display` (the note's own words for that fact) that isn't in the text; a refuted
              Condition whose words aren't in a negated sentence; a FamilyMemberHistory whose
              words aren't in a sentence naming a relative; and, once a note has an answer
              key, a Condition or MedicationRequest of its encounter that the note names
              (the coded display for a condition, the drug name for a medication) but the
              key leaves out

Whether a note mentions everything it should, and how varied notes are, are quality
questions; the eval measures those (eval/notes.py).
"""

from __future__ import annotations

import base64
import re
from datetime import date, datetime, timedelta
from typing import Any

Resource = dict[str, Any]

DISCHARGE_SLACK = timedelta(days=2)
CONTEXT_TYPES = (
    "Patient",
    "Encounter",
    "Practitioner",
    "PractitionerRole",
    "Organization",
    "Location",
)
TEXT_TYPES = ("text/plain", "text/markdown")

# analyte -> (pattern: group 1 = text between name and value, group 2 = value; LOINC codes)
ANALYTES: dict[str, tuple[re.Pattern[str], set[str]]] = {
    "HbA1c": (
        re.compile(r"\b(?:hba1c|a1c|hemoglobin a1c)\b([^0-9\n]{0,15})(\d+(?:\.\d+)?)\s*%"),
        {"4548-4", "17856-6"},
    ),
    "heart rate": (
        re.compile(r"\b(?:hr|heart rate|pulse(?!\s*ox))\b([^0-9\n]{0,10})(\d{2,3})\b(?!\s*/)"),
        {"8867-4"},
    ),
    "weight": (
        re.compile(r"\b(?:weight|wt)\b([^0-9\n]{0,10})(\d+(?:\.\d+)?)\s*kg\b"),
        {"29463-7", "3141-9"},
    ),
    "BMI": (re.compile(r"\bbmi\b([^0-9\n]{0,10})(\d+(?:\.\d+)?)"), {"39156-5"}),
    "eGFR": (
        re.compile(r"\begfr\b([^0-9\n]{0,15})(\d+(?:\.\d+)?)"),
        {"33914-3", "48642-3", "48643-1", "62238-1", "98979-8", "69405-9"},
    ),
    "LDL": (
        re.compile(r"\bldl(?:-c)?\b([^0-9\n]{0,15})(\d+(?:\.\d+)?)"),
        {"2089-1", "13457-7", "18262-6"},
    ),
    "SpO2": (
        re.compile(r"\b(?:spo2|o2 sat|oxygen saturation)\b([^0-9\n]{0,10})(\d{2,3})\s*%"),
        {"59408-5", "2708-6"},
    ),
}
BP = re.compile(r"\b(?:bp|blood pressure)\b([^0-9\n]{0,15})(\d{2,3})\s*/\s*(\d{2,3})")
SYSTOLIC, DIASTOLIC = {"8480-6"}, {"8462-4"}
NOT_A_VALUE = re.compile(r"[<>≤≥]|goal|target|under|below|above")

AGE_SEX = re.compile(
    r"\b(\d{1,3})\s*(?:-|\s)?\s*(?:year|yr)s?(?:-|\s)old\s+(male|female|man|woman|boy|girl|m|f)\b"
    r"|\b(\d{1,3})\s*(?:yo|y/o|y\.o\.)\s+(male|female|man|woman|m|f)\b"
    r"|\b(\d{1,3})\s?(m|f)\b(?=[\s,.])"
)
FEMALE = {"female", "woman", "girl", "f"}
MALE = {"male", "man", "boy", "m"}

NEGATION = re.compile(
    r"\b(no|denies|denied|deny|negative|neg|without|ruled out|r/o|not|absence of|absent|free of)\b"
    r"|\(-\)"
    r"|^\s*-(?=[a-z])"  # "-cough": a minus glued to the finding means absent; "- cough" is a bullet
)
FAMILY = re.compile(
    r"\b(family|fhx|fh|mother|father|mom|dad|sister|brother|parent|parents|sibling|"
    r"grandmother|grandfather|aunt|uncle|son|daughter|maternal|paternal)\b"
)


# ── helpers (also used by eval/notes.py) ─────────────────────────────────


def to_date(value: Any) -> date | None:
    if not isinstance(value, str) or len(value) < 4:
        return None
    try:
        if len(value) == 4:
            return date(int(value), 1, 1)
        if len(value) == 7:
            return date(int(value[:4]), int(value[5:7]), 1)
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def ref_id(ref: dict[str, Any] | None, rtype: str) -> str | None:
    r = (ref or {}).get("reference", "")
    return r.split("/", 1)[1] if isinstance(r, str) and r.startswith(f"{rtype}/") else None


def patient_of(r: Resource) -> str | None:
    for f in ("subject", "patient"):
        if pid := ref_id(r.get(f), "Patient"):
            return pid
    return None


def note_text(doc: Resource) -> tuple[str | None, str]:
    """(decoded text, or None if a text attachment won't decode; content type)."""
    for c in doc.get("content") or []:
        att = c.get("attachment") or {}
        data = att.get("data")
        if data:
            ctype = att.get("contentType", "")
            try:
                return base64.b64decode(data).decode("utf-8"), ctype
            except (ValueError, UnicodeDecodeError):
                return None, ctype
    return None, ""


def codes_of(r: dict[str, Any]) -> list[str]:
    cc = r.get("code") or r.get("medicationCodeableConcept") or {}
    return [c.get("code", "") for c in cc.get("coding") or [] if c.get("code")]


def sentence_at(text: str, pos: int) -> str:
    start = max(text.rfind(".", 0, pos), text.rfind("\n", 0, pos)) + 1
    ends = [i for i in (text.find(".", pos), text.find("\n", pos)) if i != -1]
    return text[start : min(ends) if ends else len(text)]


def age_on(birth: date, day: date) -> int:
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))


def _num_eq(written: str, value: float) -> bool:
    decimals = len(written.split(".")[1]) if "." in written else 0
    return round(value, decimals) == float(written) or abs(value - float(written)) < 1e-6


def _obs_values(obs: list[Resource], codes: set[str], until: date) -> list[float]:
    out = []
    for o in obs:
        d = to_date(o.get("effectiveDateTime")) or to_date(
            (o.get("effectivePeriod") or {}).get("start")
        )
        if d and d > until:
            continue
        for part in [o] + list(o.get("component") or []):
            if codes & set(codes_of(part)) and "valueQuantity" in part:
                v = part["valueQuantity"].get("value")
                if isinstance(v, int | float):
                    out.append(float(v))
    return out


def _full_names(p: Resource) -> list[str]:
    out = []
    for n in p.get("name") or []:
        fam = (n.get("family") or "").lower()
        out += [f"{g.lower()} {fam}" for g in n.get("given") or [] if fam and g]
    return out


def _named_as(r: Resource) -> list[str]:
    """Words that plainly name r in a note: a Condition's coded display or text without its
    semantic tag ("Hypertension (disorder)" -> "hypertension"); a medication's drug name."""
    cc = r.get("code") or r.get("medicationCodeableConcept") or {}
    labels = [cc.get("text", "")] + [c.get("display", "") for c in cc.get("coding") or []]
    out: set[str] = set()
    for label in labels:
        label = re.sub(r"\(.*?\)", "", str(label or "")).strip().lower()
        if r.get("resourceType") == "MedicationRequest":
            label = next((w for w in re.findall(r"[a-z][a-z\-]*", label) if len(w) >= 4), "")
        if len(label) >= 4:
            out.add(label)
    return sorted(out)


def _is_refuted(r: Resource) -> bool:
    vs = r.get("verificationStatus") or {}
    return any(c.get("code") == "refuted" for c in vs.get("coding") or [])


# ── the check ────────────────────────────────────────────────────────────


def note_problems(resources: list[Resource]) -> list[tuple[str, str, str]]:
    """(DocumentReference id, category, problem) for every contradiction found."""
    by_key = {(r.get("resourceType"), r.get("id")): r for r in resources}
    patients = {r["id"]: r for r in resources if r.get("resourceType") == "Patient" and "id" in r}
    obs_by_pt: dict[str, list[Resource]] = {}
    for r in resources:
        if r.get("resourceType") == "Observation" and (pid := patient_of(r)):
            obs_by_pt.setdefault(pid, []).append(r)
    names = {pid: _full_names(p) for pid, p in patients.items()}
    clinicians = {
        n for r in resources if r.get("resourceType") == "Practitioner" for n in _full_names(r)
    }
    in_encounter: dict[str, list[Resource]] = {}
    for r in resources:
        if r.get("resourceType") in ("Condition", "MedicationRequest"):
            if e := ref_id(r.get("encounter"), "Encounter"):
                in_encounter.setdefault(e, []).append(r)

    out: list[tuple[str, str, str]] = []
    for doc in resources:
        if doc.get("resourceType") != "DocumentReference":
            continue
        did = str(doc.get("id"))

        def add(category: str, problem: str, did: str = did) -> None:
            out.append((did, category, problem))

        raw, ctype = note_text(doc)
        if not ctype.startswith(TEXT_TYPES):
            continue  # PDFs, images and links aren't read
        if raw is None:
            add("structure", "attachment.data isn't base64 UTF-8 text")
            continue
        pid = patient_of(doc)
        if pid is None or pid not in patients:
            continue  # reference checks report a missing subject
        ctx = doc.get("context") or {}
        day = to_date(doc.get("date")) or to_date((ctx.get("period") or {}).get("start"))
        encs = ctx.get("encounter") or []
        eid = ref_id(encs[0] if encs else None, "Encounter")
        enc = by_key.get(("Encounter", eid)) if eid else None
        if enc is not None:
            if patient_of(enc) != pid:
                add("structure", f"context.encounter Encounter/{eid} belongs to another patient")
            elif day:
                per = enc.get("period") or {}
                start = to_date(per.get("start"))
                end = to_date(per.get("end")) or start
                if start and end and not (start <= day <= end + DISCHARGE_SLACK):
                    add("structure", f"note dated {day} but its encounter ran {start} to {end}")
        text = raw.lower()
        day = day or date.today()
        patient = patients[pid]

        birth = to_date(patient.get("birthDate"))
        m = AGE_SEX.search(text)
        if m:
            age_s = m.group(1) or m.group(3) or m.group(5)
            sex_s = m.group(2) or m.group(4) or m.group(6)
            if birth and abs(int(age_s) - age_on(birth, day)) > 1:
                add(
                    "identity",
                    f"says {age_s} years old; the patient is {age_on(birth, day)} on {day} "
                    "(compute age from birthDate at each note's date)",
                )
            g = patient.get("gender")
            if (g == "male" and sex_s in FEMALE) or (g == "female" and sex_s in MALE):
                add("identity", f"says {sex_s!r}; the patient's gender is {g}")
        # a namesake in a big cohort is still this patient's own name, and a clinician's name
        # is the clinician's even when a generated patient shares it
        own = set(names[pid]) | clinicians
        for other, full in names.items():
            hit = next(
                (
                    n
                    for n in full
                    if n not in own
                    and n in text
                    and re.search(rf"(?<![a-z]){re.escape(n)}(?![a-z])", text)
                ),
                None,
            )
            if other != pid and hit:
                add("identity", f"names another patient ({hit.title()}, Patient/{other})")
                break

        obs = obs_by_pt.get(pid, [])
        for name, (pattern, codes) in ANALYTES.items():
            for m in pattern.finditer(text):
                if NOT_A_VALUE.search(m.group(1)):
                    continue
                if not any(_num_eq(m.group(2), v) for v in _obs_values(obs, codes, day)):
                    add(
                        "numbers",
                        f"{name} {m.group(2)} matches none of the patient's Observations on or "
                        "before the note (create the Observation first and write its value)",
                    )
        for m in BP.finditer(text):
            if NOT_A_VALUE.search(m.group(1)):
                continue
            sys_ok = any(_num_eq(m.group(2), v) for v in _obs_values(obs, SYSTOLIC, day))
            dia_ok = any(_num_eq(m.group(3), v) for v in _obs_values(obs, DIASTOLIC, day))
            if not (sys_ok and dia_ok):
                add(
                    "numbers",
                    f"BP {m.group(2)}/{m.group(3)} matches none of the patient's blood pressure "
                    "Observations on or before the note",
                )

        listed: set[tuple[str, str]] = set()
        for ref in ctx.get("related") or []:
            rt, _, rid = str(ref.get("reference") or "").partition("/")
            if rt not in CONTEXT_TYPES:
                listed.add((rt, rid))
            target = by_key.get((rt, rid))
            if target is None:
                continue  # reference checks report it
            if rt in CONTEXT_TYPES:
                continue  # who and where, not a fact the note states
            if patient_of(target) != pid:
                add("answer_key", f"context.related {rt}/{rid} belongs to another patient")
                continue
            surface = str(ref.get("display") or "").strip().lower()
            if not surface:
                continue
            spots = [m.start() for m in re.finditer(re.escape(surface), text)]
            if not spots:
                add(
                    "answer_key",
                    f"context.related {rt}/{rid} display {surface!r} isn't in the note text "
                    "(list only what this note says, in its words: have the function that writes "
                    "each note return its own related list, adding each fact as it writes it)",
                )
            elif rt == "Condition" and _is_refuted(target):
                if not any(NEGATION.search(sentence_at(text, s)) for s in spots):
                    add(
                        "answer_key",
                        f"refuted Condition/{rid} {surface!r} isn't negated in the text",
                    )
            elif rt == "FamilyMemberHistory":
                if not any(FAMILY.search(sentence_at(text, s)) for s in spots):
                    add(
                        "answer_key",
                        f"FamilyMemberHistory/{rid} {surface!r} has no relative in its sentence",
                    )

        if listed and eid:  # an answer key was started: it covers what the note names
            for fact in in_encounter.get(eid, []):
                key = (fact["resourceType"], str(fact.get("id")))
                if key in listed or patient_of(fact) != pid:
                    continue
                word = next(
                    (
                        w
                        for w in _named_as(fact)
                        if re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", text)
                    ),
                    None,
                )
                if word:
                    add(
                        "answer_key",
                        f"names {word!r} ({key[0]}/{key[1]}) but context.related doesn't list it "
                        "(list every coded fact of the encounter that the note mentions)",
                    )
    return out


def check_resources(resources: list[Resource]) -> list[dict[str, Any]]:
    """Contradicting notes, grouped like the terminology checks: resourceType, id, problems."""
    grouped: dict[str, list[str]] = {}
    for did, _, problem in note_problems(resources):
        grouped.setdefault(did, []).append(problem)
    return [
        {"resourceType": "DocumentReference", "id": did, "problems": probs}
        for did, probs in grouped.items()
    ]
