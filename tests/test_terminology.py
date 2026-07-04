"""Tests for pure-Python terminology validation (Task 3)."""

from fhir_synth.code_generator.terminology import extract_codings, validate_terminology


def _ok(url):
    return {"parameter": [{"name": "result", "valueBoolean": True}]}


def _bad(url):
    return {"parameter": [{"name": "result", "valueBoolean": False}]}


def test_extract_codings_finds_condition_code():
    resources = [
        {
            "resourceType": "Condition",
            "id": "c1",
            "code": {"coding": [{"system": "http://loinc.org", "code": "1234-5"}]},
        }
    ]
    codes = {(c["system"], c["code"]) for _, _, c in extract_codings(resources)}
    assert ("http://loinc.org", "1234-5") in codes


def test_valid_code_passes():
    resources = [
        {
            "resourceType": "Condition",
            "id": "c1",
            "code": {"coding": [{"system": "http://loinc.org", "code": "4548-4"}]},
        }
    ]
    assert validate_terminology(resources, http_get=_ok).is_valid


def test_invalid_code_is_flagged():
    resources = [
        {
            "resourceType": "Condition",
            "id": "c1",
            "code": {"coding": [{"system": "http://loinc.org", "code": "9999-9"}]},
        }
    ]
    result = validate_terminology(resources, http_get=_bad)
    assert not result.is_valid
    assert "9999-9" in result.errors[0]["errors"][0]


def test_offline_cache_short_circuits_network():
    resources = [
        {
            "resourceType": "Condition",
            "id": "c1",
            "code": {"coding": [{"system": "http://loinc.org", "code": "4548-4"}]},
        }
    ]

    def boom(url):
        raise AssertionError("network must not be called")

    result = validate_terminology(
        resources, offline_cache={"http://loinc.org|4548-4": True}, http_get=boom
    )
    assert result.is_valid


def test_tx_outage_marks_unknown_not_crash():
    resources = [
        {
            "resourceType": "Condition",
            "id": "c1",
            "code": {"coding": [{"system": "http://loinc.org", "code": "4548-4"}]},
        }
    ]

    def down(url):
        raise OSError("tx down")

    result = validate_terminology(resources, http_get=down)
    assert not result.is_valid
    assert "unknown" in result.errors[0]["errors"][0]
