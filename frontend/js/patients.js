/**
 * EmergencyRx Passport — Patient Registration, Directory, Search & Profile Module
 */

async function renderPatientsView() {
  const container = document.getElementById("viewContainer");
  container.innerHTML = `
    <div class="card mb-20">
      <div class="card-header">
        <div>
          <h2 class="card-title">Patient Directory</h2>
          <p class="card-subtitle">Search registered patients by Patient ID or full name, filter records, and inspect encrypted medical profiles.</p>
        </div>
        ${
          canEditPatients()
            ? `<button class="btn btn-primary" onclick="navigateTo('register')">+ Register Patient</button>`
            : `<span class="badge badge-blue">Read-Only Clinical Access (${escapeHtml(AppState.user.role)})</span>`
        }
      </div>

      <div class="grid-3" style="margin-bottom: 16px;">
        <div class="form-group" style="margin-bottom:0;">
          <label class="form-label" for="patientSearchInput">Search Name or Patient ID</label>
          <input class="form-control" id="patientSearchInput" type="text" placeholder="e.g. ERX-2026-... or patient name" />
        </div>
        <div class="form-group" style="margin-bottom:0;">
          <label class="form-label" for="filterBloodGroup">Blood Group</label>
          <select class="form-control" id="filterBloodGroup">
            <option value="ALL">All Blood Groups</option>
            <option value="A+">A+</option><option value="A-">A-</option>
            <option value="B+">B+</option><option value="B-">B-</option>
            <option value="AB+">AB+</option><option value="AB-">AB-</option>
            <option value="O+">O+</option><option value="O-">O-</option>
            <option value="Unknown">Unknown</option>
          </select>
        </div>
        <div class="form-group" style="margin-bottom:0;">
          <label class="form-label" for="filterRecordStatus">Record Verification Status</label>
          <select class="form-control" id="filterRecordStatus">
            <option value="ALL">All Statuses</option>
            <option value="Verified">Verified</option>
            <option value="Patient-Reported">Patient-Reported</option>
            <option value="Pending Review">Pending Review</option>
          </select>
        </div>
      </div>

      <div id="patientDirectoryTableWrap">Loading directory...</div>
    </div>
  `;

  const loadDirectory = async () => {
    const search = document.getElementById("patientSearchInput").value.trim();
    const bg = document.getElementById("filterBloodGroup").value;
    const status = document.getElementById("filterRecordStatus").value;
    const params = new URLSearchParams();
    if (search) params.set("search", search);
    if (bg !== "ALL") params.set("blood_group", bg);
    if (status !== "ALL") params.set("record_status", status);

    const wrap = document.getElementById("patientDirectoryTableWrap");
    try {
      const data = await apiRequest(`/api/patients?${params.toString()}`);
      const list = data.patients || [];
      if (list.length === 0) {
        wrap.innerHTML = `
          <div class="empty-state">
            <h4>No patients registered yet.</h4>
            <p>${
              search || bg !== "ALL" || status !== "ALL"
                ? "No patient records matched your current search or filter criteria."
                : "The patient database is currently empty. Register a patient to store medical records and enroll biometric identification."
            }</p>
            ${
              canEditPatients()
                ? `<button class="btn btn-primary" onclick="navigateTo('register')">Register Patient</button>`
                : ""
            }
          </div>
        `;
        return;
      }

      wrap.innerHTML = `
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Patient ID</th>
                <th>Patient Name</th>
                <th>Age / Gender</th>
                <th>Blood Group</th>
                <th>Registration Date</th>
                <th>Biometric</th>
                <th>Record Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              ${list
                .map(
                  (p) => `
                <tr>
                  <td><code>${escapeHtml(p.patient_uid)}</code></td>
                  <td><strong>${escapeHtml(p.full_name)}</strong></td>
                  <td>${p.age !== null && p.age !== undefined ? `${escapeHtml(p.age)} yrs` : "Unknown"} / ${escapeHtml(p.gender)}</td>
                  <td>${bloodBadge(p.blood_group, p.blood_group_verified)}</td>
                  <td>${escapeHtml(formatDate(p.created_at))}</td>
                  <td>${p.biometric_enrolled ? `<span class="badge badge-green">Enrolled</span>` : `<span class="badge badge-grey">Not Enrolled</span>`}</td>
                  <td>${statusBadge(p.record_status)}</td>
                  <td>
                    <div style="display:flex; gap:6px; flex-wrap:wrap;">
                      <button class="btn btn-outline btn-sm" onclick="openPatientProfileModal(${p.id})">Profile</button>
                      <button class="btn btn-cyan btn-sm" onclick="loadEmergencyProfileForPatient(${p.id})">Emergency View</button>
                      ${
                        canEditPatients()
                          ? `<button class="btn btn-outline btn-sm" onclick="startEditPatient(${p.id})">Edit</button>`
                          : ""
                      }
                    </div>
                  </td>
                </tr>
              `
                )
                .join("")}
            </tbody>
          </table>
        </div>
      `;
    } catch (err) {
      wrap.innerHTML = `<div class="alert-banner red">${escapeHtml(err.message)}</div>`;
    }
  };

  document.getElementById("patientSearchInput").addEventListener("input", loadDirectory);
  document.getElementById("filterBloodGroup").addEventListener("change", loadDirectory);
  document.getElementById("filterRecordStatus").addEventListener("change", loadDirectory);
  await loadDirectory();
}

