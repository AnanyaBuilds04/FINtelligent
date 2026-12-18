import { api, setCsrfToken } from "../api.js";
import { applyFieldErrors, clearFieldErrors, INDIAN_STATES, setButtonBusy, showToast } from "../ui.js";

const stateSelect = document.getElementById("state");
INDIAN_STATES.forEach((st) => {
  const opt = document.createElement("option");
  opt.value = st;
  opt.textContent = st;
  stateSelect.appendChild(opt);
});

const form = document.getElementById("register-form");
const banner = document.getElementById("form-banner");
const submitBtn = document.getElementById("register-btn");

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(form);
  banner.classList.add("hidden");

  const full_name = form.full_name.value.trim();
  const email = form.email.value.trim();
  const state = form.state.value;
  const password = form.password.value;
  const confirm_password = form.confirm_password.value;

  const clientErrors = {};
  if (full_name.length < 2) clientErrors.full_name = "Full name must be at least 2 characters.";
  if (!email.includes("@")) clientErrors.email = "Enter a valid email address.";
  if (password.length < 8) clientErrors.password = "Password must be at least 8 characters.";
  if (password !== confirm_password) clientErrors.confirm_password = "Passwords do not match.";

  if (Object.keys(clientErrors).length) {
    applyFieldErrors(form, clientErrors);
    return;
  }

  setButtonBusy(submitBtn, true, "Creating account...");
  try {
    const res = await api.post(
      "/auth/register",
      { full_name, email, state, password },
      { skipAuthRedirect: true }
    );
    setCsrfToken(res.data.csrf_token);
    showToast("Account created! Redirecting to dashboard...", "success");
    window.location.href = "/dashboard";
  } catch (err) {
    applyFieldErrors(form, err.fields);
    banner.textContent = err.message;
    banner.classList.remove("hidden");
  } finally {
    setButtonBusy(submitBtn, false);
  }
});
