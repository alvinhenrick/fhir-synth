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
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fhir_synth.runner import RunReport, run_generator
from fhir_synth.skills import Skill, SkillLoader
from fhir_synth.spec import set_fhir_version, spec_summary
from fhir_synth.validation.skill_checks import CheckContext, run_checks

META_SKILL = "fhir-synth"


@dataclass
class GenerateResult:
    code: str
    report: RunReport
    attempts: int
    skills: list[str]
    # Problems the generator still had after the last attempt, though its run passed:
    # references the runner repaired, the chosen skills' checks, or failures at probe_n
    # patients. The report above (at the requested n) is valid; these say what's still
    # wrong with the code.
    probe_problems: list[str] = field(default_factory=list)
    # Why each rejected attempt was rejected: {"attempt", "stage", "problems"}, oldest first.
    history: list[dict[str, Any]] = field(default_factory=list)


def _repair_problems(report: RunReport) -> list[str]:
    """A passing run whose references the runner had to repair, as problems to fix."""
    if not report.references_repaired:
        return []
    return [
        f"{report.references_repaired} reference(s) pointed at resources that don't exist, "
        "and the runner repointed each to the only resource of that type. Make every "
        "reference name a resource you create (Type/id), e.g. the patient's own encounter: "
        + "; ".join(report.repair_details[:5])
    ]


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


def _patients(report: RunReport) -> int:
    return int(report.validation.get("resource_counts", {}).get("Patient", 0))


_OPEN_FENCE = r"```(?:python|py)?\s*\n"


def extract_code(text: str) -> str:
    """Pull the Python out of a fenced block; fall back to the whole reply."""
    blocks = re.findall(_OPEN_FENCE + r"(.*?)```", text, flags=re.DOTALL)
    if blocks:
        return str(max(blocks, key=len)).strip()
    return re.sub(r"^" + _OPEN_FENCE, "", text.strip()).strip()  # a cut-off reply's fence


def cut_off(text: str) -> bool:
    """A code fence that never closes: the reply hit the model's output limit."""
    return text.count("```") % 2 == 1


def _cut_off_problem(code: str) -> str:
    return (
        f"your reply was cut off at the model's output limit after {code.count(chr(10)) + 1} "
        "lines, before gen.py ended. Write a shorter gen.py: fill repeated text such as notes "
        "from a few templates in a loop instead of writing each one out, keep helpers short, "
        "and leave out comments and docstrings"
    )


# How many skills the model may pick. At 4, a request touching five skills dropped one: "visits
# with labs, medications and a progress note" lost clinical-notes 3 times in 8, so the model
# never saw the note pattern and the notes check never ran.
MAX_SKILLS = 6


def select_skills(prompt: str, skills: list[Skill], model: str) -> list[Skill]:
    """Let the model pick relevant skills from the catalog (name + description)."""
    pickable = [s for s in skills if not s.always]
    catalog = "\n".join(f"- {s.name}: {s.description}" for s in pickable)
    reply = _complete(
        model,
        "You choose reference material. Reply with a JSON array of skill names only.",
        f"Request: {prompt}\n\nSkills:\n{catalog}\n\n"
        f"Which skills (at most {MAX_SKILLS}) would help write this data generator? "
        "Include every skill for something the request asks for.",
    )
    match = re.search(r"\[.*?\]", reply, flags=re.DOTALL)
    picked = json.loads(match.group(0)) if match else []
    names = set([n for n in picked if isinstance(n, str)][:MAX_SKILLS])  # in the model's order
    return [s for s in pickable if s.name in names]


