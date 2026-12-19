"""6. Hospital Coordination Agent: Prepares structured emergency handover payload."""

from datetime import datetime, timezone
from typing import Any, Dict, Optional


class HospitalCoordinationAgent:
    """Prepares receiving-hospital emergency department handover brief."""

    name = "Hospital Coordination Agent"
    role = "Receiving Hospital ED Handover Preparation"

    def run(
        self,
        summary_out: Dict[str, Any],
        identity_out: Dict[str, Any],
        allergy_out: Dict[str, Any],
        medication_out: Dict[str, Any],
        history_out: Dict[str, Any],
        operator_name: str,
        target_hospital: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        hospital_info = (
            {
                "id": target_hospital["id"],
                "hospital_code": target_hospital.get("hospital_code"),
                "name": target_hospital.get("name"),
                "location": target_hospital.get("location"),
                "emergency_dept_contact": target_hospital.get("emergency_dept_contact"),
            }
            if target_hospital
            else None
        )

        return {
            "agent": self.name,
            "status": "completed",
            "prepared_at": datetime.now(timezone.utc).isoformat(),
            "paramedic_operator": operator_name,
            "receiving_hospital": hospital_info,
            "handover_checklist": {
                "identity_confirmed": bool(identity_out.get("identity", {}).get("patient_uid")),
                "blood_group_status": (
                    f"{summary_out.get('blood_group')} "
                    f"({'Verified' if summary_out.get('blood_group_verified') else 'Unverified/Reported'})"
                ),
                "allergies_reviewed": allergy_out.get("total_allergies", 0),
                "current_medications_reviewed": len(medication_out.get("current_medications", [])),
                "emergency_contacts_available": len(identity_out.get("emergency_contacts", [])),
                "prior_surgeries_count": len(history_out.get("surgeries", [])),
            },
            "handover_note": (
                "Handover brief compiled from registered EmergencyRx Passport records. "
                "Hospital staff should perform standard clinical verification upon arrival."
            ),
        }
