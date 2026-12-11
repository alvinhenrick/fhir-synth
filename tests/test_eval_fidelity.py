"""Fidelity checks: a cohort drawn from the reference passes; skewed cohorts fail the right check."""

from __future__ import annotations

import random
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

from fidelity import fidelity, has_condition, reference  # noqa: E402

ANCHOR = date(2026, 1, 1)
AGE_RANGE = {0: (18, 44), 1: (45, 64), 2: (65, 74), 3: (75, 90)}
CODES = {"hypertension": "59621000", "diabetes": "44054006", "copd": "13645005"}
ALL = [
    "age_sex_mix",
    "prevalence:hypertension",
    "prevalence:diabetes",
    "prevalence:copd",
    "a1c_control",
]


def cohort(
    n: int,
    seed: int = 0,
    prevalence_scale: float = 1.0,
    male_share: float | None = None,
    a1c_controlled: float = 0.505,
) -> list[dict[str, Any]]:
    ref = reference()
    rng = random.Random(seed)
    cells = [(s, i) for s in ("male", "female") for i in range(4)]
    weights = [ref["population"][s][i] for s, i in cells]
    if male_share is not None:
        m = sum(w for (s, _), w in zip(cells, weights, strict=True) if s == "male")
        weights = [
            w * (male_share / m if s == "male" else (1 - male_share) / (1 - m))
            for (s, _), w in zip(cells, weights, strict=True)
        ]
    out: list[dict[str, Any]] = []
    for k in range(n):
        sex, band = rng.choices(cells, weights)[0]
        lo, hi = AGE_RANGE[band]
        age = rng.randint(lo, hi)
        pid = f"p{k}"
        out.append(
            {
                "resourceType": "Patient",
                "id": pid,
                "gender": sex,
                "birthDate": f"{ANCHOR.year - age - 1}-06-01",
            }
        )
        out.append(  # an encounter on the anchor date sets the data's "today"
            {
                "resourceType": "Encounter",
                "id": f"e{k}",
                "subject": {"reference": f"Patient/{pid}"},
                "period": {"start": ANCHOR.isoformat()},
            }
        )
        for cond, code in CODES.items():
            if rng.random() < ref["prevalence"][cond]["by_age"][band] * prevalence_scale:
                out.append(
                    {
                        "resourceType": "Condition",
                        "id": f"{cond}{k}",
                        "subject": {"reference": f"Patient/{pid}"},
                        "code": {"coding": [{"system": "http://snomed.info/sct", "code": code}]},
                        "onsetDateTime": "2020-01-01",
                    }
                )
                if cond == "diabetes":
                    value = 6.4 if rng.random() < a1c_controlled else 8.2
                    out.append(
                        {
                            "resourceType": "Observation",
                            "id": f"a{k}",
                            "subject": {"reference": f"Patient/{pid}"},
                            "code": {"coding": [{"system": "http://loinc.org", "code": "4548-4"}]},
                            "effectiveDateTime": "2025-06-01",
                            "valueQuantity": {"value": value, "unit": "%"},
                        }
                    )
    return out


def run(res: list[dict[str, Any]], checks: list[str] = ALL) -> dict[str, Any]:
    return fidelity(res, {"ages": [18, None], "checks": checks})


def test_reference_cohort_passes() -> None:
    result = run(cohort(3000))
    assert result["fidelity"] == 1.0, result["fidelity_detail"]


def test_reference_cohort_passes_across_seeds() -> None:
    # Z=3 should almost never flag a cohort drawn from the reference itself.
    failures = sum(run(cohort(1000, seed=s))["fidelity"] < 1.0 for s in range(10))
    assert failures <= 1


def test_doubled_prevalence_fails_prevalence_only() -> None:
    result = run(cohort(2000, prevalence_scale=2.0))
    assert "prevalence:hypertension" in result["fidelity_failed"]
    assert "age_sex_mix" not in result["fidelity_failed"]


def test_skewed_sex_mix_fails() -> None:
    result = run(cohort(2000, male_share=0.8), ["age_sex_mix"])
    assert result["fidelity_failed"] == ["age_sex_mix"]


def test_textbook_a1c_fails() -> None:
    # Everyone at target: the "too clean" pattern.
    result = run(cohort(3000, a1c_controlled=1.0), ["a1c_control"])
    assert result["fidelity_failed"] == ["a1c_control"]


def test_too_few_patients_fails_rather_than_passes() -> None:
    result = run(cohort(10))
    assert result["fidelity"] < 1.0
    assert "too few" in result["fidelity_detail"]["prevalence:diabetes"]


def test_older_adult_scope_ignores_younger_bands() -> None:
    res = [r for r in cohort(4000) if r["resourceType"] != "Patient" or _age(r) >= 65]
    result = fidelity(res, {"ages": [65, None], "checks": ["prevalence:hypertension"]})
    assert "18-44" not in result["fidelity_detail"]["prevalence:hypertension"]


def _age(patient: dict[str, Any]) -> int:
    return ANCHOR.year - int(patient["birthDate"][:4]) - 1


@pytest.mark.parametrize(
    ("display", "found"),
    [
        ("Essential hypertension", True),
        ("Gestational diabetes mellitus", False),
        ("Prediabetes", False),
        ("Type 2 diabetes mellitus", True),
    ],
)
def test_condition_matching_by_text(display: str, found: bool) -> None:
    res = [
        {"resourceType": "Patient", "id": "p"},
        {
            "resourceType": "Condition",
            "id": "c",
            "subject": {"reference": "Patient/p"},
            "code": {"text": display},
        },
    ]
    cond = "hypertension" if "hypertension" in display else "diabetes"
    assert (has_condition(res, cond) == {"p"}) is found


def test_refuted_condition_ignored() -> None:
    res = [
        {"resourceType": "Patient", "id": "p"},
        {
            "resourceType": "Condition",
            "id": "c",
            "subject": {"reference": "Patient/p"},
            "code": {"coding": [{"system": "http://snomed.info/sct", "code": "44054006"}]},
            "verificationStatus": {"coding": [{"code": "refuted"}]},
        },
    ]
    assert has_condition(res, "diabetes") == set()


def test_population_shares_sum_to_one() -> None:
    pop = reference()["population"]
    assert sum(pop["male"]) + sum(pop["female"]) == pytest.approx(1.0, abs=1e-3)
