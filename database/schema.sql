-- EmergencyRx Passport Relational Database Schema
-- Compatible with PostgreSQL (Supabase) and SQLite (local development fallback).
-- Note: Zero sample patient records are inserted by this schema.

-- 1. Operational System Users (Admin, Paramedic, Hospital Staff)
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'paramedic', 'hospital_staff')),
    badge_or_license TEXT,
    password_hash TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Server-side revoked JWT tokens for secure logout
CREATE TABLE IF NOT EXISTS revoked_tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    jti TEXT NOT NULL UNIQUE,
    revoked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 2. Patients Core Identity Table
CREATE TABLE IF NOT EXISTS patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_uid TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    date_of_birth TEXT,
    age INTEGER,
    gender TEXT NOT NULL DEFAULT 'Unspecified',
    phone_encrypted TEXT,
    address_encrypted TEXT,
    blood_group TEXT NOT NULL DEFAULT 'Unknown',
    blood_group_verified INTEGER NOT NULL DEFAULT 0,
    record_status TEXT NOT NULL DEFAULT 'Patient-Reported' CHECK (record_status IN ('Verified', 'Patient-Reported', 'Pending Review')),
    data_source TEXT NOT NULL DEFAULT 'Patient Self-Report',
    consent_given INTEGER NOT NULL DEFAULT 0,
    consent_timestamp TEXT,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 3. Patient Medical History (Encrypted clinical narrative fields)
CREATE TABLE IF NOT EXISTS patient_medical_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL UNIQUE REFERENCES patients(id) ON DELETE CASCADE,
    existing_conditions_encrypted TEXT,
    chronic_diseases_encrypted TEXT,
    relevant_history_encrypted TEXT,
    additional_notes_encrypted TEXT,
    source TEXT NOT NULL DEFAULT 'Patient Self-Report',
    verification_status TEXT NOT NULL DEFAULT 'Patient-Reported' CHECK (verification_status IN ('Verified', 'Patient-Reported', 'Unknown')),
    last_updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 4. Patient Drug Allergies
CREATE TABLE IF NOT EXISTS patient_allergies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    allergen TEXT NOT NULL,
    reaction TEXT,
    severity TEXT NOT NULL DEFAULT 'Unknown' CHECK (severity IN ('Critical', 'Moderate', 'Mild', 'Unknown')),
    source TEXT NOT NULL DEFAULT 'Patient Self-Report',
    verification_status TEXT NOT NULL DEFAULT 'Patient-Reported' CHECK (verification_status IN ('Verified', 'Patient-Reported', 'Unknown')),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 5. Patient Medications
CREATE TABLE IF NOT EXISTS patient_medications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    medication_name TEXT NOT NULL,
    dosage TEXT,
    frequency TEXT,
    status TEXT NOT NULL DEFAULT 'Current' CHECK (status IN ('Current', 'Previous')),
    source TEXT NOT NULL DEFAULT 'Patient Self-Report',
    verification_status TEXT NOT NULL DEFAULT 'Patient-Reported' CHECK (verification_status IN ('Verified', 'Patient-Reported', 'Unknown')),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 6. Patient Previous Surgeries
CREATE TABLE IF NOT EXISTS patient_surgeries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    procedure_name TEXT NOT NULL,
    surgery_date TEXT,
    notes TEXT,
    source TEXT NOT NULL DEFAULT 'Patient Self-Report',
    verification_status TEXT NOT NULL DEFAULT 'Patient-Reported' CHECK (verification_status IN ('Verified', 'Patient-Reported', 'Unknown')),
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 7. Emergency Contacts
CREATE TABLE IF NOT EXISTS emergency_contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    contact_name TEXT NOT NULL,
    relationship TEXT,
    phone_encrypted TEXT NOT NULL,
    is_primary INTEGER NOT NULL DEFAULT 1,
    source TEXT NOT NULL DEFAULT 'Patient Self-Report',
    verification_status TEXT NOT NULL DEFAULT 'Patient-Reported' CHECK (verification_status IN ('Verified', 'Patient-Reported', 'Unknown'))
);

