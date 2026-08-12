import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Condition(Base):
    """Normalized, locally-persisted subset of a FHIR Condition resource."""

    __tablename__ = "conditions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    fhir_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.id"), nullable=False)

    code_text: Mapped[str | None] = mapped_column(String, nullable=True)
    code_system_code: Mapped[str | None] = mapped_column(String, nullable=True)
    clinical_status: Mapped[str | None] = mapped_column(String, nullable=True)
    onset_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    last_synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    patient: Mapped["Patient"] = relationship(back_populates="conditions")
