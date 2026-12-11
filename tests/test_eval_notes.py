"""Note consistency checks: consistent, varied notes pass; each kind of disagreement fails its check."""

from __future__ import annotations

import base64
import copy
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))

from notes import notes  # noqa: E402

Res = list[dict[str, Any]]

OPENERS = [
    "{age}-year-old {sex} seen for follow-up.",
    "{age} yo {sex} returns to clinic.",
    "Pt is a {age} year old {sex} here for a routine visit.",
    "Follow-up visit for this {age}-year-old {sex}.",
]
ASSESS = [
    "Assessment: {dx}, stable.",
    "A/P: {dx} - continue current plan.",
    "Impression: {dx}. Doing well.",
]
LABS = [
    "HbA1c {a1c}% today (goal <7%).",
    "Most recent A1c {a1c}%.",
    "A1c is {a1c}%, BP {sbp}/{dbp}.",
]
MEDS = ["Continue {med}.", "Refilled {med}.", "Meds: {med}."]
NEG = ["Denies chest pain.", "No chest pain or dyspnea.", "Negative for chest pain."]
FAM = ["Mother had breast cancer.", "Family history: mother with breast cancer."]


def _coding(system: str, code: str, display: str) -> dict[str, Any]:
    return {"coding": [{"system": system, "code": code, "display": display}], "text": display}


def _cohort(n: int = 12, seed: int = 1) -> Res:
    rng = random.Random(seed)
    res: Res = []
    for i in range(n):
        pid, eid = f"p{i}", f"e{i}"
        male = i % 2 == 0
        birth_year = 1950 + i
        res.append(
            {
                "resourceType": "Patient",
                "id": pid,
                "gender": "male" if male else "female",
                "birthDate": f"{birth_year}-01-15",
                "name": [{"family": f"Family{i}", "given": [f"Given{i}"]}],
            }
        )
        res.append(
            {
                "resourceType": "Encounter",
                "id": eid,
                "status": "finished",
                "subject": {"reference": f"Patient/{pid}"},
                "period": {"start": "2025-06-02T09:00:00", "end": "2025-06-02T09:30:00"},
            }
        )
        dx = {
            "resourceType": "Condition",
            "id": f"c{i}",
            "subject": {"reference": f"Patient/{pid}"},
            "encounter": {"reference": f"Encounter/{eid}"},
            "code": _coding("http://snomed.info/sct", "44054006", "Type 2 diabetes mellitus"),
        }
        refuted = {
            "resourceType": "Condition",
            "id": f"r{i}",
            "subject": {"reference": f"Patient/{pid}"},
            "verificationStatus": {"coding": [{"code": "refuted"}]},
            "code": _coding("http://snomed.info/sct", "29857009", "Chest pain"),
        }
        fmh = {
            "resourceType": "FamilyMemberHistory",
            "id": f"f{i}",
            "status": "completed",
            "patient": {"reference": f"Patient/{pid}"},
            "relationship": {"text": "mother"},
            "condition": [
                {"code": _coding("http://snomed.info/sct", "254837009", "Breast cancer")}
            ],
        }
        a1c = round(rng.uniform(6.0, 9.5), 1)
        sbp, dbp = rng.randint(115, 150), rng.randint(70, 95)
        obs = {
            "resourceType": "Observation",
            "id": f"o{i}",
            "status": "final",
            "subject": {"reference": f"Patient/{pid}"},
            "effectiveDateTime": "2025-06-02",
            "code": _coding("http://loinc.org", "4548-4", "Hemoglobin A1c"),
            "valueQuantity": {"value": a1c, "unit": "%"},
        }
        bp = {
            "resourceType": "Observation",
            "id": f"bp{i}",
            "status": "final",
            "subject": {"reference": f"Patient/{pid}"},
            "effectiveDateTime": "2025-06-02",
            "code": _coding("http://loinc.org", "85354-9", "Blood pressure panel"),
            "component": [
                {
                    "code": _coding("http://loinc.org", "8480-6", "Systolic"),
                    "valueQuantity": {"value": sbp},
                },
                {
                    "code": _coding("http://loinc.org", "8462-4", "Diastolic"),
                    "valueQuantity": {"value": dbp},
                },
            ],
        }
        med = {
            "resourceType": "MedicationRequest",
            "id": f"m{i}",
            "status": "active",
            "intent": "order",
            "subject": {"reference": f"Patient/{pid}"},
            "encounter": {"reference": f"Encounter/{eid}"},
            "medicationCodeableConcept": _coding(
                "http://www.nlm.nih.gov/research/umls/rxnorm",
                "860975",
                "Metformin 500 MG Oral Tablet",
            ),
        }
        age = 2025 - birth_year
        fill = {
            "age": age,
            "sex": "male" if male else "female",
            "dx": rng.choice(["type 2 diabetes", "T2DM", "diabetes"]),
            "a1c": a1c,
            "sbp": sbp,
            "dbp": dbp,
            "med": "metformin 500 mg daily",
        }
        parts = [rng.choice(OPENERS), rng.choice(NEG), rng.choice(FAM), rng.choice(LABS),
                 rng.choice(ASSESS), rng.choice(MEDS)]  # fmt: skip
        rng.shuffle(parts[1:3])
        text = "\n".join(p.format(**fill) for p in parts)
        related = [f"Condition/c{i}", f"Condition/r{i}", f"FamilyMemberHistory/f{i}",
                   f"Observation/o{i}", f"MedicationRequest/m{i}"]  # fmt: skip
        doc = {
            "resourceType": "DocumentReference",
            "id": f"d{i}",
            "status": "current",
            "type": _coding("http://loinc.org", "11506-3", "Progress note"),
            "subject": {"reference": f"Patient/{pid}"},
            "date": "2025-06-02T10:00:00Z",
            "content": [
                {
                    "attachment": {
                        "contentType": "text/plain",
                        "data": base64.b64encode(text.encode()).decode(),
                    }
                }
            ],
            "context": {
                "encounter": [{"reference": f"Encounter/{eid}"}],
                "related": [{"reference": r} for r in related],
            },
        }
        res += [dx, refuted, fmh, obs, bp, med, doc]
    return res


