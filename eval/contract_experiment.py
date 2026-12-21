"""Can a model write a request's checks as well as we did by hand?

    python eval/contract_experiment.py --model deepseek/deepseek-chat

For each case in cases.yaml, a model that never sees a generator reads only the request and
writes its checks: per-patient rules and realism checks, using the check types realism.py
already has. Each check must quote the words of the request it comes from; a check whose
quote isn't in the request is dropped, so the contract can't invent requirements.

Then every kept headless generator (results/generate/<case>/gen-*.py) is run once and scored
twice: with the hand-written checks and with the model's. The question is how often the two
verdicts agree, and where they don't, which side was wrong. Results go to
results/contract-experiment-v2.json.

Version 2 (version 1 agreed on 35 of 85 runs, every disagreement a model check failing good
data): codes must come from the built-in skills' own code tables, which the model is given; a
check naming any other code is dropped, like one with a missing quote. And the prompt says
plainly that a per-patient rule holds for every patient, so "about 30% have X" is a cohort
check.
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

from audit_skill_codes import codes_in_skills  # noqa: E402
from notes import notes  # noqa: E402
from score import run_passed, score  # noqa: E402

from fhir_synth.generate import _complete  # noqa: E402
from fhir_synth.runner import run_generator  # noqa: E402

SYSTEM = """You write the acceptance checks for a synthetic FHIR data request. You never see
the code that generates the data. Write only checks the request states or directly implies;
don't add requirements it doesn't make. Every check carries "quote": the exact words of the
request it comes from.

Codes are lists of bare codes, never with the system name ("44054006", not "SNOMED CT 44054006").
Use only codes from the code list at the end; a check with any other code is thrown away. A
trailing * matches a prefix (ICD-10-CM "E11*") and must be a prefix of a listed code. When no
listed code fits, leave codes out: a rule on the resource type alone is better than a guess.

per_patient rules hold for EVERY patient. Use them only for what every patient has: "each",
"every", "all", or what defines the cohort ("patients with asthma": each has asthma). When the
request says only some patients have something ("about 30%", "2 of them", "every hypertensive
patient has", "some", "a representative sample"), write a realism check (proportion,
count_with_condition, each_has with a condition), never a per_patient rule.

Return one JSON object:
{"per_patient": [...], "realism": [...]}

