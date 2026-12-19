"""
Comprehensive Emergency Pharmacology & Unified Drug Reference Knowledge Base
for EmergencyRx Passport.

Backed by the merged reference catalog (`ml_engine/data/unified_drug_reference.json`)
built from:
  - 100 Common Drugs — Uses and Side Effects.csv
  - emergency_and_general_drug_reference.csv

Covers 164+ generic drugs plus brand/spelling variants, pharmacological risk classes,
allergy/adverse-effect profiles, and high-priority trauma/emergency drug interactions.
"""

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

DATA_FILE = Path(__file__).resolve().parent / "data" / "unified_drug_reference.json"

# Synonym / alias normalization -> canonical key in unified_drug_reference.json
DRUG_ALIASES: Dict[str, str] = {
    "acetaminophen": "paracetamol",
    "tylenol": "paracetamol",
    "dolo": "paracetamol",
    "crocin": "paracetamol",
    "albuterol": "salbutamol",
    "epinephrine": "adrenaline",
    "norepinephrine": "noradrenaline",
    "lignocaine": "lidocaine",
    "glyceryl trinitrate": "nitroglycerin",
    "gtn": "nitroglycerin",
    "valproic acid": "sodium valproate",
    "valproate": "sodium valproate",
    "methylergonovine": "methylergometrine",
    "vitamin b12": "cyanocobalamin",
    "vitamin d3": "cholecalciferol",
    "asa": "aspirin",
    "ecosprin": "aspirin",
    "disprin": "aspirin",
    "acetylsalicylic": "aspirin",
    "advil": "ibuprofen",
    "motrin": "ibuprofen",
    "brufen": "ibuprofen",
    "aleve": "naproxen",
    "voveran": "diclofenac",
    "toradol": "ketorolac",
    "coumadin": "warfarin",
    "eliquis": "apixaban",
    "xarelto": "rivaroxaban",
    "plavix": "clopidogrel",
    "augmentin": "amoxicillin + clavulanate",
    "bactrim": "sulfamethoxazole + trimethoprim",
    "septran": "sulfamethoxazole + trimethoprim",
    "sulfamethoxazole": "sulfamethoxazole + trimethoprim",
    "trimethoprim": "sulfamethoxazole + trimethoprim",
    "penicillin": "penicillin v",
    "keppra": "levetiracetam",
    "viagra": "sildenafil",
    "txa": "tranexamic acid",
    "asv": "anti-snake venom",
    "antivenom": "anti-snake venom",
    "insulin": "regular insulin",
    "glargine": "insulin glargine",
    "lispro": "insulin lispro",
    "aspart": "insulin aspart",
    "piperacillin": "piperacillin + tazobactam",
    "tazobactam": "piperacillin + tazobactam",
    "clavulanate": "amoxicillin + clavulanate",
}

