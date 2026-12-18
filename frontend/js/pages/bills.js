import { api } from "../api.js";
import { initShell, refreshRemindersBell } from "../shell.js";
import {
  applyFieldErrors,
  clearFieldErrors,
  confirmDialog,
  escapeHtml,
  formatINR,
  setButtonBusy,
  showToast,
  todayISO,
} from "../ui.js";

await initShell("bills", "Smart Bill & EMI Reminder");

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.remove("hidden");
  });
});

document.getElementById("bill_due").value = todayISO();
document.getElementById("emi_start").value = todayISO();

const billRec = document.getElementById("bill_rec");
billRec.addEventListener("change", () => {
  document.getElementById("custom-days-group").classList.toggle("hidden", billRec.value !== "custom");
});

const calMonth = document.getElementById("cal-month");
const calYear = document.getElementById("cal-year");
const now = new Date();
const monthNames = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December"
];
monthNames.forEach((m, i) => {
  const opt = document.createElement("option");
  opt.value = String(i + 1);
  opt.textContent = m;
  if (i + 1 === now.getMonth() + 1) opt.selected = true;
  calMonth.appendChild(opt);
});
for (let y = now.getFullYear() - 2; y <= now.getFullYear() + 2; y++) {
  const opt = document.createElement("option");
  opt.value = String(y);
  opt.textContent = String(y);
  if (y === now.getFullYear()) opt.selected = true;
  calYear.appendChild(opt);
}

let categories = [];

function statusBadge(item) {
  if (item.status === "Overdue") return '<span class="badge badge-danger">Overdue</span>';
  if (item.status === "Paid") return '<span class="badge badge-success">Paid</span>';
  if (item.urgent_due) return `<span class="badge badge-warning">Due in ${item.days_until_due}d</span>`;
  if (item.due_soon) return `<span class="badge badge-info">Due in ${item.days_until_due}d</span>`;
  return '<span class="badge badge-neutral">Pending</span>';
}

function openMarkPaidModal({ type, id, title, defaultAmount }) {
  const overlay = document.createElement("div");
  overlay.className = "modal-overlay";
  overlay.innerHTML = `
    <div class="modal-card" role="dialog" aria-modal="true">
      <h3 class="card-title">Mark ${type === "bill" ? "Bill" : "EMI"} as Paid</h3>
      <p style="margin:0.35rem 0 1rem; color:var(--color-text-secondary);">${escapeHtml(title)}</p>
      <form id="pay-modal-form">
        <div class="form-group">
          <label class="form-label" for="pay_date">Paid Date</label>
          <input class="form-control" id="pay_date" type="date" value="${todayISO()}" required>
        </div>
        <div class="form-group">
          <label class="form-label" for="pay_amt">Paid Amount (₹)</label>
          <input class="form-control" id="pay_amt" type="number" min="0.01" step="0.01" value="${Number(defaultAmount)}" required>
        </div>
        <div class="form-group">
          <label style="display:flex; gap:0.5rem; align-items:center; font-size:0.88rem; cursor:pointer;">
            <input type="checkbox" id="pay_create_exp">
            <span>Also record this payment in Family Budget expenses (prevents double counting via linked ID)</span>
          </label>
        </div>
        <div class="form-group hidden" id="pay-cat-group">
          <label class="form-label" for="pay_cat">Expense Category</label>
          <select class="form-control" id="pay_cat">
            ${categories.map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join("")}
          </select>
        </div>
        <div class="form-group">
          <label class="form-label" for="pay_notes">Notes (Optional)</label>
          <input class="form-control" id="pay_notes" maxlength="400">
        </div>
        <div style="display:flex; justify-content:flex-end; gap:0.6rem;">
          <button type="button" class="btn btn-secondary" id="pay-cancel">Cancel</button>
          <button type="submit" class="btn btn-accent" id="pay-submit">Confirm Payment</button>
        </div>
      </form>
    </div>
  `;
  document.body.appendChild(overlay);
  const cb = overlay.querySelector("#pay_create_exp");
  cb.addEventListener("change", () => {
    overlay.querySelector("#pay-cat-group").classList.toggle("hidden", !cb.checked);
  });
  overlay.querySelector("#pay-cancel").addEventListener("click", () => overlay.remove());
  overlay.querySelector("#pay-modal-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = overlay.querySelector("#pay-submit");
    setButtonBusy(btn, true, "Recording...");
    try {
      const endpoint = type === "bill" ? `/obligations/bills/${id}/pay` : `/obligations/emis/${id}/pay`;
      await api.post(endpoint, {
        paid_date: overlay.querySelector("#pay_date").value,
        paid_amount: overlay.querySelector("#pay_amt").value,
        create_expense: cb.checked,
        category_id: cb.checked ? Number(overlay.querySelector("#pay_cat").value) : null,
        notes: overlay.querySelector("#pay_notes").value.trim(),
      });
      overlay.remove();
      showToast("Payment recorded and next schedule updated.", "success");
      await refreshAll();
    } catch (err) {
      showToast(err.message, "error");
      setButtonBusy(btn, false);
    }
  });
}

