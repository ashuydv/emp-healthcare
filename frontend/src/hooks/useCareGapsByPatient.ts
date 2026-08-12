import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { PatientCareGapSummary } from "../types/api";

export function useCareGapsByPatient() {
  const [byPatientId, setByPatientId] = useState<Map<string, PatientCareGapSummary>>(new Map());
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;

    api
      .listAllCareGaps()
      .then((summaries) => {
        if (cancelled) return;
        setByPatientId(new Map(summaries.map((s) => [s.patient_id, s])));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  return { byPatientId, loading };
}
