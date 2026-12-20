"""Biometric simulation, hardware connection, and identification schemas."""

from typing import List, Optional
from pydantic import BaseModel, Field


class SimulateIdentifyRequest(BaseModel):
    """Request to run simulated fingerprint capture and matching."""

    patient_id: Optional[int] = None
    patient_uid: Optional[str] = None
    use_testing_sandbox: bool = Field(
        default=False,
        description="Isolated synthetic test mode (only allowed when Testing Mode is enabled in Settings).",
    )
    observed_symptoms: List[str] = Field(default_factory=list)
    notes: Optional[str] = Field(default="", max_length=300)


class HardwareScannerConnectRequest(BaseModel):
    """Register a genuinely detected external USB/Serial scanner or vendor SDK bridge."""

    device_name: str = Field(..., min_length=2, max_length=120)
    transport: str = Field(default="WebUSB", max_length=40)
    vendor_id: Optional[str] = Field(default=None, max_length=32)
    product_id: Optional[str] = Field(default=None, max_length=32)
    serial_number: Optional[str] = Field(default=None, max_length=80)
    sdk_endpoint: Optional[str] = Field(default=None, max_length=240)
    verify_sdk_endpoint: bool = Field(default=False)


class HardwareSdkProbeRequest(BaseModel):
    """Probe a local vendor biometric SDK / RD Service endpoint."""

    sdk_endpoint: str = Field(..., min_length=8, max_length=240)
    device_name: Optional[str] = Field(default="External Vendor SDK Scanner", max_length=120)
