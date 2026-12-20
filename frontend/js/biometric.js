/**
 * EmergencyRx Passport — Biometric Identification Simulation & Hardware Adapter UI
 * Shows ALL registered patients so every registered patient is visible and enrollable here.
 */

async function renderBiometricView() {
  const container = document.getElementById("viewContainer");
  container.innerHTML = `<div class="card">Loading biometric module status...</div>`;

  try {
    const [statusData, allPatientsData] = await Promise.all([
      apiRequest("/api/biometric/status"),
      apiRequest("/api/patients"),
    ]);

    AppState.testingModeEnabled = statusData.testing_mode_enabled;
    const allPatients = allPatientsData.patients || [];
    const enrolledCount = allPatients.filter((p) => p.biometric_enrolled).length;
    const hw = statusData.hardware_sdk;
    const sim = statusData.simulation;
    if (typeof updateLiveScannerIndicator === "function") {
      updateLiveScannerIndicator(hw);
    }

    let selectedPatientId = allPatients.length ? allPatients[0].id : null;

    container.innerHTML = `
      <div class="alert-banner ${hw.connected ? "green" : "blue"} mb-20">
        <div>
          <strong>${hw.connected ? "EXTERNAL HARDWARE CONNECTED:" : "SIMULATION MODE NOTICE:"}</strong>
          ${escapeHtml(hw.connected ? hw.message : sim.message)}
          External hardware SDK status: <strong>${escapeHtml(hw.sdk_name)}</strong> (${hw.connected ? "LIVE" : "Disconnected"}).
          Built-in laptop fingerprint login APIs are intentionally NOT used.
        </div>
        <span class="badge ${hw.connected ? "badge-green" : "badge-blue"}">${hw.connected ? "HARDWARE LIVE" : "Simulation Ready"}</span>
      </div>

      <div class="card mb-20" id="hardwareScannerPanel" style="border-left: 4px solid ${hw.connected ? "#10b981" : "var(--cyan-500)"};">
        <div class="card-header" style="margin-bottom:10px;">
          <div>
            <h2 class="card-title" style="display:flex; align-items:center; gap:8px;">
              <span class="status-dot ${hw.connected ? "live" : "sim"}"></span>
              External Fingerprint Hardware Scanner Connection
            </h2>
            <p class="card-subtitle">
              Connect an external USB / Serial biometric scanner or local Vendor SDK bridge (e.g. RD Service). Connected devices display live across the header bar and dashboard.
            </p>
          </div>
          <span class="badge ${hw.connected ? "badge-green" : "badge-amber"}">
            ${hw.connected ? "CONNECTED — LIVE" : "DISCONNECTED — STANDBY"}
          </span>
        </div>

        ${
          hw.connected
            ? `
          <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(170px, 1fr)); gap:10px; background:#ecfdf5; border:1px solid #a7f3d0; border-radius:10px; padding:12px; margin-bottom:12px; font-size:0.83rem;">
            <div><strong>Device:</strong> ${escapeHtml(hw.device_name || "External Scanner")}</div>
            <div><strong>Transport:</strong> ${escapeHtml(hw.transport || "USB")}</div>
            <div><strong>VID / PID:</strong> ${escapeHtml(hw.vendor_id || "N/A")} / ${escapeHtml(hw.product_id || "N/A")}</div>
            <div><strong>SDK Driver:</strong> ${hw.sdk_driver_verified ? "Verified Active" : "Device Link Only (Sim Match)"}</div>
            <div><strong>Connected At:</strong> ${escapeHtml(formatDate(hw.connected_at))}</div>
          </div>
        `
            : ""
        }

        <div style="display:flex; gap:10px; flex-wrap:wrap; align-items:center;">
          <button type="button" class="btn btn-primary btn-sm" id="connectUsbScannerBtn">
            Connect USB Scanner (WebUSB)
          </button>
          <button type="button" class="btn btn-outline btn-sm" id="connectSerialScannerBtn">
            Connect Serial Sensor (WebSerial)
          </button>
          <div style="display:flex; gap:6px; flex:1; min-width:250px; align-items:center;">
            <input class="form-control" id="hwSdkEndpointInput" type="text" value="${escapeHtml(hw.sdk_endpoint || statusData.configured_sdk_endpoint || "http://127.0.0.1:11100")}" placeholder="Local SDK URL (e.g. http://127.0.0.1:11100)" style="padding:7px 10px; font-size:0.82rem;" />
            <button type="button" class="btn btn-outline btn-sm" id="probeSdkBridgeBtn" style="white-space:nowrap;">
              Probe Local SDK
            </button>
          </div>
          ${
            hw.connected
              ? `<button type="button" class="btn btn-danger btn-sm" id="disconnectScannerBtn">Disconnect Scanner</button>`
              : ""
          }
        </div>
        <div id="hwActionFeedback" style="margin-top:8px; font-size:0.8rem; color:var(--text-secondary);"></div>
      </div>

      <div class="grid-2 mb-20">
        <div class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">Fingerprint Identification Scanner</h2>
              <p class="card-subtitle">
                All registered patients (${allPatients.length}) are shown below (${enrolledCount} biometric-enrolled).
              </p>
            </div>
          </div>

          <div class="scanner-pad" id="scannerPad">
            <div class="fingerprint-ring">
              <svg width="56" height="56" viewBox="0 0 24 24" fill="none" stroke="#2dd4bf" stroke-width="1.6">
                <path d="M12 11c0 3.517-1.009 6.799-2.753 9.571m-3.44-2.04l.054-.09A13.916 13.916 0 0 0 8 11a4 4 0 1 1 8 0c0 1.017-.07 2.019-.203 3m-2.118 6.844A21.88 21.88 0 0 0 15.171 17m3.839 1.132c.645-2.266.99-4.659.99-7.132A8 8 0 0 0 8 4.07M3 15.364c.64-1.319 1-2.8 1-4.364 0-1.457.39-2.823 1.07-4"/>
              </svg>
            </div>
            <div id="captureStatusText" style="font-weight:700; color:var(--navy-900); font-size:1rem;">
              Scanner Ready — Simulation Mode
            </div>
            <div id="captureSubText" style="font-size:0.83rem; color:var(--text-muted); margin-top:4px;">
              ${allPatients.length} registered patient(s) &bull; ${enrolledCount} enrolled template(s)
            </div>
            <div class="progress-bar-track">
              <div class="progress-bar-fill" id="scanProgressBar"></div>
            </div>
          </div>

          <div class="mt-16">
            ${
              allPatients.length > 0
                ? `
              <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:6px; flex-wrap:wrap;">
                <label class="form-label" for="bioPatientSearchInput" style="margin:0;">Select Registered Patient (${allPatients.length})</label>
                <span id="bioFilteredCount" style="font-size:0.75rem; color:var(--text-muted);">Showing ${allPatients.length} patient(s)</span>
              </div>

              <div style="display:flex; gap:8px; margin-bottom:8px; flex-wrap:wrap;">
                <input class="form-control" id="bioPatientSearchInput" type="text" placeholder="Search by name, ERX ID, or blood group..." style="flex:1; min-width:180px;" />
                <select class="form-control" id="bioEnrollFilterSelect" style="width:145px;">
                  <option value="all">All Status</option>
                  <option value="enrolled">Enrolled Only</option>
                  <option value="unenrolled">Not Enrolled</option>
                </select>
              </div>

              <div id="candidateListBox" style="max-height:245px; overflow-y:auto; border:1px solid var(--border-soft); border-radius:10px; background:#ffffff; margin-bottom:12px;">
                ${renderBiometricPatientListRows(allPatients, selectedPatientId)}
              </div>

              <div id="bioSelectedSummary" style="padding:8px 12px; border-radius:8px; background:var(--bg-subtle); border:1px solid var(--border-soft); font-size:0.82rem; margin-bottom:12px;"></div>

              <select class="form-control" id="enrolledPatientSelect" style="display:none;">
                ${allPatients
                  .map(
                    (p) =>
                      `<option value="${p.id}">${escapeHtml(p.full_name)} (${escapeHtml(p.patient_uid)}) — ${
                        p.biometric_enrolled
                          ? `Enrolled: ${escapeHtml(p.biometric_finger_label || "Simulated")}`
                          : "Not Enrolled Yet"
                      }</option>`
                  )
                  .join("")}
              </select>

              <div id="unenrolledNoticeMount"></div>

              <div class="form-group">
                <label class="form-label" for="scanSymptomInput">Paramedic Field Observation / Symptom (Optional Cross-Check)</label>
                <input class="form-control" id="scanSymptomInput" type="text" placeholder="e.g. Chest Pain, Shortness of Breath, Active Bleeding" />
              </div>

              <div class="form-group">
                <label class="form-label" for="scanNotesInput">Incident / Scan Notes (Optional)</label>
                <input class="form-control" id="scanNotesInput" type="text" placeholder="e.g. Highway MVA — unconscious patient intake" />
              </div>

              <button class="btn btn-primary" id="startSimScanBtn" style="width:100%;">
                Start Simulated Fingerprint Scan
              </button>
            `
                : `
              <div class="empty-state">
                <h4>No patients registered yet.</h4>
                <p>
                  Register one or more patients first. Every registered patient will appear here for simulated
                  biometric enrollment and emergency fingerprint identification.
                </p>
                ${
                  canEditPatients()
                    ? `<button class="btn btn-primary" onclick="navigateTo('register')">Register Patient</button>`
                    : `<button class="btn btn-outline" onclick="navigateTo('patients')">View Patient Directory</button>`
                }
              </div>
            `
            }
          </div>

          ${
            AppState.testingModeEnabled
              ? `
            <div class="card mt-16" style="background:var(--alert-amber-bg); border-color:var(--alert-amber-border);">
              <div style="font-weight:700; color:var(--alert-amber-text); font-size:0.88rem; margin-bottom:6px;">
                Optional Testing Sandbox Mode Enabled
              </div>
              <p style="font-size:0.82rem; color:var(--alert-amber-text); margin-bottom:10px;">
                Run an isolated in-memory synthetic test fixture without storing any patient record in the database.
              </p>
              <button class="btn btn-outline btn-sm" id="runSandboxTestBtn">Run Isolated Sandbox Simulation</button>
            </div>
          `
              : ""
          }
        </div>

        <div class="card">
          <div class="card-header">
            <div>
              <h2 class="card-title">Identification Trace &amp; Hardware Layer</h2>
              <p class="card-subtitle">Real-time capture workflow status and extensible vendor SDK architecture.</p>
            </div>
          </div>

          <div id="scanTraceBox" style="background:var(--bg-subtle); border:1px solid var(--border-soft); border-radius:var(--radius-sm); padding:14px; min-height:170px; font-size:0.84rem; font-family:'JetBrains Mono', monospace; color:var(--text-secondary);">
            Awaiting simulated biometric capture...
          </div>

          <div class="form-section-title" style="margin-top:18px;">Biometric Architecture Safeguards</div>
          <ul style="padding-left:18px; font-size:0.84rem; color:var(--text-secondary); display:grid; gap:7px;">
            <li><strong>No Raw Images Stored:</strong> Only protected SHA-256 template hashes &amp; encrypted descriptors are persisted.</li>
            <li><strong>Hardware Adapter Ready:</strong> Vendor USB/Serial SDKs implement <code>BiometricScannerAdapter</code> in <code>biometric/interface.py</code>.</li>
            <li><strong>Explicit Labelling:</strong> Simulation outputs carry persistent <code>SIMULATION</code> mode disclaimers.</li>
          </ul>
        </div>
      </div>

      <div id="biometricEmergencyProfileMount"></div>
    `;

    const selectEl = document.getElementById("enrolledPatientSelect");
    const noticeMount = document.getElementById("unenrolledNoticeMount");
    const listBox = document.getElementById("candidateListBox");
    const searchInput = document.getElementById("bioPatientSearchInput");
    const filterSelect = document.getElementById("bioEnrollFilterSelect");
    const filteredCountEl = document.getElementById("bioFilteredCount");
    const selectedSummaryEl = document.getElementById("bioSelectedSummary");

    const bindListRowClicks = () => {
      if (!listBox) return;
      listBox.querySelectorAll(".bio-list-row").forEach((row) => {
        row.addEventListener("click", () => syncSelectionUI(row.getAttribute("data-pid")));
      });
    };

    const applyPatientListFilter = () => {
      if (!listBox) return;
      const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
      const mode = filterSelect ? filterSelect.value : "all";
      const filtered = allPatients.filter((p) => {
        if (mode === "enrolled" && !p.biometric_enrolled) return false;
        if (mode === "unenrolled" && p.biometric_enrolled) return false;
        if (!q) return true;
        return (
          String(p.full_name || "").toLowerCase().includes(q) ||
          String(p.patient_uid || "").toLowerCase().includes(q) ||
          String(p.blood_group || "").toLowerCase().includes(q)
        );
      });
      listBox.innerHTML = renderBiometricPatientListRows(filtered, selectedPatientId);
      if (filteredCountEl) filteredCountEl.textContent = `Showing ${filtered.length} of ${allPatients.length}`;
      bindListRowClicks();
      if (filtered.length > 0 && !filtered.some((p) => Number(p.id) === Number(selectedPatientId))) {
        syncSelectionUI(filtered[0].id);
      }
    };

    const syncSelectionUI = (pid) => {
      selectedPatientId = Number(pid);
      if (selectEl) selectEl.value = String(selectedPatientId);
      if (listBox) {
        listBox.querySelectorAll(".bio-list-row").forEach((row) => {
          const active = Number(row.getAttribute("data-pid")) === selectedPatientId;
          row.style.background = active ? "#eff6ff" : "#ffffff";
          row.style.borderLeft = active ? "4px solid var(--cyan-600)" : "4px solid transparent";
        });
      }

      const pat = allPatients.find((x) => x.id === selectedPatientId);
      if (selectedSummaryEl && pat) {
        selectedSummaryEl.innerHTML = `
          Selected Patient: <strong>${escapeHtml(pat.full_name)}</strong>
          (<code>${escapeHtml(pat.patient_uid)}</code> &bull; Blood: <strong>${escapeHtml(pat.blood_group)}</strong>)
          &bull; <span class="badge ${pat.biometric_enrolled ? "badge-green" : "badge-amber"}">${
            pat.biometric_enrolled ? "Enrolled" : "Not Enrolled"
          }</span>
        `;
      }
      if (!noticeMount) return;
      if (pat && !pat.biometric_enrolled) {
        noticeMount.innerHTML = `
          <div class="alert-banner amber" style="margin-bottom:14px; flex-direction:column; gap:8px;">
            <div>
              <strong>${escapeHtml(pat.full_name)}</strong> is registered but does not have a biometric template enrolled yet.
              Scanning now will return <code>NO_MATCH</code> unless you enroll their simulated template with consent first.
            </div>
            ${
              canEditPatients()
                ? `<div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
                    <label style="display:flex; align-items:center; gap:6px; font-size:0.8rem; cursor:pointer;">
                      <input type="checkbox" id="quickEnrollConsent" checked />
                      <span>Patient consent confirmed</span>
                    </label>
                    <button type="button" class="btn btn-primary btn-sm" id="quickEnrollBtn">Enroll Simulated Biometric Now</button>
                  </div>`
                : `<span style="font-size:0.78rem;">Ask an Administrator or Hospital Staff member to enroll biometric consent for this patient.</span>`
            }
          </div>
        `;
        const quickBtn = document.getElementById("quickEnrollBtn");
        if (quickBtn) {
          quickBtn.addEventListener("click", async () => {
            const consentBox = document.getElementById("quickEnrollConsent");
            if (!consentBox || !consentBox.checked) {
              showToast("Patient consent must be confirmed before enrollment.", true);
              return;
            }
            quickBtn.disabled = true;
            quickBtn.textContent = "Enrolling...";
            try {
              await apiRequest(`/api/patients/${pat.id}/biometric-enroll`, {
                method: "POST",
                body: JSON.stringify({
                  consent_signed: true,
                  finger_label: "Right Index (Simulated)",
                }),
              });
              showToast(`Enrolled simulated biometric template for ${pat.full_name}.`);
              await renderBiometricView();
            } catch (err) {
              showToast(err.message, true);
              quickBtn.disabled = false;
              quickBtn.textContent = "Enroll Simulated Biometric Now";
            }
          });
        }
      } else {
        noticeMount.innerHTML = "";
      }
    };

    if (allPatients.length > 0) {
      bindListRowClicks();
      if (searchInput) searchInput.addEventListener("input", applyPatientListFilter);
      if (filterSelect) filterSelect.addEventListener("change", applyPatientListFilter);
      if (selectEl) {
        selectEl.addEventListener("change", (e) => syncSelectionUI(e.target.value));
      }
      syncSelectionUI(selectedPatientId);
    }

    const runScan = async (useSandbox) => {
      const pad = document.getElementById("scannerPad");
      const statusText = document.getElementById("captureStatusText");
      const subText = document.getElementById("captureSubText");
      const bar = document.getElementById("scanProgressBar");
      const traceBox = document.getElementById("scanTraceBox");
      const scanBtn = document.getElementById("startSimScanBtn");
      if (scanBtn) scanBtn.disabled = true;

      pad.classList.add("scanning");
      statusText.textContent = "Capturing Simulated Fingerprint...";
      subText.textContent = "Generating protected minutiae token (no raw image saved)";
      bar.style.width = "35%";

      await new Promise((r) => setTimeout(r, 420));
      statusText.textContent = "Matching Against Enrolled Protected Templates...";
      bar.style.width = "75%";
      await new Promise((r) => setTimeout(r, 420));

      try {
        const symptomRaw = document.getElementById("scanSymptomInput")
          ? document.getElementById("scanSymptomInput").value.trim()
          : "";
        const observedSymptoms = symptomRaw
          ? symptomRaw.split(",").map((s) => s.trim()).filter(Boolean)
          : [];
        const targetPid = selectedPatientId || (document.getElementById("enrolledPatientSelect") ? parseInt(document.getElementById("enrolledPatientSelect").value, 10) : null);
        const body = useSandbox
          ? { use_testing_sandbox: true, observed_symptoms: observedSymptoms, notes: "Isolated Testing Sandbox run" }
          : {
              patient_id: targetPid,
              observed_symptoms: observedSymptoms,
              notes: document.getElementById("scanNotesInput").value.trim(),
            };

        const res = await apiRequest("/api/biometric/simulate-identify", {
          method: "POST",
          body: JSON.stringify(body),
        });

        bar.style.width = "100%";
        pad.classList.remove("scanning");

        if (res.match_result && res.match_result.matched) {
          statusText.textContent = useSandbox
            ? "Sandbox Match Complete (Synthetic Fixture)"
            : `Identity Matched — ${res.profile.patient.full_name}`;
          subText.textContent = `${res.match_result.capture_quality}`;
          traceBox.innerHTML = `
            <div class="badge badge-green" style="margin-bottom:8px;">SIMULATED MATCH (${res.match_result.confidence_score}%)</div>
            <ul style="padding-left:18px; display:grid; gap:4px;">
              ${(res.match_result.steps_trace || []).map((s) => `<li>${escapeHtml(s)}</li>`).join("")}
            </ul>
          `;
          AppState.activeEmergencyContext = res;
          const profileMount = document.getElementById("biometricEmergencyProfileMount");
          profileMount.innerHTML = renderEmergencyProfileMarkup(res);
          bindEmergencyProfileActions(res);
          showToast("Simulated identification complete. Emergency profile retrieved.");
          profileMount.scrollIntoView({ behavior: "smooth", block: "start" });
        } else {
          statusText.textContent = "No Matching Template Found";
          subText.textContent = "Selected patient has not completed simulated biometric enrollment.";
          traceBox.innerHTML = `
            <div class="badge badge-red" style="margin-bottom:8px;">NO MATCH</div>
            <ul style="padding-left:18px; display:grid; gap:4px;">
              ${((res.match_result && res.match_result.steps_trace) || []).map((s) => `<li>${escapeHtml(s)}</li>`).join("")}
            </ul>
          `;
          showToast("No enrolled biometric template found for this patient. Enroll them first.", true);
        }
      } catch (err) {
        pad.classList.remove("scanning");
        bar.style.width = "0%";
        statusText.textContent = "Scan Failed";
        subText.textContent = (err && err.message) || "Unable to complete simulated identification.";
        traceBox.innerHTML = `<div class="badge badge-red" style="margin-bottom:8px;">SCAN ERROR</div><div>${escapeHtml((err && err.message) || "Request failed. Please retry.")}</div>`;
        showToast((err && err.message) || "Scan failed.", true);
      } finally {
        if (scanBtn) scanBtn.disabled = false;
      }
    };

    const startBtn = document.getElementById("startSimScanBtn");
    if (startBtn) startBtn.addEventListener("click", () => runScan(false));
    const sandboxBtn = document.getElementById("runSandboxTestBtn");
    if (sandboxBtn) sandboxBtn.addEventListener("click", () => runScan(true));

    const hwFeedback = document.getElementById("hwActionFeedback");
    const usbBtn = document.getElementById("connectUsbScannerBtn");
    if (usbBtn) {
      usbBtn.addEventListener("click", async () => {
        if (!navigator.usb || typeof navigator.usb.requestDevice !== "function") {
          const msg = "WebUSB is not available in this browser context. Use Chrome/Edge over HTTPS or localhost, or use Probe Local SDK.";
          if (hwFeedback) hwFeedback.innerHTML = `<span style="color:#b45309;">${escapeHtml(msg)}</span>`;
          showToast(msg, true);
          return;
        }
        try {
          const device = await navigator.usb.requestDevice({ filters: [] });
          if (!device) return;
          const res = await apiRequest("/api/biometric/hardware/connect", {
            method: "POST",
            body: JSON.stringify({
              device_name: device.productName || device.manufacturerName || "USB Fingerprint Scanner",
              transport: "WebUSB",
              vendor_id: device.vendorId ? `0x${device.vendorId.toString(16).padStart(4, "0")}` : null,
              product_id: device.productId ? `0x${device.productId.toString(16).padStart(4, "0")}` : null,
              serial_number: device.serialNumber || null,
            }),
          });
          if (typeof updateLiveScannerIndicator === "function") updateLiveScannerIndicator(res.hardware_sdk);
          showToast(`External USB scanner connected live: ${res.hardware_sdk.device_name}`);
          renderBiometricView();
        } catch (err) {
          const msg = (err && err.name === "NotFoundError") ? "No external USB scanner was selected in browser device picker." : ((err && err.message) || "USB scanner pairing failed.");
          if (hwFeedback) hwFeedback.textContent = msg;
        }
      });
    }

    const serialBtn = document.getElementById("connectSerialScannerBtn");
    if (serialBtn) {
      serialBtn.addEventListener("click", async () => {
        if (!navigator.serial || typeof navigator.serial.requestPort !== "function") {
          const msg = "WebSerial is not available in this browser. Use Chrome/Edge over HTTPS or localhost, or use Probe Local SDK.";
          if (hwFeedback) hwFeedback.innerHTML = `<span style="color:#b45309;">${escapeHtml(msg)}</span>`;
          showToast(msg, true);
          return;
        }
        try {
          const port = await navigator.serial.requestPort();
          const info = (port && typeof port.getInfo === "function") ? port.getInfo() : {};
          const res = await apiRequest("/api/biometric/hardware/connect", {
            method: "POST",
            body: JSON.stringify({
              device_name: "Serial Optical Fingerprint Sensor",
              transport: "WebSerial",
              vendor_id: info.usbVendorId ? `0x${info.usbVendorId.toString(16).padStart(4, "0")}` : null,
              product_id: info.usbProductId ? `0x${info.usbProductId.toString(16).padStart(4, "0")}` : null,
            }),
          });
          if (typeof updateLiveScannerIndicator === "function") updateLiveScannerIndicator(res.hardware_sdk);
          showToast("External serial fingerprint sensor connected live.");
          renderBiometricView();
        } catch (err) {
          const msg = (err && err.name === "NotFoundError") ? "No serial scanner port selected." : ((err && err.message) || "Serial scanner pairing failed.");
          if (hwFeedback) hwFeedback.textContent = msg;
        }
      });
    }

    const probeBtn = document.getElementById("probeSdkBridgeBtn");
    if (probeBtn) {
      probeBtn.addEventListener("click", async () => {
        const epInput = document.getElementById("hwSdkEndpointInput");
        const endpoint = (epInput ? epInput.value : "").trim();
        if (!endpoint) {
          showToast("Enter a local vendor SDK URL first (e.g. http://127.0.0.1:11100).", true);
          return;
        }
        probeBtn.disabled = true;
        probeBtn.textContent = "Probing...";
        try {
          const res = await apiRequest("/api/biometric/hardware/probe", {
            method: "POST",
            body: JSON.stringify({ sdk_endpoint: endpoint }),
          });
          if (res.connected) {
            if (typeof updateLiveScannerIndicator === "function") updateLiveScannerIndicator(res.hardware_sdk);
            showToast("External vendor biometric SDK bridge connected live!");
            renderBiometricView();
          } else {
            const msg = (res.probe && res.probe.detail) || "External biometric SDK endpoint did not respond.";
            if (hwFeedback) hwFeedback.innerHTML = `<span style="color:#b45309;">${escapeHtml(msg)}</span>`;
            showToast(msg, true);
          }
        } catch (err) {
          if (hwFeedback) hwFeedback.innerHTML = `<span style="color:#dc2626;">${escapeHtml(err.message)}</span>`;
          showToast(err.message, true);
        } finally {
          probeBtn.disabled = false;
          probeBtn.textContent = "Probe Local SDK";
        }
      });
    }

    const disconnectBtn = document.getElementById("disconnectScannerBtn");
    if (disconnectBtn) {
      disconnectBtn.addEventListener("click", async () => {
        try {
          const res = await apiRequest("/api/biometric/hardware/disconnect", { method: "POST" });
          if (typeof updateLiveScannerIndicator === "function") updateLiveScannerIndicator(res.hardware_sdk);
          showToast("External hardware scanner disconnected. Returned to Simulation Mode.");
          renderBiometricView();
        } catch (err) {
          showToast(err.message, true);
        }
      });
    }

    if (AppState.activeEmergencyContext) {
      document.getElementById("biometricEmergencyProfileMount").innerHTML =
        renderEmergencyProfileMarkup(AppState.activeEmergencyContext);
      bindEmergencyProfileActions(AppState.activeEmergencyContext);
    }
  } catch (err) {
    container.innerHTML = `<div class="alert-banner red">${escapeHtml(err.message)}</div>`;
  }
}

