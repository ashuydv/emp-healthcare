import { Route, Routes } from "react-router-dom";
import { PatientDetailPage } from "./pages/PatientDetailPage";
import { PatientListPage } from "./pages/PatientListPage";

export function App() {
  return (
    <div className="app-shell">
      <header className="app-header">
        <div>
          <h1>Patient Vitals &amp; Care Gap Dashboard</h1>
          <div className="subtitle">Synthetic sandbox data via FHIR — not real patient information</div>
        </div>
      </header>
      <main className="app-main">
        <Routes>
          <Route path="/" element={<PatientListPage />} />
          <Route path="/patients/:patientId" element={<PatientDetailPage />} />
        </Routes>
      </main>
    </div>
  );
}
