import { api } from "../api.js";
import { initShell } from "../shell.js";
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

await initShell("budget", "Family Budget Manager");

const monthSel = document.getElementById("bud-month");
const yearSel = document.getElementById("bud-year");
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
  monthSel.appendChild(opt);
});
for (let y = now.getFullYear() - 3; y <= now.getFullYear() + 1; y++) {
  const opt = document.createElement("option");
  opt.value = String(y);
  opt.textContent = String(y);
  if (y === now.getFullYear()) opt.selected = true;
  yearSel.appendChild(opt);
}

document.getElementById("exp_date").value = todayISO();
document.getElementById("inc_date").value = todayISO();

// Tabs
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.remove("hidden");
  });
});

let barChart = null;
let shareChart = null;
let categories = [];

async function loadCategories() {
  const res = await api.get("/budget/categories");
  categories = res.data.categories || [];
  const expCat = document.getElementById("exp_cat");
  const filterCat = document.getElementById("exp-filter-cat");
  expCat.innerHTML = categories.map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join("");
  filterCat.innerHTML = '<option value="">All Categories</option>' +
    categories.map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join("");

  document.getElementById("categories-list").innerHTML = `
    <div class="table-wrap">
      <table class="table">
        <thead><tr><th>Name</th><th>Mapped Bucket</th><th>Type</th><th>Action</th></tr></thead>
        <tbody>
          ${categories.map((c) => `
            <tr>
              <td><strong>${escapeHtml(c.name)}</strong></td>
              <td>${escapeHtml(c.planner_bucket)}</td>
              <td><span class="badge ${c.is_default ? "badge-neutral" : "badge-info"}">${c.is_default ? "Default" : "Custom"}</span></td>
              <td>${c.is_default ? "—" : `<button type="button" class="btn btn-danger btn-sm del-cat" data-id="${c.id}">Delete</button>`}</td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;
  document.querySelectorAll(".del-cat").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const ok = await confirmDialog({ title: "Delete Category?", message: "Delete this custom category?", confirmText: "Delete" });
      if (!ok) return;
      try {
        await api.delete(`/budget/categories/${btn.dataset.id}`);
        showToast("Category deleted.", "success");
        await refreshAll();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  });
}

async function loadBudgetOverview() {
  const res = await api.get(`/budget/allocations?month=${monthSel.value}&year=${yearSel.value}`);
  const d = res.data;

  document.getElementById("bud-period-label").textContent = `${monthNames[d.month - 1]} ${d.year}`;
  document.getElementById("bud-fy-badge").textContent = d.financial_year;
  document.getElementById("bud-income").textContent = formatINR(d.total_income);
  document.getElementById("bud-expenses").textContent = formatINR(d.total_expenses);
  document.getElementById("bud-balance").textContent = formatINR(d.remaining_balance);
  document.getElementById("bud-total-budget").textContent = formatINR(d.total_budgeted);
  document.getElementById("bud-util-meta").textContent =
    d.overall_utilisation_pct !== null ? `${d.overall_utilisation_pct}% of budget spent` : "Set category budgets below";

  const alertsEl = document.getElementById("bud-alerts");
  if (d.alerts?.length) {
    alertsEl.className = "";
    alertsEl.innerHTML = d.alerts
      .map((a) => `<div class="alert ${a.level === "alert" ? "alert-danger" : "alert-warning"}">${escapeHtml(a.message)}</div>`)
      .join("");
  } else {
    alertsEl.className = "hidden";
    alertsEl.innerHTML = "";
  }

  const tbody = document.getElementById("budgets-table-body");
  tbody.innerHTML = d.categories.map((c) => {
    const statusCls = c.alert_level === "alert" ? "badge-danger" : c.alert_level === "warning" ? "badge-warning" : "badge-success";
    const statusText = c.utilisation_pct === null ? "No Limit" : `${c.utilisation_pct}%`;
    return `
      <tr>
        <td><strong>${escapeHtml(c.category_name)}</strong></td>
        <td><input class="form-control budget-input" data-cat="${c.category_id}" type="number" min="0" step="0.01" value="${Number(c.budgeted_amount)}" style="max-width:150px;"></td>
        <td class="money">${formatINR(c.actual_spent)}</td>
        <td class="money">${formatINR(c.remaining_amount)}</td>
        <td><span class="badge ${c.utilisation_pct === null ? "badge-neutral" : statusCls}">${statusText}</span></td>
      </tr>
    `;
  }).join("");

  // Charts
  if (barChart) barChart.destroy();
  barChart = new Chart(document.getElementById("bud-bar-chart"), {
    type: "bar",
    data: {
      labels: d.categories.map((c) => c.category_name),
      datasets: [
        { label: "Budget (₹)", data: d.categories.map((c) => Number(c.budgeted_amount)), backgroundColor: "#efe79c", borderColor: "#c5b95b", borderWidth: 1 },
        { label: "Spent (₹)", data: d.categories.map((c) => Number(c.actual_spent)), backgroundColor: "#202c44" },
      ],
    },
    options: { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true } } },
  });

  const nonZero = d.categories.filter((c) => Number(c.actual_spent) > 0);
  if (shareChart) shareChart.destroy();
  shareChart = new Chart(document.getElementById("bud-share-chart"), {
    type: "doughnut",
    data: {
      labels: nonZero.length ? nonZero.map((c) => c.category_name) : ["No expenses logged"],
      datasets: [{
        data: nonZero.length ? nonZero.map((c) => Number(c.actual_spent)) : [1],
        backgroundColor: nonZero.length ? ["#202c44", "#efe79c", "#475569", "#8e9aaf", "#d6c96e", "#94a3b8", "#334155", "#cbd5e1", "#64748b"] : ["#e5e7eb"],
        borderColor: "#ffffff",
        borderWidth: 2,
      }],
    },
    options: { responsive: true, maintainAspectRatio: false },
  });
}

