"""Bridges the pure `care_gaps` rule functions to persisted state: loads a
patient's synced Observations from Postgres, runs the rules, and replaces
that patient's `CareGapFlag` rows with the fresh results."""

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models.care_gap_flag import CareGapFlag
from app.models.observation import Observation
from app.models.patient import Patient
from app.services.care_gaps import VitalReading, evaluate_all_rules

logger = get_logger(__name__)


def evaluate_and_persist_care_gaps(db: Session, patient: Patient) -> list[CareGapFlag]:
    observations = db.query(Observation).filter(Observation.patient_id == patient.id).all()
    readings = [
        VitalReading(
            vital_type=obs.vital_type,
            value=obs.value,
            effective_datetime=obs.effective_datetime,
        )
        for obs in observations
    ]

    results = evaluate_all_rules(readings)

    db.query(CareGapFlag).filter(CareGapFlag.patient_id == patient.id).delete()

    flags = [
        CareGapFlag(
            patient_id=patient.id,
            rule_id=result.rule_id,
            title=result.title,
            explanation=result.explanation,
            severity=result.severity,
        )
        for result in results
    ]
    db.add_all(flags)
    db.commit()

    logger.info("care_gaps.evaluated", patient_fhir_id=patient.fhir_id, flag_count=len(flags))
    return flags
