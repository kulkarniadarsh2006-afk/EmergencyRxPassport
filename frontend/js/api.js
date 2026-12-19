/**
 * EmergencyRx Passport — Shared API Client, Auth Guard & UI Utilities
 */
const AppState = {
  token: localStorage.getItem("erx_token") || "",
  user: null,
  currentView: "dashboard",
  activeEmergencyContext: null, // Holds { profile, multi_agent_output, identification_log, is_sandbox_fixture }
  editingPatientId: null,
  testingModeEnabled: false,
};

function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatDate(isoStr) {
  if (!isoStr) return "N/A";
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return isoStr;
  return d.toLocaleString();
}

function showToast(message, isError = false) {
  const container = document.getElementById("toastContainer");
  if (!container) return;
  const el = document.createElement("div");
  el.className = `toast ${isError ? "error" : ""}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

function openModal(title, bodyHtml, footerHtml = "") {
  document.getElementById("modalTitle").textContent = title;
  document.getElementById("modalBody").innerHTML = bodyHtml;
  document.getElementById("modalFooter").innerHTML =
    footerHtml || `<button class="btn btn-outline" onclick="closeModal()">Close</button>`;
  document.getElementById("appModal").classList.add("open");
}

function closeModal() {
  document.getElementById("appModal").classList.remove("open");
}

async function apiRequest(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (!(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  if (AppState.token) {
    headers["Authorization"] = `Bearer ${AppState.token}`;
  }

  const res = await fetch(path, { ...options, headers });
  if (res.status === 401) {
    localStorage.removeItem("erx_token");
    localStorage.removeItem("erx_user");
    window.location.href = "/login.html";
    throw new Error("Session expired or unauthorized.");
  }

  const isJson = (res.headers.get("content-type") || "").includes("application/json");
  const data = isJson ? await res.json() : await res.text();
  if (!res.ok) {
    const detail = (data && data.detail) || "Request failed.";
    throw new Error(detail);
  }
  return data;
}

function statusBadge(status) {
  if (status === "Verified") return `<span class="badge badge-blue">Verified</span>`;
  if (status === "Patient-Reported") return `<span class="badge badge-amber">Patient-Reported</span>`;
  if (status === "Pending Review") return `<span class="badge badge-grey">Pending Review</span>`;
  if (status === "Enrolled") return `<span class="badge badge-green">Enrolled</span>`;
  if (status === "MATCHED") return `<span class="badge badge-green">MATCHED</span>`;
  if (status === "Active") return `<span class="badge badge-green">Active</span>`;
  if (status === "Divert") return `<span class="badge badge-amber">Divert</span>`;
  return `<span class="badge badge-grey">${escapeHtml(status || "Unknown")}</span>`;
}

function bloodBadge(bloodGroup, verified) {
  if (!bloodGroup || bloodGroup === "Unknown") {
    return `<span class="badge badge-grey">Unknown</span>`;
  }
  return verified
    ? `<span class="badge badge-blue">${escapeHtml(bloodGroup)} (Verified)</span>`
    : `<span class="badge badge-amber">${escapeHtml(bloodGroup)} (Reported)</span>`;
}

function canEditPatients() {
  return AppState.user && ["admin", "hospital_staff"].includes(AppState.user.role);
}

function isAdmin() {
  return AppState.user && AppState.user.role === "admin";
}
