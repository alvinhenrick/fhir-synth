"""The population block agents copy (references/population.md) must match the eval's
reference values, run in the sandbox, and produce data that passes the fidelity checks."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))

from fidelity import fidelity, reference  # noqa: E402

from fhir_synth.runner import run_generator  # noqa: E402

POPULATION_MD = ROOT / "src/fhir_synth/skills/builtin/fhir-synth/references/population.md"


def _block() -> str:
    m = re.search(r"```python\n(.*?)```", POPULATION_MD.read_text(), flags=re.DOTALL)
    assert m, "population.md has no python block"
    return m.group(1)


@pytest.fixture(scope="module")
def block() -> dict[str, Any]:
    ns: dict[str, Any] = {}
    exec(_block(), ns)  # noqa: S102 - our own file
    return ns


def test_prevalence_matches_reference(block: dict[str, Any]) -> None:
    ref = reference()["prevalence"]
    for cond, values in block["PREVALENCE"].items():
        assert values == ref[cond]["by_age"], cond


def test_age_sex_mix_matches_reference(block: dict[str, Any]) -> None:
    pop = reference()["population"]
    for sex in ("male", "female"):
        assert [c[3] for c in block["ADULTS"] if c[0] == sex] == pop[sex]


def test_a1c_matches_reference(block: dict[str, Any]) -> None:
    assert block["A1C_UNDER_7"] == reference()["control"]["a1c_below_7"]["value"]


def test_condition_codes_count_as_the_condition(block: dict[str, Any]) -> None:
    ref = reference()["prevalence"]
    for cond, (snomed, icd, _) in block["CONDITION_CODES"].items():
        assert snomed in ref[cond]["codes"]
        assert any(icd.startswith(p.rstrip("*")) for p in ref[cond]["codes"] if p.endswith("*"))


GENERATOR = """
from datetime import date

{block}

ANCHOR = date(2026, 1, 1)


def generate_resources(n=1, seed=0):
    import random
    rng = random.Random(seed)
    out = []
    for i in range(n):
        sex, age = sample_adult(rng)
        pid = f"p{{i}}"
        born = date(ANCHOR.year - age - 1, rng.randint(1, 12), 15)
        out.append({{"resourceType": "Patient", "id": pid, "gender": sex,
                     "birthDate": born.isoformat()}})
        out.append({{"resourceType": "Encounter", "id": f"e{{i}}", "status": "finished",
                     "class": {{"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                               "code": "AMB"}},
                     "subject": {{"reference": f"Patient/{{pid}}"}},
                     "period": {{"start": "2026-01-01T09:00:00+00:00"}}}})
        for name, (snomed, icd, display) in CONDITION_CODES.items():
            if not has_condition(rng, name, age):
                continue
            out.append({{"resourceType": "Condition", "id": f"{{name}}{{i}}",
                         "subject": {{"reference": f"Patient/{{pid}}"}},
                         "code": {{"coding": [{{"system": "http://snomed.info/sct",
                                              "code": snomed, "display": display}}]}}}})
            if name == "diabetes":
                out.append({{"resourceType": "Observation", "id": f"a{{i}}", "status": "final",
                             "code": {{"coding": [{{"system": "http://loinc.org",
                                                  "code": "4548-4"}}]}},
                             "subject": {{"reference": f"Patient/{{pid}}"}},
                             "effectiveDateTime": "2025-10-01T09:00:00+00:00",
                             "valueQuantity": {{"value": a1c_value(rng), "unit": "%",
                                               "system": "http://unitsofmeasure.org",
                                               "code": "%"}}}})
    return out
"""


@pytest.mark.parametrize(
    ("ages", "min_age"),
    [([18, None], 18), ([65, None], 65)],
)
def test_block_runs_in_sandbox_and_passes_fidelity(ages: list[Any], min_age: int) -> None:
    code = GENERATOR.format(block=_block())
    if min_age != 18:
        code = code.replace("sample_adult(rng)", f"sample_adult(rng, min_age={min_age})")
    r = run_generator(code, n=2000, check_determinism=False)
    assert r.ok, r.problems
    checks = [
        "age_sex_mix",
        "prevalence:hypertension",
        "prevalence:diabetes",
        "prevalence:copd",
        "a1c_control",
    ]
    result = fidelity(r.resources, {"ages": ages, "checks": checks})
    assert result["fidelity"] == 1.0, result["fidelity_detail"]
