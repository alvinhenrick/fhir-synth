"""The runner flags notes that contradict the coded data, and leaves everything else alone."""

from __future__ import annotations

import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fhir_synth.validation import check_notes, validate  # noqa: E402
from fhir_synth.validation.notes import note_problems  # noqa: E402
from test_eval_notes import _cohort, _doc, _get_text, _set_text  # noqa: E402


def _categories(res: list) -> set[str]:
    return {cat for _, cat, _ in note_problems(res)}


def test_consistent_notes_have_no_problems() -> None:
    assert check_notes(_cohort()) == []


def test_validate_fails_on_a_contradicting_note() -> None:
    res = _cohort()
    _set_text(res, _get_text(res) + "\nHbA1c 13.9%.")
    report = validate(res)
    assert not report["ok"]
    assert report["notes_inconsistent"] == 1
    assert any("DocumentReference/d0 note: HbA1c 13.9" in e for e in report["errors"])


def test_wrong_age_names_the_fix() -> None:
    res = _cohort()
    _set_text(res, "30-year-old male here today.\n" + _get_text(res))
    (problem,) = [p for _, cat, p in note_problems(res) if cat == "identity"]
    assert "each note's date" in problem


def test_display_must_be_in_text_and_negated_when_refuted() -> None:
    res = _cohort()
    related = _doc(res)["context"]["related"]
    related[0]["display"] = "sugar diabetes"
    related[1]["display"] = "chest pain"
    text = _get_text(res)
    for neg in ("Denies chest pain.", "No chest pain or dyspnea.", "Negative for chest pain."):
        text = text.replace(neg, "Reports chest pain.")
    _set_text(res, text)
    problems = [p for _, cat, p in note_problems(res) if cat == "answer_key"]
    assert any("'sugar diabetes' isn't in the note text" in p for p in problems)
    assert any("isn't negated" in p for p in problems)


def test_related_entry_without_display_is_not_judged() -> None:
    res = _cohort()
    for ref in _doc(res)["context"]["related"]:
        ref.pop("display", None)
    assert check_notes(res) == []


def test_pdf_and_encounterless_notes_are_left_alone() -> None:
    res = _cohort()
    pdf = _doc(res, 1)
    pdf["content"][0]["attachment"] = {
        "contentType": "application/pdf",
        "data": base64.b64encode(b"%PDF-1.4 HbA1c 99%").decode(),
    }
    loose = _doc(res, 2)
    loose["context"] = {}
    assert check_notes(res) == []


def test_undecodable_text_is_flagged() -> None:
    res = _cohort()
    _doc(res)["content"][0]["attachment"]["data"] = base64.b64encode(b"\xff\xfe\xfa").decode()
    assert _categories(res) == {"structure"}


def test_note_outside_its_encounter_is_flagged() -> None:
    res = _cohort()
    _doc(res)["date"] = "2025-09-01"
    assert _categories(res) == {"structure"}


def test_clinical_shorthand_counts_as_negation() -> None:
    res = _cohort()
    related = _doc(res)["context"]["related"]
    related[1]["display"] = "chest pain"
    text = _get_text(res)
    for neg in ("Denies chest pain.", "No chest pain or dyspnea.", "Negative for chest pain."):
        text = text.replace(neg, "Neg for chest pain.")
    _set_text(res, text)
    assert check_notes(res) == []
    _set_text(res, text.replace("Neg for chest pain.", "-chest pain"))
    assert check_notes(res) == []
    _set_text(res, text.replace("Neg for chest pain.", "- chest pain"))  # a bullet, not a negation
    assert any("isn't negated" in p for _, _, p in note_problems(res))


def test_context_references_are_not_judged_as_facts() -> None:
    res = _cohort()
    _doc(res)["context"]["related"].append({"reference": "Encounter/e0", "display": "clinic visit"})
    assert check_notes(res) == []