document.getElementById("save-budgets-btn").addEventListener("click", async () => {
  const btn = document.getElementById("save-budgets-btn");
  const allocations = Array.from(document.querySelectorAll(".budget-input")).map((inp) => ({
    category_id: Number(inp.dataset.cat),
    allocated_amount: inp.value || 0,
  }));
  setButtonBusy(btn, true, "Saving...");
  try {
    await api.put("/budget/allocations", {
      month: Number(monthSel.value),
      year: Number(yearSel.value),
      allocations,
    });
    showToast("Monthly category budgets saved.", "success");
    await loadBudgetOverview();
  } catch (err) {
    showToast(err.message, "error");
  } finally {
    setButtonBusy(btn, false);
  }
});

// Expenses CRUD + Filters
async function loadExpenses() {
  const params = new URLSearchParams({ per_page: "50", sort_by: document.getElementById("exp-sort").value });
  const q = document.getElementById("exp-search").value.trim();
  const cat = document.getElementById("exp-filter-cat").value;
  const start = document.getElementById("exp-start").value;
  const end = document.getElementById("exp-end").value;
  if (q) params.set("search", q);
  if (cat) params.set("category_id", cat);
  if (start) params.set("start_date", start);
  if (end) params.set("end_date", end);

  const res = await api.get(`/budget/expenses?${params.toString()}`);
  const items = res.data.items || [];
  const wrap = document.getElementById("expenses-table-wrap");
  if (!items.length) {
    wrap.innerHTML = '<div class="empty-state">No expense records match the current filter.</div>';
    return;
  }
  wrap.innerHTML = `
    <div class="table-wrap">
      <table class="table">
        <thead><tr><th>Date</th><th>Category</th><th>Description</th><th>Mode</th><th>Amount</th><th>Actions</th></tr></thead>
        <tbody>
          ${items.map((r) => `
            <tr>
              <td>${escapeHtml(r.expense_date)}</td>
              <td><span class="badge badge-neutral">${escapeHtml(r.category_name)}</span></td>
              <td>${escapeHtml(r.description || "—")}</td>
              <td>${escapeHtml(r.payment_mode)}</td>
              <td class="money"><strong>${formatINR(r.amount)}</strong></td>
              <td>
                <button type="button" class="btn btn-secondary btn-sm edit-exp" data-rec='${escapeHtml(JSON.stringify(r))}'>Edit</button>
                <button type="button" class="btn btn-danger btn-sm del-exp" data-id="${r.id}">Delete</button>
              </td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;
  wrap.querySelectorAll(".edit-exp").forEach((b) => {
    b.addEventListener("click", () => {
      const r = JSON.parse(b.dataset.rec);
      document.getElementById("expense_id").value = r.id;
      expForm.category_id.value = r.category_id;
      expForm.amount.value = r.amount;
      expForm.expense_date.value = r.expense_date;
      expForm.payment_mode.value = r.payment_mode;
      expForm.description.value = r.description || "";
      document.getElementById("exp-form-title").textContent = "Edit Expense Entry";
      document.getElementById("cancel-exp-edit").classList.remove("hidden");
    });
  });
  wrap.querySelectorAll(".del-exp").forEach((b) => {
    b.addEventListener("click", async () => {
      const ok = await confirmDialog({ title: "Delete Expense?", message: "Delete this expense record permanently?", confirmText: "Delete" });
      if (!ok) return;
      await api.delete(`/budget/expenses/${b.dataset.id}`);
      showToast("Expense deleted.", "success");
      await refreshAll();
    });
  });
}

const expForm = document.getElementById("expense-form");
document.getElementById("cancel-exp-edit").addEventListener("click", () => {
  expForm.reset();
  document.getElementById("expense_id").value = "";
  document.getElementById("exp_date").value = todayISO();
  document.getElementById("exp-form-title").textContent = "Add Expense Entry";
  document.getElementById("cancel-exp-edit").classList.add("hidden");
});

expForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(expForm);
  const id = document.getElementById("expense_id").value;
  const payload = {
    category_id: Number(expForm.category_id.value),
    amount: expForm.amount.value,
    expense_date: expForm.expense_date.value,
    payment_mode: expForm.payment_mode.value,
    description: expForm.description.value.trim(),
  };
  const btn = document.getElementById("save-exp-btn");
  setButtonBusy(btn, true, "Saving...");
  try {
    if (id) {
      await api.put(`/budget/expenses/${id}`, payload);
      showToast("Expense updated.", "success");
    } else {
      await api.post("/budget/expenses", payload);
      showToast("Expense recorded.", "success");
    }
    document.getElementById("cancel-exp-edit").click();
    await refreshAll();
  } catch (err) {
    applyFieldErrors(expForm, err.fields);
    showToast(err.message, "error");
  } finally {
    setButtonBusy(btn, false);
  }
});

// Income CRUD
async function loadIncome() {
  const params = new URLSearchParams({ per_page: "50", sort_by: document.getElementById("inc-sort").value });
  const q = document.getElementById("inc-search").value.trim();
  if (q) params.set("search", q);

  const res = await api.get(`/budget/income?${params.toString()}`);
  const items = res.data.items || [];
  const wrap = document.getElementById("income-table-wrap");
  if (!items.length) {
    wrap.innerHTML = '<div class="empty-state">No income records yet.</div>';
    return;
  }
  wrap.innerHTML = `
    <div class="table-wrap">
      <table class="table">
        <thead><tr><th>Date</th><th>Source</th><th>Notes</th><th>Amount</th><th>Actions</th></tr></thead>
        <tbody>
          ${items.map((r) => `
            <tr>
              <td>${escapeHtml(r.income_date)}</td>
              <td><strong>${escapeHtml(r.source)}</strong></td>
              <td>${escapeHtml(r.notes || "—")}</td>
              <td class="money"><strong>${formatINR(r.amount)}</strong></td>
              <td>
                <button type="button" class="btn btn-secondary btn-sm edit-inc" data-rec='${escapeHtml(JSON.stringify(r))}'>Edit</button>
                <button type="button" class="btn btn-danger btn-sm del-inc" data-id="${r.id}">Delete</button>
              </td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;
  wrap.querySelectorAll(".edit-inc").forEach((b) => {
    b.addEventListener("click", () => {
      const r = JSON.parse(b.dataset.rec);
      document.getElementById("income_id").value = r.id;
      incForm.source.value = r.source;
      incForm.amount.value = r.amount;
      incForm.income_date.value = r.income_date;
      incForm.notes.value = r.notes || "";
      document.getElementById("cancel-inc-edit").classList.remove("hidden");
    });
  });
  wrap.querySelectorAll(".del-inc").forEach((b) => {
    b.addEventListener("click", async () => {
      const ok = await confirmDialog({ title: "Delete Income?", message: "Delete this income record permanently?", confirmText: "Delete" });
      if (!ok) return;
      await api.delete(`/budget/income/${b.dataset.id}`);
      showToast("Income deleted.", "success");
      await refreshAll();
    });
  });
}

const incForm = document.getElementById("income-form");
document.getElementById("cancel-inc-edit").addEventListener("click", () => {
  incForm.reset();
  document.getElementById("income_id").value = "";
  document.getElementById("inc_date").value = todayISO();
  document.getElementById("cancel-inc-edit").classList.add("hidden");
});

incForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(incForm);
  const id = document.getElementById("income_id").value;
  const payload = {
    source: incForm.source.value.trim(),
    amount: incForm.amount.value,
    income_date: incForm.income_date.value,
    notes: incForm.notes.value.trim(),
  };
  const btn = document.getElementById("save-inc-btn");
  setButtonBusy(btn, true, "Saving...");
  try {
    if (id) {
      await api.put(`/budget/income/${id}`, payload);
      showToast("Income updated.", "success");
    } else {
      await api.post("/budget/income", payload);
      showToast("Income recorded.", "success");
    }
    document.getElementById("cancel-inc-edit").click();
    await refreshAll();
  } catch (err) {
    applyFieldErrors(incForm, err.fields);
    showToast(err.message, "error");
  } finally {
    setButtonBusy(btn, false);
  }
});

// Category form
const catForm = document.getElementById("category-form");
catForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(catForm);
  const btn = document.getElementById("save-cat-btn");
  setButtonBusy(btn, true, "Adding...");
  try {
    await api.post("/budget/categories", {
      name: catForm.name.value.trim(),
      planner_bucket: catForm.planner_bucket.value,
    });
    catForm.reset();
    showToast("Custom category added.", "success");
    await refreshAll();
  } catch (err) {
    applyFieldErrors(catForm, err.fields);
    showToast(err.message, "error");
  } finally {
    setButtonBusy(btn, false);
  }
});

async function refreshAll() {
  await loadCategories();
  await Promise.all([loadBudgetOverview(), loadExpenses(), loadIncome()]);
}

monthSel.addEventListener("change", loadBudgetOverview);
yearSel.addEventListener("change", loadBudgetOverview);
["exp-search", "exp-filter-cat", "exp-start", "exp-end", "exp-sort"].forEach((id) => {
  document.getElementById(id).addEventListener("change", loadExpenses);
});
document.getElementById("exp-search").addEventListener("input", loadExpenses);
document.getElementById("inc-search").addEventListener("input", loadIncome);
document.getElementById("inc-sort").addEventListener("change", loadIncome);

await refreshAll();
