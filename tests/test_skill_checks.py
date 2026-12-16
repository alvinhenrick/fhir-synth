"""Skill checks: a skill's own rules, run when the skill is in use (design/skill-checks.md)."""

from __future__ import annotations

import logging

import pytest

from fhir_synth import generate as gen
from fhir_synth.runner import run_generator
from fhir_synth.skills.loader import SkillLoader, _parse_skill_md
from fhir_synth.validation.note_scoring import notes_problems
from fhir_synth.validation.skill_checks import CheckContext, run_checks, unknown_checks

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


# ── story: a self-contained set of resources around one placeholder Patient ──

ANCHOR_DAY = "2025-01-01"


def story() -> list[dict]:
    """A clean patient story: one placeholder Patient plus the resources that support it."""
    subject = {"reference": "Patient/pat-0001", "display": "Ada Quist"}
    return [
        {
            "resourceType": "Patient",
            "id": "pat-0001",
            "name": [{"family": "Quist", "given": ["Ada"]}],
            "gender": "female",
            "birthDate": "1970-05-01",
        },
        {"resourceType": "Organization", "id": "org-0001", "name": "Riverside Clinic"},
        {
            "resourceType": "Encounter",
            "id": "enc-0001",
            "status": "finished",
            "class": {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                "code": "AMB",
            },
            "subject": subject,
            "serviceProvider": {"reference": "Organization/org-0001"},
            "period": {"start": "2024-03-01T09:00:00Z", "end": "2024-03-01T09:30:00Z"},
        },
        {
            "resourceType": "Condition",
            "id": "cond-0001",
            "subject": {"reference": "Patient/pat-0001"},
            "encounter": {"reference": "Encounter/enc-0001"},
            "code": {"text": "Essential hypertension"},
            "recordedDate": "2024-03-01",
            "note": [{"text": "Patient reports good adherence to diet."}],
        },
    ]


def _cond(res: list[dict]) -> dict:
    return next(r for r in res if r["resourceType"] == "Condition")


def _set(path: tuple, value: object):
    """A change to the Condition: set the field at *path* to *value*."""

    def change(res: list[dict]) -> None:
        node = _cond(res)
        for key in path[:-1]:
            node = node[key]
        node[path[-1]] = value

    return change


def _add(resource: dict):
    return lambda res: res.append(resource)


def _no_change(res: list[dict]) -> None:
    return None


