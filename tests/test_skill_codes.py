"""Offline guard on codes written in the skills: every LOINC code has a valid check digit.
Meaning and activity need a terminology server: eval/audit_skill_codes.py."""

from __future__ import annotations

import re
from pathlib import Path

from fhir_synth.validation.terminology import check_loinc

SKILLS = Path(__file__).resolve().parents[1] / "src/fhir_synth/skills/builtin"
NOT_LOINC = re.compile(r"Race|Hispanic|Alaska Native", re.I)  # CDC race codes share the shape


def test_loinc_codes_in_skills_are_well_formed() -> None:
    bad = []
    for path in SKILLS.rglob("*.md"):
        for line in path.read_text().splitlines():
            if "LOINC" not in line.upper() and "|" not in line or NOT_LOINC.search(line):
                continue
            for m in re.finditer(r"(?<![\w.-])(\d{1,7}-\d)(?![\w-])", line):
                if check_loinc(m.group(1)):
                    bad.append(f"{path.relative_to(SKILLS)}: {m.group(1)}")
    assert not bad, bad


def test_new_tables_are_present() -> None:
    # The codes models invented before these tables existed.
    text = {p.parent.name: p.read_text() for p in SKILLS.glob("*/SKILL.md")}
    assert "20150-9" in text["longitudinal"] and "20152-5" in text["longitudinal"]
    assert "447694001" in text["medications"]
    assert "401135008" in text["careplan-goals"]
    assert "424619006" in text["encounters"] and "29857009" in text["encounters"]
