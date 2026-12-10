"""Realism checks: does the data behave like the request, not just parse?

Each check takes the resources and its params from cases.yaml and returns (passed, detail).
`temporal` runs on every case; the rest only where a case lists them.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from typing import Any

Resources = list[dict[str, Any]]

_DATE_FIELDS = (
    "effectiveDateTime", "onsetDateTime", "recordedDate", "authoredOn", "occurrenceDateTime",
    "performedDateTime", "issued", "abatementDateTime",
)  # fmt: skip
_PERIOD_FIELDS = ("period", "effectivePeriod", "performedPeriod")
_SUBJECT_FIELDS = ("subject", "patient", "beneficiary")


def _d(value: Any) -> date | None:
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


def _dates(r: dict[str, Any]) -> list[date]:
    out = [_d(r.get(f)) for f in _DATE_FIELDS]
    for f in _PERIOD_FIELDS:
        p = r.get(f) or {}
        out += [_d(p.get("start")), _d(p.get("end"))]
    return [d for d in out if d]


def _patient_of(r: dict[str, Any]) -> str | None:
    for f in _SUBJECT_FIELDS:
        ref = (r.get(f) or {}).get("reference", "")
        if ref.startswith("Patient/"):
            return ref.split("/", 1)[1]
    return None


def _codes(obj: Any) -> set[str]:
    out: set[str] = set()
    if isinstance(obj, dict):
        if isinstance(obj.get("code"), str) and "system" in obj:
            out.add(obj["code"])
        for v in obj.values():
            out |= _codes(v)
    elif isinstance(obj, list):
        for v in obj:
            out |= _codes(v)
    return out


def _matches(codes: set[str], wanted: list[str]) -> bool:
    return any(
        any(c.startswith(w[:-1]) for c in codes) if w.endswith("*") else w in codes for w in wanted
    )


def _text(obj: Any) -> str:
    if isinstance(obj, dict):
        return " ".join(
            _text(v) for k, v in obj.items() if k in ("display", "text") or not isinstance(v, str)
        )
    if isinstance(obj, list):
        return " ".join(_text(v) for v in obj)
    return obj if isinstance(obj, str) else ""


def _patients(res: Resources) -> dict[str, dict[str, Any]]:
    return {r["id"]: r for r in res if r.get("resourceType") == "Patient"}


def _by_patient(res: Resources, rtype: str) -> dict[str, Resources]:
    out: dict[str, Resources] = defaultdict(list)
    for r in res:
        if r.get("resourceType") == rtype and (pid := _patient_of(r)):
            out[pid].append(r)
    return out


def _with_condition(res: Resources, codes: list[str]) -> set[str]:
    return {
        pid
        for pid, conds in _by_patient(res, "Condition").items()
        if _matches(_codes(conds), codes)
    }


def _anchor(res: Resources) -> date:
    """The data's 'today': the latest clinical date (generators pick their own anchor)."""
    ds = [d for r in res if r.get("resourceType") != "Patient" for d in _dates(r)]
    return max(ds) if ds else date.today()


# ── checks ───────────────────────────────────────────────────────────────


def temporal(res: Resources, _: dict[str, Any]) -> tuple[bool, str]:
    """Nothing before birth or after death; periods end after they start."""
    pats = _patients(res)
    bad = []
    for r in res:
        p = pats.get(_patient_of(r) or "")
        if r.get("resourceType") == "Patient" or not p:
            continue
        born, died = _d(p.get("birthDate")), _d(p.get("deceasedDateTime"))
        for d in _dates(r):
            if (born and d < born) or (died and d > died):
                bad.append(f"{r['resourceType']}/{r.get('id')}")
                break
        for f in _PERIOD_FIELDS:
            per = r.get(f) or {}
            s, e = _d(per.get("start")), _d(per.get("end"))
            if s and e and e < s:
                bad.append(f"{r['resourceType']}/{r.get('id')} {f}")
    return not bad, f"{len(bad)} out of order" + (f", e.g. {bad[0]}" if bad else "")


def proportion(res: Resources, p: dict[str, Any]) -> tuple[bool, str]:
    pats = _patients(res)
    frac = len(_with_condition(res, p["condition"]) & pats.keys()) / max(len(pats), 1)
    return p["low"] <= frac <= p["high"], f"{frac:.0%} (want {p['low']:.0%}-{p['high']:.0%})"


def count_with_condition(res: Resources, p: dict[str, Any]) -> tuple[bool, str]:
    k = len(_with_condition(res, p["condition"]))
    return p["low"] <= k <= p["high"], f"{k} patients (want {p['low']}-{p['high']})"


def ages(res: Resources, p: dict[str, Any]) -> tuple[bool, str]:
    anchor = _anchor(res)
    out = []
    for pt in _patients(res).values():
        born = _d(pt.get("birthDate"))
        if born:
            age = (anchor - born).days / 365.25
            if not (p["min"] - 1 <= age <= p["max"] + 1):
                out.append(round(age))
    return not out, f"{len(out)} outside {p['min']}-{p['max']}" + (
        f", e.g. {out[0]}" if out else ""
    )


