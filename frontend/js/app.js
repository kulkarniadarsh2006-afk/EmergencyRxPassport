/**
 * EmergencyRx Passport — Main Application Shell, Clinical Telemetry Command Center & Router
 */

const VIEW_TITLES = {
  dashboard: "Emergency Command Center",
  patients: "Patient Vault & Directory",
  register: "Register Patient",
  biometric: "Biometric Identification",
  emergency: "Emergency Records & Reports",
  bloodfinder: "Emergency Blood Finder",
  hospitals: "Hospital Coordination",
  settings: "Settings & Audit Logs",
};

function navigateTo(view) {
  AppState.currentView = view;
  document.getElementById("pageTitle").textContent = VIEW_TITLES[view] || "EmergencyRx Passport";

  document.querySelectorAll("#sidebarNav .nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-view") === view);
  });

  document.getElementById("sidebar").classList.remove("mobile-open");

  if (view === "dashboard") renderDashboardView();
  else if (view === "patients") renderPatientsView();
  else if (view === "register") renderRegisterPatientView();
  else if (view === "biometric") renderBiometricView();
  else if (view === "emergency") renderEmergencyRecordsView();
  else if (view === "bloodfinder") renderBloodFinderView();
  else if (view === "hospitals") renderHospitalsView();
  else if (view === "settings") renderSettingsView();
}

function updateLiveScannerIndicator(hw) {
  const pill = document.getElementById("topbarScannerStatus");
  if (!pill) return;
  const connected = !!(hw && hw.connected);
  if (connected) {
    const devLabel = hw.device_name ? String(hw.device_name).slice(0, 26) : "External USB";
    pill.classList.add("hardware-live");
    pill.title = hw.message || "External Biometric Hardware Connected";
    pill.innerHTML = `<span class="status-dot live"></span><span>HARDWARE: LIVE (${escapeHtml(devLabel)})</span>`;
  } else {
    pill.classList.remove("hardware-live");
    pill.title = (hw && hw.message) || "Biometric Simulation Mode (Hardware Standby)";
    pill.innerHTML = `<span class="status-dot sim"></span><span>SCANNER: SIMULATION</span>`;
  }
}

async function refreshLiveScannerStatus() {
  if (!AppState.token) return null;
  try {
    const st = await apiRequest("/api/biometric/status");
    if (st && st.hardware_sdk) {
      updateLiveScannerIndicator(st.hardware_sdk);
    }
    return st;
  } catch (_) {
    return null;
  }
}

function initHardwareHotplugListeners() {
  if (window._erxHardwareListenersBound) return;
  window._erxHardwareListenersBound = true;

  const pill = document.getElementById("topbarScannerStatus");
  if (pill) {
    pill.addEventListener("click", () => navigateTo("biometric"));
  }

  if (navigator.usb && typeof navigator.usb.addEventListener === "function") {
    navigator.usb.addEventListener("connect", async (event) => {
      const dev = event && event.device;
      if (!dev) return;
      try {
        const res = await apiRequest("/api/biometric/hardware/connect", {
          method: "POST",
          body: JSON.stringify({
            device_name: dev.productName || dev.manufacturerName || "USB Fingerprint Scanner",
            transport: "WebUSB",
            vendor_id: dev.vendorId ? `0x${dev.vendorId.toString(16).padStart(4, "0")}` : null,
            product_id: dev.productId ? `0x${dev.productId.toString(16).padStart(4, "0")}` : null,
            serial_number: dev.serialNumber || null,
          }),
        });
        updateLiveScannerIndicator(res.hardware_sdk);
        showToast(`External hardware connected live: ${res.hardware_sdk.device_name}`);
        if (AppState.currentView === "biometric") renderBiometricView();
      } catch (_) {}
    });

    navigator.usb.addEventListener("disconnect", async () => {
      try {
        const res = await apiRequest("/api/biometric/hardware/disconnect", { method: "POST" });
        updateLiveScannerIndicator(res.hardware_sdk);
        showToast("External USB biometric scanner disconnected.", true);
        if (AppState.currentView === "biometric") renderBiometricView();
      } catch (_) {}
    });
  }

  if (navigator.serial && typeof navigator.serial.addEventListener === "function") {
    navigator.serial.addEventListener("disconnect", async () => {
      try {
        const res = await apiRequest("/api/biometric/hardware/disconnect", { method: "POST" });
        updateLiveScannerIndicator(res.hardware_sdk);
        showToast("External serial biometric scanner disconnected.", true);
        if (AppState.currentView === "biometric") renderBiometricView();
      } catch (_) {}
    });
  }

  window.setInterval(() => {
    refreshLiveScannerStatus();
  }, 12000);
}