def _system_prompt(meta: Skill, chosen: list[Skill], fhir_version: str) -> str:
    types = sorted({t for s in chosen for t in s.resource_types} | {"Patient"})
    refs = Path(meta.path).parent / "references"
    parts = [meta.body]
    for f in sorted(refs.glob("*.md")) if refs.is_dir() else []:
        parts.append(f.read_text())
    parts += [s.body for s in chosen]
    # No model-class import list: generators write plain dicts (the fhir-synth skill says
    # why), and the list only invites model objects. Agents still get it from fhir_spec.
    parts += [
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
    probe_n: int = 200,
) -> GenerateResult:
    """Ask *model* for a generator, run it, feed problems back, repeat.

    A generator that passes at *n* is run again at *probe_n* patients and a different seed
    (no determinism check), because code in a branch only some patients reach, such as a
    made-up code, passes a small run and fails a big one, and a branch can hide behind one
    seed. Its problems are fed back like any other.
    ``probe_n=0`` turns this off.
    """
    set_fhir_version(fhir_version)
    skills = SkillLoader(user_dirs=skill_dirs).discover()
    meta_skill = next(s for s in skills if s.name == META_SKILL)
    always = [s for s in skills if s.always and s.name != META_SKILL]
    chosen = always + select_skills(prompt, skills, model)
    system = _system_prompt(meta_skill, chosen, fhir_version)

    user = f"Request: {prompt}"
    code = ""
    report: RunReport | None = None
    names = [s.name for s in chosen]
    skill_checks = [c for s in chosen for c in s.checks]
    probe = probe_n if probe_n and (n is None or n < probe_n) else 0
    # The last attempt that passed at n but not at probe_n: kept so a worse retry can't
    # leave the caller with nothing valid.
    fallback: GenerateResult | None = None
    history: list[dict[str, Any]] = []

    def result(
        code: str, report: RunReport, attempts: int, probe_problems: list[str] | None = None
    ) -> GenerateResult:
        return GenerateResult(code, report, attempts, names, list(probe_problems or []), history)

    for attempt in range(1, max_attempts + 1):
        reply = _complete(model, system, user)
        code = extract_code(reply)
        report = run_generator(
            code, n=n, seed=seed, fhir_version=fhir_version, executor=executor, meta=meta
        )
        if report.ok:
            # Problems with a run that passed: references the runner had to repair (it
            # repoints a reference to a missing resource), and a bigger run's problems.
            late = _repair_problems(report)
            where = [f"reference repair (it passed with n={n}, seed={seed})"] if late else []
            # The chosen skills' own rules, e.g. clinical notes need an answer key. Late, not a
            # runner gate here, so valid data is still kept if the model can't satisfy them.
            context = CheckContext(anchor=report.anchor)
            if checked := run_checks(skill_checks, report.resources, context):
                where.append(f"skill checks ({', '.join(dict.fromkeys(skill_checks))})")
                late += checked
            if probe:
                big = run_generator(
                    code,
                    n=probe,
                    seed=seed + 1,  # another seed too: some branches hide behind one seed
                    fhir_version=fhir_version,
                    executor=executor,
                    meta=meta,
                    check_determinism=False,
                )
                big_problems = list(big.problems)
                if big.ok and _patients(report) == n and _patients(big) != probe:
                    # n counted patients at the requested size, so it must at probe size too
                    big_problems.append(
                        f"n={probe} produced {_patients(big)} Patient resources; generate "
                        "exactly n (don't cap the count with a fixed list or range)"
                    )
                if big_problems:
                    where.append(
                        f"stage '{big.stage}' when run with n={probe}, seed={seed + 1} "
                        f"(it passed with n={n}, seed={seed})"
                    )
                late += big_problems
            if not late:
                return result(code, report, attempt)
            fallback = result(code, report, attempt, late)
            if attempt == max_attempts:
                return fallback
            stage = " and ".join(where)
            problems = late
        elif cut_off(reply):
            stage, problems = "the output limit", [_cut_off_problem(code)]
        else:
            stage, problems = f"stage '{report.stage}'", report.problems
        history.append(
            {"attempt": attempt, "stage": stage, "problems": [p[:300] for p in problems[:3]]}
        )
        user = (
            f"Request: {prompt}\n\nYour previous gen.py:\n```python\n{code}\n```\n\n"
            f"fhir-synth rejected it at {stage}:\n- "
            + "\n- ".join(problems[:15])
            + "\n\nFix these problems and return the complete corrected gen.py."
        )
    assert report is not None
    if fallback is not None:
        fallback.attempts = max_attempts
        return fallback
    return result(code, report, max_attempts)