def all_gender(res: Resources, p: dict[str, Any]) -> tuple[bool, str]:
    other = [pt["id"] for pt in _patients(res).values() if pt.get("gender") != p["gender"]]
    return not other, f"{len(other)} not {p['gender']}"


def each_has(res: Resources, p: dict[str, Any]) -> tuple[bool, str]:
    """Every patient (or every patient with `condition`) has a matching resource."""
    pats = set(_patients(res))
    if "condition" in p:
        pats &= _with_condition(res, p["condition"])
    have = _by_patient(res, p["type"])
    missing = [
        pid
        for pid in pats
        if not (have.get(pid) and (not p.get("codes") or _matches(_codes(have[pid]), p["codes"])))
    ]
    return not missing and bool(pats), f"{len(missing)}/{len(pats)} missing {p['type']}"


def trajectory(res: Resources, p: dict[str, Any]) -> tuple[bool, str]:
    """Per patient: >= min_count observations with `codes`, spanning >= years, optionally
    moving `direction` (up/down) from first to last."""
    fails = []
    for pid, obs in _by_patient(res, "Observation").items():
        pts = sorted(
            (d[0], o["valueQuantity"]["value"])
            for o in obs
            if _matches(_codes(o.get("code")), p["codes"])
            and (d := _dates(o))
            and "valueQuantity" in o
        )
        if not pts:
            continue
        span = (pts[-1][0] - pts[0][0]).days / 365.25
        direction = p.get("direction")
        moved = (
            True
            if direction is None
            else pts[-1][1] < pts[0][1]
            if direction == "down"
            else pts[-1][1] > pts[0][1]
        )
        if len(pts) < p["min_count"] or span < p["years"] - 0.5 or not moved:
            fails.append(pid)
    n = len(_patients(res))
    with_obs = len(_by_patient(res, "Observation"))
    return (
        not fails and with_obs == n,
        f"{len(fails)} patients off-trajectory, {n - with_obs} without data",
    )


def deceased(res: Resources, p: dict[str, Any]) -> tuple[bool, str]:
    k = sum(
        1
        for pt in _patients(res).values()
        if pt.get("deceasedDateTime") or pt.get("deceasedBoolean")
    )
    return p["low"] <= k <= p["high"], f"{k} deceased (want {p['low']}-{p['high']})"


def missing_rate(res: Resources, p: dict[str, Any]) -> tuple[bool, str]:
    pats = list(_patients(res).values())
    frac = sum(1 for pt in pats if not pt.get(p["field"])) / max(len(pats), 1)
    return p["low"] <= frac <= p[
        "high"
    ], f"{frac:.0%} missing {p['field']} (want {p['low']:.0%}-{p['high']:.0%})"


def duplicates(res: Resources, p: dict[str, Any]) -> tuple[bool, str]:
    groups: dict[tuple[str, str], int] = defaultdict(int)
    for pt in _patients(res).values():
        name = (pt.get("name") or [{}])[0]
        key = (
            f"{name.get('family', '')}|{' '.join(name.get('given', []))}".lower(),
            pt.get("birthDate", ""),
        )
        groups[key] += 1
    k = sum(1 for v in groups.values() if v > 1)
    return k >= p["min"], f"{k} duplicate groups (want >= {p['min']})"


def started_after(res: Resources, p: dict[str, Any]) -> tuple[bool, str]:
    """`type` resources mentioning `text` start within `days` after the `condition` onset."""
    onset = {}
    for pid, conds in _by_patient(res, "Condition").items():
        ds = [_d(c.get("onsetDateTime")) for c in conds if _matches(_codes(c), p["condition"])]
        if ds := [d for d in ds if d]:
            onset[pid] = min(ds)
    fails = []
    for pid, start in onset.items():
        meds = [
            m for m in _by_patient(res, p["type"]).get(pid, []) if p["text"] in _text(m).lower()
        ]
        ds = [d for m in meds for d in _dates(m)]
        if not ds or not any(0 <= (d - start).days <= p["days"] for d in ds):
            fails.append(pid)
    return not fails and bool(onset), f"{len(fails)}/{len(onset)} without {p['text']} near onset"


CHECKS = {
    f.__name__: f
    for f in (
        temporal, proportion, count_with_condition, ages, all_gender, each_has,
        trajectory, deceased, missing_rate, duplicates, started_after,
    )
}  # fmt: skip


def realism(res: Resources, case: dict[str, Any]) -> dict[str, Any]:
    results = {"temporal": temporal(res, {})}
    for spec in case.get("realism", []):
        params = {k: v for k, v in spec.items() if k != "check"}
        results[spec["check"]] = CHECKS[spec["check"]](res, params)
    passed = sum(ok for ok, _ in results.values())
    return {
        "realism": round(passed / len(results), 4),
        "realism_failed": {k: d for k, (ok, d) in results.items() if not ok},
    }
