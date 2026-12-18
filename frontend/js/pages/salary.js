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
} from "../ui.js";

await initShell("salary", "Smart Salary Planner");

const monthSel = document.getElementById("sal-month");
const yearSel = document.getElementById("sal-year");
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

let recommendedBuckets = [];
let donutChart = null;
const salaryInput = document.getElementById("monthly_salary");
const bucketsContainer = document.getElementById("buckets-container");
const form = document.getElementById("salary-plan-form");

async function loadRecommended() {
  const res = await api.get("/salary/recommended");
  recommendedBuckets = res.data.buckets;
  renderBucketInputs();
}

function renderBucketInputs(existingItems = null) {
  const itemMap = {};
  if (existingItems) {
    existingItems.forEach((it) => {
      itemMap[it.bucket_key] = Number(it.percentage);
    });
  }

  bucketsContainer.innerHTML = recommendedBuckets
    .map((b) => {
      const pct = existingItems ? itemMap[b.bucket_key] ?? 0 : Number(b.suggested_pct);
      return `
        <div class="stat-tile" style="padding:0.85rem 1rem;">
          <label class="form-label" for="pct_${b.bucket_key}">${escapeHtml(b.bucket_label)}</label>
          <div style="font-size:0.76rem; color:var(--color-text-muted); margin-bottom:0.4rem;">${escapeHtml(b.description)}</div>
          <div style="display:flex; gap:0.5rem; align-items:center;">
            <input class="form-control bucket-pct-input" data-bucket="${b.bucket_key}" id="pct_${b.bucket_key}" name="${b.bucket_key}" type="number" min="0" max="100" step="0.01" value="${pct.toFixed(2)}" style="max-width:120px;">
            <span>%</span>
            <strong class="money" id="amt_${b.bucket_key}" style="margin-left:auto; color:var(--color-primary);">₹0.00</strong>
          </div>
          <span class="field-error" data-error-for="${b.bucket_key}"></span>
        </div>
      `;
    })
    .join("");

  bucketsContainer.querySelectorAll(".bucket-pct-input").forEach((inp) => {
    inp.addEventListener("input", recalculateLive);
  });
  recalculateLive();
}

function recalculateLive() {
  const salary = Math.max(0, Number(salaryInput.value || 0));
  let totalPct = 0;
  const labels = [];
  const amounts = [];

  recommendedBuckets.forEach((b) => {
    const inp = document.getElementById(`pct_${b.bucket_key}`);
    const pct = Math.max(0, Number(inp?.value || 0));
    totalPct += pct;
    const rupee = (salary * pct) / 100;
    const amtEl = document.getElementById(`amt_${b.bucket_key}`);
    if (amtEl) amtEl.textContent = formatINR(rupee);
    labels.push(b.bucket_label);
    amounts.push(Number(rupee.toFixed(2)));
  });

  const roundedTotal = Math.round(totalPct * 100) / 100;
  const remaining = Math.round((100 - roundedTotal) * 100) / 100;
  const totalEl = document.getElementById("pct-total-display");
  const remEl = document.getElementById("pct-remaining-display");
  totalEl.textContent = `${roundedTotal.toFixed(2)}%`;
  totalEl.style.color = roundedTotal === 100 ? "var(--color-success)" : "var(--color-danger)";
  remEl.textContent = `Remaining unallocated: ${remaining.toFixed(2)}%`;

  const obligationsAmt = Number(document.getElementById("sal-obligations").dataset.val || 0);
  document.getElementById("sal-available-meta").textContent =
    `Available after obligations: ${formatINR(Math.max(0, salary - obligationsAmt))}`;

  const ctx = document.getElementById("salary-donut-chart");
  if (donutChart) donutChart.destroy();
  donutChart = new Chart(ctx, {
    type: "doughnut",
    data: {
      labels,
      datasets: [{
        data: salary > 0 ? amounts : recommendedBuckets.map((b) => Number(document.getElementById(`pct_${b.bucket_key}`)?.value || 0)),
        backgroundColor: ["#202c44", "#efe79c", "#475569", "#8e9aaf", "#d6c96e", "#94a3b8"],
        borderColor: "#ffffff",
        borderWidth: 2,
      }],
    },
    options: { responsive: true, maintainAspectRatio: false },
  });
}

salaryInput.addEventListener("input", recalculateLive);

document.getElementById("apply-suggested-btn").addEventListener("click", () => {
  renderBucketInputs(null);
  showToast("Suggested starting split applied.", "info");
});

