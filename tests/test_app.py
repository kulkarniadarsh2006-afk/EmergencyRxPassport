"""Comprehensive end-to-end integration tests for EmergencyRx Passport."""

import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.config import settings
from backend.database import db
from backend.main import app, initialize_application


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Create an isolated temporary SQLite database per test run."""
    test_db_path = tmp_path / "test_emergencyrx.db"
    monkeypatch.setattr(db, "sqlite_path", test_db_path)
    monkeypatch.setattr(db, "db_mode", "sqlite")
    monkeypatch.setattr(db, "supabase", None)
    monkeypatch.setattr(settings, "TESTING_MODE_ENABLED", False)

    initialize_application()
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_empty_database_on_first_launch(client: TestClient):
    """Verify zero preloaded patient, medical, hospital, or report records exist on launch."""
    # Unauthenticated access is blocked
    assert client.get("/api/dashboard/summary").status_code == 401
    assert client.get("/api/patients").status_code == 401

    token = _login(client, "admin", settings.DEFAULT_ADMIN_PASSWORD)
    headers = {"Authorization": f"Bearer {token}"}

    dash = client.get("/api/dashboard/summary", headers=headers)
    assert dash.status_code == 200
    body = dash.json()
    assert body["counts"]["total_patients"] == 0
    assert body["counts"]["total_medical_records"] == 0
    assert body["counts"]["total_biometric_enrollments"] == 0
    assert body["counts"]["total_identifications"] == 0
    assert body["counts"]["total_reports"] == 0
    assert body["counts"]["total_hospitals"] == 0
    assert body["recent_registrations"] == []
    assert body["recent_identifications"] == []
    assert body["testing_mode_enabled"] is False

    candidates = client.get("/api/biometric/enrolled-candidates", headers=headers)
    assert candidates.status_code == 200
    assert candidates.json()["candidates"] == []


def test_rbac_and_logout_revocation(client: TestClient):
    """Verify RBAC enforcement across admin, paramedic, and hospital staff, plus token revocation."""
    paramedic_token = _login(client, "paramedic", settings.DEFAULT_PARAMEDIC_PASSWORD)
    p_headers = {"Authorization": f"Bearer {paramedic_token}"}

    # Paramedic cannot register patients or toggle testing mode
    denied_reg = client.post(
        "/api/patients",
        headers=p_headers,
        json={"full_name": "Unauthorized Attempt"},
    )
    assert denied_reg.status_code == 403

    denied_test_toggle = client.post(
        "/api/settings/testing-mode",
        headers=p_headers,
        json={"enabled": True},
    )
    assert denied_test_toggle.status_code == 403

    # Logout revokes JWT token server-side
    logout_res = client.post("/api/auth/logout", headers=p_headers)
    assert logout_res.status_code == 200
    assert client.get("/api/auth/me", headers=p_headers).status_code == 401


def test_patient_lifecycle_biometric_agents_and_pdf(client: TestClient):
    """Test registration, encryption at rest, search, biometric simulation, multi-agent output, hospital & PDF export."""
    admin_token = _login(client, "admin", settings.DEFAULT_ADMIN_PASSWORD)
    paramedic_token = _login(client, "paramedic", settings.DEFAULT_PARAMEDIC_PASSWORD)
    staff_token = _login(client, "staff", settings.DEFAULT_STAFF_PASSWORD)

    a_headers = {"Authorization": f"Bearer {admin_token}"}
    p_headers = {"Authorization": f"Bearer {paramedic_token}"}
    s_headers = {"Authorization": f"Bearer {staff_token}"}

    # 1. Register patient without specifying blood group -> must remain "Unknown"
    reg_payload = {
        "full_name": "Test Intake Person",
        "date_of_birth": "1988-05-14",
        "gender": "Female",
        "phone": "+1-555-0142",
        "address": "742 Evergreen Ave",
        "blood_group": "",
        "blood_group_verified": False,
        "record_status": "Patient-Reported",
        "data_source": "Patient Self-Report",
        "consent_given": True,
        "enroll_biometric_simulation": True,
        "finger_label": "Right Index (Simulated)",
        "existing_conditions": "Mild hypertension",
        "chronic_diseases": "Asthma",
        "relevant_history": "Carries rescue inhaler",
        "additional_notes": "Requires non-latex gloves",
        "allergies": [
            {
                "allergen": "Penicillin",
                "reaction": "Severe anaphylaxis",
                "severity": "Critical",
                "source": "Patient Self-Report",
                "verification_status": "Patient-Reported",
            }
        ],
        "medications": [
            {
                "medication_name": "Albuterol Inhaler",
                "dosage": "90 mcg",
                "frequency": "As needed",
                "status": "Current",
                "source": "Patient Self-Report",
                "verification_status": "Patient-Reported",
            }
        ],
        "surgeries": [
            {
                "procedure_name": "Appendectomy",
                "surgery_date": "2015",
                "notes": "Uncomplicated",
                "source": "Patient Self-Report",
                "verification_status": "Patient-Reported",
            }
        ],
        "emergency_contacts": [
            {
                "contact_name": "Jordan Intake",
                "relationship": "Spouse",
                "phone": "+1-555-0188",
                "is_primary": True,
            }
        ],
    }

    create_res = client.post("/api/patients", headers=a_headers, json=reg_payload)
    assert create_res.status_code == 201, create_res.text
    created = create_res.json()
    patient_id = created["patient"]["id"]
    patient_uid = created["patient"]["patient_uid"]
    assert patient_uid.startswith("ERX-")
    assert created["patient"]["blood_group"] == "Unknown"
    assert created["biometric_enrollment"]["enrolled"] is True

    # Verify sensitive fields are encrypted in raw SQLite storage
    raw_patient = db.query_one("patients", {"id": patient_id})
    assert raw_patient["phone_encrypted"] != "+1-555-0142"
    raw_hist = db.query_one("patient_medical_history", {"patient_id": patient_id})
    assert raw_hist["chronic_diseases_encrypted"] != "Asthma"

    # 2. Search by name & by patient_uid
    search_res = client.get(f"/api/patients?search={patient_uid}", headers=p_headers)
    assert search_res.status_code == 200
    assert len(search_res.json()["patients"]) == 1

    # 3. Update patient record
    upd_res = client.put(
        f"/api/patients/{patient_id}",
        headers=s_headers,
        json={"blood_group": "O+", "blood_group_verified": True, "record_status": "Verified"},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["patient"]["blood_group"] == "O+"
    assert upd_res.json()["patient"]["blood_group_verified"] is True

    # 4. Simulated Biometric Identification as Paramedic
    sim_res = client.post(
        "/api/biometric/simulate-identify",
        headers=p_headers,
        json={"patient_id": patient_id, "notes": "Simulated field identification test"},
    )
    assert sim_res.status_code == 200, sim_res.text
    sim_data = sim_res.json()
    assert sim_data["match_result"]["matched"] is True
    assert sim_data["match_result"]["is_simulation"] is True
    assert len(sim_data["multi_agent_output"]["agents_executed"]) == 6
    alerts = sim_data["multi_agent_output"]["summary_agent"]["prioritized_alerts"]
    assert any(a["level"] == "red" and "Penicillin" in a["message"] for a in alerts)
    ident_log_id = sim_data["identification_log"]["id"]

    # 5. Add Hospital & Generate Emergency Report + Export PDF
    hosp_res = client.post(
        "/api/hospitals",
        headers=s_headers,
        json={
            "name": "City Emergency Hospital",
            "location": "100 Medical Way",
            "contact_number": "+1-555-0200",
            "emergency_dept_contact": "+1-555-0299",
        },
    )
    assert hosp_res.status_code == 201
    hospital_id = hosp_res.json()["id"]

    rpt_res = client.post(
        "/api/emergency/reports",
        headers=p_headers,
        json={
            "patient_id": patient_id,
            "identification_log_id": ident_log_id,
            "target_hospital_id": hospital_id,
            "notes": "Ambulance en route",
        },
    )
    assert rpt_res.status_code == 201
    report_id = rpt_res.json()["id"]
    assert rpt_res.json()["handover_status"] == "Dispatched"

    pdf_res = client.get(f"/api/emergency/reports/{report_id}/pdf", headers=p_headers)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-")

    # 6. Hospital staff acknowledges handover
    ack_res = client.patch(
        f"/api/emergency/reports/{report_id}/handover",
        headers=s_headers,
        json={"handover_status": "Acknowledged"},
    )
    assert ack_res.status_code == 200
    assert ack_res.json()["handover_status"] == "Acknowledged"


def test_testing_sandbox_mode_isolated_from_real_db(client: TestClient):
    """Verify Testing Mode is off by default and when enabled does not pollute real patient records."""
    admin_token = _login(client, "admin", settings.DEFAULT_ADMIN_PASSWORD)
    a_headers = {"Authorization": f"Bearer {admin_token}"}

    # Disabled by default -> 403
    blocked = client.post(
        "/api/biometric/simulate-identify",
        headers=a_headers,
        json={"use_testing_sandbox": True},
    )
    assert blocked.status_code == 403

    # Admin enables testing mode
    toggle = client.post(
        "/api/settings/testing-mode", headers=a_headers, json={"enabled": True}
    )
    assert toggle.status_code == 200
    assert toggle.json()["testing_mode_enabled"] is True

    sandbox = client.post(
        "/api/biometric/simulate-identify",
        headers=a_headers,
        json={"use_testing_sandbox": True},
    )
    assert sandbox.status_code == 200
    assert sandbox.json()["is_sandbox_fixture"] is True

    # Real patient database remains strictly 0
    assert client.get("/api/patients", headers=a_headers).json()["total"] == 0


def test_paramedic_symptom_crosscheck_aspirin_chest_pain(client: TestClient):
    """Verify paramedic observing Chest Pain triggers critical Aspirin allergy warning."""
    admin_token = _login(client, "admin", settings.DEFAULT_ADMIN_PASSWORD)
    paramedic_token = _login(client, "paramedic", settings.DEFAULT_PARAMEDIC_PASSWORD)
    a_headers = {"Authorization": f"Bearer {admin_token}"}
    p_headers = {"Authorization": f"Bearer {paramedic_token}"}

    # Register patient with Aspirin allergy
    reg_res = client.post(
        "/api/patients",
        headers=a_headers,
        json={
            "full_name": "Cardiac Test Intake",
            "consent_given": True,
            "enroll_biometric_simulation": True,
            "allergies": [
                {
                    "allergen": "Aspirin",
                    "reaction": "Bronchospasm and angioedema",
                    "severity": "Critical",
                    "source": "Hospital EHR",
                    "verification_status": "Verified",
                }
            ],
        },
    )
    assert reg_res.status_code == 201
    patient_id = reg_res.json()["patient"]["id"]

    # Check ML engine status endpoint
    ml_status = client.get("/api/emergency/ml-status", headers=p_headers)
    assert ml_status.status_code == 200
    assert ml_status.json()["rules_count"] >= 1

    # Paramedic runs cross-check for Chest Pain
    cc_res = client.post(
        "/api/emergency/cross-check",
        headers=p_headers,
        json={"patient_id": patient_id, "observed_symptoms": ["Chest Pain"]},
    )
    assert cc_res.status_code == 200
    warnings = cc_res.json()["warnings"]
    assert len(warnings) >= 1
    assert any(
        w["level"] == "red"
        and "Chest Pain" in w["title"]
        and "Aspirin" in w["matched_record_item"]
        for w in warnings
    )

    # Also verify via simulated biometric scan with observed_symptoms
    sim_res = client.post(
        "/api/biometric/simulate-identify",
        headers=p_headers,
        json={"patient_id": patient_id, "observed_symptoms": ["Chest Pain"]},
    )
    assert sim_res.status_code == 200
    sc = sim_res.json()["multi_agent_output"]["symptom_cross_check"]
    assert any("Aspirin" in w["matched_record_item"] and w["level"] == "red" for w in sc["warnings"])


def test_pharmacology_differentiation_ibuprofen_vs_atropine(client: TestClient):
    """Verify ibuprofen vs atropine produce clinically distinct risk predictions."""
    admin_token = _login(client, "admin", settings.DEFAULT_ADMIN_PASSWORD)
    paramedic_token = _login(client, "paramedic", settings.DEFAULT_PARAMEDIC_PASSWORD)
    a_headers = {"Authorization": f"Bearer {admin_token}"}
    p_headers = {"Authorization": f"Bearer {paramedic_token}"}

    # Patient A takes Ibuprofen (NSAID bleeding risk during Active Bleeding)
    p_ibu = client.post(
        "/api/patients",
        headers=a_headers,
        json={
            "full_name": "NSAID Med Patient",
            "consent_given": True,
            "medications": [{"medication_name": "Ibuprofen", "status": "Current"}],
        },
    ).json()["patient"]["id"]

    # Patient B takes Atropine (anticholinergic — NO bleeding risk during Active Bleeding)
    p_atr = client.post(
        "/api/patients",
        headers=a_headers,
        json={
            "full_name": "Atropine Med Patient",
            "consent_given": True,
            "medications": [{"medication_name": "Atropine", "status": "Current"}],
        },
    ).json()["patient"]["id"]

    res_ibu = client.post(
        "/api/emergency/cross-check",
        headers=p_headers,
        json={"patient_id": p_ibu, "observed_symptoms": ["Active Bleeding"]},
    ).json()
    res_atr = client.post(
        "/api/emergency/cross-check",
        headers=p_headers,
        json={"patient_id": p_atr, "observed_symptoms": ["Active Bleeding"]},
    ).json()

    assert res_ibu["ml_predictions"][0]["effective_level"] == "red"
    assert any("HIGH BLEEDING RISK" in w["title"] for w in res_ibu["warnings"])
    assert res_atr["ml_predictions"][0]["effective_level"] == "none"
    assert res_atr["warnings"] == []
    assert any("Ibuprofen" in d["canonical_drug"] for d in res_ibu["culprit_analysis"]["involved_drugs"])
    assert any("Atropine" in d["canonical_drug"] for d in res_atr["culprit_analysis"]["not_involved_drugs"])


def test_drug_culprit_attribution_and_reference(client: TestClient):
    """Verify 164-drug reference search and multi-drug culprit vs not-involved attribution."""
    paramedic_token = _login(client, "paramedic", settings.DEFAULT_PARAMEDIC_PASSWORD)
    p_headers = {"Authorization": f"Bearer {paramedic_token}"}

    # 1. Unified 164-drug catalog lookup
    ref_res = client.get("/api/emergency/drug-reference?q=tranexamic&emergency_only=true", headers=p_headers)
    assert ref_res.status_code == 200
    ref_data = ref_res.json()
    assert ref_data["total_catalog_drugs"] >= 160
    assert any("Tranexamic" in m["drug_name"] for m in ref_data["matches"])

    # 2. Trauma bleeding culprit attribution: Ibuprofen + Warfarin involved; Atropine + Paracetamol + TXA not involved
    bleed_res = client.post(
        "/api/emergency/drug-culprit-check",
        headers=p_headers,
        json={
            "drugs": ["Ibuprofen", "Atropine", "Tranexamic acid", "Paracetamol", "Warfarin"],
            "allergy_drugs": [],
            "observed_conditions": ["Active Bleeding"],
        },
    )
    assert bleed_res.status_code == 200
    b_data = bleed_res.json()
    inv_names = {d["canonical_drug"].lower() for d in b_data["involved_drugs"]}
    not_inv_names = {d["canonical_drug"].lower() for d in b_data["not_involved_drugs"]}
    assert "ibuprofen" in inv_names
    assert "warfarin" in inv_names
    assert "atropine" in not_inv_names
    assert any("paracetamol" in n for n in not_inv_names)
    assert "tranexamic acid" in not_inv_names

    # 3. Trauma sedation/respiratory depression + DDI alert: Morphine + Midazolam vs Amoxicillin + Atropine
    resp_res = client.post(
        "/api/emergency/drug-culprit-check",
        headers=p_headers,
        json={
            "drugs": ["Morphine", "Midazolam", "Atropine", "Amoxicillin"],
            "allergy_drugs": [],
            "observed_conditions": ["Respiratory Depression"],
        },
    )
    assert resp_res.status_code == 200
    r_data = resp_res.json()
    r_inv = {d["canonical_drug"].lower() for d in r_data["involved_drugs"]}
    r_not = {d["canonical_drug"].lower() for d in r_data["not_involved_drugs"]}
    assert {"morphine", "midazolam"}.issubset(r_inv)
    assert {"atropine", "amoxicillin"}.issubset(r_not)
    assert any(ddi["interaction_id"] == "OPD_BENZO" for ddi in r_data["drug_interactions"])

    # 4. Anaphylaxis attribution: Amoxicillin & Ibuprofen vs Atorvastatin
    anaph_res = client.post(
        "/api/emergency/drug-culprit-check",
        headers=p_headers,
        json={
            "drugs": ["Amoxicillin", "Ibuprofen", "Atorvastatin"],
            "allergy_drugs": [],
            "observed_conditions": ["Anaphylaxis"],
        },
    )
    assert anaph_res.status_code == 200
    a_data = anaph_res.json()
    a_inv = {d["canonical_drug"].lower() for d in a_data["involved_drugs"]}
    a_not = {d["canonical_drug"].lower() for d in a_data["not_involved_drugs"]}
    assert {"amoxicillin", "ibuprofen"}.issubset(a_inv)
    assert "atorvastatin" in a_not


def test_emergency_blood_finder_workflow(client: TestClient):
    """Verify empty initial state, unverified blood group safety, distance sorting, and request tracking."""
    admin_token = _login(client, "admin", settings.DEFAULT_ADMIN_PASSWORD)
    paramedic_token = _login(client, "paramedic", settings.DEFAULT_PARAMEDIC_PASSWORD)
    a_headers = {"Authorization": f"Bearer {admin_token}"}
    p_headers = {"Authorization": f"Bearer {paramedic_token}"}

    # 1. Database starts completely empty of blood banks and requests
    assert client.get("/api/blood-finder/blood-banks", headers=p_headers).json()["total"] == 0
    assert client.get("/api/blood-finder/requests", headers=p_headers).json()["total"] == 0

    # 2. Time API & e-RaktKosh integration status endpoints respond cleanly in local timezone
    t_res = client.get("/api/blood-finder/time?tz=Asia/Kolkata", headers=p_headers)
    assert t_res.status_code == 200
    t_data = t_res.json()
    assert "+05:30" in t_data["timestamp"]
    assert t_data["timezone"] == "Asia/Kolkata"
    assert isinstance(t_data["epoch_ms"], int)

    int_res = client.get("/api/blood-finder/integration-status", headers=p_headers)
    assert int_res.status_code == 200
    assert int_res.json()["configured"] is False

    # 3. Unverified patient blood group must NEVER be assumed for blood request
    p_unverified = client.post(
        "/api/patients",
        headers=a_headers,
        json={
            "full_name": "Unverified Blood Patient",
            "blood_group": "O+",
            "blood_group_verified": False,
            "consent_given": True,
        },
    ).json()["patient"]["id"]

    req_res = client.post(
        "/api/blood-finder/requests",
        headers=p_headers,
        json={
            "patient_id": p_unverified,
            "required_component": "Packed red blood cells (PRBC)",
            "required_quantity": 2,
            "accident_location": "MG Road, Bengaluru",
            "accident_latitude": 12.9756,
            "accident_longitude": 77.6066,
            "requesting_hospital": "Bowring Hospital",
            "request_priority": "Critical",
        },
    )
    assert req_res.status_code == 201
    req_data = req_res.json()
    assert req_data["patient_blood_group"] == "Unverified / Unknown"
    assert req_data["blood_group_verified"] == 0
    assert req_data["status"] == "Pending"

    # 4. Register two blood banks at distinct distances; paramedic cannot register blood banks
    forbid = client.post(
        "/api/blood-finder/blood-banks",
        headers=p_headers,
        json={
            "name": "Unauthorized Paramedic Bank",
            "address": "Test",
            "latitude": 12.97,
            "longitude": 77.60,
            "contact_number": "9999999999",
        },
    )
    assert forbid.status_code == 403

    far_bank = client.post(
        "/api/blood-finder/blood-banks",
        headers=a_headers,
        json={
            "name": "Far Trauma Blood Centre",
            "address": "Electronic City, Bengaluru",
            "latitude": 12.8452,
            "longitude": 77.6602,
            "contact_number": "+91-80-1111-1111",
            "verification_status": "Verified",
        },
    ).json()

    near_bank = client.post(
        "/api/blood-finder/blood-banks",
        headers=a_headers,
        json={
            "name": "Central Trauma Blood Bank",
            "address": "Shivajinagar, Bengaluru",
            "latitude": 12.9815,
            "longitude": 77.6048,
            "contact_number": "+91-80-2222-2222",
            "verification_status": "Verified",
        },
    ).json()

    # Without inventory, availability must strictly state "Availability not verified"
    nearby_no_live = client.get(
        "/api/blood-finder/nearby?lat=12.9756&lon=77.6066&radius_km=30&include_live_map=false",
        headers=p_headers,
    ).json()
    assert nearby_no_live["total_results"] == 2
    assert nearby_no_live["blood_banks"][0]["name"] == "Central Trauma Blood Bank"
    assert nearby_no_live["blood_banks"][0]["distance_km"] < nearby_no_live["blood_banks"][1]["distance_km"]
    assert nearby_no_live["blood_banks"][0]["availability_status"] == "Availability not verified"

    # Update verified stock on near bank
    inv_res = client.post(
        f"/api/blood-finder/blood-banks/{near_bank['id']}/inventory",
        headers=a_headers,
        json={
            "items": [
                {
                    "blood_group": "O+",
                    "component": "Packed red blood cells (PRBC)",
                    "units_available": 6,
                    "is_verified": True,
                    "data_source": "Direct Blood Bank Confirmation",
                }
            ]
        },
    )
    assert inv_res.status_code == 200
    assert inv_res.json()["availability_status"] == "Verified Stock Recorded"

    # 5. Contact blood bank & update lifecycle status
    c_res = client.post(
        f"/api/blood-finder/requests/{req_data['id']}/contacts",
        headers=p_headers,
        json={
            "blood_bank_id": near_bank["id"],
            "blood_bank_name": near_bank["name"],
            "contact_number": near_bank["contact_number"],
            "distance_km": 0.7,
            "contact_method": "Phone Call",
            "response_summary": "Duty officer confirmed 2 PRBC units reserved pending cross-match.",
            "confirmed_availability": "Confirmed",
            "confirmed_units": 2,
        },
    )
    assert c_res.status_code == 201
    assert c_res.json()["status"] == "Availability confirmed"
    assert len(c_res.json()["contacts"]) == 1

    s_res = client.patch(
        f"/api/blood-finder/requests/{req_data['id']}/status",
        headers=p_headers,
        json={"new_status": "Blood arranged", "update_note": "Ambulance courier dispatched"},
    )
    assert s_res.status_code == 200
    assert s_res.json()["status"] == "Blood arranged"
    assert len(s_res.json()["updates"]) >= 3


def test_ml_patient_importer_idempotent(client: TestClient):
    """Verify explicit admin ML case import registers 100 patients with biometric enrollment idempotently."""
    admin_token = _login(client, "admin", settings.DEFAULT_ADMIN_PASSWORD)
    paramedic_token = _login(client, "paramedic", settings.DEFAULT_PARAMEDIC_PASSWORD)
    a_headers = {"Authorization": f"Bearer {admin_token}"}
    p_headers = {"Authorization": f"Bearer {paramedic_token}"}

    # Paramedic cannot trigger bulk import
    assert client.post("/api/patients/import-ml-cases", headers=p_headers).status_code == 403

    res1 = client.post("/api/patients/import-ml-cases", headers=a_headers)
    assert res1.status_code == 200
    data1 = res1.json()
    assert data1["imported"] == 100
    assert data1["skipped"] == 0

    # Re-running skips all 100 cleanly (zero duplicates)
    res2 = client.post("/api/patients/import-ml-cases", headers=a_headers)
    assert res2.status_code == 200
    assert res2.json()["imported"] == 0
    assert res2.json()["skipped"] == 100

    # All 100 are enrolled for simulated biometric identification
    cands = client.get("/api/biometric/enrolled-candidates", headers=p_headers).json()
    assert cands["total"] == 100


def test_external_hardware_scanner_live_status(client: TestClient):
    """Verify external hardware scanner connect, probe honesty, live status across routes, and disconnect."""
    from biometric.interface import reset_hardware_scanner_state

    reset_hardware_scanner_state()
    paramedic_token = _login(client, "paramedic", settings.DEFAULT_PARAMEDIC_PASSWORD)
    p_headers = {"Authorization": f"Bearer {paramedic_token}"}

    # Starts disconnected
    st0 = client.get("/api/biometric/status", headers=p_headers).json()
    assert st0["active_mode"] == "SIMULATION"
    assert st0["hardware_sdk"]["connected"] is False

    # Probing an unreachable local SDK endpoint honestly returns connected=False
    probe_res = client.post(
        "/api/biometric/hardware/probe",
        headers=p_headers,
        json={"sdk_endpoint": "http://127.0.0.1:59999/rd/info"},
    )
    assert probe_res.status_code == 200
    assert probe_res.json()["connected"] is False

    # Register a genuine WebUSB hardware scanner session
    conn_res = client.post(
        "/api/biometric/hardware/connect",
        headers=p_headers,
        json={
            "device_name": "SecuGen Hamster Pro 20",
            "transport": "WebUSB",
            "vendor_id": "0x1162",
            "product_id": "0x2200",
        },
    )
    assert conn_res.status_code == 200
    conn_data = conn_res.json()
    assert conn_data["active_mode"] == "HARDWARE_CONNECTED"
    assert conn_data["hardware_sdk"]["connected"] is True
    assert conn_data["hardware_sdk"]["device_name"] == "SecuGen Hamster Pro 20"
    assert conn_data["hardware_sdk"]["sdk_driver_verified"] is False

    # Dashboard reflects LIVE connected device too
    dash = client.get("/api/dashboard/summary", headers=p_headers).json()
    assert dash["scanner_status"]["active_mode"] == "HARDWARE_CONNECTED"
    assert dash["scanner_status"]["hardware_sdk"]["connected"] is True

    # Heartbeat preserves live state
    hb = client.post("/api/biometric/hardware/heartbeat", headers=p_headers).json()
    assert hb["hardware_sdk"]["connected"] is True

    # Disconnect returns live state to Simulation standby
    disc = client.post("/api/biometric/hardware/disconnect", headers=p_headers).json()
    assert disc["active_mode"] == "SIMULATION"
    assert disc["hardware_sdk"]["connected"] is False


def test_firebase_firestore_database_adapter(monkeypatch):
    """Verify Firebase Cloud Firestore CRUD, counter IDs, filter matching, and ordering via in-memory fake client."""
    import backend.database as db_mod

    store: dict = {}

    class FakeSnap:
        def __init__(self, col: str, doc_id: str, data):
            self.id = doc_id
            self._data = dict(data) if data is not None else None
            self.exists = data is not None
            self.reference = FakeDocRef(col, doc_id)

        def to_dict(self):
            return dict(self._data) if self._data is not None else None

    class FakeDocRef:
        def __init__(self, col: str, doc_id: str):
            self.col = col
            self.id = doc_id

        def get(self, transaction=None):
            return FakeSnap(self.col, self.id, store.get(self.col, {}).get(self.id))

        def set(self, data: dict):
            store.setdefault(self.col, {})[self.id] = dict(data)

        def update(self, updates: dict):
            store.setdefault(self.col, {})[self.id].update(updates)

        def delete(self):
            store.get(self.col, {}).pop(self.id, None)

    class FakeCollection:
        def __init__(self, name: str):
            self.name = name

        def document(self, doc_id: str):
            return FakeDocRef(self.name, doc_id)

        def stream(self):
            return [FakeSnap(self.name, k, v) for k, v in store.get(self.name, {}).items()]

    class FakeTransaction:
        def set(self, ref: FakeDocRef, data: dict):
            ref.set(data)

    class FakeFirestore:
        def collection(self, name: str):
            return FakeCollection(name)

        def transaction(self):
            return FakeTransaction()

    monkeypatch.setattr(db_mod, "firebase_firestore", type("FF", (), {"transactional": staticmethod(lambda fn: fn)})())
    mgr = db_mod.DatabaseManager.__new__(db_mod.DatabaseManager)
    mgr.db_mode = "firebase"
    mgr.sqlite_path = db.sqlite_path
    mgr.supabase = None
    mgr.firestore = FakeFirestore()
    mgr.firebase_project_id = "demo-emergencyrx-firebase"
    mgr.db_error = None

    mgr.init_schema()
    u1 = mgr.insert_row("users", {"username": "admin", "is_active": 1})
    u2 = mgr.insert_row("users", {"username": "paramedic", "is_active": True})
    assert u1["id"] == 1
    assert u2["id"] == 2
    assert mgr.count_rows("users", {"is_active": True}) == 2
    assert mgr.query_one("users", {"username": "paramedic"})["id"] == 2
    ordered = mgr.query_all("users", order_by="id", desc=True)
    assert [r["id"] for r in ordered] == [2, 1]
    assert mgr.update_rows("users", {"id": 2}, {"is_active": False}) == 1
    assert mgr.count_rows("users", {"is_active": True}) == 1
    assert mgr.delete_rows("users", {"id": 1}) == 1
    assert mgr.count_rows("users") == 1