function renderBiometricPatientListRows(patients, selectedId) {
  if (!patients || !patients.length) {
    return `<div style="padding:14px; text-align:center; font-size:0.82rem; color:var(--text-muted);">No matching patients found.</div>`;
  }
  return patients
    .map((p) => {
      const isActive = Number(p.id) === Number(selectedId);
      return `
        <button
          type="button"
          class="bio-list-row"
          data-pid="${p.id}"
          style="width:100%; text-align:left; border:none; border-bottom:1px solid var(--border-soft); border-left:4px solid ${
            isActive ? "var(--cyan-600)" : "transparent"
          }; background:${
            isActive ? "#eff6ff" : "#ffffff"
          }; padding:9px 12px; cursor:pointer; display:flex; justify-content:space-between; align-items:center; gap:10px;"
        >
          <div style="min-width:0;">
            <div style="font-weight:700; font-size:0.88rem; color:var(--navy-900); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
              ${escapeHtml(p.full_name)}
            </div>
            <div style="font-size:0.75rem; color:var(--text-muted);">
              <code>${escapeHtml(p.patient_uid)}</code>
              &bull; Age: ${p.age !== null && p.age !== undefined ? escapeHtml(p.age) : "?"}
              &bull; Blood: ${escapeHtml(p.blood_group || "Unknown")}
            </div>
          </div>
          <span class="badge ${p.biometric_enrolled ? "badge-green" : "badge-amber"}" style="flex-shrink:0;">
            ${p.biometric_enrolled ? "Enrolled" : "Not Enrolled"}
          </span>
        </button>
      `;
    })
    .join("");
}
