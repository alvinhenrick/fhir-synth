"""Fidelity: when a request leaves something unspecified, does the data match the real world?

Compares a large generated cohort against eval/reference.yaml:

- age_sex_mix: sex × age-band shares vs the Census adult population (total variation distance)
- prevalence:<condition>: diagnosed prevalence per age band vs NHIS, within sampling error
- a1c_control: share of diabetics whose latest HbA1c is under 7% vs NHANES

Run it on a big rerun of the generator (n=1,000), not the case's own small n: sampling noise
at n=20 would swamp everything. Tolerances are tied to the standard error, so a check fails
only when the gap is bigger than chance explains.
"""

from __future__ import annotations

import math
from functools import cache
from pathlib import Path
from typing import Any

import yaml
from realism import Resources, _anchor, _by_patient, _codes, _d, _dates, _matches, _patients, _text

REFERENCE = Path(__file__).resolve().parent / "reference.yaml"

Z = 3.0  # standard errors allowed before a gap counts as real
FLOOR = 0.01  # absolute slack, so near-zero rates don't demand impossible precision
MIN_N = 30  # below this a rate isn't measured; the check fails as "too few"
TVD_MAX = 0.08  # age × sex mix; a guess until baselines show what's reachable


@cache
def reference() -> dict[str, Any]:
    return yaml.safe_load(REFERENCE.read_text())


def _band(age: float, bands: list[list[int | None]]) -> int | None:
    for i, (lo, hi) in enumerate(bands):
        if age >= lo and (hi is None or age < hi + 1):
            return i
    return None


def _ages(res: Resources) -> dict[str, float]:
    """Age of each patient at the data's own 'today' (its latest clinical date)."""
    anchor = _anchor(res)
    out = {}
    for pid, p in _patients(res).items():
        born = _d(p.get("birthDate"))
        if born:
            out[pid] = (anchor - born).days / 365.25
    return out


def _bands_in_scope(ages: tuple[int, int | None]) -> list[int]:
    lo, hi = ages
    return [
        i
        for i, (blo, bhi) in enumerate(reference()["age_bands"])
        if blo >= lo and (hi is None or (bhi is not None and bhi <= hi))
    ]


def _within(observed: float, expected: float, n: int) -> bool:
    se = math.sqrt(expected * (1 - expected) / n)
    return abs(observed - expected) <= Z * se + FLOOR


def has_condition(res: Resources, condition: str) -> set[str]:
    spec = reference()["prevalence"][condition]
    out = set()
    for pid, conds in _by_patient(res, "Condition").items():
        for c in conds:
            vs = (c.get("verificationStatus") or {}).get("coding", [{}])
            if any(v.get("code") in ("refuted", "entered-in-error") for v in vs):
                continue
            text = _text(c.get("code")).lower()
            if any(x in text for x in spec.get("exclude_text", [])):
                continue
            if _matches(_codes(c.get("code")), spec["codes"]) or any(
                t in text for t in spec["text"]
            ):
                out.add(pid)
                break
    return out


# ── checks: each returns (passed, detail) ──────────────────────────────────


def age_sex_mix(res: Resources, ages: tuple[int, int | None]) -> tuple[bool, str]:
    ref = reference()
    scope = _bands_in_scope(ages)
    bands = ref["age_bands"]
    expected = {(s, i): ref["population"][s][i] for s in ("male", "female") for i in scope}
    total_e = sum(expected.values())
    counts = dict.fromkeys(expected, 0)
    pats = _patients(res)
    for pid, age in _ages(res).items():
        b, sex = _band(age, bands), pats[pid].get("gender")
        if (sex, b) in counts:
            counts[(sex, b)] += 1
    n = sum(counts.values())
    if n < MIN_N:
        return False, f"only {n} patients with an age and sex in range"
    tvd = 0.5 * sum(abs(counts[k] / n - expected[k] / total_e) for k in expected)
    return tvd <= TVD_MAX, f"distance {tvd:.3f} from Census (max {TVD_MAX})"


def prevalence(res: Resources, ages: tuple[int, int | None], condition: str) -> tuple[bool, str]:
    ref = reference()
    bands = ref["age_bands"]
    expected = ref["prevalence"][condition]["by_age"]
    sick = has_condition(res, condition)
    per_band: dict[int, list[int]] = {i: [0, 0] for i in _bands_in_scope(ages)}
    for pid, age in _ages(res).items():
        b = _band(age, bands)
        if b in per_band:
            per_band[b][0] += pid in sick
            per_band[b][1] += 1
    parts, ok = [], True
    for i, (k, n) in per_band.items():
        label = f"{bands[i][0]}-{bands[i][1] or ''}"
        if n < MIN_N:
            ok = False
            parts.append(f"{label}: too few ({n})")
            continue
        good = _within(k / n, expected[i], n)
        ok &= good
        parts.append(f"{label}: {k / n:.0%} vs {expected[i]:.0%}{'' if good else ' ✗'}")
    return ok, "; ".join(parts)


def a1c_control(res: Resources, ages: tuple[int, int | None]) -> tuple[bool, str]:
    spec = reference()["control"]["a1c_below_7"]
    diabetic = has_condition(res, "diabetes")
    latest: dict[str, tuple[Any, float]] = {}
    for pid, obs in _by_patient(res, "Observation").items():
        if pid not in diabetic:
            continue
        for o in obs:
            q = o.get("valueQuantity") or {}
            ds = _dates(o)
            if _matches(_codes(o.get("code")), spec["loinc"]) and ds and "value" in q:
                if pid not in latest or ds[0] > latest[pid][0]:
                    latest[pid] = (ds[0], float(q["value"]))
    n = len(latest)
    if n < MIN_N:
        return False, f"only {n} diabetics with an HbA1c (need {MIN_N})"
    rate = sum(v < 7 for _, v in latest.values()) / n
    good = _within(rate, spec["value"], n)
    return good, f"{rate:.0%} under 7% vs {spec['value']:.0%} (n={n})"


def fidelity(res: Resources, spec: dict[str, Any]) -> dict[str, Any]:
    """Score a cohort against the checks a case lists under `fidelity`."""
    ages = (spec["ages"][0], spec["ages"][1])
    results: dict[str, tuple[bool, str]] = {}
    for check in spec["checks"]:
        name, _, arg = check.partition(":")
        if name == "age_sex_mix":
            results[check] = age_sex_mix(res, ages)
        elif name == "prevalence":
            results[check] = prevalence(res, ages, arg)
        elif name == "a1c_control":
            results[check] = a1c_control(res, ages)
        else:
            raise ValueError(f"unknown fidelity check {check!r}")
    passed = sum(ok for ok, _ in results.values())
    return {
        "fidelity": round(passed / len(results), 4),
        "fidelity_detail": {k: d for k, (_, d) in results.items()},
        "fidelity_failed": [k for k, (ok, _) in results.items() if not ok],
    }
