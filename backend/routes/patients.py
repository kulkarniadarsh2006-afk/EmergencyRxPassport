"""Patient registration, directory, search, profile, and biometric enrollment routes."""

from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from backend.database import db
from backend.schemas.patient import BiometricEnrollRequest, PatientCreate, PatientUpdate
from backend.security.audit import record_audit_log
from backend.security.auth import get_current_user, require_roles
from backend.services.ml_patient_importer import import_ml_patient_cases
from backend.services.patient_service import (
    enroll_patient_biometric_simulation,
    get_patient_full_profile,
    list_patients,
    register_patient,
    update_patient,
)

router = APIRouter(prefix="/api/patients", tags=["Patients"])


@router.get("")
def get_patients(
    search: Optional[str] = Query(default=None),
    blood_group: Optional[str] = Query(default=None),
    record_status: Optional[str] = Query(default=None),
    enrolled_only: bool = Query(default=False),
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """List and search patients across the directory."""
    items = list_patients(
        search=search,
        blood_group=blood_group,
        record_status=record_status,
        enrolled_only=enrolled_only,
    )
    return {"patients": items, "total": len(items)}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_patient(
    payload: PatientCreate,
    request: Request,
    current_user: Dict[str, Any] = Depends(require_roles(["admin", "hospital_staff"])),
) -> Dict[str, Any]:
    """Register a new patient and encrypted emergency medical record."""
    profile = register_patient(payload, actor=current_user)
    record_audit_log(
        action="PATIENT_REGISTERED",
        resource_type="patient",
        user=current_user,
        resource_id=profile["patient"]["patient_uid"],
        details=f"Registered patient '{profile['patient']['full_name']}'",
        request=request,
    )
    return profile


@router.post("/import-ml-cases")
def import_user_ml_patient_cases(
    request: Request,
    current_user: Dict[str, Any] = Depends(require_roles(["admin"])),
) -> Dict[str, Any]:
    """Register all 100 user-provided ML patient case records idempotently."""
    summary = import_ml_patient_cases(actor=current_user)
    record_audit_log(
        action="ML_PATIENTS_IMPORTED",
        resource_type="patient",
        user=current_user,
        resource_id="ML-DATASET-100",
        details=f"Imported {summary['imported']} ML patient(s), skipped {summary['skipped']}",
        request=request,
    )
    return summary


@router.get("/{patient_id}")
def get_patient(
    patient_id: int,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Retrieve a single patient's complete decrypted profile."""
    profile = get_patient_full_profile(patient_id)
    record_audit_log(
        action="PATIENT_PROFILE_VIEWED",
        resource_type="patient",
        user=current_user,
        resource_id=profile["patient"]["patient_uid"],
        details="Accessed complete patient medical profile",
        request=request,
    )
    return profile


@router.put("/{patient_id}")
def edit_patient(
    patient_id: int,
    payload: PatientUpdate,
    request: Request,
    current_user: Dict[str, Any] = Depends(require_roles(["admin", "hospital_staff"])),
) -> Dict[str, Any]:
    """Update patient details and medical records."""
    profile = update_patient(patient_id, payload)
    record_audit_log(
        action="PATIENT_UPDATED",
        resource_type="patient",
        user=current_user,
        resource_id=profile["patient"]["patient_uid"],
        details="Updated patient record and/or medical information",
        request=request,
    )
    return profile


@router.delete("/{patient_id}")
def delete_patient(
    patient_id: int,
    request: Request,
    current_user: Dict[str, Any] = Depends(require_roles(["admin"])),
) -> Dict[str, str]:
    """Permanently delete a patient record (Administrator only)."""
    existing = db.query_one("patients", {"id": patient_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Patient record not found.")

    db.delete_rows("patients", {"id": patient_id})
    record_audit_log(
        action="PATIENT_DELETED",
        resource_type="patient",
        user=current_user,
        resource_id=existing["patient_uid"],
        details=f"Deleted patient '{existing['full_name']}'",
        request=request,
    )
    return {"message": f"Patient {existing['patient_uid']} deleted."}


@router.post("/{patient_id}/biometric-enroll")
def enroll_patient_biometric(
    patient_id: int,
    payload: BiometricEnrollRequest,
    request: Request,
    current_user: Dict[str, Any] = Depends(require_roles(["admin", "hospital_staff"])),
) -> Dict[str, Any]:
    """Enroll a simulated protected biometric template after signed patient consent."""
    enrollment = enroll_patient_biometric_simulation(
        patient_id=patient_id,
        consent_signed=payload.consent_signed,
        finger_label=payload.finger_label,
        actor=current_user,
    )
    record_audit_log(
        action="BIOMETRIC_SIM_ENROLLED",
        resource_type="biometric_enrollment",
        user=current_user,
        resource_id=str(patient_id),
        details=f"Enrolled simulated template ({payload.finger_label})",
        request=request,
    )
    return {
        "message": "Simulated biometric template enrolled with signed consent.",
        "enrollment": {
            "patient_id": enrollment.get("patient_id"),
            "scanner_type": enrollment.get("scanner_type"),
            "finger_label": enrollment.get("finger_label"),
            "enrollment_status": enrollment.get("enrollment_status"),
            "enrolled_at": enrollment.get("enrolled_at"),
        },
    }


@router.post("/{patient_id}/biometric-revoke")
def revoke_patient_biometric(
    patient_id: int,
    request: Request,
    current_user: Dict[str, Any] = Depends(require_roles(["admin"])),
) -> Dict[str, str]:
    """Revoke an enrolled biometric template (Administrator only)."""
    existing = db.query_one("biometric_enrollments", {"patient_id": patient_id})
    if not existing:
        raise HTTPException(status_code=404, detail="No biometric enrollment found for patient.")
    db.update_rows(
        "biometric_enrollments", {"patient_id": patient_id}, {"enrollment_status": "Revoked"}
    )
    record_audit_log(
        action="BIOMETRIC_REVOKED",
        resource_type="biometric_enrollment",
        user=current_user,
        resource_id=str(patient_id),
        details="Revoked biometric template enrollment",
        request=request,
    )
    return {"message": "Biometric enrollment revoked."}
