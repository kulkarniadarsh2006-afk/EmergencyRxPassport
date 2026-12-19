"""2. Allergy Information Agent: Extracts and highlights recorded drug allergies."""

from typing import Any, Dict, List


class AllergyInformationAgent:
    """Extracts recorded drug allergies and assigns alert severity without diagnosing."""

    name = "Allergy Information Agent"
    role = "Recorded Allergy Extraction & Alert Highlighting"

    def run(self, profile: Dict[str, Any]) -> Dict[str, Any]:
        allergies: List[Dict[str, Any]] = profile.get("allergies", [])
        alerts: List[Dict[str, Any]] = []
        critical_count = 0

        if not allergies:
            alerts.append(
                {
                    "level": "grey",
                    "category": "Drug Allergies",
                    "message": "No drug allergies recorded (Unknown / None reported).",
                    "source": "Patient Record",
                    "verification_status": "Unknown",
                }
            )
        else:
            for item in allergies:
                sev = item.get("severity", "Unknown")
                level = "red" if sev == "Critical" else ("amber" if sev in {"Moderate", "Mild"} else "amber")
                if sev == "Critical":
                    critical_count += 1
                reaction_note = f" — Reaction: {item['reaction']}" if item.get("reaction") else ""
                alerts.append(
                    {
                        "level": level,
                        "category": "Drug Allergy",
                        "message": f"Recorded Allergy ({sev}): {item.get('allergen')}{reaction_note}",
                        "source": item.get("source", "Patient Self-Report"),
                        "verification_status": item.get("verification_status", "Patient-Reported"),
                    }
                )

        return {
            "agent": self.name,
            "status": "completed",
            "total_allergies": len(allergies),
            "critical_allergy_count": critical_count,
            "allergies": allergies,
            "alerts": alerts,
        }
