/**
 * EmergencyRx Passport — Emergency Blood Finder Module
 *
 * Non-diagnostic blood-bank locator & coordination tracker:
 * - Browser GPS (Geolocation API) + Manual address/city geocoding
 * - Synchronized Time API status
 * - Interactive Leaflet map + distance-sorted blood bank cards
 * - Strict separation between verified location and verified blood stock
 * - Zero fabricated blood banks or inventory
 */

const BloodFinderState = {
  lat: null,
  lon: null,
  locationLabel: "",
  radiusKm: 25,
  nearbyResults: [],
  registeredBanks: [],
  requests: [],
  patients: [],
  hospitals: [],
  activeRequestId: null,
  preselectedPatientId: null,
  mapInstance: null,
  mapMarkersLayer: null,
  lastTimeSync: null,
  clockTimer: null,
  clockOffsetMs: 0,
  clockTimezone: "",
  integrationStatus: null,
  mapProvider: "",
  mapWarning: "",
};

function getBrowserTimeZone() {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Kolkata";
  } catch (_) {
    return "Asia/Kolkata";
  }
}

function formatLiveClockText(nowMs, tzName) {
  const dt = new Date(nowMs);
  try {
    const timeStr = new Intl.DateTimeFormat("en-GB", {
      timeZone: tzName || getBrowserTimeZone(),
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    }).format(dt);
    return `${timeStr} (${tzName || getBrowserTimeZone()})`;
  } catch (_) {
    return `${dt.toTimeString().slice(0, 8)} (Local)`;
  }
}

function startBloodFinderLiveClock(timeRes) {
  if (BloodFinderState.clockTimer) {
    clearInterval(BloodFinderState.clockTimer);
    BloodFinderState.clockTimer = null;
  }
  const tz = (timeRes && timeRes.timezone) || getBrowserTimeZone();
  BloodFinderState.clockTimezone = tz;
  BloodFinderState.clockOffsetMs =
    timeRes && timeRes.epoch_ms ? Number(timeRes.epoch_ms) - Date.now() : 0;

  const updateTick = () => {
    const el = document.getElementById("bfSyncTimeLabel");
    if (!el) {
      if (BloodFinderState.clockTimer) {
        clearInterval(BloodFinderState.clockTimer);
        BloodFinderState.clockTimer = null;
      }
      return;
    }
    el.textContent = formatLiveClockText(Date.now() + BloodFinderState.clockOffsetMs, tz);
  };
  updateTick();
  BloodFinderState.clockTimer = setInterval(updateTick, 1000);
}

function openBloodFinderForPatient(patientId) {
  BloodFinderState.preselectedPatientId = patientId;
  navigateTo("bloodfinder");
}

function bfStatusBadge(status) {
  const map = {
    Pending: "badge-amber",
    "Blood bank contacted": "badge-blue",
    "Availability confirmed": "badge-green",
    "Blood arranged": "badge-green",
    "Request completed": "badge-green",
    "Request cancelled": "badge-grey",
  };
  return `<span class="badge ${map[status] || "badge-grey"}">${escapeHtml(status)}</span>`;
}

function bfPriorityBadge(prio) {
  if (prio === "Critical") return `<span class="badge badge-red">Critical</span>`;
  if (prio === "High") return `<span class="badge badge-amber">High</span>`;
  return `<span class="badge badge-blue">${escapeHtml(prio || "Urgent")}</span>`;
}

