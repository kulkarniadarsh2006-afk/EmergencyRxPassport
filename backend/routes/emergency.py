"""Emergency profile, AI multi-agent summary, report generation, and PDF export routes."""

from dataclasses import asdict
from typing import Any, Dict
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from ai_agents.orchestrator import run_emergency_multi_agent_pipeline
from backend.database import db
from backend.schemas.emergency import (
    DrugCulpritCheckRequest,
    GenerateReportRequest,
    HandoverDispatchRequest,
    SymptomCrossCheckRequest,
)
from backend.security.audit import record_audit_log
from backend.security.auth import get_current_user
from backend.services.emergency_service import (
    generate_emergency_report,
    get_emergency_report,
    list_emergency_reports,
)
from backend.services.patient_service import get_patient_full_profile
from backend.services.pdf_service import build_emergency_report_pdf
from ml_engine.crosscheck_engine import cross_check_engine
from ml_engine.drug_culprit_engine import drug_culprit_engine

router = APIRouter(prefix="/api/emergency", tags=["Emergency Records & Reports"])


@router.get("/profile/{patient_id}")
def get_emergency_profile(
    patient_id: int,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Retrieve emergency profile with color-coded medical alerts and 6-agent output."""
    profile = get_patient_full_profile(patient_id)
    multi_agent = run_emergency_multi_agent_pipeline(
        profile=profile, operator_name=current_user["full_name"]
    )
    record_audit_log(
        action="EMERGENCY_PROFILE_VIEWED",
        resource_type="patient",
        user=current_user,
        resource_id=profile["patient"]["patient_uid"],
        details="Generated emergency medical view via multi-agent pipeline",
        request=request,
    )
    return {"profile": profile, "multi_agent_output": multi_agent}


@router.get("/ml-status")
def get_ml_engine_status(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Return status of user-supplied trained ML models & safety cross-check rules."""
    return cross_check_engine.get_model_info()


@router.post("/cross-check")
def run_symptom_cross_check(
    payload: SymptomCrossCheckRequest,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Cross-reference paramedic field-observed symptoms against a patient's registered
    allergies, medications, and conditions (informational warnings only).
    """
    profile = get_patient_full_profile(payload.patient_id)
    result = cross_check_engine.evaluate(
        profile=profile,
        observed_symptoms=payload.observed_symptoms,
        notes=payload.notes or "",
    )
    record_audit_log(
        action="SYMPTOM_HISTORY_CROSS_CHECK",
        resource_type="patient",
        user=current_user,
        resource_id=profile["patient"]["patient_uid"],
        details=f"Cross-checked symptoms {result.observed_symptoms} -> {len(result.warnings)} warning(s)",
        request=request,
    )
    return {
        "patient_uid": profile["patient"]["patient_uid"],
        "observed_symptoms": result.observed_symptoms,
        "ml_model_active": result.ml_model_active,
        "ml_model_name": result.ml_model_name,
        "engine_mode": result.engine_mode,
        "ml_predictions": result.raw_ml_metadata.get("predictions", []),
        "culprit_analysis": result.raw_ml_metadata.get("culprit_analysis", {}),
        "warnings": [asdict(w) for w in result.warnings],
    }


@router.post("/drug-culprit-check")
def check_drug_culprit_attribution(
    payload: DrugCulpritCheckRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Evaluate a list of trauma/emergency or common drugs against observed
    conditions/reactions to distinguish likely culprits from unrelated drugs.
    """
    items = [{"name": d, "is_allergy": False} for d in payload.drugs if d and d.strip()] + [
        {"name": a, "is_allergy": True} for a in payload.allergy_drugs if a and a.strip()
    ]
    return drug_culprit_engine.evaluate_drugs_for_conditions(items, payload.observed_conditions)


@router.get("/drug-reference")
def search_emergency_drug_reference(
    q: str = "",
    emergency_only: bool = False,
    limit: int = 40,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Search the unified 164-drug trauma & common medication reference catalog."""
    return drug_culprit_engine.search_reference(
        query=q,
        emergency_only=emergency_only,
        limit=max(1, min(limit, 200)),
    )


@router.get("/reports")
def get_reports(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """List all generated emergency reports."""
    reports = list_emergency_reports()
    return {"reports": reports, "total": len(reports)}


@router.post("/reports", status_code=status.HTTP_201_CREATED)
def create_report(
    payload: GenerateReportRequest,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Generate and persist a structured emergency handover report."""
    report = generate_emergency_report(
        patient_id=payload.patient_id,
        actor=current_user,
        identification_log_id=payload.identification_log_id,
        target_hospital_id=payload.target_hospital_id,
        notes=payload.notes or "",
    )
    record_audit_log(
        action="EMERGENCY_REPORT_GENERATED",
        resource_type="emergency_report",
        user=current_user,
        resource_id=report["report_uid"],
        details=f"Generated emergency report for patient_id={payload.patient_id}",
        request=request,
    )
    return report


@router.get("/reports/{report_id}")
def read_report(
    report_id: int,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Retrieve a single emergency report for preview."""
    return get_emergency_report(report_id)


@router.get("/reports/{report_id}/pdf")
def download_report_pdf(
    report_id: int,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Response:
    """Export an emergency report as a downloadable PDF file."""
    report = get_emergency_report(report_id)
    pdf_bytes = build_emergency_report_pdf(report)
    record_audit_log(
        action="EMERGENCY_REPORT_PDF_EXPORTED",
        resource_type="emergency_report",
        user=current_user,
        resource_id=report["report_uid"],
        details="Exported emergency report as PDF",
        request=request,
    )
    filename = f"{report['report_uid']}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.patch("/reports/{report_id}/handover")
def update_handover(
    report_id: int,
    payload: HandoverDispatchRequest,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Assign receiving hospital or update emergency handover status."""
    existing = db.query_one("emergency_reports", {"id": report_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Emergency report not found.")

    if payload.handover_status not in {"Generated", "Dispatched", "Acknowledged"}:
        raise HTTPException(status_code=400, detail="Invalid handover status.")

    updates: Dict[str, Any] = {"handover_status": payload.handover_status}
    if payload.target_hospital_id is not None:
        hosp = db.query_one("hospitals", {"id": payload.target_hospital_id})
        if not hosp:
            raise HTTPException(status_code=404, detail="Target hospital not found.")
        updates["target_hospital_id"] = payload.target_hospital_id

    db.update_rows("emergency_reports", {"id": report_id}, updates)
    record_audit_log(
        action="HANDOVER_STATUS_UPDATED",
        resource_type="emergency_report",
        user=current_user,
        resource_id=existing["report_uid"],
        details=f"Updated handover status to {payload.handover_status}",
        request=request,
    )
    return get_emergency_report(report_id)
