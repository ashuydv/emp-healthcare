"""Thin async client for a FHIR R4 server, plus parsing of the resource
types this dashboard cares about (Patient, Observation, Condition) into our
internal `ParsedX` Pydantic models.

Real-world FHIR data — especially on public test servers — is inconsistent:
fields are frequently missing, differently nested, or use unexpected coding
systems. Every parse function here is defensive: it extracts what it can
and returns `None` fields rather than raising, so one malformed resource in
a Bundle of hundreds doesn't take down a sync run. Resources we truly can't
make sense of (e.g. an Observation with no numeric value at all) are
skipped and logged, not force-fit into the schema.
"""

from datetime import date, datetime
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.observation import VitalType
from app.services.fhir_models import ParsedCondition, ParsedObservation, ParsedPatient

logger = get_logger(__name__)

# LOINC codes -> our normalized VitalType. FHIR Observations for vitals
# carry these under `code.coding[].code` (top-level) or, for blood
# pressure panels, under each `component[].code.coding[].code`.
_LOINC_BP_SYSTOLIC = "8480-6"
_LOINC_BP_DIASTOLIC = "8462-4"
_LOINC_A1C = "4548-4"
_LOINC_WEIGHT = "29463-7"
_LOINC_WEIGHT_ALT = "3141-9"

_LOINC_TO_VITAL_TYPE: dict[str, VitalType] = {
    _LOINC_BP_SYSTOLIC: VitalType.BLOOD_PRESSURE_SYSTOLIC,
    _LOINC_BP_DIASTOLIC: VitalType.BLOOD_PRESSURE_DIASTOLIC,
    _LOINC_A1C: VitalType.A1C,
    _LOINC_WEIGHT: VitalType.WEIGHT,
    _LOINC_WEIGHT_ALT: VitalType.WEIGHT,
}


class FHIRClientError(Exception):
    """Raised when the FHIR server is unreachable or returns a non-2xx
    response that we can't recover from (as opposed to a single malformed
    resource within an otherwise-valid Bundle, which we skip instead)."""


