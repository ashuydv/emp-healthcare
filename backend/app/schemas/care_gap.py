import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.care_gap_flag import CareGapSeverity


class CareGapFlagRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    patient_id: uuid.UUID
    rule_id: str
    title: str
    explanation: str
    severity: CareGapSeverity
    evaluated_at: datetime


class PatientCareGapSummary(BaseModel):
    """Care-gap flags for one patient, used by the patient list to render
    alert badge counts without a second round-trip per patient."""

    patient_id: uuid.UUID
    flags: list[CareGapFlagRead]
