"""The eval's trajectory check: one series per code, and no data is a failure."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "eval"))

from realism import trajectory  # noqa: E402

RULE = {"codes": ["20150-9", "20152-5"], "min_count": 3, "years": 2, "direction": "down"}


def obs(i: int, code: str, year: int, value: float) -> dict:
    return {
        "resourceType": "Observation",
        "id": f"o{i}",
        "subject": {"reference": "Patient/p1"},
        "code": {"coding": [{"system": "http://loinc.org", "code": code}]},
        "effectiveDateTime": f"{year}-03-01",
        "valueQuantity": {"value": value},
    }


PATIENT = {"resourceType": "Patient", "id": "p1"}


def test_each_code_is_its_own_series():
    # FEV1 in liters falls; % predicted values would sort last and look like a rise if pooled.
    liters = [obs(i, "20150-9", 2020 + i, v) for i, v in enumerate([2.4, 2.1, 1.8])]
    percent = [obs(10 + i, "20152-5", 2020 + i, v) for i, v in enumerate([72.0, 61.0, 49.0])]
    ok, _ = trajectory([PATIENT, *liters, *percent], RULE)
    assert ok


def test_patient_without_matching_data_fails():
    other = [obs(i, "19926-5", 2020 + i, v) for i, v in enumerate([0.7, 0.6, 0.5])]
    ok, detail = trajectory([PATIENT, *other], RULE)
    assert not ok and "1 without data" in detail


def test_rising_series_fails_a_downward_rule():
    rising = [obs(i, "20150-9", 2020 + i, v) for i, v in enumerate([1.8, 2.1, 2.4])]
    assert not trajectory([PATIENT, *rising], RULE)[0]
