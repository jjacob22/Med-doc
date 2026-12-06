# CPSC 471 Project - Med-doc

Med-doc is a centralized patient-provider medical records portal built with Django and PostgreSQL. It connects patients, healthcare providers, and healthcare organizations through a single database while enforcing server-side role guards, active-consent gates, automatic database-level consent expiry, and audit logging.

**Team — Group 20:** Jacob Situ, Sargun Kaur, Croy Dobson

## Project Overview

The backend is organized into three Django apps under `backend/`:

- **`accounts`**: Custom `User` authentication, `Patient` / `Provider` / `SystemAdmin` profiles, server-side RBAC and active-consent decorators (`@patient_required`, `@provider_required`, `@active_consent_required`), medical history search/type-filtering/date-sorting, provider and patient search, consent/referral request workflows, and audited allergy/clinical CRUD.
- **`entries`**: `Consent`, `MedicalHistoryEntry` (`Diagnosis`, `MedicationHistory`, `ClinicalNote`, `LabResult`, `Imaging`, `TextResult`), `WritesTo`/`AccessTo` audit trails, PDF/PNG/JPEG imaging upload validation and inline viewer, and service helpers for automatic DB-level consent expiry (`endDate < today` -> `status='expired'`).
- **`organizations`**: `Organization`, `OrganizationAddress`, and `WorksFor` provider-organization employment links, plus directory and profile views.

## Tech Stack

- **Backend:** Python 3.13, Django `6.1.3`, `djangorestframework==3.18.3`, `django-crispy-forms==2.7`, `crispy-bootstrap4==2026.2`, `pillow==13.0.0`, `python-dotenv==1.2.4`
- **Database:** PostgreSQL (`psycopg==3.3.9`, `psycopg-binary==3.3.9`)
- **Frontend:** Django Templates (HTML, CSS, JavaScript)

## Prerequisites

- **Python 3.12+** (verified on Python `3.13.7`)
- **PostgreSQL** (the configured database role must have `CREATEDB` privileges so Django can create `test_<DB_NAME>` during test runs)
- **Git**

## Step-by-Step Local Setup

1. **Clone the repository and enter the project root:**
   ```bash
   git clone <repo-url>
   cd Med-doc
   ```

2. **Create and activate a virtual environment:**
   - Windows (PowerShell):
     ```powershell
     python -m venv .venv
     .venv\Scripts\Activate.ps1
     ```
   - macOS / Linux:
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```

3. **Install Python dependencies:**
   ```bash
   pip install -r backend/requirements.txt
   ```

4. **Create a PostgreSQL database** (for example, in `psql`):
   ```sql
   CREATE DATABASE meddoc_db;
   ```

5. **Configure environment variables:**
   Copy `backend/.env.example` to `backend/.env` and fill in all required keys (`SECRET_KEY` is required by `backend/config/settings.py`):
   ```env
   SECRET_KEY=<your-generated-secret-key>
   DEBUG=True
   DB_NAME=meddoc_db
   DB_USER=postgres
   DB_PASSWORD=<your-postgres-password>
   DB_HOST=localhost
   DB_PORT=5432
   ```
   You can generate a `SECRET_KEY` with:
   ```bash
   python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
   ```

6. **Apply database migrations:**
   ```bash
   cd backend
   python manage.py migrate
   ```

7. **Seed demo accounts and sample records (idempotent):**
   Requires the bundled sample file `backend/media/Xray_share.jpg`.
   ```bash
   python manage.py seed_data
   ```

8. **Run the development server:**
   ```bash
   python manage.py runserver
   ```
   Open `http://127.0.0.1:8000/login/` in your browser. (If you also want to inspect `/admin/`, create a staff superuser separately via `python manage.py createsuperuser`.)

## Running Tests

From `backend/` with the virtual environment active:

```bash
python manage.py test
```

Check that models and migrations are in sync:

```bash
python manage.py makemigrations --check --dry-run
```

## Test Data & Logins

All seeded accounts from `backend/accounts/management/commands/seed_data.py` use **`username` = `email`** and share the local demo password **`MedDocDemo2026!`** (for local development only; none of these accounts have `/admin/` staff privileges):

| Email / Username | Password | Role | Seeded Details & Relationships |
| :--- | :--- | :--- | :--- |
| `patient@meddoc.test` | `MedDocDemo2026!` | Patient | Avery P. Patient (PHN `900000001`). Active consent with `provider@meddoc.test`, expired consent with `provider2@meddoc.test`, allergy (`Penicillin`), emergency contact, insurance (`DEMO-POLICY-001`), and all 5 medical history entry subtypes (`Diagnosis`, `ClinicalNote`, `MedicationHistory`, `TextResult`, `Imaging`). |
| `patient2@meddoc.test` | `MedDocDemo2026!` | Patient | Jordan Q. Patient (PHN `900000002`). Revoked consent with `provider@meddoc.test`. |
| `provider@meddoc.test` | `MedDocDemo2026!` | Provider | Morgan R. Provider (Family Physician, Licence `DEMO-P-001`, Specialty `Primary Care`). Employed at `Med-doc Demo Clinic`; active consent for `patient@meddoc.test` and revoked consent for `patient2@meddoc.test`. |
| `provider2@meddoc.test` | `MedDocDemo2026!` | Provider | Casey S. Provider (Radiologist, Licence `DEMO-P-002`, Specialty `Diagnostic Imaging`). Employed at `Med-doc Demo Clinic`; expired consent for `patient@meddoc.test`. |
| `system-admin@meddoc.test` | `MedDocDemo2026!` | System Admin | Taylor T. Admin (`SystemAdmin` profile, `accessLevel="standard"`). Blocked from patient/provider CRUD routes (`403 Forbidden`). |

`seed_data` also creates the demo organization **`Med-doc Demo Clinic`** (`403-555-0400`, `300 Example Road, Calgary, AB`) and attaches `backend/media/Xray_share.jpg` as the seeded imaging lab result.
