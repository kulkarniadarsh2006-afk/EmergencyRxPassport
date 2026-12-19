/**
 * EmergencyRx Passport — Login Page Controller
 */
(function initLoginPage() {
  const existingToken = localStorage.getItem("erx_token");
  if (existingToken) {
    window.location.href = "/";
    return;
  }

  const form = document.getElementById("loginForm");
  const errorBox = document.getElementById("loginError");
  const usernameInput = document.getElementById("username");
  const passwordInput = document.getElementById("password");
  const submitBtn = document.getElementById("loginSubmitBtn");

  const defaultDevAccounts = {
    admin: { username: "admin", password: "Admin@EmergencyRx2026" },
    paramedic: { username: "paramedic", password: "Paramedic@EmergencyRx2026" },
    staff: { username: "staff", password: "Staff@EmergencyRx2026" },
  };

  document.querySelectorAll(".role-pill-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const roleKey = btn.getAttribute("data-role");
      const creds = defaultDevAccounts[roleKey];
      if (creds) {
        usernameInput.value = creds.username;
        passwordInput.value = creds.password;
        errorBox.style.display = "none";
      }
    });
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errorBox.style.display = "none";
    submitBtn.disabled = true;
    submitBtn.textContent = "Authenticating...";

    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: usernameInput.value.trim(),
          password: passwordInput.value,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Authentication failed.");
      }

      localStorage.setItem("erx_token", data.access_token);
      localStorage.setItem("erx_user", JSON.stringify(data.user));
      window.location.href = "/";
    } catch (err) {
      errorBox.textContent = err.message;
      errorBox.style.display = "flex";
      submitBtn.disabled = false;
      submitBtn.textContent = "Sign In to EmergencyRx Passport";
    }
  });
})();
