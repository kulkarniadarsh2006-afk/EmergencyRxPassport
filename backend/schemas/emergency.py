"""Emergency report, symptom cross-check, and hospital handover schemas."""

from typing import List, Optional
from pydantic import BaseModel, Field


class GenerateReportRequest(BaseModel):
    patient_id: int
    identification_log_id: Optional[int] = None
    target_hospital_id: Optional[int] = None
    notes: Optional[str] = Field(default="", max_length=500)


class HandoverDispatchRequest(BaseModel):
    target_hospital_id: Optional[int] = None
    handover_status: str = Field(default="Dispatched")


class SymptomCrossCheckRequest(BaseModel):
    patient_id: int
    observed_symptoms: List[str] = Field(default_factory=list)
    notes: Optional[str] = Field(default="", max_length=500)


class DrugCulpritCheckRequest(BaseModel):
    drugs: List[str] = Field(default_factory=list)
    allergy_drugs: List[str] = Field(default_factory=list)
    observed_conditions: List[str] = Field(default_factory=list)
