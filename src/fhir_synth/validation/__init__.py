"""Validate FHIR resources: model validity, references, terminology, timeline, plausibility, notes,
US Core."""

from __future__ import annotations

from typing import Any

from fhir_synth.validation.fhir import (
    repair_references,
    validate_references,
    validate_resource,
    validate_resources,
)
from fhir_synth.validation.notes import check_resources as check_notes
from fhir_synth.validation.plausibility import check_resources as check_plausibility
from fhir_synth.validation.terminology import check_resources as check_terminology
from fhir_synth.validation.timeline import check_resources as check_timeline
from fhir_synth.validation.us_core import validate_us_core

MAX_MESSAGES = 20


def validate(resources: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate *resources* and return a compact, JSON-able report.

    `ok` is True when every resource passes its `fhir.resources` model, every
    internal reference resolves, no code fails the offline terminology checks
    (required bindings, check digits, code formats), nothing is dated before the
    patient's birth or after their death (and no period ends before it starts), nothing is
    implausible for its patient (values outside physiological limits, systolic below
    diastolic, sex- or age-impossible codes, an observation dated before its encounter), and
    no clinical note contradicts the coded data (stated age or sex, lab values, answer key).
    US Core must-support coverage and plausibility warnings (unusual but possible) are
    reported but advisory — synthetic data often doesn't need full US Core.
    """
    vr = validate_resources(resources)  # includes broken references
    tx = check_terminology(resources)
    tl = check_timeline(resources)
    pl = check_plausibility(resources)
    nt = check_notes(resources)
    uc = validate_us_core(resources)

    counts: dict[str, int] = {}
    for r in resources:
        t = r.get("resourceType", "?")
        counts[t] = counts.get(t, 0) + 1

    errors = [
        f"{e['resourceType']}/{e['id']}: {'; '.join(e['errors'][:3])}"
        for e in vr.errors[:MAX_MESSAGES]
    ]
    if not resources:
        errors.append("Expected at least one FHIR resource")
    errors += [
        f"{t['resourceType']}/{t['id']} terminology: {'; '.join(t['problems'][:3])}"
        for t in tx[: max(0, MAX_MESSAGES - len(errors))]
    ]
    errors += [
        f"{t['resourceType']}/{t['id']} timeline: {'; '.join(t['problems'][:3])}"
        for t in tl[: max(0, MAX_MESSAGES - len(errors))]
    ]
    errors += [
        f"{p['resourceType']}/{p['id']} plausibility: {'; '.join(p['problems'][:3])}"
        for p in pl.errors[: max(0, MAX_MESSAGES - len(errors))]
    ]
    errors += [
        f"{n['resourceType']}/{n['id']} note: {'; '.join(n['problems'][:3])}"
        for n in nt[: max(0, MAX_MESSAGES - len(errors))]
    ]
    invalid_ids = {(e["resourceType"], e["id"]) for e in vr.errors}
    invalid_ids |= {(t["resourceType"], t["id"]) for t in tx}
    invalid_ids |= {(t["resourceType"], t["id"]) for t in tl}
    invalid_ids |= {(p["resourceType"], p["id"]) for p in pl.errors}
    invalid_ids |= {(n["resourceType"], n["id"]) for n in nt}
    return {
        "ok": bool(resources) and vr.is_valid and not tx and not tl and not pl.errors and not nt,
        "resource_count": vr.total,
        "resource_counts": counts,
        "invalid": len(invalid_ids),
        "terminology_invalid": len(tx),
        "timeline_invalid": len(tl),
        "plausibility_invalid": len(pl.errors),
        "notes_inconsistent": len(nt),
        "errors": errors,
        "us_core_compliance": round(uc.compliance_rate, 3),
        "us_core_missing": [
            f"{w['resourceType']}/{w['id']}: missing {', '.join(w['missing_must_support'][:4])}"
            for w in uc.warnings[:MAX_MESSAGES]
        ],
        "plausibility_warnings": pl.warnings[:MAX_MESSAGES],
        "plausibility_by_check": dict(pl.by_check),
    }


def parse_payload(text: str) -> list[dict[str, Any]]:
    """Accept a Bundle, a JSON list of resources, one resource, or NDJSON."""
    import json

    text = text.strip()
    if not text:
        return []
    try:
        objs = [json.loads(text)]
    except json.JSONDecodeError:
        objs = [json.loads(line) for line in text.splitlines() if line.strip()]

    out: list[dict[str, Any]] = []
    for obj in objs:
        items = obj if isinstance(obj, list) else [obj]
        for item in items:
            if item.get("resourceType") == "Bundle":
                out.extend(e["resource"] for e in item.get("entry", []) if "resource" in e)
            else:
                out.append(item)
    return out


__all__ = [
    "check_notes",
    "check_plausibility",
    "check_terminology",
    "check_timeline",
    "parse_payload",
    "repair_references",
    "validate",
    "validate_references",
    "validate_resource",
    "validate_resources",
    "validate_us_core",
]
