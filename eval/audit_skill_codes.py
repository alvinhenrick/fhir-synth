"""Check every LOINC and SNOMED CT code written in the built-in skills against a terminology
server: does it exist, is it active, and what does it mean?

A wrong code in a skill turns into a wrong code in every generator that reads it, and the
runner's offline checks only prove a code is well formed (check digit), not that it means
what the skill says. Run this after editing a skill:

    python eval/audit_skill_codes.py            # codes that don't exist or are inactive
    python eval/audit_skill_codes.py --all      # every code with its display, to read

Uses tx.fhir.org (HL7's public FHIR terminology server), read-only. Only codes are sent.
"""

from __future__ import annotations

import argparse
import json
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fhir_synth.validation.terminology import check_snomed

SKILLS = Path(__file__).resolve().parents[1] / "src/fhir_synth/skills/builtin"
SERVER = "https://tx.fhir.org/r4"
SYSTEMS = {"loinc": "http://loinc.org", "snomed": "http://snomed.info/sct"}
# Lines whose numbers aren't LOINC or SNOMED CT: CDC race and ethnicity codes share the LOINC
# shape, and the NPI helper has a random range.
SKIP = re.compile(r"Race|Hispanic|Alaska Native|randint|RxNorm|rxnorm|CVX|NPI", re.I)


def lookup(system: str, code: str) -> tuple[str | None, str]:
    q = urllib.parse.urlencode({"system": SYSTEMS[system], "code": code})
    req = urllib.request.Request(
        f"{SERVER}/CodeSystem/$lookup?{q}",
        headers={"Accept": "application/fhir+json", "User-Agent": "fhir-synth-skill-audit"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            params = json.load(r).get("parameter", [])
    except Exception:
        return None, "not found"
    display = next((p.get("valueString") for p in params if p["name"] == "display"), None)
    inactive = any(
        p["name"] == "property"
        and any(
            pp.get("valueCode") == "inactive" or pp.get("code") == "inactive" for pp in p["part"]
        )
        and any(pp.get("valueBoolean") for pp in p["part"])
        for p in params
        if p.get("part")
    )
    return display, "inactive" if inactive else "ok"


def codes_in_skills() -> dict[tuple[str, str], tuple[str, str]]:
    found: dict[tuple[str, str], tuple[str, str]] = {}
    for path in sorted(SKILLS.rglob("*.md")):
        where = str(path.relative_to(SKILLS))
        for line in path.read_text().splitlines():
            if SKIP.search(line):
                continue
            for m in re.finditer(r"(?<![\w.-])(\d{1,7}-\d)(?![\w-])", line):
                found.setdefault(("loinc", m.group(1)), (where, line.strip()))
            for m in re.finditer(r"(?<![\w.-])(\d{6,18})(?![\w-])", line):
                if check_snomed(m.group(1)) is None:
                    found.setdefault(("snomed", m.group(1)), (where, line.strip()))
    return found


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--all", action="store_true", help="print every code with its display")
    args = ap.parse_args()
    found = codes_in_skills()
    keys = sorted(found)
    with ThreadPoolExecutor(8) as ex:
        results = dict(zip(keys, ex.map(lambda k: lookup(*k), keys), strict=True))
    bad = 0
    for key in keys:
        display, status = results[key]
        where, line = found[key]
        if status != "ok" or args.all:
            print(f"{status:9} {key[0]:6} {key[1]:18} {display or '-'}  <- {where}: {line[:90]}")
        bad += status != "ok"
    print(f"{len(keys)} codes, {bad} not found or inactive")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
