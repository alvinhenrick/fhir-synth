"""Tests for the opt-in terminology check in the shared reporter (Task 4)."""

import asyncio

from fhir_synth.reporter import NullReporter
from fhir_synth.validation_report import report_validation_results


def _ok(url):
    return {"parameter": [{"name": "result", "valueBoolean": True}]}


def test_default_omits_terminology_keys():
    resources = [{"resourceType": "Patient", "id": "p1", "name": [{"family": "Doe"}]}]
    q = asyncio.run(report_validation_results(resources, NullReporter()))
    assert "terminology_invalid" not in q


def test_validate_true_adds_terminology_keys():
    resources = [
        {
            "resourceType": "Observation",
            "id": "o1",
            "status": "final",
            "code": {"coding": [{"system": "http://loinc.org", "code": "4548-4"}]},
        }
    ]
    q = asyncio.run(
        report_validation_results(resources, NullReporter(), validate=True, http_get=_ok)
    )
    assert q["terminology_invalid"] == 0
    assert q["terminology_total"] >= 1
