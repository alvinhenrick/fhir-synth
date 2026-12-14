"""The fhir-synth skill's contract example is code models copy: it has to run and pass."""

from __future__ import annotations

import re
from pathlib import Path

from fhir_synth.runner import run_generator

SKILL_MD = Path(__file__).resolve().parents[1] / "src/fhir_synth/skills/builtin/fhir-synth/SKILL.md"


def test_contract_example_runs_and_validates() -> None:
    m = re.search(r"## The contract\n\n```python\n(.*?)```", SKILL_MD.read_text(), re.DOTALL)
    assert m, "contract example not found"
    report = run_generator(m.group(1), n=3)
    assert report.ok, report.problems
    assert {r["resourceType"] for r in report.resources} == {"Patient", "Encounter"}
