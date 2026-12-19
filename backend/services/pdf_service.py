"""PDF generation service for EmergencyRx Passport emergency handover reports."""

from typing import Any, Dict, List
from fpdf import FPDF
from fpdf.enums import XPos, YPos


def _safe_text(val: Any) -> str:
    """Normalize text for built-in core PDF fonts (Latin-1 safe)."""
    if val is None:
        return ""
    text = str(val).replace("\u2014", "-").replace("\u2013", "-").replace("\u2022", "*")
    return text.encode("latin-1", "replace").decode("latin-1")


class EmergencyPassportPDF(FPDF):
    """Custom branded EmergencyRx Passport PDF layout."""

    def header(self) -> None:
        self.set_fill_color(15, 39, 68)  # Navy
        self.rect(0, 0, 210, 22, "F")
        self.set_text_color(255, 255, 255)
        self.set_font("Helvetica", "B", 14)
        self.set_xy(12, 6)
        self.cell(
            0,
            6,
            "EmergencyRx Passport - Emergency Medical Report",
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        self.set_font("Helvetica", "", 8.5)
        self.set_text_color(175, 232, 245)
        self.set_xy(12, 13)
        self.cell(
            0,
            5,
            "Biometric Emergency Medical Identification Platform | Informational Record Summary (Non-Diagnostic)",
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        self.set_x(self.l_margin)
        self.ln(8)

    def footer(self) -> None:
        self.set_y(-14)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            0,
            8,
            _safe_text(
                f"EmergencyRx Passport Prototype | Page {self.page_no()} | Not a clinical diagnosis tool"
            ),
            align="C",
        )


def _section_title(pdf: EmergencyPassportPDF, title: str) -> None:
    pdf.set_x(pdf.l_margin)
    pdf.ln(3)
    pdf.set_fill_color(240, 246, 252)
    pdf.set_text_color(15, 39, 68)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(
        0,
        8,
        f"  {_safe_text(title)}",
        fill=True,
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.ln(1.5)


def _kv_line(pdf: EmergencyPassportPDF, label: str, value: str) -> None:
    pdf.set_x(pdf.l_margin)
    label_w = 50.0
    value_w = pdf.epw - label_w
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_text_color(51, 65, 85)
    pdf.cell(label_w, 6, _safe_text(f"{label}:"), new_x=XPos.RIGHT, new_y=YPos.TOP)
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(15, 23, 42)
    pdf.multi_cell(
        value_w,
        6,
        _safe_text(value or "Unknown / Unavailable"),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.set_x(pdf.l_margin)


def build_emergency_report_pdf(report: Dict[str, Any]) -> bytes:
    """Render an emergency report dictionary into PDF bytes."""
    payload = report.get("payload", {})
    profile = payload.get("patient_profile", {})
    patient = profile.get("patient", {})
    history = profile.get("medical_history", {})
    allergies: List[Dict[str, Any]] = profile.get("allergies", [])
    meds: List[Dict[str, Any]] = profile.get("medications", [])
    surgeries: List[Dict[str, Any]] = profile.get("surgeries", [])
    contacts: List[Dict[str, Any]] = profile.get("emergency_contacts", [])
    multi_agent = payload.get("multi_agent_output", {})
    summary_agent = multi_agent.get("summary_agent", {})
    alerts = summary_agent.get("prioritized_alerts", [])
    paramedic = payload.get("paramedic", {})
    ident = payload.get("identification_result", {})

    pdf = EmergencyPassportPDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    # Metadata box
    _section_title(pdf, "1. Report & Identification Metadata")
    _kv_line(pdf, "Report ID", report.get("report_uid", ""))
    _kv_line(pdf, "Generated Timestamp", report.get("created_at", ""))
    _kv_line(
        pdf,
        "Paramedic / Operator",
        f"{paramedic.get('name', report.get('generated_by_name', ''))} ({paramedic.get('role', '')})",
    )
    _kv_line(
        pdf,
        "Identification Mode",
        f"{ident.get('scanner_mode', 'N/A')} | Status: {ident.get('status', 'N/A')}",
    )
    if report.get("target_hospital"):
        hosp = report["target_hospital"]
        _kv_line(
            pdf,
            "Receiving Hospital",
            f"{hosp.get('name')} ({hosp.get('location')}) - ED: {hosp.get('emergency_dept_contact')}",
        )

    # Patient Identity
    _section_title(pdf, "2. Patient Identity & Blood Group")
    _kv_line(pdf, "Patient ID", patient.get("patient_uid", ""))
    _kv_line(pdf, "Full Name", patient.get("full_name", ""))
    _kv_line(
        pdf,
        "Age / DOB / Gender",
        f"{patient.get('age') if patient.get('age') is not None else 'Unknown'} yrs | DOB: {patient.get('date_of_birth') or 'Unknown'} | {patient.get('gender', 'Unspecified')}",
    )
    bg = patient.get("blood_group", "Unknown")
    bg_status = "Verified" if patient.get("blood_group_verified") else "Patient-Reported / Unverified"
    _kv_line(pdf, "Blood Group", f"{bg} ({bg_status})")
    _kv_line(
        pdf,
        "Record Source & Update",
        f"Source: {patient.get('data_source', 'Unknown')} | Status: {patient.get('record_status', 'Unknown')} | Updated: {patient.get('updated_at', '')}",
    )

    # Critical Alerts
    _section_title(pdf, "3. Prioritized Medical Alerts")
    if not alerts:
        pdf.set_font("Helvetica", "", 9.5)
        pdf.cell(0, 6, "No medical alerts generated.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        for al in alerts:
            level = str(al.get("level", "grey")).upper()
            if level == "RED":
                pdf.set_text_color(185, 28, 28)
            elif level == "AMBER":
                pdf.set_text_color(180, 83, 9)
            elif level == "BLUE":
                pdf.set_text_color(3, 105, 161)
            else:
                pdf.set_text_color(71, 85, 105)
            pdf.set_font("Helvetica", "B", 9)
            pdf.set_x(pdf.l_margin)
            line = f"[{level}] {al.get('category', '')}: {al.get('message', '')} (Source: {al.get('source', '')} | {al.get('verification_status', '')})"
            pdf.multi_cell(pdf.epw, 5.5, _safe_text(line), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(0.8)
    pdf.set_text_color(15, 23, 42)

    # Drug Allergies
    _section_title(pdf, "4. Recorded Drug Allergies")
    if not allergies:
        pdf.set_font("Helvetica", "", 9.5)
        pdf.cell(0, 6, "No known drug allergies recorded.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        for a in allergies:
            _kv_line(
                pdf,
                f"{a.get('allergen')} [{a.get('severity')}]",
                f"Reaction: {a.get('reaction') or 'Not specified'} | Source: {a.get('source')} ({a.get('verification_status')})",
            )

    # Medications
    _section_title(pdf, "5. Recorded Medications")
    if not meds:
        pdf.set_font("Helvetica", "", 9.5)
        pdf.cell(0, 6, "No medications recorded.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        for m in meds:
            _kv_line(
                pdf,
                f"{m.get('medication_name')} ({m.get('status')})",
                f"Dosage: {m.get('dosage') or 'Not specified'} | Freq: {m.get('frequency') or 'Not specified'} | Source: {m.get('source')} ({m.get('verification_status')})",
            )

    # Medical History & Surgeries
    _section_title(pdf, "6. Medical Conditions & Surgical History")
    _kv_line(pdf, "Existing Conditions", history.get("existing_conditions") or "None recorded")
    _kv_line(pdf, "Chronic Diseases", history.get("chronic_diseases") or "None recorded")
    _kv_line(pdf, "Relevant History", history.get("relevant_history") or "None recorded")
    _kv_line(pdf, "Additional Notes", history.get("additional_notes") or "None recorded")
    if surgeries:
        for s in surgeries:
            _kv_line(
                pdf,
                f"Surgery ({s.get('surgery_date') or 'Date Unknown'})",
                f"{s.get('procedure_name')} - {s.get('notes') or 'No notes'} (Source: {s.get('source')})",
            )

    # Emergency Contacts
    _section_title(pdf, "7. Emergency Contacts")
    if not contacts:
        pdf.set_font("Helvetica", "", 9.5)
        pdf.cell(0, 6, "No emergency contacts recorded.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        for c in contacts:
            primary_tag = " [PRIMARY]" if c.get("is_primary") else ""
            _kv_line(
                pdf,
                f"{c.get('contact_name')}{primary_tag}",
                f"Relation: {c.get('relationship') or 'Unspecified'} | Phone: {c.get('phone')} | Source: {c.get('source')}",
            )

    pdf.ln(4)
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "I", 8.5)
    pdf.set_text_color(71, 85, 105)
    pdf.multi_cell(
        pdf.epw,
        5,
        _safe_text(
            summary_agent.get("clinical_disclaimer")
            or "EmergencyRx Passport displays registered records only and does not make clinical diagnoses or treatment recommendations."
        ),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    return bytes(pdf.output())
