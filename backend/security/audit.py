"""Audit logging service for security, privacy, and medical record access tracking."""

from typing import Any, Dict, Optional
from fastapi import Request
from backend.database import db


def record_audit_log(
    action: str,
    resource_type: str,
    user: Optional[Dict[str, Any]] = None,
    resource_id: Optional[str] = None,
    details: Optional[str] = None,
    request: Optional[Request] = None,
) -> None:
    """Write an immutable audit event to audit_logs."""
    ip_address = "127.0.0.1"
    if request and request.client:
        ip_address = request.client.host or "127.0.0.1"

    db.insert_row(
        "audit_logs",
        {
            "user_id": user["id"] if user else None,
            "username": user["username"] if user else "system",
            "user_role": user["role"] if user else "system",
            "action": action,
            "resource_type": resource_type,
            "resource_id": str(resource_id) if resource_id is not None else None,
            "details": details,
            "ip_address": ip_address,
        },
    )