async function renderBloodFinderView() {
  const container = document.getElementById("viewContainer");
  container.innerHTML = `<div class="card">Initializing Emergency Blood Finder (GPS, Time Sync &amp; Directory)...</div>`;

  try {
    const tzParam = encodeURIComponent(getBrowserTimeZone());
    const [timeRes, intRes, reqRes, regRes, patRes, hospRes] = await Promise.all([
      apiRequest(`/api/blood-finder/time?tz=${tzParam}`),
      apiRequest("/api/blood-finder/integration-status"),
      apiRequest("/api/blood-finder/requests"),
      apiRequest("/api/blood-finder/blood-banks"),
      apiRequest("/api/patients"),
      apiRequest("/api/hospitals"),
    ]);

    BloodFinderState.lastTimeSync = timeRes;
    BloodFinderState.integrationStatus = intRes;
    BloodFinderState.requests = reqRes.requests || [];
    BloodFinderState.registeredBanks = regRes.blood_banks || [];
    BloodFinderState.patients = patRes.patients || [];
    BloodFinderState.hospitals = hospRes.hospitals || [];
    if (!BloodFinderState.activeRequestId && BloodFinderState.requests.length) {
      BloodFinderState.activeRequestId = BloodFinderState.requests[0].id;
    }
  } catch (err) {
    container.innerHTML = `<div class="alert-banner red">${escapeHtml(err.message)}</div>`;
    return;
  }

  const ts = BloodFinderState.lastTimeSync || {};
  const integ = BloodFinderState.integrationStatus || {};
  const canManageBanks = AppState.user && ["admin", "hospital_staff"].includes(AppState.user.role);

  container.innerHTML = `
    <section class="command-banner" style="margin-bottom:16px;">
      <div>
        <div class="command-eyebrow">EMERGENCY BLOOD COORDINATION // NON-DIAGNOSTIC LOCATOR</div>
        <h2>Emergency Blood Finder</h2>
        <p>
          Live Clock: <strong id="bfSyncTimeLabel">${escapeHtml(ts.time_with_seconds || ts.time_24h || "--:--:--")} (${escapeHtml(ts.timezone || getBrowserTimeZone())})</strong>
          &bull; Source: <span id="bfTimeSourceLabel">${escapeHtml(ts.source || "Live Clock")}</span>
          &bull; Registered DB Banks: <strong id="bfRegCountLabel">${BloodFinderState.registeredBanks.length}</strong>
        </p>
      </div>
      <div style="display:flex; gap:10px; flex-wrap:wrap;">
        <button type="button" class="btn btn-outline" id="bfRefreshTimeBtn">Sync Time</button>
        ${
          canManageBanks
            ? `<button type="button" class="btn btn-primary" id="bfOpenRegisterBankBtn">+ Register Blood Bank</button>`
            : ""
        }
      </div>
    </section>

    <div class="alert-banner amber mb-20">
      <div>
        <strong>CLINICAL SAFETY &amp; INVENTORY NOTICE:</strong> This module locates nearby blood banks and logs phone coordination only.
        It does <strong>not</strong> prescribe blood components, determine transfusion compatibility, or treat unverified directory listings as confirmed stock.
        <div style="font-size:0.78rem; margin-top:4px; opacity:0.9;">
          <strong>Live Inventory Integration (${escapeHtml(integ.provider_name || "e-RaktKosh")}):</strong> ${escapeHtml(integ.onboarding_note || "")}
        </div>
      </div>
      <span class="badge ${integ.configured ? "badge-green" : "badge-amber"}" style="white-space:nowrap;">
        ${integ.configured ? "Live Stock Sync Active" : "Stock Confirmation by Phone"}
      </span>
    </div>

    <div class="grid-2 mb-20" style="align-items:start;">
      <!-- LEFT: A. Emergency Blood Request Form -->
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">A. Emergency Blood Request</h3>
            <p class="card-subtitle">Create a tracked coordination request (blood group shown only if verified)</p>
          </div>
          <span class="badge badge-blue">Coordinator Log</span>
        </div>

        <form id="bfCreateRequestForm" style="display:grid; gap:10px;">
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="bfPatientSelect">Patient ID (Optional — Links Verified Blood Group Only)</label>
            <select class="form-control" id="bfPatientSelect">
              <option value="">-- Unlinked / Unknown Patient --</option>
              ${BloodFinderState.patients
                .map(
                  (p) =>
                    `<option value="${p.id}" ${
                      String(BloodFinderState.preselectedPatientId || "") === String(p.id) ? "selected" : ""
                    }>${escapeHtml(p.patient_uid)} — ${escapeHtml(p.full_name)}</option>`
                )
                .join("")}
            </select>
          </div>

          <div id="bfPatientBloodNotice" style="padding:8px 10px; border-radius:8px; background:var(--bg-subtle); border:1px solid var(--border-soft); font-size:0.82rem;">
            Blood Group: <strong>Unverified / Unknown</strong> (Never guessed automatically; must be confirmed via lab cross-matching).
          </div>

          <div class="grid-2">
            <div class="form-group" style="margin:0;">
              <label class="form-label" for="bfComponentSelect">Required Blood Component *</label>
              <select class="form-control" id="bfComponentSelect" required>
                <option value="Packed red blood cells (PRBC)">Packed red blood cells (PRBC)</option>
                <option value="Whole blood">Whole blood</option>
                <option value="Platelets">Platelets</option>
                <option value="Plasma">Plasma</option>
              </select>
            </div>
            <div class="form-group" style="margin:0;">
              <label class="form-label" for="bfQuantityInput">Required Quantity (Units) *</label>
              <input class="form-control" id="bfQuantityInput" type="number" min="1" max="50" value="2" required />
            </div>
          </div>

          <div class="form-group" style="margin:0;">
            <label class="form-label" for="bfAccidentLocationInput">Accident Location *</label>
            <div style="display:flex; gap:8px; flex-wrap:wrap;">
              <input class="form-control" id="bfAccidentLocationInput" type="text" value="${escapeHtml(BloodFinderState.locationLabel)}" placeholder="Enter accident street, landmark, or city" required style="flex:1; min-width:180px;" />
              <button type="button" class="btn btn-outline btn-sm" id="bfFormGpsBtn">Current Location</button>
              <button type="button" class="btn btn-outline btn-sm" id="bfFormGeocodeBtn">Pin Location</button>
            </div>
            <div id="bfFormCoordsLabel" style="font-size:0.75rem; color:var(--text-muted); margin-top:4px;">
              ${
                BloodFinderState.lat !== null
                  ? `Pinned GPS: ${BloodFinderState.lat.toFixed(5)}, ${BloodFinderState.lon.toFixed(5)}`
                  : "No GPS coordinates pinned yet. Click Use GPS or Pin Location."
              }
            </div>
          </div>

          <div class="grid-2">
            <div class="form-group" style="margin:0;">
              <label class="form-label" for="bfHospitalInput">Requesting Hospital</label>
              <input class="form-control" id="bfHospitalInput" list="bfHospitalDatalist" placeholder="Hospital name (optional)" />
              <datalist id="bfHospitalDatalist">
                ${BloodFinderState.hospitals.map((h) => `<option value="${escapeHtml(h.name)}"></option>`).join("")}
              </datalist>
            </div>
            <div class="form-group" style="margin:0;">
              <label class="form-label" for="bfPrioritySelect">Request Priority *</label>
              <select class="form-control" id="bfPrioritySelect">
                <option value="Critical">Critical (Life-Threatening Trauma)</option>
                <option value="Urgent" selected>Urgent</option>
                <option value="High">High</option>
              </select>
            </div>
          </div>

          <div class="grid-2">
            <div class="form-group" style="margin:0;">
              <label class="form-label" for="bfParamedicInput">Requesting Paramedic / Operator</label>
              <input class="form-control" id="bfParamedicInput" type="text" value="${escapeHtml(AppState.user ? AppState.user.full_name : "")}" required />
            </div>
            <div class="form-group" style="margin:0;">
              <label class="form-label" for="bfRequestNotesInput">Coordination Notes</label>
              <input class="form-control" id="bfRequestNotesInput" type="text" placeholder="Optional ambulance / ward note" />
            </div>
          </div>

          <button type="submit" class="btn btn-primary" id="bfSubmitRequestBtn">Create Emergency Blood Request &amp; Locate Banks</button>
        </form>
      </div>

      <!-- RIGHT: B. Find Nearby Blood Banks (GPS / Manual + Filters + Interactive Map) -->
      <div class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">B. Find Nearest Registered Blood Banks</h3>
            <p class="card-subtitle">Real GPS &amp; map directory lookup sorted strictly by distance</p>
          </div>
          <span class="badge badge-blue" id="bfMapProviderBadge">Ready</span>
        </div>

        <div style="display:grid; gap:10px; margin-bottom:12px;">
          <div style="display:flex; gap:8px; flex-wrap:wrap;">
            <input class="form-control" id="bfSearchLocationInput" type="text" value="${escapeHtml(BloodFinderState.locationLabel)}" placeholder="Enter city, area, or hospital address (e.g. Bengaluru, India)" style="flex:1; min-width:200px;" />
            <button type="button" class="btn btn-primary btn-sm" id="bfFindManualBtn">Search Nearest</button>
            <button type="button" class="btn btn-outline btn-sm" id="bfFindGpsBtn">Current Location</button>
          </div>

          <div style="display:flex; gap:8px; flex-wrap:wrap;">
            <select class="form-control" id="bfRadiusSelect" style="width:120px;">
              <option value="10">Radius: 10 km</option>
              <option value="25" selected>Radius: 25 km</option>
              <option value="50">Radius: 50 km</option>
            </select>
            <input class="form-control" id="bfFilterKeywordInput" type="text" placeholder="Filter results by name or area..." style="flex:1; min-width:150px;" />
            <select class="form-control" id="bfFilterBloodGroupSelect" style="width:130px;">
              <option value="">All Groups</option>
              ${["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].map((bg) => `<option value="${bg}">${bg}</option>`).join("")}
            </select>
          </div>
        </div>

        <div id="bfMapWarningMount"></div>
        <div id="bloodFinderMap" style="height:310px; border-radius:10px; border:1px solid var(--border-soft); background:#eef4fa; z-index:1;"></div>
      </div>
    </div>

    <!-- C & D: Nearest Blood Bank Cards -->
    <div class="card mb-20">
      <div class="card-header">
        <div>
          <h3 class="card-title">C. Nearby Blood Banks &amp; Stock Verification Status</h3>
          <p class="card-subtitle" id="bfResultsSummaryLabel">
            Share GPS location or search an address above to locate the nearest registered blood banks.
          </p>
        </div>
        <span class="badge badge-grey" id="bfResultsCountBadge">0 Found</span>
      </div>
      <div id="bfBankCardsMount">
        <div class="empty-state">
          <h4>No location searched yet.</h4>
          <p>Click <strong>Use My GPS</strong> or enter a real address/city above to retrieve nearest blood banks sorted by distance. Zero fake or sample blood banks are preloaded.</p>
        </div>
      </div>
    </div>

    <!-- E: Emergency Blood Request Tracking & Registered Banks -->
    <div class="card">
      <div class="card-header">
        <div>
          <h3 class="card-title">E. Emergency Blood Request Tracking &amp; Contact Log</h3>
          <p class="card-subtitle">Track contacted blood banks, phone confirmations, and status lifecycle</p>
        </div>
        <span class="badge badge-blue" id="bfRequestsCountBadge">${BloodFinderState.requests.length} Request(s)</span>
      </div>
      <div id="bfRequestsMount">${renderBloodRequestsBoardHtml()}</div>
    </div>
  `;

  initBloodFinderMap();
  startBloodFinderLiveClock(BloodFinderState.lastTimeSync);
  updatePatientBloodGroupNotice();
  bindBloodFinderEvents();
  if (BloodFinderState.lat !== null && BloodFinderState.lon !== null) {
    runNearbyBloodBankSearch(BloodFinderState.lat, BloodFinderState.lon, false);
  }
}

