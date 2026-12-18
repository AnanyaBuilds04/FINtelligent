import { api } from "../api.js";
import { initShell } from "../shell.js";
import { escapeHtml, formatINR, showToast } from "../ui.js";

await initShell("dashboard", "Financial Dashboard");

const monthSelect = document.getElementById("dash-month");
const yearSelect = document.getElementById("dash-year");
const now = new Date();
const monthNames = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December"
];

monthNames.forEach((name, idx) => {
  const opt = document.createElement("option");
  opt.value = String(idx + 1);
  opt.textContent = name;
  if (idx + 1 === now.getMonth() + 1) opt.selected = true;
  monthSelect.appendChild(opt);
});

for (let y = now.getFullYear() - 3; y <= now.getFullYear() + 1; y++) {
  const opt = document.createElement("option");
  opt.value = String(y);
  opt.textContent = String(y);
  if (y === now.getFullYear()) opt.selected = true;
  yearSelect.appendChild(opt);
}

let trendChart = null;

async function loadDashboard() {
  const month = monthSelect.value;
  const year = yearSelect.value;
  try {
    const res = await api.get(`/dashboard/summary?month=${month}&year=${year}`);
    const d = res.data;

    document.getElementById("dash-period-label").textContent = `${monthNames[d.period.month - 1]} ${d.period.year}`;
    document.getElementById("dash-fy-badge").textContent = d.period.financial_year;

    document.getElementById("stat-income").textContent = formatINR(d.totals.monthly_income);
    document.getElementById("stat-expenses").textContent = formatINR(d.totals.total_expenses);
    document.getElementById("stat-balance").textContent = formatINR(d.totals.remaining_balance);
    document.getElementById("stat-savings").textContent = formatINR(d.totals.planned_savings_allocation);
    document.getElementById("stat-obligations-meta").textContent = `Committed bills & EMIs: ${formatINR(d.totals.total_monthly_obligations)}`;

    const util = d.totals.overall_budget_utilisation_pct;
    document.getElementById("stat-budget-meta").textContent =
      util !== null
        ? `${util}% of ${formatINR(d.totals.total_budgeted)} budgeted`
        : "No category budgets set for this month";

    // Banners
    const overdueBanner = document.getElementById("overdue-banner");
    const overdueCount = d.obligations.counts?.overdue || 0;
    if (overdueCount > 0) {
      overdueBanner.innerHTML = `<strong>Overdue Alert:</strong> You have ${overdueCount} overdue bill/EMI payment(s). <a href="/bills-emi">Review obligations</a>`;
      overdueBanner.classList.remove("hidden");
    } else {
      overdueBanner.classList.add("hidden");
    }

    const alertsBanner = document.getElementById("budget-alerts-banner");
    if (d.budget_alerts?.length) {
      alertsBanner.innerHTML = `<strong>Budget Alert:</strong> ${d.budget_alerts.map((a) => escapeHtml(a.message)).join(" ")}`;
      alertsBanner.classList.remove("hidden");
    } else {
      alertsBanner.classList.add("hidden");
    }

    // Obligations list
    const obList = document.getElementById("dash-obligations-list");
    const combined = [...(d.obligations.overdue || []), ...(d.obligations.upcoming || [])];
    if (!combined.length) {
      obList.innerHTML = '<div class="empty-state">No overdue or upcoming bills/EMIs in the next 30 days.</div>';
    } else {
      obList.innerHTML = `
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>Item</th><th>Due Date</th><th>Amount</th><th>Status</th></tr></thead>
            <tbody>
              ${combined.slice(0, 6).map((item) => {
                const title = item.title || item.lender_name;
                const due = item.due_date || item.next_due_date;
                const amt = item.amount || item.emi_amount;
                const cls = item.status === "Overdue" ? "badge-danger" : item.urgent_due ? "badge-warning" : "badge-info";
                return `<tr>
                  <td>${escapeHtml(title)}</td>
                  <td>${escapeHtml(due)}</td>
                  <td class="money">${formatINR(amt)}</td>
                  <td><span class="badge ${cls}">${escapeHtml(item.status)}</span></td>
                </tr>`;
              }).join("")}
            </tbody>
          </table>
        </div>
      `;
    }

    // Budget progress list
    const budgetEl = document.getElementById("dash-budget-list");
    const activeCats = (d.categories || []).filter((c) => Number(c.budgeted_amount) > 0 || Number(c.actual_spent) > 0);
    if (!activeCats.length) {
      budgetEl.innerHTML = '<div class="empty-state">No budgets or expenses logged for this month yet.</div>';
    } else {
      budgetEl.innerHTML = activeCats.slice(0, 6).map((c) => {
        const pct = c.utilisation_pct !== null ? Math.min(100, c.utilisation_pct) : 0;
        const fillCls = c.alert_level === "alert" ? "danger" : c.alert_level === "warning" ? "warning" : "";
        return `
          <div style="margin-bottom:0.85rem;">
            <div style="display:flex; justify-content:space-between; font-size:0.86rem; margin-bottom:0.25rem;">
              <strong>${escapeHtml(c.category_name)}</strong>
              <span class="money">${formatINR(c.actual_spent)} / ${formatINR(c.budgeted_amount)}</span>
            </div>
            <div class="progress-track"><div class="progress-fill ${fillCls}" style="width:${pct}%"></div></div>
          </div>
        `;
      }).join("");
    }

    // Goals
    const goalsEl = document.getElementById("dash-goals-list");
    if (!d.goals?.length) {
      goalsEl.innerHTML = '<div class="empty-state">No financial goals added yet. Create goals in Smart Salary Planner.</div>';
    } else {
      goalsEl.innerHTML = d.goals.map((g) => `
        <div style="margin-bottom:0.85rem;">
          <div style="display:flex; justify-content:space-between; font-size:0.86rem; margin-bottom:0.25rem;">
            <strong>${escapeHtml(g.name)}</strong>
            <span class="money">${formatINR(g.saved_amount)} / ${formatINR(g.target_amount)} (${g.progress_pct}%)</span>
          </div>
          <div class="progress-track"><div class="progress-fill" style="width:${Math.min(100, g.progress_pct)}%"></div></div>
        </div>
      `).join("");
    }

    // Trends chart
    const ctx = document.getElementById("dash-trend-chart");
    if (trendChart) trendChart.destroy();
    trendChart = new Chart(ctx, {
      type: "bar",
      data: {
        labels: d.trends.map((t) => t.label),
        datasets: [
          {
            label: "Income (₹)",
            data: d.trends.map((t) => Number(t.income)),
            backgroundColor: "#202c44",
            borderRadius: 4,
          },
          {
            label: "Expenses (₹)",
            data: d.trends.map((t) => Number(t.expenses)),
            backgroundColor: "#efe79c",
            borderColor: "#c5b95b",
            borderWidth: 1,
            borderRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true } },
      },
    });
  } catch (err) {
    showToast(err.message, "error");
  }
}

monthSelect.addEventListener("change", loadDashboard);
yearSelect.addEventListener("change", loadDashboard);
loadDashboard();
