"""Does a kept generator that passes at seed 0 still pass at other seeds?

    python eval/multiseed.py [--seeds 1 42 999]

The eval runs every generator at seed 0 only. A branch some patients reach only under another
seed, such as a made-up code or a missed count, can hide there. This reruns every kept
headless generator (results/generate/<case>/gen-*.py) at each seed, scores it the way the eval
does (runner gates, adherence and per-patient rules, realism, fidelity, notes), and prints the
generators that pass at seed 0 and fail at another seed. No model is called. The full findings
go to results/multiseed.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))

from notes import notes  # noqa: E402
from score import run_passed, score  # noqa: E402

from fhir_synth.runner import run_generator  # noqa: E402


def evaluate(code: str, case: dict[str, Any], seed: int) -> tuple[bool, str]:
    """Run *code* at *seed* and score it like one eval run; return (passed, why not)."""
    r = run_generator(code, n=case["n"], seed=seed)
    if not r.ok:
        return False, f"{r.stage}: " + "; ".join(r.problems)[:240]
    row: dict[str, Any] = {"ok": True, **score(r, case)}
    if case.get("notes"):
        row.update(notes(r.resources))
    if run_passed(row):
        return True, ""
    why = {
        k: row[k]
        for k in (
            "adherence",
            "patient_failures",
            "realism_failed",
            "fidelity_failed",
            "notes_failed",
        )
        if row.get(k) not in (None, 1.0, [], {})
    }
    return False, json.dumps(why)[:240]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 42, 999])
    args = ap.parse_args()
    cases = {c["id"]: c for c in yaml.safe_load((HERE / "cases.yaml").read_text())["cases"]}
    findings: list[dict[str, Any]] = []
    passed0 = 0
    for path in sorted((HERE / "results" / "generate").glob("*/gen-*.py")):
        case = cases.get(path.parent.name)
        if case is None:
            continue
        code = path.read_text()
        ok0, why0 = evaluate(code, case, 0)
        if not ok0:
            continue  # already failing at the eval's seed: not what this measures
        passed0 += 1
        for seed in args.seeds:
            ok, why = evaluate(code, case, seed)
            if not ok:
                findings.append(
                    {"generator": f"{case['id']}/{path.name}", "seed": seed, "why": why}
                )
                print(f"{case['id']}/{path.name} seed {seed}: {why}", flush=True)
    broken = {f["generator"] for f in findings}
    print(
        f"\n{passed0} generators pass at seed 0; {len(broken)} fail at another seed "
        f"({', '.join(map(str, args.seeds))})"
    )
    out = HERE / "results" / "multiseed.json"
    out.write_text(
        json.dumps({"seeds": args.seeds, "passed_seed0": passed0, "findings": findings}, indent=1)
    )


if __name__ == "__main__":
    main()