STORY_RULES = [
    # (rule, change that still passes, change that breaks it, words the problem must contain)
    (
        "a: exactly one Patient",
        _no_change,
        _add({"resourceType": "Patient", "id": "pat-0002", "gender": "male"}),
        ["2 Patient resources", "exactly one", "n = 1"],
    ),
    (
        "b: no Person",
        _add({"resourceType": "Practitioner", "id": "prac-0001"}),
        _add({"resourceType": "Person", "id": "per-0001"}),
        ["Person/per-0001", "Person"],
    ),
    (
        "d: full dates only",
        _set(("recordedDate",), "2024-03-01T10:00:00Z"),
        _set(("recordedDate",), "2024-03"),
        ["Condition/cond-0001 recordedDate", "'2024-03'", "full date"],
    ),
    (
        "d: year-only dates",
        _set(("onsetDateTime",), "2019-06-15"),
        _set(("onsetDateTime",), "2019"),
        ["Condition/cond-0001 onsetDateTime", "'2019'", "full date"],
    ),
    (
        "d: on or before ANCHOR",
        _set(("recordedDate",), ANCHOR_DAY),
        _set(("recordedDate",), "2025-06-01"),
        ["Condition/cond-0001 recordedDate", "2025-06-01", "after ANCHOR (2025-01-01)"],
    ),
    (
        "e: name only in Patient.name and the Patient reference display",
        _set(("subject",), {"reference": "Patient/pat-0001", "display": "Ada Quist"}),
        _set(("note",), [{"text": "Ada reports good adherence to diet."}]),
        ["Condition/cond-0001 note[0].text", "'Ada'", "Patient.name"],
    ),
    (
        "e: another person's name may share the surname",
        _add({"resourceType": "Practitioner", "id": "prac-0001", "name": [{"family": "Quist"}]}),
        _set(("note",), [{"text": "Mrs. Quist reports good adherence."}]),
        ["Condition/cond-0001 note[0].text", "'Quist'"],
    ),
    (
        "e: no name in narrative",
        _set(("code", "text"), "Essential hypertension"),
        _set(("text",), {"status": "generated", "div": "<div>Quist, hypertension</div>"}),
        ["Condition/cond-0001 text.div", "'Quist'"],
    ),
    (
        "f: ids only as id and in references",
        _set(("identifier",), [{"system": "http://example.org/conditions", "value": "C-77"}]),
        _set(("identifier",), [{"system": "http://example.org/conditions", "value": "cond-0001"}]),
        ["Condition/cond-0001 identifier[0].value", "'cond-0001'", "references"],
    ),
    (
        "f: no id in a URL",
        _set(("encounter",), {"reference": "Encounter/enc-0001"}),
        _set(
            ("extension",),
            [
                {
                    "url": "http://example.org/src",
                    "valueUri": "http://example.org/Encounter/enc-0001",
                }
            ],
        ),
        ["Condition/cond-0001 extension[0].valueUri", "'enc-0001'"],
    ),
    (
        "g: no empty arrays",
        _set(("category",), [{"text": "problem-list-item"}]),
        _set(("category",), []),
        ["Condition/cond-0001 category", "empty", "omit"],
    ),
    (
        "g: no empty strings or objects",
        _set(("note",), [{"text": "Stable."}]),
        _set(("note",), [{"text": ""}]),
        ["Condition/cond-0001 note[0].text", "empty"],
    ),
]


@pytest.mark.parametrize("rule, good, bad, words", STORY_RULES, ids=[r[0] for r in STORY_RULES])
def test_story_rule(rule: str, good, bad, words: list[str]) -> None:
    context = CheckContext(anchor=ANCHOR_DAY)
    passing = story()
    good(passing)
    assert run_checks(["story"], passing, context) == []

    failing = story()
    bad(failing)
    problems = run_checks(["story"], failing, context)
    assert problems, rule
    text = " | ".join(problems)
    assert all(p.startswith("[story] ") for p in problems)
    for w in words:
        assert w in text, f"{rule}: {w!r} not in {text}"


def test_story_without_anchor_is_a_problem_not_a_skip() -> None:
    res = story()
    _set(("recordedDate",), "2024")(res)
    problems = run_checks(["story"], res, CheckContext(anchor=None))
    text = " | ".join(problems)
    assert "ANCHOR" in text and "datetime(" in text
    assert "full date" in text  # the partial-date rule still runs


def test_story_name_inside_a_base64_note_is_found() -> None:
    import base64

    res = story()
    res.append(
        {
            "resourceType": "DocumentReference",
            "id": "doc-0001",
            "status": "current",
            "subject": {"reference": "Patient/pat-0001"},
            "date": "2024-03-01T09:30:00Z",
            "content": [
                {
                    "attachment": {
                        "contentType": "text/plain",
                        "data": base64.b64encode(b"Ms. Quist was seen today.").decode(),
                    }
                }
            ],
        }
    )
    [problem] = run_checks(["story"], res, CheckContext(anchor=ANCHOR_DAY))
    assert "DocumentReference/doc-0001 content[0].attachment.data" in problem
    assert "'Quist'" in problem


def test_notes_check_still_works_with_a_context() -> None:
    plain = run_checks(["notes"], resources(note_gen(key=False)))
    with_context = run_checks(["notes"], resources(note_gen(key=False)), CheckContext(anchor=None))
    assert plain == with_context and plain


def test_patient_story_skill_loads_with_its_check() -> None:
    skills = {s.name: s for s in SkillLoader().discover()}
    skill = skills["patient-story"]
    assert skill.checks == ["story"]
    assert skill.always is False
    for s in skills.values():
        assert unknown_checks(s.checks) == [], s.name
