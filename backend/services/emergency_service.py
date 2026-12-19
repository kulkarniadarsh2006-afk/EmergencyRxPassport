"""Emergency report generation, multi-agent execution, and handover service."""

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import HTTPException
from ai_agents.orchestrator import run_emergency_multi_agent_pipeline
from backend.database import db
from backend.services.patient_service import get_patient_full_profile


def generate_emergency_report(
    patient_id: int,
    actor: Dict[str, Any],
    identification_log_id: Optional[int] = None,
    target_hospital_id: Optional[int] = None,
    notes: str = "",
) -> Dict[str, Any]:
    """Run multi-agent pipeline and persist a structured emergency report."""
    profile = get_patient_full_profile(patient_id)
    target_hospital = None
    if target_hospital_id is not None:
        target_hospital = db.query_one("hospitals", {"id": target_hospital_id})
        if not target_hospital:
            raise HTTPException(status_code=404, detail="Selected hospital not found.")

    ident_log = (
        db.query_one("emergency_identification_logs", {"id": identification_log_id})
        if identification_log_id
        else None
    )

    pipeline_output = run_emergency_multi_agent_pipeline(
        profile=profile,
        operator_name=actor["full_name"],
        target_hospital=target_hospital,
    )

    now = datetime.now(timezone.utc).isoformat()
    report_uid = f"RPT-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

    payload = {
        "report_uid": report_uid,
        "generated_at": now,
        "paramedic": {
            "id": actor["id"],
            "name": actor["full_name"],
            "role": actor["role"],
            "badge_or_license": actor.get("badge_or_license"),
        },
        "identification_result": {
            "log_uid": ident_log.get("log_uid") if ident_log else "DIRECT_PROFILE_REPORT",
            "scanner_mode": ident_log.get("scanner_mode") if ident_log else "MANUAL_RECORD_LOOKUP",
            "status": ident_log.get("status") if ident_log else "VERIFIED_LOOKUP",
            "confidence_score": ident_log.get("confidence_score") if ident_log else None,
        },
        "notes": notes,
        "patient_profile": profile,
        "multi_agent_output": pipeline_output,
    }

    row = db.insert_row(
        "emergency_reports",
        {
            "report_uid": report_uid,
            "patient_id": patient_id,
            "identification_log_id": identification_log_id,
            "target_hospital_id": target_hospital_id,
            "generated_by_user_id": actor["id"],
            "generated_by_name": actor["full_name"],
            "report_payload_json": json.dumps(payload),
            "handover_status": "Dispatched" if target_hospital_id else "Generated",
            "created_at": now,
        },
    )

    return _hydrate_report(row)


def _hydrate_report(row: Dict[str, Any]) -> Dict[str, Any]:
    payload = {}
    try:
        payload = json.loads(row.get("report_payload_json") or "{}")
    except json.JSONDecodeError:
        payload = {}

    hospital = (
        db.query_one("hospitals", {"id": row["target_hospital_id"]})
        if row.get("target_hospital_id")
        else None
    )

    return {
        "id": int(row["id"]),
        "report_uid": row["report_uid"],
        "patient_id": int(row["patient_id"]),
        "identification_log_id": row.get("identification_log_id"),
        "target_hospital_id": row.get("target_hospital_id"),
        "target_hospital": hospital,
        "generated_by_name": row.get("generated_by_name"),
        "handover_status": row.get("handover_status", "Generated"),
        "created_at": row.get("created_at"),
        "payload": payload,
    }


def list_emergency_reports() -> List[Dict[str, Any]]:
    """Return all emergency reports newest first."""
    rows = db.query_all("emergency_reports", order_by="id", desc=True)
    return [_hydrate_report(r) for r in rows]


def get_emergency_report(report_id: int) -> Dict[str, Any]:
    """Fetch a single hydrated emergency report."""
    row = db.query_one("emergency_reports", {"id": report_id})
    if not row:
        raise HTTPException(status_code=404, detail="Emergency report not found.")
    return _hydrate_report(row)
