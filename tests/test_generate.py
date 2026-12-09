"""Headless generation loop with a scripted fake LLM (no network)."""

from __future__ import annotations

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
    ],
)
def test_extract_code(text: str, expected: str) -> None:
    assert gen.extract_code(text) == expected
