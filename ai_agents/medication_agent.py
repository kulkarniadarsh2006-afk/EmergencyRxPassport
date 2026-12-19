"""3. Medication History Agent: Organizes current and previously recorded medicines."""

from typing import Any, Dict, List


class MedicationHistoryAgent:
    """Organizes recorded medications into Current and Previous lists without prescribing."""

    name = "Medication History Agent"
    role = "Recorded Medication Organization"

    def run(self, profile: Dict[str, Any]) -> Dict[str, Any]:
        medications: List[Dict[str, Any]] = profile.get("medications", [])
        current_meds = [m for m in medications if m.get("status", "Current") == "Current"]
        previous_meds = [m for m in medications if m.get("status") == "Previous"]
        alerts: List[Dict[str, Any]] = []

        if not medications:
            alerts.append(
                {
                    "level": "grey",
                    "category": "Medications",
                    "message": "No current or previous medications recorded.",
                    "source": "Patient Record",
                    "verification_status": "Unknown",
                }
            )
        else:
            for med in current_meds:
                dosage = f" ({med['dosage']})" if med.get("dosage") else ""
                freq = f" — {med['frequency']}" if med.get("frequency") else ""
                alerts.append(
                    {
                        "level": "amber",
                        "category": "Current Medication",
                        "message": f"{med.get('medication_name')}{dosage}{freq}",
                        "source": med.get("source", "Patient Self-Report"),
                        "verification_status": med.get("verification_status", "Patient-Reported"),
                    }
                )

        return {
            "agent": self.name,
            "status": "completed",
            "current_medications": current_meds,
            "previous_medications": previous_meds,
            "total_medications": len(medications),
            "alerts": alerts,
        }
