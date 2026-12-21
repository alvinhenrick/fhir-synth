"""Negative controls for the evaluation and export paths."""

import sys
from pathlib import Path

import pytest
import yaml

from fhir_synth.output import group_by_patient
from fhir_synth.runner import RunReport
from fhir_synth.validation import validate, validate_resources

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
from score import run_passed, score  # noqa: E402

CASE = yaml.safe_load((ROOT / "eval/cases.yaml").read_text())["cases"][0]


def patients():
    return [{"resourceType": "Patient", "id": pid} for pid in ("a", "b")]


def cohort():
    records = patients()
    for pid in ("a", "b"):
        subject = {"reference": f"Patient/{pid}"}
        records.append(
            {
                "resourceType": "Condition",
                "id": pid,
                "subject": subject,
                "code": {"coding": [{"system": "http://snomed.info/sct", "code": "44054006"}]},
            }
        )
        for month in (1, 5, 9):
            records.append(
                {
                    "resourceType": "Observation",
                    "status": "final",
                    "id": f"{pid}{month}",
                    "subject": subject,
                    "code": {"coding": [{"system": "http://loinc.org", "code": "4548-4"}]},
                    "effectiveDateTime": f"2025-0{month}-01",
                }
            )
    return records


def evaluate(resources, repairs=0):
    report = RunReport(
        ok=True, stage="done", deterministic=True, resources=resources, references_repaired=repairs
    )
    return dict(ok=True, **score(report, dict(CASE, n=2)))


def test_complete_cohort_passes_and_records_repairs():
    assert run_passed(evaluate(cohort()))
    repaired = evaluate(cohort(), 1)
    assert run_passed(repaired)  # the runner accepted it, so the eval does too
    assert repaired["references_repaired"] == 1


@pytest.mark.parametrize(
    "mutation", ["sparse", "wrong-system", "same-date", "old", "missing-date", "wrong-owner"]
)
def test_incomplete_cohort_fails_despite_cohort_code_hits(mutation):
    r = cohort()
    if mutation == "sparse":
        r = r[:4]
    elif mutation == "wrong-system":
        r[-1]["code"]["coding"][0]["system"] = "http://example.org"
    elif mutation == "same-date":
        r[-1]["effectiveDateTime"] = r[-2]["effectiveDateTime"]
    elif mutation == "old":
        r[-1]["effectiveDateTime"] = "2020-01-01"
    elif mutation == "missing-date":
        del r[-1]["effectiveDateTime"]
    else:
        r[-1]["subject"] = {"reference": "Patient/a"}
    row = evaluate(r)
    assert row["code_hit"] == 1 and row["type_hit"] == 1
    assert row["patient_failures"] and not run_passed(row)


def test_duplicate_ids_are_scoped_by_resource_type():
    a, b = patients()
    assert validate([a, {"resourceType": "Organization", "id": "a"}])["ok"]
    assert not validate([a, b, a])["ok"]
    assert not validate([])["ok"]
    result = validate_resources(
        [a, dict(a, managingOrganization={"reference": "Organization/missing"})]
    )
    assert result.valid == result.invalid == 1


def test_task_and_indirect_references_are_isolated():
    task = {"resourceType": "Task", "id": "t", "for": {"reference": "Patient/a"}}
    prov = {"resourceType": "Provenance", "id": "p", "target": [{"reference": "Task/t"}]}
    groups = group_by_patient([prov, *patients(), task])
    assert [[r["id"] for r in g] for g in groups] == [["a", "p", "t"], ["b"]]


@pytest.mark.parametrize(
    "extra",
    [
        {},
        {"for": {"reference": "Patient/absent"}},
        {"for": {"reference": "Patient/a"}, "owner": {"reference": "Patient/b"}},
    ],
)
def test_unresolved_tasks_never_become_shared(extra):
    with pytest.raises(ValueError):
        group_by_patient([*patients(), {"resourceType": "Task", "id": "t", **extra}])


def test_scale_rechecks_patient_contracts(monkeypatch):
    pytest.importorskip("pydantic_evals")
    import run_eval

    def fake_run(code, *, n):
        assert n == 2
        return RunReport(ok=True, stage="done", deterministic=True, resources=cohort()[:4])

    monkeypatch.setattr(run_eval, "SCALE_N", 2)
    monkeypatch.setattr(run_eval, "run_generator", fake_run)
    row = run_eval.rerun_bigger("unused", CASE)
    assert not row["scale_ok"]
    assert "failed Observation" in row["scale_problem"]


def test_scale_scores_fixed_counts_at_n_only(monkeypatch):
    # "5 of them have died" at n=20 says nothing about n=500: keeping 5 deaths is fine.
    pytest.importorskip("pydantic_evals")
    import run_eval

    def fake_run(code, *, n):
        return RunReport(ok=True, stage="done", deterministic=True, resources=cohort())

    monkeypatch.setattr(run_eval, "SCALE_N", 2)
    monkeypatch.setattr(run_eval, "run_generator", fake_run)
    case = dict(CASE, realism=[{"check": "deceased", "low": 1, "high": 1}])
    assert run_eval.rerun_bigger("unused", case)["scale_ok"]


def test_min_age_months_exempts_children_not_yet_due() -> None:
    from realism import patient_contract

    def child(pid: str, born: str) -> dict:
        return {"resourceType": "Patient", "id": pid, "birthDate": born}

    def mmr(pid: str) -> dict:
        return {
            "resourceType": "Immunization",
            "id": f"i-{pid}",
            "patient": {"reference": f"Patient/{pid}"},
            "occurrenceDateTime": "2025-01-01",
            "vaccineCode": {"coding": [{"system": "http://hl7.org/fhir/sid/cvx", "code": "03"}]},
        }

    # Anchor is the latest clinical date, 2025-01-01: the infant is 13 months old.
    res = [child("older", "2020-06-01"), child("infant", "2023-12-01"), mmr("older")]
    rule = {"type": "Immunization", "codes": ["03"]}
    assert not patient_contract(res, rule)[0]
    assert patient_contract(res, dict(rule, min_age_months=15))[0]
    # An older child without MMR still fails.
    res.append(child("missed", "2019-01-01"))
    ok, detail = patient_contract(res, dict(rule, min_age_months=15))
    assert not ok and "1/2" in detail


def test_patient_rule_counts_the_patient_itself() -> None:
    from realism import patient_contract

    assert patient_contract(patients(), {"type": "Patient", "min": 1})[0]
    assert not patient_contract(patients(), {"type": "Patient", "min": 2})[0]


def test_date_rules_read_each_types_own_date() -> None:
    from realism import patient_contract

    def visit(pid: str, start: str) -> dict:
        return {
            "resourceType": "Encounter",
            "id": f"{pid}-{start}",
            "subject": {"reference": f"Patient/{pid}"},
            "period": {"start": start},
        }

    res = patients() + [visit(p, d) for p in ("a", "b") for d in ("2024-01-02", "2024-07-01")]
    rule = {"type": "Encounter", "min": 2, "distinct_dates": True, "within_days": 365}
    assert patient_contract(res, rule)[0]
    res.append(visit("a", "2024-07-01"))  # same day twice
    assert not patient_contract(res, rule)[0]
    res[-1] = visit("a", "2022-01-01")  # outside the window
    assert not patient_contract(res, rule)[0]
