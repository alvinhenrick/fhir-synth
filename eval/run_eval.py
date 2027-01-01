"""Eval: does each authoring path produce valid, on-request, realistic, reproducible data?

    # headless: fhir-synth's own LLM loop (needs the llm extra + a key)
    python eval/run_eval.py --arm generate --model deepseek/deepseek-chat

    # host agent: score the generators an agent wrote to eval/results/host/<case-id>/gen-<k>.py
    # (eval/run_host.py writes them with Claude Code; eval/README.md has the brief)
    python eval/run_eval.py --arm host --model claude-code-sonnet

    # optional: an LLM judge reads one sampled patient per case (advisory, costs tokens)
    python eval/run_eval.py --arm host --model claude-code-sonnet --judge anthropic:claude-haiku-5-5

    python eval/summarize.py

Built on Pydantic Evals: each case in cases.yaml is a `Case`, the arm is the task, and the
scores are evaluators. The headless arm runs each case 3 times (`--repeat`), because the
model writes a different generator each time; summarize.py reports how many runs pass. The
host arm scores gen-1.py to gen-<repeat>.py, one agent session each (a lone gen.py counts as
run 1). Every case runs at its own n with seed=0 and the determinism check
on. Then the generator is rerun bigger: n=1,000 for cases with `fidelity` checks (scored
against eval/reference.yaml), n=500 otherwise. The generator is the product, so it has to
hold up at scale.
"""

import argparse
import json
import sys
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from fidelity import fidelity  # noqa: E402
from notes import notes  # noqa: E402
from pydantic_evals import Case, Dataset  # noqa: E402
from pydantic_evals.evaluators import (  # noqa: E402
    EvaluationReason,
    Evaluator,
    EvaluatorContext,
)
from score import run_passed, score, story  # noqa: E402

from fhir_synth.runner import RunReport, run_generator  # noqa: E402

SCALE_N = 500
FIDELITY_N = 1000
JUDGE_RUBRIC = (
    "This is one synthetic patient's FHIR record, generated for software testing. "
    "Would a practising clinician find it clinically plausible: conditions, medications, "
    "labs and dates that fit together for someone of this age and sex? Ignore missing "
    "fields and formatting. Pass if nothing is clinically implausible."
)

_cost = {"usd": 0.0, "calls": 0}


def _track_cost() -> None:
    import litellm

    def cb(kwargs: dict[str, Any], resp: Any, start: Any, end: Any) -> None:
        _cost["usd"] += float(kwargs.get("response_cost") or 0.0)
        _cost["calls"] += 1

    litellm.success_callback = [cb]
    litellm.suppress_debug_info = True


@dataclass
class CaseInput:
    id: str
    prompt: str
    n: int


# ── the task: run one arm on one case, return a flat result row ──────────


# Why each rejected attempt of the latest generate() run was rejected.
_history: list[dict[str, Any]] = []


def run_generate(case: dict[str, Any], model: str, run: int) -> tuple[RunReport, int, str]:
    from fhir_synth.generate import generate

    result = generate(case["prompt"], model=model, n=case["n"])
    _history[:] = result.history
    out = HERE / "results" / "generate" / case["id"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "gen.py").write_text(result.code)  # the latest run
    (out / f"gen-{run}.py").write_text(result.code)
    return result.report, result.attempts, result.code


def run_host(case: dict[str, Any], run: int) -> tuple[RunReport, int, str]:
    folder = HERE / "results" / "host" / case["id"]
    gen = folder / f"gen-{run}.py"
    if not gen.exists() and run == 1:
        gen = folder / "gen.py"  # one hand-briefed session, before run_host.py
    if not gen.exists():
        raise RuntimeError(f"agent produced no {gen}")
    code = gen.read_text()
    return run_generator(code, n=case["n"]), 0, code


def rerun_bigger(code: str, case: dict[str, Any]) -> dict[str, Any]:
    """Rerun the generator at scale; score fidelity on that run when the case asks for it."""
    big = FIDELITY_N if case.get("fidelity") else SCALE_N
    r = run_generator(code, n=big)
    # A fixed count in the request ("5 of them have died") has no meaning at another
    # size: a generator that keeps 5 deaths at n=500 reads the request literally. Those
    # checks are scored at the requested n only.
    fixed = {"deceased", "count_with_condition"}
    scaled = dict(
        case, n=big, realism=[c for c in case.get("realism", []) if c["check"] not in fixed]
    )
    metrics = dict(ok=r.ok, **score(r, scaled)) if r.ok else {"ok": False}
    if r.ok and case.get("notes"):
        metrics.update(notes(r.resources))
        # Variety is a share of distinct notes, which falls as notes multiply: scored at n.
        failed = [k for k in metrics["notes_failed"] if k != "variety"]
        if not failed:
            metrics["notes"] = 1.0
    passed = run_passed(metrics)
    row: dict[str, Any] = {
        "scale_ok": passed,
        "scale_n": big,
        "scale_seconds": r.seconds,
        "scale_problem": "" if passed else ("; ".join(r.problems) or str(metrics))[:500],
    }
    if case.get("fidelity"):
        if r.ok:
            row.update(fidelity(r.resources, case["fidelity"]))
        else:
            row.update(fidelity=0.0, fidelity_failed=["rerun failed"], fidelity_detail={})
    return row


def sample_patient(resources: list[dict[str, Any]], limit: int = 6000) -> str:
    """The first patient and everything that points at them, as compact JSON for the judge."""
    pat = next((r for r in resources if r.get("resourceType") == "Patient"), None)
    if pat is None:
        return "[]"
    ref = f"Patient/{pat['id']}"
    linked = [r for r in resources if ref in json.dumps(r)]
    return json.dumps([pat, *linked], separators=(",", ":"))[:limit]