async function loadOverview() {
  const res = await api.get("/obligations/overview");
  const d = res.data;

  document.getElementById("ob-total-monthly").textContent = formatINR(d.total_monthly_obligations);
  document.getElementById("ob-overdue-count").textContent = String(d.counts.overdue);
  document.getElementById("ob-3d-count").textContent = String(d.counts.due_within_3_days);
  document.getElementById("ob-7d-count").textContent = String(d.counts.due_within_7_days);

  const renderShortList = (items, emptyMsg) => {
    if (!items.length) return `<div class="empty-state">${escapeHtml(emptyMsg)}</div>`;
    return `<div class="table-wrap"><table class="table">
      <thead><tr><th>Item</th><th>Due Date</th><th>Amount</th><th>Status</th><th>Action</th></tr></thead>
      <tbody>${items.map((it) => {
        const title = it.title || it.lender_name;
        const due = it.due_date || it.next_due_date;
        const amt = it.amount || it.emi_amount;
        return `<tr>
          <td><strong>${escapeHtml(title)}</strong><div style="font-size:0.75rem; color:var(--color-text-muted);">${escapeHtml(it.obligation_type.toUpperCase())}</div></td>
          <td>${escapeHtml(due)}</td>
          <td class="money">${formatINR(amt)}</td>
          <td>${statusBadge(it)}</td>
          <td><button type="button" class="btn btn-accent btn-sm mark-paid-btn" data-type="${it.obligation_type}" data-id="${it.id}" data-title="${escapeHtml(title)}" data-amt="${amt}">Mark Paid</button></td>
        </tr>`;
      }).join("")}</tbody></table></div>`;
  };

  document.getElementById("overdue-list").innerHTML = renderShortList(d.overdue || [], "No overdue obligations.");
  document.getElementById("upcoming-list").innerHTML = renderShortList(d.upcoming || [], "No obligations due in the next 30 days.");

  const allBills = d.bills || [];
  const billsEl = document.getElementById("all-bills-list");
  if (!allBills.length) {
    billsEl.innerHTML = '<div class="empty-state">No bills added yet.</div>';
  } else {
    billsEl.innerHTML = `<div class="table-wrap"><table class="table">
      <thead><tr><th>Title</th><th>Type</th><th>Due Date</th><th>Recurrence</th><th>Amount</th><th>Status</th><th>Actions</th></tr></thead>
      <tbody>${allBills.map((b) => `
        <tr>
          <td><strong>${escapeHtml(b.title)}</strong></td>
          <td>${escapeHtml(b.bill_type)}</td>
          <td>${escapeHtml(b.due_date)}</td>
          <td>${escapeHtml(b.recurrence_type)}</td>
          <td class="money">${formatINR(b.amount)}</td>
          <td>${statusBadge(b)}</td>
          <td style="white-space:nowrap;">
            ${b.status !== "Paid" ? `<button type="button" class="btn btn-accent btn-sm mark-paid-btn" data-type="bill" data-id="${b.id}" data-title="${escapeHtml(b.title)}" data-amt="${b.amount}">Pay</button>` : ""}
            <button type="button" class="btn btn-secondary btn-sm edit-bill" data-bill='${escapeHtml(JSON.stringify(b))}'>Edit</button>
            <button type="button" class="btn btn-danger btn-sm del-bill" data-id="${b.id}">Delete</button>
          </td>
        </tr>
      `).join("")}</tbody></table></div>`;
  }

  const emis = d.emis || [];
  const emisEl = document.getElementById("emis-list");
  if (!emis.length) {
    emisEl.innerHTML = '<div class="empty-state">No loan EMIs added yet.</div>';
  } else {
    emisEl.innerHTML = `<div class="table-wrap"><table class="table">
      <thead><tr><th>Lender</th><th>Principal / Rate</th><th>Next Due</th><th>Remaining</th><th>EMI Amount</th><th>Status</th><th>Actions</th></tr></thead>
      <tbody>${emis.map((e) => `
        <tr>
          <td><strong>${escapeHtml(e.lender_name)}</strong><div style="font-size:0.75rem; color:var(--color-text-muted);">${escapeHtml(e.loan_name || "")}</div></td>
          <td class="money">${formatINR(e.principal_amount)} @ ${e.interest_rate}%</td>
          <td>${escapeHtml(e.next_due_date)} (Day ${e.due_day})</td>
          <td>${e.remaining_instalments} / ${e.tenure_months}</td>
          <td class="money"><strong>${formatINR(e.emi_amount)}</strong></td>
          <td>${statusBadge(e)}</td>
          <td style="white-space:nowrap;">
            ${e.status !== "Paid" ? `<button type="button" class="btn btn-accent btn-sm mark-paid-btn" data-type="emi" data-id="${e.id}" data-title="${escapeHtml(e.lender_name)}" data-amt="${e.emi_amount}">Pay</button>` : ""}
            <button type="button" class="btn btn-secondary btn-sm edit-emi" data-emi='${escapeHtml(JSON.stringify(e))}'>Edit</button>
            <button type="button" class="btn btn-danger btn-sm del-emi" data-id="${e.id}">Delete</button>
          </td>
        </tr>
      `).join("")}</tbody></table></div>`;
  }

  document.querySelectorAll(".mark-paid-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      openMarkPaidModal({
        type: btn.dataset.type,
        id: btn.dataset.id,
        title: btn.dataset.title,
        defaultAmount: btn.dataset.amt,
      });
    });
  });

  document.querySelectorAll(".edit-bill").forEach((btn) => {
    btn.addEventListener("click", () => {
      const b = JSON.parse(btn.dataset.bill);
      document.getElementById("bill_id").value = b.id;
      billForm.title.value = b.title;
      billForm.bill_type.value = b.bill_type;
      billForm.amount.value = b.amount;
      billForm.due_date.value = b.due_date;
      billForm.recurrence_type.value = b.recurrence_type;
      document.getElementById("custom-days-group").classList.toggle("hidden", b.recurrence_type !== "custom");
      billForm.recurrence_interval_days.value = b.recurrence_interval_days || "";
      billForm.notes.value = b.notes || "";
      document.getElementById("cancel-bill-edit").classList.remove("hidden");
    });
  });

  document.querySelectorAll(".del-bill").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const ok = await confirmDialog({ title: "Delete Bill?", message: "Delete this bill permanently?", confirmText: "Delete" });
      if (!ok) return;
      await api.delete(`/obligations/bills/${btn.dataset.id}`);
      showToast("Bill deleted.", "success");
      await refreshAll();
    });
  });

  document.querySelectorAll(".edit-emi").forEach((btn) => {
    btn.addEventListener("click", () => {
      const e = JSON.parse(btn.dataset.emi);
      document.getElementById("emi_id").value = e.id;
      emiForm.lender_name.value = e.lender_name;
      emiForm.loan_name.value = e.loan_name || "";
      emiForm.principal_amount.value = e.principal_amount;
      emiForm.interest_rate.value = e.interest_rate;
      emiForm.tenure_months.value = e.tenure_months;
      emiForm.emi_amount.value = e.emi_amount;
      emiForm.start_date.value = e.start_date;
      emiForm.due_day.value = e.due_day;
      emiForm.remaining_instalments.value = e.remaining_instalments;
      document.getElementById("cancel-emi-edit").classList.remove("hidden");
    });
  });

  document.querySelectorAll(".del-emi").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const ok = await confirmDialog({ title: "Delete EMI?", message: "Delete this EMI record permanently?", confirmText: "Delete" });
      if (!ok) return;
      await api.delete(`/obligations/emis/${btn.dataset.id}`);
      showToast("EMI deleted.", "success");
      await refreshAll();
    });
  });
}

