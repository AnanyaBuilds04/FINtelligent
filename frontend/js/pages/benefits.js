import { api } from "../api.js";
import { initShell } from "../shell.js";
import { applyFieldErrors, clearFieldErrors, escapeHtml, INDIAN_STATES, setButtonBusy, showToast } from "../ui.js";

const user = await initShell("benefits", "Government Benefits Finder");

const stateSel = document.getElementById("el_state");
INDIAN_STATES.forEach((st) => {
  const opt = document.createElement("option");
  opt.value = st;
  opt.textContent = st;
  if (user.state && user.state === st) opt.selected = true;
  stateSel.appendChild(opt);
});

let allSchemes = [];
let latestAssessmentResults = null;

function openSchemeModal(scheme, evalResult = null) {
  const overlay = document.createElement("div");
  overlay.className = "modal-overlay";
  const docs = (scheme.documents || [])
    .map((d) => `<li>${escapeHtml(d.document_name)} ${d.is_mandatory ? "<strong>(Mandatory)</strong>" : "(Optional)"}</li>`)
    .join("");
  const criteria = (scheme.criteria || [])
    .map((c) => `<li>${escapeHtml(c.criterion_label)}</li>`)
    .join("");

  overlay.innerHTML = `
    <div class="modal-card" style="max-width:660px;" role="dialog" aria-modal="true">
      <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:1rem;">
        <div>
          <span class="badge badge-info">${escapeHtml(scheme.category)} • ${escapeHtml(scheme.level.toUpperCase())}</span>
          <h3 style="margin:0.4rem 0 0; color:var(--color-primary);">${escapeHtml(scheme.name)}</h3>
          <div style="font-size:0.8rem; color:var(--color-text-muted);">${escapeHtml(scheme.ministry_or_dept || "Not verified, check the official portal")}</div>
        </div>
        <button type="button" class="btn btn-secondary btn-sm" id="close-scheme-modal">Close</button>
      </div>

      ${evalResult ? `
        <div class="alert ${evalResult.status === "Potentially Eligible" ? "alert-success" : evalResult.status === "Not Eligible" ? "alert-danger" : "alert-warning"}" style="margin-top:0.9rem;">
          <strong>Result: ${escapeHtml(evalResult.status)}</strong>
          ${evalResult.failing_criteria?.length ? `<div>Failing: ${evalResult.failing_criteria.map(escapeHtml).join("; ")}</div>` : ""}
          ${evalResult.missing_fields?.length ? `<div>Missing info: ${evalResult.missing_fields.map(escapeHtml).join(", ")}</div>` : ""}
        </div>
      ` : ""}

      <div style="margin-top:1rem; font-size:0.9rem; display:grid; gap:0.75rem;">
        <div><strong>Description:</strong><br>${escapeHtml(scheme.description)}</div>
        <div><strong>Benefits:</strong><br>${escapeHtml(scheme.benefits_summary || "Not verified, check the official portal")}</div>
        <div><strong>Eligibility Summary:</strong><br>${escapeHtml(scheme.eligibility_summary || "Not verified, check the official portal")}</div>
        ${criteria ? `<div><strong>Evaluated Criteria:</strong><ul style="margin:0.25rem 0 0; padding-left:1.25rem;">${criteria}</ul></div>` : ""}
        ${docs ? `<div><strong>Required Documents Checklist:</strong><ul style="margin:0.25rem 0 0; padding-left:1.25rem;">${docs}</ul></div>` : ""}
        <div><strong>Application Procedure:</strong><br>${escapeHtml(scheme.application_procedure || "Not verified, check the official portal")}</div>
        <div style="padding-top:0.5rem; border-top:1px solid var(--color-border); font-size:0.82rem; color:var(--color-text-secondary);">
          <div><strong>Source Reference:</strong> <a href="${escapeHtml(scheme.source_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(scheme.source_url)}</a></div>
          <div><strong>Official Portal:</strong> ${scheme.official_url ? `<a href="${escapeHtml(scheme.official_url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(scheme.official_url)}</a>` : "Not verified, check the official portal"}</div>
          <div><strong>Last Verified:</strong> ${escapeHtml(scheme.last_verified)}</div>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(overlay);
  overlay.querySelector("#close-scheme-modal").addEventListener("click", () => overlay.remove());
  overlay.addEventListener("click", (e) => {
    if (e.target === overlay) overlay.remove();
  });
}

