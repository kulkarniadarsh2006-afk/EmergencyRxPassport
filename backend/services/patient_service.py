"""Patient registration, encryption/decryption, profile retrieval, and biometric enrollment service."""

import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import HTTPException, status
from backend.database import db
from backend.schemas.patient import PatientCreate, PatientUpdate
from backend.security.encryption import decrypt_field, encrypt_field
from biometric.simulation import SimulatedBiometricScanner


def _compute_age(dob_str: Optional[str], provided_age: Optional[int]) -> Optional[int]:
    """Compute age from YYYY-MM-DD DOB if age is not explicitly given."""
    if provided_age is not None:
        return provided_age
    if not dob_str:
        return None
    try:
        dob = date.fromisoformat(dob_str.strip())
        today = date.today()
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    except ValueError:
        return None


def _generate_patient_uid() -> str:
    """Generate a unique patient identification number e.g. ERX-2026-A1B2C3."""
    year = datetime.now(timezone.utc).year
    for _ in range(10):
        candidate = f"ERX-{year}-{uuid.uuid4().hex[:6].upper()}"
        if not db.query_one("patients", {"patient_uid": candidate}):
            return candidate
    return f"ERX-{year}-{uuid.uuid4().hex[:8].upper()}"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def register_patient(payload: PatientCreate, actor: Dict[str, Any]) -> Dict[str, Any]:
    """Create a new patient record, encrypted medical history, related sub-tables, and optional simulated biometric enrollment."""
    if payload.enroll_biometric_simulation and not payload.consent_given:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit patient consent is required before biometric template enrollment.",
        )

    now = _now_iso()
    patient_uid = _generate_patient_uid()
    computed_age = _compute_age(payload.date_of_birth, payload.age)

    patient_row = db.insert_row(
        "patients",
        {
            "patient_uid": patient_uid,
            "full_name": payload.full_name.strip(),
            "date_of_birth": payload.date_of_birth,
            "age": computed_age,
            "gender": payload.gender or "Unspecified",
            "phone_encrypted": encrypt_field(payload.phone),
            "address_encrypted": encrypt_field(payload.address),
            "blood_group": payload.blood_group or "Unknown",
            "blood_group_verified": 1 if payload.blood_group_verified else 0,
            "record_status": payload.record_status,
            "data_source": payload.data_source or "Patient Self-Report",
            "consent_given": 1 if payload.consent_given else 0,
            "consent_timestamp": now if payload.consent_given else None,
            "created_by": actor["id"],
            "created_at": now,
            "updated_at": now,
        },
    )
    patient_id = int(patient_row["id"])

    db.insert_row(
        "patient_medical_history",
        {
            "patient_id": patient_id,
            "existing_conditions_encrypted": encrypt_field(payload.existing_conditions),
            "chronic_diseases_encrypted": encrypt_field(payload.chronic_diseases),
            "relevant_history_encrypted": encrypt_field(payload.relevant_history),
            "additional_notes_encrypted": encrypt_field(payload.additional_notes),
            "source": payload.data_source or "Patient Self-Report",
            "verification_status": payload.medical_history_verification
            if payload.medical_history_verification in {"Verified", "Patient-Reported", "Unknown"}
            else "Patient-Reported",
            "last_updated_at": now,
        },
    )

    for a in payload.allergies:
        db.insert_row(
            "patient_allergies",
            {
                "patient_id": patient_id,
                "allergen": a.allergen.strip(),
                "reaction": (a.reaction or "").strip(),
                "severity": a.severity,
                "source": a.source,
                "verification_status": a.verification_status,
                "recorded_at": now,
            },
        )

    for m in payload.medications:
        db.insert_row(
            "patient_medications",
            {
                "patient_id": patient_id,
                "medication_name": m.medication_name.strip(),
                "dosage": (m.dosage or "").strip(),
                "frequency": (m.frequency or "").strip(),
                "status": m.status,
                "source": m.source,
                "verification_status": m.verification_status,
                "recorded_at": now,
            },
        )

    for s in payload.surgeries:
        db.insert_row(
            "patient_surgeries",
            {
                "patient_id": patient_id,
                "procedure_name": s.procedure_name.strip(),
                "surgery_date": (s.surgery_date or "").strip(),
                "notes": (s.notes or "").strip(),
                "source": s.source,
                "verification_status": s.verification_status,
                "recorded_at": now,
            },
        )

    for c in payload.emergency_contacts:
        db.insert_row(
            "emergency_contacts",
            {
                "patient_id": patient_id,
                "contact_name": c.contact_name.strip(),
                "relationship": (c.relationship or "").strip(),
                "phone_encrypted": encrypt_field(c.phone) or "",
                "is_primary": 1 if c.is_primary else 0,
                "source": c.source,
                "verification_status": c.verification_status,
            },
        )

    if payload.enroll_biometric_simulation and payload.consent_given:
        enroll_patient_biometric_simulation(
            patient_id=patient_id,
            consent_signed=True,
            finger_label=payload.finger_label,
            actor=actor,
        )

    return get_patient_full_profile(patient_id)


