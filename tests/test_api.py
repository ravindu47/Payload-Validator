"""API integration tests using FastAPI's TestClient."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "fhir-payload-validator",
    }


def test_validate_patient_endpoint_valid_returns_200() -> None:
    payload = {
        "resourceType": "Patient",
        "id": "pat-1001",
        "name": "Ada Lovelace",
        "birthDate": "1990-05-12",
        "gender": "Female",
    }
    response = client.post("/validate/patient", json=payload)
    assert response.status_code == 200
    assert response.json() == {
        "valid": True,
        "resourceType": "Patient",
        "errors": [],
    }


def test_validate_patient_endpoint_invalid_returns_400() -> None:
    payload = {
        "resourceType": "Patient",
        "id": "",
        "name": "Future Patient",
        "birthDate": "2999-01-01",
        "gender": "invalid-gender",
    }
    response = client.post("/validate/patient", json=payload)
    assert response.status_code == 400
    body = response.json()
    assert body["valid"] is False
    assert body["resourceType"] == "Patient"
    assert len(body["errors"]) == 3


def test_validate_observation_endpoint_valid_returns_200() -> None:
    payload = {
        "resourceType": "Observation",
        "patientId": "pat-1001",
        "code": "systolic-bp",
        "value": 118,
        "unit": "mmHg",
    }
    response = client.post("/validate/observation", json=payload)
    assert response.status_code == 200
    assert response.json() == {
        "valid": True,
        "resourceType": "Observation",
        "errors": [],
    }


def test_validate_observation_endpoint_invalid_returns_400() -> None:
    payload = {
        "resourceType": "Observation",
        "patientId": "pat-1001",
        "code": "body-temperature",
        "value": 52.0,
        "unit": "F",
    }
    response = client.post("/validate/observation", json=payload)
    assert response.status_code == 400
    body = response.json()
    assert body["valid"] is False
    assert body["resourceType"] == "Observation"
    assert len(body["errors"]) == 2


def test_validate_observation_endpoint_unsupported_code_returns_400() -> None:
    payload = {
        "resourceType": "Observation",
        "patientId": "pat-1001",
        "code": "unknown-vital",
        "value": 10,
        "unit": "x",
    }
    response = client.post("/validate/observation", json=payload)
    assert response.status_code == 400
    body = response.json()
    assert body["valid"] is False
    assert body["resourceType"] == "Observation"
    assert any("Unsupported observation 'code'" in err for err in body["errors"])
