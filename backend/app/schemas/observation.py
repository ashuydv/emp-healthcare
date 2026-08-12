import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.observation import VitalType


class ObservationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    vital_type: VitalType
    value: float
    unit: str | None
    effective_datetime: datetime | None


class VitalsSeries(BaseModel):
    """Observations grouped by vital type, ordered chronologically — the
    shape the frontend trend chart consumes directly."""

    vital_type: VitalType
    unit: str | None
    points: list[ObservationRead]