function renderSchemes() {
  const listEl = document.getElementById("schemes-list");
  const catFilter = document.getElementById("scheme-cat").value;
  const levelFilter = document.getElementById("scheme-level").value;
  const search = document.getElementById("scheme-search").value.trim().toLowerCase();

  let items = latestAssessmentResults
    ? latestAssessmentResults
    : allSchemes.map((s) => ({ scheme: s, status: null, failing_criteria: [], missing_fields: [] }));

  items = items.filter((entry) => {
    const s = entry.scheme;
    if (catFilter && s.category !== catFilter) return false;
    if (levelFilter && s.level !== levelFilter) return false;
    if (search && !`${s.name} ${s.description} ${s.category}`.toLowerCase().includes(search)) return false;
    return true;
  });

  if (!items.length) {
    listEl.innerHTML = '<div class="empty-state">No schemes match your selected filters.</div>';
    return;
  }

  listEl.innerHTML = `<div class="module-grid">${items.map((entry) => {
    const s = entry.scheme;
    let statusChip = "";
    if (entry.status === "Potentially Eligible") statusChip = '<span class="badge badge-success">Potentially Eligible</span>';
    else if (entry.status === "Not Eligible") statusChip = '<span class="badge badge-danger">Not Eligible</span>';
    else if (entry.status === "Insufficient Information") statusChip = '<span class="badge badge-warning">Insufficient Information</span>';

    return `
      <article class="module-card" style="display:flex; flex-direction:column; justify-content:space-between; gap:0.75rem;">
        <div>
          <div style="display:flex; justify-content:space-between; align-items:center; gap:0.4rem; flex-wrap:wrap; margin-bottom:0.4rem;">
            <span class="badge badge-neutral">${escapeHtml(s.category)} • ${escapeHtml(s.level.toUpperCase())}</span>
            ${statusChip}
          </div>
          <h3 style="margin:0.25rem 0 0.4rem; font-size:1rem; color:var(--color-primary);">${escapeHtml(s.name)}</h3>
          <p style="margin:0; font-size:0.86rem; color:var(--color-text-secondary);">${escapeHtml(s.benefits_summary || s.description)}</p>
          ${entry.failing_criteria?.length ? `<div style="margin-top:0.5rem; font-size:0.78rem; color:var(--color-danger);"><strong>Failed:</strong> ${escapeHtml(entry.failing_criteria[0])}</div>` : ""}
          ${entry.missing_fields?.length ? `<div style="margin-top:0.5rem; font-size:0.78rem; color:var(--color-warning);"><strong>Missing:</strong> ${entry.missing_fields.map(escapeHtml).join(", ")}</div>` : ""}
        </div>
        <div style="display:flex; justify-content:space-between; align-items:center; padding-top:0.6rem; border-top:1px solid var(--color-border); font-size:0.78rem;">
          <span style="color:var(--color-text-muted);">Verified: ${escapeHtml(s.last_verified)}</span>
          <button type="button" class="btn btn-secondary btn-sm view-scheme-btn" data-id="${s.id}">Details &amp; Apply</button>
        </div>
      </article>
    `;
  }).join("")}</div>`;

  listEl.querySelectorAll(".view-scheme-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = Number(btn.dataset.id);
      const match = items.find((e) => e.scheme.id === id);
      if (match) openSchemeModal(match.scheme, match.status ? match : null);
    });
  });
}

async function loadSchemes() {
  const res = await api.get("/schemes?per_page=50");
  allSchemes = res.data.schemes || [];
  const cats = res.data.available_categories || [];
  const catSel = document.getElementById("scheme-cat");
  catSel.innerHTML = '<option value="">All Categories</option>' + cats.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
  renderSchemes();
}

async function loadHistory() {
  const res = await api.get("/schemes/assessments?per_page=10");
  const items = res.data.assessments || [];
  const wrap = document.getElementById("assessment-history-wrap");
  if (!items.length) {
    wrap.innerHTML = '<div class="empty-state">No eligibility checks saved yet. Submit the profile above to run your first check.</div>';
    return;
  }
  wrap.innerHTML = `<div class="table-wrap"><table class="table">
    <thead><tr><th>Date</th><th>Potentially Eligible</th><th>Insufficient Info</th><th>Not Eligible</th><th>Action</th></tr></thead>
    <tbody>${items.map((a) => `
      <tr>
        <td>${escapeHtml(a.assessed_at.slice(0, 16).replace("T", " "))}</td>
        <td><span class="badge badge-success">${a.counts["Potentially Eligible"] || 0}</span></td>
        <td><span class="badge badge-warning">${a.counts["Insufficient Information"] || 0}</span></td>
        <td><span class="badge badge-danger">${a.counts["Not Eligible"] || 0}</span></td>
        <td><button type="button" class="btn btn-secondary btn-sm load-assess-btn" data-id="${a.id}">View</button></td>
      </tr>
    `).join("")}</tbody></table></div>`;

  wrap.querySelectorAll(".load-assess-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const r = await api.get(`/schemes/assessments/${btn.dataset.id}`);
      latestAssessmentResults = r.data.assessment.results;
      renderSchemes();
      showToast("Loaded past assessment results.", "info");
    });
  });
}

const form = document.getElementById("eligibility-form");
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(form);
  const profile = {};
  new FormData(form).forEach((val, key) => {
    if (val !== "") profile[key] = val;
  });

  const btn = document.getElementById("assess-btn");
  setButtonBusy(btn, true, "Evaluating...");
  try {
    const res = await api.post("/schemes/assess", { profile });
    latestAssessmentResults = res.data.results;
    const counts = res.data.counts;
    const bar = document.getElementById("assessment-summary-bar");
    bar.className = "alert alert-info";
    bar.innerHTML = `
      <strong>Assessment Complete:</strong>
      <span class="badge badge-success">${counts["Potentially Eligible"]} Potentially Eligible</span>
      <span class="badge badge-warning">${counts["Insufficient Information"]} Insufficient Info</span>
      <span class="badge badge-danger">${counts["Not Eligible"]} Not Eligible</span>
    `;
    renderSchemes();
    await loadHistory();
    showToast("Eligibility evaluation complete.", "success");
  } catch (err) {
    applyFieldErrors(form, err.fields);
    showToast(err.message, "error");
  } finally {
    setButtonBusy(btn, false);
  }
});

document.getElementById("reset-profile-btn").addEventListener("click", () => {
  form.reset();
  latestAssessmentResults = null;
  document.getElementById("assessment-summary-bar").className = "hidden";
  renderSchemes();
});

["scheme-cat", "scheme-level"].forEach((id) => document.getElementById(id).addEventListener("change", renderSchemes));
document.getElementById("scheme-search").addEventListener("input", renderSchemes);

await Promise.all([loadSchemes(), loadHistory()]);
