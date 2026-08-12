import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import AuthenticatedUser, require_scope
from app.models.observation import Observation, VitalType
from app.models.patient import Patient
from app.schemas.observation import ObservationRead, VitalsSeries

router = APIRouter(prefix="/patients/{patient_id}/observations", tags=["observations"])


@router.get("", response_model=list[VitalsSeries])
def get_patient_vitals(
    patient_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_scope("patient/*.read")),
) -> list[VitalsSeries]:
    """Returns this patient's Observations grouped into per-vital-type time
    series, ordered chronologically — the shape the frontend trend chart
    consumes directly, one series per vital."""
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")

    observations = (
        db.query(Observation)
        .filter(Observation.patient_id == patient_id)
        .order_by(Observation.effective_datetime)
        .all()
    )

    series_by_type: dict[VitalType, list[Observation]] = {}
    for obs in observations:
        series_by_type.setdefault(obs.vital_type, []).append(obs)

    return [
        VitalsSeries(
            vital_type=vital_type,
            unit=points[0].unit if points else None,
            points=[ObservationRead.model_validate(p) for p in points],
        )
        for vital_type, points in series_by_type.items()
    ]
