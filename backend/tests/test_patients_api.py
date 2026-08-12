from datetime import date
from unittest.mock import AsyncMock, patch

from app.models.patient import Patient
from app.services.fhir_models import ParsedPatient


def _make_patient(db_session, fhir_id="pt-1", given="Jane", family="Doe"):
    patient = Patient(fhir_id=fhir_id, given_name=given, family_name=family, gender="female")
    db_session.add(patient)
    db_session.commit()
    db_session.refresh(patient)
    return patient


class TestListPatients:
    def test_returns_empty_list_when_no_patients_synced(self, client):
        response = client.get("/patients")

        assert response.status_code == 200
        assert response.json() == []

    def test_returns_synced_patients(self, client, db_session):
        _make_patient(db_session)

        response = client.get("/patients")

        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["full_name"] == "Jane Doe"

    def test_search_filters_by_name(self, client, db_session):
        _make_patient(db_session, fhir_id="pt-1", given="Jane", family="Doe")
        _make_patient(db_session, fhir_id="pt-2", given="John", family="Smith")

        response = client.get("/patients", params={"search": "Doe"})

        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["full_name"] == "Jane Doe"


class TestGetPatientDetail:
    def test_returns_404_for_unknown_patient(self, client):
        import uuid

        response = client.get(f"/patients/{uuid.uuid4()}")

        assert response.status_code == 404

    def test_returns_patient_detail(self, client, db_session):
        patient = _make_patient(db_session)

        response = client.get(f"/patients/{patient.id}")

        assert response.status_code == 200
        assert response.json()["fhir_id"] == "pt-1"


class TestSyncPatientsWithMockedFhirClient:
    @patch("app.services.sync_service.FHIRClient")
    def test_sync_endpoint_persists_patients_from_mocked_fhir_response(
        self, mock_fhir_client_cls, client, db_session
    ):
        mock_client = AsyncMock()
        mock_client.search_patients.return_value = [
            ParsedPatient(fhir_id="hapi-1", given_name="Alex", family_name="Rivera", gender="male", birth_date=date(1975, 6, 1))
        ]
        mock_client.get_observations_for_patient.return_value = []
        mock_client.get_conditions_for_patient.return_value = []
        mock_fhir_client_cls.return_value = mock_client

        response = client.post("/sync/patients")

        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["full_name"] == "Alex Rivera"

        persisted = db_session.query(Patient).filter(Patient.fhir_id == "hapi-1").first()
        assert persisted is not None