function startEditPatient(patientId) {
  AppState.editingPatientId = patientId;
  navigateTo("register");
}

function addAllergyRow(prefill = {}) {
  const wrap = document.getElementById("allergiesContainer");
  const row = document.createElement("div");
  row.className = "subitem-row subitem-grid-5";
  row.innerHTML = `
    <div class="form-group" style="margin:0;">
      <label class="form-label">Drug / Allergen *</label>
      <input class="form-control allergy-name" type="text" required value="${escapeHtml(prefill.allergen || "")}" placeholder="e.g. Penicillin" />
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Reaction</label>
      <input class="form-control allergy-reaction" type="text" value="${escapeHtml(prefill.reaction || "")}" placeholder="e.g. Anaphylaxis, Rash" />
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Severity</label>
      <select class="form-control allergy-severity">
        <option value="Critical" ${prefill.severity === "Critical" ? "selected" : ""}>Critical</option>
        <option value="Moderate" ${prefill.severity === "Moderate" ? "selected" : ""}>Moderate</option>
        <option value="Mild" ${prefill.severity === "Mild" ? "selected" : ""}>Mild</option>
        <option value="Unknown" ${!prefill.severity || prefill.severity === "Unknown" ? "selected" : ""}>Unknown</option>
      </select>
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Source</label>
      <input class="form-control allergy-source" type="text" value="${escapeHtml(prefill.source || "Patient Self-Report")}" />
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Verification</label>
      <select class="form-control allergy-verif">
        <option value="Patient-Reported" ${!prefill.verification_status || prefill.verification_status === "Patient-Reported" ? "selected" : ""}>Patient-Reported</option>
        <option value="Verified" ${prefill.verification_status === "Verified" ? "selected" : ""}>Verified</option>
        <option value="Unknown" ${prefill.verification_status === "Unknown" ? "selected" : ""}>Unknown</option>
      </select>
    </div>
    <button type="button" class="btn btn-outline btn-sm" onclick="this.parentElement.remove()">Remove</button>
  `;
  wrap.appendChild(row);
}

function addMedicationRow(prefill = {}) {
  const wrap = document.getElementById("medicationsContainer");
  const row = document.createElement("div");
  row.className = "subitem-row subitem-grid-5";
  row.innerHTML = `
    <div class="form-group" style="margin:0;">
      <label class="form-label">Medication Name *</label>
      <input class="form-control med-name" type="text" required value="${escapeHtml(prefill.medication_name || "")}" placeholder="e.g. Metformin" />
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Dosage (if known)</label>
      <input class="form-control med-dosage" type="text" value="${escapeHtml(prefill.dosage || "")}" placeholder="e.g. 500 mg" />
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Frequency</label>
      <input class="form-control med-freq" type="text" value="${escapeHtml(prefill.frequency || "")}" placeholder="e.g. Twice daily" />
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Status</label>
      <select class="form-control med-status">
        <option value="Current" ${!prefill.status || prefill.status === "Current" ? "selected" : ""}>Current</option>
        <option value="Previous" ${prefill.status === "Previous" ? "selected" : ""}>Previous</option>
      </select>
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Verification</label>
      <select class="form-control med-verif">
        <option value="Patient-Reported" ${!prefill.verification_status || prefill.verification_status === "Patient-Reported" ? "selected" : ""}>Patient-Reported</option>
        <option value="Verified" ${prefill.verification_status === "Verified" ? "selected" : ""}>Verified</option>
        <option value="Unknown" ${prefill.verification_status === "Unknown" ? "selected" : ""}>Unknown</option>
      </select>
    </div>
    <button type="button" class="btn btn-outline btn-sm" onclick="this.parentElement.remove()">Remove</button>
  `;
  wrap.appendChild(row);
}

