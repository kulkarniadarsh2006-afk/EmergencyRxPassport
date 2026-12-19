"""
Abstract interface for user-supplied trained ML models & symptom-history risk cross-checkers.

IMPORTANT ARCHITECTURAL & SAFETY BOUNDARIES:
- Never generates clinical diagnoses, prescriptions, or autonomous treatment orders.
- Cross-references field observations reported by a paramedic against the patient's
  actual registered medical history (allergies, medications, chronic conditions, surgeries).
- Trained ML models (e.g. .pkl / .joblib / custom Python scorers) placed in `ml_engine/models/`
  can implement `BaseRiskModelAdapter` to augment deterministic safety alerts.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class CrossCheckWarning:
    level: str  # "red", "amber", "blue", "grey"
    title: str
    message: str
    matched_symptom: str
    matched_record_item: str
    record_category: str  # "Allergy", "Medication", "Condition", "ML_Risk_Score"
    source: str
    verification_status: str
    disclaimer: str = (
        "Alert based on recorded patient history and field observation. "
        "Not a clinical diagnosis or prescription — follow EMS protocol and medical control."
    )


@dataclass
class RiskEvaluationResult:
    observed_symptoms: List[str]
    warnings: List[CrossCheckWarning]
    ml_model_active: bool
    ml_model_name: str
    engine_mode: str
    notes: str = ""
    raw_ml_metadata: Dict[str, Any] = field(default_factory=dict)


class BaseRiskModelAdapter(ABC):
    """Contract for custom trained ML models or deterministic clinical cross-check engines."""

    @abstractmethod
    def get_model_info(self) -> Dict[str, Any]:
        """Return model/ruleset readiness and metadata."""

    @abstractmethod
    def evaluate(
        self,
        profile: Dict[str, Any],
        observed_symptoms: List[str],
        notes: str = "",
    ) -> RiskEvaluationResult:
        """Evaluate field-observed symptoms against a patient's registered medical profile."""
