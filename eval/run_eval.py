"""Regression eval: does each authoring path produce valid, on-request, reproducible data?

    # headless: fhir-synth's own LLM loop (needs the llm extra + a key)
    python eval/run_eval.py --arm generate --model deepseek/deepseek-chat

    # host agent: score gen.py files an agent (Claude Code, Codex, ...) wrote to
    # eval/results/host/<case-id>/gen.py — see eval/README.md for the agent brief
    python eval/run_eval.py --arm host --model claude-code-sonnet

    python eval/summarize.py

Every case is run at the case's n with seed=0 and the determinism check on.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from score import score  # noqa: E402

from fhir_synth.runner import RunReport, run_generator  # noqa: E402

_cost = {"usd": 0.0, "calls": 0}


def _track_cost() -> None:
    import litellm

    def cb(kwargs: dict[str, Any], resp: Any, start: Any, end: Any) -> None:
        _cost["usd"] += float(kwargs.get("response_cost") or 0.0)
        _cost["calls"] += 1

    litellm.success_callback = [cb]
    litellm.suppress_debug_info = True


SCALE_N = 500


def rerun_at_scale(code: str) -> dict[str, Any]:
    """The generator is the product: the same code must stay valid at a much larger n."""
    r = run_generator(code, n=SCALE_N, check_determinism=False)
    patients = r.validation.get("resource_counts", {}).get("Patient", 0)
    return {
        "scale_ok": r.ok and patients >= SCALE_N,
        "scale_seconds": r.seconds,
        "scale_problem": "" if r.ok else "; ".join(r.problems)[:200],
    }


def run_generate(case: dict[str, Any], model: str) -> tuple[RunReport, int]:
    from fhir_synth.generate import generate

    result = generate(case["prompt"], model=model, n=case["n"])
    out = HERE / "results" / "generate" / case["id"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "gen.py").write_text(result.code)
    return result.report, result.attempts


def run_host(case: dict[str, Any]) -> tuple[RunReport, int]:
    gen = HERE / "results" / "host" / case["id"] / "gen.py"
    if not gen.exists():
        raise RuntimeError(f"agent produced no {gen}")
    return run_generator(gen.read_text(), n=case["n"]), 0


def _code_for(arm: str, case: dict[str, Any]) -> str:
    return (HERE / "results" / arm / case["id"] / "gen.py").read_text()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["generate", "host"])
    ap.add_argument("--model", required=True)
    ap.add_argument("--only", nargs="*", default=None, help="case ids to run")
    ap.add_argument("--no-scale", action="store_true", help=f"skip the n={SCALE_N} rerun")
    args = ap.parse_args()

    cases = yaml.safe_load((HERE / "cases.yaml").read_text())["cases"]
    if args.only:
        cases = [c for c in cases if c["id"] in args.only]
    (HERE / "results").mkdir(exist_ok=True)
    out = HERE / "results" / f"{args.arm}.jsonl"
    if args.arm == "generate":
        from dotenv import load_dotenv

        load_dotenv(HERE.parent / ".env")
        _track_cost()

    for case in cases:
        _cost.update(usd=0.0, calls=0)
        t0 = time.time()
        row: dict[str, Any] = {"arm": args.arm, "model": args.model, "case": case["id"]}
        try:
            report, attempts = (
                run_generate(case, args.model) if args.arm == "generate" else run_host(case)
            )
            row.update(ok=report.ok, stage=report.stage, attempts=attempts, **score(report, case))
            if not report.ok:
                row["error"] = "; ".join(report.problems)[:300]
            if report.ok and not args.no_scale:
                row.update(rerun_at_scale(_code_for(args.arm, case)))
        except Exception as exc:  # noqa: BLE001
            row.update(ok=False, error=f"{type(exc).__name__}: {str(exc)[:300]}")
            traceback.print_exc()
        row.update(
            seconds=round(time.time() - t0, 1),
            cost_usd=round(_cost["usd"], 4),
            llm_calls=_cost["calls"],
        )
        with out.open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
