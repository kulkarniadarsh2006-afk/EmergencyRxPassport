"""Hospital directory and handover management routes."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException, Request, status
from backend.database import db
from backend.schemas.hospital import HospitalCreate, HospitalUpdate
from backend.security.audit import record_audit_log
from backend.security.auth import get_current_user, require_roles

router = APIRouter(prefix="/api/hospitals", tags=["Hospital Management"])


@router.get("")
def list_hospitals(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """List all registered hospitals (empty by default until added)."""
    rows = db.query_all("hospitals", order_by="id", desc=True)
    return {"hospitals": rows, "total": len(rows)}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_hospital(
    payload: HospitalCreate,
    request: Request,
    current_user: Dict[str, Any] = Depends(require_roles(["admin", "hospital_staff"])),
) -> Dict[str, Any]:
    """Add a hospital facility to the EmergencyRx Passport directory."""
    code = (
        payload.hospital_code.strip().upper()
        if payload.hospital_code and payload.hospital_code.strip()
        else f"HOSP-{uuid.uuid4().hex[:6].upper()}"
    )
    if db.query_one("hospitals", {"hospital_code": code}):
        raise HTTPException(status_code=400, detail="Hospital code already exists.")

    row = db.insert_row(
        "hospitals",
        {
            "hospital_code": code,
            "name": payload.name.strip(),
            "location": payload.location.strip(),
            "contact_number": payload.contact_number.strip(),
            "emergency_dept_contact": payload.emergency_dept_contact.strip(),
            "status": payload.status,
            "created_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    record_audit_log(
        action="HOSPITAL_CREATED",
        resource_type="hospital",
        user=current_user,
        resource_id=code,
        details=f"Added hospital '{payload.name}'",
        request=request,
    )
    return row


@router.put("/{hospital_id}")
def update_hospital(
    hospital_id: int,
    payload: HospitalUpdate,
    request: Request,
    current_user: Dict[str, Any] = Depends(require_roles(["admin", "hospital_staff"])),
) -> Dict[str, Any]:
    """Update hospital contact or emergency department status."""
    existing = db.query_one("hospitals", {"id": hospital_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Hospital not found.")

    updates: Dict[str, Any] = {}
    if payload.name is not None:
        updates["name"] = payload.name.strip()
    if payload.location is not None:
        updates["location"] = payload.location.strip()
    if payload.contact_number is not None:
        updates["contact_number"] = payload.contact_number.strip()
    if payload.emergency_dept_contact is not None:
        updates["emergency_dept_contact"] = payload.emergency_dept_contact.strip()
    if payload.status is not None and payload.status in {"Active", "Divert", "Inactive"}:
        updates["status"] = payload.status

    if updates:
        db.update_rows("hospitals", {"id": hospital_id}, updates)
    record_audit_log(
        action="HOSPITAL_UPDATED",
        resource_type="hospital",
        user=current_user,
        resource_id=existing["hospital_code"],
        details=f"Updated hospital '{existing['name']}'",
        request=request,
    )
    return db.query_one("hospitals", {"id": hospital_id}) or existing


@router.delete("/{hospital_id}")
def delete_hospital(
    hospital_id: int,
    request: Request,
    current_user: Dict[str, Any] = Depends(require_roles(["admin"])),
) -> Dict[str, str]:
    """Delete a hospital from the directory (Administrator only)."""
    existing = db.query_one("hospitals", {"id": hospital_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Hospital not found.")
    db.delete_rows("hospitals", {"id": hospital_id})
    record_audit_log(
        action="HOSPITAL_DELETED",
        resource_type="hospital",
        user=current_user,
        resource_id=existing["hospital_code"],
        details=f"Removed hospital '{existing['name']}'",
        request=request,
    )
    return {"message": f"Hospital {existing['name']} removed."}
