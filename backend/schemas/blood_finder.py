"""Pydantic schemas for Emergency Blood Finder module."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field

BloodGroupType = Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
BloodComponentType = Literal[
    "Whole blood",
    "Packed red blood cells (PRBC)",
    "Platelets",
    "Plasma",
]
RequestStatusType = Literal[
    "Pending",
    "Blood bank contacted",
    "Availability confirmed",
    "Blood arranged",
    "Request completed",
    "Request cancelled",
]
PriorityType = Literal["Critical", "Urgent", "High"]


class BloodBankCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    address: str = Field(..., min_length=3, max_length=400)
    city: Optional[str] = Field(default="", max_length=120)
    state: Optional[str] = Field(default="", max_length=120)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    contact_number: str = Field(..., min_length=5, max_length=60)
    alternate_contact: Optional[str] = Field(default="", max_length=60)
    operating_hours: str = Field(default="24/7", max_length=120)
    available_components: List[BloodComponentType] = Field(default_factory=list)
    verification_status: Literal["Verified", "Registered", "Pending Verification"] = "Registered"
    data_source: str = Field(default="Manual Registration", max_length=120)
    license_number: Optional[str] = Field(default="", max_length=100)


class BloodInventoryUpdateItem(BaseModel):
    blood_group: BloodGroupType
    component: BloodComponentType
    units_available: int = Field(..., ge=0, le=5000)
    is_verified: bool = False
    data_source: str = Field(default="Direct Blood Bank Confirmation", max_length=140)


class BloodInventoryBatchUpdate(BaseModel):
    items: List[BloodInventoryUpdateItem] = Field(..., min_length=1)


class BloodRequestCreate(BaseModel):
    patient_id: Optional[int] = None
    required_component: BloodComponentType
    required_quantity: int = Field(..., ge=1, le=50)
    accident_location: str = Field(..., min_length=2, max_length=300)
    accident_latitude: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    accident_longitude: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    requesting_hospital: Optional[str] = Field(default="", max_length=200)
    requesting_paramedic: Optional[str] = Field(default="", max_length=150)
    request_priority: PriorityType = "Urgent"
    notes: Optional[str] = Field(default="", max_length=600)


class BloodBankContactLogRequest(BaseModel):
    blood_bank_id: Optional[int] = None
    external_place_id: Optional[str] = Field(default="", max_length=120)
    blood_bank_name: str = Field(..., min_length=2, max_length=200)
    contact_number: Optional[str] = Field(default="", max_length=80)
    distance_km: Optional[float] = Field(default=None, ge=0.0)
    contact_method: Literal["Phone Call", "Direct API", "Radio/Dispatch"] = "Phone Call"
    response_summary: str = Field(..., min_length=2, max_length=500)
    confirmed_availability: Literal[
        "Confirmed", "Partial", "Unavailable", "Pending Confirmation"
    ] = "Pending Confirmation"
    confirmed_units: Optional[int] = Field(default=None, ge=0, le=500)


class BloodRequestStatusUpdate(BaseModel):
    new_status: RequestStatusType
    update_note: Optional[str] = Field(default="", max_length=500)
