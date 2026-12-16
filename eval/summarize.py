"""Summarize eval/results/*.jsonl into markdown tables.

    python eval/summarize.py

Each case is summarized from its latest batch: all the runs one `run_eval.py` invocation
made (3 for the headless arm). "runs passed" counts runs where every gate passed; "every
run" counts cases that passed all of theirs, which is what a user running it once can rely
on. Rows written before batches existed count as a batch of one.
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

from score import run_passed

RESULTS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent / "results"
ORDER = ["generate", "host"]


def gates_failed(r: dict) -> list[str]:
    if not r.get("ok"):
        return ["valid"]
    out = [] if r.get("deterministic") else ["deterministic"]
    out += [k for k in ("adherence", "realism") if r.get(k, 0.0) < 1.0]
    out += ["scales"] if r.get("scale_ok") is False else []
    return out + [k for k in ("fidelity", "notes", "story") if r.get(k, 1.0) < 1.0]


def main() -> None:
    # results files append; each case's latest batch wins
    batches: dict[tuple[str, str], tuple[str, list[dict]]] = {}
    for f in sorted(RESULTS.glob("*.jsonl")):
        if "_smoke" in f.stem:
            continue
        for i, line in enumerate(f.read_text().splitlines()):
            r = json.loads(line)
            key, batch = (r["arm"], r["case"]), r.get("batch") or f"{f.stem}:{i}"
            if key not in batches or batches[key][0] != batch:
                batches[key] = (batch, [])
            batches[key][1].append(r)
    rows: dict[str, list[dict]] = defaultdict(list)  # every run of every case
    runs_of: dict[tuple[str, str], list[dict]] = {}
    for key, (_, rs) in batches.items():
        rows[key[0]].extend(rs)
        runs_of[key] = rs

    arms = [a for a in ORDER if a in rows] + [a for a in rows if a not in ORDER]
    print(
        "| arm | cases | runs passed | every run | ok | deterministic | adherence | realism |"
        " fidelity | notes | scales | first-try ok | avg attempts | avg sec | total $ |"
    )
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for a in arms:
        rs = rows[a]
        groups = [g for (arm, _), g in runs_of.items() if arm == a]
        passed = sum(run_passed(r) for r in rs)
        every = sum(all(run_passed(r) for r in g) for g in groups)
        ok = [r for r in rs if r.get("ok")]

        def m(key: str, pool: list[dict], default: float = 0.0) -> float:
            return mean([r.get(key, default) for r in pool]) if pool else 0.0

        first = sum(1 for r in rs if r.get("ok") and r.get("attempts", 1) <= 1)

        def fid(pool: list[dict], key: str = "fidelity") -> str:
            scored = [r[key] for r in pool if key in r]
            return f"{mean(scored):.3f} ({len(scored)})" if scored else "–"

        print(
            f"| {a} | {len(groups)} | {passed}/{len(rs)} ({passed / len(rs):.0%}) "
            f"| {every}/{len(groups)} | {len(ok)}/{len(rs)} "
            f"| {sum(1 for r in rs if r.get('deterministic'))}/{len(rs)} "
            f"| {m('adherence', rs):.3f} | {m('realism', rs):.3f} "
            f"| {fid(rs)} | {fid(rs, 'notes')} "
            f"| {sum(1 for r in rs if r.get('scale_ok'))}/{len(rs)} "
            f"| {first}/{len(rs)} | {m('attempts', rs):.1f} | {m('seconds', rs):.0f} "
            f"| {sum(r.get('cost_usd', 0) for r in rs):.2f} |"
        )

    cases = sorted({r["case"] for rs in rows.values() for r in rs})
    print("\nPer case: runs passed · mean adherence / realism over valid runs\n")
    print("| case | " + " | ".join(arms) + " |")
    print("|---|" + "---|" * len(arms))
    for c in cases:
        cells = []
        for a in arms:
            g = runs_of.get((a, c))
            if not g:
                cells.append("–")
                continue
            valid = [r for r in g if r.get("ok")]
            score = (
                f"{mean(r['adherence'] for r in valid):.2f} / "
                f"{mean(r.get('realism', 0) for r in valid):.2f}"
                if valid
                else "no valid data"
            )
            cells.append(f"{sum(run_passed(r) for r in g)}/{len(g)} · {score}")
        print(f"| {c} | " + " | ".join(cells) + " |")

    print("\nFailed runs\n")
    for a in arms:
        for r in rows[a]:
            failed = gates_failed(r)
            if not failed:
                continue
            tag = f"{a} / {r['case']} run {r.get('run', 1)} ({', '.join(failed)})"
            if not r.get("ok"):
                print(f"- {tag}: {r.get('error', '')[:160]}")
            for check, detail in (r.get("realism_failed") or {}).items():
                print(f"- {tag} realism {check}: {detail}")
            if r.get("ok") and not r.get("scale_ok", True):
                print(f"- {tag} at n={r.get('scale_n', 500)}: {r.get('scale_problem', '')[:160]}")
            if "notes" in failed:
                for check in r.get("notes_failed", []):
                    print(f"- {tag} notes {check}: {r['notes_detail'].get(check, '')[:160]}")
            if "fidelity" in failed:
                print(f"- {tag} fidelity: {', '.join(r.get('fidelity_failed', []))}")
            if "story" in failed:
                for problem in r.get("story_problems", []):
                    print(f"- {tag} story: {problem[:160]}")
            if "adherence" in failed and r.get("missing_types"):
                print(f"- {tag} missing types: {', '.join(r['missing_types'])}")

    latest = {key: g[-1] for key, g in runs_of.items()}  # detail sections: each case's last run

    print("\nFidelity (n=1,000 rerun vs eval/reference.yaml), last run of each case\n")
    for a in arms:
        for r in (r for (arm, _), r in latest.items() if arm == a):
            for check, detail in (r.get("fidelity_detail") or {}).items():
                mark = "✗" if check in r.get("fidelity_failed", []) else "✓"
                print(f"- {a} / {r['case']} {mark} {check}: {detail}")

    print("\nNotes (consistency with the coded data), last run of each case\n")
    for a in arms:
        for r in (r for (arm, _), r in latest.items() if arm == a):
            for check, detail in (r.get("notes_detail") or {}).items():
                mark = "✗" if check in r.get("notes_failed", []) else "✓"
                print(f"- {a} / {r['case']} {mark} {check}: {detail}")


if __name__ == "__main__":
    main()