async function renderDashboardView() {
  const container = document.getElementById("viewContainer");
  container.innerHTML = `<div class="card">Loading clinical telemetry command center...</div>`;

  try {
    const data = await apiRequest("/api/dashboard/summary");
    const c = data.counts;
    const reg = data.recent_registrations || [];
    const idents = data.recent_identifications || [];
    const hw = data.scanner_status.hardware_sdk;
    updateLiveScannerIndicator(hw);
    AppState.testingModeEnabled = data.testing_mode_enabled;

    container.innerHTML = `
      <section class="command-banner">
        <div>
          <div class="command-eyebrow">EMERGENCYRX PASSPORT // BIOMETRIC TRIAGE CONSOLE</div>
          <h2>Emergency Medical Identification &amp; Clinical Vault</h2>
          <p>
            Operator: <strong>${escapeHtml(AppState.user.full_name)}</strong> (${escapeHtml(AppState.user.role.replace("_", " "))})
            &bull; Simulation Engine Ready &bull; Zero Unverified Clinical Guessing
          </p>
        </div>
        <div style="display:flex; gap:10px; flex-wrap:wrap;">
          ${
            canEditPatients()
              ? `<button class="btn btn-outline" onclick="AppState.editingPatientId=null; navigateTo('register')">+ Register Patient</button>`
              : ""
          }
          <button class="btn btn-primary" onclick="navigateTo('biometric')">Launch Biometric Scan</button>
        </div>
      </section>

      <section class="kpi-telemetry-grid">
        <div class="telemetry-card" onclick="navigateTo('patients')">
          <div class="telemetry-top">
            <span class="telemetry-label">Registered Patients</span>
            <span class="badge badge-blue">Vault</span>
          </div>
          <div class="telemetry-value">${c.total_patients}</div>
          <div class="telemetry-foot">${c.total_biometric_enrollments} biometric template(s) enrolled</div>
        </div>

        <div class="telemetry-card accent-cyan" onclick="navigateTo('patients')">
          <div class="telemetry-top">
            <span class="telemetry-label">Medical Records</span>
            <span class="badge badge-blue">Encrypted</span>
          </div>
          <div class="telemetry-value">${c.total_medical_records}</div>
          <div class="telemetry-foot">Histories, allergies, meds &amp; surgeries</div>
        </div>

        <div class="telemetry-card accent-amber" onclick="navigateTo('biometric')">
          <div class="telemetry-top">
            <span class="telemetry-label">ID Scans Logged</span>
            <span class="badge badge-amber">Simulation</span>
          </div>
          <div class="telemetry-value">${c.total_identifications}</div>
          <div class="telemetry-foot">${c.total_reports} emergency handover report(s)</div>
        </div>

        <div class="telemetry-card accent-emerald" onclick="navigateTo('hospitals')">
          <div class="telemetry-top">
            <span class="telemetry-label">Linked Hospitals</span>
            <span class="badge badge-green">ED Network</span>
          </div>
          <div class="telemetry-value">${c.total_hospitals}</div>
          <div class="telemetry-foot">Scanner SDK: ${hw.connected ? "Connected" : "Standby (Sim Active)"}</div>
        </div>
      </section>

      <div class="card mb-20">
        <div class="card-header" style="margin-bottom:12px;">
          <div>
            <h3 class="card-title">Platform Telemetry &amp; 6-Agent Pipeline Status</h3>
            <p class="card-subtitle">Deterministic emergency data pipeline — non-diagnostic record summarization.</p>
          </div>
          <span class="badge badge-green">All Subsystems Operational</span>
        </div>

        <div class="agent-strip">
          <div class="agent-pill-card"><div class="agent-pill-num">AGENT 01</div><div class="agent-pill-name">Medical Identity</div></div>
          <div class="agent-pill-card"><div class="agent-pill-num">AGENT 02</div><div class="agent-pill-name">Allergy Alerts</div></div>
          <div class="agent-pill-card"><div class="agent-pill-num">AGENT 03</div><div class="agent-pill-name">Medication History</div></div>
          <div class="agent-pill-card"><div class="agent-pill-num">AGENT 04</div><div class="agent-pill-name">Medical History</div></div>
          <div class="agent-pill-card"><div class="agent-pill-num">AGENT 05</div><div class="agent-pill-name">Emergency Summary</div></div>
          <div class="agent-pill-card"><div class="agent-pill-num">AGENT 06</div><div class="agent-pill-name">Hospital Handover</div></div>
        </div>

        <div class="system-matrix">
          <div class="matrix-node">
            <div class="matrix-node-k">Biometric Engine</div>
            <div class="matrix-node-v" style="color:var(--cyan-600);">Simulation Ready</div>
          </div>
          <div class="matrix-node">
            <div class="matrix-node-k">External Hardware Scanner</div>
            <div class="matrix-node-v" style="color:${hw.connected ? "#059669" : "inherit"};">
              ${hw.connected ? `LIVE — ${escapeHtml(hw.device_name || "Connected")}` : "Standby (Disconnected)"}
            </div>
          </div>
          <div class="matrix-node">
            <div class="matrix-node-k">At-Rest Encryption</div>
            <div class="matrix-node-v">Fernet AES + HMAC</div>
          </div>
          <div class="matrix-node">
            <div class="matrix-node-k">Testing Sandbox</div>
            <div class="matrix-node-v">${AppState.testingModeEnabled ? "Enabled (Isolated)" : "Disabled (Default)"}</div>
          </div>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Recent Registrations</h3>
              <p class="card-subtitle">Latest patient records entered into the vault</p>
            </div>
            <button class="btn btn-outline btn-sm" onclick="navigateTo('patients')">View Directory</button>
          </div>
          ${
            reg.length === 0
              ? `
            <div class="empty-state">
              <h4>No patients registered yet.</h4>
              <p>Zero preloaded records exist. Use Register Patient to enter patient identity and medical history.</p>
              ${canEditPatients() ? `<button class="btn btn-primary btn-sm" onclick="navigateTo('register')">Register First Patient</button>` : ""}
            </div>
          `
              : `
            <div class="table-wrap">
              <table>
                <thead><tr><th>Patient ID</th><th>Name</th><th>Blood</th><th>Status</th></tr></thead>
                <tbody>
                  ${reg
                    .map(
                      (p) => `<tr>
                        <td><code>${escapeHtml(p.patient_uid)}</code></td>
                        <td><a href="#" onclick="openPatientProfileModal(${p.id}); return false;"><strong>${escapeHtml(p.full_name)}</strong></a></td>
                        <td>${escapeHtml(p.blood_group)}</td>
                        <td>${statusBadge(p.record_status)}</td>
                      </tr>`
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
              <h3 class="card-title">Recent Identification Attempts</h3>
              <p class="card-subtitle">Simulated biometric matches &amp; triage lookups</p>
            </div>
            <button class="btn btn-outline btn-sm" onclick="navigateTo('biometric')">Open Scanner</button>
          </div>
          ${
            idents.length === 0
              ? `
            <div class="empty-state">
              <h4>No identification attempts recorded yet.</h4>
              <p>Select any registered patient in Biometric Identification to run a simulated scan and retrieve their emergency profile.</p>
            </div>
          `
              : `
            <div class="table-wrap">
              <table>
                <thead><tr><th>Log ID</th><th>Patient</th><th>Mode</th><th>Status</th></tr></thead>
                <tbody>
                  ${idents
                    .map(
                      (l) => `<tr>
                        <td><code>${escapeHtml(l.log_uid)}</code></td>
                        <td>${escapeHtml(l.patient_name)}</td>
                        <td><span class="badge badge-blue">${escapeHtml(l.scanner_mode)}</span></td>
                        <td>${statusBadge(l.status)}</td>
                      </tr>`
                    )
                    .join("")}
                </tbody>
              </table>
            </div>
          `
          }
        </div>
      </div>
    `;
  } catch (err) {
    container.innerHTML = `<div class="alert-banner red">${escapeHtml(err.message)}</div>`;
  }
}

async function bootstrapApp() {
  if (!AppState.token) {
    window.location.href = "/login.html";
    return;
  }

  try {
    const user = await apiRequest("/api/auth/me");
    AppState.user = user;
    document.getElementById("currentUserName").textContent = user.full_name;
    document.getElementById("currentUserRole").textContent = user.role.replace("_", " ");

    if (!canEditPatients()) {
      const navReg = document.getElementById("navRegister");
      if (navReg) navReg.style.opacity = "0.65";
    }

    document.querySelectorAll("#sidebarNav .nav-item").forEach((btn) => {
      btn.addEventListener("click", () => {
        const view = btn.getAttribute("data-view");
        if (view !== "register") AppState.editingPatientId = null;
        navigateTo(view);
      });
    });

    document.getElementById("mobileMenuBtn").addEventListener("click", () => {
      document.getElementById("sidebar").classList.toggle("mobile-open");
    });

    document.getElementById("modalCloseBtn").addEventListener("click", closeModal);
    document.getElementById("appModal").addEventListener("click", (e) => {
      if (e.target.id === "appModal") closeModal();
    });

    document.getElementById("logoutBtn").addEventListener("click", async () => {
      try {
        await apiRequest("/api/auth/logout", { method: "POST" });
      } catch (_) {}
      localStorage.removeItem("erx_token");
      localStorage.removeItem("erx_user");
      window.location.href = "/login.html";
    });

    initHardwareHotplugListeners();
    refreshLiveScannerStatus();
    navigateTo("dashboard");
  } catch (err) {
    if (err && err.status === 401) {
      localStorage.removeItem("erx_token");
      localStorage.removeItem("erx_user");
      window.location.href = "/login.html";
      return;
    }
    const container = document.getElementById("viewContainer");
    if (container) {
      container.innerHTML = `
        <div class="card">
          <div class="alert-banner amber mb-20">
            <div>
              <strong>Server Connection Notice:</strong> ${escapeHtml((err && err.message) || "Unable to reach the server right now. Cloud free tier may be waking up.")}
            </div>
            <button type="button" class="btn btn-primary btn-sm" onclick="window.location.reload()">Retry</button>
          </div>
        </div>
      `;
    }
  }
}

document.addEventListener("DOMContentLoaded", bootstrapApp);
