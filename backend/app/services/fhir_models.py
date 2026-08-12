"""Internal Pydantic models representing parsed-and-normalized FHIR data.

These are intentionally NOT the same as our SQLAlchemy models or our API
response schemas — they're the shape data takes right after being parsed
out of raw FHIR JSON, before it's persisted. Keeping this layer separate
means `fhir_client.py` has no knowledge of SQLAlchemy, and the sync job
(`sync_service.py`) is the only place that maps parsed-FHIR -> ORM rows.
"""

from datetime import date, datetime

from pydantic import BaseModel

from app.models.observation import VitalType


class ParsedPatient(BaseModel):
    fhir_id: str
    given_name: str | None = None
    family_name: str | None = None
    gender: str | None = None
    birth_date: date | None = None


class ParsedObservation(BaseModel):
    fhir_id: str
    patient_fhir_id: str
    vital_type: VitalType
    value: float
    unit: str | None = None
    effective_datetime: datetime | None = None


class ParsedCondition(BaseModel):
    fhir_id: str
    patient_fhir_id: str
    code_text: str | None = None
    code_system_code: str | None = None
    clinical_status: str | None = None
    onset_date: date | None = None