const billForm = document.getElementById("bill-form");
document.getElementById("cancel-bill-edit").addEventListener("click", () => {
  billForm.reset();
  document.getElementById("bill_id").value = "";
  document.getElementById("bill_due").value = todayISO();
  document.getElementById("custom-days-group").classList.add("hidden");
  document.getElementById("cancel-bill-edit").classList.add("hidden");
});

billForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(billForm);
  const id = document.getElementById("bill_id").value;
  const payload = {
    title: billForm.title.value.trim(),
    bill_type: billForm.bill_type.value,
    amount: billForm.amount.value,
    due_date: billForm.due_date.value,
    recurrence_type: billForm.recurrence_type.value,
    recurrence_interval_days: billForm.recurrence_type.value === "custom" ? billForm.recurrence_interval_days.value : null,
    notes: billForm.notes.value.trim(),
  };
  const btn = document.getElementById("save-bill-btn");
  setButtonBusy(btn, true, "Saving...");
  try {
    if (id) {
      await api.put(`/obligations/bills/${id}`, payload);
      showToast("Bill updated.", "success");
    } else {
      await api.post("/obligations/bills", payload);
      showToast("Bill saved.", "success");
    }
    document.getElementById("cancel-bill-edit").click();
    await refreshAll();
  } catch (err) {
    applyFieldErrors(billForm, err.fields);
    showToast(err.message, "error");
  } finally {
    setButtonBusy(btn, false);
  }
});