async function loadMonthPlan() {
  const m = monthSel.value;
  const y = yearSel.value;
  try {
    const res = await api.get(`/salary/plans/${y}/${m}`);
    const d = res.data;

    const obVal = Number(d.obligations_summary?.total_committed_obligations || 0);
    const obEl = document.getElementById("sal-obligations");
    obEl.textContent = formatINR(obVal);
    obEl.dataset.val = String(obVal);

    if (d.has_plan && d.plan) {
      salaryInput.value = Number(d.plan.monthly_salary);
      document.getElementById("plan_notes").value = d.plan.notes || "";
      renderBucketInputs(d.plan.items);
    } else {
      salaryInput.value = "";
      document.getElementById("plan_notes").value = "";
      renderBucketInputs(null);
    }

    renderComparison(d.comparison || []);
    renderGoals(d.goals || []);
    await loadPlansHistory();
  } catch (err) {
    showToast(err.message, "error");
  }
}

function renderComparison(rows) {
  const tbody = document.getElementById("planned-vs-actual-body");
  tbody.innerHTML = rows.map((r) => {
    const variance = Number(r.variance);
    const varBadge = variance >= 0 ? "badge-success" : "badge-danger";
    return `
      <tr>
        <td><strong>${escapeHtml(r.bucket_label)}</strong><div style="font-size:0.75rem; color:var(--color-text-muted);">${escapeHtml(r.planned_percentage)}%</div></td>
        <td class="money">${formatINR(r.planned_amount)}</td>
        <td class="money">${formatINR(r.actual_spent)}</td>
        <td class="money"><span class="badge ${varBadge}">${formatINR(r.variance)}</span></td>
      </tr>
    `;
  }).join("");
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(form);
  const salary = Number(salaryInput.value);
  if (Number.isNaN(salary) || salary < 0) {
    applyFieldErrors(form, { monthly_salary: "Enter a non-negative monthly salary." });
    return;
  }

  const allocations = {};
  let sum = 0;
  recommendedBuckets.forEach((b) => {
    const val = Number(document.getElementById(`pct_${b.bucket_key}`).value || 0);
    allocations[b.bucket_key] = val;
    sum += val;
  });
  if (Math.round(sum * 100) !== 10000) {
    applyFieldErrors(form, { allocations: "Allocation percentages must total exactly 100.00%." });
    showToast("Total allocation must equal 100%.", "error");
    return;
  }

  const btn = document.getElementById("save-plan-btn");
  setButtonBusy(btn, true, "Saving Plan...");
  try {
    const res = await api.put(`/salary/plans/${yearSel.value}/${monthSel.value}`, {
      monthly_salary: salary,
      allocations,
      notes: document.getElementById("plan_notes").value.trim(),
    });
    renderComparison(res.data.comparison || []);
    await loadPlansHistory();
    showToast("Monthly salary plan saved.", "success");
  } catch (err) {
    applyFieldErrors(form, err.fields);
    showToast(err.message, "error");
  } finally {
    setButtonBusy(btn, false);
  }
});

// Goals CRUD
const goalForm = document.getElementById("goal-form");
function renderGoals(goals) {
  const el = document.getElementById("goals-list");
  if (!goals.length) {
    el.innerHTML = '<div class="empty-state">No financial goals yet. Add one above.</div>';
    return;
  }
  el.innerHTML = `
    <div class="table-wrap">
      <table class="table">
        <thead><tr><th>Goal</th><th>Progress</th><th>Monthly</th><th>Target Date</th><th>Actions</th></tr></thead>
        <tbody>
          ${goals.map((g) => `
            <tr>
              <td><strong>${escapeHtml(g.name)}</strong><div style="font-size:0.76rem; color:var(--color-text-muted);">${escapeHtml(g.bucket_key)}</div></td>
              <td style="min-width:190px;">
                <div class="money" style="font-size:0.82rem; margin-bottom:0.25rem;">${formatINR(g.saved_amount)} / ${formatINR(g.target_amount)} (${g.progress_pct}%)</div>
                <div class="progress-track"><div class="progress-fill" style="width:${Math.min(100, g.progress_pct)}%"></div></div>
              </td>
              <td class="money">${formatINR(g.monthly_contribution)}</td>
              <td>${escapeHtml(g.target_date || "—")}</td>
              <td>
                <button type="button" class="btn btn-secondary btn-sm edit-goal" data-goal='${escapeHtml(JSON.stringify(g))}'>Edit</button>
                <button type="button" class="btn btn-danger btn-sm del-goal" data-id="${g.id}">Delete</button>
              </td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;

  el.querySelectorAll(".edit-goal").forEach((btn) => {
    btn.addEventListener("click", () => {
      const g = JSON.parse(btn.dataset.goal);
      document.getElementById("goal_id").value = g.id;
      goalForm.name.value = g.name;
      goalForm.target_amount.value = g.target_amount;
      goalForm.saved_amount.value = g.saved_amount;
      goalForm.monthly_contribution.value = g.monthly_contribution;
      goalForm.target_date.value = g.target_date || "";
      goalForm.bucket_key.value = g.bucket_key;
      document.getElementById("cancel-goal-edit").classList.remove("hidden");
    });
  });

  el.querySelectorAll(".del-goal").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const ok = await confirmDialog({
        title: "Delete Financial Goal?",
        message: "Are you sure you want to remove this financial goal?",
        confirmText: "Delete",
      });
      if (!ok) return;
      await api.delete(`/salary/goals/${btn.dataset.id}`);
      showToast("Goal deleted.", "success");
      await loadMonthPlan();
    });
  });
}

