"""Validate FHIR resources: model validity, reference integrity, US Core coverage."""

from __future__ import annotations

from typing import Any

from fhir_synth.validation.fhir import (
    repair_references,
    validate_references,
    validate_resource,
    validate_resources,
)
from fhir_synth.validation.us_core import validate_us_core

MAX_MESSAGES = 20


def validate(resources: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate *resources* and return a compact, JSON-able report.

    `ok` is True when every resource passes its `fhir.resources` model and every
    internal reference resolves. US Core must-support coverage is reported but
    advisory — synthetic data often doesn't need full US Core.
    """
    vr = validate_resources(resources)  # includes broken references
    uc = validate_us_core(resources)

    counts: dict[str, int] = {}
    for r in resources:
        t = r.get("resourceType", "?")
        counts[t] = counts.get(t, 0) + 1

    errors = [
        f"{e['resourceType']}/{e['id']}: {'; '.join(e['errors'][:3])}"
        for e in vr.errors[:MAX_MESSAGES]
    ]
    return {
        "ok": vr.is_valid,
        "resource_count": vr.total,
        "resource_counts": counts,
        "invalid": vr.invalid,
        "errors": errors,
        "us_core_compliance": round(uc.compliance_rate, 3),
        "us_core_missing": [
            f"{w['resourceType']}/{w['id']}: missing {', '.join(w['missing_must_support'][:4])}"
            for w in uc.warnings[:MAX_MESSAGES]
        ],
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
    "parse_payload",
    "repair_references",
    "validate",
    "validate_references",
    "validate_resource",
    "validate_resources",
    "validate_us_core",
]