function updatePatientBloodGroupNotice() {
  const sel = document.getElementById("bfPatientSelect");
  const box = document.getElementById("bfPatientBloodNotice");
  if (!sel || !box) return;
  const pid = sel.value;
  if (!pid) {
    box.innerHTML = `Patient Blood Group: <span class="badge badge-grey">Unverified / Unknown</span> — Compatibility must be confirmed by qualified healthcare staff.`;
    return;
  }
  const pat = BloodFinderState.patients.find((p) => String(p.id) === String(pid));
  if (!pat) return;
  if (Number(pat.blood_group_verified) === 1 && pat.blood_group && pat.blood_group !== "Unknown") {
    box.innerHTML = `Recorded &amp; Verified Blood Group: <span class="badge badge-green">${escapeHtml(pat.blood_group)} (Verified)</span> — Final cross-match still required by receiving blood bank.`;
  } else {
    box.innerHTML = `Patient Blood Group: <span class="badge badge-amber">Unverified / Unknown</span> (Recorded value '${escapeHtml(pat.blood_group || "Unknown")}' is unverified and will NOT be assumed for transfusion).`;
  }
}

function initBloodFinderMap() {
  const mapEl = document.getElementById("bloodFinderMap");
  if (!mapEl || typeof L === "undefined") return;
  if (BloodFinderState.mapInstance) {
    BloodFinderState.mapInstance.remove();
    BloodFinderState.mapInstance = null;
  }
  const startLat = BloodFinderState.lat !== null ? BloodFinderState.lat : 20.5937;
  const startLon = BloodFinderState.lon !== null ? BloodFinderState.lon : 78.9629;
  const startZoom = BloodFinderState.lat !== null ? 12 : 4;

  const map = L.map("bloodFinderMap").setView([startLat, startLon], startZoom);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution: "&copy; OpenStreetMap contributors",
  }).addTo(map);

  BloodFinderState.mapInstance = map;
  BloodFinderState.mapMarkersLayer = L.layerGroup().addTo(map);
}

function updateBloodFinderMapMarkers(centerLat, centerLon, banks) {
  const map = BloodFinderState.mapInstance;
  const layer = BloodFinderState.mapMarkersLayer;
  if (!map || !layer || typeof L === "undefined") return;
  layer.clearLayers();

  const bounds = [];
  const originIcon = L.divIcon({
    className: "",
    html: `<div style="width:18px;height:18px;border-radius:50%;background:#0284c7;border:3px solid #ffffff;box-shadow:0 2px 6px rgba(0,0,0,0.4);"></div>`,
    iconSize: [18, 18],
    iconAnchor: [9, 9],
  });
  L.marker([centerLat, centerLon], { icon: originIcon })
    .bindPopup(`<strong>Accident / Search Location</strong><br/>${escapeHtml(BloodFinderState.locationLabel || `${centerLat.toFixed(4)}, ${centerLon.toFixed(4)}`)}`)
    .addTo(layer);
  bounds.push([centerLat, centerLon]);

  banks.forEach((b, idx) => {
    const isReg = b.record_origin === "registered_database";
    const bg = isReg ? "#059669" : "#dc2626";
    const icon = L.divIcon({
      className: "",
      html: `<div style="min-width:24px;height:24px;padding:0 5px;border-radius:12px;background:${bg};color:#fff;font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center;border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.35);">${idx + 1}</div>`,
      iconSize: [24, 24],
      iconAnchor: [12, 12],
    });
    const popupHtml = `
      <div style="min-width:190px;">
        <strong>${escapeHtml(b.name)}</strong><br/>
        <span style="font-size:12px;color:#475569;">${b.distance_km !== null ? `${b.distance_km} km away` : ""}</span><br/>
        <span style="font-size:11px;color:${b.stock_confirmed ? "#047857" : "#b45309"};font-weight:600;">${escapeHtml(b.availability_status)}</span><br/>
        ${b.contact_number ? `<span style="font-size:12px;">Tel: ${escapeHtml(b.contact_number)}</span><br/>` : ""}
        <a href="https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=${centerLat}%2C${centerLon}%3B${b.latitude}%2C${b.longitude}" target="_blank" rel="noopener">Open Directions</a>
      </div>
    `;
    L.marker([b.latitude, b.longitude], { icon }).bindPopup(popupHtml).addTo(layer);
    bounds.push([b.latitude, b.longitude]);
  });

  if (bounds.length > 1) {
    map.fitBounds(bounds, { padding: [28, 28], maxZoom: 14 });
  } else {
    map.setView([centerLat, centerLon], 13);
  }
}

