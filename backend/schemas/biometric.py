"""Biometric simulation and identification schemas."""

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