def enroll_patient_biometric_simulation(
    patient_id: int,
    consent_signed: bool,
    finger_label: str,
    actor: Dict[str, Any],
) -> Dict[str, Any]:
    """Enroll a simulated protected biometric template for an existing patient after consent."""
    if not consent_signed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Patient consent must be signed prior to biometric enrollment.",
        )

    patient = db.query_one("patients", {"id": patient_id})
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found.")

    scanner = SimulatedBiometricScanner()
    tpl = scanner.enroll_template(patient["patient_uid"], finger_label)
    now = _now_iso()

    db.update_rows(
        "patients",
        {"id": patient_id},
        {"consent_given": 1, "consent_timestamp": patient.get("consent_timestamp") or now, "updated_at": now},
    )

    existing = db.query_one("biometric_enrollments", {"patient_id": patient_id})
    if existing:
        db.update_rows(
            "biometric_enrollments",
            {"patient_id": patient_id},
            {
                "template_token_hash": tpl.template_hash,
                "template_encrypted": tpl.template_encrypted,
                "scanner_type": tpl.scanner_type,
                "finger_label": tpl.finger_label,
                "enrollment_status": "Enrolled",
                "consent_signed": 1,
                "enrolled_by": actor["id"],
                "enrolled_at": now,
            },
        )
    else:
        db.insert_row(
            "biometric_enrollments",
            {
                "patient_id": patient_id,
                "template_token_hash": tpl.template_hash,
                "template_encrypted": tpl.template_encrypted,
                "scanner_type": tpl.scanner_type,
                "finger_label": tpl.finger_label,
                "enrollment_status": "Enrolled",
                "consent_signed": 1,
                "enrolled_by": actor["id"],
                "enrolled_at": now,
            },
        )

    return db.query_one("biometric_enrollments", {"patient_id": patient_id}) or {}


def list_patients(
    search: Optional[str] = None,
    blood_group: Optional[str] = None,
    record_status: Optional[str] = None,
    enrolled_only: bool = False,
) -> List[Dict[str, Any]]:
    """List patients with optional search by name or patient_uid and metadata filters."""
    patients = db.query_all("patients", order_by="id", desc=True)
    enrollments = {
        int(e["patient_id"]): e for e in db.query_all("biometric_enrollments")
    }

    results: List[Dict[str, Any]] = []
    search_q = (search or "").strip().lower()

    for p in patients:
        if search_q:
            if (
                search_q not in (p.get("full_name") or "").lower()
                and search_q not in (p.get("patient_uid") or "").lower()
            ):
                continue
        if blood_group and blood_group != "ALL" and p.get("blood_group") != blood_group:
            continue
        if record_status and record_status != "ALL" and p.get("record_status") != record_status:
            continue

        bio = enrollments.get(int(p["id"]))
        is_enrolled = bool(bio and bio.get("enrollment_status") == "Enrolled")
        if enrolled_only and not is_enrolled:
            continue

        results.append(
            {
                "id": int(p["id"]),
                "patient_uid": p["patient_uid"],
                "full_name": p["full_name"],
                "age": p.get("age"),
                "date_of_birth": p.get("date_of_birth"),
                "gender": p.get("gender", "Unspecified"),
                "blood_group": p.get("blood_group", "Unknown"),
                "blood_group_verified": bool(p.get("blood_group_verified")),
                "record_status": p.get("record_status", "Patient-Reported"),
                "data_source": p.get("data_source", "Patient Self-Report"),
                "consent_given": bool(p.get("consent_given")),
                "biometric_enrolled": is_enrolled,
                "biometric_finger_label": bio.get("finger_label") if is_enrolled else None,
                "created_at": p.get("created_at"),
                "updated_at": p.get("updated_at"),
            }
        )

    return results


