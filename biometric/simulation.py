"""
Clearly labelled Biometric Simulation Adapter for EmergencyRx Passport.

Does not fake real hardware: explicitly reports SIMULATION mode and does not
auto-enroll any patients or generate preloaded patient profiles.
"""

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from backend.security.encryption import encrypt_field, hash_biometric_token
from biometric.interface import (
    BiometricMatchResult,
    BiometricScannerAdapter,
    BiometricTemplateResult,
    ExternalHardwareScannerAdapter,
    ScannerStatus,
)

SIMULATION_DISCLAIMER = (
    "SIMULATION MODE ACTIVE: This result was produced by a software biometric "
    "simulation using protected template tokens. It is NOT a live hardware fingerprint scan."
)


class SimulatedBiometricScanner(BiometricScannerAdapter):
    """Software simulation of external fingerprint enrollment and 1:N template matching."""

    SCANNER_TYPE = "SIMULATED_OPTICAL_SCANNER_V1"

    def get_status(self) -> ScannerStatus:
        return ScannerStatus(
            connected=True,
            mode="SIMULATION",
            hardware_ready=False,
            sdk_name="EmergencyRx Simulation Engine v1.0 (No Physical Hardware)",
            is_simulation=True,
            message=(
                "Simulation mode ready. Physical external scanner SDK is decoupled and awaits "
                "compatible hardware attachment."
            ),
        )

    def enroll_template(self, patient_uid: str, finger_label: str) -> BiometricTemplateResult:
        """Generate a protected simulated template token (zero raw images stored)."""
        raw_token = f"SIM-TPL-{patient_uid}-{uuid.uuid4().hex[:12].upper()}"
        token_hash = hash_biometric_token(raw_token)
        descriptor = json.dumps(
            {
                "protocol": "EmergencyRx-Protected-Template-v1",
                "mode": "SIMULATION",
                "patient_uid": patient_uid,
                "finger_label": finger_label,
                "enrolled_at": datetime.now(timezone.utc).isoformat(),
                "raw_image_stored": False,
            }
        )
        encrypted_tpl = encrypt_field(descriptor) or ""
        return BiometricTemplateResult(
            template_token=raw_token,
            template_hash=token_hash,
            template_encrypted=encrypted_tpl,
            scanner_type=self.SCANNER_TYPE,
            finger_label=finger_label,
        )

    def capture_and_match(
        self,
        enrolled_records: List[Dict[str, Any]],
        target_patient_id: Optional[int] = None,
    ) -> BiometricMatchResult:
        """Simulate fingerprint capture and match against enrolled patient template hashes."""
        steps = [
            "Initialized simulated optical sensor buffer (no raw image persisted)",
            "Generated synthetic minutiae feature hash for comparison",
            f"Queried {len(enrolled_records)} enrolled protected biometric template(s)",
        ]

        if not enrolled_records or target_patient_id is None:
            steps.append("No matching enrolled biometric template found")
            return BiometricMatchResult(
                matched=False,
                patient_id=None,
                confidence_score=0.0,
                scanner_mode="SIMULATION",
                is_simulation=True,
                disclaimer=SIMULATION_DISCLAIMER,
                capture_quality="Simulated Capture Complete",
                steps_trace=steps,
            )

        matched_rec = next(
            (
                r
                for r in enrolled_records
                if int(r["patient_id"]) == int(target_patient_id)
                and r.get("enrollment_status") == "Enrolled"
            ),
            None,
        )

        if not matched_rec:
            steps.append("Selected patient has no active enrolled biometric template")
            return BiometricMatchResult(
                matched=False,
                patient_id=None,
                confidence_score=0.0,
                scanner_mode="SIMULATION",
                is_simulation=True,
                disclaimer=SIMULATION_DISCLAIMER,
                capture_quality="Simulated Capture Complete",
                steps_trace=steps,
            )

        steps.append(
            f"Matched protected template hash ({matched_rec['template_token_hash'][:12]}...) "
            f"for finger '{matched_rec.get('finger_label', 'Simulated')}'"
        )
        return BiometricMatchResult(
            matched=True,
            patient_id=int(matched_rec["patient_id"]),
            confidence_score=99.4,
            scanner_mode="SIMULATION",
            is_simulation=True,
            disclaimer=SIMULATION_DISCLAIMER,
            capture_quality="Simulated High-Quality Capture (99.4% template correlation)",
            steps_trace=steps,
        )


def get_scanner_adapter(mode: str = "SIMULATION") -> BiometricScannerAdapter:
    """Factory returning either the simulation adapter or the hardware SDK placeholder."""
    if mode.upper() == "HARDWARE_SDK":
        return ExternalHardwareScannerAdapter()
    return SimulatedBiometricScanner()


def get_isolated_sandbox_fixture() -> Dict[str, Any]:
    """
    Isolated in-memory synthetic test fixture ONLY available when Admin explicitly enables
    Testing Sandbox Mode in Settings. Never stored in the database or mixed with real patients.
    """
    return {
        "is_sandbox_fixture": True,
        "sandbox_banner": "SANDBOX TEST MODE — SYNTHETIC IN-MEMORY RECORD (NOT STORED IN DATABASE)",
        "patient": {
            "id": 0,
            "patient_uid": "SANDBOX-TEST-0000",
            "full_name": "Sandbox Test Subject (Synthetic)",
            "date_of_birth": "1990-01-01",
            "age": 36,
            "gender": "Unspecified",
            "phone": "N/A (Sandbox)",
            "address": "N/A (Sandbox)",
            "blood_group": "Unknown",
            "blood_group_verified": False,
            "record_status": "Pending Review",
            "data_source": "Isolated Testing Sandbox",
            "consent_given": False,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
        "medical_history": {
            "existing_conditions": "Synthetic test condition placeholder (Testing Mode only)",
            "chronic_diseases": "",
            "relevant_history": "Used solely to verify UI workflow when Testing Mode is enabled.",
            "additional_notes": "Do not treat as clinical data.",
            "source": "Isolated Testing Sandbox",
            "verification_status": "Unknown",
        },
        "allergies": [
            {
                "allergen": "Synthetic Penicillin Test Alert",
                "reaction": "Simulated alert badge verification",
                "severity": "Critical",
                "source": "Isolated Testing Sandbox",
                "verification_status": "Unknown",
            }
        ],
        "medications": [
            {
                "medication_name": "Synthetic Test Medication",
                "dosage": "10 mg",
                "frequency": "Once daily (Test)",
                "status": "Current",
                "source": "Isolated Testing Sandbox",
                "verification_status": "Unknown",
            }
        ],
        "surgeries": [],
        "emergency_contacts": [
            {
                "contact_name": "Sandbox Emergency Contact",
                "relationship": "Test",
                "phone": "000-000-0000",
                "is_primary": True,
                "source": "Isolated Testing Sandbox",
                "verification_status": "Unknown",
            }
        ],
    }
