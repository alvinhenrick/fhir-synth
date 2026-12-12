"""Phase 0 of design/plausibility-gate.md: how often would the plausibility checks fire?

    python eval/plausibility_baseline.py [--n 200]

Reruns every kept generator (results/generate/<case>/gen-*.py, results/host/<case>/gen.py) at
n patients, runs the plausibility checks over the output, and prints violations per check. The
full findings go to results/plausibility-baseline.json.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from fhir_synth.runner import run_generator
from fhir_synth.validation.plausibility import check_resources

HERE = Path(__file__).parent
RESULTS = HERE / "results"
BLOCKING = ("PL-VALUE", "PL-BP", "PL-SEX", "PL-PREG-AGE", "PL-MAX-AGE", "PL-ENC-BEFORE")


def generators() -> list[tuple[str, str, Path]]:
    out = [("headless", p.parent.name, p) for p in sorted(RESULTS.glob("generate/*/gen-*.py"))]
    out += [("host", p.parent.name, p) for p in sorted(RESULTS.glob("host/*/gen.py"))]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    args = ap.parse_args()

    rows: list[dict[str, Any]] = []
    for arm, case, path in generators():
        r = run_generator(path.read_text(), n=args.n, check_determinism=False)
        if not r.resources:
            rows.append(
                {"arm": arm, "case": case, "gen": path.name, "ran": False, "stage": r.stage}
            )
            print(f"{arm:8} {case:22} {path.name:9} did not run ({r.stage})")
            continue
        rep = check_resources(r.resources)
        examples: dict[str, list[str]] = defaultdict(list)
        for e in rep.errors:
            for p in e["problems"]:
                check = p[1 : p.index("]")]
                if len(examples[check]) < 3:
                    examples[check].append(f"{e['resourceType']}/{e['id']}: {p}")
        for w in rep.warnings:
            check = w[w.index("[") + 1 : w.index("]")]
            if len(examples[check]) < 3:
                examples[check].append(w)
        rows.append(
            {
                "arm": arm,
                "case": case,
                "gen": path.name,
                "ran": True,
                "resources": len(r.resources),
                "by_check": dict(rep.by_check),
                "examples": dict(examples),
            }
        )
        print(f"{arm:8} {case:22} {path.name:9} {dict(rep.by_check) or '-'}")

    out = RESULTS / "plausibility-baseline.json"
    out.write_text(json.dumps({"n": args.n, "rows": rows}, indent=1))

    ran = [r for r in rows if r["ran"]]
    print(f"\n{len(ran)} of {len(rows)} generators ran at n={args.n}\n")
    print("| check | blocking | generators with any | findings |")
    print("|---|---|---|---|")
    totals: Counter[str] = Counter()
    hit: Counter[str] = Counter()
    for r in ran:
        for check, count in r["by_check"].items():
            totals[check] += count
            hit[check] += 1
    for check in sorted(totals, key=lambda c: (c not in BLOCKING, c)):
        print(
            f"| {check} | {'yes' if check in BLOCKING else 'no'} | {hit[check]} | {totals[check]} |"
        )
    blocked = sum(1 for r in ran if any(c in BLOCKING for c in r["by_check"]))
    print(f"\ngenerators with at least one blocking finding: {blocked} of {len(ran)}")
    print(f"details: {out}")


if __name__ == "__main__":
    main()
