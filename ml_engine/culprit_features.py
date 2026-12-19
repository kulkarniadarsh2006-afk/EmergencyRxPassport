"""
Shared feature builder and condition canonicalizer for the EmergencyRx
Drug-Condition / Trauma Culprit Attribution Model (`drug_culprit_model.joblib`).
"""

import re
from typing import Any, Dict, List, Optional
from ml_engine.drug_knowledge import extract_drug_classes, lookup_drug_profile

# Canonical emergency & reaction conditions mapped from paramedic/clinical phrasing
CONDITION_ALIASES: List[tuple[str, List[str]]] = [
    ("anaphylaxis", ["anaphylaxis", "anaphylactic", "throat swelling", "throat tightness", "allergic shock", "allergic reaction"]),
    ("angioedema", ["angioedema", "lip swelling", "tongue swelling", "facial swelling", "swelling"]),
    ("urticaria_rash", ["urticaria", "hives", "rash", "itching", "pruritus", "flushing"]),
    ("scar_skin", ["sjs", "ten", "dress", "blistering", "skin peeling", "mucosal lesions", "severe cutaneous"]),
    ("bronchospasm", ["bronchospasm", "shortness of breath", "difficulty breathing", "dyspnea", "wheezing", "asthma", "breathlessness"]),
    ("bleeding", ["bleeding", "active bleeding", "internal bleeding", "hemorrhage", "haemorrhage", "bruising", "epistaxis", "ulcer", "trauma", "accident", "laceration"]),
    ("respiratory_depression", ["respiratory depression", "slow breathing", "hypoventilation", "airway depression", "apnea"]),
    ("hypotension", ["hypotension", "low blood pressure", "low bp", "shock", "fainting", "collapse", "orthostatic"]),
    ("hypoglycemia", ["hypoglycemia", "hypoglycaemia", "low blood sugar", "low glucose"]),
    ("qt_arrhythmia", ["qt prolongation", "arrhythmia", "torsades", "palpitations", "tachyarrhythmia", "ventricular"]),
    ("chest_pain", ["chest pain", "angina", "cardiac", "myocardial", "heart attack", "tightness in chest"]),
    ("tachycardia", ["tachycardia", "fast heart rate", "high pulse"]),
    ("bradycardia", ["bradycardia", "slow heart rate", "slow pulse", "heart block"]),
    ("seizure", ["seizure", "seizures", "convulsion", "epilepsy", "status epilepticus"]),
    ("unconscious_sedation", ["unconscious", "unresponsive", "sedation", "drowsy", "coma", "somnolence", "altered mental", "confused"]),
    ("ketoacidosis", ["ketoacidosis", "dka", "euglycaemic", "acidosis"]),
    ("hyperkalemia_renal", ["hyperkalemia", "hyperkalaemia", "high potassium", "kidney injury", "renal injury", "renal failure"]),
    ("liver_injury", ["liver injury", "hepatotoxicity", "jaundice", "elevated transaminases", "cholestatic"]),
    ("gi_upset", ["nausea", "vomiting", "dyspepsia", "diarrhea", "diarrhoea", "abdominal pain"]),
    ("contrast_imaging", ["contrast ct", "contrast imaging", "ct scan", "angiogram", "angiography", "iv contrast"]),
    ("surgical_contact", ["surgery", "intubation", "catheter", "emergency procedure"]),
]


def canonicalize_condition(condition_text: str) -> str:
    lowered = str(condition_text or "").lower().strip()
    if not lowered:
        return "general"
    matched: List[str] = []
    for canon, keywords in CONDITION_ALIASES:
        if any(kw in lowered for kw in keywords):
            matched.append(canon)
    if matched:
        return matched[0]
    return re.sub(r"[^a-z0-9]+", "_", lowered).strip("_") or "general"


def extract_all_matching_conditions(condition_text: str) -> List[str]:
    lowered = str(condition_text or "").lower().strip()
    if not lowered:
        return ["general"]
    matched = [
        canon
        for canon, keywords in CONDITION_ALIASES
        if any(kw in lowered for kw in keywords)
    ]
    return matched or [canonicalize_condition(lowered)]


