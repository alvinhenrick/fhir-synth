"""Run a generator script end to end and say exactly what's wrong with it.

    check → execute → execute again (determinism) → repair refs → meta → validate
      → skill checks (only those asked for)

This is the one operation every surface (CLI, MCP, headless `generate`) shares.
No LLM involved.
"""

import hashlib
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from fhir_synth.output import apply_meta, write_ndjson, write_patient_bundles
from fhir_synth.sandbox import check_script, fix_common_imports, get_executor
from fhir_synth.spec import set_fhir_version
from fhir_synth.validation import repair_references, validate
from fhir_synth.validation.skill_checks import CheckContext, run_checks


@dataclass
class RunReport:
    ok: bool
    stage: str  # where it stopped: checks | execute | determinism | validate | skill checks | done
    problems: list[str] = field(default_factory=list)
    resources: list[dict[str, Any]] = field(default_factory=list)
    validation: dict[str, Any] = field(default_factory=dict)
    deterministic: bool | None = None
    references_repaired: int = 0
    # What the repair changed, "Type/old → Type/new" (first 10), so a caller can say what broke.
    repair_details: list[str] = field(default_factory=list)
    n: int | None = None
    seed: int = 0
    # The script's module-level ANCHOR as an ISO date, None when it declares none. Every date
    # a generator writes is relative to it, so a loader can shift them to a new anchor.
    anchor: str | None = None
    fhir_version: str = "R4B"
    code_sha256: str = ""
    seconds: float = 0.0

    def summary(self, sample: int = 0) -> dict[str, Any]:
        """JSON-able report without the full resource list (plus *sample* resources)."""
        d = asdict(self)
        d.pop("resources")
        d["resource_count"] = len(self.resources)
        if sample:
            d["sample"] = self.resources[:sample]
        return d


