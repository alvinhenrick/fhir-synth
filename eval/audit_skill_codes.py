"""Check every LOINC, SNOMED CT, RxNorm, ICD-10-CM, CVX and CPT code written in the built-in
skills against a terminology server: does it exist, is it active, and what does it mean?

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
SYSTEMS = {
    "loinc": "http://loinc.org",
    "snomed": "http://snomed.info/sct",
    "rxnorm": "http://www.nlm.nih.gov/research/umls/rxnorm",
    "icd10cm": "http://hl7.org/fhir/sid/icd-10-cm",
    "cvx": "http://hl7.org/fhir/sid/cvx",
    "cpt": "http://www.ama-assn.org/go/cpt",
}
# Lines whose numbers aren't LOINC or SNOMED CT: CDC race and ethnicity codes share the LOINC
# shape, the NPI helper has a random range, and drug, vaccine and procedure lists have their
# own systems (found by the patterns below).
SKIP = re.compile(
    r"Race|Hispanic|Alaska Native|randint|RxNorm|rxnorm|CVX|NPI|productOrService", re.I
)
# Where the other systems' codes are written. A skill states the system in words, so each
# pattern is tied to how the skills write it; --all shows what was found.
RXNORM = re.compile(r"RxNorm:? (\d{2,8})\b")
RX_LIST = re.compile(r"^\s*\* [A-Za-z ]+: .*\(")  # "* Statins: Atorvastatin (83367), ..."
PAREN = re.compile(r"\((\d{1,8})\)")
CVX_LIST = re.compile(r"\(([\d, ]+)\)")
CPT = re.compile(r"(?<![\d.-])(\d{5})(?= [A-Za-z])")
ICD10 = re.compile(r"(?<![\w.])([A-TV-Z]\d{2}(?:\.[0-9A-Z]{1,4})?)(?![\w.*])")
NOT_ICD = re.compile(r"HCPCS|CDT|ICD-10-PCS|C28161|R4B", re.I)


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
        for line in path.read_text().splitlines():
            for system, code in _other_codes(where, line):
                found.setdefault((system, code), (where, line.strip()))
    return found


def _other_codes(where: str, line: str) -> list[tuple[str, str]]:
    out = [("rxnorm", c) for c in RXNORM.findall(line)]
    if where.startswith("medications/") and RX_LIST.search(line):
        out += [("rxnorm", c) for c in PAREN.findall(line)]
    if "concept ID" in line:  # terminology.md: "e.g., 6809 Metformin, 29046 Lisinopril"
        out += [("rxnorm", c) for c in re.findall(r"(\d{3,8}) [A-Z]", line)]
    if where.startswith("allergies-immunizations/") and line.lstrip().startswith("* "):
        out += [("cvx", c.strip()) for g in CVX_LIST.findall(line) for c in g.split(",") if len(c.strip()) <= 3]
    if "COVID-19 mRNA, 140" in line:  # terminology.md CVX examples
        out += [("cvx", c) for c in re.findall(r"(\d{2,3}) [A-Z]", line)]
    if where.startswith(("procedures/", "claims-eob/")) or "5-digit" in line:
        out += [("cpt", c) for c in CPT.findall(line)]
    if not NOT_ICD.search(line):
        out += [("icd10cm", c) for c in ICD10.findall(line)]
    return out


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