async function runNearbyBloodBankSearch(lat, lon, showNotice = true) {
  const mount = document.getElementById("bfBankCardsMount");
  const radius = Number((document.getElementById("bfRadiusSelect") || {}).value || BloodFinderState.radiusKm || 25);
  const keyword = ((document.getElementById("bfFilterKeywordInput") || {}).value || "").trim();
  const bg = ((document.getElementById("bfFilterBloodGroupSelect") || {}).value || "").trim();

  BloodFinderState.lat = lat;
  BloodFinderState.lon = lon;
  BloodFinderState.radiusKm = radius;

  if (mount) mount.innerHTML = `<div style="padding:16px; color:var(--text-muted);">Searching nearest real blood banks within ${radius} km...</div>`;

  try {
    const params = new URLSearchParams({
      lat: String(lat),
      lon: String(lon),
      radius_km: String(radius),
      q: keyword,
      blood_group: bg,
      include_live_map: "true",
    });
    const res = await apiRequest(`/api/blood-finder/nearby?${params.toString()}`);
    BloodFinderState.nearbyResults = res.blood_banks || [];
    BloodFinderState.mapProvider = res.map_provider || "OpenStreetMap";
    BloodFinderState.mapWarning = res.map_warning || "";

    const badge = document.getElementById("bfMapProviderBadge");
    if (badge) badge.textContent = BloodFinderState.mapProvider;

    const warnMount = document.getElementById("bfMapWarningMount");
    if (warnMount) {
      warnMount.innerHTML = res.map_warning
        ? `<div class="alert-banner amber" style="margin-bottom:10px; padding:8px 12px;">${escapeHtml(res.map_warning)}</div>`
        : "";
    }

    const cntBadge = document.getElementById("bfResultsCountBadge");
    if (cntBadge) {
      cntBadge.className = `badge ${BloodFinderState.nearbyResults.length ? "badge-green" : "badge-grey"}`;
      cntBadge.textContent = `${BloodFinderState.nearbyResults.length} Found`;
    }

    const sumLbl = document.getElementById("bfResultsSummaryLabel");
    if (sumLbl) {
      sumLbl.textContent = `Sorted nearest-first from ${BloodFinderState.locationLabel || `${lat.toFixed(4)}, ${lon.toFixed(4)}`} (${res.registered_count} registered DB, ${res.live_directory_count} live map directory) • Time: ${(res.time_sync && res.time_sync.time_24h) || ""}`;
    }

    renderBloodBankCards();
    updateBloodFinderMapMarkers(lat, lon, BloodFinderState.nearbyResults);
    if (showNotice) {
      showToast(`Found ${BloodFinderState.nearbyResults.length} blood bank(s) within ${radius} km.`);
    }
  } catch (err) {
    if (mount) mount.innerHTML = `<div class="alert-banner red">${escapeHtml(err.message)}</div>`;
  }
}

