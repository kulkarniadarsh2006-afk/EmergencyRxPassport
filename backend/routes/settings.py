"""System settings, security compliance info, testing mode toggle, and audit log routes."""

from typing import Any, Dict
from fastapi import APIRouter, Depends, Request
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
    """Return platform configuration, encryption/DB mode, and compliance disclaimers."""
    return {
        "app_name": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "database_mode": db.db_mode,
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
