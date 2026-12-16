"""Score a run against an eval case.

Two independent axes:
  quality   — fhir-synth's own validation: model validity + reference integrity
              (US Core reported separately; it's advisory).
  adherence — did the output contain what the prompt asked for: patient count,
              resource types, clinical codes.
  realism   — does the data behave like the request: prevalence, trajectories,
              dates in order, requested messiness (eval/realism.py).
  story     — for a patient-story case: the package's `story` check, run here whether or
              not generate() chose the patient-story skill.
"""

from __future__ import annotations

from typing import Any

from realism import patient_contract, realism

from fhir_synth.runner import RunReport
from fhir_synth.validation.skill_checks import CheckContext, run_checks


def _all_codes(obj: Any, out: set[str]) -> None:
    if isinstance(obj, dict):
        if "code" in obj and "system" in obj and isinstance(obj["code"], str):
            out.add(obj["code"])
        for v in obj.values():
            _all_codes(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _all_codes(v, out)


def _hit(group: list[str], codes: set[str]) -> bool:
    for want in group:
        if want.endswith("*"):
            if any(c.startswith(want[:-1]) for c in codes):
                return True
        elif want in codes:
            return True
    return False


def score(report: RunReport, case: dict[str, Any]) -> dict[str, Any]:
    resources = report.resources
    v = report.validation
    total = v.get("resource_count", 0) or 1
    types = {r.get("resourceType") for r in resources}
    patients = sum(1 for r in resources if r.get("resourceType") == "Patient")
    codes: set[str] = set()
    _all_codes(resources, codes)

    want_types = case.get("types", [])
    type_hit = sum(t in types for t in want_types) / len(want_types) if want_types else 1.0
    groups = case.get("codes", [])
    code_hit = sum(_hit(g, codes) for g in groups) / len(groups) if groups else 1.0
    count_ok = 1.0 if patients == case["n"] else 0.0

    failures = []
    for rule in case.get("per_patient", []):
        passed, detail = patient_contract(resources, rule)
        if not passed:
            failures.append(detail)
    return {
        "patient_failures": failures,
        "quality": round(1 - v.get("invalid", total) / total, 4),
        "us_core_compliance": v.get("us_core_compliance", 0.0),
        "deterministic": report.deterministic,
        "references_repaired": report.references_repaired,
        "adherence": 0.0 if failures else round((count_ok + type_hit + code_hit) / 3, 4),
        "patients": patients,
        "patients_expected": case["n"],
        "count_ok": count_ok,
        "type_hit": round(type_hit, 4),
        "code_hit": round(code_hit, 4),
        "missing_types": [t for t in want_types if t not in types],
        "resource_count": len(resources),
        "terminology_invalid": v.get("terminology_invalid", 0),
        **realism(resources, case),
    }


def story(report: RunReport) -> dict[str, Any]:
    """The story check on a run: 1.0 when it passes. Scored at the requested n only: a
    story is one Patient, so the bigger rerun is only asked to stay valid and on-request."""
    problems = run_checks(["story"], report.resources, CheckContext(anchor=report.anchor))
    return {"story": 0.0 if problems else 1.0, "story_problems": [p[:300] for p in problems]}


def run_passed(row: dict[str, Any]) -> bool:
    """One run passes when every gate does: valid, deterministic, fully on-request and
    realistic, holds at scale, and (where the case has them) fidelity, notes and story at
    1.0."""
    if not (row.get("ok") and row.get("deterministic")):
        return False
    if row.get("adherence", 0.0) < 1.0 or row.get("realism", 0.0) < 1.0:
        return False
    if row.get("scale_ok") is False:
        return False
    return all(row.get(k, 1.0) >= 1.0 for k in ("fidelity", "notes", "story"))