function renderBloodBankCards() {
  const mount = document.getElementById("bfBankCardsMount");
  if (!mount) return;
  const banks = BloodFinderState.nearbyResults || [];
  if (!banks.length) {
    mount.innerHTML = `
      <div class="empty-state">
        <h4>No blood banks found in this search area.</h4>
        <p>Try increasing the search radius to 50 km, searching a nearby city/landmark, or registering a blood bank directly.</p>
      </div>
    `;
    return;
  }

  mount.innerHTML = `
    <div style="display:grid; gap:12px;">
      ${banks
        .map((b, idx) => {
          const isReg = b.record_origin === "registered_database";
          const telHref = b.contact_number ? `tel:${encodeURIComponent(b.contact_number.split(";")[0].trim())}` : null;
          const dirHref =
            BloodFinderState.lat !== null
              ? `https://www.openstreetmap.org/directions?engine=fossgis_osrm_car&route=${BloodFinderState.lat}%2C${BloodFinderState.lon}%3B${b.latitude}%2C${b.longitude}`
              : `https://www.openstreetmap.org/?mlat=${b.latitude}&mlon=${b.longitude}#map=16/${b.latitude}/${b.longitude}`;
          const stockRows = b.blood_group_stock || [];
          const comps = b.available_components || [];

          return `
            <div style="padding:14px 16px; border:1px solid var(--border-soft); border-radius:12px; background:#ffffff; display:grid; gap:10px;">
              <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:8px;">
                <div>
                  <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
                    <span class="badge badge-blue">#${idx + 1} Nearest</span>
                    <strong style="font-size:1rem; color:var(--navy-900);">${escapeHtml(b.name)}</strong>
                    <span class="badge ${isReg ? "badge-green" : "badge-grey"}">
                      ${isReg ? "Registered in EmergencyRx" : "Live Map Directory"}
                    </span>
                  </div>
                  <div style="font-size:0.83rem; color:var(--text-secondary); margin-top:4px;">
                    ${escapeHtml(b.address)}
                  </div>
                </div>
                <div style="text-align:right;">
                  <div style="font-size:1.05rem; font-weight:800; color:var(--navy-900);">
                    ${b.distance_km !== null && b.distance_km !== undefined ? `${b.distance_km} km` : "Distance N/A"}
                  </div>
                  <span class="badge ${b.stock_confirmed ? "badge-green" : "badge-amber"}" style="margin-top:4px;">
                    ${escapeHtml(b.availability_status || "Availability not verified")}
                  </span>
                </div>
              </div>

              <div style="display:flex; gap:16px; flex-wrap:wrap; font-size:0.82rem; color:var(--text-secondary);">
                <div><strong>Contact:</strong> ${b.contact_number ? escapeHtml(b.contact_number) : `<span style="color:var(--text-muted);">Phone not listed on map</span>`}</div>
                <div><strong>Hours:</strong> ${escapeHtml(b.operating_hours || "Call to confirm")}</div>
                <div><strong>Verification:</strong> ${escapeHtml(b.verification_status || "Unverified")}</div>
                <div><strong>Last Stock Update:</strong> ${b.last_stock_update ? escapeHtml(formatDate(b.last_stock_update)) : "No live inventory timestamp"}</div>
              </div>

              ${
                comps.length || stockRows.length
                  ? `<div style="padding:8px 10px; background:var(--bg-subtle); border-radius:8px; font-size:0.8rem;">
                      ${comps.length ? `<div><strong>Components Reported:</strong> ${comps.map((c) => escapeHtml(c)).join(", ")}</div>` : ""}
                      ${
                        stockRows.length
                          ? `<div style="display:flex; gap:6px; flex-wrap:wrap; margin-top:6px;">
                              ${stockRows
                                .map(
                                  (r) =>
                                    `<span class="badge ${Number(r.is_verified) === 1 ? "badge-green" : "badge-amber"}">${escapeHtml(r.blood_group)} ${escapeHtml(r.component)}: ${r.units_available} unit(s)</span>`
                                )
                                .join("")}
                            </div>`
                          : ""
                      }
                    </div>`
                  : `<div style="font-size:0.78rem; color:var(--text-muted);">
                      Location verified via ${escapeHtml(b.data_source || "directory")}. Live component/blood-group stock is <strong>not verified</strong> — call blood bank directly to confirm units before transport.
                    </div>`
              }

              <div style="display:flex; gap:8px; flex-wrap:wrap;">
                ${
                  telHref
                    ? `<a class="btn btn-primary btn-sm" href="${telHref}">Call Blood Bank</a>`
                    : `<button type="button" class="btn btn-outline btn-sm" disabled title="No phone number listed in map data">No Phone Listed</button>`
                }
                <a class="btn btn-outline btn-sm" href="${dirHref}" target="_blank" rel="noopener">Open Directions</a>
                <button type="button" class="btn btn-outline btn-sm" onclick="openBloodBankDetailsModal(${idx})">View Full Details</button>
                <button type="button" class="btn btn-outline btn-sm" onclick="openLogBankContactModal(${idx})">Log Call / Availability</button>
                ${
                  isReg && AppState.user && ["admin", "hospital_staff"].includes(AppState.user.role)
                    ? `<button type="button" class="btn btn-outline btn-sm" onclick="openUpdateInventoryModal(${b.blood_bank_id})">Update Stock</button>`
                    : ""
                }
              </div>
            </div>
          `;
        })
        .join("")}
    </div>
  `;
}

function renderBloodRequestsBoardHtml() {
  const reqs = BloodFinderState.requests || [];
  if (!reqs.length) {
    return `
      <div class="empty-state">
        <h4>No emergency blood requests created yet.</h4>
        <p>Submit the Emergency Blood Request form above to coordinate blood bank calls and track confirmation statuses.</p>
      </div>
    `;
  }

  return `
    <div style="display:grid; gap:12px;">
      ${reqs
        .map((r) => {
          const isSelected = String(BloodFinderState.activeRequestId) === String(r.id);
          const contacts = r.contacts || [];
          return `
            <div style="padding:14px 16px; border:1px solid ${isSelected ? "var(--cyan-600)" : "var(--border-soft)"}; border-radius:12px; background:${isSelected ? "#f8fcff" : "#ffffff"};">
              <div style="display:flex; justify-content:space-between; align-items:flex-start; flex-wrap:wrap; gap:8px;">
                <div>
                  <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
                    <code>${escapeHtml(r.request_uid)}</code>
                    ${bfPriorityBadge(r.request_priority)}
                    ${bfStatusBadge(r.status)}
                    ${isSelected ? `<span class="badge badge-blue">Active for Contact Logging</span>` : ""}
                  </div>
                  <div style="font-size:0.95rem; font-weight:700; color:var(--navy-900); margin-top:6px;">
                    ${escapeHtml(r.required_quantity)} unit(s) &bull; ${escapeHtml(r.required_component)}
                    ${r.patient_name ? ` for ${escapeHtml(r.patient_name)} (${escapeHtml(r.patient_uid)})` : ""}
                  </div>
                  <div style="font-size:0.82rem; color:var(--text-secondary); margin-top:4px;">
                    Blood Group: <strong>${escapeHtml(r.patient_blood_group)}</strong> (${Number(r.blood_group_verified) === 1 ? "Verified" : "Unverified — Confirm via Lab"}) &bull;
                    Location: ${escapeHtml(r.accident_location)} &bull;
                    Paramedic: ${escapeHtml(r.requesting_paramedic)}
                    ${r.requesting_hospital ? ` &bull; Hospital: ${escapeHtml(r.requesting_hospital)}` : ""}
                  </div>
                </div>
                <div style="display:flex; gap:6px; flex-wrap:wrap;">
                  <button type="button" class="btn btn-outline btn-sm" onclick="selectActiveBloodRequest(${r.id})">${isSelected ? "Selected" : "Select for Calls"}</button>
                  <button type="button" class="btn btn-outline btn-sm" onclick="openRequestStatusModal(${r.id})">Update Status &amp; Timeline</button>
                </div>
              </div>

              ${
                contacts.length
                  ? `<div style="margin-top:10px; padding-top:8px; border-top:1px solid var(--border-soft); font-size:0.8rem;">
                      <strong>Contacted Blood Banks (${contacts.length}):</strong>
                      <div style="display:grid; gap:4px; margin-top:4px;">
                        ${contacts
                          .map(
                            (c) => `<div>
                              <strong>${escapeHtml(c.blood_bank_name)}</strong> (${escapeHtml(c.confirmed_availability)}${c.confirmed_units !== null && c.confirmed_units !== undefined ? `, ${c.confirmed_units} unit(s)` : ""}) &mdash; ${escapeHtml(c.response_summary || "")}
                              <span style="color:var(--text-muted);">(${escapeHtml(formatDate(c.contacted_at))})</span>
                            </div>`
                          )
                          .join("")}
                      </div>
                    </div>`
                  : `<div style="margin-top:8px; font-size:0.78rem; color:var(--text-muted);">No blood banks contacted yet for this request. Use "Log Call / Availability" on any nearby blood bank card above.</div>`
              }
            </div>
          `;
        })
        .join("")}
    </div>
  `;
}

function selectActiveBloodRequest(reqId) {
  BloodFinderState.activeRequestId = reqId;
  const mount = document.getElementById("bfRequestsMount");
  if (mount) mount.innerHTML = renderBloodRequestsBoardHtml();
  showToast("Selected request for blood bank call logging.");
}

function openBloodBankDetailsModal(idx) {
  const b = (BloodFinderState.nearbyResults || [])[idx];
  if (!b) return;
  const stockHtml = (b.blood_group_stock || []).length
    ? b.blood_group_stock
        .map(
          (r) => `<tr>
            <td><strong>${escapeHtml(r.blood_group)}</strong></td>
            <td>${escapeHtml(r.component)}</td>
            <td>${r.units_available} unit(s)</td>
            <td>${Number(r.is_verified) === 1 ? "Verified" : "Unverified"} (${escapeHtml(r.data_source)})</td>
            <td>${escapeHtml(formatDate(r.last_updated_at))}</td>
          </tr>`
        )
        .join("")
    : `<tr><td colspan="5">Availability not verified — no live verified stock feed connected. Call the blood bank directly.</td></tr>`;

  openModal(
    `Blood Bank Details — ${b.name}`,
    `
      <div style="display:grid; gap:10px; font-size:0.88rem;">
        <div><strong>Address:</strong> ${escapeHtml(b.address)}</div>
        <div><strong>Coordinates:</strong> <code>${b.latitude}, ${b.longitude}</code> ${b.distance_km !== null ? `(${b.distance_km} km from accident)` : ""}</div>
        <div><strong>Contact Number:</strong> ${escapeHtml(b.contact_number || "Not listed")} ${b.alternate_contact ? ` / ${escapeHtml(b.alternate_contact)}` : ""}</div>
        <div><strong>Operating Hours:</strong> ${escapeHtml(b.operating_hours || "Call to confirm")}</div>
        <div><strong>Verification Status:</strong> ${escapeHtml(b.verification_status)} &bull; <strong>Source:</strong> ${escapeHtml(b.data_source)}</div>
        <div><strong>Availability Status:</strong> <span class="badge ${b.stock_confirmed ? "badge-green" : "badge-amber"}">${escapeHtml(b.availability_status)}</span></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Group</th><th>Component</th><th>Units</th><th>Verification / Source</th><th>Updated</th></tr></thead>
            <tbody>${stockHtml}</tbody>
          </table>
        </div>
      </div>
    `,
    `<button class="btn btn-outline" onclick="closeModal()">Close</button>`
  );
}

function openLogBankContactModal(idx) {
  const b = (BloodFinderState.nearbyResults || [])[idx];
  if (!b) return;
  if (!BloodFinderState.requests.length) {
    showToast("Create an Emergency Blood Request first before logging blood bank contacts.", true);
    return;
  }
  const activeReq =
    BloodFinderState.requests.find((r) => String(r.id) === String(BloodFinderState.activeRequestId)) ||
    BloodFinderState.requests[0];

  openModal(
    `Log Contact — ${b.name}`,
    `
      <div style="display:grid; gap:10px;">
        <div class="alert-banner blue" style="margin:0;">
          <div>Request: <code>${escapeHtml(activeReq.request_uid)}</code> (${escapeHtml(activeReq.required_quantity)} units ${escapeHtml(activeReq.required_component)})</div>
        </div>
        <div class="form-group" style="margin:0;">
          <label class="form-label" for="bfContactMethod">Contact Method</label>
          <select class="form-control" id="bfContactMethod">
            <option value="Phone Call">Phone Call</option>
            <option value="Radio/Dispatch">Radio/Dispatch</option>
            <option value="Direct API">Direct API</option>
          </select>
        </div>
        <div class="grid-2">
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="bfContactAvailability">Confirmed Availability</label>
            <select class="form-control" id="bfContactAvailability">
              <option value="Pending Confirmation">Pending Confirmation</option>
              <option value="Confirmed">Confirmed</option>
              <option value="Partial">Partial</option>
              <option value="Unavailable">Unavailable</option>
            </select>
          </div>
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="bfContactUnits">Confirmed Units (Optional)</label>
            <input class="form-control" id="bfContactUnits" type="number" min="0" max="100" placeholder="e.g. 2" />
          </div>
        </div>
        <div class="form-group" style="margin:0;">
          <label class="form-label" for="bfContactResponse">Blood Bank Response Summary *</label>
          <textarea class="form-control" id="bfContactResponse" rows="2" placeholder="e.g. Duty technician confirmed 2 PRBC units on hold pending cross-match sample."></textarea>
        </div>
      </div>
    `,
    `
      <button class="btn btn-outline" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" id="bfSaveContactBtn">Save Contact Log</button>
    `
  );

  document.getElementById("bfSaveContactBtn").addEventListener("click", async () => {
    const summary = document.getElementById("bfContactResponse").value.trim();
    if (!summary) {
      showToast("Enter the blood bank response summary.", true);
      return;
    }
    const unitsRaw = document.getElementById("bfContactUnits").value.trim();
    try {
      await apiRequest(`/api/blood-finder/requests/${activeReq.id}/contacts`, {
        method: "POST",
        body: JSON.stringify({
          blood_bank_id: b.blood_bank_id || null,
          external_place_id: b.external_place_id || "",
          blood_bank_name: b.name,
          contact_number: b.contact_number || "",
          distance_km: b.distance_km,
          contact_method: document.getElementById("bfContactMethod").value,
          response_summary: summary,
          confirmed_availability: document.getElementById("bfContactAvailability").value,
          confirmed_units: unitsRaw ? Number(unitsRaw) : null,
        }),
      });
      closeModal();
      showToast("Blood bank contact logged.");
      await refreshRequestsBoard();
    } catch (err) {
      showToast(err.message, true);
    }
  });
}

async function openRequestStatusModal(reqId) {
  try {
    const detail = await apiRequest(`/api/blood-finder/requests/${reqId}`);
    const statuses = [
      "Pending",
      "Blood bank contacted",
      "Availability confirmed",
      "Blood arranged",
      "Request completed",
      "Request cancelled",
    ];
    openModal(
      `Request Timeline — ${detail.request_uid}`,
      `
        <div style="display:grid; gap:12px;">
          <div style="font-size:0.84rem; color:var(--text-secondary);">
            ${escapeHtml(detail.compatibility_disclaimer)}
          </div>
          <div class="grid-2">
            <div class="form-group" style="margin:0;">
              <label class="form-label" for="bfNewStatusSelect">Update Request Status</label>
              <select class="form-control" id="bfNewStatusSelect">
                ${statuses.map((s) => `<option value="${s}" ${detail.status === s ? "selected" : ""}>${s}</option>`).join("")}
              </select>
            </div>
            <div class="form-group" style="margin:0;">
              <label class="form-label" for="bfStatusNoteInput">Update Note</label>
              <input class="form-control" id="bfStatusNoteInput" type="text" placeholder="Optional dispatch / hospital handover note" />
            </div>
          </div>
          <div>
            <strong style="font-size:0.84rem;">Status History</strong>
            <div style="display:grid; gap:6px; margin-top:6px; max-height:200px; overflow:auto;">
              ${(detail.updates || [])
                .map(
                  (u) => `<div style="padding:8px 10px; background:var(--bg-subtle); border-radius:8px; font-size:0.8rem;">
                    <strong>${escapeHtml(u.new_status)}</strong> &bull; ${escapeHtml(u.updated_by_name)} &bull; ${escapeHtml(formatDate(u.created_at))}<br/>
                    <span style="color:var(--text-secondary);">${escapeHtml(u.update_note || "")}</span>
                  </div>`
                )
                .join("")}
            </div>
          </div>
        </div>
      `,
      `
        <button class="btn btn-outline" onclick="closeModal()">Close</button>
        <button class="btn btn-primary" id="bfSaveStatusBtn">Update Status</button>
      `
    );

    document.getElementById("bfSaveStatusBtn").addEventListener("click", async () => {
      try {
        await apiRequest(`/api/blood-finder/requests/${reqId}/status`, {
          method: "PATCH",
          body: JSON.stringify({
            new_status: document.getElementById("bfNewStatusSelect").value,
            update_note: document.getElementById("bfStatusNoteInput").value.trim(),
          }),
        });
        closeModal();
        showToast("Blood request status updated.");
        await refreshRequestsBoard();
      } catch (err) {
        showToast(err.message, true);
      }
    });
  } catch (err) {
    showToast(err.message, true);
  }
}

function openRegisterBloodBankModal() {
  openModal(
    "Register Blood Bank Facility",
    `
      <div style="display:grid; gap:10px;">
        <div class="form-group" style="margin:0;">
          <label class="form-label" for="bbNameInput">Blood Bank Name *</label>
          <input class="form-control" id="bbNameInput" type="text" placeholder="e.g. City Trauma Blood Centre" />
        </div>
        <div class="form-group" style="margin:0;">
          <label class="form-label" for="bbAddressInput">Full Address *</label>
          <div style="display:flex; gap:8px;">
            <input class="form-control" id="bbAddressInput" type="text" placeholder="Street, area, city, state" style="flex:1;" />
            <button type="button" class="btn btn-outline btn-sm" id="bbGeocodeBtn">Lookup GPS</button>
          </div>
        </div>
        <div class="grid-2">
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="bbLatInput">Latitude *</label>
            <input class="form-control" id="bbLatInput" type="number" step="any" placeholder="e.g. 12.9716" />
          </div>
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="bbLonInput">Longitude *</label>
            <input class="form-control" id="bbLonInput" type="number" step="any" placeholder="e.g. 77.5946" />
          </div>
        </div>
        <div class="grid-2">
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="bbPhoneInput">Contact Number *</label>
            <input class="form-control" id="bbPhoneInput" type="text" placeholder="e.g. +91-80-2222-3333" />
          </div>
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="bbHoursInput">Operating Hours</label>
            <input class="form-control" id="bbHoursInput" type="text" value="24/7" />
          </div>
        </div>
        <div class="grid-2">
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="bbVerifSelect">Verification Status</label>
            <select class="form-control" id="bbVerifSelect">
              <option value="Registered">Registered</option>
              <option value="Verified">Verified</option>
              <option value="Pending Verification">Pending Verification</option>
            </select>
          </div>
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="bbLicenseInput">License Number (Optional)</label>
            <input class="form-control" id="bbLicenseInput" type="text" placeholder="CDSCO / State License" />
          </div>
        </div>
      </div>
    `,
    `
      <button class="btn btn-outline" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" id="bbSaveBtn">Register Blood Bank</button>
    `
  );

  document.getElementById("bbGeocodeBtn").addEventListener("click", async () => {
    const addr = document.getElementById("bbAddressInput").value.trim();
    if (!addr) {
      showToast("Enter an address first to look up GPS coordinates.", true);
      return;
    }
    try {
      const geo = await apiRequest(`/api/blood-finder/geocode?q=${encodeURIComponent(addr)}`);
      document.getElementById("bbLatInput").value = geo.latitude;
      document.getElementById("bbLonInput").value = geo.longitude;
      showToast(`GPS coordinates resolved (${geo.provider}).`);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("bbSaveBtn").addEventListener("click", async () => {
    const name = document.getElementById("bbNameInput").value.trim();
    const address = document.getElementById("bbAddressInput").value.trim();
    const lat = Number(document.getElementById("bbLatInput").value);
    const lon = Number(document.getElementById("bbLonInput").value);
    const phone = document.getElementById("bbPhoneInput").value.trim();
    if (!name || !address || Number.isNaN(lat) || Number.isNaN(lon) || !phone) {
      showToast("Name, address, GPS coordinates, and phone number are required.", true);
      return;
    }
    try {
      await apiRequest("/api/blood-finder/blood-banks", {
        method: "POST",
        body: JSON.stringify({
          name,
          address,
          latitude: lat,
          longitude: lon,
          contact_number: phone,
          operating_hours: document.getElementById("bbHoursInput").value.trim() || "24/7",
          verification_status: document.getElementById("bbVerifSelect").value,
          license_number: document.getElementById("bbLicenseInput").value.trim(),
        }),
      });
      closeModal();
      showToast("Blood bank registered.");
      const regRes = await apiRequest("/api/blood-finder/blood-banks");
      BloodFinderState.registeredBanks = regRes.blood_banks || [];
      const lbl = document.getElementById("bfRegCountLabel");
      if (lbl) lbl.textContent = BloodFinderState.registeredBanks.length;
      if (BloodFinderState.lat !== null) {
        await runNearbyBloodBankSearch(BloodFinderState.lat, BloodFinderState.lon, false);
      }
    } catch (err) {
      showToast(err.message, true);
    }
  });
}

function openUpdateInventoryModal(bankId) {
  openModal(
    "Update Verified Blood Inventory",
    `
      <div style="display:grid; gap:10px;">
        <div class="alert-banner amber" style="margin:0;">
          <div>Only record verified counts confirmed directly by the blood bank or authorized sync.</div>
        </div>
        <div class="grid-2">
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="invGroupSelect">Blood Group</label>
            <select class="form-control" id="invGroupSelect">
              ${["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"].map((g) => `<option value="${g}">${g}</option>`).join("")}
            </select>
          </div>
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="invCompSelect">Component</label>
            <select class="form-control" id="invCompSelect">
              <option value="Packed red blood cells (PRBC)">Packed red blood cells (PRBC)</option>
              <option value="Whole blood">Whole blood</option>
              <option value="Platelets">Platelets</option>
              <option value="Plasma">Plasma</option>
            </select>
          </div>
        </div>
        <div class="grid-2">
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="invUnitsInput">Units Available</label>
            <input class="form-control" id="invUnitsInput" type="number" min="0" value="0" />
          </div>
          <div class="form-group" style="margin:0;">
            <label class="form-label" for="invSourceInput">Data Source</label>
            <input class="form-control" id="invSourceInput" type="text" value="Direct Blood Bank Confirmation" />
          </div>
        </div>
        <label style="display:flex; gap:8px; align-items:center; font-size:0.84rem;">
          <input type="checkbox" id="invVerifiedChk" /> Stock verified directly with blood bank officer
        </label>
      </div>
    `,
    `
      <button class="btn btn-outline" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" id="invSaveBtn">Save Stock Update</button>
    `
  );

  document.getElementById("invSaveBtn").addEventListener("click", async () => {
    try {
      await apiRequest(`/api/blood-finder/blood-banks/${bankId}/inventory`, {
        method: "POST",
        body: JSON.stringify({
          items: [
            {
              blood_group: document.getElementById("invGroupSelect").value,
              component: document.getElementById("invCompSelect").value,
              units_available: Number(document.getElementById("invUnitsInput").value || 0),
              is_verified: document.getElementById("invVerifiedChk").checked,
              data_source: document.getElementById("invSourceInput").value.trim() || "Direct Blood Bank Confirmation",
            },
          ],
        }),
      });
      closeModal();
      showToast("Blood bank inventory updated.");
      if (BloodFinderState.lat !== null) {
        await runNearbyBloodBankSearch(BloodFinderState.lat, BloodFinderState.lon, false);
      }
    } catch (err) {
      showToast(err.message, true);
    }
  });
}

async function refreshRequestsBoard() {
  const res = await apiRequest("/api/blood-finder/requests");
  BloodFinderState.requests = res.requests || [];
  const badge = document.getElementById("bfRequestsCountBadge");
  if (badge) badge.textContent = `${BloodFinderState.requests.length} Request(s)`;
  const mount = document.getElementById("bfRequestsMount");
  if (mount) mount.innerHTML = renderBloodRequestsBoardHtml();
}

async function _applyResolvedLocation(lat, lon, sourceLabel, searchBanksAfter, preResolvedLabel = "") {
  BloodFinderState.lat = lat;
  BloodFinderState.lon = lon;
  let display = preResolvedLabel;
  if (!display) {
    try {
      const rev = await apiRequest(`/api/blood-finder/reverse-geocode?lat=${lat}&lon=${lon}`);
      display = rev.display_name || `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
    } catch (_) {
      display = `${lat.toFixed(5)}, ${lon.toFixed(5)}`;
    }
  }
  BloodFinderState.locationLabel = display;
  const accInput = document.getElementById("bfAccidentLocationInput");
  const searchInput = document.getElementById("bfSearchLocationInput");
  const lbl = document.getElementById("bfFormCoordsLabel");
  if (accInput) accInput.value = display;
  if (searchInput) searchInput.value = display;
  if (lbl) lbl.textContent = `Pinned (${sourceLabel}): ${lat.toFixed(5)}, ${lon.toFixed(5)}`;
  if (searchBanksAfter) {
    await runNearbyBloodBankSearch(lat, lon, true);
  } else if (BloodFinderState.mapInstance) {
    updateBloodFinderMapMarkers(lat, lon, BloodFinderState.nearbyResults || []);
  }
}

