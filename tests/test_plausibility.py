"""Plausibility checks: values and codes that can't be true for their patient."""

from __future__ import annotations

from importlib.resources import files
from typing import Any

import pytest

from fhir_synth.validation.plausibility import (
    BIRTHSEX,
    check_resources,
    maternity,
    sex_specific,
    value_limits,
)
from fhir_synth.validation.terminology import ICD10CM, LOINC, SNOMED, check_coding

UCUM = "http://unitsofmeasure.org"


def patient(pid: str = "p1", gender: str = "female", born: str = "1980-05-10", **kw: Any) -> dict:
    return {"resourceType": "Patient", "id": pid, "gender": gender, "birthDate": born, **kw}


def birthsex(code: str) -> dict:
    return {"extension": [{"url": BIRTHSEX, "valueCode": code}]}


def obs(oid: str, loinc: str, value: float, unit: str, **kw: Any) -> dict:
    return {
        "resourceType": "Observation",
        "id": oid,
        "status": "final",
        "subject": {"reference": "Patient/p1"},
        "code": {"coding": [{"system": LOINC, "code": loinc}]},
        "valueQuantity": {"value": value, "unit": unit, "system": UCUM, "code": unit},
        **kw,
    }


def condition(cid: str, system: str, code: str, onset: str = "2020-01-01", pid: str = "p1") -> dict:
    return {
        "resourceType": "Condition",
        "id": cid,
        "subject": {"reference": f"Patient/{pid}"},
        "code": {"coding": [{"system": system, "code": code}]},
        "onsetDateTime": onset,
    }


def checks(report: Any) -> list[str]:
    return [p.split("]")[0] + "]" for e in report.errors for p in e["problems"]]


# ── values ───────────────────────────────────────────────────────────────


def test_value_outside_physiological_limits_is_blocking() -> None:
    r = check_resources([patient(), obs("o1", "8867-4", 520, "/min")])
    assert checks(r) == ["[PL-VALUE]"]
    assert "20–300" in r.errors[0]["problems"][0]


def test_abnormal_but_possible_values_pass() -> None:
    r = check_resources(
        [patient(), obs("o1", "8867-4", 180, "/min"), obs("o2", "4548-4", 13.5, "%")]
    )
    assert not r.errors and not r.warnings


def test_wrong_unit_for_the_code_is_blocking() -> None:
    r = check_resources([patient(), obs("o1", "4548-4", 7.1, "mg/dL")])
    assert checks(r) == ["[PL-VALUE]"]
    assert "use %" in r.errors[0]["problems"][0]


def test_common_unit_spellings_are_understood() -> None:
    o = obs("o1", "8867-4", 72, "/min")
    o["valueQuantity"] = {"value": 72, "unit": "beats/minute"}
    r = check_resources([patient(), o, obs("o2", "29463-7", 180, "lbs")])
    assert not r.errors and not r.warnings


def test_unrecognized_unit_is_only_a_warning() -> None:
    r = check_resources([patient(), obs("o1", "8867-4", 72, "thumps")])
    assert not r.errors
    assert r.by_check["PL-UNIT"] == 1


def test_codes_missing_from_the_limits_file_are_not_checked() -> None:
    r = check_resources([patient(), obs("o1", "99999-9", 1e9, "mg/dL")])
    assert not r.errors and not r.warnings


# ── blood pressure ───────────────────────────────────────────────────────


def bp_panel(systolic: float, diastolic: float) -> dict:
    def comp(code: str, v: float) -> dict:
        return {
            "code": {"coding": [{"system": LOINC, "code": code}]},
            "valueQuantity": {"value": v, "unit": "mmHg", "system": UCUM, "code": "mm[Hg]"},
        }

    return {
        "resourceType": "Observation",
        "id": "bp1",
        "subject": {"reference": "Patient/p1"},
        "effectiveDateTime": "2024-03-01T10:00:00Z",
        "code": {"coding": [{"system": LOINC, "code": "85354-9"}]},
        "component": [comp("8480-6", systolic), comp("8462-4", diastolic)],
    }


