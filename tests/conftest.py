"""Shared fixtures: a known-good generator script that follows the v2 contract."""

from __future__ import annotations

import pytest

GOOD_GENERATOR = """
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import random
import uuid

from faker import Faker
from fhir.resources.R4B.codeableconcept import CodeableConcept
from fhir.resources.R4B.coding import Coding
from fhir.resources.R4B.encounter import Encounter
from fhir.resources.R4B.observation import Observation
from fhir.resources.R4B.patient import Patient
from fhir.resources.R4B.period import Period
from fhir.resources.R4B.quantity import Quantity
from fhir.resources.R4B.reference import Reference

ANCHOR = datetime(2025, 1, 1, tzinfo=timezone.utc)


def generate_resources(n: int = 3, seed: int = 0) -> list[dict]:
    rng = random.Random(seed)
    fake = Faker()
    fake.seed_instance(seed)

    def new_id() -> str:
        return str(uuid.UUID(int=rng.getrandbits(128), version=4))

    out = []
    for _ in range(n):
        pid, eid = new_id(), new_id()
        start = ANCHOR - timedelta(days=rng.randint(1, 300))
        out.append(Patient(
            id=pid,
            gender=rng.choice(["male", "female"]),
            name=[{"family": fake.last_name(), "given": [fake.first_name()]}],
            birthDate=date(rng.randint(1940, 2000), rng.randint(1, 12), rng.randint(1, 28)).isoformat(),
        ).model_dump(exclude_none=True, mode="json"))
        out.append(Encounter(
            id=eid,
            status="finished",
            class_fhir=Coding(system="http://terminology.hl7.org/CodeSystem/v3-ActCode", code="AMB"),
            subject=Reference(reference=f"Patient/{pid}"),
            period=Period(start=start.isoformat(), end=(start + timedelta(hours=1)).isoformat()),
        ).model_dump(exclude_none=True, mode="json"))
        out.append(Observation(
            id=new_id(),
            status="final",
            code=CodeableConcept(coding=[Coding(system="http://loinc.org", code="4548-4")]),
            subject=Reference(reference=f"Patient/{pid}"),
            encounter=Reference(reference=f"Encounter/{eid}"),
            effectiveDateTime=start.isoformat(),
            valueQuantity=Quantity(value=Decimal("7.1"), unit="%", system="http://unitsofmeasure.org", code="%"),
        ).model_dump(exclude_none=True, mode="json"))
    return out
"""


@pytest.fixture
def good_generator() -> str:
    return GOOD_GENERATOR