# Map normalized drug keyword -> list of standardized pharmacological risk classes
DRUG_CLASS_MAP: Dict[str, List[str]] = {
    # --- NSAIDs & Salicylates ---
    "aspirin": ["nsaid", "antiplatelet", "salicylate", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk"],
    "acetylsalicylic": ["nsaid", "antiplatelet", "salicylate", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk"],
    "asa": ["nsaid", "antiplatelet", "salicylate", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk"],
    "ecosprin": ["nsaid", "antiplatelet", "salicylate", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk"],
    "disprin": ["nsaid", "antiplatelet", "salicylate", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk"],
    "ibuprofen": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "advil": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "motrin": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "brufen": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "naproxen": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "aleve": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "diclofenac": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "voveran": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "ketorolac": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "toradol": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "indomethacin": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "piroxicam": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "meloxicam": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "aceclofenac": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "nimesulide": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "liver_injury_risk"],
    "mefenamic": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk"],
    "ketoprofen": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk", "gi_ulcer_risk", "renal_risk"],
    "celecoxib": ["nsaid", "cox2_inhibitor", "gi_ulcer_risk", "renal_risk"],
    "etoricoxib": ["nsaid", "cox2_inhibitor", "gi_ulcer_risk", "renal_risk"],
    "nsaid": ["nsaid", "bleeding_risk", "nerds_bronchospasm_risk"],

    # --- Anticoagulants & Antiplatelets ---
    "warfarin": ["anticoagulant", "bleeding_risk"],
    "coumadin": ["anticoagulant", "bleeding_risk"],
    "apixaban": ["anticoagulant", "bleeding_risk"],
    "eliquis": ["anticoagulant", "bleeding_risk"],
    "rivaroxaban": ["anticoagulant", "bleeding_risk"],
    "xarelto": ["anticoagulant", "bleeding_risk"],
    "dabigatran": ["anticoagulant", "bleeding_risk"],
    "pradaxa": ["anticoagulant", "bleeding_risk"],
    "edoxaban": ["anticoagulant", "bleeding_risk"],
    "heparin": ["anticoagulant", "bleeding_risk"],
    "enoxaparin": ["anticoagulant", "bleeding_risk"],
    "lovenox": ["anticoagulant", "bleeding_risk"],
    "dalteparin": ["anticoagulant", "bleeding_risk"],
    "fondaparinux": ["anticoagulant", "bleeding_risk"],
    "alteplase": ["thrombolytic", "bleeding_risk"],
    "clopidogrel": ["antiplatelet", "bleeding_risk"],
    "plavix": ["antiplatelet", "bleeding_risk"],
    "ticagrelor": ["antiplatelet", "bleeding_risk"],
    "brilinta": ["antiplatelet", "bleeding_risk"],
    "prasugrel": ["antiplatelet", "bleeding_risk"],
    "dipyridamole": ["antiplatelet", "bleeding_risk"],

    # --- Trauma & Bleeding Control / Resuscitation / Local Anesthetics ---
    "tranexamic": ["antifibrinolytic", "seizure_high_dose_risk", "thromboembolic_caution"],
    "txa": ["antifibrinolytic", "seizure_high_dose_risk", "thromboembolic_caution"],
    "ketamine": ["dissociative_anesthetic", "hypertension_tachycardia_risk", "airway_caution"],
    "lidocaine": ["local_anesthetic", "antiarrhythmic", "seizure_cns_toxicity_risk"],
    "lignocaine": ["local_anesthetic", "antiarrhythmic", "seizure_cns_toxicity_risk"],
    "tetanus": ["vaccine_immunoglobulin", "anaphylaxis_rare_allergen"],
    "silver sulfadiazine": ["topical_antimicrobial", "sulfonamide"],

    # --- Opioids & Benzodiazepines (CNS & Respiratory Depression) ---
    "morphine": ["opioid", "respiratory_cns_depressant", "hypotension_risk"],
    "fentanyl": ["opioid", "respiratory_cns_depressant", "hypotension_risk"],
    "tramadol": ["opioid", "respiratory_cns_depressant", "seizure_risk", "serotonergic"],
    "codeine": ["opioid", "respiratory_cns_depressant"],
    "naloxone": ["opioid_antagonist", "withdrawal_precipitant"],
    "midazolam": ["benzodiazepine", "respiratory_cns_depressant", "hypotension_risk"],
    "diazepam": ["benzodiazepine", "respiratory_cns_depressant", "hypotension_risk"],
    "lorazepam": ["benzodiazepine", "respiratory_cns_depressant", "hypotension_risk"],
    "alprazolam": ["benzodiazepine", "respiratory_cns_depressant"],
    "clonazepam": ["benzodiazepine", "respiratory_cns_depressant"],
    "zolpidem": ["sedative_hypnotic", "respiratory_cns_depressant"],

    # --- Cardiac Emergency Drugs ---
    "nitroglycerin": ["nitrate_vasodilator", "hypotension_risk", "pde5_interaction_risk"],
    "glyceryl trinitrate": ["nitrate_vasodilator", "hypotension_risk", "pde5_interaction_risk"],
    "amiodarone": ["antiarrhythmic", "qt_prolonging", "hypotension_risk", "liver_injury_risk"],
    "adenosine": ["antiarrhythmic", "bronchospasm_caution"],
    "atropine": ["anticholinergic", "systemic_anticholinergic", "tachycardia_risk"],
    "glycopyrrolate": ["anticholinergic", "systemic_anticholinergic", "tachycardia_risk"],
    "scopolamine": ["anticholinergic", "systemic_anticholinergic"],
    "hyoscine": ["anticholinergic", "systemic_anticholinergic"],
    "noradrenaline": ["vasopressor", "sympathomimetic", "hypertension_arrhythmia_risk"],
    "norepinephrine": ["vasopressor", "sympathomimetic", "hypertension_arrhythmia_risk"],
    "adrenaline": ["sympathomimetic", "vasopressor", "hypertension_arrhythmia_risk"],
    "epinephrine": ["sympathomimetic", "vasopressor", "hypertension_arrhythmia_risk"],
    "dobutamine": ["inotrope", "sympathomimetic", "hypertension_arrhythmia_risk"],
    "furosemide": ["loop_diuretic", "sulfonamide", "electrolyte_depletion_risk", "renal_risk"],
    "spironolactone": ["potassium_sparing_diuretic", "hyperkalemia_risk", "renal_risk"],
    "hydrochlorothiazide": ["thiazide_diuretic", "electrolyte_depletion_risk"],

    # --- PDE5 Inhibitors ---
    "sildenafil": ["pde5_inhibitor", "nitrate_interaction_risk", "hypotension_risk"],
    "viagra": ["pde5_inhibitor", "nitrate_interaction_risk", "hypotension_risk"],
    "tadalafil": ["pde5_inhibitor", "nitrate_interaction_risk", "hypotension_risk"],
    "cialis": ["pde5_inhibitor", "nitrate_interaction_risk", "hypotension_risk"],
    "vardenafil": ["pde5_inhibitor", "nitrate_interaction_risk", "hypotension_risk"],

    # --- Beta-Blockers ---
    "propranolol": ["beta_blocker", "bronchospasm_caution", "bradycardia_hypotension_risk"],
    "metoprolol": ["beta_blocker", "bronchospasm_caution", "bradycardia_hypotension_risk"],
    "atenolol": ["beta_blocker", "bronchospasm_caution", "bradycardia_hypotension_risk"],
    "carvedilol": ["beta_blocker", "bronchospasm_caution", "bradycardia_hypotension_risk"],
    "bisoprolol": ["beta_blocker", "bronchospasm_caution", "bradycardia_hypotension_risk"],
    "labetalol": ["beta_blocker", "bronchospasm_caution", "bradycardia_hypotension_risk"],
    "esmolol": ["beta_blocker", "bronchospasm_caution", "bradycardia_hypotension_risk"],
    "nebivolol": ["beta_blocker", "bronchospasm_caution", "bradycardia_hypotension_risk"],

    # --- ACE Inhibitors, ARBs & CCBs ---
    "ramipril": ["ace_inhibitor", "angioedema_risk", "hyperkalemia_risk", "renal_risk"],
    "enalapril": ["ace_inhibitor", "angioedema_risk", "hyperkalemia_risk", "renal_risk"],
    "lisinopril": ["ace_inhibitor", "angioedema_risk", "hyperkalemia_risk", "renal_risk"],
    "losartan": ["arb", "hyperkalemia_risk", "renal_risk"],
    "telmisartan": ["arb", "hyperkalemia_risk", "renal_risk"],
    "valsartan": ["arb", "hyperkalemia_risk", "renal_risk"],
    "olmesartan": ["arb", "hyperkalemia_risk", "renal_risk"],
    "amlodipine": ["calcium_channel_blocker", "hypotension_risk", "maintenance_safe"],

    # --- Respiratory & Allergy Drugs ---
    "salbutamol": ["bronchodilator", "respiratory_reliever", "tachycardia_risk"],
    "albuterol": ["bronchodilator", "respiratory_reliever", "tachycardia_risk"],
    "ipratropium": ["anticholinergic", "inhaled_bronchodilator"],
    "tiotropium": ["anticholinergic", "inhaled_bronchodilator"],
    "aminophylline": ["methylxanthine", "arrhythmia_seizure_narrow_index"],
    "budesonide": ["corticosteroid", "respiratory_controller"],
    "fluticasone": ["corticosteroid", "respiratory_controller"],
    "montelukast": ["leukotriene_inhibitor", "respiratory_controller"],
    "hydrocortisone": ["corticosteroid", "hyperglycemia_risk"],
    "dexamethasone": ["corticosteroid", "hyperglycemia_risk"],
    "prednisolone": ["corticosteroid", "hyperglycemia_risk"],
    "prednisone": ["corticosteroid", "hyperglycemia_risk"],
    "betamethasone": ["corticosteroid", "hyperglycemia_risk"],
    "chlorpheniramine": ["antihistamine", "sedation_anticholinergic_risk"],
    "pheniramine": ["antihistamine", "sedation_hypotension_risk"],
    "diphenhydramine": ["antihistamine", "sedation_anticholinergic_risk"],
    "hydroxyzine": ["antihistamine", "sedation_anticholinergic_risk", "qt_prolonging"],
    "cetirizine": ["antihistamine", "maintenance_safe"],
    "levocetirizine": ["antihistamine", "maintenance_safe"],
    "loratadine": ["antihistamine", "maintenance_safe"],
    "fexofenadine": ["antihistamine", "maintenance_safe"],
    "dextromethorphan": ["antitussive", "serotonergic"],
    "ambroxol": ["mucolytic", "maintenance_safe"],
    "phenylephrine": ["decongestant", "hypertension_arrhythmia_risk"],
    "medical oxygen": ["medical_gas", "maintenance_safe"],

    # --- Antibiotics & Antimicrobials ---
    "penicillin": ["antibiotic", "beta_lactam"],
    "amoxicillin": ["antibiotic", "beta_lactam"],
    "augmentin": ["antibiotic", "beta_lactam"],
    "ampicillin": ["antibiotic", "beta_lactam"],
    "piperacillin": ["antibiotic", "beta_lactam"],
    "cephalexin": ["antibiotic", "cephalosporin"],
    "cefazolin": ["antibiotic", "cephalosporin"],
    "ceftriaxone": ["antibiotic", "cephalosporin"],
    "cefixime": ["antibiotic", "cephalosporin"],
    "cefuroxime": ["antibiotic", "cephalosporin"],
    "meropenem": ["antibiotic", "carbapenem", "seizure_risk"],
    "sulfa": ["antibiotic", "sulfonamide", "scar_allergy_risk"],
    "sulfamethoxazole": ["antibiotic", "sulfonamide", "scar_allergy_risk", "hyperkalemia_risk"],
    "trimethoprim": ["antibiotic", "sulfonamide", "hyperkalemia_risk"],
    "bactrim": ["antibiotic", "sulfonamide", "scar_allergy_risk"],
    "septran": ["antibiotic", "sulfonamide", "scar_allergy_risk"],
    "ciprofloxacin": ["antibiotic", "fluoroquinolone", "qt_prolonging"],
    "levofloxacin": ["antibiotic", "fluoroquinolone", "qt_prolonging"],
    "moxifloxacin": ["antibiotic", "fluoroquinolone", "qt_prolonging"],
    "vancomycin": ["antibiotic", "glycopeptide"],
    "azithromycin": ["antibiotic", "macrolide", "qt_prolonging"],
    "erythromycin": ["antibiotic", "macrolide", "qt_prolonging"],
    "clarithromycin": ["antibiotic", "macrolide", "qt_prolonging"],
    "clindamycin": ["antibiotic", "lincosamide"],
    "metronidazole": ["antibiotic", "nitroimidazole"],
    "doxycycline": ["antibiotic", "tetracycline"],
    "nitrofurantoin": ["antibiotic", "urinary_antiseptic"],
    "linezolid": ["antibiotic", "oxazolidinone", "serotonergic"],
    "fluconazole": ["antifungal", "qt_prolonging", "liver_injury_risk"],
    "clotrimazole": ["antifungal", "maintenance_safe"],
    "miconazole": ["antifungal", "maintenance_safe"],
    "terbinafine": ["antifungal", "liver_injury_risk"],
    "acyclovir": ["antiviral", "renal_risk"],
    "valacyclovir": ["antiviral", "renal_risk"],
    "albendazole": ["antiparasitic", "liver_injury_risk"],
    "ivermectin": ["antiparasitic", "maintenance_safe"],

    # --- Non-NSAID Analgesics ---
    "paracetamol": ["non_nsaid_analgesic", "liver_injury_risk"],
    "acetaminophen": ["non_nsaid_analgesic", "liver_injury_risk"],
    "tylenol": ["non_nsaid_analgesic", "liver_injury_risk"],
    "dolo": ["non_nsaid_analgesic", "liver_injury_risk"],
    "crocin": ["non_nsaid_analgesic", "liver_injury_risk"],

    # --- Diabetes & Metabolic ---
    "insulin": ["hypoglycemic", "metabolic_unconscious_caution", "hypoglycemia_risk"],
    "glimepiride": ["hypoglycemic", "sulfonylurea", "sulfonamide", "metabolic_unconscious_caution", "hypoglycemia_risk"],
    "glipizide": ["hypoglycemic", "sulfonylurea", "sulfonamide", "metabolic_unconscious_caution", "hypoglycemia_risk"],
    "gliclazide": ["hypoglycemic", "sulfonylurea", "metabolic_unconscious_caution", "hypoglycemia_risk"],
    "metformin": ["hypoglycemic", "biguanide", "metabolic_unconscious_caution", "lactic_acidosis_renal_risk"],
    "sitagliptin": ["hypoglycemic", "angioedema_risk"],
    "empagliflozin": ["hypoglycemic", "sglt2_inhibitor", "ketoacidosis_risk"],
    "dapagliflozin": ["hypoglycemic", "sglt2_inhibitor", "ketoacidosis_risk"],
    "semaglutide": ["hypoglycemic", "glp1_agonist"],
    "levothyroxine": ["thyroid_hormone", "maintenance_safe"],
    "carbimazole": ["antithyroid", "liver_injury_risk"],

    # --- Antiepileptics, CNS & Psychiatric ---
    "levetiracetam": ["antiepileptic", "neuro_history_marker"],
    "keppra": ["antiepileptic", "neuro_history_marker"],
    "phenytoin": ["antiepileptic", "neuro_history_marker", "scar_allergy_risk", "arrhythmia_hypotension_iv_risk"],
    "sodium valproate": ["antiepileptic", "neuro_history_marker", "liver_injury_risk"],
    "valproate": ["antiepileptic", "neuro_history_marker", "liver_injury_risk"],
    "phenobarbital": ["antiepileptic", "barbiturate", "respiratory_cns_depressant", "scar_allergy_risk"],
    "carbamazepine": ["antiepileptic", "neuro_history_marker", "scar_allergy_risk"],
    "lamotrigine": ["antiepileptic", "neuro_history_marker", "scar_allergy_risk"],
    "gabapentin": ["antiepileptic", "neuro_history_marker", "respiratory_cns_depressant"],
    "pregabalin": ["antiepileptic", "neuro_history_marker", "respiratory_cns_depressant", "angioedema_risk"],
    "sertraline": ["ssri", "serotonergic", "maintenance_safe"],
    "escitalopram": ["ssri", "serotonergic", "qt_prolonging"],
    "fluoxetine": ["ssri", "serotonergic", "maintenance_safe"],
    "duloxetine": ["snri", "serotonergic", "maintenance_safe"],
    "amitriptyline": ["tca", "anticholinergic", "respiratory_cns_depressant", "hypotension_risk", "qt_prolonging"],
    "quetiapine": ["antipsychotic", "respiratory_cns_depressant", "hypotension_risk", "qt_prolonging"],
    "risperidone": ["antipsychotic", "qt_prolonging"],

    # --- Poisoning, Overdose & Obstetric Emergencies ---
    "pralidoxime": ["cholinesterase_reactivator", "hypertension_arrhythmia_risk"],
    "activated charcoal": ["gi_adsorbent", "aspiration_risk"],
    "calcium gluconate": ["electrolyte_stabiliser"],
    "sodium bicarbonate": ["alkalinising_agent"],
    "hydroxocobalamin": ["cyanide_antidote", "hypertension_arrhythmia_risk"],
    "anti-snake venom": ["antivenom", "anaphylaxis_high_allergen"],
    "asv": ["antivenom", "anaphylaxis_high_allergen"],
    "magnesium sulfate": ["electrolyte_anticonvulsant", "respiratory_cns_depressant"],
    "oxytocin": ["uterotonic", "hypotension_risk"],
    "misoprostol": ["uterotonic"],
    "methylergometrine": ["uterotonic", "hypertension_vasospasm_risk"],

    # --- GI, Gout, Lipids, Supplements & Contrast ---
    "allopurinol": ["xanthine_oxidase_inhibitor", "scar_allergy_risk"],
    "colchicine": ["antigout", "narrow_therapeutic_toxicity"],
    "atorvastatin": ["statin", "maintenance_safe"],
    "rosuvastatin": ["statin", "maintenance_safe"],
    "simvastatin": ["statin", "maintenance_safe"],
    "ezetimibe": ["lipid_lowering", "maintenance_safe"],
    "pantoprazole": ["ppi", "maintenance_safe"],
    "omeprazole": ["ppi", "maintenance_safe"],
    "esomeprazole": ["ppi", "maintenance_safe"],
    "rabeprazole": ["ppi", "maintenance_safe"],
    "famotidine": ["h2_blocker", "maintenance_safe"],
    "sucralfate": ["mucosal_protectant", "maintenance_safe"],
    "ondansetron": ["antiemetic", "qt_prolonging", "serotonergic"],
    "domperidone": ["antiemetic", "qt_prolonging"],
    "metoclopramide": ["antiemetic", "extrapyramidal_risk"],
    "lactulose": ["laxative", "maintenance_safe"],
    "bisacodyl": ["laxative", "maintenance_safe"],
    "loperamide": ["antidiarrheal", "qt_prolonging"],
    "tamsulosin": ["alpha_blocker", "hypotension_risk", "maintenance_safe"],
    "ferrous": ["supplement", "maintenance_safe"],
    "folic": ["supplement", "maintenance_safe"],
    "cyanocobalamin": ["supplement", "maintenance_safe"],
    "cholecalciferol": ["supplement", "maintenance_safe"],
    "calcium": ["supplement", "maintenance_safe"],
    "vitamin": ["supplement", "maintenance_safe"],
    "iron": ["supplement", "maintenance_safe"],
    "iodine": ["contrast_allergen"],
    "contrast": ["contrast_allergen"],
    "gadolinium": ["contrast_allergen"],
    "shellfish": ["contrast_allergen"],
    "latex": ["contact_allergen"],
    "peanut": ["food_allergen"],
    "bee venom": ["venom_allergen"],
    "propofol": ["anesthetic_induction", "respiratory_cns_depressant", "hypotension_risk"],
    "rocuronium": ["neuromuscular_blocker", "anaphylaxis_high_allergen"],
}


@lru_cache(maxsize=1)
def load_unified_drug_catalog() -> Dict[str, Any]:
    """Load unified reference catalog JSON (cached)."""
    if not DATA_FILE.exists():
        return {"drugs": [], "reaction_phenotypes": [], "drug_interactions": []}
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _drug_lookup_index() -> Dict[str, Dict[str, Any]]:
    catalog = load_unified_drug_catalog()
    idx: Dict[str, Dict[str, Any]] = {}
    for entry in catalog.get("drugs", []):
        key = str(entry.get("key", "")).lower().strip()
        if key:
            idx[key] = entry
        name = str(entry.get("drug_name", "")).lower().strip()
        if name:
            idx[name] = entry
    return idx


def lookup_drug_profile(drug_text: str) -> Optional[Dict[str, Any]]:
    """Find best matching CSV-backed reference profile for a free-text drug/allergen string."""
    lowered = re.sub(r"\s+", " ", str(drug_text or "").lower()).strip()
    if not lowered:
        return None
    idx = _drug_lookup_index()

    # 1. Exact key or alias
    if lowered in idx:
        return idx[lowered]
    if lowered in DRUG_ALIASES and DRUG_ALIASES[lowered] in idx:
        return idx[DRUG_ALIASES[lowered]]

    # 2. Substring match on aliases then canonical keys (longest match first)
    for alias in sorted(DRUG_ALIASES.keys(), key=len, reverse=True):
        if re.search(rf"\b{re.escape(alias)}\b", lowered):
            target = DRUG_ALIASES[alias]
            if target in idx:
                return idx[target]

    for key in sorted(idx.keys(), key=len, reverse=True):
        if re.search(rf"\b{re.escape(key)}\b", lowered):
            return idx[key]

    return None


def extract_drug_classes(text: str) -> List[str]:
    """Return sorted unique pharmacological classes matched inside a drug/allergy text."""
    lowered = str(text or "").lower()
    found: Set[str] = set()
    for keyword, classes in DRUG_CLASS_MAP.items():
        if re.search(rf"\b{re.escape(keyword)}\b", lowered) or (len(keyword) > 4 and keyword in lowered):
            for c in classes:
                found.add(c)
    return sorted(found)


def detect_drug_interactions(drug_names: List[str]) -> List[Dict[str, str]]:
    """
    Detect high-priority drug-drug interactions from emergency_and_general_drug_reference.csv
    across a list of recorded/queried drug names.
    """
    cleaned = [d.strip() for d in drug_names if d and d.strip()]
    if len(cleaned) < 2:
        return []

    drug_classes = [(d, set(extract_drug_classes(d))) for d in cleaned]
    alerts: List[Dict[str, str]] = []
    seen: Set[str] = set()

    def _find(cls_set: Set[str]) -> List[str]:
        return [name for name, classes in drug_classes if classes & cls_set]

    pair_rules = [
        (
            "OPD_BENZO",
            {"opioid"},
            {"benzodiazepine"},
            "High",
            "Additive Sedation & Respiratory Depression",
            "Concurrent opioid and benzodiazepine increases risk of airway loss and respiratory arrest.",
        ),
        (
            "WARFARIN_NSAID",
            {"anticoagulant"},
            {"nsaid"},
            "High",
            "Major Hemorrhage Risk (Anticoagulant + NSAID)",
            "Combined anticoagulant and NSAID markedly elevates GI and trauma bleeding risk.",
        ),
        (
            "NITRATE_PDE5",
            {"nitrate_vasodilator"},
            {"pde5_inhibitor"},
            "High",
            "Severe / Life-Threatening Hypotension (Nitrate + PDE-5 Inhibitor)",
            "Co-administration of nitrates and PDE-5 inhibitors can cause profound refractory hypotension.",
        ),
        (
            "ACE_ARB_KSPARING",
            {"ace_inhibitor", "arb"},
            {"potassium_sparing_diuretic", "sulfonamide"},
            "Moderate-High",
            "Hyperkalemia & Renal Function Risk",
            "ACE inhibitor/ARB with potassium-sparing diuretic or TMP-SMX elevates serum potassium.",
        ),
        (
            "LINEZOLID_SEROTONERGIC",
            {"oxazolidinone"},
            {"serotonergic"},
            "High",
            "Serotonin Syndrome Risk (Linezolid + Serotonergic Agent)",
            "Linezolid combined with SSRI/SNRI/tramadol can precipitate serotonin toxicity.",
        ),
    ]

    for rule_id, set_a, set_b, prio, title, note in pair_rules:
        matches_a = _find(set_a)
        matches_b = [m for m in _find(set_b) if m not in matches_a]
        if matches_a and matches_b and rule_id not in seen:
            seen.add(rule_id)
            alerts.append(
                {
                    "interaction_id": rule_id,
                    "priority": prio,
                    "drugs": f"{', '.join(matches_a)} + {', '.join(matches_b)}",
                    "title": title,
                    "safety_note": note,
                }
            )

    # Check >= 2 distinct QT-prolonging drugs
    qt_meds = list(dict.fromkeys(_find({"qt_prolonging"})))
    if len(qt_meds) >= 2:
        alerts.append(
            {
                "interaction_id": "QT_ADDITIVE",
                "priority": "High",
                "drugs": " + ".join(qt_meds),
                "title": "Additive QT Prolongation / Arrhythmia Risk",
                "safety_note": "Multiple QT-prolonging agents recorded; monitor ECG and electrolytes.",
            }
        )

    return alerts
