"""Summarize eval/results/*.jsonl into markdown tables.

    python eval/summarize.py
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

RESULTS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "results"
ORDER = ["generate", "host"]


def main() -> None:
    latest: dict[tuple[str, str], dict] = {}  # results files append; the last run of a case wins
    for f in sorted(RESULTS.glob("*.jsonl")):
        if "_smoke" in f.stem:
            continue
        for line in f.read_text().splitlines():
            r = json.loads(line)
            latest[(r["arm"], r["case"])] = r
    rows: dict[str, list[dict]] = defaultdict(list)
    for (arm, _), r in latest.items():
        rows[arm].append(r)

    arms = [a for a in ORDER if a in rows] + [a for a in rows if a not in ORDER]
    print("| arm | n | ok | deterministic | adherence | realism | fidelity | notes | scales |"
          " first-try ok | avg attempts | avg sec | total $ |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for a in arms:
        rs = rows[a]
        ok = [r for r in rs if r.get("ok")]

        def m(key: str, pool: list[dict], default: float = 0.0) -> float:
            return mean([r.get(key, default) for r in pool]) if pool else 0.0

        first = sum(1 for r in rs if r.get("ok") and r.get("attempts", 1) <= 1)

        def fid(pool: list[dict], key: str = "fidelity") -> str:
            scored = [r[key] for r in pool if key in r]
            return f"{mean(scored):.3f} ({len(scored)})" if scored else "–"

        print(
            f"| {a} | {len(rs)} | {len(ok)}/{len(rs)} "
            f"| {sum(1 for r in rs if r.get('deterministic'))}/{len(rs)} "
            f"| {m('adherence', rs):.3f} | {m('realism', rs):.3f} "
            f"| {fid(rs)} | {fid(rs, 'notes')} "
            f"| {sum(1 for r in rs if r.get('scale_ok'))}/{len(rs)} "
            f"| {first}/{len(rs)} | {m('attempts', rs):.1f} | {m('seconds', rs):.0f} "
            f"| {sum(r.get('cost_usd', 0) for r in rs):.2f} |"
        )

    cases = sorted({r["case"] for rs in rows.values() for r in rs})
    print("\nPer case: adherence / realism (✗ = no valid data)\n")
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
                scale = "" if r.get("scale_ok", True) else " ⚠scale"
                cells.append(f"{r['adherence']:.2f} / {r.get('realism', 0):.2f}{scale}")
        print(f"| {c} | " + " | ".join(cells) + " |")

    print("\nFailures and realism misses\n")
    for a in arms:
        for r in rows[a]:
            if not r.get("ok"):
                print(f"- {a} / {r['case']}: {r.get('error', '')[:160]}")
            for check, detail in (r.get("realism_failed") or {}).items():
                print(f"- {a} / {r['case']} realism {check}: {detail}")
            if r.get("ok") and not r.get("scale_ok", True):
                print(f"- {a} / {r['case']} at n={r.get('scale_n', 500)}: {r.get('scale_problem', '')[:160]}")

    print("\nFidelity (n=1,000 rerun vs eval/reference.yaml)\n")
    for a in arms:
        for r in rows[a]:
            for check, detail in (r.get("fidelity_detail") or {}).items():
                mark = "✗" if check in r.get("fidelity_failed", []) else "✓"
                print(f"- {a} / {r['case']} {mark} {check}: {detail}")

    print("\nNotes (consistency with the coded data, on the case's own run)\n")
    for a in arms:
        for r in rows[a]:
            for check, detail in (r.get("notes_detail") or {}).items():
                mark = "✗" if check in r.get("notes_failed", []) else "✓"
                print(f"- {a} / {r['case']} {mark} {check}: {detail}")


if __name__ == "__main__":
    main()
