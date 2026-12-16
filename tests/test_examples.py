"""What a first user runs works: the example generators and `fhir-synth --version`."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from fhir_synth import __version__
from fhir_synth.cli import app
from fhir_synth.runner import run_generator

EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"
# A patient story is one placeholder Patient by design, so it gets its own test.
STORY = EXAMPLES_DIR / "patient_story.py"
EXAMPLES = sorted(p for p in EXAMPLES_DIR.glob("*.py") if p != STORY)


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.name)
def test_example_generator_runs_clean(path: Path) -> None:
    report = run_generator(path.read_text(), n=20, seed=1)
    assert report.ok, report.problems
    assert report.deterministic
    assert report.validation["resource_counts"]["Patient"] == 20


def test_patient_story_example_passes_the_story_check() -> None:
    report = run_generator(STORY.read_text(), n=1, seed=1, checks=["story"])
    assert report.ok, report.problems
    assert report.deterministic
    assert report.validation["resource_counts"]["Patient"] == 1
    assert report.anchor is not None


def test_examples_exist() -> None:
    assert EXAMPLES


def test_version_flag() -> None:
    result = CliRunner().invoke(app, ["--version"])
    assert result.exit_code == 0 and result.output.strip() == f"fhir-synth {__version__}"