def _extract_profile_risk_markers(profile: Optional[Dict[str, Any]]) -> Dict[str, List[str]]:
    if not profile:
        return {"allergy_markers": [], "adverse_markers": []}

    al_text = str(profile.get("allergic_reactions", "")).lower()
    adv_text = " ".join(
        [
            str(profile.get("common_adverse_effects", "")),
            str(profile.get("serious_risks", "")),
            str(profile.get("clinical_notes", "")),
        ]
    ).lower()

    marker_rules = {
        "anaphylaxis": ["anaphylaxis"],
        "angioedema": ["angioedema"],
        "urticaria_rash": ["urticaria", "hives", "rash", "hypersensitivity", "contact dermatitis", "serum sickness"],
        "scar_skin": ["sjs", "ten", "dress", "severe cutaneous", "scar"],
        "bronchospasm": ["bronchospasm", "nsaid"],
        "bleeding": ["bleeding", "haemorrhage", "hemorrhage", "bruising", "gi ulcer"],
        "respiratory_depression": ["respiratory depression", "airway", "cns depression"],
        "hypotension": ["hypotension", "vasodilation", "nitrate"],
        "hypoglycemia": ["hypoglycemia", "hypoglycaemia"],
        "qt_arrhythmia": ["qt prolongation", "qt risk", "arrhythmia", "tachyarrhythmia", "torsades"],
        "tachycardia": ["tachycardia", "tachyarrhythmia", "palpitations", "increased bp/heart rate"],
        "bradycardia": ["bradycardia", "slow pulse", "conduction block"],
        "seizure": ["seizure", "seizures"],
        "unconscious_sedation": ["sedation", "drowsiness", "somnolence", "coma", "cns depression", "hypoglycemia"],
        "ketoacidosis": ["ketoacidosis"],
        "hyperkalemia_renal": ["hyperkalemia", "hyperkalaemia", "kidney injury", "renal"],
        "liver_injury": ["liver injury", "hepatotoxicity", "cholestatic", "elevated transaminases"],
        "gi_upset": ["nausea", "vomiting", "dyspepsia", "diarrhoea", "diarrhea"],
    }

    al_markers = [m for m, kws in marker_rules.items() if any(kw in al_text for kw in kws)]
    adv_markers = [m for m, kws in marker_rules.items() if any(kw in adv_text for kw in kws)]
    return {"allergy_markers": al_markers, "adverse_markers": adv_markers}


def make_culprit_feature_text(
    drug_name: str,
    condition_text: str,
    is_recorded_allergy: bool = False,
) -> str:
    """
    Build rich drug-class + CSV-backed allergy/adverse marker + condition interaction tokens
    for the Drug Culprit Attribution ML Classifier.
    """
    lower_drug = str(drug_name or "").lower().strip()
    cond_list = extract_all_matching_conditions(condition_text)
    primary_cond = cond_list[0]

    profile = lookup_drug_profile(lower_drug)
    classes = extract_drug_classes(lower_drug)
    if profile and not classes:
        classes = extract_drug_classes(f"{profile.get('drug_name', '')} {profile.get('drug_class', '')}")

    markers = _extract_profile_risk_markers(profile)
    role_tok = "role_allergy" if is_recorded_allergy else "role_medication"

    tokens: List[str] = [role_tok]
    for c in cond_list:
        tokens.append(f"cond_{c}")
        tokens.append(f"{role_tok}_x_{c}")

    for w in re.findall(r"[a-z0-9]+", lower_drug):
        if len(w) > 2:
            tokens.append(f"drug_{w}")
            tokens.append(f"{primary_cond}_x_drug_{w}")

    for cls in classes:
        tokens.append(f"class_{cls}")
        for c in cond_list:
            tokens.append(f"{c}_x_class_{cls}")

    for am in markers["allergy_markers"]:
        tokens.append(f"csv_alg_{am}")
        for c in cond_list:
            if am == c or (am == "urticaria_rash" and c in {"anaphylaxis", "urticaria_rash", "angioedema"}):
                tokens.append(f"MATCH_ALG_{c}")
            tokens.append(f"{c}_x_csv_alg_{am}")

    for adm in markers["adverse_markers"]:
        tokens.append(f"csv_adv_{adm}")
        for c in cond_list:
            if adm == c:
                tokens.append(f"MATCH_ADV_{c}")
            tokens.append(f"{c}_x_csv_adv_{adm}")

    # Direct emergency relevance token
    if profile:
        rel = re.sub(r"[^a-z0-9]+", "_", str(profile.get("emergency_relevance", "")).lower()).strip("_")
        if rel:
            tokens.append(f"emerg_{rel}")

    return " ".join(tokens)
