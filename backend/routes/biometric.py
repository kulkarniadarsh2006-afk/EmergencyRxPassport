"""Biometric scanner status, simulated identification, and identification logs routes."""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List
from fastapi import APIRouter, Depends, HTTPException, Request, status
from ai_agents.orchestrator import run_emergency_multi_agent_pipeline
from backend.config import settings
from backend.database import db
from backend.schemas.biometric import (
    HardwareScannerConnectRequest,
    HardwareSdkProbeRequest,
    SimulateIdentifyRequest,
)
from backend.security.audit import record_audit_log
from backend.security.auth import get_current_user
from backend.services.patient_service import get_patient_full_profile, list_patients
from biometric.interface import (
    ExternalHardwareScannerAdapter,
    probe_local_biometric_sdk_endpoint,
)
from biometric.simulation import (
    SimulatedBiometricScanner,
    get_isolated_sandbox_fixture,
)

router = APIRouter(prefix="/api/biometric", tags=["Biometric Identification"])


@router.get("/status")
def get_biometric_status(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Report biometric simulation and external hardware SDK connection readiness."""
    sim = SimulatedBiometricScanner().get_status()
    hw = ExternalHardwareScannerAdapter().get_status()
    enrolled_count = db.count_rows(
        "biometric_enrollments", {"enrollment_status": "Enrolled"}
    )
    return {
        "active_mode": "HARDWARE_CONNECTED" if hw.connected else "SIMULATION",
        "simulation": sim.__dict__,
        "hardware_sdk": hw.__dict__,
        "enrolled_patient_count": enrolled_count,
        "testing_mode_enabled": settings.TESTING_MODE_ENABLED,
        "configured_sdk_endpoint": settings.BIOMETRIC_SDK_ENDPOINT,
    }


@router.post("/hardware/connect")
def connect_hardware_scanner(
    payload: HardwareScannerConnectRequest,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Register a genuinely detected external USB/Serial fingerprint scanner or SDK bridge."""
    adapter = ExternalHardwareScannerAdapter()
    sdk_verified = False
    if payload.verify_sdk_endpoint or payload.sdk_endpoint:
        endpoint = (payload.sdk_endpoint or settings.BIOMETRIC_SDK_ENDPOINT or "").strip()
        probe = probe_local_biometric_sdk_endpoint(endpoint)
        if not probe["reachable"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=probe["detail"],
            )
        sdk_verified = True

    hw = adapter.connect_device(
        device_name=payload.device_name,
        transport=payload.transport,
        vendor_id=payload.vendor_id,
        product_id=payload.product_id,
        serial_number=payload.serial_number,
        sdk_endpoint=payload.sdk_endpoint,
        sdk_driver_verified=sdk_verified,
        connected_by=current_user["full_name"],
    )
    record_audit_log(
        action="BIOMETRIC_HARDWARE_CONNECTED",
        resource_type="biometric",
        user=current_user,
        resource_id=hw.transport or "hardware",
        details=f"Connected external scanner '{hw.device_name}' via {hw.transport} (sdk_verified={sdk_verified})",
        request=request,
    )
    return {
        "active_mode": "HARDWARE_CONNECTED" if hw.connected else "SIMULATION",
        "hardware_sdk": hw.__dict__,
    }


@router.post("/hardware/probe")
def probe_hardware_sdk_bridge(
    payload: HardwareSdkProbeRequest,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Probe an external local biometric SDK / RD Service endpoint and mark live ONLY if reachable."""
    probe = probe_local_biometric_sdk_endpoint(payload.sdk_endpoint)
    if not probe["reachable"]:
        return {
            "connected": False,
            "probe": probe,
            "hardware_sdk": ExternalHardwareScannerAdapter().get_status().__dict__,
        }

    hw = ExternalHardwareScannerAdapter().connect_device(
        device_name=payload.device_name or "External Vendor SDK Scanner",
        transport="Local SDK Bridge",
        sdk_endpoint=payload.sdk_endpoint.strip(),
        sdk_driver_verified=True,
        connected_by=current_user["full_name"],
    )
    record_audit_log(
        action="BIOMETRIC_SDK_BRIDGE_CONNECTED",
        resource_type="biometric",
        user=current_user,
        resource_id="Local SDK Bridge",
        details=f"Verified external biometric SDK endpoint: {payload.sdk_endpoint}",
        request=request,
    )
    return {
        "connected": True,
        "probe": probe,
        "hardware_sdk": hw.__dict__,
    }


@router.post("/hardware/heartbeat")
def hardware_scanner_heartbeat(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Update live heartbeat timestamp for an actively connected external scanner."""
    hw = ExternalHardwareScannerAdapter().heartbeat()
    return {
        "active_mode": "HARDWARE_CONNECTED" if hw.connected else "SIMULATION",
        "hardware_sdk": hw.__dict__,
    }


@router.post("/hardware/disconnect")
def disconnect_hardware_scanner(
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Disconnect the external hardware scanner and return live status to Simulation Standby."""
    hw = ExternalHardwareScannerAdapter().disconnect_device()
    record_audit_log(
        action="BIOMETRIC_HARDWARE_DISCONNECTED",
        resource_type="biometric",
        user=current_user,
        resource_id="hardware",
        details="Disconnected external hardware scanner session",
        request=request,
    )
    return {
        "active_mode": "SIMULATION",
        "hardware_sdk": hw.__dict__,
    }


@router.get("/enrolled-candidates")
def get_enrolled_candidates(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Return ONLY actual registered patients who have active biometric enrollment."""
    candidates = list_patients(enrolled_only=True)
    return {"candidates": candidates, "total": len(candidates)}


@router.post("/simulate-identify")
def simulate_biometric_identification(
    payload: SimulateIdentifyRequest,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Execute clearly labelled simulated fingerprint capture & matching.
    Does not auto-enroll patients; matches only user-registered enrolled patients
    (or an isolated in-memory sandbox fixture when Testing Mode is explicitly enabled).
    """
    scanner = SimulatedBiometricScanner()

    if payload.use_testing_sandbox:
        if not settings.TESTING_MODE_ENABLED:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Testing Sandbox Mode is disabled. An Administrator must enable it in Settings.",
            )
        fixture = get_isolated_sandbox_fixture()
        multi_agent = run_emergency_multi_agent_pipeline(
            profile=fixture, operator_name=current_user["full_name"]
        )
        record_audit_log(
            action="BIOMETRIC_SANDBOX_SIMULATION",
            resource_type="biometric",
            user=current_user,
            resource_id="SANDBOX-TEST-0000",
            details="Executed isolated testing sandbox biometric simulation (no DB write)",
            request=request,
        )
        return {
            "is_sandbox_fixture": True,
            "match_result": {
                "matched": True,
                "patient_id": 0,
                "confidence_score": 99.0,
                "scanner_mode": "SIMULATION",
                "is_simulation": True,
                "disclaimer": fixture["sandbox_banner"],
                "capture_quality": "Sandbox Simulated Capture",
                "steps_trace": [
                    "Testing Sandbox Mode active (isolated from real database)",
                    "Loaded synthetic in-memory verification fixture",
                    "Executed 6-agent emergency summary pipeline",
                ],
            },
            "identification_log": None,
            "profile": fixture,
            "multi_agent_output": multi_agent,
        }

    target_patient_id = payload.patient_id
    if target_patient_id is None and payload.patient_uid:
        p = db.query_one("patients", {"patient_uid": payload.patient_uid.strip()})
        if p:
            target_patient_id = int(p["id"])

    if target_patient_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Select an enrolled patient to run simulated biometric identification.",
        )

    enrolled_rows = db.query_all(
        "biometric_enrollments", filters={"enrollment_status": "Enrolled"}
    )
    match_result = scanner.capture_and_match(
        enrolled_records=enrolled_rows, target_patient_id=target_patient_id
    )

    now = datetime.now(timezone.utc).isoformat()
    log_uid = f"IDN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    ident_log = db.insert_row(
        "emergency_identification_logs",
        {
            "log_uid": log_uid,
            "patient_id": match_result.patient_id,
            "scanner_mode": "SIMULATION",
            "status": "MATCHED" if match_result.matched else "NO_MATCH",
            "confidence_score": match_result.confidence_score,
            "operator_user_id": current_user["id"],
            "operator_name": current_user["full_name"],
            "notes": payload.notes or "Simulated fingerprint capture workflow",
            "created_at": now,
        },
    )

    record_audit_log(
        action="BIOMETRIC_SIMULATION_IDENTIFY",
        resource_type="emergency_identification",
        user=current_user,
        resource_id=log_uid,
        details=f"Simulation match status: {ident_log['status']} (patient_id={match_result.patient_id})",
        request=request,
    )

    if not match_result.matched or match_result.patient_id is None:
        return {
            "is_sandbox_fixture": False,
            "match_result": match_result.__dict__,
            "identification_log": ident_log,
            "profile": None,
            "multi_agent_output": None,
        }

    profile = get_patient_full_profile(match_result.patient_id)
    multi_agent = run_emergency_multi_agent_pipeline(
        profile=profile,
        operator_name=current_user["full_name"],
        observed_symptoms=payload.observed_symptoms,
        field_notes=payload.notes or "",
    )

    return {
        "is_sandbox_fixture": False,
        "match_result": match_result.__dict__,
        "identification_log": ident_log,
        "profile": profile,
        "multi_agent_output": multi_agent,
    }


@router.get("/logs")
def get_identification_logs(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """List emergency identification attempt logs newest first."""
    logs = db.query_all("emergency_identification_logs", order_by="id", desc=True)
    patients = {int(p["id"]): p for p in db.query_all("patients")}
    enriched: List[Dict[str, Any]] = []
    for log in logs:
        pid = log.get("patient_id")
        pat = patients.get(int(pid)) if pid is not None else None
        enriched.append(
            {
                **log,
                "patient_uid": pat.get("patient_uid") if pat else None,
                "patient_name": pat.get("full_name") if pat else "Unmatched",
            }
        )
    return {"logs": enriched, "total": len(enriched)}