const emiForm = document.getElementById("emi-form");
document.getElementById("cancel-emi-edit").addEventListener("click", () => {
  emiForm.reset();
  document.getElementById("emi_id").value = "";
  document.getElementById("emi_start").value = todayISO();
  document.getElementById("emi_due_day").value = "5";
  document.getElementById("cancel-emi-edit").classList.add("hidden");
});

emiForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(emiForm);
  const id = document.getElementById("emi_id").value;
  const payload = {
    lender_name: emiForm.lender_name.value.trim(),
    loan_name: emiForm.loan_name.value.trim(),
    principal_amount: emiForm.principal_amount.value,
    interest_rate: emiForm.interest_rate.value,
    tenure_months: emiForm.tenure_months.value,
    emi_amount: emiForm.emi_amount.value,
    start_date: emiForm.start_date.value,
    due_day: emiForm.due_day.value,
    remaining_instalments: emiForm.remaining_instalments.value,
  };
  const btn = document.getElementById("save-emi-btn");
  setButtonBusy(btn, true, "Saving...");
  try {
    if (id) {
      await api.put(`/obligations/emis/${id}`, payload);
      showToast("EMI updated.", "success");
    } else {
      await api.post("/obligations/emis", payload);
      showToast("EMI added.", "success");
    }
    document.getElementById("cancel-emi-edit").click();
    await refreshAll();
  } catch (err) {
    applyFieldErrors(emiForm, err.fields);
    showToast(err.message, "error");
  } finally {
    setButtonBusy(btn, false);
  }
});

async function loadCalendar() {
  const m = Number(calMonth.value);
  const y = Number(calYear.value);
  const res = await api.get(`/obligations/calendar?month=${m}&year=${y}`);
  const events = res.data.events || [];
  const byDay = {};
  events.forEach((ev) => {
    const day = Number(ev.date.split("-")[2]);
    if (!byDay[day]) byDay[day] = [];
    byDay[day].push(ev);
  });

  const firstWeekday = new Date(y, m - 1, 1).getDay();
  const totalDays = new Date(y, m, 0).getDate();
  const heads = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    .map((h) => `<div class="cal-head">${h}</div>`)
    .join("");

  let cells = "";
  for (let i = 0; i < firstWeekday; i++) {
    cells += '<div class="cal-cell empty"></div>';
  }
  for (let d = 1; d <= totalDays; d++) {
    const dayEvents = (byDay[d] || [])
      .map((ev) => {
        const cls = ev.status === "Overdue" ? "badge-danger" : ev.status === "Paid" ? "badge-success" : "badge-info";
        return `<span class="cal-pill ${cls}" title="${escapeHtml(ev.title)} (${formatINR(ev.amount)})">${escapeHtml(ev.title)}</span>`;
      })
      .join("");
    cells += `<div class="cal-cell"><div class="cal-day">${d}</div>${dayEvents}</div>`;
  }

  document.getElementById("calendar-grid-wrap").innerHTML = `<div class="calendar-grid">${heads}${cells}</div>`;
}

async function loadHistory() {
  const res = await api.get("/obligations/history?per_page=50");
  const hist = res.data.history || [];
  const wrap = document.getElementById("payment-history-wrap");
  if (!hist.length) {
    wrap.innerHTML = '<div class="empty-state">No recorded bill or EMI payments yet.</div>';
    return;
  }
  wrap.innerHTML = `<div class="table-wrap"><table class="table">
    <thead><tr><th>Paid Date</th><th>Type</th><th>Title</th><th>Amount</th><th>Linked Expense</th><th>Notes</th></tr></thead>
    <tbody>${hist.map((h) => `
      <tr>
        <td>${escapeHtml(h.paid_date)}</td>
        <td><span class="badge badge-neutral">${escapeHtml(h.obligation_type.toUpperCase())}</span></td>
        <td><strong>${escapeHtml(h.title)}</strong></td>
        <td class="money">${formatINR(h.paid_amount)}</td>
        <td>${h.linked_expense_id ? '<span class="badge badge-success">Linked</span>' : "—"}</td>
        <td>${escapeHtml(h.notes || "—")}</td>
      </tr>
    `).join("")}</tbody></table></div>`;
}

async function refreshAll() {
  const catRes = await api.get("/budget/categories");
  categories = catRes.data.categories || [];
  await Promise.all([loadOverview(), loadCalendar(), loadHistory(), refreshRemindersBell()]);
}

calMonth.addEventListener("change", loadCalendar);
calYear.addEventListener("change", loadCalendar);
await refreshAll();
