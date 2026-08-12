"""Syncs patients + their Observations/Conditions from the FHIR sandbox
into local Postgres. This is the "cache/sync, don't live-proxy" boundary:
API routes read from Postgres only; this module is the sole writer.

Sync strategy: upsert by `fhir_id`. Observations and Conditions are
replaced wholesale per patient on each sync (delete then bulk-insert)
rather than diffed field-by-field — sandbox data doesn't need incremental
sync semantics, and this keeps the logic simple and idempotent.
"""

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.models.condition import Condition
from app.models.observation import Observation
from app.models.patient import Patient
from app.services.fhir_client import FHIRClient

logger = get_logger(__name__)


async def sync_patient_roster(db: Session, count: int) -> list[Patient]:
    client = FHIRClient()
    parsed_patients = await client.search_patients(count=count)

    synced: list[Patient] = []
    for parsed in parsed_patients:
        patient = db.query(Patient).filter(Patient.fhir_id == parsed.fhir_id).first()
        if patient is None:
            patient = Patient(fhir_id=parsed.fhir_id)
            db.add(patient)

        patient.given_name = parsed.given_name
        patient.family_name = parsed.family_name
        patient.gender = parsed.gender
        patient.birth_date = parsed.birth_date

        db.flush()
        await _sync_patient_clinical_data(db, client, patient)
        synced.append(patient)

    db.commit()
    logger.info("sync.roster_complete", patient_count=len(synced))
    return synced


async def sync_single_patient(db: Session, patient: Patient) -> Patient:
    client = FHIRClient()
    await _sync_patient_clinical_data(db, client, patient)
    db.commit()
    return patient


async def _sync_patient_clinical_data(db: Session, client: FHIRClient, patient: Patient) -> None:
    observations = await client.get_observations_for_patient(patient.fhir_id)
    conditions = await client.get_conditions_for_patient(patient.fhir_id)

    db.query(Observation).filter(Observation.patient_id == patient.id).delete()
    db.query(Condition).filter(Condition.patient_id == patient.id).delete()

    for obs in observations:
        db.add(
            Observation(
                fhir_id=obs.fhir_id,
                patient_id=patient.id,
                vital_type=obs.vital_type,
                value=obs.value,
                unit=obs.unit,
                effective_datetime=obs.effective_datetime,
            )
        )

    for cond in conditions:
        db.add(
            Condition(
                fhir_id=cond.fhir_id,
                patient_id=patient.id,
                code_text=cond.code_text,
                code_system_code=cond.code_system_code,
                clinical_status=cond.clinical_status,
                onset_date=cond.onset_date,
            )
        )

    db.flush()
    logger.info(
        "sync.patient_clinical_data_complete",
        patient_fhir_id=patient.fhir_id,
        observation_count=len(observations),
        condition_count=len(conditions),
    )
