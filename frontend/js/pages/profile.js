import { api } from "../api.js";
import { initShell } from "../shell.js";
import { applyFieldErrors, clearFieldErrors, confirmDialog, INDIAN_STATES, setButtonBusy, showToast } from "../ui.js";

const user = await initShell("profile", "Profile & Settings");

const stateSel = document.getElementById("prof-state");
INDIAN_STATES.forEach((st) => {
  const opt = document.createElement("option");
  opt.value = st;
  opt.textContent = st;
  stateSel.appendChild(opt);
});

const profForm = document.getElementById("profile-form");
profForm.full_name.value = user.full_name || "";
document.getElementById("prof-email").value = user.email || "";
profForm.state.value = user.state || "";

profForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(profForm);
  const btn = document.getElementById("save-profile-btn");
  setButtonBusy(btn, true, "Updating...");
  try {
    const res = await api.put("/auth/profile", {
      full_name: profForm.full_name.value.trim(),
      state: profForm.state.value,
    });
    document.getElementById("topbar-user-name").textContent = res.data.user.full_name;
    showToast("Profile updated.", "success");
  } catch (err) {
    applyFieldErrors(profForm, err.fields);
    showToast(err.message, "error");
  } finally {
    setButtonBusy(btn, false);
  }
});

const pwForm = document.getElementById("password-form");
pwForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(pwForm);
  const btn = document.getElementById("save-pw-btn");
  setButtonBusy(btn, true, "Updating...");
  try {
    await api.put("/auth/password", {
      current_password: pwForm.current_password.value,
      new_password: pwForm.new_password.value,
    });
    pwForm.reset();
    showToast("Password changed successfully.", "success");
  } catch (err) {
    applyFieldErrors(pwForm, err.fields);
    showToast(err.message, "error");
  } finally {
    setButtonBusy(btn, false);
  }
});

const delForm = document.getElementById("delete-account-form");
delForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(delForm);
  const ok = await confirmDialog({
    title: "Delete Account Permanently?",
    message: "This will permanently delete your account and all financial records. This action cannot be undone.",
    confirmText: "Yes, Delete Account",
    danger: true,
  });
  if (!ok) return;

  const btn = document.getElementById("del-acct-btn");
  setButtonBusy(btn, true, "Deleting...");
  try {
    await api.delete("/auth/account", { password: delForm.password.value });
    window.location.href = "/";
  } catch (err) {
    applyFieldErrors(delForm, err.fields);
    showToast(err.message, "error");
  } finally {
    setButtonBusy(btn, false);
  }
});
