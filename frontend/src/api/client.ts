import type {
  CareGapFlagRead,
  ConditionRead,
  PatientCareGapSummary,
  PatientDetail,
  PatientSummary,
  TokenResponse,
  VitalsSeries,
} from "../types/api";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000";

const TOKEN_STORAGE_KEY = "vitals_dashboard_access_token";

/**
 * Demo-only token bootstrap: exchanges the hardcoded demo client
 * credentials for a bearer token and caches it in memory/localStorage.
 * A real SMART on FHIR app would never hold a client_secret in the
 * frontend — the launch flow (see backend/app/core/security.py) would
 * hand the app an authorization code to exchange server-side instead.
 */
async function ensureAccessToken(): Promise<string> {
  const cached = localStorage.getItem(TOKEN_STORAGE_KEY);
  if (cached) return cached;

  const response = await fetch(`${API_BASE_URL}/auth/token`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ client_id: "demo-vitals-dashboard", client_secret: "demo-secret" }),
  });

  if (!response.ok) {
    throw new Error("Failed to obtain access token");
  }

  const token: TokenResponse = await response.json();
  localStorage.setItem(TOKEN_STORAGE_KEY, token.access_token);
  return token.access_token;
}

class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = await ensureAccessToken();

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      ...(init?.headers ?? {}),
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
  });

  if (response.status === 401) {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    throw new ApiError(401, "Session expired, please retry");
  }

  if (!response.ok) {
    const body = await response.text();
    throw new ApiError(response.status, body || response.statusText);
  }

  return response.json() as Promise<T>;
}

export const api = {
  listPatients: (search?: string) => {
    const query = search ? `?search=${encodeURIComponent(search)}` : "";
    return request<PatientSummary[]>(`/patients${query}`);
  },

  getPatient: (patientId: string) => request<PatientDetail>(`/patients/${patientId}`),

  getPatientConditions: (patientId: string) =>
    request<ConditionRead[]>(`/patients/${patientId}/conditions`),

  getPatientVitals: (patientId: string) =>
    request<VitalsSeries[]>(`/patients/${patientId}/observations`),

  getPatientCareGaps: (patientId: string) =>
    request<CareGapFlagRead[]>(`/care-gaps/${patientId}`),

  listAllCareGaps: () => request<PatientCareGapSummary[]>("/care-gaps"),

  syncPatients: () => request<PatientSummary[]>("/sync/patients", { method: "POST" }),
};

export { ApiError };
