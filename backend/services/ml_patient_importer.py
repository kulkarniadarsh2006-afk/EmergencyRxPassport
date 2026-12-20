"""
Importer for user-provided synthetic ML patient case histories (`ml_engine/data/ml_patient_cases_100.csv`).

Only executes automatically when `AUTO_IMPORT_ML_PATIENTS=true` (disabled by default
so fresh local installations start completely empty unless configured).
"""

import csv
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional
from backend.config import BASE_DIR
from backend.database import db
from backend.schemas.patient import (
    AllergyIn,
    EmergencyContactIn,
    MedicationIn,
    PatientCreate,
    SurgeryIn,
)
from backend.services.patient_service import register_patient

ML_CASES_CSV = BASE_DIR / "ml_engine" / "data" / "ml_patient_cases_100.csv"
USER_CASES_JSON = BASE_DIR / "ml_engine" / "data" / "user_registered_cases.json"


def _parse_blood_group(raw: str) -> str:
    txt = str(raw or "").replace("\u2212", "-").replace("−", "-")
    m = re.search(r"\b(AB|A|B|O)\s*([+-])\b", txt, flags=re.IGNORECASE)
    if m:
        return f"{m.group(1).upper()}{m.group(2)}"
    return "Unknown"


def _parse_dob(raw: str) -> Optional[str]:
    txt = str(raw or "").strip()
    m = re.match(r"^(\d{2})-(\d{2})-(\d{4})$", txt)
    if m:
        return f"{m.group(3)}-{m.group(2)}-{m.group(1)}"
    return txt or None


def _clean_fictional_tag(val: str) -> str:
    return re.sub(r"\s*\(fictional\)\s*", "", str(val or ""), flags=re.IGNORECASE).strip()


def _map_severity(raw: str) -> str:
    s = str(raw or "").lower()
    if "serious" in s or "critical" in s or "severe" in s:
        return "Critical"
    if "moderate" in s or "significant" in s:
        return "Moderate"
    if "mild" in s:
        return "Mild"
    return "Unknown"


