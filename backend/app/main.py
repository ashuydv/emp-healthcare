from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.routers import auth, care_gaps, observations, patients, sync

settings = get_settings()
configure_logging(settings.environment)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("app.startup", environment=settings.environment, fhir_base_url=settings.fhir_base_url)
    yield


app = FastAPI(
    title="Patient Vitals & Care Gap Dashboard API",
    description=(
        "Clinician-facing API that syncs Patient/Observation/Condition data "
        "from a FHIR sandbox into local Postgres and surfaces computed "
        "care-gap alerts. See /README.md for architecture notes."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(patients.router)
app.include_router(observations.router)
app.include_router(care_gaps.router)
app.include_router(sync.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