def get_patient_full_profile(patient_id: int) -> Dict[str, Any]:
    """Retrieve and decrypt a complete patient profile and all related clinical tables."""
    p = db.query_one("patients", {"id": patient_id})
    if not p:
        raise HTTPException(status_code=404, detail="Patient record not found.")

    hist = db.query_one("patient_medical_history", {"patient_id": patient_id})
    allergies = db.query_all("patient_allergies", filters={"patient_id": patient_id}, order_by="id")
    medications = db.query_all("patient_medications", filters={"patient_id": patient_id}, order_by="id")
    surgeries = db.query_all("patient_surgeries", filters={"patient_id": patient_id}, order_by="id")
    contacts_raw = db.query_all("emergency_contacts", filters={"patient_id": patient_id}, order_by="id")
    bio = db.query_one("biometric_enrollments", {"patient_id": patient_id})

    contacts = [
        {
            "id": c["id"],
            "contact_name": c["contact_name"],
            "relationship": c.get("relationship", ""),
            "phone": decrypt_field(c.get("phone_encrypted")),
            "is_primary": bool(c.get("is_primary")),
            "source": c.get("source", "Patient Self-Report"),
            "verification_status": c.get("verification_status", "Patient-Reported"),
        }
        for c in contacts_raw
    ]

    decrypted_history = {
        "existing_conditions": decrypt_field(hist.get("existing_conditions_encrypted")) if hist else "",
        "chronic_diseases": decrypt_field(hist.get("chronic_diseases_encrypted")) if hist else "",
        "relevant_history": decrypt_field(hist.get("relevant_history_encrypted")) if hist else "",
        "additional_notes": decrypt_field(hist.get("additional_notes_encrypted")) if hist else "",
        "source": hist.get("source", p.get("data_source", "Patient Self-Report")) if hist else "Unknown",
        "verification_status": hist.get("verification_status", "Unknown") if hist else "Unknown",
        "last_updated_at": hist.get("last_updated_at") if hist else p.get("updated_at"),
    }

    return {
        "patient": {
            "id": int(p["id"]),
            "patient_uid": p["patient_uid"],
            "full_name": p["full_name"],
            "date_of_birth": p.get("date_of_birth"),
            "age": p.get("age"),
            "gender": p.get("gender", "Unspecified"),
            "phone": decrypt_field(p.get("phone_encrypted")),
            "address": decrypt_field(p.get("address_encrypted")),
            "blood_group": p.get("blood_group", "Unknown"),
            "blood_group_verified": bool(p.get("blood_group_verified")),
            "record_status": p.get("record_status", "Patient-Reported"),
            "data_source": p.get("data_source", "Patient Self-Report"),
            "consent_given": bool(p.get("consent_given")),
            "consent_timestamp": p.get("consent_timestamp"),
            "created_at": p.get("created_at"),
            "updated_at": p.get("updated_at"),
        },
        "medical_history": decrypted_history,
        "allergies": allergies,
        "medications": medications,
        "surgeries": surgeries,
        "emergency_contacts": contacts,
        "biometric_enrollment": {
            "enrolled": bool(bio and bio.get("enrollment_status") == "Enrolled"),
            "scanner_type": bio.get("scanner_type") if bio else None,
            "finger_label": bio.get("finger_label") if bio else None,
            "enrollment_status": bio.get("enrollment_status") if bio else "Not Enrolled",
            "enrolled_at": bio.get("enrolled_at") if bio else None,
            "template_hash_preview": f"{bio['template_token_hash'][:14]}..." if bio else None,
        },
    }