-- 8. Biometric Enrollments (Protected template storage only — NEVER raw fingerprint images)
CREATE TABLE IF NOT EXISTS biometric_enrollments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL UNIQUE REFERENCES patients(id) ON DELETE CASCADE,
    template_token_hash TEXT NOT NULL UNIQUE,
    template_encrypted TEXT NOT NULL,
    scanner_type TEXT NOT NULL DEFAULT 'SIMULATED_SCANNER_V1',
    finger_label TEXT NOT NULL DEFAULT 'Right Index (Simulated)',
    enrollment_status TEXT NOT NULL DEFAULT 'Enrolled' CHECK (enrollment_status IN ('Enrolled', 'Revoked')),
    consent_signed INTEGER NOT NULL DEFAULT 1,
    enrolled_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    enrolled_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 9. Emergency Identification Logs
CREATE TABLE IF NOT EXISTS emergency_identification_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    log_uid TEXT NOT NULL UNIQUE,
    patient_id INTEGER REFERENCES patients(id) ON DELETE SET NULL,
    scanner_mode TEXT NOT NULL DEFAULT 'SIMULATION' CHECK (scanner_mode IN ('SIMULATION', 'HARDWARE_SDK')),
    status TEXT NOT NULL CHECK (status IN ('MATCHED', 'NO_MATCH', 'FAILED')),
    confidence_score REAL,
    operator_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    operator_name TEXT NOT NULL,
    notes TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 10. Hospitals Directory
CREATE TABLE IF NOT EXISTS hospitals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hospital_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    location TEXT NOT NULL,
    contact_number TEXT NOT NULL,
    emergency_dept_contact TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Active' CHECK (status IN ('Active', 'Divert', 'Inactive')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 11. Emergency Reports & Hospital Handovers
