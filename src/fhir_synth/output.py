"""Shape and write generated resources: meta stamping, NDJSON, per-patient bundles."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_PATIENT_FIELDS = ("subject", "patient", "beneficiary")


def apply_meta(resources: list[dict[str, Any]], meta: dict[str, Any]) -> None:
    """Merge a FHIR Meta fragment (security, tag, profile, source) into every resource.

    Accepts either `{"security": [...], ...}` or the YAML shape `{"meta": {...}}`.
    Codings are de-duplicated by (system, code); profiles by URL.
    """
    meta = meta.get("meta", meta)
    for r in resources:
        m = r.setdefault("meta", {})
        for key in ("security", "tag"):
            if meta.get(key):
                merged = list(m.get(key, []))
                seen = {(c.get("system"), c.get("code")) for c in merged}
                for c in meta[key]:
                    if (c.get("system"), c.get("code")) not in seen:
                        merged.append(c)
                        seen.add((c.get("system"), c.get("code")))
                m[key] = merged
        if meta.get("profile"):
            m["profile"] = list(dict.fromkeys([*m.get("profile", []), *meta["profile"]]))
        if meta.get("source"):
            m["source"] = meta["source"]


def _patient_id(resource: dict[str, Any]) -> str | None:
    if resource.get("resourceType") == "Patient":
        return resource.get("id")
    for f in _PATIENT_FIELDS:
        ref = resource.get(f)
        if isinstance(ref, dict):
            m = re.match(r"Patient/(.+)", ref.get("reference", ""))
            if m:
                return m.group(1)
    return None


def group_by_patient(resources: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """One group per Patient: the Patient, everything pointing at it, plus shared
    resources (Organization, Practitioner, ...) so each group stands alone."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in resources:
        if r.get("resourceType") == "Patient":
            groups.setdefault(r.get("id", f"p{len(groups)}"), []).append(r)
    shared: list[dict[str, Any]] = []
    for r in resources:
        if r.get("resourceType") == "Patient":
            continue
        pid = _patient_id(r)
        (groups[pid] if pid in groups else shared).append(r)
    if not groups:
        return [list(resources)]
    return [shared + g for g in groups.values()]


def transaction_bundle(resources: list[dict[str, Any]]) -> dict[str, Any]:
    """A transaction Bundle of idempotent PUTs — POST it to any FHIR server's base URL."""
    return {
        "resourceType": "Bundle",
        "type": "transaction",
        "entry": [
            {
                "resource": r,
                "request": {"method": "PUT", "url": f"{r['resourceType']}/{r['id']}"},
            }
            for r in resources
        ],
    }


def write_ndjson(resources: list[dict[str, Any]], path: Path) -> Path:
    """One resource per line (FHIR Bulk Data style)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        for r in resources:
            f.write(json.dumps(r, separators=(",", ":")) + "\n")
    return path


def write_patient_bundles(resources: list[dict[str, Any]], out_dir: Path) -> list[Path]:
    """Write `bundles/patient_001.json`, ... as transaction bundles."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, group in enumerate(group_by_patient(resources), 1):
        p = out_dir / f"patient_{i:03d}.json"
        p.write_text(json.dumps(transaction_bundle(group), indent=2))
        paths.append(p)
    return paths


def read_resources(path: Path) -> list[dict[str, Any]]:
    """Read NDJSON / JSON / Bundle(s) from *path* into a flat resource list."""
    from fhir_synth.validation import parse_payload

    return parse_payload(path.read_text())
