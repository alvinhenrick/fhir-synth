"""Example generator: adults with type 2 diabetes and three HbA1c results over the past year.

    fhir-synth run examples/diabetes_a1c.py -n 20 --seed 1

Same n and seed give the same data: ids come from the seeded rng, dates from a fixed anchor.
Written by a coding agent from the request "5 patients with type 2 diabetes, each with 3 HbA1c
observations over the past year" (eval case t2dm-a1c).
"""

import random
import uuid
from datetime import UTC, datetime, timedelta

from faker import Faker
from fhir.resources.R4B.condition import Condition
from fhir.resources.R4B.observation import Observation
from fhir.resources.R4B.patient import Patient

ANCHOR = datetime(2025, 1, 1, tzinfo=UTC)


def generate_resources(n: int = 5, seed: int = 0) -> list[dict]:
    rng = random.Random(seed)
    fake = Faker()
    fake.seed_instance(seed)

    def new_id() -> str:
        return str(uuid.UUID(int=rng.getrandbits(128), version=4))

    resources: list[dict] = []
    for _ in range(n):
        gender = rng.choice(["male", "female"])
        given = fake.first_name_male() if gender == "male" else fake.first_name_female()
        family = fake.last_name()
        birth = (ANCHOR - timedelta(days=rng.randint(40 * 365, 80 * 365))).date()
        pid = new_id()
        patient = Patient(
            id=pid,
            gender=gender,
            birthDate=birth.isoformat(),
            name=[{"given": [given], "family": family}],
        )
        resources.append(patient.model_dump(exclude_none=True, mode="json"))

        onset = ANCHOR - timedelta(days=rng.randint(400, 3000))
        cond = Condition(
            id=new_id(),
            clinicalStatus={
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                        "code": "active",
                    }
                ]
            },
            verificationStatus={
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/condition-ver-status",
                        "code": "confirmed",
                    }
                ]
            },
            category=[
                {
                    "coding": [
                        {
                            "system": "http://terminology.hl7.org/CodeSystem/condition-category",
                            "code": "encounter-diagnosis",
                        }
                    ]
                }
            ],
            code={
                "coding": [
                    {
                        "system": "http://hl7.org/fhir/sid/icd-10-cm",
                        "code": "E11.9",
                        "display": "Type 2 diabetes mellitus without complications",
                    },
                    {
                        "system": "http://snomed.info/sct",
                        "code": "44054006",
                        "display": "Diabetes mellitus type 2",
                    },
                ],
                "text": "Type 2 diabetes mellitus",
            },
            subject={"reference": f"Patient/{pid}"},
            onsetDateTime=onset.isoformat(),
        )
        resources.append(cond.model_dump(exclude_none=True, mode="json"))

        value = rng.uniform(6.8, 10.5)
        for i in range(3):
            # roughly spaced across the past year, oldest first
            days_ago = 330 - i * 150 + rng.randint(-20, 20)
            when = ANCHOR - timedelta(days=days_ago)
            value = min(14.0, max(5.5, value + rng.uniform(-0.8, 0.5)))
            v = round(value, 1)
            interp = "H" if v > 5.7 else "N"
            obs = Observation(
                id=new_id(),
                status="final",
                category=[
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                "code": "laboratory",
                            }
                        ]
                    }
                ],
                code={
                    "coding": [
                        {
                            "system": "http://loinc.org",
                            "code": "4548-4",
                            "display": "Hemoglobin A1c/Hemoglobin.total in Blood",
                        }
                    ]
                },
                subject={"reference": f"Patient/{pid}"},
                effectiveDateTime=when.isoformat(),
                valueQuantity={
                    "value": v,
                    "unit": "%",
                    "system": "http://unitsofmeasure.org",
                    "code": "%",
                },
                interpretation=[
                    {
                        "coding": [
                            {
                                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                                "code": interp,
                            }
                        ]
                    }
                ],
                referenceRange=[
                    {
                        "high": {
                            "value": 5.7,
                            "unit": "%",
                            "system": "http://unitsofmeasure.org",
                            "code": "%",
                        },
                        "text": "<5.7 %",
                    }
                ],
            )
            resources.append(obs.model_dump(exclude_none=True, mode="json"))
    return resources
