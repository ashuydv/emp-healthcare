from app.models.observation import VitalType
from app.services.fhir_client import _parse_condition, _parse_observation, _parse_patient


class TestParsePatient:
    def test_parses_well_formed_patient(self):
        resource = {
            "id": "123",
            "name": [{"use": "official", "given": ["Jane"], "family": "Doe"}],
            "gender": "female",
            "birthDate": "1980-05-12",
        }

        parsed = _parse_patient(resource)

        assert parsed.fhir_id == "123"
        assert parsed.given_name == "Jane"
        assert parsed.family_name == "Doe"
        assert parsed.gender == "female"
        assert parsed.birth_date.isoformat() == "1980-05-12"

    def test_returns_none_when_id_missing(self):
        assert _parse_patient({"name": [{"family": "Doe"}]}) is None

    def test_handles_missing_name_and_birthdate_gracefully(self):
        parsed = _parse_patient({"id": "456"})

        assert parsed.fhir_id == "456"
        assert parsed.given_name is None
        assert parsed.birth_date is None

    def test_falls_back_to_first_name_entry_when_no_official_use(self):
        resource = {"id": "789", "name": [{"given": ["Sam"], "family": "Lee"}]}

        parsed = _parse_patient(resource)

        assert parsed.given_name == "Sam"


class TestParseObservation:
    def test_parses_single_value_observation(self):
        resource = {
            "id": "obs-1",
            "subject": {"reference": "Patient/123"},
            "effectiveDateTime": "2026-01-15T10:00:00Z",
            "code": {"coding": [{"code": "4548-4"}]},
            "valueQuantity": {"value": 8.4, "unit": "%"},
        }

        results = _parse_observation(resource)

        assert len(results) == 1
        assert results[0].vital_type == VitalType.A1C
        assert results[0].value == 8.4
        assert results[0].patient_fhir_id == "123"

    def test_splits_blood_pressure_panel_into_two_readings(self):
        resource = {
            "id": "obs-2",
            "subject": {"reference": "Patient/123"},
            "effectiveDateTime": "2026-01-15T10:00:00Z",
            "code": {"coding": [{"code": "85354-9"}]},
            "component": [
                {"code": {"coding": [{"code": "8480-6"}]}, "valueQuantity": {"value": 128, "unit": "mmHg"}},
                {"code": {"coding": [{"code": "8462-4"}]}, "valueQuantity": {"value": 82, "unit": "mmHg"}},
            ],
        }

        results = _parse_observation(resource)

        vital_types = {r.vital_type for r in results}
        assert vital_types == {VitalType.BLOOD_PRESSURE_SYSTOLIC, VitalType.BLOOD_PRESSURE_DIASTOLIC}

    def test_skips_observation_with_unrecognized_loinc_code(self):
        resource = {
            "id": "obs-3",
            "subject": {"reference": "Patient/123"},
            "code": {"coding": [{"code": "99999-9"}]},
            "valueQuantity": {"value": 1},
        }

        assert _parse_observation(resource) == []

    def test_skips_observation_missing_value_quantity(self):
        resource = {
            "id": "obs-4",
            "subject": {"reference": "Patient/123"},
            "code": {"coding": [{"code": "4548-4"}]},
        }

        assert _parse_observation(resource) == []

    def test_skips_observation_missing_subject_reference(self):
        resource = {
            "id": "obs-5",
            "code": {"coding": [{"code": "4548-4"}]},
            "valueQuantity": {"value": 7.0},
        }

        assert _parse_observation(resource) == []


class TestParseCondition:
    def test_parses_well_formed_condition(self):
        resource = {
            "id": "cond-1",
            "subject": {"reference": "Patient/123"},
            "code": {"text": "Type 2 diabetes mellitus", "coding": [{"code": "E11.9"}]},
            "clinicalStatus": {"coding": [{"code": "active"}]},
            "onsetDateTime": "2020-03-01",
        }

        parsed = _parse_condition(resource)

        assert parsed.code_text == "Type 2 diabetes mellitus"
        assert parsed.clinical_status == "active"
        assert parsed.onset_date.isoformat() == "2020-03-01"

    def test_falls_back_to_coding_display_when_text_missing(self):
        resource = {
            "id": "cond-2",
            "subject": {"reference": "Patient/123"},
            "code": {"coding": [{"code": "I10", "display": "Essential hypertension"}]},
        }

        parsed = _parse_condition(resource)

        assert parsed.code_text == "Essential hypertension"

    def test_returns_none_when_subject_missing(self):
        resource = {"id": "cond-3", "code": {"text": "Something"}}

        assert _parse_condition(resource) is None
