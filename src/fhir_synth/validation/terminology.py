"""Offline terminology checks: catch codes that cannot be right, without a terminology server.

Two kinds of check, both certain (no false "maybe"):

* **Required bindings.** FHIR `code` elements (``gender``, ``status``, ``intent``, ...) must come
  from a fixed value set. `fhir.resources` knows those values but doesn't enforce them.
* **Code-system shape.** LOINC and NPI carry a Luhn check digit and SNOMED CT a Verhoeff check
  digit, so an invented code usually fails arithmetic. ICD-10-CM, RxNorm, CVX, CPT, HCPCS and NDC
  have fixed formats. Misspelled system URIs are flagged too.

What this can't do: tell a real-but-wrong code (a valid LOINC for the wrong test) from the right
one. That needs a terminology server or per-case expectations.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from typing import Any

from pydantic import BaseModel

from fhir_synth.spec import get_fhir_version, get_resource_class

# Value sets fhir.resources truncates with "+" that synthetic data hits constantly (R4/R4B).
_FULL_ENUMS_R4: dict[tuple[str, str], list[str]] = {
    ("Observation", "status"): [
        "registered", "preliminary", "final", "amended", "corrected",
        "cancelled", "entered-in-error", "unknown",
    ],
    ("Encounter", "status"): [
        "planned", "arrived", "triaged", "in-progress", "onleave",
        "finished", "cancelled", "entered-in-error", "unknown",
    ],
    ("DiagnosticReport", "status"): [
        "registered", "partial", "preliminary", "final", "amended", "corrected",
        "appended", "cancelled", "entered-in-error", "unknown",
    ],
}  # fmt: skip

LOINC = "http://loinc.org"
SNOMED = "http://snomed.info/sct"
ICD10CM = "http://hl7.org/fhir/sid/icd-10-cm"
ICD10 = "http://hl7.org/fhir/sid/icd-10"
RXNORM = "http://www.nlm.nih.gov/research/umls/rxnorm"
CVX = "http://hl7.org/fhir/sid/cvx"
CPT = "http://www.ama-assn.org/go/cpt"
HCPCS = "https://www.cms.gov/Medicare/Coding/HCPCSReleaseCodeSets"
NDC = "http://hl7.org/fhir/sid/ndc"
NPI = "http://hl7.org/fhir/sid/us-npi"

# Common wrong spellings of the canonical URIs above → the right one.
_SYSTEM_ALIASES = {
    "https://loinc.org": LOINC,
    "http://www.loinc.org": LOINC,
    "urn:oid:2.16.840.1.113883.6.1": LOINC,
    "https://snomed.info/sct": SNOMED,
    "http://www.snomed.org": SNOMED,
    "urn:oid:2.16.840.1.113883.6.96": SNOMED,
    "http://hl7.org/fhir/sid/icd10-cm": ICD10CM,
    "http://hl7.org/fhir/sid/icd-10cm": ICD10CM,
    "urn:oid:2.16.840.1.113883.6.90": ICD10CM,
    "http://www.nlm.nih.gov/research/umls/rxnorm/": RXNORM,
    "https://www.nlm.nih.gov/research/umls/rxnorm": RXNORM,
    "urn:oid:2.16.840.1.113883.6.88": RXNORM,
    "http://hl7.org/fhir/sid/us-npi/": NPI,
    "urn:oid:2.16.840.1.113883.4.6": NPI,
}

_ICD10 = re.compile(r"^[A-Z]\d[0-9A-Z](\.?[0-9A-Z]{1,4})?$")
_SHAPES: dict[str, tuple[re.Pattern[str], str]] = {
    ICD10CM: (_ICD10, "letter, digit, character, optional '.' and up to 4 more (e.g. E11.9)"),
    ICD10: (_ICD10, "letter, digit, character, optional '.' and up to 4 more (e.g. J18.9)"),
    RXNORM: (re.compile(r"^\d{1,8}$"), "a numeric RxCUI"),
    CVX: (re.compile(r"^\d{1,3}$"), "1-3 digits"),
    CPT: (re.compile(r"^\d{4}[0-9FTU]$"), "5 characters, e.g. 99213"),
    HCPCS: (re.compile(r"^[A-V]\d{4}$"), "a letter and 4 digits, e.g. G0438"),
    NDC: (re.compile(r"^(\d{4,5}-\d{3,4}-\d{1,2}|\d{10,11})$"), "e.g. 0002-8215-01"),
}


# ── check digits ─────────────────────────────────────────────────────────


def luhn_check_digit(digits: str) -> int:
    """Luhn check digit for *digits* (used by LOINC; NPI with the 80840 prefix)."""
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return (10 - total % 10) % 10


_VD = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9],
    [1, 2, 3, 4, 0, 6, 7, 8, 9, 5],
    [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
    [3, 4, 0, 1, 2, 8, 9, 5, 6, 7],
    [4, 0, 1, 2, 3, 9, 5, 6, 7, 8],
    [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
    [6, 5, 9, 8, 7, 1, 0, 4, 3, 2],
    [7, 6, 5, 9, 8, 2, 1, 0, 4, 3],
    [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
    [9, 8, 7, 6, 5, 4, 3, 2, 1, 0],
]
_VP = [
    [0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4],
    [5, 8, 0, 3, 7, 9, 6, 1, 4, 2], [8, 9, 1, 6, 0, 4, 3, 5, 2, 7],
    [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
    [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8],
]  # fmt: skip


def verhoeff_valid(number: str) -> bool:
    """True when *number* (check digit included) passes the Verhoeff check (SNOMED CT)."""
    c = 0
    for i, ch in enumerate(reversed(number)):
        c = _VD[c][_VP[i % 8][int(ch)]]
    return c == 0


# What to do instead. Deliberately no corrected check digit: fixing the digit of a made-up
# code gives a different real code, and a model will take the hint (62766-9 became 62766-1).
MADE_UP = (
    "Don't guess another number: use a code from the skills, or, where the request doesn't "
    'need a code, a CodeableConcept with only text, e.g. {"text": "Improve asthma control"}.'
)


def check_loinc(code: str) -> str | None:
    if re.fullmatch(r"L[APL]\d{1,8}-\d", code):
        return None  # answer (LA), answer list (LL) or part (LP) code: shape only
    m = re.fullmatch(r"(\d{1,7})-(\d)", code)
    if not m:
        return f"LOINC {code!r} isn't shaped NNNNN-N"
    expected = luhn_check_digit(m.group(1))
    if int(m.group(2)) != expected:
        return f"LOINC {code!r} has a bad check digit; the code is likely made up. {MADE_UP}"
    return None


def check_snomed(code: str) -> str | None:
    if not re.fullmatch(r"[1-9]\d{5,17}", code):
        return f"SNOMED CT {code!r} must be 6-18 digits with no leading zero"
    if code[-3:-1] not in ("00", "10"):
        return f"SNOMED CT {code!r} isn't a concept id (partition {code[-3:-1]})"
    if not verhoeff_valid(code):
        return f"SNOMED CT {code!r} fails its Verhoeff check digit; the code is likely made up. {MADE_UP}"
    return None


def check_npi(value: str) -> str | None:
    if not re.fullmatch(r"\d{10}", value):
        return f"NPI {value!r} must be 10 digits"
    if luhn_check_digit("80840" + value[:9]) != int(value[9]):
        return f"NPI {value!r} fails its check digit"
    return None


_CODE_CHECKS: dict[str, Callable[[str], str | None]] = {LOINC: check_loinc, SNOMED: check_snomed}


def check_coding(system: str, code: str) -> str | None:
    """Problem with one (system, code) pair, or None if it could be right."""
    if system in _SYSTEM_ALIASES:
        return f"system {system!r} should be {_SYSTEM_ALIASES[system]!r}"
    if system in _CODE_CHECKS:
        return _CODE_CHECKS[system](code)
    if system in _SHAPES:
        pattern, hint = _SHAPES[system]
        if not pattern.fullmatch(code):
            return f"{code!r} doesn't look like a {system.rsplit('/', 1)[-1]} code ({hint})"
    return None


# ── walkers ──────────────────────────────────────────────────────────────


def _walk_codings(obj: Any, path: str) -> Iterator[tuple[str, str]]:
    if isinstance(obj, dict):
        system = obj.get("system")
        if isinstance(system, str):
            if isinstance(obj.get("code"), str):
                problem = check_coding(system, obj["code"])
                if problem:
                    yield path, problem
            elif system == NPI and isinstance(obj.get("value"), str):
                problem = check_npi(obj["value"])
                if problem:
                    yield path, problem
            elif system in _SYSTEM_ALIASES and isinstance(obj.get("value"), str):
                yield path, f"system {system!r} should be {_SYSTEM_ALIASES[system]!r}"
        for k, v in obj.items():
            yield from _walk_codings(v, f"{path}.{k}" if path else k)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk_codings(v, f"{path}[{i}]")


def _enum_values(model: type[BaseModel], field: str) -> list[str] | None:
    # Keyed by the class that owns the field, so Encounter.location.status (an
    # EncounterLocation field) doesn't get Encounter.status's values.
    if get_fhir_version() != "STU3" and (model.__name__, field) in _FULL_ENUMS_R4:
        return _FULL_ENUMS_R4[(model.__name__, field)]
    extra = model.model_fields[field].json_schema_extra
    values = extra.get("enum_values") if isinstance(extra, dict) else None
    if isinstance(values, list) and values and "+" not in values:
        return [str(v) for v in values]
    return None  # no binding, or the list is truncated: can't judge


def _walk_bindings(obj: BaseModel, path: str) -> Iterator[tuple[str, str]]:
    cls = type(obj)
    for name, info in cls.model_fields.items():
        value = getattr(obj, name, None)
        if value is None:
            continue
        key = info.alias or name
        here = f"{path}.{key}" if path else key
        if isinstance(value, str):
            allowed = _enum_values(cls, name)
            if allowed is not None and value not in allowed:
                yield here, f"{value!r} isn't allowed; use one of {', '.join(allowed)}"
        elif isinstance(value, BaseModel):
            yield from _walk_bindings(value, here)
        elif isinstance(value, list):
            for i, item in enumerate(value):
                if isinstance(item, BaseModel):
                    yield from _walk_bindings(item, f"{here}[{i}]")


def check_resource(resource: dict[str, Any]) -> list[str]:
    """Terminology problems in one resource, as 'path: problem' strings."""
    rtype = resource.get("resourceType", "")
    problems = [f"{p}: {msg}" for p, msg in _walk_codings(resource, "")]
    try:
        model = get_resource_class(rtype).model_validate(resource)
    except Exception:  # noqa: BLE001 — structural errors are reported by model validation
        return problems
    problems.extend(f"{p}: {msg}" for p, msg in _walk_bindings(model, ""))
    return problems


def check_resources(resources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Problems per resource: [{resourceType, id, problems}], only resources with problems."""
    out = []
    for r in resources:
        problems = check_resource(r)
        if problems:
            out.append(
                {"resourceType": r.get("resourceType"), "id": r.get("id"), "problems": problems}
            )
    return out
