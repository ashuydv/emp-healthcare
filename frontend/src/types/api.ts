/**
 * Hand-written types mirroring the backend's Pydantic response schemas
 * (backend/app/schemas/*.py). Kept in sync manually for this project's
 * scope; see README for how this would be swapped for OpenAPI-generated
 * types in a larger codebase.
 */

export type VitalType = "blood_pressure_systolic" | "blood_pressure_diastolic" | "a1c" | "weight";

export type CareGapSeverity = "info" | "warning" | "critical";

export interface PatientSummary {
  id: string;
  fhir_id: string;
  full_name: string;
  gender: string | null;
  birth_date: string | null;
}

export interface PatientDetail {
  id: string;
  fhir_id: string;
  given_name: string | null;
  family_name: string | null;
  full_name: string;
  gender: string | null;
  birth_date: string | null;
  last_synced_at: string;
}

export interface ConditionRead {
  id: string;
  code_text: string | null;
  clinical_status: string | null;
  onset_date: string | null;
}

export interface ObservationRead {
  id: string;
  vital_type: VitalType;
  value: number;
  unit: string | null;
  effective_datetime: string | null;
}

export interface VitalsSeries {
  vital_type: VitalType;
  unit: string | null;
  points: ObservationRead[];
}

export interface CareGapFlagRead {
  id: string;
  patient_id: string;
  rule_id: string;
  title: string;
  explanation: string;
  severity: CareGapSeverity;
  evaluated_at: string;
}

export interface PatientCareGapSummary {
  patient_id: string;
  flags: CareGapFlagRead[];
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  scope: string;
}