function addSurgeryRow(prefill = {}) {
  const wrap = document.getElementById("surgeriesContainer");
  const row = document.createElement("div");
  row.className = "subitem-row subitem-grid-4";
  row.innerHTML = `
    <div class="form-group" style="margin:0;">
      <label class="form-label">Procedure Name *</label>
      <input class="form-control surg-name" type="text" required value="${escapeHtml(prefill.procedure_name || "")}" placeholder="e.g. Appendectomy" />
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Year / Date</label>
      <input class="form-control surg-date" type="text" value="${escapeHtml(prefill.surgery_date || "")}" placeholder="YYYY or YYYY-MM-DD" />
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Notes</label>
      <input class="form-control surg-notes" type="text" value="${escapeHtml(prefill.notes || "")}" placeholder="Complications or hospital" />
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Verification</label>
      <select class="form-control surg-verif">
        <option value="Patient-Reported" ${!prefill.verification_status || prefill.verification_status === "Patient-Reported" ? "selected" : ""}>Patient-Reported</option>
        <option value="Verified" ${prefill.verification_status === "Verified" ? "selected" : ""}>Verified</option>
        <option value="Unknown" ${prefill.verification_status === "Unknown" ? "selected" : ""}>Unknown</option>
      </select>
    </div>
    <button type="button" class="btn btn-outline btn-sm" onclick="this.parentElement.remove()">Remove</button>
  `;
  wrap.appendChild(row);
}

function addEmergencyContactRow(prefill = {}) {
  const wrap = document.getElementById("contactsContainer");
  const row = document.createElement("div");
  row.className = "subitem-row subitem-grid-4";
  row.innerHTML = `
    <div class="form-group" style="margin:0;">
      <label class="form-label">Contact Name *</label>
      <input class="form-control contact-name" type="text" required value="${escapeHtml(prefill.contact_name || "")}" placeholder="Full name" />
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Relationship</label>
      <input class="form-control contact-rel" type="text" value="${escapeHtml(prefill.relationship || "")}" placeholder="e.g. Spouse, Parent" />
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Phone Number *</label>
      <input class="form-control contact-phone" type="text" required value="${escapeHtml(prefill.phone || "")}" placeholder="+1-555-0100" />
    </div>
    <div class="form-group" style="margin:0;">
      <label class="form-label">Priority</label>
      <select class="form-control contact-primary">
        <option value="true" ${prefill.is_primary !== false ? "selected" : ""}>Primary Contact</option>
        <option value="false" ${prefill.is_primary === false ? "selected" : ""}>Secondary Contact</option>
      </select>
    </div>
    <button type="button" class="btn btn-outline btn-sm" onclick="this.parentElement.remove()">Remove</button>
  `;
  wrap.appendChild(row);
}