def import_user_registered_cases(actor: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Restore user-registered patient profiles from user_registered_cases.json idempotently."""
    if not USER_CASES_JSON.exists():
        return {"imported": 0, "skipped": 0}

    if actor is None:
        actor = db.query_one("users", {"username": "admin"}) or {"id": 1, "full_name": "System Administrator"}

    existing_rows = db.query_all("patients")
    existing_keys = {
        (str(r.get("full_name", "")).strip().lower(), str(r.get("date_of_birth") or "").strip())
        for r in existing_rows
    }

    imported = 0
    skipped = 0
    try:
        user_cases = json.loads(USER_CASES_JSON.read_text(encoding="utf-8"))
    except Exception:
        user_cases = []

    for entry in user_cases:
        pinfo = entry.get("patient") or {}
        full_name = str(pinfo.get("full_name") or "").strip()
        if not full_name:
            continue
        dob = (str(pinfo.get("date_of_birth") or "").strip()) or None
        key = (full_name.lower(), dob or "")
        if key in existing_keys:
            skipped += 1
            continue
        mh = entry.get("medical_history") or {}
        allergies = [
            AllergyIn(
                allergen=str(a.get("allergen") or "").strip(),
                reaction=str(a.get("reaction") or "").strip(),
                severity=str(a.get("severity") or "Unknown").strip(),
                source=str(a.get("source") or pinfo.get("data_source") or "Patient Self-Report").strip(),
                verification_status=str(a.get("verification_status") or "Patient-Reported").strip(),
            )
            for a in (entry.get("allergies") or [])
            if str(a.get("allergen") or "").strip()
        ]
        meds = [
            MedicationIn(
                medication_name=str(m.get("medication_name") or "").strip(),
                dosage=str(m.get("dosage") or "").strip(),
                frequency=str(m.get("frequency") or "").strip(),
                status=str(m.get("status") or "Current").strip(),
                source=str(m.get("source") or pinfo.get("data_source") or "Patient Self-Report").strip(),
                verification_status=str(m.get("verification_status") or "Patient-Reported").strip(),
            )
            for m in (entry.get("medications") or [])
            if str(m.get("medication_name") or "").strip()
        ]
        surgeries = [
            SurgeryIn(
                procedure_name=str(s.get("procedure_name") or "").strip(),
                surgery_date=str(s.get("surgery_date") or "").strip(),
                notes=str(s.get("notes") or "").strip(),
                source=str(s.get("source") or pinfo.get("data_source") or "Patient Self-Report").strip(),
                verification_status=str(s.get("verification_status") or "Patient-Reported").strip(),
            )
            for s in (entry.get("surgeries") or [])
            if str(s.get("procedure_name") or "").strip()
        ]
        contacts = [
            EmergencyContactIn(
                contact_name=str(c.get("contact_name") or "").strip(),
                relationship=str(c.get("relationship") or "").strip(),
                phone=str(c.get("phone") or "").strip(),
                is_primary=bool(c.get("is_primary", True)),
                source=str(c.get("source") or pinfo.get("data_source") or "Patient Self-Report").strip(),
                verification_status=str(c.get("verification_status") or "Patient-Reported").strip(),
            )
            for c in (entry.get("emergency_contacts") or [])
            if str(c.get("contact_name") or "").strip() and str(c.get("phone") or "").strip()
        ]
        payload = PatientCreate(
            full_name=full_name,
            date_of_birth=dob,
            age=pinfo.get("age"),
            gender=str(pinfo.get("gender") or "Unspecified").strip(),
            phone=str(pinfo.get("phone") or "").strip(),
            address=str(pinfo.get("address") or "").strip(),
            blood_group=str(pinfo.get("blood_group") or "Unknown").strip(),
            blood_group_verified=bool(pinfo.get("blood_group_verified", False)),
            record_status=str(pinfo.get("record_status") or "Patient-Reported").strip(),
            data_source=str(pinfo.get("data_source") or "Patient Self-Report").strip(),
            consent_given=bool(pinfo.get("consent_given", True)),
            enroll_biometric_simulation=bool(entry.get("biometric_enrolled", True)),
            finger_label=str(entry.get("finger_label") or "Right Index (Simulated)").strip(),
            existing_conditions=str(mh.get("existing_conditions") or "").strip(),
            chronic_diseases=str(mh.get("chronic_diseases") or "").strip(),
            relevant_history=str(mh.get("relevant_history") or "").strip(),
            additional_notes=str(mh.get("additional_notes") or "").strip(),
            medical_history_verification=str(mh.get("verification_status") or "Patient-Reported").strip(),
            allergies=allergies,
            medications=meds,
            surgeries=surgeries,
            emergency_contacts=contacts,
        )
        register_patient(payload, actor)
        existing_keys.add(key)
        imported += 1

    return {"imported": imported, "skipped": skipped}


def import_ml_patient_cases(actor: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Register all 100 user-provided ML patient case records idempotently."""
    if not ML_CASES_CSV.exists():
        return {"imported": 0, "skipped": 0, "error": "ML dataset file not found."}

    if actor is None:
        actor = db.query_one("users", {"username": "admin"}) or {"id": 1, "full_name": "System Administrator"}

    existing_rows = db.query_all("patients")
    existing_keys = {
        (str(r.get("full_name", "")).strip().lower(), str(r.get("date_of_birth") or "").strip())
        for r in existing_rows
    }

    imported = 0
    skipped = 0

    with ML_CASES_CSV.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            full_name = _clean_fictional_tag(row.get("name", ""))
            if not full_name:
                continue
            dob = _parse_dob(row.get("dob", ""))
            key = (full_name.lower(), dob or "")
            if key in existing_keys:
                skipped += 1
                continue

            age_val = None
            try:
                age_val = int(str(row.get("age", "")).strip())
            except ValueError:
                age_val = None

            source_label = str(row.get("source") or "Patient Self-Report").strip()
            med_names = [m.strip() for m in str(row.get("medicine") or "").split(";") if m.strip() and "not reported" not in m.lower()]
            doses = [d.strip() for d in str(row.get("dose") or "").split(";")]
            freqs = [fr.strip() for fr in str(row.get("frequency") or "").split(";")]
            meds: List[MedicationIn] = []
            for idx, mname in enumerate(med_names):
                meds.append(
                    MedicationIn(
                        medication_name=mname,
                        dosage=doses[idx] if idx < len(doses) else "",
                        frequency=freqs[idx] if idx < len(freqs) else "",
                        status="Current",
                        source=source_label,
                        verification_status="Patient-Reported",
                    )
                )

            allergy_raw = str(row.get("allergy") or "").strip()
            allergies: List[AllergyIn] = []
            if allergy_raw and not allergy_raw.lower().startswith("none") and allergy_raw != "—":
                allergies.append(
                    AllergyIn(
                        allergen=allergy_raw,
                        reaction=str(row.get("reaction") or "").strip(),
                        severity=_map_severity(row.get("severity", "")),
                        source=source_label,
                        verification_status="Patient-Reported",
                    )
                )

            surgery_raw = str(row.get("surgery") or "").strip()
            surgeries: List[SurgeryIn] = []
            if surgery_raw and "no previous surgery" not in surgery_raw.lower() and surgery_raw != "—":
                surgeries.append(
                    SurgeryIn(
                        procedure_name=surgery_raw,
                        surgery_date=str(row.get("surgery_date") or "").strip(),
                        notes="",
                        source=source_label,
                        verification_status="Patient-Reported",
                    )
                )

            contacts: List[EmergencyContactIn] = []
            c_name = _clean_fictional_tag(row.get("contact", ""))
            c_phone = _clean_fictional_tag(row.get("contact_phone", ""))
            if c_name and c_phone:
                contacts.append(
                    EmergencyContactIn(
                        contact_name=c_name,
                        relationship=str(row.get("relation") or "").strip(),
                        phone=c_phone,
                        is_primary=True,
                        source=source_label,
                        verification_status="Patient-Reported",
                    )
                )

            cond_txt = str(row.get("condition") or "").strip()
            vitals_note = (
                f"Case Ref: {row.get('patient_id', '')} | "
                f"Baseline Vitals: BP {row.get('bp', '')}, Pulse {row.get('pulse', '')}, "
                f"RR {row.get('rr', '')}, SpO2 {row.get('spo', '')}%"
            )

            payload = PatientCreate(
                full_name=full_name,
                date_of_birth=dob,
                age=age_val,
                gender=str(row.get("sex") or "Unspecified").strip(),
                phone=_clean_fictional_tag(row.get("phone", "")),
                address=_clean_fictional_tag(row.get("address", "")),
                blood_group=_parse_blood_group(row.get("blood", "")),
                blood_group_verified=False,
                record_status="Patient-Reported",
                data_source=source_label,
                consent_given=True,
                enroll_biometric_simulation=True,
                finger_label="Right Index (Simulated)",
                existing_conditions=cond_txt,
                chronic_diseases=cond_txt,
                relevant_history=str(row.get("history") or "").strip(),
                additional_notes=vitals_note,
                medical_history_verification="Patient-Reported",
                allergies=allergies,
                medications=meds,
                surgeries=surgeries,
                emergency_contacts=contacts,
            )
            register_patient(payload, actor)
            existing_keys.add(key)
            imported += 1

    return {"imported": imported, "skipped": skipped, "total_in_csv": imported + skipped}
