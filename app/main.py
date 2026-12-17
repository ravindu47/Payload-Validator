"""FastAPI application entrypoint for the FHIR JSON Payload Validator Microservice."""

from typing import Any

from fastapi import Body, FastAPI, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.validators import ValidationResult, validate_observation, validate_patient


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str
    service: str


app = FastAPI(
    title="FHIR JSON Payload Validator Microservice",
    description=(
        "Lightweight healthcare microservice for validating simplified FHIR Patient "
        "and Observation JSON payloads prior to downstream clinical processing."
    ),
    version="1.0.0",
)

PATIENT_EXAMPLE: dict[str, Any] = {
    "resourceType": "Patient",
    "id": "pat-1001",
    "name": "Ada Lovelace",
    "birthDate": "1990-05-12",
    "gender": "female",
}

OBSERVATION_EXAMPLE: dict[str, Any] = {
    "resourceType": "Observation",
    "patientId": "pat-1001",
    "code": "heart-rate",
    "value": 72,
    "unit": "bpm",
}


def _validation_response(result: ValidationResult) -> JSONResponse:
    """Return HTTP 200 for valid payloads and HTTP 400 when validation errors exist."""
    status_code = status.HTTP_200_OK if result.valid else status.HTTP_400_BAD_REQUEST
    return JSONResponse(status_code=status_code, content=result.model_dump())


@app.get(
    "/health",
    response_model=HealthResponse,
    tags=["Operations"],
    summary="Service health check",
)
def health_check() -> HealthResponse:
    """Return service liveness status for container and load-balancer probes."""
    return HealthResponse(status="ok", service="fhir-payload-validator")


@app.post(
    "/validate/patient",
    response_model=ValidationResult,
    responses={
        status.HTTP_200_OK: {
            "model": ValidationResult,
            "description": "Patient payload is valid.",
        },
        status.HTTP_400_BAD_REQUEST: {
            "model": ValidationResult,
            "description": "Patient payload failed clinical/schema validation.",
        },
    },
    tags=["Validation"],
    summary="Validate a simplified FHIR Patient payload",
)
def validate_patient_endpoint(
    payload: dict[str, Any] = Body(..., examples=[PATIENT_EXAMPLE]),
) -> JSONResponse:
    """Validate an incoming simplified FHIR Patient resource."""
    result = validate_patient(payload)
    return _validation_response(result)


@app.post(
    "/validate/observation",
    response_model=ValidationResult,
    responses={
        status.HTTP_200_OK: {
            "model": ValidationResult,
            "description": "Observation payload is valid.",
        },
        status.HTTP_400_BAD_REQUEST: {
            "model": ValidationResult,
            "description": "Observation payload failed clinical/schema validation.",
        },
    },
    tags=["Validation"],
    summary="Validate a simplified FHIR Observation payload",
)
def validate_observation_endpoint(
    payload: dict[str, Any] = Body(..., examples=[OBSERVATION_EXAMPLE]),
) -> JSONResponse:
    """Validate an incoming simplified FHIR Observation resource."""
    result = validate_observation(payload)
    return _validation_response(result)
