import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import { CareGapBadgeRow } from "../components/CareGapBadge";
import { useCareGapsByPatient } from "../hooks/useCareGapsByPatient";
import type { PatientSummary } from "../types/api";

export function PatientListPage() {
  const navigate = useNavigate();
  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);

  const { byPatientId: careGapsByPatientId } = useCareGapsByPatient();

  function loadPatients(searchTerm?: string) {
    setLoading(true);
    setError(null);
    api
      .listPatients(searchTerm || undefined)
      .then(setPatients)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Failed to load patients"))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    loadPatients();
  }, []);

  useEffect(() => {
    const timeout = setTimeout(() => loadPatients(search), 250);
    return () => clearTimeout(timeout);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search]);

  async function handleSync() {
    setSyncing(true);
    setError(null);
    try {
      await api.syncPatients();
      loadPatients(search);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sync failed");
    } finally {
      setSyncing(false);
    }
  }

  return (
    <div>
      <div className="list-toolbar">
        <input
          className="search-input"
          placeholder="Search patients by name…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <button className="button secondary" onClick={handleSync} disabled={syncing}>
          {syncing ? "Syncing…" : "Sync from FHIR"}
        </button>
      </div>

      {error && <div className="status-banner error">{error}</div>}

      <div className="card">
        {loading ? (
          <p className="empty-state">Loading patients…</p>
        ) : patients.length === 0 ? (
          <p className="empty-state">
            No patients synced yet. Click "Sync from FHIR" to pull sandbox patients.
          </p>
        ) : (
          <table className="patient-table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Gender</th>
                <th>Date of birth</th>
                <th>Care gaps</th>
              </tr>
            </thead>
            <tbody>
              {patients.map((patient) => (
                <tr
                  key={patient.id}
                  className="clickable"
                  onClick={() => navigate(`/patients/${patient.id}`)}
                >
                  <td>{patient.full_name}</td>
                  <td>{patient.gender ?? "—"}</td>
                  <td>{patient.birth_date ?? "—"}</td>
                  <td>
                    <CareGapBadgeRow flags={careGapsByPatientId.get(patient.id)?.flags ?? []} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