def _doc(res: Res, i: int = 0) -> dict[str, Any]:
    return next(
        r for r in res if r.get("resourceType") == "DocumentReference" and r["id"] == f"d{i}"
    )


def _set_text(res: Res, text: str, i: int = 0) -> None:
    _doc(res, i)["content"][0]["attachment"]["data"] = base64.b64encode(text.encode()).decode()


def _get_text(res: Res, i: int = 0) -> str:
    return base64.b64decode(_doc(res, i)["content"][0]["attachment"]["data"]).decode()


def test_consistent_varied_notes_pass() -> None:
    out = notes(_cohort())
    assert out["notes"] == 1.0, out["notes_detail"]
    assert out["notes_count"] == 12


def test_no_notes_fails() -> None:
    res = [r for r in _cohort() if r["resourceType"] != "DocumentReference"]
    assert notes(res)["notes_failed"] == ["structure"]


def test_wrong_lab_value_fails_numbers() -> None:
    res = _cohort()
    text = _get_text(res)
    obs = next(r for r in res if r["id"] == "o0")
    wrong = round(obs["valueQuantity"]["value"] + 1.3, 1)
    _set_text(res, text + f"\nRepeat HbA1c {wrong}%.")
    out = notes(res)
    assert out["notes_failed"] == ["numbers"], out["notes_detail"]


def test_goal_is_not_a_value() -> None:
    res = _cohort()
    _set_text(res, _get_text(res) + "\nA1c goal <6.5%. BP target under 130/80.")
    assert notes(res)["notes"] == 1.0


def test_future_value_fails_numbers() -> None:
    res = _cohort()
    later = copy.deepcopy(next(r for r in res if r["id"] == "o0"))
    later.update(id="o0-later", effectiveDateTime="2025-12-01")
    later["valueQuantity"]["value"] = 12.4
    res.append(later)
    _set_text(res, _get_text(res) + "\nHbA1c 12.4%.")
    assert "numbers" in notes(res)["notes_failed"]


def test_wrong_age_and_sex_fail_identity() -> None:
    res = _cohort()
    _set_text(res, "40-year-old female seen today.\n" + _get_text(res))  # p0 is a 75-year-old man
    out = notes(res)
    assert out["notes_failed"] == ["identity"]
    assert "age" in out["notes_detail"]["identity"]


def test_other_patients_name_fails_identity() -> None:
    res = _cohort()
    _set_text(res, _get_text(res) + "\nDiscussed with Given3 Family3.")
    assert notes(res)["notes_failed"] == ["identity"]