CREATE TABLE IF NOT EXISTS emergency_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_uid TEXT NOT NULL UNIQUE,
    patient_id INTEGER NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    identification_log_id INTEGER REFERENCES emergency_identification_logs(id) ON DELETE SET NULL,
    target_hospital_id INTEGER REFERENCES hospitals(id) ON DELETE SET NULL,
    generated_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    generated_by_name TEXT NOT NULL,
    report_payload_json TEXT NOT NULL,
    handover_status TEXT NOT NULL DEFAULT 'Generated' CHECK (handover_status IN ('Generated', 'Dispatched', 'Acknowledged')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 12. Security & Compliance Audit Logs
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    username TEXT,
    user_role TEXT,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    details TEXT,
    ip_address TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_patients_uid ON patients(patient_uid);
CREATE INDEX IF NOT EXISTS idx_patients_name ON patients(full_name);
CREATE INDEX IF NOT EXISTS idx_allergies_patient ON patient_allergies(patient_id);
CREATE INDEX IF NOT EXISTS idx_meds_patient ON patient_medications(patient_id);
CREATE INDEX IF NOT EXISTS idx_surgeries_patient ON patient_surgeries(patient_id);

-- 13. Registered Blood Banks (Starts empty — no fake blood banks preloaded)
CREATE TABLE IF NOT EXISTS blood_banks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bank_uid TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    address TEXT NOT NULL,
    city TEXT,
    state TEXT,
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    contact_number TEXT NOT NULL,
    alternate_contact TEXT,
    operating_hours TEXT NOT NULL DEFAULT 'Hours not specified',
    available_components_json TEXT NOT NULL DEFAULT '[]',
    verification_status TEXT NOT NULL DEFAULT 'Registered' CHECK (verification_status IN ('Verified', 'Registered', 'Pending Verification')),
    data_source TEXT NOT NULL DEFAULT 'Manual Registration',
    license_number TEXT,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 14. Verified Blood Inventory (Only populated via verified entry or authorized API)
CREATE TABLE IF NOT EXISTS blood_inventory (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    blood_bank_id INTEGER NOT NULL REFERENCES blood_banks(id) ON DELETE CASCADE,
    blood_group TEXT NOT NULL CHECK (blood_group IN ('A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-')),
    component TEXT NOT NULL CHECK (component IN ('Whole blood', 'Packed red blood cells (PRBC)', 'Platelets', 'Plasma')),
    units_available INTEGER NOT NULL DEFAULT 0 CHECK (units_available >= 0),
    is_verified INTEGER NOT NULL DEFAULT 0,
    data_source TEXT NOT NULL DEFAULT 'Direct Blood Bank Confirmation',
    last_updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(blood_bank_id, blood_group, component)
);

-- 15. Emergency Blood Requests
CREATE TABLE IF NOT EXISTS blood_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_uid TEXT NOT NULL UNIQUE,
    patient_id INTEGER REFERENCES patients(id) ON DELETE SET NULL,
    patient_uid TEXT,
    patient_name TEXT,
    patient_blood_group TEXT NOT NULL DEFAULT 'Unverified / Unknown',
    blood_group_verified INTEGER NOT NULL DEFAULT 0,
    required_component TEXT NOT NULL CHECK (required_component IN ('Whole blood', 'Packed red blood cells (PRBC)', 'Platelets', 'Plasma')),
    required_quantity INTEGER NOT NULL CHECK (required_quantity >= 1),
    accident_location TEXT NOT NULL,
    accident_latitude REAL,
    accident_longitude REAL,
    requesting_hospital TEXT,
    requesting_paramedic TEXT NOT NULL,
    request_priority TEXT NOT NULL DEFAULT 'Urgent' CHECK (request_priority IN ('Critical', 'Urgent', 'High')),
    status TEXT NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending', 'Blood bank contacted', 'Availability confirmed', 'Blood arranged', 'Request completed', 'Request cancelled')),
    notes TEXT,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 16. Blood Bank Contact Logs per Emergency Request
CREATE TABLE IF NOT EXISTS blood_bank_contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    blood_request_id INTEGER NOT NULL REFERENCES blood_requests(id) ON DELETE CASCADE,
    blood_bank_id INTEGER REFERENCES blood_banks(id) ON DELETE SET NULL,
    external_place_id TEXT,
    blood_bank_name TEXT NOT NULL,
    contact_number TEXT,
    distance_km REAL,
    contacted_by TEXT NOT NULL,
    contact_method TEXT NOT NULL DEFAULT 'Phone Call',
    response_summary TEXT,
    confirmed_availability TEXT NOT NULL DEFAULT 'Pending Confirmation' CHECK (confirmed_availability IN ('Confirmed', 'Partial', 'Unavailable', 'Pending Confirmation')),
    confirmed_units INTEGER,
    contacted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 17. Emergency Blood Request Lifecycle Updates
CREATE TABLE IF NOT EXISTS blood_request_updates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    blood_request_id INTEGER NOT NULL REFERENCES blood_requests(id) ON DELETE CASCADE,
    previous_status TEXT,
    new_status TEXT NOT NULL,
    update_note TEXT,
    updated_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_by_name TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_blood_banks_coords ON blood_banks(latitude, longitude);
CREATE INDEX IF NOT EXISTS idx_blood_inventory_bank ON blood_inventory(blood_bank_id);
CREATE INDEX IF NOT EXISTS idx_blood_requests_uid ON blood_requests(request_uid);
CREATE INDEX IF NOT EXISTS idx_blood_contacts_req ON blood_bank_contacts(blood_request_id);
CREATE INDEX IF NOT EXISTS idx_contacts_patient ON emergency_contacts(patient_id);
CREATE INDEX IF NOT EXISTS idx_ident_logs_patient ON emergency_identification_logs(patient_id);
CREATE INDEX IF NOT EXISTS idx_reports_patient ON emergency_reports(patient_id);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs(created_at);
