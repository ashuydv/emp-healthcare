from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import AuthenticatedUser, require_scope
from app.schemas.patient import PatientSummary
from app.services.care_gap_service import evaluate_and_persist_care_gaps
from app.services.sync_service import sync_patient_roster

router = APIRouter(prefix="/sync", tags=["sync"])
settings = get_settings()


@router.post("/patients", response_model=list[PatientSummary])
async def sync_patients(
    db: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_scope("patient/*.read")),
) -> list[PatientSummary]:
    """Pulls a fresh roster of patients (plus their vitals/conditions) from
    the FHIR sandbox into local Postgres, then recomputes care-gap flags
    for each. This is the same operation the seed script runs on first
    startup, exposed as an endpoint so a re-sync can be triggered without
    a shell into the container."""
    patients = await sync_patient_roster(db, count=settings.fhir_sync_patient_count)
    for patient in patients:
        evaluate_and_persist_care_gaps(db, patient)
    return patients
