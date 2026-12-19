"""Multi-Agent Pipeline Orchestrator for EmergencyRx Passport."""

from dataclasses import asdict
from typing import Any, Dict, List, Optional
from ai_agents.allergy_agent import AllergyInformationAgent
from ai_agents.coordination_agent import HospitalCoordinationAgent
from ai_agents.history_agent import MedicalHistoryAgent
from ai_agents.identity_agent import MedicalIdentityAgent
from ai_agents.medication_agent import MedicationHistoryAgent
from ai_agents.summary_agent import EmergencySummaryAgent
from ml_engine.crosscheck_engine import cross_check_engine


def run_emergency_multi_agent_pipeline(
    profile: Dict[str, Any],
    operator_name: str = "System Operator",
    target_hospital: Optional[Dict[str, Any]] = None,
    observed_symptoms: Optional[List[str]] = None,
    field_notes: str = "",
) -> Dict[str, Any]:
    """Execute all 6 deterministic healthcare information agents + symptom cross-check."""
    identity_agent = MedicalIdentityAgent()
    allergy_agent = AllergyInformationAgent()
    medication_agent = MedicationHistoryAgent()
    history_agent = MedicalHistoryAgent()
    summary_agent = EmergencySummaryAgent()
    coordination_agent = HospitalCoordinationAgent()

    identity_out = identity_agent.run(profile)
    allergy_out = allergy_agent.run(profile)
    medication_out = medication_agent.run(profile)
    history_out = history_agent.run(profile)
    summary_out = summary_agent.run(identity_out, allergy_out, medication_out, history_out)

    # Run Symptom-vs-History & ML Cross-Check Engine
    cross_check = cross_check_engine.evaluate(
        profile=profile,
        observed_symptoms=observed_symptoms or [],
        notes=field_notes or "",
    )
    cross_check_dict = {
        "observed_symptoms": cross_check.observed_symptoms,
        "ml_model_active": cross_check.ml_model_active,
        "ml_model_name": cross_check.ml_model_name,
        "engine_mode": cross_check.engine_mode,
        "ml_predictions": cross_check.raw_ml_metadata.get("predictions", []),
        "culprit_analysis": cross_check.raw_ml_metadata.get("culprit_analysis", {}),
        "warnings": [asdict(w) for w in cross_check.warnings],
    }

    # Prepend symptom-specific cross-check warnings into prioritized alerts if symptoms provided
    if cross_check.observed_symptoms or field_notes:
        symptom_alerts = [
            {
                "level": w.level,
                "category": w.title,
                "message": w.message,
                "source": w.source,
                "verification_status": w.verification_status,
            }
            for w in cross_check.warnings
        ]
        existing_alerts = summary_out.get("prioritized_alerts", [])
        combined = symptom_alerts + existing_alerts
        prio = {"red": 0, "amber": 1, "blue": 2, "grey": 3}
        combined.sort(key=lambda a: prio.get(a.get("level", "grey"), 3))
        summary_out["prioritized_alerts"] = combined

    coordination_out = coordination_agent.run(
        summary_out=summary_out,
        identity_out=identity_out,
        allergy_out=allergy_out,
        medication_out=medication_out,
        history_out=history_out,
        operator_name=operator_name,
        target_hospital=target_hospital,
    )

    return {
        "pipeline_status": "completed",
        "agents_executed": [
            identity_agent.name,
            allergy_agent.name,
            medication_agent.name,
            history_agent.name,
            summary_agent.name,
            coordination_agent.name,
        ],
        "identity_agent": identity_out,
        "allergy_agent": allergy_out,
        "medication_agent": medication_out,
        "history_agent": history_out,
        "summary_agent": summary_out,
        "coordination_agent": coordination_out,
        "symptom_cross_check": cross_check_dict,
    }
