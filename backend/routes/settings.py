"""System settings, database engine status, Firebase migration, testing mode toggle, and audit log routes."""

from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from backend.config import settings
from backend.database import db
from backend.security.audit import record_audit_log
from backend.security.auth import get_current_user, require_roles

router = APIRouter(prefix="/api/settings", tags=["Settings & Audit"])


class TestingModeToggle(BaseModel):
    enabled: bool


@router.get("")
def get_settings_info(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Return platform configuration, encryption/DB mode, Firebase state, and compliance disclaimers."""
    return {
        "app_name": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "database_mode": db.db_mode,
        "configured_db_mode": settings.DB_MODE,
        "firebase_connected": db.db_mode == "firebase" and db.firestore is not None,
        "firebase_project_id": db.firebase_project_id or settings.FIREBASE_PROJECT_ID or None,
        "database_error": db.db_error,
        "encryption_algorithm": "Fernet AES-128-CBC + HMAC-SHA256 (At-Rest PII/Medical Fields)",
        "biometric_storage_policy": "Protected template hash + encrypted descriptor only; raw fingerprint images are NEVER stored.",
        "testing_mode_enabled": settings.TESTING_MODE_ENABLED,
        "prototype_notice": (
            "EmergencyRx Passport is an educational/demonstration prototype. It is NOT clinically "
            "validated or certified for production healthcare deployment, and does not perform "
            "automated diagnoses or treatment recommendations."
        ),
        "user_role": current_user["role"],
    }


@router.post("/sync-sqlite-to-firebase")
def sync_sqlite_to_firebase(
    request: Request,
    current_user: Dict[str, Any] = Depends(require_roles(["admin"])),
) -> Dict[str, Any]:
    """Copy existing local SQLite clinical/operational tables into Cloud Firestore when Firebase mode is active."""
    if db.db_mode != "firebase" or db.firestore is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Firebase Firestore is not active. Configure DB_MODE=firebase and credentials first.",
        )
    if not db.sqlite_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No local SQLite database file found to migrate.",
        )

    tables_to_sync: List[str] = [
        "patients",
        "patient_medical_history",
        "patient_allergies",
        "patient_medications",
        "patient_surgeries",
        "emergency_contacts",
        "biometric_enrollments",
        "hospitals",
        "emergency_identification_logs",
        "emergency_reports",
        "blood_banks",
        "blood_inventory",
        "blood_requests",
        "blood_bank_contacts",
        "blood_request_updates",
    ]
    copied: Dict[str, int] = {}
    with db.connection() as conn:
        for table in tables_to_sync:
            if db.count_rows(table) > 0:
                copied[table] = 0
                continue
            rows = conn.execute(f"SELECT * FROM {table} ORDER BY id ASC").fetchall()
            count = 0
            for r in rows:
                db.insert_row(table, dict(r))
                count += 1
            copied[table] = count

    record_audit_log(
        action="FIREBASE_SQLITE_MIGRATION",
        resource_type="settings",
        user=current_user,
        resource_id="firebase",
        details=f"Synced SQLite tables to Firestore: {copied}",
        request=request,
    )
    return {"migrated_rows": copied}


@router.post("/testing-mode")
def toggle_testing_mode(
    payload: TestingModeToggle,
    request: Request,
    current_user: Dict[str, Any] = Depends(require_roles(["admin"])),
) -> Dict[str, Any]:
    """Enable or disable isolated Testing Sandbox Mode (Administrator only, disabled by default)."""
    settings.TESTING_MODE_ENABLED = payload.enabled
    record_audit_log(
        action="TESTING_MODE_TOGGLED",
        resource_type="settings",
        user=current_user,
        resource_id="testing_mode",
        details=f"Testing Sandbox Mode set to {payload.enabled}",
        request=request,
    )
    return {"testing_mode_enabled": settings.TESTING_MODE_ENABLED}


@router.get("/audit-logs")
def get_audit_logs(
    current_user: Dict[str, Any] = Depends(require_roles(["admin"])),
) -> Dict[str, Any]:
    """Retrieve immutable security and medical-record access audit logs (Administrator only)."""
    logs = db.query_all("audit_logs", order_by="id", desc=True, limit=100)
    return {"logs": logs, "total": len(logs)}
