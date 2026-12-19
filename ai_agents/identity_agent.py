"""1. Medical Identity Agent: Structures matched patient's verified identity & contacts."""

from typing import Any, Dict


class MedicalIdentityAgent:
    """Retrieves and structures matched patient identity and verification metadata."""

    name = "Medical Identity Agent"
    role = "Identity & Emergency Contact Verification"

    def run(self, profile: Dict[str, Any]) -> Dict[str, Any]:
        patient = profile.get("patient", {})
        contacts = profile.get("emergency_contacts", [])
        blood_group = patient.get("blood_group") or "Unknown"
        bg_verified = bool(patient.get("blood_group_verified"))

        alerts = []
        if blood_group == "Unknown":
            alerts.append(
                {
                    "level": "grey",
                    "category": "Blood Group",
                    "message": "Blood group is Unknown / Unavailable in registered records.",
                    "source": patient.get("data_source", "Unknown"),
                    "verification_status": "Unknown",
                }
            )
        elif not bg_verified:
            alerts.append(
                {
                    "level": "amber",
                    "category": "Blood Group",
                    "message": f"Blood group {blood_group} is Patient-Reported (not clinically verified).",
                    "source": patient.get("data_source", "Patient Self-Report"),
                    "verification_status": "Patient-Reported",
                }
            )
        else:
            alerts.append(
                {
                    "level": "blue",
                    "category": "Blood Group",
                    "message": f"Verified blood group: {blood_group}.",
                    "source": patient.get("data_source", "Verified Record"),
                    "verification_status": "Verified",
                }
            )

        if not contacts:
            alerts.append(
                {
                    "level": "grey",
                    "category": "Emergency Contact",
                    "message": "No emergency contact recorded for this patient.",
                    "source": "System Check",
                    "verification_status": "Unknown",
                }
            )

        return {
            "agent": self.name,
            "status": "completed",
            "identity": {
                "patient_uid": patient.get("patient_uid"),
                "full_name": patient.get("full_name"),
                "age": patient.get("age"),
                "date_of_birth": patient.get("date_of_birth"),
                "gender": patient.get("gender", "Unspecified"),
                "blood_group": blood_group,
                "blood_group_verified": bg_verified,
                "record_status": patient.get("record_status", "Patient-Reported"),
                "data_source": patient.get("data_source", "Patient Self-Report"),
                "last_updated": patient.get("updated_at"),
            },
            "emergency_contacts": contacts,
            "alerts": alerts,
        }
