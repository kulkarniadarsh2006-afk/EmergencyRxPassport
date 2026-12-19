"""
Abstract hardware abstraction layer for external biometric fingerprint scanners.

IMPORTANT ARCHITECTURAL BOUNDARY:
- Never uses built-in laptop fingerprint login APIs (Windows Hello / WebAuthn / TouchID)
  to extract raw fingerprint images or biometric templates.
- Raw fingerprint images are NEVER persisted in the database.
- Future vendor SDKs (e.g., optical USB scanners via vendor C/Python SDK) should implement
  `BiometricScannerAdapter` and register in `get_scanner_adapter()`.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass
class ScannerStatus:
    connected: bool
    mode: str  # "SIMULATION" or "HARDWARE_SDK"
    hardware_ready: bool
    sdk_name: str
    is_simulation: bool
    message: str


@dataclass
class BiometricTemplateResult:
    template_token: str
    template_hash: str
    template_encrypted: str
    scanner_type: str
    finger_label: str


@dataclass
class BiometricMatchResult:
    matched: bool
    patient_id: Optional[int]
    confidence_score: float
    scanner_mode: str
    is_simulation: bool
    disclaimer: str
    capture_quality: str
    steps_trace: List[str]


class BiometricScannerAdapter(ABC):
    """Contract for external fingerprint scanner hardware or simulation adapters."""

    @abstractmethod
    def get_status(self) -> ScannerStatus:
        """Return live connection and readiness status of the biometric module."""

    @abstractmethod
    def enroll_template(self, patient_uid: str, finger_label: str) -> BiometricTemplateResult:
        """Capture and return a protected biometric template descriptor (never a raw image)."""

    @abstractmethod
    def capture_and_match(
        self,
        enrolled_records: List[Dict[str, Any]],
        target_patient_id: Optional[int] = None,
    ) -> BiometricMatchResult:
        """Perform capture and 1:N template matching against enrolled records."""


class ExternalHardwareScannerAdapter(BiometricScannerAdapter):
    """
    Placeholder adapter for future physical external USB/Serial fingerprint scanner SDK.
    Returns disconnected status until a compatible vendor SDK driver is integrated.
    """

    def get_status(self) -> ScannerStatus:
        return ScannerStatus(
            connected=False,
            mode="HARDWARE_SDK",
            hardware_ready=False,
            sdk_name="External Biometric SDK (Not Connected)",
            is_simulation=False,
            message=(
                "No external biometric hardware SDK detected. Connect a compatible external "
                "fingerprint scanner driver or use Simulation Mode for demonstration."
            ),
        )

    def enroll_template(self, patient_uid: str, finger_label: str) -> BiometricTemplateResult:
        raise NotImplementedError(
            "External biometric hardware SDK is not connected. Cannot capture live hardware template."
        )

    def capture_and_match(
        self,
        enrolled_records: List[Dict[str, Any]],
        target_patient_id: Optional[int] = None,
    ) -> BiometricMatchResult:
        raise NotImplementedError(
            "External biometric hardware SDK is not connected. Switch to Simulation Mode."
        )