async function renderRegisterPatientView() {
  const container = document.getElementById("viewContainer");
  if (!canEditPatients()) {
    container.innerHTML = `
      <div class="alert-banner amber">
        <div>
          <strong>Access Restricted:</strong> Paramedic accounts have read-only access to patient registration records.
          Please sign in as an Administrator or Hospital Staff member to register or edit patients.
        </div>
      </div>
    `;
    return;
  }

  let existing = null;
  const editId = AppState.editingPatientId;
  if (editId) {
    try {
      existing = await apiRequest(`/api/patients/${editId}`);
    } catch (err) {
      showToast(err.message, true);
      AppState.editingPatientId = null;
    }
  }

  const p = existing ? existing.patient : {};
  const mh = existing ? existing.medical_history : {};

  container.innerHTML = `
    <div class="card">
      <div class="card-header">
        <div>
          <h2 class="card-title">${existing ? `Edit Patient Record — ${escapeHtml(p.patient_uid)}` : "Register New Patient"}</h2>
          <p class="card-subtitle">
            All fields are stored with AES/Fernet encryption for sensitive PII &amp; medical history.
            Leave unknown fields blank or select "Unknown" — EmergencyRx Passport never invents medical values.
          </p>
        </div>
        ${existing ? `<button class="btn btn-outline btn-sm" onclick="AppState.editingPatientId=null; navigateTo('patients')">Cancel Edit</button>` : ""}
      </div>

      <form id="patientForm">
        <div class="form-section-title">1. Personal Information</div>
        <div class="grid-3">
          <div class="form-group">
            <label class="form-label" for="pFullName">Full Name *</label>
            <input class="form-control" id="pFullName" required value="${escapeHtml(p.full_name || "")}" placeholder="Legal full name" />
          </div>
          <div class="form-group">
            <label class="form-label" for="pDob">Date of Birth</label>
            <input class="form-control" id="pDob" type="date" value="${escapeHtml(p.date_of_birth || "")}" />
          </div>
          <div class="form-group">
            <label class="form-label" for="pAge">Age (Years)</label>
            <input class="form-control" id="pAge" type="number" min="0" max="130" value="${p.age !== null && p.age !== undefined ? escapeHtml(p.age) : ""}" placeholder="Auto-calculated from DOB" />
          </div>
          <div class="form-group">
            <label class="form-label" for="pGender">Gender</label>
            <select class="form-control" id="pGender">
              <option value="Unspecified" ${!p.gender || p.gender === "Unspecified" ? "selected" : ""}>Unspecified</option>
              <option value="Female" ${p.gender === "Female" ? "selected" : ""}>Female</option>
              <option value="Male" ${p.gender === "Male" ? "selected" : ""}>Male</option>
              <option value="Non-Binary / Other" ${p.gender === "Non-Binary / Other" ? "selected" : ""}>Non-Binary / Other</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label" for="pPhone">Phone Number</label>
            <input class="form-control" id="pPhone" type="text" value="${escapeHtml(p.phone || "")}" placeholder="Patient contact number" />
          </div>
          <div class="form-group">
            <label class="form-label" for="pBloodGroup">Blood Group</label>
            <select class="form-control" id="pBloodGroup">
              <option value="Unknown" ${!p.blood_group || p.blood_group === "Unknown" ? "selected" : ""}>Unknown (Do not guess)</option>
              <option value="A+" ${p.blood_group === "A+" ? "selected" : ""}>A+</option>
              <option value="A-" ${p.blood_group === "A-" ? "selected" : ""}>A-</option>
              <option value="B+" ${p.blood_group === "B+" ? "selected" : ""}>B+</option>
              <option value="B-" ${p.blood_group === "B-" ? "selected" : ""}>B-</option>
              <option value="AB+" ${p.blood_group === "AB+" ? "selected" : ""}>AB+</option>
              <option value="AB-" ${p.blood_group === "AB-" ? "selected" : ""}>AB-</option>
              <option value="O+" ${p.blood_group === "O+" ? "selected" : ""}>O+</option>
              <option value="O-" ${p.blood_group === "O-" ? "selected" : ""}>O-</option>
            </select>
          </div>
        </div>

        <div class="grid-2">
          <div class="form-group">
            <label class="form-label" for="pAddress">Residential Address</label>
            <input class="form-control" id="pAddress" type="text" value="${escapeHtml(p.address || "")}" placeholder="Street, City, State" />
          </div>
          <div class="form-group" style="justify-content:center;">
            <label style="display:flex; align-items:center; gap:8px; cursor:pointer; font-size:0.88rem; margin-top:16px;">
              <input type="checkbox" id="pBloodVerified" ${p.blood_group_verified ? "checked" : ""} />
              <span>Blood group is clinically verified (lab / hospital record)</span>
            </label>
          </div>
        </div>

        <div class="form-section-title">
          <span>2. Emergency Contacts</span>
          <button type="button" class="btn btn-outline btn-sm" onclick="addEmergencyContactRow()">+ Add Contact</button>
        </div>
        <div id="contactsContainer"></div>

        <div class="form-section-title">3. Medical History &amp; Verification Metadata</div>
        <div class="grid-3">
          <div class="form-group">
            <label class="form-label" for="pDataSource">Information Source</label>
            <input class="form-control" id="pDataSource" type="text" value="${escapeHtml(p.data_source || "Patient Self-Report")}" placeholder="e.g. Patient Self-Report, Hospital Discharge" />
          </div>
          <div class="form-group">
            <label class="form-label" for="pRecordStatus">Overall Record Status</label>
            <select class="form-control" id="pRecordStatus">
              <option value="Patient-Reported" ${!p.record_status || p.record_status === "Patient-Reported" ? "selected" : ""}>Patient-Reported</option>
              <option value="Verified" ${p.record_status === "Verified" ? "selected" : ""}>Verified</option>
              <option value="Pending Review" ${p.record_status === "Pending Review" ? "selected" : ""}>Pending Review</option>
            </select>
          </div>
          <div class="form-group">
            <label class="form-label" for="pHistoryVerif">Medical History Verification</label>
            <select class="form-control" id="pHistoryVerif">
              <option value="Patient-Reported" ${!mh.verification_status || mh.verification_status === "Patient-Reported" ? "selected" : ""}>Patient-Reported</option>
              <option value="Verified" ${mh.verification_status === "Verified" ? "selected" : ""}>Verified</option>
              <option value="Unknown" ${mh.verification_status === "Unknown" ? "selected" : ""}>Unknown</option>
            </select>
          </div>
        </div>

        <div class="grid-2">
          <div class="form-group">
            <label class="form-label" for="pExistingCond">Existing Medical Conditions</label>
            <textarea class="form-control" id="pExistingCond" placeholder="Documented conditions (leave blank if none)">${escapeHtml(mh.existing_conditions || "")}</textarea>
          </div>
          <div class="form-group">
            <label class="form-label" for="pChronic">Chronic Diseases</label>
            <textarea class="form-control" id="pChronic" placeholder="e.g. Type 1 Diabetes, Asthma, Epilepsy">${escapeHtml(mh.chronic_diseases || "")}</textarea>
          </div>
          <div class="form-group">
            <label class="form-label" for="pRelevantHist">Relevant Medical History</label>
            <textarea class="form-control" id="pRelevantHist" placeholder="Implants, pacemaker, prior hospitalizations">${escapeHtml(mh.relevant_history || "")}</textarea>
          </div>
          <div class="form-group">
            <label class="form-label" for="pNotes">Additional Notes</label>
            <textarea class="form-control" id="pNotes" placeholder="Other emergency-relevant notes">${escapeHtml(mh.additional_notes || "")}</textarea>
          </div>
        </div>

        <div class="form-section-title">
          <span>4. Known Drug Allergies</span>
          <button type="button" class="btn btn-outline btn-sm" onclick="addAllergyRow()">+ Add Allergy</button>
        </div>
        <div id="allergiesContainer"></div>

        <div class="form-section-title">
          <span>5. Current &amp; Previous Medications</span>
          <button type="button" class="btn btn-outline btn-sm" onclick="addMedicationRow()">+ Add Medication</button>
        </div>
        <div id="medicationsContainer"></div>

        <div class="form-section-title">
          <span>6. Previous Surgeries</span>
          <button type="button" class="btn btn-outline btn-sm" onclick="addSurgeryRow()">+ Add Surgery</button>
        </div>
        <div id="surgeriesContainer"></div>

        <div class="form-section-title">7. Patient Consent &amp; Biometric Simulation Enrollment</div>
        <div class="card" style="background:rgba(255,255,255,0.04); padding:16px; margin-bottom:18px;">
          <label style="display:flex; align-items:flex-start; gap:10px; cursor:pointer; font-size:0.88rem; margin-bottom:10px;">
            <input type="checkbox" id="pConsentGiven" ${p.consent_given ? "checked" : ""} />
            <span>
              <strong>Informed Consent Signed:</strong> Patient consents to storing emergency medical records and protected
              biometric template descriptors (no raw fingerprint images stored) for emergency paramedic retrieval.
            </span>
          </label>
          ${
            !existing
              ? `
            <div class="grid-2" style="margin-top:10px;">
              <label style="display:flex; align-items:center; gap:10px; cursor:pointer; font-size:0.86rem;">
                <input type="checkbox" id="pEnrollBio" />
                <span>Enroll simulated biometric template upon registration (requires consent above)</span>
              </label>
              <div class="form-group" style="margin:0;">
                <label class="form-label" for="pFingerLabel">Enrolled Finger Label (Simulation)</label>
                <select class="form-control" id="pFingerLabel">
                  <option value="Right Index (Simulated)">Right Index (Simulated)</option>
                  <option value="Right Thumb (Simulated)">Right Thumb (Simulated)</option>
                  <option value="Left Index (Simulated)">Left Index (Simulated)</option>
                  <option value="Left Thumb (Simulated)">Left Thumb (Simulated)</option>
                </select>
              </div>
            </div>
          `
              : ""
          }
        </div>

        <div style="display:flex; gap:12px; justify-content:flex-end;">
          <button type="button" class="btn btn-outline" onclick="AppState.editingPatientId=null; navigateTo('patients')">Cancel</button>
          <button type="submit" class="btn btn-primary" id="savePatientBtn">${existing ? "Save Changes" : "Register Patient"}</button>
        </div>
      </form>
    </div>
  `;

  if (existing) {
    (existing.emergency_contacts || []).forEach(addEmergencyContactRow);
    (existing.allergies || []).forEach(addAllergyRow);
    (existing.medications || []).forEach(addMedicationRow);
    (existing.surgeries || []).forEach(addSurgeryRow);
  }

  document.getElementById("pDob").addEventListener("change", (e) => {
    const val = e.target.value;
    if (!val) return;
    const dob = new Date(val);
    const today = new Date();
    let age = today.getFullYear() - dob.getFullYear();
    const m = today.getMonth() - dob.getMonth();
    if (m < 0 || (m === 0 && today.getDate() < dob.getDate())) age--;
    if (age >= 0 && age <= 130) document.getElementById("pAge").value = age;
  });

  const consentCb = document.getElementById("pConsentGiven");
  const enrollCb = document.getElementById("pEnrollBio");
  if (consentCb && enrollCb) {
    consentCb.addEventListener("change", () => {
      if (consentCb.checked) enrollCb.checked = true;
      else enrollCb.checked = false;
    });
  }

  document.getElementById("patientForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("savePatientBtn");
    btn.disabled = true;

    const allergies = Array.from(document.querySelectorAll("#allergiesContainer .subitem-row")).map((row) => ({
      allergen: row.querySelector(".allergy-name").value.trim(),
      reaction: row.querySelector(".allergy-reaction").value.trim(),
      severity: row.querySelector(".allergy-severity").value,
      source: row.querySelector(".allergy-source").value.trim() || "Patient Self-Report",
      verification_status: row.querySelector(".allergy-verif").value,
    }));

    const medications = Array.from(document.querySelectorAll("#medicationsContainer .subitem-row")).map((row) => ({
      medication_name: row.querySelector(".med-name").value.trim(),
      dosage: row.querySelector(".med-dosage").value.trim(),
      frequency: row.querySelector(".med-freq").value.trim(),
      status: row.querySelector(".med-status").value,
      source: document.getElementById("pDataSource").value.trim() || "Patient Self-Report",
      verification_status: row.querySelector(".med-verif").value,
    }));

    const surgeries = Array.from(document.querySelectorAll("#surgeriesContainer .subitem-row")).map((row) => ({
      procedure_name: row.querySelector(".surg-name").value.trim(),
      surgery_date: row.querySelector(".surg-date").value.trim(),
      notes: row.querySelector(".surg-notes").value.trim(),
      source: document.getElementById("pDataSource").value.trim() || "Patient Self-Report",
      verification_status: row.querySelector(".surg-verif").value,
    }));

    const emergency_contacts = Array.from(document.querySelectorAll("#contactsContainer .subitem-row")).map((row) => ({
      contact_name: row.querySelector(".contact-name").value.trim(),
      relationship: row.querySelector(".contact-rel").value.trim(),
      phone: row.querySelector(".contact-phone").value.trim(),
      is_primary: row.querySelector(".contact-primary").value === "true",
      source: document.getElementById("pDataSource").value.trim() || "Patient Self-Report",
      verification_status: "Patient-Reported",
    }));

    const ageRaw = document.getElementById("pAge").value.trim();
    const payload = {
      full_name: document.getElementById("pFullName").value.trim(),
      date_of_birth: document.getElementById("pDob").value || null,
      age: ageRaw ? parseInt(ageRaw, 10) : null,
      gender: document.getElementById("pGender").value,
      phone: document.getElementById("pPhone").value.trim(),
      address: document.getElementById("pAddress").value.trim(),
      blood_group: document.getElementById("pBloodGroup").value,
      blood_group_verified: document.getElementById("pBloodVerified").checked,
      data_source: document.getElementById("pDataSource").value.trim() || "Patient Self-Report",
      record_status: document.getElementById("pRecordStatus").value,
      medical_history_verification: document.getElementById("pHistoryVerif").value,
      existing_conditions: document.getElementById("pExistingCond").value.trim(),
      chronic_diseases: document.getElementById("pChronic").value.trim(),
      relevant_history: document.getElementById("pRelevantHist").value.trim(),
      additional_notes: document.getElementById("pNotes").value.trim(),
      consent_given: document.getElementById("pConsentGiven").checked,
      allergies,
      medications,
      surgeries,
      emergency_contacts,
    };

    if (!existing) {
      const enrollEl = document.getElementById("pEnrollBio");
      const fingerEl = document.getElementById("pFingerLabel");
      payload.enroll_biometric_simulation = enrollEl ? enrollEl.checked : false;
      payload.finger_label = fingerEl ? fingerEl.value : "Right Index (Simulated)";
    }

    try {
      const saved = existing
        ? await apiRequest(`/api/patients/${existing.patient.id}`, {
            method: "PUT",
            body: JSON.stringify(payload),
          })
        : await apiRequest("/api/patients", {
            method: "POST",
            body: JSON.stringify(payload),
          });
      AppState.editingPatientId = null;
      showToast(
        existing
          ? `Updated patient ${saved.patient.patient_uid}`
          : `Registered patient ${saved.patient.patient_uid}`
      );
      navigateTo("patients");
    } catch (err) {
      showToast(err.message, true);
      btn.disabled = false;
    }
  });
}

