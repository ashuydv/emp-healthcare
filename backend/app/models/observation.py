import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class VitalType(str, enum.Enum):
    """Normalized vital categories we extract from FHIR Observations.

    FHIR identifies these via LOINC codes on `Observation.code.coding`;
    see `fhir_client.py` for the LOINC -> VitalType mapping.
    """

    BLOOD_PRESSURE_SYSTOLIC = "blood_pressure_systolic"
    BLOOD_PRESSURE_DIASTOLIC = "blood_pressure_diastolic"
    A1C = "a1c"
    WEIGHT = "weight"


class Observation(Base):
    """Normalized, locally-persisted subset of a FHIR Observation resource.

    One row per (patient, vital sign, point in time) — a blood pressure
    panel from FHIR (systolic + diastolic as `component`s on one
    Observation) is split into two rows here so each vital type has a
    uniform single-value time series for charting and rule evaluation.
    """

    __tablename__ = "observations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    fhir_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id"), nullable=False)

    vital_type: Mapped[VitalType] = mapped_column(Enum(VitalType), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str | None] = mapped_column(String, nullable=True)
    effective_datetime: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    last_synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    patient: Mapped["Patient"] = relationship(back_populates="observations")