function _getBrowserPositionPromise(options) {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error("Geolocation unsupported"));
      return;
    }
    navigator.geolocation.getCurrentPosition(resolve, reject, options);
  });
}

async function captureBrowserGpsAndSearch(searchBanksAfter = true) {
  showToast("Detecting laptop / browser current location...");
  try {
    // Tier 1: High-accuracy browser GPS/Wi-Fi
    const pos = await _getBrowserPositionPromise({
      enableHighAccuracy: true,
      timeout: 6000,
      maximumAge: 15000,
    });
    const acc = pos.coords && pos.coords.accuracy ? `±${Math.round(pos.coords.accuracy)} m` : "GPS";
    await _applyResolvedLocation(
      pos.coords.latitude,
      pos.coords.longitude,
      `Browser GPS (${acc})`,
      searchBanksAfter
    );
    return;
  } catch (err1) {
    // Tier 2: Standard accuracy Wi-Fi/OS location if high-accuracy timed out
    if (navigator.geolocation && err1 && err1.code !== 1) {
      try {
        const pos2 = await _getBrowserPositionPromise({
          enableHighAccuracy: false,
          timeout: 6000,
          maximumAge: 60000,
        });
        const acc2 = pos2.coords && pos2.coords.accuracy ? `±${Math.round(pos2.coords.accuracy)} m` : "Wi-Fi";
        await _applyResolvedLocation(
          pos2.coords.latitude,
          pos2.coords.longitude,
          `Device Location (${acc2})`,
          searchBanksAfter
        );
        return;
      } catch (_) {}
    }
  }

  // Tier 3: Network IP geolocation fallback when Windows Location / browser permission is blocked
  try {
    const netLoc = await apiRequest("/api/blood-finder/detect-location");
    showToast("Using live network location (enable browser Location permission for street-level accuracy).");
    await _applyResolvedLocation(
      netLoc.latitude,
      netLoc.longitude,
      netLoc.provider || "Network Location",
      searchBanksAfter,
      netLoc.display_name || ""
    );
  } catch (netErr) {
    showToast(`Could not detect location automatically (${netErr.message}). Please type your address manually.`, true);
  }
}