document.getElementById("cancel-goal-edit").addEventListener("click", () => {
  goalForm.reset();
  document.getElementById("goal_id").value = "";
  document.getElementById("cancel-goal-edit").classList.add("hidden");
});

goalForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(goalForm);
  const id = document.getElementById("goal_id").value;
  const payload = {
    name: goalForm.name.value.trim(),
    target_amount: goalForm.target_amount.value,
    saved_amount: goalForm.saved_amount.value || 0,
    monthly_contribution: goalForm.monthly_contribution.value || 0,
    target_date: goalForm.target_date.value || null,
    bucket_key: goalForm.bucket_key.value,
  };
  const btn = document.getElementById("save-goal-btn");
  setButtonBusy(btn, true, "Saving...");
  try {
    if (id) {
      await api.put(`/salary/goals/${id}`, payload);
      showToast("Goal updated.", "success");
    } else {
      await api.post("/salary/goals", payload);
      showToast("Goal created.", "success");
    }
    goalForm.reset();
    document.getElementById("goal_id").value = "";
    document.getElementById("cancel-goal-edit").classList.add("hidden");
    await loadMonthPlan();
  } catch (err) {
    applyFieldErrors(goalForm, err.fields);
    showToast(err.message, "error");
  } finally {
    setButtonBusy(btn, false);
  }
});

async function loadPlansHistory() {
  const res = await api.get("/salary/plans?per_page=12");
  const plans = res.data.plans || [];
  const el = document.getElementById("plans-history");
  if (!plans.length) {
    el.innerHTML = '<div class="empty-state">No saved monthly salary plans yet.</div>';
    return;
  }
  el.innerHTML = `
    <div class="table-wrap">
      <table class="table">
        <thead><tr><th>Period</th><th>Monthly Salary</th><th>Notes</th><th>Actions</th></tr></thead>
        <tbody>
          ${plans.map((p) => `
            <tr>
              <td><strong>${escapeHtml(monthNames[p.plan_month - 1])} ${p.plan_year}</strong></td>
              <td class="money">${formatINR(p.monthly_salary)}</td>
              <td>${escapeHtml(p.notes || "—")}</td>
              <td>
                <button type="button" class="btn btn-secondary btn-sm load-hist-plan" data-m="${p.plan_month}" data-y="${p.plan_year}">View</button>
                <button type="button" class="btn btn-danger btn-sm del-hist-plan" data-id="${p.id}">Delete</button>
              </td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;
  el.querySelectorAll(".load-hist-plan").forEach((b) => {
    b.addEventListener("click", () => {
      monthSel.value = b.dataset.m;
      yearSel.value = b.dataset.y;
      loadMonthPlan();
    });
  });
  el.querySelectorAll(".del-hist-plan").forEach((b) => {
    b.addEventListener("click", async () => {
      const ok = await confirmDialog({
        title: "Delete Salary Plan?",
        message: "Delete this saved monthly salary plan?",
        confirmText: "Delete",
      });
      if (!ok) return;
      await api.delete(`/salary/plans/${b.dataset.id}`);
      showToast("Plan deleted.", "success");
      await loadMonthPlan();
    });
  });
}

monthSel.addEventListener("change", loadMonthPlan);
yearSel.addEventListener("change", loadMonthPlan);

await loadRecommended();
await loadMonthPlan();
