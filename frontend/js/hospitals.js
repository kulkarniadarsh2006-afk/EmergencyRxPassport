/**
 * EmergencyRx Passport — Hospital Management & Settings / Audit Modules
 */

async function renderHospitalsView() {
  const container = document.getElementById("viewContainer");
  container.innerHTML = `<div class="card">Loading hospital directory...</div>`;

  try {
    const [hospRes, reportsRes] = await Promise.all([
      apiRequest("/api/hospitals"),
      apiRequest("/api/emergency/reports"),
    ]);

    const hospitals = hospRes.hospitals || [];
    const reports = reportsRes.reports || [];

    container.innerHTML = `
      <div class="card mb-20">
        <div class="card-header">
          <div>
            <h2 class="card-title">Hospital Directory</h2>
            <p class="card-subtitle">Manage receiving hospitals and Emergency Department contacts for patient handovers.</p>
          </div>
          ${
            canEditPatients()
              ? `<button class="btn btn-primary" onclick="openAddHospitalModal()">+ Add Hospital</button>`
              : `<span class="badge badge-blue">Read-Only Directory</span>`
          }
        </div>

        ${
          hospitals.length === 0
            ? `
          <div class="empty-state">
            <h4>No hospitals added yet.</h4>
            <p>The hospital directory starts empty. Add a receiving hospital facility to enable emergency handover routing.</p>
            ${
              canEditPatients()
                ? `<button class="btn btn-primary" onclick="openAddHospitalModal()">Add First Hospital</button>`
                : ""
            }
          </div>
        `
            : `
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Code</th>
                  <th>Hospital Name</th>
                  <th>Location</th>
                  <th>Main Contact</th>
                  <th>Emergency Dept Contact</th>
                  <th>Status</th>
                  ${canEditPatients() ? "<th>Actions</th>" : ""}
                </tr>
              </thead>
              <tbody>
                ${hospitals
                  .map(
                    (h) => `
                  <tr>
                    <td><code>${escapeHtml(h.hospital_code)}</code></td>
                    <td><strong>${escapeHtml(h.name)}</strong></td>
                    <td>${escapeHtml(h.location)}</td>
                    <td>${escapeHtml(h.contact_number)}</td>
                    <td><strong>${escapeHtml(h.emergency_dept_contact)}</strong></td>
                    <td>${statusBadge(h.status)}</td>
                    ${
                      canEditPatients()
                        ? `<td>
                            <button class="btn btn-outline btn-sm" onclick="toggleHospitalStatus(${h.id}, '${h.status === "Active" ? "Divert" : "Active"}')">
                              Set ${h.status === "Active" ? "Divert" : "Active"}
                            </button>
                          </td>`
                        : ""
                    }
                  </tr>
                `
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        `
        }
      </div>

      <div class="card">
        <div class="card-header">
          <div>
            <h2 class="card-title">Patient Handover Queue</h2>
            <p class="card-subtitle">Assign emergency reports to receiving hospitals and acknowledge incoming patient transfers.</p>
          </div>
        </div>
        ${
          reports.length === 0
            ? `<div class="empty-state"><h4>No patient handovers queued.</h4><p>Generated emergency reports appear here for hospital dispatch and ED acknowledgement.</p></div>`
            : `
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Report ID</th>
                  <th>Patient</th>
                  <th>Target Hospital</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                ${reports
                  .map((r) => {
                    const pat = (r.payload && r.payload.patient_profile && r.payload.patient_profile.patient) || {};
                    return `
                      <tr>
                        <td><code>${escapeHtml(r.report_uid)}</code></td>
                        <td><strong>${escapeHtml(pat.full_name || `Patient #${r.patient_id}`)}</strong></td>
                        <td>${r.target_hospital ? escapeHtml(r.target_hospital.name) : "Unassigned"}</td>
                        <td>${statusBadge(r.handover_status)}</td>
                        <td>
                          <div style="display:flex; gap:6px; flex-wrap:wrap;">
                            <button class="btn btn-outline btn-sm" onclick="openReportPreviewModal(${r.id})">View Brief</button>
                            ${
                              hospitals.length > 0 && r.handover_status === "Generated"
                                ? `<button class="btn btn-cyan btn-sm" onclick="openDispatchHandoverModal(${r.id})">Dispatch</button>`
                                : ""
                            }
                            ${
                              canEditPatients() && r.handover_status === "Dispatched"
                                ? `<button class="btn btn-primary btn-sm" onclick="acknowledgeHandover(${r.id})">Acknowledge Receipt</button>`
                                : ""
                            }
                          </div>
                        </td>
                      </tr>
                    `;
                  })
                  .join("")}
              </tbody>
            </table>
          </div>
        `
        }
      </div>
    `;
  } catch (err) {
    container.innerHTML = `<div class="alert-banner red">${escapeHtml(err.message)}</div>`;
  }
}

function openAddHospitalModal() {
  const bodyHtml = `
    <form id="addHospitalForm">
      <div class="grid-2">
        <div class="form-group">
          <label class="form-label" for="hName">Hospital Name *</label>
          <input class="form-control" id="hName" required placeholder="e.g. Metro General Trauma Center" />
        </div>
        <div class="form-group">
          <label class="form-label" for="hCode">Hospital Code (Optional)</label>
          <input class="form-control" id="hCode" placeholder="Auto-generated if blank" />
        </div>
      </div>
      <div class="form-group">
        <label class="form-label" for="hLocation">Location / Address *</label>
        <input class="form-control" id="hLocation" required placeholder="Street, District, City" />
      </div>
      <div class="grid-2">
        <div class="form-group">
          <label class="form-label" for="hPhone">Main Contact Number *</label>
          <input class="form-control" id="hPhone" required placeholder="+1-555-0190" />
        </div>
        <div class="form-group">
          <label class="form-label" for="hEdPhone">Emergency Dept Contact *</label>
          <input class="form-control" id="hEdPhone" required placeholder="+1-555-0199" />
        </div>
      </div>
    </form>
  `;
  const footerHtml = `
    <button class="btn btn-outline" onclick="closeModal()">Cancel</button>
    <button class="btn btn-primary" onclick="submitNewHospital()">Save Hospital</button>
  `;
  openModal("Add Receiving Hospital", bodyHtml, footerHtml);
}

async function submitNewHospital() {
  try {
    await apiRequest("/api/hospitals", {
      method: "POST",
      body: JSON.stringify({
        name: document.getElementById("hName").value.trim(),
        hospital_code: document.getElementById("hCode").value.trim() || null,
        location: document.getElementById("hLocation").value.trim(),
        contact_number: document.getElementById("hPhone").value.trim(),
        emergency_dept_contact: document.getElementById("hEdPhone").value.trim(),
      }),
    });
    showToast("Hospital added to directory.");
    closeModal();
    renderHospitalsView();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function toggleHospitalStatus(hospitalId, newStatus) {
  try {
    await apiRequest(`/api/hospitals/${hospitalId}`, {
      method: "PUT",
      body: JSON.stringify({ status: newStatus }),
    });
    showToast(`Hospital status updated to ${newStatus}.`);
    renderHospitalsView();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function openDispatchHandoverModal(reportId) {
  const hospRes = await apiRequest("/api/hospitals");
  const hospitals = hospRes.hospitals || [];
  const bodyHtml = `
    <div class="form-group">
      <label class="form-label" for="dispatchHospitalSelect">Select Receiving Hospital</label>
      <select class="form-control" id="dispatchHospitalSelect">
        ${hospitals.map((h) => `<option value="${h.id}">${escapeHtml(h.name)} (${escapeHtml(h.status)})</option>`).join("")}
      </select>
    </div>
  `;
  const footerHtml = `
    <button class="btn btn-outline" onclick="closeModal()">Cancel</button>
    <button class="btn btn-cyan" onclick="confirmDispatchHandover(${reportId})">Dispatch Handover</button>
  `;
  openModal("Dispatch Emergency Handover", bodyHtml, footerHtml);
}

async function confirmDispatchHandover(reportId) {
  try {
    const hospitalId = parseInt(document.getElementById("dispatchHospitalSelect").value, 10);
    await apiRequest(`/api/emergency/reports/${reportId}/handover`, {
      method: "PATCH",
      body: JSON.stringify({ target_hospital_id: hospitalId, handover_status: "Dispatched" }),
    });
    showToast("Handover dispatched to hospital.");
    closeModal();
    renderHospitalsView();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function acknowledgeHandover(reportId) {
  try {
    await apiRequest(`/api/emergency/reports/${reportId}/handover`, {
      method: "PATCH",
      body: JSON.stringify({ handover_status: "Acknowledged" }),
    });
    showToast("Hospital receipt acknowledged.");
    renderHospitalsView();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function renderSettingsView() {
  const container = document.getElementById("viewContainer");
  container.innerHTML = `<div class="card">Loading system settings...</div>`;

  try {
    const info = await apiRequest("/api/settings");
    AppState.testingModeEnabled = info.testing_mode_enabled;

    let adminHtml = "";
    if (isAdmin()) {
      const [usersRes, auditRes] = await Promise.all([
        apiRequest("/api/auth/users"),
        apiRequest("/api/settings/audit-logs"),
      ]);
      const users = usersRes.users || [];
      const logs = auditRes.logs || [];

      adminHtml = `
        <div class="card mb-20">
          <div class="card-header">
            <div>
              <h2 class="card-title">Optional Testing Sandbox Mode (Administrator)</h2>
              <p class="card-subtitle">Disabled by default. When enabled, allows running an isolated synthetic biometric test fixture without touching the real patient database.</p>
            </div>
            <button class="btn ${info.testing_mode_enabled ? "btn-danger" : "btn-outline"}" id="toggleTestingModeBtn">
              ${info.testing_mode_enabled ? "Disable Testing Mode" : "Enable Testing Mode"}
            </button>
          </div>
          <p style="font-size:0.85rem; color:var(--text-secondary);">
            Current State: <strong>${info.testing_mode_enabled ? "ENABLED (Isolated Sandbox Available)" : "DISABLED (Strict Empty-Database Production Mode)"}</strong>
          </p>
        </div>

        <div class="card mb-20">
          <div class="card-header">
            <h2 class="card-title">Authorized System Accounts</h2>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Username</th><th>Full Name</th><th>Role</th><th>Badge / License</th><th>Status</th></tr></thead>
              <tbody>
                ${users
                  .map(
                    (u) => `<tr>
                      <td><code>${escapeHtml(u.username)}</code></td>
                      <td>${escapeHtml(u.full_name)}</td>
                      <td><span class="role-badge">${escapeHtml(u.role)}</span></td>
                      <td>${escapeHtml(u.badge_or_license || "N/A")}</td>
                      <td>${u.is_active ? `<span class="badge badge-green">Active</span>` : `<span class="badge badge-grey">Inactive</span>`}</td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <h2 class="card-title">Security &amp; Medical Record Access Audit Logs</h2>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Timestamp</th><th>User</th><th>Role</th><th>Action</th><th>Resource</th><th>Details</th></tr></thead>
              <tbody>
                ${logs
                  .map(
                    (l) => `<tr>
                      <td>${escapeHtml(formatDate(l.created_at))}</td>
                      <td>${escapeHtml(l.username)}</td>
                      <td>${escapeHtml(l.user_role)}</td>
                      <td><code>${escapeHtml(l.action)}</code></td>
                      <td>${escapeHtml(l.resource_type)} ${l.resource_id ? `(${escapeHtml(l.resource_id)})` : ""}</td>
                      <td>${escapeHtml(l.details || "")}</td>
                    </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
      `;
    }

    container.innerHTML = `
      <div class="card mb-20">
        <div class="card-header">
          <div>
            <h2 class="card-title">Platform Security, Privacy &amp; Architecture Settings</h2>
            <p class="card-subtitle">EmergencyRx Passport configuration and regulatory prototype notice.</p>
          </div>
        </div>
        <div class="grid-2">
          <div>
            <p style="font-size:0.88rem; line-height:1.7;">
              <strong>Application:</strong> ${escapeHtml(info.app_name)}<br/>
              <strong>Database Engine:</strong> <code>${escapeHtml(info.database_mode.toUpperCase())}</code>
              ${
                info.firebase_connected
                  ? `<span class="badge badge-green" style="margin-left:6px;">Firebase Live${info.firebase_project_id ? ` (${escapeHtml(info.firebase_project_id)})` : ""}</span>`
                  : `<span class="badge badge-amber" style="margin-left:6px;">Firebase Not Connected</span>`
              }<br/>
              <strong>Field Encryption:</strong> ${escapeHtml(info.encryption_algorithm)}<br/>
              <strong>Biometric Policy:</strong> ${escapeHtml(info.biometric_storage_policy)}
            </p>
            ${
              info.database_error
                ? `<div class="alert-banner red" style="margin-top:8px; font-size:0.8rem;">Database Error: ${escapeHtml(info.database_error)}</div>`
                : ""
            }
            ${
              info.firebase_connected && isAdmin()
                ? `<button type="button" class="btn btn-primary btn-sm mt-16" id="syncSqliteToFirebaseBtn">Sync Local SQLite Records to Firebase Firestore</button>`
                : !info.firebase_connected
                  ? `<div class="alert-banner blue" style="margin-top:10px; font-size:0.8rem;">
                      To keep all patient records permanently in Firebase Cloud Firestore, set <code>DB_MODE=firebase</code> and <code>FIREBASE_SERVICE_ACCOUNT_JSON</code> (or <code>FIREBASE_CREDENTIALS_PATH</code>) in Render / <code>.env</code>.
                    </div>`
                  : ""
            }
          </div>
          <div class="alert-banner amber">
            <div>
              <strong>Prototype Notice:</strong><br/>
              ${escapeHtml(info.prototype_notice)}
            </div>
          </div>
        </div>
      </div>
      ${adminHtml}
    `;

    const toggleBtn = document.getElementById("toggleTestingModeBtn");
    if (toggleBtn) {
      toggleBtn.addEventListener("click", async () => {
        try {
          const next = !AppState.testingModeEnabled;
          await apiRequest("/api/settings/testing-mode", {
            method: "POST",
            body: JSON.stringify({ enabled: next }),
          });
          showToast(`Testing Sandbox Mode ${next ? "enabled" : "disabled"}.`);
          renderSettingsView();
        } catch (err) {
          showToast(err.message, true);
        }
      });
    }

    const syncFirebaseBtn = document.getElementById("syncSqliteToFirebaseBtn");
    if (syncFirebaseBtn) {
      syncFirebaseBtn.addEventListener("click", async () => {
        syncFirebaseBtn.disabled = true;
        syncFirebaseBtn.textContent = "Syncing to Firestore...";
        try {
          const res = await apiRequest("/api/settings/sync-sqlite-to-firebase", { method: "POST" });
          const total = Object.values(res.migrated_rows || {}).reduce((a, b) => a + Number(b || 0), 0);
          showToast(`Synced ${total} record(s) from SQLite to Firebase Firestore.`);
        } catch (err) {
          showToast(err.message, true);
        } finally {
          syncFirebaseBtn.disabled = false;
          syncFirebaseBtn.textContent = "Sync Local SQLite Records to Firebase Firestore";
        }
      });
    }
  } catch (err) {
    container.innerHTML = `<div class="alert-banner red">${escapeHtml(err.message)}</div>`;
  }
}
