"""Headless generation loop with a scripted fake LLM (no network)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from fhir_synth import generate as gen


class FakeLLM:
    """Replies in order; records (system, user) pairs it was sent."""

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[str, str]] = []

    def __call__(self, model: str, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.replies.pop(0)


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch, good_generator: str) -> FakeLLM:
    bad = "import uuid\ndef generate_resources(n=1, seed=0):\n    return [uuid.uuid4()]"
    llm = FakeLLM(
        [
            '["vitals-and-labs", "not-a-skill"]',  # skill selection
            f"```python\n{bad}\n```",  # attempt 1: rejected by checks
            f"Here you go:\n```python\n{good_generator}\n```",  # attempt 2: ok
        ]
    )
    monkeypatch.setattr(gen, "_complete", llm)
    return llm


def test_loop_feeds_problems_back_and_succeeds(fake: FakeLLM) -> None:
    result = gen.generate("3 patients with HbA1c", model="fake")
    assert result.report.ok and result.attempts == 2
    assert "patient-variation" in result.skills and "vitals-and-labs" in result.skills
    assert "not-a-skill" not in result.skills
    retry_user = fake.calls[2][1]
    assert "uuid4" in retry_user and "stage 'checks'" in retry_user
    # The rejected first attempt is recorded, so an eval can tell why first tries fail.
    [first] = result.history
    assert first["attempt"] == 1 and first["stage"] == "stage 'checks'"
    assert any("uuid4" in p for p in first["problems"])


def test_system_prompt_carries_contract_and_spec(fake: FakeLLM) -> None:
    gen.generate("3 patients with HbA1c", model="fake")
    system, user = fake.calls[1]
    assert "generate_resources(n: int" in system  # meta-skill contract
    assert "Terminology systems" in system  # meta-skill references
    assert "class_fhir" not in user  # request stays in the user message
    assert user.startswith("Request: 3 patients with HbA1c")


def test_gives_up_after_max_attempts(monkeypatch: pytest.MonkeyPatch) -> None:
    replies: list[Any] = ["[]"] + ["def generate_resources(n=1, seed=0):\n    return 1/0"] * 2
    monkeypatch.setattr(gen, "_complete", FakeLLM(replies))
    result = gen.generate("x", model="fake", max_attempts=2)
    assert not result.report.ok and result.attempts == 2


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("```python\nx = 1\n```", "x = 1"),
        ("```\ny = 2\n```", "y = 2"),
        ("z = 3", "z = 3"),
        ("```py\na\n```\nand\n```python\nlonger = True\n```", "longer = True"),
        ("```python\nx = 1\ny = [", "x = 1\ny = ["),  # cut off: no closing fence
    ],
)
def test_extract_code(text: str, expected: str) -> None:
    assert gen.extract_code(text) == expected


def test_cut_off_reply_asks_for_a_shorter_generator(
    monkeypatch: pytest.MonkeyPatch, good_generator: str
) -> None:
    cut = "```python\ndef generate_resources(n=1, seed=0):\n    return [{'resourceType': 'Pat"
    llm = FakeLLM(["[]", cut, f"```python\n{good_generator}\n```"])
    monkeypatch.setattr(gen, "_complete", llm)
    result = gen.generate("3 patients", model="fake")
    assert result.report.ok and result.attempts == 2
    retry_user = llm.calls[2][1]
    assert "output limit" in retry_user and "shorter" in retry_user
    assert "SyntaxError" not in retry_user


# Valid for the first 150 patients; past that, a branch writes a made-up SNOMED code.
RARE_BRANCH = """
def generate_resources(n: int = 3, seed: int = 0) -> list[dict]:
    out = []
    for i in range(n):
        out.append({"resourceType": "Patient", "id": f"p{i}", "gender": "female",
                    "birthDate": "1970-01-01"})
        if i >= 150:
            out.append({"resourceType": "Condition", "id": f"c{i}",
                        "subject": {"reference": f"Patient/p{i}"},
                        "code": {"coding": [{"system": "http://snomed.info/sct",
                                             "code": "85221008"}]}})
    return out
