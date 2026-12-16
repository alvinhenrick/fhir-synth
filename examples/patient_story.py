"""Example generator: a patient story to load onto a patient that already exists elsewhere.

    fhir-synth run examples/patient_story.py -n 1 --seed 1 --check story

One placeholder Patient with newly diagnosed hypertension: three clinic visits over a year,
blood pressures falling on lisinopril, and a progress note. The clinic and the doctor are part
of the story. A loader replaces the Patient with the real one, mints new ids and shifts every
date by its offset from ANCHOR, so the name appears only in Patient.name, ids only as ids and
in references, and every date is a full date on or before ANCHOR (the patient-story skill).
"""

import base64
import random
import uuid
from datetime import UTC, datetime, timedelta

from faker import Faker

ANCHOR = datetime(2025, 1, 1, tzinfo=UTC)

SNOMED = "http://snomed.info/sct"
LOINC = "http://loinc.org"
UCUM = "http://unitsofmeasure.org"


def generate_resources(n: int = 1, seed: int = 0) -> list[dict]:
    rng = random.Random(seed)
    fake = Faker()
    fake.seed_instance(seed)

    def new_id() -> str:
        return str(uuid.UUID(int=rng.getrandbits(128), version=4))

    def ref(resource: dict) -> dict:
        return {"reference": f"{resource['resourceType']}/{resource['id']}"}

    out: list[dict] = []
    for _ in range(n):
        gender = rng.choice(["male", "female"])
        given = fake.first_name_male() if gender == "male" else fake.first_name_female()
        family = fake.last_name()
        birth = (ANCHOR - timedelta(days=rng.randint(45 * 365, 70 * 365))).date()
        patient = {
            "resourceType": "Patient",
            "id": new_id(),
            "name": [{"use": "official", "family": family, "given": [given]}],
            "gender": gender,
            "birthDate": birth.isoformat(),
        }
        subject = ref(patient) | {"display": f"{given} {family}"}
        clinic = {
            "resourceType": "Organization",
            "id": new_id(),
            "name": f"{fake.city()} Family Medicine",
        }
        doctor = {
            "resourceType": "Practitioner",
            "id": new_id(),
            "name": [{"family": fake.last_name(), "given": [fake.first_name()], "prefix": ["Dr."]}],
        }
        out += [patient, clinic, doctor]

        # Three visits, oldest first, the last one a month before ANCHOR.
        days_ago = [360 + rng.randint(0, 20), 180 + rng.randint(0, 20), 30 + rng.randint(0, 10)]
        systolic, diastolic = rng.randint(150, 165), rng.randint(92, 100)
        condition = None
        for i, ago in enumerate(days_ago):
            start = (ANCHOR - timedelta(days=ago)).replace(hour=rng.randint(8, 16))
            encounter = {
                "resourceType": "Encounter",
                "id": new_id(),
                "status": "finished",
                "class": {
                    "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                    "code": "AMB",
                    "display": "ambulatory",
                },
                "type": [
                    {
                        "coding": [
                            {
                                "system": SNOMED,
                                "code": "185349003",
                                "display": "Encounter for check up",
                            }
                        ]
                    }
                ],
                "subject": subject,
                "participant": [{"individual": ref(doctor)}],
                "serviceProvider": ref(clinic),
                "period": {
                    "start": start.isoformat(),
                    "end": (start + timedelta(minutes=20)).isoformat(),
                },
            }
            out.append(encounter)
            out.append(
                {
                    "resourceType": "Observation",
                    "id": new_id(),
                    "status": "final",
                    "category": [
                        {
                            "coding": [
                                {
                                    "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                    "code": "vital-signs",
                                }
                            ]
                        }
                    ],
                    "code": {
                        "coding": [
                            {"system": LOINC, "code": "85354-9", "display": "Blood pressure panel"}
                        ]
                    },
                    "subject": subject,
                    "encounter": ref(encounter),
                    "effectiveDateTime": start.isoformat(),
                    "component": [
                        {
                            "code": {"coding": [{"system": LOINC, "code": "8480-6"}]},
                            "valueQuantity": {
                                "value": systolic,
                                "unit": "mmHg",
                                "system": UCUM,
                                "code": "mm[Hg]",
                            },
                        },
                        {
                            "code": {"coding": [{"system": LOINC, "code": "8462-4"}]},
                            "valueQuantity": {
                                "value": diastolic,
                                "unit": "mmHg",
                                "system": UCUM,
                                "code": "mm[Hg]",
                            },
                        },
                    ],
                }
            )

            if i == 0:  # diagnosed and started on lisinopril at the first visit
                condition = {
                    "resourceType": "Condition",
                    "id": new_id(),
                    "clinicalStatus": {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                                "code": "active",
                            }
                        ]
                    },
                    "code": {
                        "coding": [
                            {
                                "system": SNOMED,
                                "code": "59621000",
                                "display": "Essential hypertension",
                            },
                            {
                                "system": "http://hl7.org/fhir/sid/icd-10-cm",
                                "code": "I10",
                                "display": "Essential (primary) hypertension",
                            },
                        ],
                        "text": "Essential hypertension",
                    },
                    "subject": subject,
                    "encounter": ref(encounter),
                    "onsetDateTime": start.isoformat(),
                    "recordedDate": start.date().isoformat(),
                }
                out.append(condition)
                out.append(
                    {
                        "resourceType": "MedicationRequest",
                        "id": new_id(),
                        "status": "active",
                        "intent": "order",
                        "medicationCodeableConcept": {
                            "coding": [
                                {
                                    "system": "http://www.nlm.nih.gov/research/umls/rxnorm",
                                    "code": "314076",
                                    "display": "lisinopril 10 MG Oral Tablet",
                                }
                            ]
                        },
                        "subject": subject,
                        "encounter": ref(encounter),
                        "authoredOn": start.isoformat(),
                        "requester": ref(doctor),
                        "reasonReference": [ref(condition)],
                        "dosageInstruction": [{"text": "Take 1 tablet by mouth once daily"}],
                    }
                )

            if i == len(days_ago) - 1:  # a progress note for the latest visit
                text = (
                    "Follow-up for essential hypertension. The patient takes lisinopril 10 mg "
                    f"daily without side effects. Blood pressure today {systolic}/{diastolic} "
                    "mmHg. Plan: continue lisinopril, recheck in six months."
                )
                out.append(
                    {
                        "resourceType": "DocumentReference",
                        "id": new_id(),
                        "status": "current",
                        "type": {
                            "coding": [{"system": LOINC, "code": "11506-3", "display": "Progress note"}]
                        },
                        "subject": subject,
                        "date": (start + timedelta(minutes=30)).isoformat(),
                        "author": [ref(doctor)],
                        "content": [
                            {
                                "attachment": {
                                    "contentType": "text/plain",
                                    "data": base64.b64encode(text.encode()).decode(),
                                }
                            }
                        ],
                        "context": {
                            "encounter": [ref(encounter)],
                            "related": [ref(condition) | {"display": "essential hypertension"}],
                        },
                    }
                )
            systolic -= rng.randint(6, 10)
            diastolic -= rng.randint(3, 6)
    return out
