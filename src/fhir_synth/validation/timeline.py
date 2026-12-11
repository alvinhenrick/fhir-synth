"""Events dated outside the patient's life, and periods that end before they start.

A Condition onset before the patient was born, an Immunization given after they died, or an
Encounter whose period ends before it starts is wrong whatever the request asked for, so the
runner rejects it like any other invalid data. Dates are compared at the coarser of the two
precisions: an onset of "1970" isn't before a birthDate of "1970-06-01".
"""

from __future__ import annotations

from typing import Any

Resource = dict[str, Any]

DATE_FIELDS = (
    "effectiveDateTime", "onsetDateTime", "recordedDate", "authoredOn", "occurrenceDateTime",
    "performedDateTime", "issued", "abatementDateTime",
)  # fmt: skip
PERIOD_FIELDS = ("period", "effectivePeriod", "performedPeriod")
SUBJECT_FIELDS = ("subject", "patient", "beneficiary")


def _parts(value: Any) -> tuple[int, ...] | None:
    """(year,), (year, month) or (year, month, day) from a FHIR date or dateTime."""
    if not isinstance(value, str) or len(value) < 4 or not value[:4].isdigit():
        return None
    try:
        if len(value) == 4:
            return (int(value),)
        if len(value) == 7:
            return (int(value[:4]), int(value[5:7]))
        return (int(value[:4]), int(value[5:7]), int(value[8:10]))
    except ValueError:
        return None


def _before(a: tuple[int, ...], b: tuple[int, ...]) -> bool:
    """a is strictly before b at the precision both have."""
    k = min(len(a), len(b))
    return a[:k] < b[:k]


def _patient_of(r: Resource) -> str | None:
    for f in SUBJECT_FIELDS:
        ref = (r.get(f) or {}).get("reference", "")
        if isinstance(ref, str) and ref.startswith("Patient/"):
            return ref.split("/", 1)[1]
    return None


def resource_problems(r: Resource, patient: Resource | None) -> list[str]:
    out = []
    for f in PERIOD_FIELDS:
        per = r.get(f) or {}
        s, e = _parts(per.get("start")), _parts(per.get("end"))
        if s and e and _before(e, s):
            out.append(f"{f} ends ({per['end']}) before it starts ({per['start']})")
    if patient is None:
        return out
    born, died = patient.get("birthDate"), patient.get("deceasedDateTime")
    b, d = _parts(born), _parts(died)
    fields = [(f, r.get(f)) for f in DATE_FIELDS]
    for f in PERIOD_FIELDS:
        per = r.get(f) or {}
        fields += [(f"{f}.start", per.get("start")), (f"{f}.end", per.get("end"))]
    for name, value in fields:
        v = _parts(value)
        if v is None:
            continue
        if b and _before(v, b):
            out.append(
                f"{name} {value} is before the patient was born ({born}); "
                "date events forward from birthDate"
            )
            break
        if d and _before(d, v):
            out.append(
                f"{name} {value} is after the patient died ({died}); "
                "nothing happens after deceasedDateTime"
            )
            break
    return out


def check_resources(resources: list[Resource]) -> list[dict[str, Any]]:
    """Out-of-order resources, grouped like the terminology checks: resourceType, id, problems."""
    patients = {r["id"]: r for r in resources if r.get("resourceType") == "Patient" and "id" in r}
    out = []
    for r in resources:
        if r.get("resourceType") == "Patient":
            continue
        problems = resource_problems(r, patients.get(_patient_of(r) or ""))
        if problems:
            out.append(
                {"resourceType": r.get("resourceType"), "id": r.get("id"), "problems": problems}
            )
    return out