per_patient: what EVERY patient must have. Each rule:
  {"type": "<FHIR resource type>", "codes": [...optional], "min": 1 or "count": exact,
   "distinct_dates": true (optional), "within_days": N (optional, of the data's latest date),
   "quote": "..."}
  Codes are matched against code (vaccineCode for Immunization, type for DocumentReference).
  Leave codes out for resource types with no code field, such as Encounter, Coverage, Claim.

realism: cohort-level checks, from this list only:
  {"check": "ages", "min": years, "max": years}
  {"check": "all_gender", "gender": "female" | "male"}
  {"check": "proportion", "condition": [codes], "low": 0-1, "high": 0-1}
  {"check": "count_with_condition", "condition": [codes], "low": n, "high": n}
  {"check": "deceased", "low": n, "high": n}
  {"check": "each_has", "type": "<type>", "condition": [codes, optional], "codes": [optional]}
  {"check": "trajectory", "codes": [LOINC], "min_count": n, "years": y,
   "direction": "up" | "down" (optional)}
  {"check": "started_after", "condition": [codes], "type": "<type>", "text": "drug name",
   "days": n}
  {"check": "missing_rate", "field": "<Patient field>", "low": 0-1, "high": 0-1}
  {"check": "duplicates", "min": n}
  Give proportion and count ranges a tolerance suited to the cohort size, not one exact value.
"""


def extract_json(text: str) -> dict[str, Any] | None:
    """The first JSON object in *text* (fenced or bare), or None."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        obj = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def code_list() -> tuple[str, set[str]]:
    """The skills' codes, one per line with the line it came from, and the bare codes."""
    found = codes_in_skills()
    lines = [
        f"{system} {code}: {line[:100]}" for (system, code), (_, line) in sorted(found.items())
    ]
    return "\n".join(lines), {code for _, code in found}


CODES, ALLOWED = code_list()


def unknown_codes(check: dict[str, Any]) -> list[str]:
    """Codes in *check* that aren't in the skills' tables (a prefix* must start one)."""
    bad = []
    for key in ("codes", "condition"):
        for c in check.get(key) or []:
            c = str(c)
            ok = any(a.startswith(c[:-1]) for a in ALLOWED) if c.endswith("*") else c in ALLOWED
            if not ok:
                bad.append(c)
    return bad


def write_contract(model: str, case: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Ask *model* for the case's checks; drop any whose quote isn't in the request or that
    names a code the skills don't list."""
    reply = _complete(
        model,
        f"{SYSTEM}\nCode list:\n{CODES}",
        f"Request ({case['n']} patients): {case['prompt']}",
    )
    raw = extract_json(reply) or {}
    prompt = case["prompt"].lower()
    kept: dict[str, Any] = {"per_patient": [], "realism": []}
    dropped = []
    for key in kept:
        for check in raw.get(key, []) or []:
            if not isinstance(check, dict):
                continue
            quote = str(check.pop("quote", "")).lower().strip(" .\"'")
            if not (quote and quote in prompt):
                dropped.append(f"{key}: {json.dumps(check)} (quote {quote!r})")
            elif bad := unknown_codes(check):
                dropped.append(f"{key}: {json.dumps(check)} (codes not in the skills: {bad})")
            else:
                kept[key].append(check)
    return kept, dropped


def verdict(report: Any, case: dict[str, Any]) -> tuple[bool, str]:
    try:
        # Determinism is the same for both sets of checks, so it isn't rerun here.
        row: dict[str, Any] = {"ok": report.ok, **score(report, case), "deterministic": True}
    except (TypeError, ValueError, KeyError) as exc:  # a malformed check in the contract
        return False, f"malformed contract: {exc!r}"[:300]
    if case.get("notes"):
        row.update(notes(report.resources))
    if run_passed(row):
        return True, ""
    why = {
        k: row[k]
        for k in ("patient_failures", "realism_failed", "adherence")
        if row.get(k) not in (None, 1.0, [], {})
    }
    return False, json.dumps(why)[:300]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="deepseek/deepseek-chat")
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()
    try:
        from dotenv import load_dotenv

        load_dotenv(HERE.parent / ".env")
    except ImportError:
        pass
    cases = yaml.safe_load((HERE / "cases.yaml").read_text())["cases"]
    out: list[dict[str, Any]] = []
    agree = total = 0
    for case in cases:
        if args.only and case["id"] not in args.only:
            continue
        cache = HERE / "results" / "contracts-v2" / f"{case['id']}.json"
        if cache.exists():
            contract, dropped = json.loads(cache.read_text())
        else:
            contract, dropped = write_contract(args.model, case)
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps([contract, dropped], indent=1))
        model_case = dict(case, **contract)
        gens = []
        for path in sorted((HERE / "results" / "generate" / case["id"]).glob("gen-*.py")):
            report = run_generator(path.read_text(), n=case["n"], check_determinism=False)
            if not report.ok:
                continue  # the runner rejects it either way: nothing to compare
            hand, hand_why = verdict(report, case)
            mine, mine_why = verdict(report, model_case)
            total += 1
            agree += hand == mine
            gens.append({"gen": path.name, "hand": hand, "model": mine,
                         "hand_why": hand_why, "model_why": mine_why})  # fmt: skip
            if hand != mine:
                print(f"{case['id']}/{path.name}: hand {hand} model {mine} | "
                      f"{hand_why or mine_why}", flush=True)  # fmt: skip
        out.append({"case": case["id"], "contract": contract, "dropped": dropped, "gens": gens})
        print(f"{case['id']}: {len(contract['per_patient'])} per-patient, "
              f"{len(contract['realism'])} realism, {len(dropped)} dropped", flush=True)  # fmt: skip
    print(f"\nagreement {agree}/{total}")
    (HERE / "results" / "contract-experiment-v2.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
