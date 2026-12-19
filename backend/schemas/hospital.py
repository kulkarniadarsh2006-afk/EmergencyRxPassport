"""Hospital directory and handover schemas."""

from typing import Optional
from pydantic import BaseModel, Field, field_validator


class HospitalCreate(BaseModel):
    hospital_code: Optional[str] = Field(default=None, max_length=40)
    name: str = Field(..., min_length=2, max_length=160)
    location: str = Field(..., min_length=2, max_length=220)
    contact_number: str = Field(..., min_length=3, max_length=40)
    emergency_dept_contact: str = Field(..., min_length=3, max_length=40)
    status: str = Field(default="Active")

    @field_validator("status")
    @classmethod
    def check_status(cls, v: str) -> str:
        return v if v in {"Active", "Divert", "Inactive"} else "Active"


class HospitalUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    location: Optional[str] = Field(default=None, min_length=2, max_length=220)
    contact_number: Optional[str] = Field(default=None, min_length=3, max_length=40)
    emergency_dept_contact: Optional[str] = Field(default=None, min_length=3, max_length=40)
    status: Optional[str] = None