def _not_json(obj: Any, path: str = "") -> str | None:
    """Path and type of the first value JSON can't hold, such as a date object, or None."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if (found := _not_json(v, f"{path}.{k}" if path else str(k))) is not None:
                return found
        return None
    if isinstance(obj, list):
        for i, v in enumerate(obj):
            if (found := _not_json(v, f"{path}[{i}]")) is not None:
                return found
        return None
    if obj is None or isinstance(obj, str | int | float | bool):
        return None
    return f"{path} is a {type(obj).__name__}"


def _digest(resources: list[dict[str, Any]]) -> str:
    return hashlib.sha256(json.dumps(resources, sort_keys=True).encode()).hexdigest()


def _first_difference(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> str:
    if len(a) != len(b):
        return f"run 1 returned {len(a)} resources, run 2 returned {len(b)}"
    for x, y in zip(a, b, strict=True):
        if x != y:
            keys = [k for k in sorted(set(x) | set(y)) if x.get(k) != y.get(k)]
            return f"first difference in {x.get('resourceType')} at field(s) {', '.join(keys[:5])}"
    return "outputs differ"


def run_generator(
    code: str,
    *,
    n: int | None = None,
    seed: int = 0,
    fhir_version: str = "R4B",
    executor: str = "local",
    check_determinism: bool = True,
    meta: dict[str, Any] | None = None,
    timeout: int = 120,
    checks: list[str] | None = None,
) -> RunReport:
    """Run `generate_resources(n, seed)` from *code* and validate the output.

    Args:
        code: Python source defining `generate_resources(n, seed) -> list[dict]`.
        n: Number of patients. None uses the script's own default.
        seed: Seed passed to the script. Same (code, n, seed) ⇒ same output.
        fhir_version: "R4B" or "STU3".
        executor: "local" (sandboxed interpreter), "docker" (isolated) or
            "process" (trusted, full speed — reviewed scripts only).
        check_determinism: Run twice and fail if outputs differ.
        meta: FHIR Meta fragment stamped on every resource (security/tag/profile/source).
        timeout: Seconds per execution.
        checks: Skill checks to run once validation passes (a skill's `checks:`, e.g.
            ["notes"]). Their problems fail the run at stage "skill checks".
    """
    started = time.monotonic()
    set_fhir_version(fhir_version)
    code = fix_common_imports(code)
    base: dict[str, Any] = {
        "n": n,
        "seed": seed,
        "fhir_version": fhir_version,
        "code_sha256": hashlib.sha256(code.encode()).hexdigest(),
    }

    def done(**kw: Any) -> RunReport:
        return RunReport(**base, **kw, seconds=round(time.monotonic() - started, 2))

    problems = check_script(code)
    if problems:
        return done(ok=False, stage="checks", problems=problems)

    kwargs = {"seed": seed} | ({"n": n} if n is not None else {})
    ex = get_executor(executor)
    try:
        result = ex.execute(code, kwargs, timeout=timeout)
    except Exception as exc:  # noqa: BLE001 — surfaced to the author verbatim
        return done(ok=False, stage="execute", problems=[f"{type(exc).__name__}: {exc}"])
    first = result.resources
    base["anchor"] = result.anchor

    for i, r in enumerate(first):
        if (bad := _not_json(r)) is not None:
            return done(
                ok=False,
                stage="execute",
                problems=[
                    f"resource {i} ({r.get('resourceType', '?') if isinstance(r, dict) else '?'}): "
                    f"{bad}, which FHIR JSON can't hold. Use strings for dates and times "
                    "(date.isoformat()), and only str, int, float, bool, list and dict values."
                ],
            )

    deterministic = None
    if check_determinism:
        try:
            second = ex.execute(code, kwargs, timeout=timeout).resources
        except Exception as exc:  # noqa: BLE001
            return done(ok=False, stage="execute", problems=[f"second run: {exc}"])
        deterministic = _digest(first) == _digest(second)
        if not deterministic:
            return done(
                ok=False,
                stage="determinism",
                deterministic=False,
                resources=first,
                problems=[
                    f"Two runs with seed={seed} produced different output "
                    f"({_first_difference(first, second)}). Seed every source of randomness: "
                    "rng = random.Random(seed), fake.seed_instance(seed), ids from rng, "
                    "dates from a fixed ANCHOR (not Faker's relative dates or now())."
                ],
            )

    resources, repair = repair_references(first)
    if meta:
        apply_meta(resources, meta)
    report = validate(resources)
    problems = report["errors"]
    stage = "done" if report["ok"] else "validate"
    context = CheckContext(anchor=result.anchor)
    if report["ok"] and checks and (problems := run_checks(checks, resources, context)):
        stage = "skill checks"
    return done(
        ok=not problems and report["ok"],
        stage=stage,
        problems=problems,
        resources=resources,
        validation=report,
        deterministic=deterministic,
        references_repaired=repair["repaired"],
        repair_details=repair["details"][:10],
    )


PROBE_N = 200


def _patients(report: RunReport) -> int:
    return int(report.validation.get("resource_counts", {}).get("Patient", 0))


def probe_at_scale(
    code: str, report: RunReport, *, n: int | None, seed: int, probe_n: int = PROBE_N, **run: Any
) -> tuple[str, list[str]]:
    """Run a generator that passed at *n* again at *probe_n* patients and seed + 1.

    Code in a branch only some patients reach, such as a made-up code or an empty list,
    passes a small run and fails a big one, and a branch can hide behind one seed.
    Returns where it failed and the problems, or ("", []) when it holds or wasn't needed.
    """
    if not probe_n or (n is not None and n >= probe_n):
        return "", []
    big = run_generator(code, n=probe_n, seed=seed + 1, check_determinism=False, **run)
    problems = list(big.problems)
    if big.ok and n is not None and _patients(report) == n and _patients(big) != probe_n:
        # n counted patients at the requested size, so it must at probe size too
        problems.append(
            f"n={probe_n} produced {_patients(big)} Patient resources; generate "
            "exactly n (don't cap the count with a fixed list or range)"
        )
    if not problems:
        return "", []
    return f"stage '{big.stage}' when run with n={probe_n}, seed={seed + 1}", problems


def write_run(
    report: RunReport, code: str, out_dir: Path, *, bundles: bool = False, prompt: str | None = None
) -> Path:
    """Persist a run: generator.py, resources.ndjson, run.json (+ per-patient bundles)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "generator.py").write_text(code)
    prompt_path = out_dir / "prompt.txt"
    if prompt is not None:
        prompt_path.write_text(prompt, encoding="utf-8")
    elif (out_dir / "run.json").is_file() and prompt_path.is_file():
        # A reused output directory must not misattribute the new data.
        prompt_path.unlink()
    write_ndjson(report.resources, out_dir / "resources.ndjson")
    if bundles:
        write_patient_bundles(report.resources, out_dir / "bundles")
    (out_dir / "run.json").write_text(json.dumps(report.summary(), indent=2))
    return out_dir
