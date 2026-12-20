"""Dashboard summary and live operational metrics routes."""

from typing import Any, Dict
from fastapi import APIRouter, Depends
from backend.config import settings
from backend.database import db
from backend.security.auth import get_current_user
from biometric.interface import ExternalHardwareScannerAdapter
from biometric.simulation import SimulatedBiometricScanner

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/summary")
def get_dashboard_summary(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Return real-time database counts and recent activity.
    Strictly reflects actual stored rows (0 counts and empty lists on fresh launch).
    """
    total_patients = db.count_rows("patients")
    total_histories = db.count_rows("patient_medical_history")
    total_allergies = db.count_rows("patient_allergies")
    total_medications = db.count_rows("patient_medications")
    total_surgeries = db.count_rows("patient_surgeries")
    total_medical_records = (
        total_histories + total_allergies + total_medications + total_surgeries
    )
    total_biometric_enrollments = db.count_rows(
        "biometric_enrollments", {"enrollment_status": "Enrolled"}
    )
    total_identifications = db.count_rows("emergency_identification_logs")
    total_reports = db.count_rows("emergency_reports")
    total_hospitals = db.count_rows("hospitals")

    recent_patients = db.query_all("patients", order_by="id", desc=True, limit=5)
    recent_registrations = [
        {
            "id": int(p["id"]),
            "patient_uid": p["patient_uid"],
            "full_name": p["full_name"],
            "blood_group": p.get("blood_group", "Unknown"),
            "record_status": p.get("record_status", "Patient-Reported"),
            "created_at": p.get("created_at"),
        }
        for p in recent_patients
    ]

    recent_ident_rows = db.query_all(
        "emergency_identification_logs", order_by="id", desc=True, limit=5
    )
    patient_lookup = {
        int(p["id"]): p for p in db.query_all("patients")
    }
    recent_identifications = []
    for log in recent_ident_rows:
        pid = log.get("patient_id")
        pat = patient_lookup.get(int(pid)) if pid is not None else None
        recent_identifications.append(
            {
                "id": int(log["id"]),
                "log_uid": log["log_uid"],
                "patient_id": pid,
                "patient_uid": pat.get("patient_uid") if pat else None,
                "patient_name": pat.get("full_name") if pat else "Unmatched",
                "scanner_mode": log.get("scanner_mode"),
                "status": log.get("status"),
                "confidence_score": log.get("confidence_score"),
                "operator_name": log.get("operator_name"),
                "created_at": log.get("created_at"),
            }
        )

    sim_status = SimulatedBiometricScanner().get_status()
    hw_status = ExternalHardwareScannerAdapter().get_status()

    return {
        "counts": {
            "total_patients": total_patients,
            "total_medical_records": total_medical_records,
            "total_biometric_enrollments": total_biometric_enrollments,
            "total_identifications": total_identifications,
            "total_reports": total_reports,
            "total_hospitals": total_hospitals,
        },
        "recent_registrations": recent_registrations,
        "recent_identifications": recent_identifications,
        "scanner_status": {
            "active_mode": "HARDWARE_CONNECTED" if hw_status.connected else "SIMULATION",
            "simulation": sim_status.__dict__,
            "hardware_sdk": hw_status.__dict__,
        },
        "testing_mode_enabled": settings.TESTING_MODE_ENABLED,
        "user_role": current_user["role"],
    }
