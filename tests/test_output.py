"""Grouping, bundles, NDJSON and meta stamping."""

from __future__ import annotations

from pathlib import Path

from fhir_synth.output import (
    apply_meta,
    group_by_patient,
    read_resources,
    transaction_bundle,
    write_ndjson,
)

RESOURCES = [
    {"resourceType": "Organization", "id": "org"},
    {"resourceType": "Patient", "id": "p1"},
    {"resourceType": "Patient", "id": "p2"},
    {"resourceType": "Condition", "id": "c1", "subject": {"reference": "Patient/p1"}},
    {"resourceType": "Coverage", "id": "cov2", "beneficiary": {"reference": "Patient/p2"}},
]


def test_group_by_patient_includes_shared_resources() -> None:
    groups = group_by_patient(RESOURCES)
    assert [[r["id"] for r in g] for g in groups] == [["org", "p1", "c1"], ["org", "p2", "cov2"]]


def test_group_without_patients_is_one_group() -> None:
    assert group_by_patient([{"resourceType": "Organization", "id": "o"}]) == [
        [{"resourceType": "Organization", "id": "o"}]
    ]


def test_transaction_bundle_uses_idempotent_puts() -> None:
    b = transaction_bundle(RESOURCES[:2])
    assert b["type"] == "transaction"
    assert b["entry"][1]["request"] == {"method": "PUT", "url": "Patient/p1"}


def test_ndjson_round_trip(tmp_path: Path) -> None:
    path = write_ndjson(RESOURCES, tmp_path / "x.ndjson")
    assert read_resources(path) == RESOURCES


def test_apply_meta_dedupes_and_accepts_both_shapes() -> None:
    res = [{"resourceType": "Patient", "id": "p", "meta": {"tag": [{"system": "s", "code": "a"}]}}]
    apply_meta(res, {"meta": {"tag": [{"system": "s", "code": "a"}, {"system": "s", "code": "b"}]}})
    apply_meta(res, {"profile": ["http://x"], "source": "http://src"})
    apply_meta(res, {"profile": ["http://x"]})
    m = res[0]["meta"]
    assert [t["code"] for t in m["tag"]] == ["a", "b"]
    assert m["profile"] == ["http://x"] and m["source"] == "http://src"
