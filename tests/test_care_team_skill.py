"""The care-team skill's CareTeam example validates, and a CarePlan points at it by reference."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from fhir_synth.validation import validate

SKILL_MD = Path(__file__).resolve().parents[1] / "src/fhir_synth/skills/builtin/care-team/SKILL.md"


def _team(pid: str, pcp: dict[str, Any], org: dict[str, Any]) -> dict[str, Any]:
    blocks = re.findall(r"```python\n(.*?)```", SKILL_MD.read_text(), flags=re.DOTALL)
    (block,) = [b for b in blocks if '"resourceType": "CareTeam"' in b]
    scope: dict[str, Any] = {"pid": pid, "pcp": pcp, "org": org, "since": "2024-01-15"}
    exec(block, scope)  # noqa: S102 - our own skill text
    return scope["team"]


def test_care_team_example_is_valid_and_referenced_from_a_plan() -> None:
    org = {"resourceType": "Organization", "id": "org1", "name": "Valley Health Partners"}
    pcp = {
        "resourceType": "Practitioner",
        "id": "pcp1",
        "identifier": [{"system": "http://hl7.org/fhir/sid/us-npi", "value": "1234567893"}],
        "name": [{"family": "Rivera", "given": ["Ana"]}],
    }
    patient = {"resourceType": "Patient", "id": "p1", "gender": "female", "birthDate": "1960-03-02"}
    team = _team("p1", pcp, org)
    plan = {
        "resourceType": "CarePlan",
        "id": "plan1",
        "status": "active",
        "intent": "plan",
        "subject": {"reference": "Patient/p1"},
        "careTeam": [{"reference": f"CareTeam/{team['id']}"}],
    }
    report = validate([org, pcp, patient, team, plan])
    assert report["ok"], report["errors"]