def make_task(arm: str, model: str, cases: dict[str, dict[str, Any]], args: argparse.Namespace):
    out = HERE / "results" / f"{arm}.jsonl"
    batch = time.strftime("%Y%m%dT%H%M%S")  # groups this invocation's runs for summarize.py
    runs: dict[str, int] = {}

    def task(inp: CaseInput) -> dict[str, Any]:
        case = cases[inp.id]
        runs[inp.id] = run = runs.get(inp.id, 0) + 1
        _cost.update(usd=0.0, calls=0)
        t0 = time.time()
        row: dict[str, Any] = {
            "arm": arm,
            "model": model,
            "case": inp.id,
            "batch": batch,
            "run": run,
        }
        try:
            report, attempts, code = (
                run_generate(case, model, run) if arm == "generate" else run_host(case, run)
            )
            row.update(ok=report.ok, stage=report.stage, attempts=attempts, **score(report, case))
            row["attempt_history"] = list(_history) if arm == "generate" else []
            if case.get("notes"):
                row.update(notes(report.resources) if report.ok else {"notes": 0.0})
            if case.get("story"):
                row.update(story(report) if report.ok else {"story": 0.0})
            if not report.ok:
                row["error"] = "; ".join(report.problems)[:300]
            elif not args.no_scale:
                row.update(rerun_bigger(code, case))
            if report.ok and args.judge:
                row["_sample"] = sample_patient(report.resources)
        except Exception as exc:  # noqa: BLE001
            row.update(ok=False, error=f"{type(exc).__name__}: {str(exc)[:300]}")
            traceback.print_exc()
        row["passed"] = run_passed(row)
        row.update(
            seconds=round(time.time() - t0, 1),
            cost_usd=round(_cost["usd"], 4),
            llm_calls=_cost["calls"],
        )
        with out.open("a") as f:
            f.write(json.dumps({k: v for k, v in row.items() if not k.startswith("_")}) + "\n")
        return row

    return task


# ── evaluators: read the row the task produced ───────────────────────────

Row = dict[str, Any]


@dataclass
class Scores(Evaluator[CaseInput, Row, Row]):
    """Bools show up as assertions, floats as scores."""

    def evaluate(self, ctx: EvaluatorContext[CaseInput, Row, Row]) -> dict[str, bool | float]:
        r = ctx.output
        out: dict[str, bool | float] = {
            "valid": bool(r.get("ok")),
            "deterministic": bool(r.get("deterministic")),
            "adherence": float(r.get("adherence", 0.0)),
            "realism": float(r.get("realism", 0.0)),
        }
        if "scale_ok" in r:
            out["scales"] = bool(r["scale_ok"])
        if "fidelity" in r:
            out["fidelity"] = float(r["fidelity"])
        if "notes" in r:
            out["notes"] = float(r["notes"])
        return out


@dataclass
class ClinicalPlausibility(Evaluator[CaseInput, Row, Row]):
    """LLM judge on one sampled patient. Advisory: judges drift, so it never gates."""

    model: str

    async def evaluate(
        self, ctx: EvaluatorContext[CaseInput, Row, Row]
    ) -> dict[str, EvaluationReason]:
        from pydantic_evals.evaluators.llm_as_a_judge import judge_output

        sample = ctx.output.get("_sample")
        if not sample:
            return {}
        grade = await judge_output(sample, JUDGE_RUBRIC, model=self.model)
        return {"plausible": EvaluationReason(value=grade.pass_, reason=grade.reason)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["generate", "host"])
    ap.add_argument("--model", required=True)
    ap.add_argument("--only", nargs="*", default=None, help="case ids to run")
    ap.add_argument("--no-scale", action="store_true", help="skip the bigger rerun (and fidelity)")
    ap.add_argument("--judge", default=None, help="pydantic-ai model for the advisory LLM judge")
    ap.add_argument("--concurrency", type=int, default=1, help="cases run at once (host arm)")
    ap.add_argument("--repeat", type=int, default=3, help="runs per case")
    args = ap.parse_args()

    raw = yaml.safe_load((HERE / "cases.yaml").read_text())["cases"]
    if args.only:
        raw = [c for c in raw if c["id"] in args.only]
    cases = {c["id"]: c for c in raw}
    (HERE / "results").mkdir(exist_ok=True)
    if args.arm == "generate" or args.judge:
        from dotenv import load_dotenv

        load_dotenv(HERE.parent / ".env")
    if args.arm == "generate":
        _track_cost()  # one running total, so cost per case needs concurrency 1
        args.concurrency = 1

    evaluators: list[Evaluator[CaseInput, Row, Row]] = [Scores()]
    if args.judge:
        evaluators.append(ClinicalPlausibility(model=args.judge))
    dataset = Dataset[CaseInput, Row, Row](
        name="fhir-synth",
        cases=[
            Case(name=c["id"], inputs=CaseInput(c["id"], c["prompt"], c["n"]), metadata=c)
            for c in raw
        ],
        evaluators=evaluators,
    )
    report = dataset.evaluate_sync(
        make_task(args.arm, args.model, cases, args),
        name=f"{args.arm}:{args.model}",
        max_concurrency=args.concurrency,
        repeat=args.repeat,
    )
    report.print(include_durations=False, include_averages=True)
    if args.judge:
        with (HERE / "results" / f"{args.arm}-judge.jsonl").open("a") as f:
            for c in report.cases:
                verdict = c.assertions.get("plausible")
                if verdict is not None:
                    row = {
                        "arm": args.arm,
                        "judge": args.judge,
                        "case": c.name.split(" [")[0],  # repeats are named "id [k/n]"
                        "plausible": verdict.value,
                        "reason": verdict.reason,
                    }
                    f.write(json.dumps(row) + "\n")


if __name__ == "__main__":
    main()
