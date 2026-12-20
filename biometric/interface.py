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
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Dict, List, Optional
import httpx


@dataclass
class ScannerStatus:
    connected: bool
    mode: str  # "SIMULATION" or "HARDWARE_SDK"
    hardware_ready: bool
    sdk_name: str
    is_simulation: bool
    message: str
    transport: Optional[str] = None
    device_name: Optional[str] = None
    vendor_id: Optional[str] = None
    product_id: Optional[str] = None
    serial_number: Optional[str] = None
    sdk_endpoint: Optional[str] = None
    sdk_driver_verified: bool = False
    connected_at: Optional[str] = None
    last_heartbeat_at: Optional[str] = None
    connected_by: Optional[str] = None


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


_HARDWARE_LOCK = Lock()
_HARDWARE_SESSION: Dict[str, Any] = {
    "connected": False,
    "transport": None,
    "device_name": None,
    "vendor_id": None,
    "product_id": None,
    "serial_number": None,
    "sdk_endpoint": None,
    "sdk_driver_verified": False,
    "connected_at": None,
    "last_heartbeat_at": None,
    "connected_by": None,
}


def reset_hardware_scanner_state() -> None:
    """Clear active external hardware scanner state (used on disconnect and tests)."""
    with _HARDWARE_LOCK:
        _HARDWARE_SESSION.update(
            {
                "connected": False,
                "transport": None,
                "device_name": None,
                "vendor_id": None,
                "product_id": None,
                "serial_number": None,
                "sdk_endpoint": None,
                "sdk_driver_verified": False,
                "connected_at": None,
                "last_heartbeat_at": None,
                "connected_by": None,
            }
        )


def probe_local_biometric_sdk_endpoint(sdk_endpoint: str) -> Dict[str, Any]:
    """
    Attempt a real HTTP check against a local vendor biometric SDK / RD Service URL.
    Never fabricates a positive connection if the service is not running.
    """
    url = str(sdk_endpoint or "").strip()
    if not url:
        return {"reachable": False, "detail": "No vendor SDK endpoint URL provided."}
    if not (url.startswith("http://") or url.startswith("https://")):
        return {"reachable": False, "detail": "SDK endpoint must start with http:// or https://."}

    try:
        with httpx.Client(timeout=2.5) as client:
            resp = client.get(url)
            return {
                "reachable": resp.status_code < 500,
                "status_code": resp.status_code,
                "detail": f"SDK service responded with HTTP {resp.status_code}",
                "preview": (resp.text or "")[:200],
            }
    except Exception as exc:
        return {
            "reachable": False,
            "status_code": None,
            "detail": f"SDK service unreachable at {url}: {exc}",
            "preview": "",
        }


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
    Adapter for external USB/Serial fingerprint hardware and vendor SDK bridges.
    Tracks live connected hardware telemetry honestly and keeps matching disabled until
    a verified vendor biometric SDK driver is active.
    """

    def connect_device(
        self,
        device_name: str,
        transport: str = "WebUSB",
        vendor_id: Optional[str] = None,
        product_id: Optional[str] = None,
        serial_number: Optional[str] = None,
        sdk_endpoint: Optional[str] = None,
        sdk_driver_verified: bool = False,
        connected_by: Optional[str] = None,
    ) -> ScannerStatus:
        now = datetime.now(timezone.utc).isoformat()
        with _HARDWARE_LOCK:
            _HARDWARE_SESSION.update(
                {
                    "connected": True,
                    "transport": transport.strip() or "WebUSB",
                    "device_name": device_name.strip() or "External Fingerprint Scanner",
                    "vendor_id": (vendor_id or "").strip() or None,
                    "product_id": (product_id or "").strip() or None,
                    "serial_number": (serial_number or "").strip() or None,
                    "sdk_endpoint": (sdk_endpoint or "").strip() or None,
                    "sdk_driver_verified": bool(sdk_driver_verified),
                    "connected_at": now,
                    "last_heartbeat_at": now,
                    "connected_by": connected_by,
                }
            )
        return self.get_status()

    def heartbeat(self) -> ScannerStatus:
        with _HARDWARE_LOCK:
            if _HARDWARE_SESSION["connected"]:
                _HARDWARE_SESSION["last_heartbeat_at"] = datetime.now(timezone.utc).isoformat()
        return self.get_status()

    def disconnect_device(self) -> ScannerStatus:
        reset_hardware_scanner_state()
        return self.get_status()

    def get_status(self) -> ScannerStatus:
        with _HARDWARE_LOCK:
            s = dict(_HARDWARE_SESSION)

        if not s["connected"]:
            return ScannerStatus(
                connected=False,
                mode="HARDWARE_SDK",
                hardware_ready=False,
                sdk_name="External Biometric SDK (Not Connected)",
                is_simulation=False,
                message=(
                    "No external biometric hardware scanner connected. Pair a physical USB/Serial "
                    "scanner or connect a local vendor SDK bridge, or use Simulation Mode."
                ),
            )

        dev = s["device_name"] or "External Fingerprint Scanner"
        tr = s["transport"] or "USB"
        if s["sdk_driver_verified"]:
            msg = (
                f"External hardware scanner '{dev}' connected via {tr} with verified vendor SDK bridge "
                f"({s['sdk_endpoint'] or 'Local Driver'})."
            )
        else:
            msg = (
                f"External hardware scanner '{dev}' is LIVE ({tr}). Device telemetry active; "
                "biometric template extraction awaits vendor matching SDK driver installation (using Simulation Mode for triage tests)."
            )

        return ScannerStatus(
            connected=True,
            mode="HARDWARE_SDK",
            hardware_ready=bool(s["sdk_driver_verified"]),
            sdk_name=f"{dev} ({tr})",
            is_simulation=False,
            message=msg,
            transport=s["transport"],
            device_name=dev,
            vendor_id=s["vendor_id"],
            product_id=s["product_id"],
            serial_number=s["serial_number"],
            sdk_endpoint=s["sdk_endpoint"],
            sdk_driver_verified=bool(s["sdk_driver_verified"]),
            connected_at=s["connected_at"],
            last_heartbeat_at=s["last_heartbeat_at"],
            connected_by=s["connected_by"],
        )

    def enroll_template(self, patient_uid: str, finger_label: str) -> BiometricTemplateResult:
        status_info = self.get_status()
        if not status_info.sdk_driver_verified:
            raise NotImplementedError(
                "External hardware device link is live, but vendor biometric matching SDK driver "
                "is not installed for raw template extraction. Use Simulation Mode for enrollment."
            )
        raise NotImplementedError(
            "Vendor SDK endpoint verified; register vendor-specific enrollment parser in interface.py."
        )

    def capture_and_match(
        self,
        enrolled_records: List[Dict[str, Any]],
        target_patient_id: Optional[int] = None,
    ) -> BiometricMatchResult:
        status_info = self.get_status()
        if not status_info.sdk_driver_verified:
            raise NotImplementedError(
                "External biometric hardware SDK driver is not active for live 1:N matching. Use Simulation Mode."
            )
        raise NotImplementedError(
            "Vendor SDK endpoint verified; register vendor-specific match parser in interface.py."
        )
