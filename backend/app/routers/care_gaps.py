import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import AuthenticatedUser, require_scope
from app.models.care_gap_flag import CareGapFlag
from app.models.patient import Patient
from app.schemas.care_gap import CareGapFlagRead, PatientCareGapSummary
from app.services.care_gap_service import evaluate_and_persist_care_gaps

router = APIRouter(prefix="/care-gaps", tags=["care-gaps"])


@router.get("", response_model=list[PatientCareGapSummary])
def list_all_care_gaps(
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_scope("patient/*.read")),
) -> list[PatientCareGapSummary]:
    """Care-gap flags for every synced patient, used by the patient list
    view to render alert badges without an N+1 request per patient."""
    patients = db.query(Patient).all()
    flags = db.query(CareGapFlag).all()

    flags_by_patient: dict[uuid.UUID, list[CareGapFlag]] = {}
    for flag in flags:
        flags_by_patient.setdefault(flag.patient_id, []).append(flag)

    return [
        PatientCareGapSummary(
            patient_id=patient.id,
            flags=[CareGapFlagRead.model_validate(f) for f in flags_by_patient.get(patient.id, [])],
        )
        for patient in patients
    ]


@router.get("/{patient_id}", response_model=list[CareGapFlagRead])
def get_patient_care_gaps(
    patient_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_scope("patient/*.read")),
) -> list[CareGapFlag]:
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return db.query(CareGapFlag).filter(CareGapFlag.patient_id == patient_id).all()


@router.post("/{patient_id}/evaluate", response_model=list[CareGapFlagRead])
def evaluate_patient_care_gaps(
    patient_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_scope("patient/*.read")),
) -> list[CareGapFlag]:
    """Re-runs care-gap rules for one patient against their currently
    synced observations and persists the refreshed flags."""
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return evaluate_and_persist_care_gaps(db, patient)
