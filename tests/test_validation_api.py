"""The compact validate() report and payload parsing."""

from __future__ import annotations

import json

from fhir_synth.validation import parse_payload, validate

PATIENT = {"resourceType": "Patient", "id": "p1", "gender": "female"}
OBS = {
    "resourceType": "Observation",
    "id": "o1",
    "status": "final",
    "code": {"text": "x"},
    "subject": {"reference": "Patient/nope"},
}


def test_valid_batch() -> None:
    r = validate([PATIENT])
    assert r["ok"] and r["resource_counts"] == {"Patient": 1} and r["errors"] == []


def test_broken_reference_fails() -> None:
    r = validate([PATIENT, OBS])
    assert not r["ok"] and any("Observation/o1" in e for e in r["errors"])


def test_us_core_is_advisory() -> None:
    r = validate([PATIENT])
    assert r["ok"] and r["us_core_missing"]


def test_parse_payload_shapes() -> None:
    bundle = {"resourceType": "Bundle", "type": "collection", "entry": [{"resource": PATIENT}]}
    assert parse_payload(json.dumps(bundle)) == [PATIENT]
    assert parse_payload(json.dumps([PATIENT, OBS])) == [PATIENT, OBS]
    assert parse_payload(json.dumps(PATIENT)) == [PATIENT]
    assert parse_payload(f"{json.dumps(PATIENT)}\n{json.dumps(bundle)}\n") == [PATIENT, PATIENT]
    assert parse_payload("  ") == []