function bindBloodFinderEvents() {
  const patSel = document.getElementById("bfPatientSelect");
  if (patSel) patSel.addEventListener("change", updatePatientBloodGroupNotice);

  const syncBtn = document.getElementById("bfRefreshTimeBtn");
  if (syncBtn) {
    syncBtn.addEventListener("click", async () => {
      try {
        const ts = await apiRequest(`/api/blood-finder/time?tz=${encodeURIComponent(getBrowserTimeZone())}`);
        BloodFinderState.lastTimeSync = ts;
        startBloodFinderLiveClock(ts);
        const srcEl = document.getElementById("bfTimeSourceLabel");
        if (srcEl) srcEl.textContent = ts.source || "Live Clock";
        showToast(`Live clock synced via ${ts.source}`);
      } catch (err) {
        showToast(err.message, true);
      }
    });
  }

  const regBankBtn = document.getElementById("bfOpenRegisterBankBtn");
  if (regBankBtn) regBankBtn.addEventListener("click", openRegisterBloodBankModal);

  const formGpsBtn = document.getElementById("bfFormGpsBtn");
  if (formGpsBtn) formGpsBtn.addEventListener("click", () => captureBrowserGpsAndSearch(false));

  const findGpsBtn = document.getElementById("bfFindGpsBtn");
  if (findGpsBtn) findGpsBtn.addEventListener("click", () => captureBrowserGpsAndSearch(true));

  const formGeocodeBtn = document.getElementById("bfFormGeocodeBtn");
  if (formGeocodeBtn) {
    formGeocodeBtn.addEventListener("click", async () => {
      const q = document.getElementById("bfAccidentLocationInput").value.trim();
      if (!q) {
        showToast("Enter an accident address or city first.", true);
        return;
      }
      try {
        const geo = await apiRequest(`/api/blood-finder/geocode?q=${encodeURIComponent(q)}`);
        BloodFinderState.lat = geo.latitude;
        BloodFinderState.lon = geo.longitude;
        BloodFinderState.locationLabel = geo.display_name;
        document.getElementById("bfAccidentLocationInput").value = geo.display_name;
        document.getElementById("bfSearchLocationInput").value = geo.display_name;
        document.getElementById("bfFormCoordsLabel").textContent = `Pinned GPS (${geo.provider}): ${geo.latitude.toFixed(5)}, ${geo.longitude.toFixed(5)}`;
        showToast("Accident location pinned.");
      } catch (err) {
        showToast(err.message, true);
      }
    });
  }

  const findManualBtn = document.getElementById("bfFindManualBtn");
  if (findManualBtn) {
    findManualBtn.addEventListener("click", async () => {
      const q = document.getElementById("bfSearchLocationInput").value.trim();
      if (!q) {
        if (BloodFinderState.lat !== null) {
          await runNearbyBloodBankSearch(BloodFinderState.lat, BloodFinderState.lon, true);
          return;
        }
        showToast("Enter a location/city or click Use My GPS.", true);
        return;
      }
      try {
        const geo = await apiRequest(`/api/blood-finder/geocode?q=${encodeURIComponent(q)}`);
        BloodFinderState.locationLabel = geo.display_name;
        await runNearbyBloodBankSearch(geo.latitude, geo.longitude, true);
      } catch (err) {
        showToast(err.message, true);
      }
    });
  }

  const form = document.getElementById("bfCreateRequestForm");
  if (form) {
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const locText = document.getElementById("bfAccidentLocationInput").value.trim();
      if (!locText) {
        showToast("Accident location is required.", true);
        return;
      }
      let lat = BloodFinderState.lat;
      let lon = BloodFinderState.lon;
      if (lat === null || lon === null) {
        try {
          const geo = await apiRequest(`/api/blood-finder/geocode?q=${encodeURIComponent(locText)}`);
          lat = geo.latitude;
          lon = geo.longitude;
          BloodFinderState.lat = lat;
          BloodFinderState.lon = lon;
          BloodFinderState.locationLabel = geo.display_name;
        } catch (_) {}
      }

      const pidVal = document.getElementById("bfPatientSelect").value;
      try {
        const created = await apiRequest("/api/blood-finder/requests", {
          method: "POST",
          body: JSON.stringify({
            patient_id: pidVal ? Number(pidVal) : null,
            required_component: document.getElementById("bfComponentSelect").value,
            required_quantity: Number(document.getElementById("bfQuantityInput").value || 1),
            accident_location: locText,
            accident_latitude: lat,
            accident_longitude: lon,
            requesting_hospital: document.getElementById("bfHospitalInput").value.trim(),
            requesting_paramedic: document.getElementById("bfParamedicInput").value.trim(),
            request_priority: document.getElementById("bfPrioritySelect").value,
            notes: document.getElementById("bfRequestNotesInput").value.trim(),
          }),
        });
        BloodFinderState.activeRequestId = created.id;
        BloodFinderState.preselectedPatientId = null;
        showToast(`Emergency Blood Request ${created.request_uid} created.`);
        await refreshRequestsBoard();
        if (lat !== null && lon !== null) {
          document.getElementById("bfSearchLocationInput").value = BloodFinderState.locationLabel || locText;
          await runNearbyBloodBankSearch(lat, lon, false);
        }
      } catch (err) {
        showToast(err.message, true);
      }
    });
  }
}
