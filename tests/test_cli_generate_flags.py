"""Tests for CLI onboarding preflight and new generate flags (Task 5)."""

from unittest.mock import patch

from typer.testing import CliRunner

from fhir_synth.cli import app

runner = CliRunner()


def test_missing_key_gives_friendly_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch("fhir_synth.llm.check_environment", return_value=["OPENAI_API_KEY"]):
        result = runner.invoke(app, ["generate", "1 patient", "--provider", "gpt-4"])
    assert result.exit_code == 1
    assert "OPENAI_API_KEY" in result.output
    assert "mock" in result.output  # points at the escape hatch


def test_mock_run_succeeds_without_keys(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["generate", "2 patients", "--provider", "mock", "--seed", "7"])
    assert result.exit_code == 0, result.output
