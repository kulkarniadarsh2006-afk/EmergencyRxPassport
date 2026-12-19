"""Patient registration, profile, and medical record validation schemas."""

from typing import List, Optional
from pydantic import BaseModel, Field, field_validator

VALID_BLOOD_GROUPS = {"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-", "Unknown"}
VALID_SEVERITIES = {"Critical", "Moderate", "Mild", "Unknown"}
VALID_VERIFICATION = {"Verified", "Patient-Reported", "Unknown"}
VALID_RECORD_STATUS = {"Verified", "Patient-Reported", "Pending Review"}


class AllergyIn(BaseModel):
    allergen: str = Field(..., min_length=1, max_length=150)
    reaction: Optional[str] = Field(default="", max_length=250)
    severity: str = Field(default="Unknown")
    source: str = Field(default="Patient Self-Report", max_length=120)
    verification_status: str = Field(default="Patient-Reported")

    @field_validator("severity")
    @classmethod
    def check_severity(cls, v: str) -> str:
        return v if v in VALID_SEVERITIES else "Unknown"

    @field_validator("verification_status")
    @classmethod
    def check_verification(cls, v: str) -> str:
        return v if v in VALID_VERIFICATION else "Patient-Reported"


class MedicationIn(BaseModel):
    medication_name: str = Field(..., min_length=1, max_length=150)
    dosage: Optional[str] = Field(default="", max_length=100)
    frequency: Optional[str] = Field(default="", max_length=100)
    status: str = Field(default="Current")
    source: str = Field(default="Patient Self-Report", max_length=120)
    verification_status: str = Field(default="Patient-Reported")

    @field_validator("status")
    @classmethod
    def check_status(cls, v: str) -> str:
        return v if v in {"Current", "Previous"} else "Current"

    @field_validator("verification_status")
    @classmethod
    def check_verification(cls, v: str) -> str:
        return v if v in VALID_VERIFICATION else "Patient-Reported"


class SurgeryIn(BaseModel):
    procedure_name: str = Field(..., min_length=1, max_length=180)
    surgery_date: Optional[str] = Field(default="", max_length=40)
    notes: Optional[str] = Field(default="", max_length=300)
    source: str = Field(default="Patient Self-Report", max_length=120)
    verification_status: str = Field(default="Patient-Reported")

    @field_validator("verification_status")
    @classmethod
    def check_verification(cls, v: str) -> str:
        return v if v in VALID_VERIFICATION else "Patient-Reported"


class EmergencyContactIn(BaseModel):
    contact_name: str = Field(..., min_length=1, max_length=120)
    relationship: Optional[str] = Field(default="", max_length=80)
    phone: str = Field(..., min_length=3, max_length=40)
    is_primary: bool = True
    source: str = Field(default="Patient Self-Report", max_length=120)
    verification_status: str = Field(default="Patient-Reported")

    @field_validator("verification_status")
    @classmethod
    def check_verification(cls, v: str) -> str:
        return v if v in VALID_VERIFICATION else "Patient-Reported"


class PatientCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    date_of_birth: Optional[str] = Field(default=None, max_length=30)
    age: Optional[int] = Field(default=None, ge=0, le=130)
    gender: str = Field(default="Unspecified", max_length=40)
    phone: Optional[str] = Field(default="", max_length=40)
    address: Optional[str] = Field(default="", max_length=300)

    # Never invent blood group: defaults strictly to "Unknown"
    blood_group: str = Field(default="Unknown")
    blood_group_verified: bool = False

    record_status: str = Field(default="Patient-Reported")
    data_source: str = Field(default="Patient Self-Report", max_length=120)

    # Consent workflow
    consent_given: bool = False
    enroll_biometric_simulation: bool = False
    finger_label: str = Field(default="Right Index (Simulated)", max_length=80)

    # Medical History narrative fields
    existing_conditions: Optional[str] = Field(default="", max_length=1500)
    chronic_diseases: Optional[str] = Field(default="", max_length=1500)
    relevant_history: Optional[str] = Field(default="", max_length=2000)
    additional_notes: Optional[str] = Field(default="", max_length=2000)
    medical_history_verification: str = Field(default="Patient-Reported")

    allergies: List[AllergyIn] = Field(default_factory=list)
    medications: List[MedicationIn] = Field(default_factory=list)
    surgeries: List[SurgeryIn] = Field(default_factory=list)
    emergency_contacts: List[EmergencyContactIn] = Field(default_factory=list)

    @field_validator("blood_group")
    @classmethod
    def validate_blood_group(cls, v: Optional[str]) -> str:
        if not v or not v.strip():
            return "Unknown"
        cleaned = v.strip()
        if cleaned not in VALID_BLOOD_GROUPS:
            raise ValueError(
                f"Invalid blood group '{cleaned}'. Must be one of {sorted(VALID_BLOOD_GROUPS)}."
            )
        return cleaned

    @field_validator("record_status")
    @classmethod
    def validate_record_status(cls, v: str) -> str:
        return v if v in VALID_RECORD_STATUS else "Patient-Reported"


class PatientUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    date_of_birth: Optional[str] = Field(default=None, max_length=30)
    age: Optional[int] = Field(default=None, ge=0, le=130)
    gender: Optional[str] = Field(default=None, max_length=40)
    phone: Optional[str] = Field(default=None, max_length=40)
    address: Optional[str] = Field(default=None, max_length=300)
    blood_group: Optional[str] = None
    blood_group_verified: Optional[bool] = None
    record_status: Optional[str] = None
    data_source: Optional[str] = Field(default=None, max_length=120)
    consent_given: Optional[bool] = None

    existing_conditions: Optional[str] = Field(default=None, max_length=1500)
    chronic_diseases: Optional[str] = Field(default=None, max_length=1500)
    relevant_history: Optional[str] = Field(default=None, max_length=2000)
    additional_notes: Optional[str] = Field(default=None, max_length=2000)
    medical_history_verification: Optional[str] = None

    allergies: Optional[List[AllergyIn]] = None
    medications: Optional[List[MedicationIn]] = None
    surgeries: Optional[List[SurgeryIn]] = None
    emergency_contacts: Optional[List[EmergencyContactIn]] = None

    @field_validator("blood_group")
    @classmethod
    def validate_blood_group(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip() or "Unknown"
        if cleaned not in VALID_BLOOD_GROUPS:
            raise ValueError(
                f"Invalid blood group '{cleaned}'. Must be one of {sorted(VALID_BLOOD_GROUPS)}."
            )
        return cleaned


class BiometricEnrollRequest(BaseModel):
    consent_signed: bool = Field(...)
    finger_label: str = Field(default="Right Index (Simulated)", max_length=80)
