import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class PatientSummary(BaseModel):
    """Lightweight shape for patient list views."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    fhir_id: str
    full_name: str
    gender: str | None
    birth_date: date | None


class PatientDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    fhir_id: str
    given_name: str | None
    family_name: str | None
    full_name: str
    gender: str | None
    birth_date: date | None
    last_synced_at: datetime
