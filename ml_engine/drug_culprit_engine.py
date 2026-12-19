"""
Drug Reaction & Trauma Culprit Attribution Engine for EmergencyRx Passport.

Uses the trained `drug_culprit_model.joblib` classifier + the unified 164-drug
CSV reference catalog (`ml_engine/data/unified_drug_reference.json`) to distinguish
which drugs in a patient's profile or trauma scenario are likely causing/aggravating
an observed condition (via allergy or pharmacological risk) vs. which other drugs
are NOT involved.

Strictly informational — never generates diagnoses or prescribing orders.
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import joblib
except ImportError:  # pragma: no cover
    joblib = None

from ml_engine.culprit_features import canonicalize_condition, make_culprit_feature_text
from ml_engine.drug_knowledge import (
    detect_drug_interactions,
    extract_drug_classes,
    load_unified_drug_catalog,
    lookup_drug_profile,
)

MODELS_DIR = Path(__file__).resolve().parent / "models"
CULPRIT_MODEL_FILE = MODELS_DIR / "drug_culprit_model.joblib"
CULPRIT_META_FILE = MODELS_DIR / "drug_culprit_metadata.json"

ATTRIBUTION_LABELS = {
    "allergic_hypersensitivity": "Likely Allergic / Hypersensitivity Culprit",
    "pharmacological_risk": "Likely Pharmacological / Trauma Risk",
    "not_involved": "Not Typically Involved",
}


class DrugCulpritEngine:
    def __init__(self) -> None:
        self._model: Any = None
        self._mtime: Optional[float] = None
        self._meta: Dict[str, Any] = {}

    def _ensure_loaded(self) -> tuple[Any, Dict[str, Any]]:
        if joblib is None or not CULPRIT_MODEL_FILE.exists():
            return None, {}
        mtime = CULPRIT_MODEL_FILE.stat().st_mtime
        if self._model is not None and self._mtime == mtime:
            return self._model, self._meta
        model = joblib.load(CULPRIT_MODEL_FILE)
        meta: Dict[str, Any] = {}
        if CULPRIT_META_FILE.exists():
            meta = json.loads(CULPRIT_META_FILE.read_text(encoding="utf-8"))
        self._model = model
        self._mtime = mtime
        self._meta = meta
        return model, meta

    def get_info(self) -> Dict[str, Any]:
        model, meta = self._ensure_loaded()
        catalog = load_unified_drug_catalog()
        return {
            "culprit_model_active": model is not None,
            "drug_catalog_count": len(catalog.get("drugs", [])),
            "reaction_phenotypes_count": len(catalog.get("reaction_phenotypes", [])),
            "drug_interactions_count": len(catalog.get("drug_interactions", [])),
            "held_out_metrics": meta.get("held_out_metrics", {}),
        }

    def _predict_single(
        self,
        drug_name: str,
        condition_text: str,
        is_recorded_allergy: bool = False,
    ) -> Dict[str, Any]:
        model, _ = self._ensure_loaded()
        profile = lookup_drug_profile(drug_name)
        classes = extract_drug_classes(drug_name)
        canon_cond = canonicalize_condition(condition_text)

        if model is None:
            return {
                "drug_input": drug_name,
                "canonical_drug": profile["drug_name"] if profile else drug_name,
                "role": "allergy" if is_recorded_allergy else "medication",
                "condition": condition_text,
                "prediction": "not_involved",
                "status_label": ATTRIBUTION_LABELS["not_involved"],
                "confidence_pct": 0.0,
                "involvement_score": 0.0,
                "reason": "Attribution model unavailable.",
                "reference": profile,
            }

        feat = make_culprit_feature_text(drug_name, condition_text, is_recorded_allergy=is_recorded_allergy)
        pred_cls = str(model.predict([feat])[0])
        probs_raw = model.predict_proba([feat])[0]
        class_names = [str(c) for c in model.classes_]
        probs = {c: float(p) for c, p in zip(class_names, probs_raw)}

        # Compute probability of being involved vs not involved
        involvement_prob = probs.get("allergic_hypersensitivity", 0.0) + probs.get("pharmacological_risk", 0.0)
        not_involved_prob = probs.get("not_involved", 0.0)

        # Conservative precision threshold: require strong predicted culprit class or >=0.55 involvement
        if pred_cls == "not_involved" and involvement_prob < 0.55:
            final_cls = "not_involved"
            conf = round(not_involved_prob * 100, 1)
        elif pred_cls == "not_involved":
            final_cls = (
                "allergic_hypersensitivity"
                if probs.get("allergic_hypersensitivity", 0.0) >= probs.get("pharmacological_risk", 0.0)
                else "pharmacological_risk"
            )
            conf = round(probs.get(final_cls, involvement_prob) * 100, 1)
        else:
            final_cls = pred_cls
            conf = round(probs.get(final_cls, 0.0) * 100, 1)

        # Build concise factual explanation backed by CSV drug profile
        ref_uses = profile.get("uses", "Not in reference list (class-based evaluation)") if profile else "Not in reference list (class-based evaluation)"
        ref_allergy = profile.get("allergic_reactions", "Documented sensitivity or class allergy") if profile else "Class-matched / reported hypersensitivity"
        ref_adverse = profile.get("common_adverse_effects", "") if profile else ""
        ref_serious = profile.get("serious_risks", "") if profile else ""

        # Guard against borderline false positives for completely unlisted/unclassified medications
        if profile is None and not classes and not is_recorded_allergy and involvement_prob < 0.72:
            final_cls = "not_involved"
            conf = round(max(not_involved_prob, 0.75) * 100, 1)

        if final_cls == "allergic_hypersensitivity":
            reason = (
                f"Matches allergic/hypersensitivity profile for '{condition_text}': {ref_allergy}."
                + (" (Recorded as a patient allergy.)" if is_recorded_allergy else "")
            )
        elif final_cls == "pharmacological_risk":
            detail = ref_serious or ref_adverse or (", ".join(classes) if classes else "Class pharmacology risk")
            reason = f"Known pharmacological / trauma hazard for '{condition_text}': {detail}."
        else:
            reason = (
                f"Not typically implicated in '{condition_text}' "
                f"(primary uses: {ref_uses}; check clinical context if reaction persists)."
            )

        return {
            "drug_input": drug_name,
            "canonical_drug": profile["drug_name"] if profile else drug_name,
            "drug_class": profile["drug_class"] if profile else (", ".join(classes) or "Unclassified"),
            "emergency_relevance": profile.get("emergency_relevance", "Unknown") if profile else "Unknown",
            "role": "Recorded Allergy" if is_recorded_allergy else "Medication / Administered",
            "condition": condition_text,
            "canonical_condition": canon_cond,
            "prediction": final_cls,
            "status_label": ATTRIBUTION_LABELS.get(final_cls, final_cls),
            "confidence_pct": conf,
            "involvement_score": round(involvement_prob * 100, 1),
            "reason": reason,
            "uses": ref_uses,
            "allergic_reactions": ref_allergy,
            "common_adverse_effects": ref_adverse,
            "serious_risks": ref_serious,
        }

    def evaluate_drugs_for_conditions(
        self,
        drug_items: List[Dict[str, Any]],
        conditions: List[str],
    ) -> Dict[str, Any]:
        """
        Evaluate a list of drugs ({name, is_allergy}) against one or more observed
        symptoms/conditions and partition them cleanly into:
          - involved_drugs (likely causing/aggravating at least one observed condition)
          - not_involved_drugs (unlikely culprits for the observed condition(s))
          - interactions (high-priority drug-drug combinations)
        """
        clean_conditions = [c.strip() for c in conditions if c and c.strip()]
        if not clean_conditions:
            clean_conditions = ["General Emergency Review"]

        involved: List[Dict[str, Any]] = []
        not_involved: List[Dict[str, Any]] = []
        seen_names: set[tuple[str, bool]] = set()
        med_names_for_ddi: List[str] = []

        for item in drug_items:
            raw_name = str(item.get("name") or "").strip()
            is_allergy = bool(item.get("is_allergy", False))
            if not raw_name:
                continue
            dedup_key = (raw_name.lower(), is_allergy)
            if dedup_key in seen_names:
                continue
            seen_names.add(dedup_key)
            if not is_allergy:
                med_names_for_ddi.append(raw_name)

            # Evaluate across all provided conditions and pick highest-involvement condition
            evals = [
                self._predict_single(raw_name, cond, is_recorded_allergy=is_allergy)
                for cond in clean_conditions
            ]
            best = max(evals, key=lambda e: (1 if e["prediction"] != "not_involved" else 0, e["involvement_score"]))
            if best["prediction"] != "not_involved":
                involved.append(best)
            else:
                not_involved.append(best)

        involved.sort(key=lambda x: x["involvement_score"], reverse=True)
        not_involved.sort(key=lambda x: x["confidence_pct"], reverse=True)

        interactions = detect_drug_interactions(med_names_for_ddi)

        return {
            "conditions_evaluated": clean_conditions,
            "involved_drugs": involved,
            "not_involved_drugs": not_involved,
            "drug_interactions": interactions,
            "disclaimer": (
                "Informational pharmacology attribution based on drug reference datasets. "
                "Not a clinical diagnosis or prescribing directive — follow local EMS protocol."
            ),
        }

    def evaluate_patient_profile(
        self,
        profile: Dict[str, Any],
        observed_symptoms: List[str],
    ) -> Dict[str, Any]:
        items: List[Dict[str, Any]] = []
        for al in profile.get("allergies", []):
            if al.get("allergen"):
                items.append({"name": al["allergen"], "is_allergy": True})
        for med in profile.get("medications", []):
            if med.get("medication_name"):
                items.append({"name": med["medication_name"], "is_allergy": False})
        if not items or not observed_symptoms:
            return {
                "conditions_evaluated": observed_symptoms,
                "involved_drugs": [],
                "not_involved_drugs": [],
                "drug_interactions": detect_drug_interactions(
                    [m["medication_name"] for m in profile.get("medications", []) if m.get("medication_name")]
                ),
                "disclaimer": (
                    "Informational pharmacology attribution based on drug reference datasets. "
                    "Not a clinical diagnosis or prescribing directive — follow local EMS protocol."
                ),
            }
        return self.evaluate_drugs_for_conditions(items, observed_symptoms)

    def search_reference(self, query: str = "", emergency_only: bool = False, limit: int = 30) -> Dict[str, Any]:
        catalog = load_unified_drug_catalog()
        q = query.strip().lower()
        results: List[Dict[str, Any]] = []
        for d in catalog.get("drugs", []):
            if emergency_only and d.get("emergency_relevance") != "High":
                continue
            if q:
                haystack = " ".join(
                    [
                        d.get("drug_name", ""),
                        d.get("category", ""),
                        d.get("drug_class", ""),
                        d.get("uses", ""),
                        d.get("allergic_reactions", ""),
                        d.get("common_adverse_effects", ""),
                        d.get("serious_risks", ""),
                    ]
                ).lower()
                if q not in haystack:
                    continue
            results.append(d)
            if len(results) >= limit:
                break
        return {
            "total_catalog_drugs": len(catalog.get("drugs", [])),
            "matches": results,
            "reaction_phenotypes": catalog.get("reaction_phenotypes", []) if not q else [],
            "drug_interactions": catalog.get("drug_interactions", []) if not q else [],
        }


drug_culprit_engine = DrugCulpritEngine()
