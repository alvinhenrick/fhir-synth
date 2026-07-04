"""Tests for the API-key preflight helper (Task 2)."""

from unittest.mock import patch

from fhir_synth.llm import check_environment


def test_mock_provider_needs_no_keys():
    assert check_environment("mock") == []


def test_missing_key_is_reported():
    with patch(
        "litellm.validate_environment",
        return_value={"keys_in_environment": False, "missing_keys": ["OPENAI_API_KEY"]},
    ):
        assert check_environment("gpt-4") == ["OPENAI_API_KEY"]


def test_present_key_reports_empty():
    with patch(
        "litellm.validate_environment",
        return_value={"keys_in_environment": True, "missing_keys": []},
    ):
        assert check_environment("gpt-4") == []