async function openPatientProfileModal(patientId) {
  try {
    const profile = await apiRequest(`/api/patients/${patientId}`);
    const p = profile.patient;
    const mh = profile.medical_history;
    const bio = profile.biometric_enrollment;

    const bodyHtml = `
      <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:12px; margin-bottom:16px;">
        <div>
          <div style="font-size:1.2rem; font-weight:700; color:var(--navy-900);">${escapeHtml(p.full_name)}</div>
          <div style="font-size:0.84rem; color:var(--text-muted);">Patient ID: <code>${escapeHtml(p.patient_uid)}</code> | Updated: ${escapeHtml(formatDate(p.updated_at))}</div>
        </div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          ${bloodBadge(p.blood_group, p.blood_group_verified)}
          ${statusBadge(p.record_status)}
        </div>
      </div>

      <div class="grid-2 mb-20">
        <div class="card" style="padding:14px;">
          <div class="form-label">Personal Details (Encrypted at Rest)</div>
          <p style="font-size:0.86rem; margin-top:6px;">
            <strong>DOB / Age:</strong> ${escapeHtml(p.date_of_birth || "Unknown")} (${p.age !== null && p.age !== undefined ? `${escapeHtml(p.age)} yrs` : "Unknown"})<br/>
            <strong>Gender:</strong> ${escapeHtml(p.gender)}<br/>
            <strong>Phone:</strong> ${escapeHtml(p.phone || "Not recorded")}<br/>
            <strong>Address:</strong> ${escapeHtml(p.address || "Not recorded")}<br/>
            <strong>Consent Signed:</strong> ${p.consent_given ? "Yes" : "No"}
          </p>
        </div>
        <div class="card" style="padding:14px;">
          <div class="form-label">Biometric Enrollment Status</div>
          <p style="font-size:0.86rem; margin-top:6px;">
            <strong>Status:</strong> ${bio.enrolled ? `<span class="badge badge-green">Enrolled (Simulation)</span>` : `<span class="badge badge-grey">Not Enrolled</span>`}<br/>
            <strong>Scanner Type:</strong> ${escapeHtml(bio.scanner_type || "None")}<br/>
            <strong>Finger Label:</strong> ${escapeHtml(bio.finger_label || "N/A")}<br/>
            <strong>Template Hash:</strong> <code>${escapeHtml(bio.template_hash_preview || "None")}</code>
          </p>
          ${
            canEditPatients()
              ? `<div style="margin-top:10px; display:flex; gap:8px; flex-wrap:wrap;">
                  <button class="btn btn-cyan btn-sm" onclick="enrollSimulatedBiometric(${p.id})">${bio.enrolled ? "Re-enroll Simulated Template" : "Enroll Simulated Biometric"}</button>
                  ${bio.enrolled && isAdmin() ? `<button class="btn btn-outline btn-sm" onclick="revokeSimulatedBiometric(${p.id})">Revoke</button>` : ""}
                </div>`
              : ""
          }
        </div>
      </div>

      <div class="card" style="padding:14px; margin-bottom:14px;">
        <div class="form-label">Allergies (${profile.allergies.length})</div>
        ${
          profile.allergies.length
            ? profile.allergies
                .map(
                  (a) => `<div style="margin-top:6px; font-size:0.86rem;">
                    <span class="badge ${a.severity === "Critical" ? "badge-red" : "badge-amber"}">${escapeHtml(a.severity)}</span>
                    <strong>${escapeHtml(a.allergen)}</strong> ${a.reaction ? `— ${escapeHtml(a.reaction)}` : ""}
                    <span style="color:var(--text-muted);">(${escapeHtml(a.source)} | ${escapeHtml(a.verification_status)})</span>
                  </div>`
                )
                .join("")
            : `<p style="font-size:0.85rem; color:var(--text-muted); margin-top:4px;">No drug allergies recorded.</p>`
        }
      </div>

      <div class="card" style="padding:14px; margin-bottom:14px;">
        <div class="form-label">Medications (${profile.medications.length}) &amp; History</div>
        <p style="font-size:0.86rem; margin-top:6px;">
          <strong>Existing Conditions:</strong> ${escapeHtml(mh.existing_conditions || "None recorded")}<br/>
          <strong>Chronic Diseases:</strong> ${escapeHtml(mh.chronic_diseases || "None recorded")}<br/>
          <strong>Relevant History:</strong> ${escapeHtml(mh.relevant_history || "None recorded")}
        </p>
        ${
          profile.medications.length
            ? `<div style="margin-top:8px;">${profile.medications
                .map(
                  (m) => `<div style="font-size:0.85rem;">• <strong>${escapeHtml(m.medication_name)}</strong> (${escapeHtml(m.status)}) ${escapeHtml(m.dosage)} ${escapeHtml(m.frequency)}</div>`
                )
                .join("")}</div>`
            : ""
        }
      </div>
    `;

    const footerHtml = `
      ${isAdmin() ? `<button class="btn btn-danger btn-sm" onclick="deletePatientRecord(${p.id})">Delete Record</button>` : ""}
      ${canEditPatients() ? `<button class="btn btn-outline" onclick="closeModal(); startEditPatient(${p.id})">Edit Patient</button>` : ""}
      <button class="btn btn-cyan" onclick="closeModal(); loadEmergencyProfileForPatient(${p.id})">Open Emergency Profile</button>
      <button class="btn btn-primary" onclick="closeModal()">Done</button>
    `;

    openModal(`Patient Profile — ${p.patient_uid}`, bodyHtml, footerHtml);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function enrollSimulatedBiometric(patientId) {
  try {
    await apiRequest(`/api/patients/${patientId}/biometric-enroll`, {
      method: "POST",
      body: JSON.stringify({
        consent_signed: true,
        finger_label: "Right Index (Simulated)",
      }),
    });
    showToast("Simulated biometric template enrolled with signed consent.");
    closeModal();
    openPatientProfileModal(patientId);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function revokeSimulatedBiometric(patientId) {
  try {
    await apiRequest(`/api/patients/${patientId}/biometric-revoke`, { method: "POST" });
    showToast("Biometric enrollment revoked.");
    closeModal();
    openPatientProfileModal(patientId);
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deletePatientRecord(patientId) {
  if (!confirm("Permanently delete this patient record and all associated medical records?")) return;
  try {
    await apiRequest(`/api/patients/${patientId}`, { method: "DELETE" });
    showToast("Patient record deleted.");
    closeModal();
    renderPatientsView();
  } catch (err) {
    showToast(err.message, true);
  }
}
