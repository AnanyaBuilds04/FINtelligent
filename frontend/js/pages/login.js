import { api, setCsrfToken } from "../api.js";
import { clearFieldErrors, setButtonBusy } from "../ui.js";

const params = new URLSearchParams(window.location.search);
if (params.get("expired") === "1") {
  document.getElementById("session-notice").classList.remove("hidden");
}

const form = document.getElementById("login-form");
const banner = document.getElementById("form-banner");
const btn = document.getElementById("login-btn");

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(form);
  banner.classList.add("hidden");

  const email = form.email.value.trim();
  const password = form.password.value;
  if (!email || !password) {
    banner.textContent = "Please enter both email and password.";
    banner.classList.remove("hidden");
    return;
  }

  setButtonBusy(btn, true, "Signing in...");
  try {
    const res = await api.post("/auth/login", { email, password }, { skipAuthRedirect: true });
    setCsrfToken(res.data.csrf_token);
    window.location.href = "/dashboard";
  } catch (err) {
    banner.textContent = err.message;
    banner.classList.remove("hidden");
  } finally {
    setButtonBusy(btn, false);
  }
});
