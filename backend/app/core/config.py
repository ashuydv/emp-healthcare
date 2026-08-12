from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central app configuration, loaded from environment variables / .env.

    Kept as a single source of truth so nothing reaches for `os.environ`
    directly elsewhere in the codebase.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Database ---
    database_url: str = "postgresql+psycopg2://vitals_user:vitals_pass@localhost:5432/vitals_db"

    # --- FHIR sandbox ---
    # HAPI FHIR public R4 test server. Chosen over the SMART Health IT
    # launcher sandbox because it is a stable, always-on public server with a
    # much larger and more consistently populated Patient/Observation/
    # Condition dataset, which makes pagination and defensive-parsing code
    # paths easy to exercise reliably in a demo/CI context.
    fhir_base_url: str = "https://hapi.fhir.org/baseR4"
    fhir_sync_patient_count: int = 15
    fhir_request_timeout_seconds: float = 15.0

    # --- Simplified SMART-on-FHIR-shaped auth (see app/core/security.py) ---
    smart_client_id: str = "demo-vitals-dashboard"
    smart_token_endpoint: str = "https://hapi.fhir.org/oauth/token"
    smart_scopes: str = "patient/*.read launch/patient openid fhirUser"
    jwt_secret_key: str = "dev-only-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    # --- App ---
    environment: str = "development"
    cors_origins: list[str] = ["http://localhost:5173"]

    # --- Care gap rule thresholds (tunable clinical parameters) ---
    care_gap_bp_stale_days: int = 180
    care_gap_a1c_high_threshold: float = 9.0
    care_gap_a1c_followup_days: int = 90


@lru_cache
def get_settings() -> Settings:
    return Settings()