def test_unmentioned_encounter_diagnosis_fails_recall() -> None:
    res = _cohort()
    for i in range(12):
        lines = [ln for ln in _get_text(res, i).splitlines()
                 if not any(w in ln.lower() for w in ("diabetes", "t2dm"))]  # fmt: skip
        _set_text(res, "\n".join(lines), i)
    out = notes(res)
    assert "recall" in out["notes_failed"]


def test_missing_answer_key_fails() -> None:
    res = _cohort()
    for i in range(12):
        _doc(res, i)["context"].pop("related")
    assert notes(res)["notes_failed"] == ["answer_key"]


def test_answer_key_pointing_at_another_patient_fails() -> None:
    res = _cohort()
    _doc(res)["context"]["related"].append({"reference": "Condition/c5"})
    assert notes(res)["notes_failed"] == ["answer_key"]


def test_refuted_condition_must_be_negated() -> None:
    res = _cohort()
    for i in range(12):
        text = _get_text(res, i)
        for neg in NEG:
            text = text.replace(neg, "Reports chest pain.")
        _set_text(res, text, i)
    assert notes(res)["notes_failed"] == ["answer_key"]


def test_one_template_fails_variety() -> None:
    res = _cohort()
    for i in range(12):
        _set_text(res, _get_text(res, 0), i)  # same words everywhere (names masked)
    out = notes(res)
    assert "variety" in out["notes_failed"]


def test_note_outside_encounter_fails_structure() -> None:
    res = _cohort()
    _doc(res)["date"] = "2025-07-01"
    out = notes(res)
    assert out["notes_failed"] == ["structure"], out["notes_detail"]


def test_discharge_summary_may_trail_by_two_days() -> None:
    res = _cohort()
    _doc(res)["date"] = "2025-06-04"
    assert notes(res)["notes"] == 1.0


def test_pulse_oximetry_is_not_a_pulse() -> None:
    res = _cohort()
    spo2 = {
        "resourceType": "Observation",
        "id": "spo2-0",
        "status": "final",
        "subject": {"reference": "Patient/p0"},
        "effectiveDateTime": "2025-06-02",
        "code": _coding("http://loinc.org", "59408-5", "SpO2"),
        "valueQuantity": {"value": 93},
    }
    res.append(spo2)
    _set_text(res, _get_text(res) + "\nOxygen saturation by pulse oximetry 93 %.")
    assert notes(res)["notes"] == 1.0


def test_display_surface_form_counts_as_the_mention() -> None:
    res = _cohort()
    oa = {
        "resourceType": "Condition",
        "id": "oa0",
        "subject": {"reference": "Patient/p0"},
        "code": _coding("http://snomed.info/sct", "396275006", "Osteoarthritis"),
    }
    res.append(oa)
    _doc(res)["context"]["related"].append(
        {"reference": "Condition/oa0", "display": "degenerative joint disease"}
    )
    _set_text(res, _get_text(res) + "\nDegenerative joint disease of the knees.")
    assert notes(res)["notes"] == 1.0


def test_display_not_in_text_fails_answer_key() -> None:
    res = _cohort()
    for i in range(12):
        _doc(res, i)["context"]["related"][0]["display"] = "sugar diabetes"  # never written
    out = notes(res)
    assert "answer_key" in out["notes_failed"]
    assert "isn't in the note text" in out["notes_detail"]["answer_key"]


def test_two_notes_on_one_encounter_share_recall() -> None:
    res = _cohort()
    d0 = _doc(res)
    second = copy.deepcopy(d0)
    second.update(id="d0-dc", date="2025-06-03")
    second["type"] = _coding("http://loinc.org", "18842-5", "Discharge summary")
    second["context"]["related"] = [{"reference": "Condition/c0"}]
    res.append(second)
    lines = _get_text(res).splitlines()
    _set_text(res, "\n".join(ln for ln in lines if "metformin" not in ln.lower()), 0)
    second["content"][0]["attachment"]["data"] = base64.b64encode(
        b"Discharge summary. 75-year-old male. Diabetes stable. Discharged on metformin."
    ).decode()
    second["context"]["related"].append({"reference": "MedicationRequest/m0"})
    d0["context"]["related"] = [
        r for r in d0["context"]["related"] if "MedicationRequest" not in r["reference"]
    ]
    out = notes(res)
    assert "recall" not in out["notes_failed"], out["notes_detail"]
