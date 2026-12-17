"""Unit tests for modular FHIR validation rules in app.validators."""

from datetime import date, timedelta

import pytest

from app.validators import validate_observation, validate_patient


def _valid_patient() -> dict:
    return {
        "resourceType": "Patient",
        "id": "pat-001",
        "name": "Marie Curie",
        "birthDate": "1985-11-07",
        "gender": "female",
    }


def _valid_heart_rate() -> dict:
    return {
        "resourceType": "Observation",
        "patientId": "pat-001",
        "code": "heart-rate",
        "value": 72,
        "unit": "bpm",
    }


class TestValidatePatient:
    """Unit tests for Patient payload validation."""

    def test_valid_patient_passes(self) -> None:
        result = validate_patient(_valid_patient(), today=date(2026, 12, 17))
        assert result.valid is True
        assert result.resourceType == "Patient"
        assert result.errors == []

    @pytest.mark.parametrize(
        "gender", ["male", "female", "other", "unknown", "Female", "UNKNOWN"]
    )
    def test_valid_genders_including_case_normalization(self, gender: str) -> None:
        payload = _valid_patient()
        payload["gender"] = gender
        result = validate_patient(payload, today=date(2026, 12, 17))
        assert result.valid is True
        assert result.errors == []

    def test_birth_date_equal_to_today_is_valid(self) -> None:
        reference_today = date(2026, 12, 17)
        payload = _valid_patient()
        payload["birthDate"] = reference_today.isoformat()
        result = validate_patient(payload, today=reference_today)
        assert result.valid is True

    def test_invalid_resource_type_fails(self) -> None:
        payload = _valid_patient()
        payload["resourceType"] = "Practitioner"
        result = validate_patient(payload, today=date(2026, 12, 17))
        assert result.valid is False
        assert any("resourceType" in err for err in result.errors)

    @pytest.mark.parametrize("field", ["id", "name"])
    @pytest.mark.parametrize("bad_value", ["", "   ", None, 123])
    def test_empty_or_non_string_id_and_name_fail(
        self, field: str, bad_value: object
    ) -> None:
        payload = _valid_patient()
        payload[field] = bad_value
        result = validate_patient(payload, today=date(2026, 12, 17))
        assert result.valid is False
        assert any(field in err for err in result.errors)

    @pytest.mark.parametrize(
        "bad_date",
        [
            "1985/11/07",
            "1985-1-7",
            "07-11-1985",
            "not-a-date",
            "1990-02-30",
            None,
            19851107,
        ],
    )
    def test_invalid_birth_date_formats_and_calendar_dates_fail(
        self, bad_date: object
    ) -> None:
        payload = _valid_patient()
        payload["birthDate"] = bad_date
        result = validate_patient(payload, today=date(2026, 12, 17))
        assert result.valid is False
        assert any("birthDate" in err for err in result.errors)

    def test_future_birth_date_fails(self) -> None:
        reference_today = date(2026, 12, 17)
        payload = _valid_patient()
        payload["birthDate"] = (reference_today + timedelta(days=1)).isoformat()
        result = validate_patient(payload, today=reference_today)
        assert result.valid is False
        assert any("future" in err for err in result.errors)

    @pytest.mark.parametrize("bad_gender", ["", "   ", "nonbinary", "M", None, 1])
    def test_invalid_gender_fails(self, bad_gender: object) -> None:
        payload = _valid_patient()
        payload["gender"] = bad_gender
        result = validate_patient(payload, today=date(2026, 12, 17))
        assert result.valid is False
        assert any("gender" in err for err in result.errors)

    def test_multiple_errors_are_collected(self) -> None:
        result = validate_patient({"resourceType": "Wrong"}, today=date(2026, 12, 17))
        assert result.valid is False
        assert len(result.errors) >= 4


class TestValidateObservation:
    """Unit tests for Observation payload validation."""

    @pytest.mark.parametrize(
        ("code", "value", "unit"),
        [
            ("heart-rate", 20, "bpm"),
            ("heart-rate", 72, "bpm"),
            ("heart-rate", 250, "bpm"),
            ("systolic-bp", 50, "mmHg"),
            ("systolic-bp", 120, "mmHg"),
            ("systolic-bp", 300, "mmHg"),
            ("body-temperature", 30.0, "Cel"),
            ("body-temperature", 36.8, "C"),
            ("body-temperature", 45.0, "Cel"),
        ],
    )
    def test_valid_observations_pass(self, code: str, value: float, unit: str) -> None:
        payload = {
            "resourceType": "Observation",
            "patientId": "pat-001",
            "code": code,
            "value": value,
            "unit": unit,
        }
        result = validate_observation(payload)
        assert result.valid is True
        assert result.resourceType == "Observation"
        assert result.errors == []

    def test_invalid_resource_type_fails(self) -> None:
        payload = _valid_heart_rate()
        payload["resourceType"] = "Patient"
        result = validate_observation(payload)
        assert result.valid is False
        assert any("resourceType" in err for err in result.errors)

    @pytest.mark.parametrize("bad_patient_id", ["", "   ", None, 42])
    def test_invalid_patient_id_fails(self, bad_patient_id: object) -> None:
        payload = _valid_heart_rate()
        payload["patientId"] = bad_patient_id
        result = validate_observation(payload)
        assert result.valid is False
        assert any("patientId" in err for err in result.errors)

    def test_unsupported_code_fails(self) -> None:
        payload = _valid_heart_rate()
        payload["code"] = "blood-glucose"
        result = validate_observation(payload)
        assert result.valid is False
        assert any("Unsupported observation 'code'" in err for err in result.errors)

    @pytest.mark.parametrize(
        ("code", "value", "unit"),
        [
            ("heart-rate", 19, "bpm"),
            ("heart-rate", 251, "bpm"),
            ("systolic-bp", 49, "mmHg"),
            ("systolic-bp", 301, "mmHg"),
            ("body-temperature", 29.9, "Cel"),
            ("body-temperature", 45.1, "C"),
        ],
    )
    def test_out_of_range_vitals_fail(self, code: str, value: float, unit: str) -> None:
        payload = {
            "resourceType": "Observation",
            "patientId": "pat-001",
            "code": code,
            "value": value,
            "unit": unit,
        }
        result = validate_observation(payload)
        assert result.valid is False
        assert any("between" in err for err in result.errors)

    @pytest.mark.parametrize(
        ("code", "value", "bad_unit"),
        [
            ("heart-rate", 72, "mmHg"),
            ("systolic-bp", 120, "kPa"),
            ("body-temperature", 37.0, "F"),
        ],
    )
    def test_mismatched_units_fail(
        self, code: str, value: float, bad_unit: str
    ) -> None:
        payload = {
            "resourceType": "Observation",
            "patientId": "pat-001",
            "code": code,
            "value": value,
            "unit": bad_unit,
        }
        result = validate_observation(payload)
        assert result.valid is False
        assert any("'unit'" in err for err in result.errors)

    @pytest.mark.parametrize(
        "bad_value", ["72", True, False, None, float("nan"), float("inf")]
    )
    def test_non_numeric_or_non_finite_value_fails(self, bad_value: object) -> None:
        payload = _valid_heart_rate()
        payload["value"] = bad_value
        result = validate_observation(payload)
        assert result.valid is False
        assert any("'value'" in err for err in result.errors)
