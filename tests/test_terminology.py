"""Offline terminology checks: real codes pass, invented ones fail, with fixes in the message."""

from __future__ import annotations

import pytest

from fhir_synth.runner import run_generator
from fhir_synth.spec import set_fhir_version
from fhir_synth.validation import validate
from fhir_synth.validation.terminology import (
    check_coding,
    check_loinc,
    check_npi,
    check_resource,
    check_snomed,
    luhn_check_digit,
    verhoeff_valid,
)

# Verified against tx.fhir.org.
REAL_LOINC = ["4548-4", "2345-7", "8480-6", "8462-4", "85354-9", "93373-9", "18043-0", "93030-5"]
REAL_SNOMED = ["44054006", "38341003", "73211009", "195967001", "57470004", "274446006"]


@pytest.mark.parametrize("code", REAL_LOINC)
def test_real_loinc_passes(code: str) -> None:
    assert check_loinc(code) is None


@pytest.mark.parametrize("code", REAL_SNOMED)
def test_real_snomed_passes(code: str) -> None:
    assert check_snomed(code) is None


def test_loinc_answer_and_part_codes_pass() -> None:
    assert check_loinc("LA6729-3") is None
    assert check_loinc("LP75645-9") is None


def test_loinc_bad_check_digit_offers_no_replacement_code() -> None:
    # A corrected digit names a different real code, and models take the hint.
    msg = check_loinc("4548-5")
    assert msg is not None and "made up" in msg and "4548-4" not in msg
    assert "only text" in msg


@pytest.mark.parametrize(
    ("code", "fragment"),
    [("44054007", "Verhoeff"), ("0123456", "leading zero"), ("44054016", "partition")],
)
def test_snomed_failures(code: str, fragment: str) -> None:
    msg = check_snomed(code)
    assert msg is not None and fragment in msg


def test_npi() -> None:
    assert check_npi("1234567893") is None
    assert "check digit" in (check_npi("1234567890") or "")
    assert "10 digits" in (check_npi("12345") or "")


def test_check_digit_primitives() -> None:
    assert luhn_check_digit("4548") == 4
    assert verhoeff_valid("2363") and not verhoeff_valid("2364")


@pytest.mark.parametrize(
    ("system", "code", "ok"),
    [
        ("http://hl7.org/fhir/sid/icd-10-cm", "E11.9", True),
        ("http://hl7.org/fhir/sid/icd-10-cm", "E119", True),
        ("http://hl7.org/fhir/sid/icd-10-cm", "diabetes", False),
        ("http://www.nlm.nih.gov/research/umls/rxnorm", "860975", True),
        ("http://www.nlm.nih.gov/research/umls/rxnorm", "metformin", False),
        ("http://hl7.org/fhir/sid/cvx", "03", True),
        ("http://hl7.org/fhir/sid/cvx", "MMR", False),
        ("http://www.ama-assn.org/go/cpt", "99213", True),
        ("http://www.ama-assn.org/go/cpt", "9921", False),
        ("http://example.org/local", "anything", True),  # unknown systems aren't judged
    ],
)
def test_code_shapes(system: str, code: str, ok: bool) -> None:
    assert (check_coding(system, code) is None) is ok


def test_misspelled_system_points_at_canonical() -> None:
    msg = check_coding("http://www.loinc.org", "4548-4")
    assert msg is not None and "'http://loinc.org'" in msg


def test_required_binding_violations_reported_with_allowed_values() -> None:
    problems = check_resource({"resourceType": "Patient", "id": "p", "gender": "robot"})
    assert problems == ["gender: 'robot' isn't allowed; use one of male, female, other, unknown"]


def test_truncated_enum_uses_full_list() -> None:
    obs = {"resourceType": "Observation", "id": "o", "code": {"text": "x"}}
    assert check_resource({**obs, "status": "cancelled"}) == []  # past the library's "+"
    assert check_resource({**obs, "status": "done"})[0].startswith("status: 'done'")


def test_nested_field_named_like_a_resource_field_uses_its_own_values() -> None:
    enc = {
        "resourceType": "Encounter",
        "id": "e",
        "status": "finished",
        "class": {"code": "IMP"},
        "location": [{"location": {"display": "Ward 3"}, "status": "completed"}],
    }
    assert check_resource(enc) == []  # EncounterLocation.status, not Encounter.status
    enc["location"][0]["status"] = "finished"
    (problem,) = check_resource(enc)
    assert problem.startswith("location[0].status: 'finished' isn't allowed")
    assert "completed" in problem


def test_nested_bindings_use_json_paths() -> None:
    patient = {
        "resourceType": "Patient",
        "id": "p",
        "telecom": [{"system": "phone", "use": "cell", "value": "555"}],
    }
    assert check_resource(patient)[0].startswith("telecom[0].use: 'cell'")


def test_stu3_skips_r4_only_lists() -> None:
    set_fhir_version("STU3")
    try:
        enc = {"resourceType": "Encounter", "id": "e", "status": "onleave"}
        assert check_resource(enc) == []  # STU3 Encounter.status is truncated: not judged
    finally:
        set_fhir_version("R4B")


def test_validate_fails_on_terminology() -> None:
    obs = {
        "resourceType": "Observation",
        "id": "o",
        "status": "final",
        "code": {"coding": [{"system": "http://loinc.org", "code": "4548-5"}]},
    }
    report = validate([obs])
    assert not report["ok"] and report["terminology_invalid"] == 1 and report["invalid"] == 1
    assert "Observation/o terminology: code.coding[0]: LOINC '4548-5'" in report["errors"][0]


def test_runner_stops_at_validate_for_bad_gender() -> None:
    code = (
        "def generate_resources(n=1, seed=0):\n"
        "    return [{'resourceType': 'Patient', 'id': 'p', 'gender': 'robot'}]"
    )
    r = run_generator(code)
    assert not r.ok and r.stage == "validate" and "gender: 'robot'" in r.problems[0]
