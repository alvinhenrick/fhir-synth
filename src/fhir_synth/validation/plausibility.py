"""Values and codes that can't be true for the patient they describe.

Blocking problems are things that can't happen: a vital or lab outside physiological limits or
in a unit its LOINC code doesn't use, a systolic pressure below its diastolic, a sex-specific
code for a patient of the other birth sex, a pregnancy code at age 4, an event at age 130, an
observation dated before the encounter it references. Warnings are things that are unusual but real: a medication with no reason, a medication ordered
before the onset of its reason, an observation dated well after its encounter.

Every message carries a check id (`[PL-VALUE]`, ...) so results can be counted by check. Codes
and units missing from the data files aren't checked: passing means nothing we know how to check
is wrong, not that the record is plausible. See design/plausibility-gate.md.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import cache
from importlib.resources import files
from typing import Any

from fhir_synth.validation.terminology import ICD10, ICD10CM, LOINC, SNOMED
from fhir_synth.validation.timeline import DATE_FIELDS, PERIOD_FIELDS, _before, _parts, _patient_of

Resource = dict[str, Any]

UCUM = "http://unitsofmeasure.org"
BIRTHSEX = "http://hl7.org/fhir/us/core/StructureDefinition/us-core-birthsex"
SYSTOLIC, DIASTOLIC = "8480-6", "8462-4"
MATERNITY_AGES = (9, 64)  # provisional, see data/plausibility/maternity.csv
MAX_AGE = 125
ENCOUNTER_SLACK = timedelta(days=1)

_SYSTEMS = {"icd-10-cm": (ICD10CM, ICD10), "snomed": (SNOMED,)}

# Common non-UCUM spellings, keyed lowercase without spaces.
_UNIT_ALIASES = {
    "mmhg": "mm[Hg]",
    "bpm": "/min",
    "beats/min": "/min",
    "beats/minute": "/min",
    "{beats}/min": "/min",
    "breaths/min": "/min",
    "breaths/minute": "/min",
    "{breaths}/min": "/min",
    "°c": "Cel",
    "degc": "Cel",
    "c": "Cel",
    "°f": "[degF]",
    "degf": "[degF]",
    "f": "[degF]",
    "lb": "[lb_av]",
    "lbs": "[lb_av]",
    "in": "[in_i]",
    "kg/m^2": "kg/m2",
    "kg/m²": "kg/m2",
    "meq/l": "meq/L",
    "x10^9/l": "10*9/L",
    "10^9/l": "10*9/L",
    "x10^3/ul": "10*3/uL",
    "10^3/ul": "10*3/uL",
    "k/ul": "10*3/uL",
    "x10^6/ul": "10*6/uL",
    "10^6/ul": "10*6/uL",
    "m/ul": "10*6/uL",
    "x10^12/l": "10*12/L",
    "10^12/l": "10*12/L",
    "iu/l": "U/L",
    "ml/min/1.73m2": "mL/min/{1.73_m2}",
    "ml/min/1.73m²": "mL/min/{1.73_m2}",
    "ml/min/{1.73m2}": "mL/min/{1.73_m2}",
}


@dataclass
class Report:
    """`errors` is grouped like the other checks (resourceType, id, problems); `warnings` are
    flat messages; `by_check` counts every finding, blocking or advisory, by check id."""

    errors: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    by_check: Counter[str] = field(default_factory=Counter)


# ── data ─────────────────────────────────────────────────────────────────


def _rows(name: str) -> list[dict[str, str]]:
    text = files("fhir_synth.validation").joinpath("data", "plausibility", name).read_text()
    lines = [line for line in text.splitlines() if line and not line.startswith("#")]
    return list(csv.DictReader(lines))


@cache
def value_limits() -> dict[str, dict[str, tuple[float, float, str]]]:
    """LOINC code → UCUM unit → (low, high, name)."""
    out: dict[str, dict[str, tuple[float, float, str]]] = defaultdict(dict)
    for r in _rows("value_limits.csv"):
        out[r["loinc"]][r["unit"]] = (float(r["low"]), float(r["high"]), r["name"])
    return dict(out)


@cache
def _known_units() -> dict[str, str]:
    """Lowercased unit → canonical UCUM, for every unit in the limits file plus aliases."""
    units = {u.lower(): u for per in value_limits().values() for u in per}
    return units | _UNIT_ALIASES


@cache
def sex_specific() -> list[tuple[str, str, str, str]]:
    """(system key, code or prefix, sex, name)."""
    return [(r["system"], r["code"], r["sex"], r["name"]) for r in _rows("sex_specific.csv")]


@cache
def maternity() -> list[tuple[str, str, str]]:
    return [(r["system"], r["code"], r["name"]) for r in _rows("maternity.csv")]


def _matches(key: str, listed: str, system: str, code: str) -> bool:
    if system not in _SYSTEMS[key]:
        return False
    if key == "snomed":
        return code == listed
    return code.replace(".", "").upper().startswith(listed)


# ── helpers ──────────────────────────────────────────────────────────────


def _codings(concept: Any) -> list[tuple[str, str, str]]:
    if not isinstance(concept, dict):
        return []
    return [
        (c.get("system", ""), c["code"], c.get("display") or c["code"])
        for c in concept.get("coding") or []
        if isinstance(c, dict) and isinstance(c.get("code"), str)
    ]


def _loinc(concept: Any) -> str | None:
    return next((code for system, code, _ in _codings(concept) if system == LOINC), None)


def _number(q: Any) -> float | None:
    if not isinstance(q, dict):
        return None
    v = q.get("value")
    return float(v) if isinstance(v, int | float) and not isinstance(v, bool) else None


def _unit(q: dict[str, Any]) -> str | None:
    raw = q.get("code") if q.get("system") == UCUM else None
    raw = raw or q.get("unit") or q.get("code")
    if not isinstance(raw, str) or not raw.strip():
        return None
    return _known_units().get(raw.replace(" ", "").lower(), raw)


def _date(value: Any) -> date | None:
    p = _parts(value)
    return date(*p) if p and len(p) == 3 else None


def _age_bounds(born: Any, when: Any) -> tuple[int, int] | None:
    """(youngest, oldest) the patient could be at *when*, given dates of any precision."""
    b, w = _parts(born), _parts(when)
    if not b or not w:
        return None
    years = w[0] - b[0]
    if len(b) == 3 and len(w) == 3:
        age = years - (1 if (w[1], w[2]) < (b[1], b[2]) else 0)
        return age, age
    return years - 1, years


def _birth_sex(patient: Resource) -> tuple[str | None, bool]:
    """('female' | 'male' | None, whether it came from us-core-birthsex)."""
    for ext in patient.get("extension") or []:
        if isinstance(ext, dict) and ext.get("url") == BIRTHSEX:
            sex = {"F": "female", "M": "male"}.get(ext.get("valueCode", ""))
            return sex, True
    gender = patient.get("gender")
    return (gender if gender in ("female", "male") else None), False


def _event_date(r: Resource) -> Any:
    for f in ("onsetDateTime", "performedDateTime", "recordedDate", "effectiveDateTime"):
        if r.get(f):
            return r[f]
    for f in ("onsetPeriod", "performedPeriod", "period"):
        if isinstance(r.get(f), dict) and r[f].get("start"):
            return r[f]["start"]
    return None


def _all_dates(r: Resource) -> list[Any]:
    out = [r.get(f) for f in DATE_FIELDS]
    for f in PERIOD_FIELDS:
        per = r.get(f) or {}
        out += [per.get("start"), per.get("end")]
    return [v for v in out if v]


# ── checks ───────────────────────────────────────────────────────────────


def _value_findings(loinc: str, q: dict[str, Any]) -> list[tuple[str, str, bool]]:
    """(check, message, blocking) for one LOINC-coded quantity."""
    limits = value_limits().get(loinc)
    value = _number(q)
    if limits is None or value is None:
        return []
    unit = _unit(q)
    if unit is None:
        return []
    name = next(iter(limits.values()))[2]
    if unit in limits:
        low, high, _ = limits[unit]
        if not low <= value <= high:
            return [
                (
                    "PL-VALUE",
                    f"{loinc} {name} {value:g} {unit} is outside the physiological limits "
                    f"{low:g}–{high:g} {unit}; sample values within them",
                    True,
                )
            ]
        return []
    allowed = ", ".join(limits)
    if unit in _known_units().values():
        return [("PL-VALUE", f"{loinc} {name} in {unit}; use {allowed}", True)]
    return [("PL-UNIT", f"{loinc} {name} in unrecognized unit {unit!r}; expected {allowed}", False)]


def _observation(r: Resource) -> list[tuple[str, str, bool]]:
    out: list[tuple[str, str, bool]] = []
    code = _loinc(r.get("code"))
    if code and isinstance(r.get("valueQuantity"), dict):
        out += _value_findings(code, r["valueQuantity"])
    bp: dict[str, float] = {}
    for comp in r.get("component") or []:
        if not isinstance(comp, dict):
            continue
        c = _loinc(comp.get("code"))
        q = comp.get("valueQuantity")
        if c and isinstance(q, dict):
            out += _value_findings(c, q)
            if c in (SYSTOLIC, DIASTOLIC) and (v := _number(q)) is not None:
                bp[c] = v
    if SYSTOLIC in bp and DIASTOLIC in bp and bp[SYSTOLIC] < bp[DIASTOLIC]:
        out.append(_bp_message(bp[SYSTOLIC], bp[DIASTOLIC]))
    return out


def _bp_message(systolic: float, diastolic: float) -> tuple[str, str, bool]:
    return (
        "PL-BP",
        f"systolic {systolic:g} is below diastolic {diastolic:g}; "
        "check the order of the blood pressure values",
        True,
    )


def _coded_findings(r: Resource, patient: Resource | None) -> list[tuple[str, str, bool]]:
    if patient is None or r.get("resourceType") not in ("Condition", "Procedure"):
        return []
    out: list[tuple[str, str, bool]] = []
    sex, explicit = _birth_sex(patient)
    ages = _age_bounds(patient.get("birthDate"), _event_date(r))
    for system, code, display in _codings(r.get("code")):
        for key, listed, need, _ in sex_specific():
            if sex and sex != need and _matches(key, listed, system, code):
                hint = (
                    f"give it to a {need} patient or pick another code"
                    if explicit
                    else f"give it to a {need} patient, pick another code, or set "
                    "us-core-birthsex if the record describes a transgender patient"
                )
                out.append(
                    (
                        "PL-SEX",
                        f"{code} ({display}) applies only to birth sex {need}, but the "
                        f"patient's is {sex}; {hint}",
                        True,
                    )
                )
                break
        lo, hi = MATERNITY_AGES
        if ages and (ages[1] < lo or ages[0] > hi):
            for key, listed, _ in maternity():
                if _matches(key, listed, system, code):
                    out.append(
                        (
                            "PL-PREG-AGE",
                            f"{code} ({display}) at age {ages[1] if ages[1] < lo else ages[0]}; "
                            f"pregnancy codes belong to patients aged {lo}–{hi}",
                            True,
                        )
                    )
                    break
    return out


def _max_age(r: Resource, patient: Resource | None) -> list[tuple[str, str, bool]]:
    if patient is None:
        return []
    for when in _all_dates(r):
        ages = _age_bounds(patient.get("birthDate"), when)
        if ages and ages[0] > MAX_AGE:
            return [
                (
                    "PL-MAX-AGE",
                    f"dated {when}, when the patient would be {ages[0]}; "
                    f"keep events within a lifespan (under {MAX_AGE})",
                    True,
                )
            ]
    return []


def _medication(
    r: Resource, by_id: dict[str, Resource], has_condition: set[str]
) -> list[tuple[str, str, bool]]:
    if r.get("resourceType") not in ("MedicationRequest", "MedicationStatement"):
        return []
    out: list[tuple[str, str, bool]] = []
    reasons = [x for x in r.get("reasonReference") or [] if isinstance(x, dict)]
    pid = _patient_of(r)
    if not reasons and not r.get("reasonCode") and pid not in has_condition:
        out.append(("PL-NO-REASON", "medication with no reason and no Condition", False))
    started = _parts(r.get("authoredOn") or r.get("effectiveDateTime"))
    for ref in reasons:
        cond = by_id.get(str(ref.get("reference", "")))
        onset = _parts((cond or {}).get("onsetDateTime"))
        if started and onset and _before(started, onset):
            out.append(
                (
                    "PL-REASON-ORDER",
                    f"ordered before the onset of {ref['reference']} "
                    f"({cond and cond.get('onsetDateTime')})",
                    False,
                )
            )
    return out


def _encounter_window(r: Resource, by_id: dict[str, Resource]) -> list[tuple[str, str, bool]]:
    if r.get("resourceType") != "Observation":
        return []
    enc = by_id.get(str((r.get("encounter") or {}).get("reference", "")))
    when = _date(r.get("effectiveDateTime"))
    period = (enc or {}).get("period") or {}
    start, end = _date(period.get("start")), _date(period.get("end")) or _date(period.get("start"))
    if not (when and start and end):
        return []
    span = f"{period.get('start')} to {period.get('end')}"
    if when < start - ENCOUNTER_SLACK:
        return [
            (
                "PL-ENC-BEFORE",
                f"dated {r['effectiveDateTime']}, before its encounter ({span}) started; "
                "date each observation within the encounter it references, or reference "
                "the encounter it belongs to",
                True,
            )
        ]
    if when > end + ENCOUNTER_SLACK:
        return [
            ("PL-ENC-AFTER", f"dated {r['effectiveDateTime']}, after its encounter ({span})", False)
        ]
    return []


def check_resources(resources: list[Resource]) -> Report:
    patients = {r["id"]: r for r in resources if r.get("resourceType") == "Patient" and "id" in r}
    by_id = {f"{r.get('resourceType')}/{r.get('id')}": r for r in resources}
    has_condition = {
        pid for r in resources if r.get("resourceType") == "Condition" and (pid := _patient_of(r))
    }

    report = Report()
    bp_times: dict[tuple[str, str], dict[str, tuple[float, Resource]]] = defaultdict(dict)
    for r in resources:
        if r.get("resourceType") == "Patient":
            continue
        patient = patients.get(_patient_of(r) or "")
        findings: list[tuple[str, str, bool]] = []
        if r.get("resourceType") == "Observation":
            findings += _observation(r)
            code, v = _loinc(r.get("code")), _number(r.get("valueQuantity"))
            pid, when = _patient_of(r), r.get("effectiveDateTime")
            if code in (SYSTOLIC, DIASTOLIC) and v is not None and pid and when:
                bp_times[(pid, when)][code] = (v, r)
        findings += _coded_findings(r, patient)
        findings += _max_age(r, patient)
        findings += _medication(r, by_id, has_condition)
        findings += _encounter_window(r, by_id)
        _add(report, r, findings)

    for pair in bp_times.values():
        if SYSTOLIC in pair and DIASTOLIC in pair and pair[SYSTOLIC][0] < pair[DIASTOLIC][0]:
            _add(report, pair[SYSTOLIC][1], [_bp_message(pair[SYSTOLIC][0], pair[DIASTOLIC][0])])
    return report


def _add(report: Report, r: Resource, findings: list[tuple[str, str, bool]]) -> None:
    problems = []
    for check, message, blocking in findings:
        report.by_check[check] += 1
        text = f"[{check}] {message}"
        if blocking:
            problems.append(text)
        else:
            report.warnings.append(f"{r.get('resourceType')}/{r.get('id')}: {text}")
    if problems:
        report.errors.append(
            {"resourceType": r.get("resourceType"), "id": r.get("id"), "problems": problems}
        )
