"""5. Emergency Summary Agent: Combines outputs into one non-diagnostic emergency brief."""

from datetime import datetime, timezone
from typing import Any, Dict, List


class EmergencySummaryAgent:
    """Combines registered records from specialized agents into a structured emergency report."""

    name = "Emergency Summary Agent"
    role = "Structured Emergency Brief Aggregation"

    NON_DIAGNOSTIC_NOTICE = (
        "INFORMATIONAL SUMMARY ONLY: EmergencyRx Passport presents previously recorded "
        "patient data with source and verification status. It does not generate clinical "
        "diagnoses, prescribe medications, or recommend treatment decisions."
    )

    def run(
        self,
        identity_out: Dict[str, Any],
        allergy_out: Dict[str, Any],
        medication_out: Dict[str, Any],
        history_out: Dict[str, Any],
    ) -> Dict[str, Any]:
        combined_alerts: List[Dict[str, Any]] = []
        for out in (allergy_out, identity_out, medication_out, history_out):
            combined_alerts.extend(out.get("alerts", []))

        # Sort priority: red -> amber -> blue -> grey
        priority_map = {"red": 0, "amber": 1, "blue": 2, "grey": 3}
        combined_alerts.sort(key=lambda a: priority_map.get(a.get("level", "grey"), 3))

        identity = identity_out.get("identity", {})
        return {
            "agent": self.name,
            "status": "completed",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "clinical_disclaimer": self.NON_DIAGNOSTIC_NOTICE,
            "patient_uid": identity.get("patient_uid"),
            "full_name": identity.get("full_name"),
            "blood_group": identity.get("blood_group", "Unknown"),
            "blood_group_verified": identity.get("blood_group_verified", False),
            "critical_allergy_count": allergy_out.get("critical_allergy_count", 0),
            "current_medication_count": len(medication_out.get("current_medications", [])),
            "surgery_count": len(history_out.get("surgeries", [])),
            "prioritized_alerts": combined_alerts,
            "last_record_update": identity.get("last_updated"),
        }
