"""Summarize eval/results/*.jsonl into markdown tables.

    python eval/summarize.py
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean
import sys



RESULTS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "results"
ORDER = ["generate", "host"]


def main() -> None:
    rows: dict[str, list[dict]] = defaultdict(list)
    for f in sorted(RESULTS.glob("*.jsonl")):
        if "_smoke" in f.stem:
            continue
        for line in f.read_text().splitlines():
            r = json.loads(line)
            rows[r["arm"]].append(r)

    arms = [a for a in ORDER if a in rows] + [a for a in rows if a not in ORDER]
    print("| arm | n | ok | quality | deterministic | adherence (fail=0) | right patient count |"
          " codes hit | types hit | avg attempts | avg sec | total $ |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for a in arms:
        rs = rows[a]
        ok = [r for r in rs if r.get("ok")]

        def m(key: str, pool: list[dict], default: float = 0.0) -> float:
            return mean([r.get(key, default) for r in pool]) if pool else 0.0

        print(
            f"| {a} | {len(rs)} | {len(ok)}/{len(rs)} | {m('quality', rs):.3f} "
            f"| {sum(1 for r in rs if r.get('deterministic'))}/{len(rs)} "
            f"| {m('adherence', rs):.3f} | {m('count_ok', rs):.0%} | {m('code_hit', rs):.0%} "
            f"| {m('type_hit', rs):.0%} | {m('attempts', rs):.1f} | {m('seconds', rs):.0f} "
            f"| {sum(r.get('cost_usd', 0) for r in rs):.2f} |"
        )

    cases = sorted({r["case"] for rs in rows.values() for r in rs})
    print("\nPer-case adherence (✗ = failed to produce data)\n")
    print("| case | " + " | ".join(arms) + " |")
    print("|---|" + "---|" * len(arms))
    for c in cases:
        cells = []
        for a in arms:
            r = next((x for x in rows[a] if x["case"] == c), None)
            if r is None:
                cells.append("–")
            elif not r.get("ok"):
                cells.append("✗")
            else:
                cells.append(f"{r['adherence']:.2f} ({r['patients']}/{r['patients_expected']}p)")
        print(f"| {c} | " + " | ".join(cells) + " |")

    print("\nFailures\n")
    for a in arms:
        for r in rows[a]:
            if not r.get("ok"):
                print(f"- {a} / {r['case']}: {r.get('error', '')[:160]}")


if __name__ == "__main__":
    main()
