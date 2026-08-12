import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import AuthenticatedUser, require_scope
from app.models.condition import Condition
from app.models.patient import Patient
from app.schemas.condition import ConditionRead
from app.schemas.patient import PatientDetail, PatientSummary

router = APIRouter(prefix="/patients", tags=["patients"])


@router.get("", response_model=list[PatientSummary])
def list_patients(
    search: str | None = None,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_scope("patient/*.read")),
) -> list[Patient]:
    query = db.query(Patient)
    if search:
        like = f"%{search}%"
        query = query.filter(or_(Patient.given_name.ilike(like), Patient.family_name.ilike(like)))
    return query.order_by(Patient.family_name).all()


@router.get("/{patient_id}", response_model=PatientDetail)
def get_patient(
    patient_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_scope("patient/*.read")),
) -> Patient:
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


@router.get("/{patient_id}/conditions", response_model=list[ConditionRead])
def get_patient_conditions(
    patient_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_scope("patient/*.read")),
) -> list[Condition]:
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if patient is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return db.query(Condition).filter(Condition.patient_id == patient_id).all()