def update_patient(patient_id: int, payload: PatientUpdate) -> Dict[str, Any]:
    """Update patient core info, medical history, and optional sub-collections."""
    existing = db.query_one("patients", {"id": patient_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Patient record not found.")

    now = _now_iso()
    patient_updates: Dict[str, Any] = {"updated_at": now}

    if payload.full_name is not None:
        patient_updates["full_name"] = payload.full_name.strip()
    if payload.date_of_birth is not None:
        patient_updates["date_of_birth"] = payload.date_of_birth
    if payload.age is not None or payload.date_of_birth is not None:
        patient_updates["age"] = _compute_age(
            payload.date_of_birth if payload.date_of_birth is not None else existing.get("date_of_birth"),
            payload.age,
        )
    if payload.gender is not None:
        patient_updates["gender"] = payload.gender
    if payload.phone is not None:
        patient_updates["phone_encrypted"] = encrypt_field(payload.phone)
    if payload.address is not None:
        patient_updates["address_encrypted"] = encrypt_field(payload.address)
    if payload.blood_group is not None:
        patient_updates["blood_group"] = payload.blood_group
    if payload.blood_group_verified is not None:
        patient_updates["blood_group_verified"] = 1 if payload.blood_group_verified else 0
    if payload.record_status is not None:
        patient_updates["record_status"] = payload.record_status
    if payload.data_source is not None:
        patient_updates["data_source"] = payload.data_source
    if payload.consent_given is not None:
        patient_updates["consent_given"] = 1 if payload.consent_given else 0
        if payload.consent_given and not existing.get("consent_timestamp"):
            patient_updates["consent_timestamp"] = now

    db.update_rows("patients", {"id": patient_id}, patient_updates)

    hist_updates: Dict[str, Any] = {}
    if payload.existing_conditions is not None:
        hist_updates["existing_conditions_encrypted"] = encrypt_field(payload.existing_conditions)
    if payload.chronic_diseases is not None:
        hist_updates["chronic_diseases_encrypted"] = encrypt_field(payload.chronic_diseases)
    if payload.relevant_history is not None:
        hist_updates["relevant_history_encrypted"] = encrypt_field(payload.relevant_history)
    if payload.additional_notes is not None:
        hist_updates["additional_notes_encrypted"] = encrypt_field(payload.additional_notes)
    if payload.data_source is not None:
        hist_updates["source"] = payload.data_source
    if payload.medical_history_verification is not None:
        hist_updates["verification_status"] = payload.medical_history_verification

    if hist_updates:
        hist_updates["last_updated_at"] = now
        if db.query_one("patient_medical_history", {"patient_id": patient_id}):
            db.update_rows("patient_medical_history", {"patient_id": patient_id}, hist_updates)
        else:
            db.insert_row("patient_medical_history", {"patient_id": patient_id, **hist_updates})

    if payload.allergies is not None:
        db.delete_rows("patient_allergies", {"patient_id": patient_id})
        for a in payload.allergies:
            db.insert_row(
                "patient_allergies",
                {
                    "patient_id": patient_id,
                    "allergen": a.allergen.strip(),
                    "reaction": (a.reaction or "").strip(),
                    "severity": a.severity,
                    "source": a.source,
                    "verification_status": a.verification_status,
                    "recorded_at": now,
                },
            )

    if payload.medications is not None:
        db.delete_rows("patient_medications", {"patient_id": patient_id})
        for m in payload.medications:
            db.insert_row(
                "patient_medications",
                {
                    "patient_id": patient_id,
                    "medication_name": m.medication_name.strip(),
                    "dosage": (m.dosage or "").strip(),
                    "frequency": (m.frequency or "").strip(),
                    "status": m.status,
                    "source": m.source,
                    "verification_status": m.verification_status,
                    "recorded_at": now,
                },
            )

    if payload.surgeries is not None:
        db.delete_rows("patient_surgeries", {"patient_id": patient_id})
        for s in payload.surgeries:
            db.insert_row(
                "patient_surgeries",
                {
                    "patient_id": patient_id,
                    "procedure_name": s.procedure_name.strip(),
                    "surgery_date": (s.surgery_date or "").strip(),
                    "notes": (s.notes or "").strip(),
                    "source": s.source,
                    "verification_status": s.verification_status,
                    "recorded_at": now,
                },
            )

    if payload.emergency_contacts is not None:
        db.delete_rows("emergency_contacts", {"patient_id": patient_id})
        for c in payload.emergency_contacts:
            db.insert_row(
                "emergency_contacts",
                {
                    "patient_id": patient_id,
                    "contact_name": c.contact_name.strip(),
                    "relationship": (c.relationship or "").strip(),
                    "phone_encrypted": encrypt_field(c.phone) or "",
                    "is_primary": 1 if c.is_primary else 0,
                    "source": c.source,
                    "verification_status": c.verification_status,
                },
            )

    return get_patient_full_profile(patient_id)
