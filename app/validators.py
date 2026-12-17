"""Modular validation logic for simplified FHIR Patient and Observation payloads."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from pydantic import BaseModel

VALID_GENDERS: frozenset[str] = frozenset({"male", "female", "other", "unknown"})
DATE_PATTERN: re.Pattern[str] = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class ObservationRule:
    """Clinically reasonable numeric bounds and allowed units for an observation code."""

    min_value: float
    max_value: float
    allowed_units: tuple[str, ...]


OBSERVATION_RULES: dict[str, ObservationRule] = {
    "heart-rate": ObservationRule(
        min_value=20.0,
        max_value=250.0,
        allowed_units=("bpm",),
    ),
    "systolic-bp": ObservationRule(
        min_value=50.0,
        max_value=300.0,
        allowed_units=("mmHg",),
    ),
    "body-temperature": ObservationRule(
        min_value=30.0,
        max_value=45.0,
        allowed_units=("Cel", "C"),
    ),
}


class ValidationResult(BaseModel):
    """Structured validation outcome returned by validator functions and API endpoints."""

    valid: bool
    resourceType: str
    errors: list[str]


def _require_non_empty_str(
    payload: Mapping[str, Any],
    field: str,
    errors: list[str],
) -> str | None:
    """Verify that `field` is present and is a non-empty string."""
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        errors.append(f"'{field}' is required and must be a non-empty string.")
        return None
    return value.strip()


def _validate_resource_type(
    payload: Mapping[str, Any],
    expected_type: str,
    errors: list[str],
) -> None:
    """Verify that `resourceType` exactly matches the expected FHIR resource type."""
    resource_type = payload.get("resourceType")
    if resource_type != expected_type:
        errors.append(f"'resourceType' must equal '{expected_type}'.")


def _validate_birth_date(
    payload: Mapping[str, Any],
    errors: list[str],
    *,
    today: date | None = None,
) -> None:
    """Verify that `birthDate` is a valid YYYY-MM-DD date and is not in the future."""
    raw_date = payload.get("birthDate")
    if not isinstance(raw_date, str) or not DATE_PATTERN.match(raw_date):
        errors.append("'birthDate' is required and must be in 'YYYY-MM-DD' format.")
        return

    try:
        parsed_date = date.fromisoformat(raw_date)
    except ValueError:
        errors.append(f"'birthDate' is not a valid calendar date: '{raw_date}'.")
        return

    reference_today = today or date.today()
    if parsed_date > reference_today:
        errors.append("'birthDate' cannot be in the future.")


def _validate_gender(payload: Mapping[str, Any], errors: list[str]) -> None:
    """Verify that `gender` is one of the allowed FHIR administrative genders."""
    raw_gender = payload.get("gender")
    if not isinstance(raw_gender, str) or not raw_gender.strip():
        errors.append(
            "'gender' is required and must be one of: male, female, other, unknown."
        )
        return

    normalized_gender = raw_gender.strip().lower()
    if normalized_gender not in VALID_GENDERS:
        errors.append(
            f"'gender' must be one of {sorted(VALID_GENDERS)}, got '{raw_gender}'."
        )


def validate_patient(
    payload: Mapping[str, Any],
    *,
    today: date | None = None,
) -> ValidationResult:
    """Validate a simplified FHIR Patient JSON payload."""
    errors: list[str] = []

    _validate_resource_type(payload, "Patient", errors)
    _require_non_empty_str(payload, "id", errors)
    _require_non_empty_str(payload, "name", errors)
    _validate_birth_date(payload, errors, today=today)
    _validate_gender(payload, errors)

    return ValidationResult(
        valid=len(errors) == 0,
        resourceType="Patient",
        errors=errors,
    )


def _extract_numeric_value(
    payload: Mapping[str, Any],
    errors: list[str],
) -> float | None:
    """Extract and validate a finite numeric `value` (rejecting booleans and NaN/Inf)."""
    raw_value = payload.get("value")
    if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
        errors.append("'value' is required and must be a number.")
        return None

    numeric_value = float(raw_value)
    if not math.isfinite(numeric_value):
        errors.append("'value' must be a finite number.")
        return None
    return numeric_value


def validate_observation(payload: Mapping[str, Any]) -> ValidationResult:
    """Validate a simplified FHIR Observation JSON payload."""
    errors: list[str] = []

    _validate_resource_type(payload, "Observation", errors)
    _require_non_empty_str(payload, "patientId", errors)

    code = _require_non_empty_str(payload, "code", errors)
    numeric_value = _extract_numeric_value(payload, errors)
    unit = _require_non_empty_str(payload, "unit", errors)

    if code is not None:
        rule = OBSERVATION_RULES.get(code)
        if rule is None:
            supported = ", ".join(sorted(OBSERVATION_RULES))
            errors.append(
                f"Unsupported observation 'code': '{code}'. Supported codes: {supported}."
            )
        else:
            if numeric_value is not None and not (
                rule.min_value <= numeric_value <= rule.max_value
            ):
                errors.append(
                    f"'value' for '{code}' must be between "
                    f"{rule.min_value} and {rule.max_value}, got {numeric_value}."
                )
            if unit is not None and unit not in rule.allowed_units:
                allowed = ", ".join(rule.allowed_units)
                errors.append(
                    f"'unit' for '{code}' must be one of [{allowed}], got '{unit}'."
                )

    return ValidationResult(
        valid=len(errors) == 0,
        resourceType="Observation",
        errors=errors,
    )
