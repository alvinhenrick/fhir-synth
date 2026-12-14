"""Shape and write generated resources: meta stamping, NDJSON, per-patient bundles."""

from __future__ import annotations

import json
from collections import defaultdict, deque
from collections.abc import Iterator
from pathlib import Path
from typing import Any

_SHARED_TYPES = {
    "Practitioner",
    "PractitionerRole",
    "Organization",
    "Location",
    "HealthcareService",
    "Medication",
    "Substance",
    "Questionnaire",
    "ValueSet",
    "CodeSystem",
    "Endpoint",
}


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


def _references(obj: Any) -> Iterator[str]:
    if isinstance(obj, dict):
        if isinstance(obj.get("reference"), str):
            yield obj["reference"]
        for value in obj.values():
            yield from _references(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from _references(item)


def group_by_patient(resources: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Partition local references, refusing ambiguous or unowned clinical data."""
    if not any(r.get("resourceType") == "Patient" for r in resources):
        return [list(resources)]
    nodes: dict[str, dict[str, Any]] = {}
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in resources:
        if not r.get("id"):
            raise ValueError("Patient bundles require resource ids")
        key = f"{r['resourceType']}/{r['id']}"
        if key in nodes:
            raise ValueError(f"Duplicate bundle entry {key}")
        nodes[key] = r
        if r["resourceType"] == "Patient":
            groups[key] = [r]

    # Propagate ownership backwards along references (e.g. Task -> Encounter -> Patient).
    # Never infer that a practitioner belongs to a patient merely because they saw them.
    incoming: dict[str, list[str]] = defaultdict(list)
    for key, r in nodes.items():
        for ref in _references(r):
            if ref in nodes:
                incoming[ref].append(key)
            elif ref.startswith("Patient/") or "/Patient/" in ref:
                raise ValueError(f"{key} has unresolved patient reference {ref}")
    owner = {key: key for key in groups}
    queue = deque(groups)
    while queue:
        target = queue.popleft()
        for source in incoming[target]:
            if source in owner:
                if owner[source] != owner[target]:
                    raise ValueError(f"{source} links multiple patients")
                continue
            owner[source] = owner[target]
            queue.append(source)

    shared = []
    for key, r in nodes.items():
        if key in groups:
            continue
        if key in owner:
            groups[owner[key]].append(r)
        elif r["resourceType"] in _SHARED_TYPES:
            shared.append(r)
        else:
            raise ValueError(f"Cannot determine patient for {key}")
    return [shared + group for group in groups.values()]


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
