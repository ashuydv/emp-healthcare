"""Seeds local Postgres with a handful of sandbox patients on first run.

Run via `python -m app.scripts.seed` (this is what docker-compose's backend
command does automatically before starting uvicorn). Safe to re-run: the
sync service upserts by FHIR id rather than duplicating rows.
"""

import asyncio

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import configure_logging, get_logger
from app.models.patient import Patient
from app.services.care_gap_service import evaluate_and_persist_care_gaps
from app.services.sync_service import sync_patient_roster

settings = get_settings()
configure_logging(settings.environment)
logger = get_logger(__name__)


async def main() -> None:
    db = SessionLocal()
    try:
        existing_count = db.query(Patient).count()
        if existing_count > 0:
            logger.info("seed.skipped_already_populated", existing_patient_count=existing_count)
            return

        logger.info("seed.starting", target_patient_count=settings.fhir_sync_patient_count)
        patients = await sync_patient_roster(db, count=settings.fhir_sync_patient_count)

        for patient in patients:
            evaluate_and_persist_care_gaps(db, patient)

        logger.info("seed.complete", patient_count=len(patients))
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