"""


def _scripted(monkeypatch: pytest.MonkeyPatch, *gens: str) -> FakeLLM:
    llm = FakeLLM(["[]"] + [f"```python\n{g}\n```" for g in gens])
    monkeypatch.setattr(gen, "_complete", llm)
    return llm


def test_probe_catches_a_branch_only_big_runs_reach(
    monkeypatch: pytest.MonkeyPatch, good_generator: str
) -> None:
    llm = _scripted(monkeypatch, RARE_BRANCH, good_generator)
    result = gen.generate("10 patients", model="fake", n=10)
    assert result.report.ok and result.attempts == 2 and not result.probe_problems
    retry = llm.calls[2][1]
    assert "n=200, seed=1 (it passed with n=10, seed=0)" in retry and "85221008" in retry


SEED_BRANCH = RARE_BRANCH.replace("if i >= 150:", "if seed != 0 and i == 0:")


def test_probe_runs_another_seed(monkeypatch: pytest.MonkeyPatch, good_generator: str) -> None:
    # Passes at seed 0 at any size; only another seed reaches the made-up code.
    llm = _scripted(monkeypatch, SEED_BRANCH, good_generator)
    result = gen.generate("10 patients", model="fake", n=10)
    assert result.attempts == 2 and "85221008" in llm.calls[2][1]


def test_probe_problems_reported_when_attempts_run_out(monkeypatch: pytest.MonkeyPatch) -> None:
    _scripted(monkeypatch, RARE_BRANCH)
    result = gen.generate("10 patients", model="fake", n=10, max_attempts=1)
    assert result.report.ok and len(result.report.resources) == 10  # the requested data is fine
    assert any("85221008" in p for p in result.probe_problems)


def test_probe_off_or_already_big_enough(monkeypatch: pytest.MonkeyPatch) -> None:
    _scripted(monkeypatch, RARE_BRANCH)
    assert gen.generate("x", model="fake", n=10, probe_n=0).attempts == 1
    _scripted(monkeypatch, RARE_BRANCH)
    assert gen.generate("x", model="fake", n=100, probe_n=100).report.ok  # no probe at n >= probe_n


def test_worse_retry_falls_back_to_the_generator_that_passed_at_n(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crash = "def generate_resources(n=1, seed=0):\n    return 1/0"
    _scripted(monkeypatch, RARE_BRANCH, crash)
    result = gen.generate("10 patients", model="fake", n=10, max_attempts=2)
    assert result.report.ok and "85221008" in result.code
    assert result.attempts == 2 and any("85221008" in p for p in result.probe_problems)


# Honours n up to 120 patients, then silently stops: valid at any n, short at scale.
CAPPED = """
def generate_resources(n: int = 3, seed: int = 0) -> list[dict]:
    return [{"resourceType": "Patient", "id": f"p{i}", "gender": "male",
             "birthDate": "1970-01-01"} for i in range(min(n, 120))]
"""


def test_probe_catches_a_generator_that_caps_the_patient_count(
    monkeypatch: pytest.MonkeyPatch, good_generator: str
) -> None:
    llm = _scripted(monkeypatch, CAPPED, good_generator)
    result = gen.generate("10 patients", model="fake", n=10)
    assert result.attempts == 2
    assert "n=200 produced 120 Patient resources" in llm.calls[2][1]


def test_probe_count_not_enforced_when_n_isnt_patients(monkeypatch: pytest.MonkeyPatch) -> None:
    families = """
def generate_resources(n: int = 3, seed: int = 0) -> list[dict]:
    return [{"resourceType": "Patient", "id": f"p{i}", "gender": "male",
             "birthDate": "1970-01-01"} for i in range(min(n, 120) * 2)]
"""
    _scripted(monkeypatch, families)
    result = gen.generate("10 families", model="fake", n=10)  # 20 patients for n=10
    assert result.attempts == 1 and not result.probe_problems


DANGLING = """
def generate_resources(n: int = 1, seed: int = 0) -> list[dict]:
    return [{"resourceType": "Patient", "id": "p1"},
            {"resourceType": "Observation", "id": "o1", "status": "final",
             "code": {"text": "x"}, "subject": {"reference": "Patient/missing"}}]
"""


def test_repaired_references_are_fed_back(
    monkeypatch: pytest.MonkeyPatch, good_generator: str
) -> None:
    # The runner repairs the reference and passes; the model still hears about it.
    llm = _scripted(monkeypatch, DANGLING, good_generator)
    result = gen.generate("1 patient", model="fake", n=1, probe_n=0)
    assert result.attempts == 2 and result.report.references_repaired == 0
    retry = llm.calls[2][1]
    assert "reference repair" in retry and "Patient/missing → Patient/p1" in retry
    assert result.history[0]["stage"].startswith("reference repair")


def test_repaired_output_kept_when_attempts_run_out(monkeypatch: pytest.MonkeyPatch) -> None:
    _scripted(monkeypatch, DANGLING)
    result = gen.generate("1 patient", model="fake", n=1, probe_n=0, max_attempts=1)
    assert result.report.ok and result.report.references_repaired == 1  # data still usable
    assert any("Patient/missing" in p for p in result.probe_problems)


def test_skill_selection_is_capped_in_the_models_order(monkeypatch: pytest.MonkeyPatch) -> None:
    from fhir_synth.skills import SkillLoader

    skills = SkillLoader().discover()
    names = [s.name for s in skills if not s.always]
    picked = list(reversed(names))[: gen.MAX_SKILLS + 2]
    monkeypatch.setattr(gen, "_complete", FakeLLM([json.dumps(picked)]))
    chosen = {s.name for s in gen.select_skills("x", skills, "fake")}
    assert chosen == set(picked[: gen.MAX_SKILLS])
