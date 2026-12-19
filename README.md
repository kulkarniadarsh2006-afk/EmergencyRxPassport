# EmergencyRx Passport

**EmergencyRx Passport** is a biometric-based emergency medical identification web application designed to help paramedics identify unconscious accident victims and retrieve their registered medical history, allergies, medications, and emergency contacts.

> **Prototype & Non-Diagnostic Notice:** EmergencyRx Passport is an educational and demonstration healthcare software prototype. It is **not** clinically validated or certified for production medical use, and does **not** perform automated clinical diagnoses, prescribe medicines, or make treatment decisions. Biometric matching operates in a clearly labelled **Simulation Mode** until a compatible external hardware scanner SDK is connected.

---

## Key Features & Architecture

- **Clean Empty-State Startup:** Zero preloaded sample patients, medical histories, hospitals, identification logs, or emergency reports. All patient data enters only through registration forms or authorized API input.
- **Authentication & Role-Based Access Control (RBAC):** JWT authentication with server-side logout revocation, PBKDF2-HMAC-SHA256 password hashing, and three operational roles (`admin`, `paramedic`, `hospital_staff`).
- **Field-Level Encryption:** Sensitive PII (`phone`, `address`), medical narrative fields (`existing_conditions`, `chronic_diseases`, `relevant_history`, `additional_notes`), emergency contact phones, and biometric descriptors are encrypted at rest with Fernet (AES-128-CBC + HMAC-SHA256).
- **Decoupled Biometric Layer (`biometric/`):** Abstract `BiometricScannerAdapter` contract ready for external USB/Serial fingerprint scanner SDKs, paired with `SimulatedBiometricScanner` (never stores raw fingerprint images; never uses built-in laptop login APIs).
- **6-Agent Deterministic AI Multi-Agent Pipeline (`ai_agents/`):**
  1. `MedicalIdentityAgent`
  2. `AllergyInformationAgent`
  3. `MedicationHistoryAgent`
  4. `MedicalHistoryAgent`
  5. `EmergencySummaryAgent`
  6. `HospitalCoordinationAgent`
- **Emergency Reports & PDF Export:** Structured emergency brief preview and downloadable PDF export (`fpdf2`).
- **Hospital Management & Handover:** Receiving hospital directory and Emergency Department handover dispatch/acknowledgement workflow.
- **Database Support:** SQLite local development fallback (`database/emergencyrx.db`) and Supabase PostgreSQL schema (`database/supabase_schema.sql`).

---

## Project Structure

```text
EmergencyRxPassport/
├── frontend/
│   ├── index.html
│   ├── login.html
│   ├── assets/logo.svg
│   ├── css/styles.css
│   └── js/ (api.js, auth.js, app.js, patients.js, biometric.js, emergency.js, hospitals.js)
├── backend/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── schemas/
│   ├── routes/
│   ├── services/
│   └── security/
├── biometric/
│   ├── interface.py
│   └── simulation.py
├── ai_agents/
│   ├── identity_agent.py
│   ├── allergy_agent.py
│   ├── medication_agent.py
│   ├── history_agent.py
│   ├── summary_agent.py
│   ├── coordination_agent.py
│   └── orchestrator.py
├── database/
│   ├── schema.sql
│   └── supabase_schema.sql
├── tests/test_app.py
├── .env.example
├── requirements.txt
└── README.md
```

---

## Installation & Running Locally

### 1. Prerequisites
- Python 3.11+ (tested on Python 3.14)
- VS Code (recommended)

### 2. Setup Virtual Environment & Dependencies
Open a terminal inside `EmergencyRxPassport`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env` (already preconfigured for local SQLite development):

```powershell
Copy-Item .env.example .env
```

To use **Supabase PostgreSQL** instead of SQLite:
1. Run `database/supabase_schema.sql` in your Supabase SQL Editor.
2. In `.env`, set `DB_MODE=supabase`, `SUPABASE_URL=...`, and `SUPABASE_SERVICE_ROLE_KEY=...`.
   *(Never expose `SUPABASE_SERVICE_ROLE_KEY` in frontend JavaScript.)*

### 4. Run the Application
```powershell
.\.venv\Scripts\uvicorn.exe backend.main:app --host 127.0.0.1 --port 8000 --reload
```
Open your browser to: **http://127.0.0.1:8000**

---

## Running in VS Code

1. Open VS Code and select **File → Open Folder... → `EmergencyRxPassport`**.
2. Press `Ctrl+Shift+P` → **Python: Select Interpreter** → choose `.\.venv\Scripts\python.exe`.
3. Open the **Run and Debug** panel (`Ctrl+Shift+D`) and run **Run EmergencyRx Passport (FastAPI)**, or run `.\.venv\Scripts\uvicorn.exe backend.main:app --reload` in the integrated terminal.
4. Visit **http://127.0.0.1:8000**.

---

## Default Development Sign-In Accounts

> Only operational staff accounts exist at startup. Zero patient records are preloaded.

| Role | Username | Default Password (in `.env`) | Permissions |
| :--- | :--- | :--- | :--- |
| Administrator | `admin` | `Admin@EmergencyRx2026` | Full access, patient CRUD, settings, testing mode, audit logs |
| Paramedic | `paramedic` | `Paramedic@EmergencyRx2026` | Biometric identification, emergency profile, PDF reports, handover dispatch |
| Hospital Staff | `staff` | `Staff@EmergencyRx2026` | Patient registration/verification, hospital directory, handover acknowledgement |

---

## Running Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests\test_app.py -v
```
