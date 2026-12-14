"""The clinical-notes skill's pattern runs in the sandbox and produces notes the eval accepts."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))

from notes import notes  # noqa: E402

from fhir_synth.runner import run_generator  # noqa: E402
from fhir_synth.skills import SkillLoader  # noqa: E402
from fhir_synth.validation.note_scoring import notes_problems  # noqa: E402

SKILL_MD = ROOT / "src/fhir_synth/skills/builtin/clinical-notes/SKILL.md"


def _sketch() -> str:
    blocks = re.findall(r"```python\n(.*?)```", SKILL_MD.read_text(), flags=re.DOTALL)
    sketch = [b for b in blocks if "def render_note" in b]
    assert len(sketch) == 1, "expected one rendering sketch"
    helpers = [b for b in blocks if "def age_on" in b]
    assert len(helpers) == 1, "expected the age_on helper"
    return helpers[0] + "\n" + sketch[0]


# A generator written the way the skill says: facts first, note rendered from them, answer key.
GENERATOR = """
import base64
from datetime import date

{sketch}

SNOMED = "http://snomed.info/sct"
LOINC = "http://loinc.org"
NEG_FINDINGS = [("29857009", "chest pain"), ("267036007", "shortness of breath"),
                ("25064002", "headache")]
PLANS = ["Continue {{m}}.", "Refilled {{m}} 500 mg.", "{{m}} unchanged."]
DX_TERMS = ["type 2 diabetes", "T2DM", "diabetes"]


def cc(system, code, display):
    return {{"coding": [{{"system": system, "code": code, "display": display}}], "text": display}}


def generate_resources(n=1, seed=0):
    import random
    rng = random.Random(seed)
    out = []
    for i in range(n):
        pid, eid = f"p{{i}}", f"e{{i}}"
        sex = rng.choice(["male", "female"])
        born = date(rng.randint(1940, 1990), rng.randint(1, 12), 15)
        visit = date(2025, rng.randint(1, 12), rng.randint(1, 28))
        age = age_on(born, visit)
        subj = {{"reference": f"Patient/{{pid}}"}}
        out.append({{"resourceType": "Patient", "id": pid, "gender": sex,
                     "birthDate": born.isoformat()}})
        out.append({{"resourceType": "Encounter", "id": eid, "status": "finished",
                     "class": {{"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                               "code": "AMB"}},
                     "subject": subj,
                     "period": {{"start": visit.isoformat() + "T09:00:00+00:00",
                                "end": visit.isoformat() + "T09:30:00+00:00"}}}})
        dx = {{"resourceType": "Condition", "id": f"dm{{i}}", "subject": subj,
               "encounter": {{"reference": f"Encounter/{{eid}}"}},
               "clinicalStatus": cc("http://terminology.hl7.org/CodeSystem/condition-clinical",
                                    "active", "Active"),
               "verificationStatus": cc(
                   "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                   "confirmed", "Confirmed"),
               "code": cc(SNOMED, "44054006", "Type 2 diabetes mellitus")}}
        a1c = round(rng.uniform(6.0, 9.5), 1)
        obs = {{"resourceType": "Observation", "id": f"a1c{{i}}", "status": "final",
                "subject": subj, "effectiveDateTime": visit.isoformat() + "T08:00:00+00:00",
                "code": cc(LOINC, "4548-4", "Hemoglobin A1c"),
                "valueQuantity": {{"value": a1c, "unit": "%",
                                  "system": "http://unitsofmeasure.org", "code": "%"}}}}
        med = {{"resourceType": "MedicationRequest", "id": f"met{{i}}", "status": "active",
                "intent": "order", "subject": subj,
                "encounter": {{"reference": f"Encounter/{{eid}}"}},
                "medicationCodeableConcept": cc(
                    "http://www.nlm.nih.gov/research/umls/rxnorm", "860975",
                    "metformin hydrochloride 500 MG Oral Tablet")}}
        negs = rng.sample(NEG_FINDINGS, rng.randint(1, 2))
        refuted = [{{"resourceType": "Condition", "id": f"neg{{i}}-{{k}}", "subject": subj,
                     "verificationStatus": cc(
                         "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                         "refuted", "Refuted"),
                     "code": cc(SNOMED, code, text)}} for k, (code, text) in enumerate(negs)]
        author = rng.choice(["terse", "prose"])
        negated = [(c, t) for c, (_, t) in zip(refuted, negs)]
        text, related = render_note(rng, author, age, sex, dx, DX_TERMS, negated, obs)
        text += "\\n" + rng.choice(PLANS).format(m=say(related, med, "metformin"))
        facts = [dx, obs, med] + refuted
        out += facts
        out.append({{
            "resourceType": "DocumentReference", "id": f"note{{i}}", "status": "current",
            "type": cc(LOINC, "11506-3", "Progress note"),
            "subject": subj, "date": visit.isoformat() + "T10:00:00+00:00",
            "content": [{{"attachment": {{
                "contentType": "text/plain; charset=utf-8",
                "data": base64.b64encode(text.encode("utf-8")).decode("ascii")}}}}],
            "context": {{"encounter": [{{"reference": f"Encounter/{{eid}}"}}],
                        "related": related}},
        }})
    return out
"""


def test_skill_pattern_runs_in_sandbox_and_passes_notes_checks() -> None:
    r = run_generator(GENERATOR.format(sketch=_sketch()), n=40)
    assert r.ok, r.problems
    out = notes(r.resources)
    assert out["notes"] == 1.0, out["notes_detail"]
    # Following the skill also satisfies its own check, which the headless loop runs.
    assert notes_problems(r.resources) == []
    skill = next(s for s in SkillLoader().discover() if s.name == "clinical-notes")
    assert skill.checks == ["notes"]
    docs = [x for x in r.resources if x["resourceType"] == "DocumentReference"]
    assert all(ref.get("display") for d in docs for ref in d["context"]["related"])


def test_say_accepts_dicts_and_fhir_models() -> None:
    from fhir.resources.R4B.condition import Condition

    ns: dict = {}
    exec(_sketch(), ns)  # noqa: S102 — our own skill text
    related: list = []
    ns["say"](related, {"resourceType": "Condition", "id": "c1"}, "T2DM")
    ns["say"](related, Condition.model_construct(id="c2"), "HTN")
    assert related == [
        {"reference": "Condition/c1", "display": "T2DM"},
        {"reference": "Condition/c2", "display": "HTN"},
    ]
