"""4. Medical History Agent: Summarizes existing diseases, chronic conditions & surgeries."""

from typing import Any, Dict, List


class MedicalHistoryAgent:
    """Summarizes documented conditions, chronic diseases, and surgeries."""

    name = "Medical History Agent"
    role = "Conditions, Chronic Diseases & Surgical History Summary"

    def run(self, profile: Dict[str, Any]) -> Dict[str, Any]:
        history = profile.get("medical_history") or {}
        surgeries: List[Dict[str, Any]] = profile.get("surgeries", [])
        alerts: List[Dict[str, Any]] = []

        existing = (history.get("existing_conditions") or "").strip()
        chronic = (history.get("chronic_diseases") or "").strip()
        relevant = (history.get("relevant_history") or "").strip()
        notes = (history.get("additional_notes") or "").strip()
        source = history.get("source", "Patient Self-Report")
        verif = history.get("verification_status", "Patient-Reported")

        if chronic:
            alerts.append(
                {
                    "level": "amber",
                    "category": "Chronic Conditions",
                    "message": chronic,
                    "source": source,
                    "verification_status": verif,
                }
            )
        if existing:
            alerts.append(
                {
                    "level": "amber",
                    "category": "Existing Conditions",
                    "message": existing,
                    "source": source,
                    "verification_status": verif,
                }
            )
        if surgeries:
            proc_list = ", ".join(s.get("procedure_name", "") for s in surgeries if s.get("procedure_name"))
            alerts.append(
                {
                    "level": "blue",
                    "category": "Previous Surgeries",
                    "message": f"{len(surgeries)} recorded procedure(s): {proc_list}",
                    "source": surgeries[0].get("source", source),
                    "verification_status": surgeries[0].get("verification_status", verif),
                }
            )

        if not any([existing, chronic, relevant, notes, surgeries]):
            alerts.append(
                {
                    "level": "grey",
                    "category": "Medical History",
                    "message": "No existing medical conditions, chronic diseases, or surgeries recorded.",
                    "source": "Patient Record",
                    "verification_status": "Unknown",
                }
            )

        return {
            "agent": self.name,
            "status": "completed",
            "existing_conditions": existing or None,
            "chronic_diseases": chronic or None,
            "relevant_history": relevant or None,
            "additional_notes": notes or None,
            "surgeries": surgeries,
            "source": source,
            "verification_status": verif,
            "last_updated_at": history.get("last_updated_at"),
            "alerts": alerts,
        }
