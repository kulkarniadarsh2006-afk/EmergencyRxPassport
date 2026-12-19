"""
Hybrid Symptom-vs-History Clinical Safety Cross-Check Engine.

Combines:
1. Pharmacology-aware clinical cross-check rules (via `ml_engine/drug_knowledge.py`).
2. Calibrated scikit-learn risk scoring enriched with pharmacological class features.

Strictly informational (never generates clinical diagnoses or prescriptions) and exposes
clean clinical terminology to the UI.
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from ml_engine.culprit_features import extract_all_matching_conditions
from ml_engine.drug_culprit_engine import drug_culprit_engine
from ml_engine.drug_knowledge import detect_drug_interactions, extract_drug_classes
from ml_engine.interface import (
    BaseRiskModelAdapter,
    CrossCheckWarning,
    RiskEvaluationResult,
)

try:
    import joblib
except ImportError:  # pragma: no cover
    joblib = None

MODELS_DIR = Path(__file__).resolve().parent / "models"
DEFAULT_MODEL_FILE = MODELS_DIR / "emergencyrx_risk_model.joblib"
DEFAULT_META_FILE = MODELS_DIR / "model_metadata.json"

TYPO_NORMALIZATION = {
    "asthama": "asthma",
    "astama": "asthma",
    "diabetis": "diabetes",
    "diabities": "diabetes",
    "epilepcy": "epilepsy",
    "asprin": "aspirin",
    "ibuprofin": "ibuprofen",
    "paracetmol": "paracetamol",
    "atropin": "atropine",
}

SYMPTOM_HISTORY_RULES: List[Dict[str, Any]] = [
    {
        "rule_id": "CHEST_PAIN_ASPIRIN_NSAID",
        "symptom_keywords": ["chest pain", "angina", "cardiac", "heart attack", "mi", "tightness in chest"],
        "allergy_classes": ["nsaid", "salicylate"],
        "level": "red",
        "title": "CRITICAL ALLERGY WARNING — Chest Pain Presentation",
        "template": (
            "Paramedic reported '{symptom}', and patient has a recorded NSAID/salicylate allergy to '{item}' "
            "(Severity: {severity}). Review recorded drug allergies carefully before any "
            "standard chest-pain antiplatelet or analgesic workflow; contact medical control."
        ),
    },
    {
        "rule_id": "CHEST_PAIN_NITRATE_PDE5",
        "symptom_keywords": ["chest pain", "angina", "cardiac"],
        "medication_classes": ["pde5_inhibitor"],
        "level": "red",
        "title": "CRITICAL MEDICATION INTERACTION WARNING — Chest Pain",
        "template": (
            "Paramedic reported '{symptom}', and patient has recorded PDE5 inhibitor '{item}'. "
            "Flagged for severe hypotensive interaction with vasodilator/nitrate protocols. "
            "Verify medication timing and consult medical control."
        ),
    },
    {
        "rule_id": "CHEST_PAIN_ANTICHOLINERGIC",
        "symptom_keywords": ["chest pain", "angina", "cardiac"],
        "medication_classes": ["systemic_anticholinergic"],
        "level": "amber",
        "title": "CARDIAC DEMAND CAUTION — Systemic Anticholinergic Recorded",
        "template": (
            "Paramedic reported '{symptom}', and patient record lists '{item}'. "
            "Systemic anticholinergics can elevate heart rate and myocardial oxygen demand; review cardiac status."
        ),
    },
    {
        "rule_id": "BLEEDING_ANTICOAGULANT_NSAID",
        "symptom_keywords": ["bleeding", "internal bleeding", "hemorrhage", "trauma", "accident", "head injury", "fracture", "laceration"],
        "medication_classes": ["anticoagulant", "antiplatelet", "thrombolytic", "bleeding_risk"],
        "level": "red",
        "title": "HIGH BLEEDING RISK — Anticoagulant / Antiplatelet / NSAID Recorded",
        "template": (
            "Paramedic reported '{symptom}', and patient record lists '{item}' (bleeding-risk pharmacology). "
            "Elevated internal/external hemorrhage risk; alert receiving trauma team early."
        ),
    },
    {
        "rule_id": "RESPIRATORY_NSAID_NERD",
        "symptom_keywords": ["shortness of breath", "difficulty breathing", "wheezing", "dyspnea", "respiratory", "asthma"],
        "allergy_classes": ["nerds_bronchospasm_risk", "nsaid"],
        "level": "amber",
        "title": "RESPIRATORY ALLERGY CAUTION — NSAID Sensitivity (NERD Risk)",
        "template": (
            "Paramedic reported '{symptom}', and patient has a recorded NSAID/salicylate sensitivity to '{item}' "
            "(Severity: {severity}). NSAIDs can precipitate acute bronchospasm in susceptible airways; verify respiratory status."
        ),
    },
    {
        "rule_id": "RESPIRATORY_BETA_BLOCKER",
        "symptom_keywords": ["shortness of breath", "difficulty breathing", "wheezing", "dyspnea", "respiratory", "asthma"],
        "medication_classes": ["beta_blocker"],
        "level": "amber",
        "title": "RESPIRATORY MEDICATION CAUTION — Beta-Blocker Recorded",
        "template": (
            "Paramedic reported '{symptom}', and patient takes '{item}' (beta-blocker). "
            "Beta-blockers can aggravate bronchospasm in reactive airway disease; verify airway history."
        ),
    },
    {
        "rule_id": "RESPIRATORY_ASTHMA_COPD",
        "symptom_keywords": ["shortness of breath", "difficulty breathing", "wheezing", "dyspnea", "respiratory", "asthma"],
        "condition_keywords": ["asthma", "copd", "emphysema", "bronchospasm"],
        "level": "amber",
        "title": "RESPIRATORY HISTORY ALERT",
        "template": (
            "Paramedic reported '{symptom}', and patient history records '{item}'. "
            "Consider airway/respiratory history during emergency assessment."
        ),
    },
    {
        "rule_id": "UNCONSCIOUS_DIABETES_SEIZURE",
        "symptom_keywords": ["unconscious", "unresponsive", "altered mental", "fainted", "coma", "confused", "drowsy"],
        "condition_keywords": ["diabetes", "hypoglycemia", "epilepsy", "seizure", "insulin"],
        "medication_classes": ["hypoglycemic", "antiepileptic", "respiratory_cns_depressant"],
        "level": "amber",
        "title": "METABOLIC / NEUROLOGICAL HISTORY ALERT — Unresponsive Patient",
        "template": (
            "Paramedic reported '{symptom}', and patient profile includes '{item}'. "
            "Prioritize checking recorded metabolic/neurological history and medication records."
        ),
    },
    {
        "rule_id": "INFECTION_ANTIBIOTIC_ALLERGY",
        "symptom_keywords": ["fever", "sepsis", "infection", "chills"],
        "allergy_classes": ["antibiotic", "beta_lactam", "cephalosporin", "sulfonamide", "fluoroquinolone", "glycopeptide", "macrolide"],
        "level": "red",
        "title": "CRITICAL ANTIBIOTIC ALLERGY WARNING",
        "template": (
            "Paramedic reported '{symptom}', and patient has a recorded antibiotic allergy to '{item}' "
            "(Severity: {severity}). Flagged prior to empiric antibiotic selection."
        ),
    },
    {
        "rule_id": "CONTRAST_IODINE_ALLERGY",
        "symptom_keywords": ["stroke", "head injury", "trauma", "accident", "chest pain", "abdominal pain", "contrast ct", "ct scan", "contrast imaging", "angiography"],
        "allergy_classes": ["contrast_allergen"],
        "level": "amber",
        "title": "IMAGING CONTRAST ALLERGY ALERT",
        "template": (
            "Paramedic reported '{symptom}', and patient has a recorded sensitivity to '{item}'. "
            "Notify receiving hospital ED before contrast-enhanced CT/imaging."
        ),
    },
    {
        "rule_id": "CONTACT_LATEX_ALLERGY",
        "symptom_keywords": ["trauma", "accident", "bleeding", "surgery", "intubation", "catheter", "laceration"],
        "allergy_classes": ["contact_allergen"],
        "level": "amber",
        "title": "LATEX / CONTACT ALLERGY PRECAUTION",
        "template": (
            "Paramedic reported '{symptom}', and patient has a recorded contact allergy to '{item}'. "
            "Use latex-free gloves, airways, and IV/catheter supplies."
        ),
    },
    {
        "rule_id": "ANAPHYLAXIS_SEVERE_ALLERGY",
        "symptom_keywords": ["anaphylaxis", "allergic reaction", "swelling", "hives", "rash", "throat tightness"],
        "allergy_classes": ["*"],
        "level": "red",
        "title": "SEVERE ALLERGY PROFILE ALERT",
        "template": (
            "Paramedic reported '{symptom}'. Patient has documented allergy '{item}' "
            "(Severity: {severity}). Review all recorded allergens immediately."
        ),
    },
    {
        "rule_id": "HYPOTENSION_VASODILATOR",
        "symptom_keywords": ["hypotension", "low blood pressure", "low bp", "shock", "fainting", "collapse"],
        "medication_classes": ["nitrate_vasodilator", "pde5_inhibitor", "ace_inhibitor", "arb", "calcium_channel_blocker", "beta_blocker", "loop_diuretic"],
        "level": "amber",
        "title": "HEMODYNAMIC / HYPOTENSION MEDICATION ALERT",
        "template": (
            "Paramedic reported '{symptom}', and patient record lists '{item}'. "
            "Vasodilators or antihypertensives may contribute to hypotension; review hemodynamic status."
        ),
    },
    {
        "rule_id": "SCAR_SEVERE_SKIN_DRUG",
        "symptom_keywords": ["blistering", "sjs", "ten", "dress", "skin peeling", "mucosal"],
        "allergy_classes": ["scar_allergy_risk"],
        "medication_classes": ["scar_allergy_risk"],
        "level": "red",
        "title": "SEVERE CUTANEOUS ADVERSE REACTION (SCAR) CULPRIT ALERT",
        "template": (
            "Paramedic reported '{symptom}', and patient profile includes '{item}'. "
            "High-alert medicine for severe cutaneous reactions (SJS/TEN/DRESS); avoid re-exposure and notify ED."
        ),
    },
]


def _normalize_list(items: List[str]) -> List[str]:
    return [s.strip() for s in items if s and s.strip()]


def _normalize_clinical_text(text: str) -> str:
    lowered = str(text or "").lower()
    for wrong, right in TYPO_NORMALIZATION.items():
        lowered = re.sub(rf"\b{re.escape(wrong)}\b", right, lowered)
    return lowered


def make_interaction_text_v1(
    observed_symptom: str,
    allergies: str,
    medications: str,
    conditions: str,
    allergy_severity: str,
) -> str:
    """
    Pharmacology-enriched pairwise interaction feature builder (v2).
    Combines word tokens AND pharmacological class tokens (`alg_class_*`, `med_class_*`)
    so unseen drugs in known classes (e.g., ibuprofen vs atropine) never collapse to identical features.
    """
    sym = re.sub(r"[^a-z0-9]+", "_", _normalize_clinical_text(observed_symptom)).strip("_")
    sev = re.sub(r"[^a-z0-9]+", "_", str(allergy_severity).lower()).strip("_")

    canon_syms = extract_all_matching_conditions(observed_symptom)
    tokens = [f"sym_{sym}", f"sev_{sev}", f"{sym}_x_sev_{sev}"]
    for cs in canon_syms:
        if cs != sym:
            tokens.append(f"sym_{cs}")
            tokens.append(f"{cs}_x_sev_{sev}")

    norm_alg = _normalize_clinical_text(allergies)
    norm_med = _normalize_clinical_text(medications)
    norm_cond = _normalize_clinical_text(conditions)

    for prefix, raw in [("alg", norm_alg), ("med", norm_med), ("cond", norm_cond)]:
        words = [w for w in re.findall(r"[a-z0-9]+", raw) if len(w) > 2]
        for w in words:
            tokens.append(f"{prefix}_{w}")
            tokens.append(f"{sym}_x_{prefix}_{w}")
            for cs in canon_syms:
                if cs != sym:
                    tokens.append(f"{cs}_x_{prefix}_{w}")

    # Inject pharmacological class tokens for allergies & medications
    for cls in extract_drug_classes(norm_alg):
        tokens.append(f"alg_class_{cls}")
        tokens.append(f"{sym}_x_alg_class_{cls}")
        for cs in canon_syms:
            if cs != sym:
                tokens.append(f"{cs}_x_alg_class_{cls}")

    for cls in extract_drug_classes(norm_med):
        tokens.append(f"med_class_{cls}")
        tokens.append(f"{sym}_x_med_class_{cls}")
        for cs in canon_syms:
            if cs != sym:
                tokens.append(f"{cs}_x_med_class_{cls}")

    return " ".join(tokens)


def _find_installed_ml_artifacts() -> List[str]:
    if not MODELS_DIR.exists():
        return []
    supported_ext = {".pkl", ".joblib", ".onnx", ".pt", ".h5", ".json"}
    return [
        p.name
        for p in sorted(MODELS_DIR.iterdir())
        if p.is_file() and p.suffix.lower() in supported_ext and p.name != "README.md"
    ]


class ClinicalCrossCheckEngine(BaseRiskModelAdapter):
    """
    Combines pharmacology-aware clinical cross-checks with calibrated risk scoring
    loaded from `ml_engine/models/emergencyrx_risk_model.joblib`.
    """

    def __init__(self) -> None:
        self._cached_model: Any = None
        self._cached_mtime: Optional[float] = None
        self._cached_meta: Dict[str, Any] = {}
        self._load_error: Optional[str] = None

    def _ensure_model_loaded(self) -> Tuple[Any, Dict[str, Any]]:
        if joblib is None or not DEFAULT_MODEL_FILE.exists():
            self._cached_model = None
            self._cached_mtime = None
            return None, {}

        mtime = DEFAULT_MODEL_FILE.stat().st_mtime
        if self._cached_model is not None and self._cached_mtime == mtime:
            return self._cached_model, self._cached_meta

        try:
            model = joblib.load(DEFAULT_MODEL_FILE)
            meta: Dict[str, Any] = {}
            if DEFAULT_META_FILE.exists():
                meta = json.loads(DEFAULT_META_FILE.read_text(encoding="utf-8"))
            self._cached_model = model
            self._cached_mtime = mtime
            self._cached_meta = meta
            self._load_error = None
            return model, meta
        except Exception as exc:
            self._cached_model = None
            self._load_error = str(exc)
            return None, {}

    def get_model_info(self) -> Dict[str, Any]:
        artifacts = _find_installed_ml_artifacts()
        model, meta = self._ensure_model_loaded()
        return {
            "ml_artifacts_found": artifacts,
            "ml_model_active": model is not None,
            "ml_model_name": meta.get("model_name", "Clinical Safety Cross-Check"),
            "selected_architecture": meta.get("selected_architecture"),
            "test_metrics": meta.get("test_metrics"),
            "load_error": self._load_error,
            "models_directory": str(MODELS_DIR),
            "rules_count": len(SYMPTOM_HISTORY_RULES),
        }

    def _predict_ml_for_symptom(
        self,
        model: Any,
        symptom: str,
        allergies: List[Dict[str, Any]],
        medications: List[Dict[str, Any]],
        history: Dict[str, Any],
    ) -> Dict[str, Any]:
        allergy_str = "; ".join(
            (a.get("allergen") or "").strip() for a in allergies if a.get("allergen")
        ) or "none"
        sev_values = [(a.get("severity") or "Unknown") for a in allergies if a.get("allergen")]
        if "Critical" in sev_values:
            sev_str = "Critical"
        elif "Moderate" in sev_values:
            sev_str = "Moderate"
        elif "Mild" in sev_values:
            sev_str = "Mild"
        else:
            sev_str = "none"

        med_str = "; ".join(
            (m.get("medication_name") or "").strip() for m in medications if m.get("medication_name")
        ) or "none"
        cond_str = " ".join(
            part
            for part in [
                history.get("existing_conditions") or "",
                history.get("chronic_diseases") or "",
            ]
            if part and part.strip()
        ) or "none"

        feat_text = make_interaction_text_v1(symptom, allergy_str, med_str, cond_str, sev_str)
        pred_label = str(model.predict([feat_text])[0])
        probs_raw = model.predict_proba([feat_text])[0]
        classes = [str(c) for c in model.classes_]
        probs = {cls: round(float(p), 4) for cls, p in zip(classes, probs_raw)}

        effective_level = "none"
        if pred_label == "red" and probs.get("red", 0.0) >= 0.60:
            effective_level = "red"
        elif pred_label == "amber" and probs.get("amber", 0.0) >= 0.55:
            effective_level = "amber"

        confidence_pct = round(probs.get(effective_level, probs.get(pred_label, 0.0)) * 100, 1)

        return {
            "symptom": symptom,
            "predicted_class": pred_label,
            "effective_level": effective_level,
            "confidence_pct": confidence_pct,
            "probabilities": probs,
            "feature_preview": feat_text,
        }

    def evaluate(
        self,
        profile: Dict[str, Any],
        observed_symptoms: List[str],
        notes: str = "",
    ) -> RiskEvaluationResult:
        cleaned_symptoms = _normalize_list(observed_symptoms)
        combined_text = _normalize_clinical_text(
            " ".join(cleaned_symptoms + ([notes.strip()] if notes else []))
        )

        allergies = profile.get("allergies", [])
        medications = profile.get("medications", [])
        history = profile.get("medical_history") or {}

        warnings: List[CrossCheckWarning] = []
        seen_keys: set[Tuple[str, str]] = set()

        if combined_text:
            for rule in SYMPTOM_HISTORY_RULES:
                matched_symptom = next(
                    (kw for kw in rule["symptom_keywords"] if kw in combined_text),
                    None,
                )
                if not matched_symptom:
                    continue

                if "allergy_classes" in rule:
                    target_classes = set(rule["allergy_classes"])
                    for al in allergies:
                        allergen_name = (al.get("allergen") or "").strip()
                        if not allergen_name:
                            continue
                        al_lower = _normalize_clinical_text(allergen_name)
                        al_classes = set(extract_drug_classes(al_lower))
                        if "*" in target_classes or (al_classes & target_classes):
                            key = (rule["rule_id"], f"allergy:{al_lower}")
                            if key in seen_keys:
                                continue
                            seen_keys.add(key)
                            warnings.append(
                                CrossCheckWarning(
                                    level=rule["level"],
                                    title=rule["title"],
                                    message=rule["template"].format(
                                        symptom=matched_symptom.title(),
                                        item=allergen_name,
                                        severity=al.get("severity", "Unknown"),
                                    ),
                                    matched_symptom=matched_symptom.title(),
                                    matched_record_item=allergen_name,
                                    record_category="Allergy",
                                    source=al.get("source", "Patient Self-Report"),
                                    verification_status=al.get("verification_status", "Patient-Reported"),
                                )
                            )

                if "medication_classes" in rule:
                    target_med_classes = set(rule["medication_classes"])
                    for med in medications:
                        med_name = (med.get("medication_name") or "").strip()
                        if not med_name:
                            continue
                        med_lower = _normalize_clinical_text(med_name)
                        med_classes = set(extract_drug_classes(med_lower))
                        if med_classes & target_med_classes:
                            key = (rule["rule_id"], f"med:{med_lower}")
                            if key in seen_keys:
                                continue
                            seen_keys.add(key)
                            warnings.append(
                                CrossCheckWarning(
                                    level=rule["level"],
                                    title=rule["title"],
                                    message=rule["template"].format(
                                        symptom=matched_symptom.title(),
                                        item=f"{med_name} ({med.get('status', 'Current')})",
                                    ),
                                    matched_symptom=matched_symptom.title(),
                                    matched_record_item=med_name,
                                    record_category="Medication",
                                    source=med.get("source", "Patient Self-Report"),
                                    verification_status=med.get("verification_status", "Patient-Reported"),
                                )
                            )

                if "condition_keywords" in rule:
                    cond_blob = " ".join(
                        [
                            history.get("existing_conditions") or "",
                            history.get("chronic_diseases") or "",
                            history.get("relevant_history") or "",
                        ]
                    ).strip()
                    cond_lower = _normalize_clinical_text(cond_blob)
                    matched_conds = [ck.title() for ck in rule["condition_keywords"] if ck in cond_lower]
                    if matched_conds:
                        key = (rule["rule_id"], "cond_group")
                        if key not in seen_keys:
                            seen_keys.add(key)
                            joined_items = ", ".join(matched_conds)
                            warnings.append(
                                CrossCheckWarning(
                                    level=rule["level"],
                                    title=rule["title"],
                                    message=rule["template"].format(
                                        symptom=matched_symptom.title(),
                                        item=joined_items,
                                    ),
                                    matched_symptom=matched_symptom.title(),
                                    matched_record_item=joined_items,
                                    record_category="Condition",
                                    source=history.get("source", "Patient Self-Report"),
                                    verification_status=history.get("verification_status", "Patient-Reported"),
                                )
                            )

        for al in allergies:
            if al.get("severity") == "Critical":
                allergen_name = (al.get("allergen") or "").strip()
                already_flagged = any(
                    w.record_category == "Allergy"
                    and w.matched_record_item.lower() == allergen_name.lower()
                    for w in warnings
                )
                if allergen_name and not already_flagged:
                    warnings.append(
                        CrossCheckWarning(
                            level="red",
                            title="RECORDED CRITICAL ALLERGY ON FILE",
                            message=(
                                f"Patient has a Critical recorded allergy to '{allergen_name}'"
                                f"{' (' + al['reaction'] + ')' if al.get('reaction') else ''}. "
                                "Verify before administering any medication."
                            ),
                            matched_symptom=", ".join(cleaned_symptoms) if cleaned_symptoms else "General Review",
                            matched_record_item=allergen_name,
                            record_category="Allergy",
                            source=al.get("source", "Patient Self-Report"),
                            verification_status=al.get("verification_status", "Patient-Reported"),
                        )
                    )

        model, meta = self._ensure_model_loaded()
        ml_predictions: List[Dict[str, Any]] = []
        if model is not None and cleaned_symptoms:
            for sym in cleaned_symptoms:
                pred = self._predict_ml_for_symptom(model, sym, allergies, medications, history)
                eff = pred["effective_level"]
                rule_levels = [
                    w.level
                    for w in warnings
                    if (w.matched_symptom.lower() in sym.lower() or sym.lower() in w.matched_symptom.lower())
                ]
                if "red" in rule_levels:
                    pred["effective_level"] = "red"
                    pred["confidence_pct"] = max(pred["confidence_pct"], 95.0)
                elif "amber" in rule_levels and eff == "none":
                    pred["effective_level"] = "amber"
                    pred["confidence_pct"] = max(pred["confidence_pct"], 90.0)

                ml_predictions.append(pred)

                if pred["effective_level"] in {"red", "amber"}:
                    has_same_level_rule = any(
                        w.level == pred["effective_level"]
                        and (w.matched_symptom.lower() in sym.lower() or sym.lower() in w.matched_symptom.lower())
                        for w in warnings
                    )
                    if not has_same_level_rule:
                        conf_pct = pred["confidence_pct"]
                        warnings.append(
                            CrossCheckWarning(
                                level=pred["effective_level"],
                                title="CLINICAL HISTORY RISK ALERT",
                                message=(
                                    f"Clinical safety check flagged '{sym}' as "
                                    f"{'HIGH RISK' if pred['effective_level'] == 'red' else 'REVIEW REQUIRED'} "
                                    f"(confidence: {conf_pct}%) based on the patient's recorded allergies, "
                                    "medications, and conditions. Verify records before intervention."
                                ),
                                matched_symptom=sym,
                                matched_record_item=f"Risk Confidence {conf_pct}%",
                                record_category="Clinical History Check",
                                source="Clinical Safety Cross-Check",
                                verification_status="Automated Screening",
                            )
                        )

        # Detect high-priority drug-drug interactions across recorded medications
        med_names = [
            (m.get("medication_name") or "").strip()
            for m in medications
            if m.get("medication_name")
        ]
        for ddi in detect_drug_interactions(med_names):
            warnings.append(
                CrossCheckWarning(
                    level="red" if ddi["priority"] == "High" else "amber",
                    title=f"DRUG INTERACTION ALERT — {ddi['title']}",
                    message=f"Recorded medications ({ddi['drugs']}): {ddi['safety_note']}",
                    matched_symptom=", ".join(cleaned_symptoms) if cleaned_symptoms else "Medication Review",
                    matched_record_item=ddi["drugs"],
                    record_category="Drug Interaction",
                    source="Pharmacology Reference Catalog",
                    verification_status="Reference Cross-Check",
                )
            )

        prio = {"red": 0, "amber": 1, "blue": 2, "grey": 3}
        warnings.sort(key=lambda w: prio.get(w.level, 3))

        culprit_analysis = drug_culprit_engine.evaluate_patient_profile(profile, cleaned_symptoms)
        info = self.get_model_info()
        return RiskEvaluationResult(
            observed_symptoms=cleaned_symptoms,
            warnings=warnings,
            ml_model_active=info["ml_model_active"],
            ml_model_name=info["ml_model_name"],
            engine_mode="Clinical Safety Check Active" if info["ml_model_active"] else "Clinical Rule Check",
            notes=notes,
            raw_ml_metadata={
                **info,
                "predictions": ml_predictions,
                "culprit_analysis": culprit_analysis,
                "culprit_engine_info": drug_culprit_engine.get_info(),
            },
        )


cross_check_engine = ClinicalCrossCheckEngine()
