/**
 * EmergencyRx Passport — Authentication & Role Quick-Fill (Login Page)
 * Includes Render cold-start / proxy retry handling and safe session verification.
 */

(function initLoginPage() {
  const form = document.getElementById("loginForm");
  const errorBox = document.getElementById("loginError");
  const statusBox = document.getElementById("loginServerStatus");
  const usernameInput = document.getElementById("username");
  const passwordInput = document.getElementById("password");
  const submitBtn = document.getElementById("loginSubmitBtn");

  const defaultDevAccounts = {
    admin: { username: "admin", password: "Admin@EmergencyRx2026" },
    paramedic: { username: "paramedic", password: "Paramedic@EmergencyRx2026" },
    staff: { username: "staff", password: "Staff@EmergencyRx2026" },
  };

  function setStatus(message, level = "blue") {
    if (!statusBox) return;
    statusBox.className = `alert-banner ${level} mb-20`;
    statusBox.style.padding = "10px 12px";
    statusBox.style.fontSize = "0.82rem";
    statusBox.textContent = message;
  }

  function showError(message) {
    if (!errorBox) return;
    errorBox.textContent = message;
    errorBox.style.display = "flex";
  }

  async function parseResponseSafe(res) {
    const ct = (res.headers.get("content-type") || "").toLowerCase();
    if (ct.includes("application/json")) {
      try {
        return await res.json();
      } catch (_) {
        return null;
      }
    }
    try {
      const txt = await res.text();
      return txt ? { rawText: txt } : null;
    } catch (_) {
      return null;
    }
  }

  async function fetchWithWakeupRetry(url, options = {}, maxAttempts = 5) {
    let lastError = null;
    for (let attempt = 1; attempt <= maxAttempts; attempt++) {
      try {
        const res = await fetch(url, { cache: "no-store", ...options });
        if ((res.status === 502 || res.status === 503 || res.status === 504) && attempt < maxAttempts) {
          setStatus(`Cloud server is waking up... retrying (${attempt}/${maxAttempts})`, "amber");
          await new Promise((r) => setTimeout(r, 3000));
          continue;
        }
        return res;
      } catch (err) {
        lastError = err;
        if (attempt < maxAttempts) {
          setStatus(`Connecting to server... attempt ${attempt + 1}/${maxAttempts}`, "amber");
          await new Promise((r) => setTimeout(r, 2500));
        }
      }
    }
    throw lastError || new Error("Unable to reach the EmergencyRx Passport server.");
  }

  async function checkExistingSessionAndServer() {
    const existingToken = localStorage.getItem("erx_token");
    if (existingToken) {
      setStatus("Verifying existing session...", "blue");
      try {
        const meRes = await fetchWithWakeupRetry("/api/auth/me", {
          method: "GET",
          headers: { Authorization: `Bearer ${existingToken}` },
        }, 4);
        if (meRes.ok) {
          const userData = await parseResponseSafe(meRes);
          if (userData && userData.username) {
            localStorage.setItem("erx_user", JSON.stringify(userData));
          }
          window.location.href = "/";
          return;
        }
        if (meRes.status === 401) {
          localStorage.removeItem("erx_token");
          localStorage.removeItem("erx_user");
        }
      } catch (_) {
        // Keep user on login page if session verification could not complete
      }
    }

    try {
      const healthRes = await fetchWithWakeupRetry("/api/health", { method: "GET" }, 4);
      if (healthRes.ok) {
        const healthData = await parseResponseSafe(healthRes);
        const mode = healthData && healthData.db_mode ? healthData.db_mode.toUpperCase() : "READY";
        setStatus(`Server Online (${window.location.host} • ${mode}) — Ready to Sign In`, "blue");
      } else {
        setStatus(`Server responded with HTTP ${healthRes.status}. You may retry sign in.`, "amber");
      }
    } catch (_) {
      setStatus("Cannot reach server at this address. Check if the backend or internet connection is active.", "amber");
    }
  }

  document.querySelectorAll(".role-pill-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const role = btn.getAttribute("data-role");
      const creds = defaultDevAccounts[role];
      if (!creds) return;
      usernameInput.value = creds.username;
      passwordInput.value = creds.password;
      if (errorBox) errorBox.style.display = "none";
      if (submitBtn) submitBtn.focus();
    });
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (errorBox) errorBox.style.display = "none";
    submitBtn.disabled = true;
    submitBtn.textContent = "Authenticating...";

    try {
      const res = await fetchWithWakeupRetry(
        "/api/auth/login",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            username: usernameInput.value.trim(),
            password: passwordInput.value,
          }),
        },
        5
      );
      const data = await parseResponseSafe(res);
      if (!res.ok) {
        if (res.status === 502 || res.status === 503 || res.status === 504) {
          throw new Error("Server is still waking up. Please wait 5 seconds and click Sign In again.");
        }
        const detail = (data && data.detail) || (res.status === 401
          ? "Invalid username or password. You can use the Role Quick-Fill buttons below."
          : `Authentication failed (HTTP ${res.status}).`);
        throw new Error(detail);
      }

      if (!data || !data.access_token) {
        throw new Error("Unexpected response from server while signing in. Please retry.");
      }

      localStorage.setItem("erx_token", data.access_token);
      localStorage.setItem("erx_user", JSON.stringify(data.user));
      window.location.href = "/";
    } catch (err) {
      showError((err && err.message) || "Unable to sign in right now. Please retry.");
      submitBtn.disabled = false;
      submitBtn.textContent = "Sign In to Command Center";
    }
  });

  checkExistingSessionAndServer();
})();
