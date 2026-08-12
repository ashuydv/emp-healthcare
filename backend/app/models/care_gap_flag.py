import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class CareGapSeverity(str, enum.Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class CareGapFlag(Base):
    """Persisted output of a care-gap rule evaluation for a patient.

    Rows are recomputed (delete + reinsert) each time care-gap rules are
    evaluated for a patient, rather than incrementally patched — the rules
    are cheap pure functions over already-synced data, so recomputation is
    simpler and avoids stale-flag bugs.
    """

    __tablename__ = "care_gap_flags"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id"), nullable=False)

    rule_id: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    explanation: Mapped[str] = mapped_column(String, nullable=False)
    severity: Mapped[CareGapSeverity] = mapped_column(Enum(CareGapSeverity), nullable=False)

    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    patient: Mapped["Patient"] = relationship(back_populates="care_gap_flags")