def test_systolic_below_diastolic_in_a_panel_is_blocking() -> None:
    assert checks(check_resources([patient(), bp_panel(70, 95)])) == ["[PL-BP]"]
    assert not check_resources([patient(), bp_panel(150, 95)]).errors


def test_systolic_below_diastolic_as_separate_observations_is_blocking() -> None:
    t = "2024-03-01T10:00:00Z"
    r = check_resources(
        [
            patient(),
            obs("s", "8480-6", 60, "mm[Hg]", effectiveDateTime=t),
            obs("d", "8462-4", 90, "mm[Hg]", effectiveDateTime=t),
        ]
    )
    assert checks(r) == ["[PL-BP]"]


# ── sex-specific codes ───────────────────────────────────────────────────


def test_male_only_code_for_a_female_patient_is_blocking() -> None:
    r = check_resources([patient(), condition("c1", ICD10CM, "C61")])
    assert checks(r) == ["[PL-SEX]"]
    assert "us-core-birthsex" in r.errors[0]["problems"][0]


def test_icd_codes_match_by_prefix_with_or_without_dots() -> None:
    r = check_resources(
        [
            patient(gender="male"),
            condition("c1", ICD10CM, "O24.410"),
            condition("c2", ICD10CM, "N8000"),
        ]
    )
    assert checks(r) == ["[PL-SEX]", "[PL-SEX]"]


def test_snomed_codes_are_checked() -> None:
    assert checks(check_resources([patient(), condition("c1", SNOMED, "399068003")])) == [
        "[PL-SEX]"
    ]


def test_birth_sex_wins_over_gender() -> None:
    # A transgender woman: birth sex male, gender female. Prostate cancer is plausible.
    trans = patient(gender="female", **birthsex("M"))
    assert not check_resources([trans, condition("c1", ICD10CM, "C61")]).errors

    # Explicit birth sex female: no transgender hint, the code is just wrong.
    r = check_resources([patient(gender="male", **birthsex("F")), condition("c1", ICD10CM, "C61")])
    assert checks(r) == ["[PL-SEX]"]
    assert "us-core-birthsex" not in r.errors[0]["problems"][0]


def test_unknown_sex_and_shared_codes_are_not_checked() -> None:
    r = check_resources(
        [
            patient(gender="unknown"),
            condition("c1", ICD10CM, "C61"),
            patient("p2", gender="male"),
            condition("c2", ICD10CM, "C50.911", pid="p2"),  # breast cancer: both sexes
        ]
    )
    assert not r.errors


def test_family_history_is_not_the_patients_own_condition() -> None:
    fh = {
        "resourceType": "FamilyMemberHistory",
        "id": "f1",
        "patient": {"reference": "Patient/p1"},
        "condition": [{"code": {"coding": [{"system": SNOMED, "code": "399068003"}]}}],
    }
    assert not check_resources([patient(), fh]).errors


# ── ages ─────────────────────────────────────────────────────────────────


def test_pregnancy_in_a_child_is_blocking() -> None:
    r = check_resources([patient(born="2016-01-01"), condition("c1", SNOMED, "77386006")])
    assert checks(r) == ["[PL-PREG-AGE]"]


def test_pregnancy_at_childbearing_age_passes() -> None:
    assert not check_resources([patient(), condition("c1", ICD10CM, "Z34.00")]).errors


def test_year_only_dates_never_give_a_false_age() -> None:
    # Born 2011, event 2020: aged 8 or 9. Only "certainly under 9" is flagged.
    r = check_resources([patient(born="2011"), condition("c1", ICD10CM, "Z33.1", onset="2020")])
    assert not r.errors


def test_events_beyond_a_lifespan_are_blocking() -> None:
    r = check_resources(
        [
            patient(born="1890-01-01"),
            obs("o1", "8867-4", 70, "/min", effectiveDateTime="2020-01-01"),
        ]
    )
    assert checks(r) == ["[PL-MAX-AGE]"]


