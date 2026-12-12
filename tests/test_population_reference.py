"""The population block agents copy (references/population.md) must match the eval's
reference values, run in the sandbox, and produce data that passes the fidelity checks."""

from __future__ import annotations

import random
import re
import sys
import textwrap
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))

from fidelity import fidelity, reference  # noqa: E402

from fhir_synth.runner import run_generator  # noqa: E402

POPULATION_MD = ROOT / "src/fhir_synth/skills/builtin/fhir-synth/references/population.md"
SKILL_MD = ROOT / "src/fhir_synth/skills/builtin/fhir-synth/SKILL.md"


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


@pytest.mark.parametrize(
    ("min_age", "max_age"),
    [(18, 99), (65, 99), (40, 80), (18, 45), (75, 99), (80, 90), (76, 78), (85, 99), (44, 46)],
)
def test_sample_adult_stays_in_range(block: dict[str, Any], min_age: int, max_age: int) -> None:
    rng = random.Random(0)
    ages = [block["sample_adult"](rng, min_age=min_age, max_age=max_age)[1] for _ in range(3000)]
    assert min(ages) >= min_age
    assert max(ages) <= max_age


def test_sample_adult_weights_a_partial_band_by_its_overlap(block: dict[str, Any]) -> None:
    # "40 to 80" overlaps 5 years of the 18-44 band; it gets 5/27 of that band's share,
    # not all of it (which would put almost half the cohort at 40-44).
    rng = random.Random(0)
    ages = [block["sample_adult"](rng, min_age=40, max_age=80)[1] for _ in range(20000)]
    share = sum(40 <= a <= 44 for a in ages) / len(ages)
    assert 0.10 < share < 0.20


@pytest.mark.parametrize("anchor", [date(2025, 1, 1), date(2024, 2, 29), date(2025, 12, 31)])
def test_birth_date_gives_exactly_that_age(block: dict[str, Any], anchor: date) -> None:
    rng = random.Random(0)
    for age in range(0, 111):
        for _ in range(20):
            born = block["birth_date"](rng, age, anchor)
            had_birthday = (anchor.month, anchor.day) >= (born.month, born.day)
            assert anchor.year - born.year - (not had_birthday) == age, (age, born, anchor)


class _Offset:
    """An rng whose randint always returns `value`, to sweep every birth_date offset."""

    def __init__(self, value: int) -> None:
        self.value = value

    def randint(self, a: int, b: int) -> int:
        return self.value


def _birth_date_fns() -> dict[str, Any]:
    """birth_date as population.md defines it, and as SKILL.md's Ages bullet shows it."""
    ns: dict[str, Any] = {}
    exec(_block(), ns)  # noqa: S102 - our own file
    blocks = re.findall(r"```python\n(.*?)```", SKILL_MD.read_text(), flags=re.DOTALL)
    shown = [b for b in blocks if "def birth_date" in b]
    assert len(shown) == 1, "SKILL.md should show birth_date once"
    skill: dict[str, Any] = {}
    exec("from datetime import timedelta\n" + textwrap.dedent(shown[0]), skill)  # noqa: S102
    return {"population.md": ns["birth_date"], "SKILL.md": skill["birth_date"]}


@pytest.mark.parametrize("source", ["population.md", "SKILL.md"])
@pytest.mark.parametrize("anchor", [date(2025, 1, 1), date(2024, 3, 15), date(2025, 12, 31)])
def test_birth_date_is_never_feb_29(source: str, anchor: date) -> None:
    # A Feb 29 birthday crashes the date(born.year + 18, born.month, born.day) models write.
    fn = _birth_date_fns()[source]
    for age in range(0, 12):
        for offset in range(0, 361):
            born = fn(_Offset(offset), age, anchor)
            assert (born.month, born.day) != (2, 29), (source, age, offset)
            had_birthday = (anchor.month, anchor.day) >= (born.month, born.day)
            assert anchor.year - born.year - (not had_birthday) == age, (source, age, born)


def test_birth_date_accepts_a_datetime_anchor(block: dict[str, Any]) -> None:
    born = block["birth_date"](random.Random(0), 40, datetime(2025, 1, 1, tzinfo=UTC))
    assert type(born) is date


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
        born = birth_date(rng, age, ANCHOR)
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
