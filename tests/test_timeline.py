"""The runner rejects events outside the patient's life and periods that run backwards."""

from __future__ import annotations

from typing import Any

from fhir_synth.validation import check_timeline, validate

PATIENT = {"resourceType": "Patient", "id": "p", "gender": "female", "birthDate": "1970-06-15"}


def _cond(**dates: Any) -> dict[str, Any]:
    return {
        "resourceType": "Condition",
        "id": "c",
        "subject": {"reference": "Patient/p"},
        "code": {"text": "x"},
        **dates,
    }


def test_onset_before_birth_fails_validate_with_the_fix() -> None:
    report = validate([PATIENT, _cond(onsetDateTime="1965-01-01")])
    assert not report["ok"] and report["timeline_invalid"] == 1
    (err,) = [e for e in report["errors"] if "timeline" in e]
    assert "before the patient was born (1970-06-15)" in err and "forward from birthDate" in err


def test_event_after_death_is_flagged_and_on_the_day_is_fine() -> None:
    dead = {**PATIENT, "deceasedDateTime": "2020-03-01T10:00:00Z"}
    imm = {
        "resourceType": "Immunization",
        "id": "i",
        "status": "completed",
        "vaccineCode": {"text": "flu"},
        "patient": {"reference": "Patient/p"},
        "occurrenceDateTime": "2021-10-01",
    }
    (problem,) = check_timeline([dead, imm])
    assert "after the patient died" in problem["problems"][0]
    imm["occurrenceDateTime"] = "2020-03-01"
    assert check_timeline([dead, imm]) == []


def test_partial_dates_compare_at_the_shared_precision() -> None:
    assert check_timeline([PATIENT, _cond(onsetDateTime="1970")]) == []
    assert check_timeline([PATIENT, _cond(onsetDateTime="1970-06")]) == []
    assert check_timeline([PATIENT, _cond(onsetDateTime="1970-05")]) != []
    assert (
        check_timeline([{**PATIENT, "birthDate": "1970"}, _cond(onsetDateTime="1970-01-02")]) == []
    )


def test_backwards_period_is_flagged_even_without_a_patient() -> None:
    enc = {
        "resourceType": "Encounter",
        "id": "e",
        "status": "finished",
        "class": {"code": "AMB"},
        "period": {"start": "2024-05-02T10:00:00Z", "end": "2024-05-01T10:00:00Z"},
    }
    (problem,) = check_timeline([enc])
    assert "period ends (2024-05-01T10:00:00Z) before it starts" in problem["problems"][0]


def test_consistent_timeline_passes() -> None:
    assert (
        check_timeline([PATIENT, _cond(onsetDateTime="2001-02-03", recordedDate="2001-02-04")])
        == []
    )