# ── advisory ─────────────────────────────────────────────────────────────


def med(mid: str, **kw: Any) -> dict:
    return {
        "resourceType": "MedicationRequest",
        "id": mid,
        "subject": {"reference": "Patient/p1"},
        "authoredOn": "2020-06-01",
        **kw,
    }


def test_medication_with_no_reason_is_a_warning() -> None:
    r = check_resources([patient(), med("m1")])
    assert not r.errors and r.by_check["PL-NO-REASON"] == 1
    # A patient with a Condition is fine without an explicit reason.
    assert not check_resources([patient(), condition("c1", ICD10CM, "I10"), med("m1")]).warnings


def test_medication_before_its_reason_is_a_warning() -> None:
    r = check_resources(
        [
            patient(),
            condition("c1", ICD10CM, "I10", onset="2021-01-01"),
            med("m1", reasonReference=[{"reference": "Condition/c1"}]),
        ]
    )
    assert not r.errors and r.by_check["PL-REASON-ORDER"] == 1


def encounter_obs(oid: str, when: str) -> dict:
    return obs(
        oid, "8867-4", 70, "/min", effectiveDateTime=when, encounter={"reference": "Encounter/e1"}
    )


ENCOUNTER = {
    "resourceType": "Encounter",
    "id": "e1",
    "subject": {"reference": "Patient/p1"},
    "period": {"start": "2024-01-10T09:00:00Z", "end": "2024-01-10T10:00:00Z"},
}


def test_observation_before_its_encounter_is_blocking() -> None:
    r = check_resources([patient(), ENCOUNTER, encounter_obs("o1", "2023-06-01T09:00:00Z")])
    assert checks(r) == ["[PL-ENC-BEFORE]"]
    assert "reference the encounter it belongs to" in r.errors[0]["problems"][0]


def test_observation_well_after_its_encounter_is_a_warning() -> None:
    late = encounter_obs("o1", "2024-01-20T09:00:00Z")
    next_day = encounter_obs("o2", "2024-01-11T09:00:00Z")  # within a day: results post late
    r = check_resources([patient(), ENCOUNTER, late, next_day])
    assert not r.errors and r.by_check["PL-ENC-AFTER"] == 1


def test_validate_fails_on_blocking_findings_and_reports_warnings() -> None:
    from fhir_synth.validation import validate

    report = validate([patient(), bp_panel(70, 95), med("m1")])
    assert not report["ok"]
    assert report["plausibility_invalid"] == 1
    assert any("plausibility: [PL-BP]" in e for e in report["errors"])
    assert report["plausibility_by_check"] == {"PL-BP": 1, "PL-NO-REASON": 1}
    assert report["plausibility_warnings"][0].startswith("MedicationRequest/m1: [PL-NO-REASON]")


# ── data files ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("name", ["value_limits.csv", "sex_specific.csv", "maternity.csv"])
def test_data_files_say_where_they_come_from(name: str) -> None:
    text = files("fhir_synth.validation").joinpath("data", "plausibility", name).read_text()
    header = [line for line in text.splitlines() if line.startswith("#")]
    assert any(line.lower().startswith("# source:") for line in header)


def test_every_listed_code_passes_the_terminology_checks() -> None:
    systems = {"icd-10-cm": ICD10CM, "snomed": SNOMED}
    for loinc in value_limits():
        assert check_coding(LOINC, loinc) is None, loinc
    for key, code, *_ in sex_specific() + [(k, c, "", "") for k, c, _ in maternity()]:
        if key == "snomed" or len(code) >= 3:  # ICD-10-CM chapter prefix "O" is not a code
            assert check_coding(systems[key], code) is None, (key, code)


def test_limits_are_ordered() -> None:
    for loinc, per in value_limits().items():
        for unit, (low, high, _) in per.items():
            assert low < high, (loinc, unit)
