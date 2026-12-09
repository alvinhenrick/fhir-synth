"""Headless authoring: an LLM writes the generator, the runner judges it.

For CI and for people without an agent host. Inside Claude Code, Codex,
Cursor, Copilot etc. you don't need this — the host model writes the script
and calls `fhir-synth run` / the MCP `run_generator` tool itself.

Requires the `llm` extra (`litellm`). Any LiteLLM model string works,
including Bedrock/Vertex/Azure via their standard environment variables.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fhir_synth.runner import RunReport, run_generator
from fhir_synth.skills import Skill, SkillLoader
from fhir_synth.spec import import_guide, set_fhir_version, spec_summary

META_SKILL = "fhir-synth"


@dataclass
class GenerateResult:
    code: str
    report: RunReport
    attempts: int
    skills: list[str]


def _complete(model: str, system: str, user: str) -> str:
    try:
        import litellm
    except ImportError as exc:  # pragma: no cover - exercised only without the extra
        raise ImportError('Headless generation needs: pip install "fhir-synth[llm]"') from exc
    resp = litellm.completion(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    return resp.choices[0].message.content or ""


def extract_code(text: str) -> str:
    """Pull the Python out of a fenced block; fall back to the whole reply."""
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.DOTALL)
    return max(blocks, key=len).strip() if blocks else text.strip()


def select_skills(prompt: str, skills: list[Skill], model: str) -> list[Skill]:
    """Let the model pick relevant skills from the catalog (name + description)."""
    pickable = [s for s in skills if not s.always]
    catalog = "\n".join(f"- {s.name}: {s.description}" for s in pickable)
    reply = _complete(
        model,
        "You choose reference material. Reply with a JSON array of skill names only.",
        f"Request: {prompt}\n\nSkills:\n{catalog}\n\n"
        "Which skills (at most 4) would help write this data generator?",
    )
    match = re.search(r"\[.*?\]", reply, flags=re.DOTALL)
    names = set(json.loads(match.group(0))) if match else set()
    return [s for s in pickable if s.name in names]


def _system_prompt(meta: Skill, chosen: list[Skill], fhir_version: str) -> str:
    types = sorted({t for s in chosen for t in s.resource_types} | {"Patient"})
    refs = Path(meta.path).parent / "references"
    parts = [meta.body]
    for f in sorted(refs.glob("*.md")) if refs.is_dir() else []:
        parts.append(f.read_text())
    parts += [s.body for s in chosen]
    parts += [
        f"FHIR {fhir_version} imports:\n{import_guide(types)}",
        f"FHIR {fhir_version} fields for the main resource types:\n{spec_summary(types)}",
        "Reply with the complete gen.py in one ```python block and nothing else.",
    ]
    return "\n\n---\n\n".join(parts)


def generate(
    prompt: str,
    *,
    model: str,
    n: int | None = None,
    seed: int = 0,
    fhir_version: str = "R4B",
    executor: str = "local",
    skill_dirs: list[Path] | None = None,
    max_attempts: int = 3,
    meta: dict[str, Any] | None = None,
) -> GenerateResult:
    """Ask *model* for a generator, run it, feed problems back, repeat."""
    set_fhir_version(fhir_version)
    skills = SkillLoader(user_dirs=skill_dirs).discover()
    meta_skill = next(s for s in skills if s.name == META_SKILL)
    always = [s for s in skills if s.always and s.name != META_SKILL]
    chosen = always + select_skills(prompt, skills, model)
    system = _system_prompt(meta_skill, chosen, fhir_version)

    user = f"Request: {prompt}"
    code = ""
    report: RunReport | None = None
    for attempt in range(1, max_attempts + 1):
        code = extract_code(_complete(model, system, user))
        report = run_generator(
            code, n=n, seed=seed, fhir_version=fhir_version, executor=executor, meta=meta
        )
        if report.ok:
            return GenerateResult(code, report, attempt, [s.name for s in chosen])
        user = (
            f"Request: {prompt}\n\nYour previous gen.py:\n```python\n{code}\n```\n\n"
            f"fhir-synth rejected it at stage '{report.stage}':\n- "
            + "\n- ".join(report.problems[:15])
            + "\n\nFix these problems and return the complete corrected gen.py."
        )
    assert report is not None
    return GenerateResult(code, report, max_attempts, [s.name for s in chosen])
