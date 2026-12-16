"""Checks a skill can name in its frontmatter (`checks: [notes]`).

Some rules only make sense when a skill is in use: a request for clinical notes wants each
note to carry an answer key, while a request for a scanned referral letter wants a
DocumentReference without one. The runner can't tell which was asked, so it doesn't demand
these of every run. Instead a skill names its checks, `generate()` runs the checks of the
skills it chose and feeds failures back, and a host agent asks for them with
`fhir-synth run --check` or `run_generator(checks=...)`.

The checks are code here, not model-written: each takes the resources and what the runner
knows about the run (a CheckContext), and returns problems worded for the model, empty when
the run passes. Skills only name checks, so this signature is internal: adding a field to
CheckContext gives every check more to go on without changing any of them.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from .note_scoring import notes_problems
from .story import story_problems


@dataclass(frozen=True)
class CheckContext:
    """What the runner knows about a run beyond its resources."""

    anchor: str | None = None  # the generator's ANCHOR as an ISO date; None if it has none


Check = Callable[[list[dict[str, Any]], CheckContext], list[str]]

CHECKS: dict[str, Check] = {
    "notes": lambda resources, _context: notes_problems(resources),
    "story": lambda resources, context: story_problems(resources, context.anchor),
}


def unknown_checks(names: Iterable[str]) -> list[str]:
    return [n for n in names if n not in CHECKS]


def run_checks(
    names: Iterable[str],
    resources: list[dict[str, Any]],
    context: CheckContext | None = None,
) -> list[str]:
    """Problems from each named check, prefixed with its name. Unknown names are skipped
    (the skill loader warns about them; a typo in a user skill mustn't break a run).
    Without a *context*, a check sees an empty one (no ANCHOR)."""
    context = context or CheckContext()
    out: list[str] = []
    for name in dict.fromkeys(names):  # ordered, no repeats
        if check := CHECKS.get(name):
            out += [f"[{name}] {p}" for p in check(resources, context)]
    return out
