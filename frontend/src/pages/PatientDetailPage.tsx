import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { CareGapList } from "../components/CareGapList";
import { VitalsTrendChart } from "../components/VitalsTrendChart";
import type { CareGapFlagRead, ConditionRead, PatientDetail, VitalsSeries } from "../types/api";

export function PatientDetailPage() {
  const { patientId } = useParams<{ patientId: string }>();
  const [patient, setPatient] = useState<PatientDetail | null>(null);
  const [vitals, setVitals] = useState<VitalsSeries[]>([]);
  const [conditions, setConditions] = useState<ConditionRead[]>([]);
  const [careGaps, setCareGaps] = useState<CareGapFlagRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!patientId) return;
    setLoading(true);
    setError(null);

    Promise.all([
      api.getPatient(patientId),
      api.getPatientVitals(patientId),
      api.getPatientConditions(patientId),
      api.getPatientCareGaps(patientId),
    ])
      .then(([patientData, vitalsData, conditionsData, careGapsData]) => {
        setPatient(patientData);
        setVitals(vitalsData);
        setConditions(conditionsData);
        setCareGaps(careGapsData);
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load patient"))
      .finally(() => setLoading(false));
  }, [patientId]);

  if (loading) return <p className="empty-state">Loading patient…</p>;
  if (error) return <div className="status-banner error">{error}</div>;
  if (!patient) return <p className="empty-state">Patient not found.</p>;

  return (
    <div>
      <Link className="back-link" to="/">
        ← Back to patient list
      </Link>

      <div className="card">
        <div className="patient-header">
          <div>
            <h2>{patient.full_name}</h2>
            <div className="patient-meta">
              {patient.gender ?? "Unknown gender"} · DOB {patient.birth_date ?? "unknown"} · FHIR ID{" "}
              {patient.fhir_id}
            </div>
          </div>
        </div>
      </div>

      <div className="detail-grid">
        <div className="card">
          <div className="section-title">Care Gap Alerts</div>
          <CareGapList flags={careGaps} />
        </div>

        <div className="card">
          <div className="section-title">Conditions</div>
          {conditions.length === 0 ? (
            <p className="empty-state">No conditions on record.</p>
          ) : (
            <ul className="condition-list">
              {conditions.map((c) => (
                <li key={c.id}>
                  <span>{c.code_text ?? "Unspecified condition"}</span>
                  <span className="condition-status">{c.clinical_status ?? "—"}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <div className="card" style={{ marginTop: 16 }}>
        <div className="section-title">Vitals Trend</div>
        <VitalsTrendChart series={vitals} />
      </div>
    </div>
  );
}
