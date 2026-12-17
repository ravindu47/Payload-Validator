# FHIR JSON Payload Validator Microservice

A lightweight, clean FastAPI microservice built as a healthcare IT case-study application for the university course **"Management and IT-Consulting in Health Service"**. It demonstrates how clinical data-quality guardrails and an automated CI/CD pipeline work together to support reliable health service software delivery.

---

## 1. Healthcare Context

Interoperability standards such as **HL7 FHIR** (Fast Healthcare Interoperability Resources) enable hospitals, laboratories, EHRs, and patient-facing apps to exchange clinical data reliably. However, malformed payloads—such as missing patient identifiers, future birth dates, mismatched measurement units (`F` instead of `Cel`), or physiologically impossible vital signs (`heart-rate: 999 bpm`)—can corrupt downstream analytics, trigger false clinical alerts, or break EHR integrations.

This microservice acts as a **stateless validation gateway** in front of clinical systems:

- **Decoupled & modular validation:** Business/clinical rules live in `app/validators.py`, separate from HTTP routing in `app/main.py`, making rules auditable and straightforward to unit test.
- **Fail-fast data quality:** Rejects invalid payloads early with predictable HTTP status codes and descriptive error lists before bad data enters downstream clinical workflows.
- **Containerized & pipeline-verified:** Every code change is automatically linted, formatted, unit/API tested, and packaged into a reproducible Docker container.

---

## 2. Project Structure

```text
.
├── .github/
│   └── workflows/
│       └── ci-cd.yml          # GitHub Actions CI/CD pipeline
├── app/
│   ├── __init__.py
│   ├── main.py                # FastAPI app and HTTP endpoints
│   └── validators.py          # Modular FHIR Patient & Observation validation logic
├── tests/
│   ├── __init__.py
│   ├── test_api.py            # FastAPI TestClient endpoint tests
│   └── test_validators.py     # Unit tests for validation rules & edge cases
├── Dockerfile                 # Multi-layer, non-root Python 3.12 container image
├── requirements.txt           # Pinned application, test, and lint dependencies
└── README.md
```

---

## 3. API Endpoints

Interactive OpenAPI documentation is automatically available at `http://localhost:8000/docs` when the service is running.

### Status Code Convention

Validation endpoints use predictable, consistent HTTP status codes:
- **`200 OK`**: The JSON payload passed all validation checks (`"valid": true`, `"errors": []`).
- **`400 Bad Request`**: The JSON payload failed one or more clinical/schema checks (`"valid": false`, `"errors": [...]`).
- **`422 Unprocessable Entity`**: FastAPI default if the HTTP request body is not valid JSON or not a JSON object.

---

### `GET /health`

Liveness probe for container orchestrators, load balancers, and CI smoke tests.

**Response (`200 OK`):**
```json
{
  "status": "ok",
  "service": "fhir-payload-validator"
}
```

---

### `POST /validate/patient`

Validates a simplified FHIR `Patient` JSON payload.

**Validation Rules:**
- `resourceType`: must equal `"Patient"`
- `id`: required non-empty string
- `name`: required non-empty string
- `birthDate`: required valid calendar date in `YYYY-MM-DD` format and not in the future
- `gender`: required, case-normalized to one of `"male"`, `"female"`, `"other"`, `"unknown"`

**Example Valid Request:**
```json
{
  "resourceType": "Patient",
  "id": "pat-1001",
  "name": "Ada Lovelace",
  "birthDate": "1990-05-12",
  "gender": "female"
}
```

**Response (`200 OK`):**
```json
{
  "valid": true,
  "resourceType": "Patient",
  "errors": []
}
```

**Example Invalid Response (`400 Bad Request`):**
```json
{
  "valid": false,
  "resourceType": "Patient",
  "errors": [
    "'birthDate' cannot be in the future.",
    "'gender' must be one of ['female', 'male', 'other', 'unknown'], got 'invalid'."
  ]
}
```

---

### `POST /validate/observation`

Validates a simplified FHIR `Observation` JSON payload against clinically reasonable vital-sign bounds and expected units.

**Validation Rules:**
- `resourceType`: must equal `"Observation"`
- `patientId`: required non-empty string
- `code` + `value` + `unit`:
  - `heart-rate`: numeric `value` between `20` and `250` (inclusive), `unit` must be `"bpm"`
  - `systolic-bp`: numeric `value` between `50` and `300` (inclusive), `unit` must be `"mmHg"`
  - `body-temperature`: numeric `value` between `30.0` and `45.0` (inclusive), `unit` must be `"Cel"` or `"C"`

**Example Valid Request:**
```json
{
  "resourceType": "Observation",
  "patientId": "pat-1001",
  "code": "heart-rate",
  "value": 72,
  "unit": "bpm"
}
```

**Response (`200 OK`):**
```json
{
  "valid": true,
  "resourceType": "Observation",
  "errors": []
}
```

---

## 4. Local Setup & Usage

### Run with Python Virtual Environment

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows PowerShell:
# .venv\Scripts\Activate.ps1

# 2. Install pinned dependencies
pip install -r requirements.txt

# 3. Run linter, formatting check, and tests
ruff check .
ruff format --check .
pytest -v

# 4. Start the API server locally
uvicorn app.main:app --reload --port 8000
```

Once running, open `http://localhost:8000/docs` or test via `curl`:

```bash
curl http://localhost:8000/health
```

### Run with Docker

```bash
docker build -t fhir-payload-validator:local .
docker run --rm -p 8000:8000 fhir-payload-validator:local
```

---

## 5. CI/CD Pipeline Stages

The pipeline in [`.github/workflows/ci-cd.yml`](.github/workflows/ci-cd.yml) triggers on every `push` and `pull_request` targeting `main`:

1. **Stage 1 — `lint-and-test` (Continuous Integration):**
   - Provisions Python 3.12 and installs pinned dependencies from `requirements.txt`.
   - Runs `ruff check .` (static code analysis) and `ruff format --check .` (style consistency).
   - Runs `pytest -v` to execute all unit tests (`tests/test_validators.py`) and FastAPI integration tests (`tests/test_api.py`).
   - Acts as a quality gate: broken code cannot merge or trigger image builds.

2. **Stage 2 — `build-and-push` (Build, Smoke Verification & Artifact Publishing):**
   - Runs only on `push` to `main` and depends on `lint-and-test` (`needs: lint-and-test`).
   - Builds the production Docker image (`Dockerfile`) tagged with both `latest` and the Git commit SHA (`${{ github.sha }}`).
   - Boots the container and verifies `GET /health` responds with HTTP 200 before publishing.
   - Optionally logs in and pushes the verified image to Docker Hub when `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` secrets are configured.

3. **Continuous Delivery vs. Continuous Deployment (Governance in Healthcare IT):**
   - **Continuous Deployment:** Every change passing automated tests and container verification is deployed directly to production without manual intervention.
   - **Continuous Delivery (Recommended for Healthcare):** Automated deployment stops after publishing the tested artifact (or after deploying to a `staging` environment). Production rollout requires a **manual approval gate**—configured in GitHub via **Settings → Environments → `production` → Required reviewers** (see the commented `deploy-staging` / `deploy-production` template in `.github/workflows/ci-cd.yml`). This preserves speed and repeatability while satisfying healthcare compliance, clinical sign-off, and change-management governance.
