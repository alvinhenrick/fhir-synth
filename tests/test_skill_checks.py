"""Skill checks: a skill's own rules, run when the skill is in use (design/skill-checks.md)."""

from __future__ import annotations

import logging

import pytest

from fhir_synth import generate as gen
from fhir_synth.runner import run_generator
from fhir_synth.skills.loader import _parse_skill_md
from fhir_synth.validation.note_scoring import notes_problems
from fhir_synth.validation.skill_checks import run_checks

NOTE_GEN = """
import base64

def generate_resources(n: int = 1, seed: int = 0) -> list[dict]:
    out = []
    for i in range(n):
        pid, eid, cid = f"p{i}", f"e{i}", f"c{i}"
        subject = {"reference": f"Patient/{pid}"}
        out += [
            {"resourceType": "Patient", "id": pid, "gender": "female", "birthDate": "1960-01-01"},
            {"resourceType": "Encounter", "id": eid, "status": "finished",
             "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                       "code": "AMB"},
             "subject": subject,
             "period": {"start": "2024-03-01T09:00:00Z", "end": "2024-03-01T09:30:00Z"}},
        ]
        condition = {"resourceType": "Condition", "id": cid, "subject": subject,
                     "code": {"coding": [{"system": "http://snomed.info/sct",
                                          "code": "44054006",
                                          "display": "Type 2 diabetes mellitus"}]},
                     "recordedDate": "2024-03-01"}
        if LINK:
            condition["encounter"] = {"reference": f"Encounter/{eid}"}
        out.append(condition)
        text = "Assessment: type 2 diabetes, stable on diet." if MENTION else "Seen today."
        context = {"encounter": [{"reference": f"Encounter/{eid}"}]}
        if KEY:
            context["related"] = [{"reference": f"Condition/{cid}", "display": "type 2 diabetes"}]
        out.append({
            "resourceType": "DocumentReference", "id": f"d{i}", "status": "current",
            "subject": subject, "date": "2024-03-01T09:30:00Z",
            "type": {"coding": [{"system": "http://loinc.org", "code": "11506-3",
                                 "display": "Progress note"}]},
            "content": [{"attachment": {"contentType": "text/plain",
                         "data": base64.b64encode(text.encode()).decode()}}],
            "context": context,
        })
    return out
"""


def note_gen(*, key: bool = True, mention: bool = True, link: bool = True) -> str:
    return f"KEY = {key}\nMENTION = {mention}\nLINK = {link}\n" + NOTE_GEN


def resources(code: str, n: int = 2) -> list[dict]:
    r = run_generator(code, n=n, check_determinism=False)
    assert r.ok, r.problems
    return r.resources


def test_keyed_notes_that_mention_the_visit_pass() -> None:
    assert notes_problems(resources(note_gen())) == []


def test_notes_without_an_answer_key_are_reported() -> None:
    [problem] = notes_problems(resources(note_gen(key=False)))
    assert "2 of 2 notes have no answer key" in problem and "context.related" in problem


def test_notes_that_miss_the_visit_conditions_are_reported() -> None:
    no_key, recall = notes_problems(resources(note_gen(key=False, mention=False)))
    assert "no answer key" in no_key
    assert "0 of 2 conditions and medication requests" in recall and "Condition/c0" in recall


def test_conditions_not_linked_to_any_note_encounter_are_reported() -> None:
    # The eval fails recall here too; a check that skipped it let a run through.
    [problem] = notes_problems(resources(note_gen(link=False)))
    assert "names a note's encounter" in problem and "Condition.encounter" in problem


def test_no_notes_at_all_is_reported() -> None:
    res = [r for r in resources(note_gen()) if r["resourceType"] != "DocumentReference"]
    [problem] = notes_problems(res)
    assert "no DocumentReference" in problem


def test_run_checks_prefixes_and_skips_unknown_names() -> None:
    res = resources(note_gen(key=False))
    out = run_checks(["notes", "not-a-check", "notes"], res)
    assert len(out) == 1 and out[0].startswith("[notes] ")


def test_runner_fails_a_run_only_when_asked_for_the_check() -> None:
    code = note_gen(key=False)
    assert run_generator(code, n=2).ok  # a document without a key is valid FHIR
    r = run_generator(code, n=2, checks=["notes"])
    assert not r.ok and r.stage == "skill checks" and "answer key" in r.problems[0]


def test_loader_reads_checks_and_warns_on_unknown(caplog: pytest.LogCaptureFixture) -> None:
    md = "---\nname: x\ndescription: d\nchecks: [notes, nope]\n---\nbody"
    with caplog.at_level(logging.WARNING):
        skill = _parse_skill_md(md, "x/SKILL.md")
    assert skill is not None and skill.checks == ["notes", "nope"]
    assert "nope" in caplog.text


def test_generate_feeds_the_chosen_skills_checks_back(monkeypatch: pytest.MonkeyPatch) -> None:
    llm = gen_llm(monkeypatch, note_gen(key=False), note_gen())
    result = gen.generate("2 patients with progress notes", model="fake", n=2, probe_n=0)
    assert result.attempts == 2 and result.report.ok and not result.probe_problems
    retry = llm.calls[2][1]
    assert "skill checks (notes)" in retry and "no answer key" in retry
    assert result.history[0]["stage"] == "skill checks (notes)"


def test_generate_keeps_valid_data_when_checks_never_pass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gen_llm(monkeypatch, note_gen(key=False))
    result = gen.generate("2 patients with notes", model="fake", n=2, probe_n=0, max_attempts=1)
    assert result.report.ok and result.report.resources
    assert any("no answer key" in p for p in result.probe_problems)


class FakeLLM:
    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[str, str]] = []

    def __call__(self, model: str, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.replies.pop(0)


def gen_llm(monkeypatch: pytest.MonkeyPatch, *gens: str) -> FakeLLM:
    # The model picks clinical-notes, so its `notes` check runs.
    llm = FakeLLM(['["clinical-notes"]'] + [f"```python\n{g}\n```" for g in gens])
    monkeypatch.setattr(gen, "_complete", llm)
    return llm


def test_cli_check_option(tmp_path: object) -> None:
    from pathlib import Path

    from typer.testing import CliRunner

    from fhir_synth.cli import app

    script = Path(str(tmp_path)) / "gen.py"
    script.write_text(note_gen(key=False))
    base = ["run", str(script), "-n", "2", "--out", str(Path(str(tmp_path)) / "out")]
    assert CliRunner().invoke(app, base).exit_code == 0
    failed = CliRunner().invoke(app, [*base, "--check", "notes"])
    assert failed.exit_code == 1 and "skill checks" in failed.output