class FHIRClient:
    def __init__(self, base_url: str | None = None, timeout: float | None = None) -> None:
        settings = get_settings()
        self.base_url = (base_url or settings.fhir_base_url).rstrip("/")
        self.timeout = timeout or settings.fhir_request_timeout_seconds

    @retry(
        retry=retry_if_exception_type(httpx.TransportError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5, max=4),
        reraise=True,
    )
    async def _get(self, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(url, params=params, headers={"Accept": "application/fhir+json"})
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                logger.error("fhir_client.http_error", status_code=exc.response.status_code, url=url)
                raise FHIRClientError(f"FHIR server returned {exc.response.status_code} for {url}") from exc
            except httpx.TransportError as exc:
                logger.error("fhir_client.transport_error", url=url, error=str(exc))
                raise
            return response.json()

    async def _iter_bundle_pages(self, url: str, params: dict[str, Any] | None = None):
        """Yield every page of a FHIR search Bundle, following `link.relation
        == "next"` until exhausted. FHIR pagination is server-driven via
        opaque next-page URLs rather than simple offset params, so we can't
        just increment a page number."""
        next_url: str | None = url
        next_params: dict[str, Any] | None = params
        pages_fetched = 0
        max_pages = 20  # safety cap so a misbehaving server can't loop forever

        while next_url and pages_fetched < max_pages:
            bundle = await self._get(next_url, params=next_params)
            yield bundle
            pages_fetched += 1

            next_params = None  # the "next" link already encodes its own query params
            next_url = None
            for link in bundle.get("link", []):
                if link.get("relation") == "next":
                    next_url = link.get("url")
                    break

    async def search_patients(self, count: int, name: str | None = None) -> list[ParsedPatient]:
        params: dict[str, Any] = {"_count": count}
        if name:
            params["name"] = name

        patients: list[ParsedPatient] = []
        async for bundle in self._iter_bundle_pages(f"{self.base_url}/Patient", params):
            for entry in bundle.get("entry", []):
                resource = entry.get("resource", {})
                parsed = _parse_patient(resource)
                if parsed:
                    patients.append(parsed)
                if len(patients) >= count:
                    return patients
        return patients

    async def get_observations_for_patient(self, patient_fhir_id: str) -> list[ParsedObservation]:
        params = {"patient": patient_fhir_id, "category": "vital-signs", "_count": 100}
        observations: list[ParsedObservation] = []

        async for bundle in self._iter_bundle_pages(f"{self.base_url}/Observation", params):
            for entry in bundle.get("entry", []):
                resource = entry.get("resource", {})
                observations.extend(_parse_observation(resource))

        return observations

    async def get_conditions_for_patient(self, patient_fhir_id: str) -> list[ParsedCondition]:
        params = {"patient": patient_fhir_id, "_count": 50}
        conditions: list[ParsedCondition] = []

        async for bundle in self._iter_bundle_pages(f"{self.base_url}/Condition", params):
            for entry in bundle.get("entry", []):
                resource = entry.get("resource", {})
                parsed = _parse_condition(resource)
                if parsed:
                    conditions.append(parsed)

        return conditions


# --- Parsing helpers -------------------------------------------------------
#
# All of these take raw FHIR JSON dicts and return `None` (or an empty
# list) rather than raising when required data is missing, so a single
# malformed resource doesn't abort an entire sync run.


def _parse_patient(resource: dict[str, Any]) -> ParsedPatient | None:
    fhir_id = resource.get("id")
    if not fhir_id:
        return None

    given_name = family_name = None
    names = resource.get("name") or []
    if names:
        primary = next((n for n in names if n.get("use") == "official"), names[0])
        given_parts = primary.get("given") or []
        given_name = " ".join(given_parts) if given_parts else None
        family_name = primary.get("family")

    birth_date = _safe_parse_date(resource.get("birthDate"))

    return ParsedPatient(
        fhir_id=fhir_id,
        given_name=given_name,
        family_name=family_name,
        gender=resource.get("gender"),
        birth_date=birth_date,
    )


def _parse_observation(resource: dict[str, Any]) -> list[ParsedObservation]:
    fhir_id = resource.get("id")
    patient_ref = (resource.get("subject") or {}).get("reference", "")
    patient_fhir_id = patient_ref.split("/")[-1] if "/" in patient_ref else patient_ref

    if not fhir_id or not patient_fhir_id:
        return []

    effective_dt = _safe_parse_datetime(resource.get("effectiveDateTime"))

    results: list[ParsedObservation] = []

    # Blood pressure panels nest systolic/diastolic under `component`.
    components = resource.get("component")
    if components:
        for component in components:
            vital_type, value, unit = _extract_coded_value(component)
            if vital_type is not None and value is not None:
                results.append(
                    ParsedObservation(
                        fhir_id=f"{fhir_id}-{vital_type.value}",
                        patient_fhir_id=patient_fhir_id,
                        vital_type=vital_type,
                        value=value,
                        unit=unit,
                        effective_datetime=effective_dt,
                    )
                )
        return results

    # Otherwise a single-value Observation (A1c, weight, etc).
    vital_type, value, unit = _extract_coded_value(resource)
    if vital_type is not None and value is not None:
        results.append(
            ParsedObservation(
                fhir_id=fhir_id,
                patient_fhir_id=patient_fhir_id,
                vital_type=vital_type,
                value=value,
                unit=unit,
                effective_datetime=effective_dt,
            )
        )

    return results


def _extract_coded_value(node: dict[str, Any]) -> tuple[VitalType | None, float | None, str | None]:
    """Given an Observation or Observation.component, find a LOINC code we
    recognize and its `valueQuantity`. Returns (None, None, None) if the
    code is unrecognized or no numeric value is present."""
    codings = ((node.get("code") or {}).get("coding")) or []
    vital_type = None
    for coding in codings:
        code = coding.get("code")
        if code in _LOINC_TO_VITAL_TYPE:
            vital_type = _LOINC_TO_VITAL_TYPE[code]
            break

    if vital_type is None:
        return None, None, None

    value_quantity = node.get("valueQuantity")
    if not value_quantity or "value" not in value_quantity:
        logger.warning("fhir_client.observation_missing_value", vital_type=vital_type.value)
        return None, None, None

    return vital_type, value_quantity.get("value"), value_quantity.get("unit")


def _parse_condition(resource: dict[str, Any]) -> ParsedCondition | None:
    fhir_id = resource.get("id")
    patient_ref = (resource.get("subject") or {}).get("reference", "")
    patient_fhir_id = patient_ref.split("/")[-1] if "/" in patient_ref else patient_ref

    if not fhir_id or not patient_fhir_id:
        return None

    code_node = resource.get("code") or {}
    code_text = code_node.get("text")
    codings = code_node.get("coding") or []
    code_system_code = None
    if codings:
        code_system_code = codings[0].get("code")
        if not code_text:
            code_text = codings[0].get("display")

    clinical_status_node = resource.get("clinicalStatus") or {}
    clinical_status_codings = clinical_status_node.get("coding") or []
    clinical_status = clinical_status_codings[0].get("code") if clinical_status_codings else None

    onset_date = _safe_parse_date(resource.get("onsetDateTime"))

    return ParsedCondition(
        fhir_id=fhir_id,
        patient_fhir_id=patient_fhir_id,
        code_text=code_text,
        code_system_code=code_system_code,
        clinical_status=clinical_status,
        onset_date=onset_date,
    )


def _safe_parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _safe_parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        parsed_date = _safe_parse_date(value)
        return datetime.combine(parsed_date, datetime.min.time()) if parsed_date else None
