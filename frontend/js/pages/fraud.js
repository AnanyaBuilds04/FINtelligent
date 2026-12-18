import { api } from "../api.js";
import { initShell } from "../shell.js";
import { applyFieldErrors, clearFieldErrors, confirmDialog, escapeHtml, setButtonBusy, showToast } from "../ui.js";

await initShell("fraud", "Financial Fraud Guardian");

const msgInput = document.getElementById("fraud_message");
const charCount = document.getElementById("char-count");
msgInput.addEventListener("input", () => {
  charCount.textContent = `${msgInput.value.length} / 2000 characters`;
});

async function loadModelInfo() {
  try {
    const res = await api.get("/fraud/model-info");
    const d = res.data;
    const sub = document.getElementById("model-meta-subtitle");
    if (d.available) {
      sub.textContent = `Loaded model: ${d.model_version} (${d.pipeline_steps.join(" -> ")}) | Classes: ${d.classes.join(", ")}`;
    } else {
      sub.textContent = `Model currently unavailable: ${d.error}`;
      sub.style.color = "var(--color-danger)";
    }
    if (d.limitation_note) {
      document.getElementById("model-limitation-banner").innerHTML = `<strong>Decision Support Notice:</strong> ${escapeHtml(d.limitation_note)}`;
    }
  } catch (err) {
    showToast(err.message, "error");
  }
}

function buildHighlightedHtml(rawText, matchedTerms) {
  let safe = escapeHtml(rawText);
  if (!matchedTerms?.length) return safe;
  const uniqueTerms = [...new Set(matchedTerms.map((m) => m.term).filter(Boolean))].sort((a, b) => b.length - a.length);
  uniqueTerms.forEach((term) => {
    const escapedTerm = escapeHtml(term).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    if (escapedTerm) {
      safe = safe.replace(new RegExp(escapedTerm, "gi"), (match) => `<mark class="term-highlight">${match}</mark>`);
    }
  });
  return safe;
}

async function loadHistory() {
  const res = await api.get("/fraud/history?per_page=15");
  const hist = res.data.history || [];
  const wrap = document.getElementById("fraud-history-wrap");
  if (!hist.length) {
    wrap.innerHTML = '<div class="empty-state">No messages analysed yet.</div>';
    return;
  }
  wrap.innerHTML = `<div class="table-wrap"><table class="table">
    <thead><tr><th>When</th><th>Model Label</th><th>Risk</th><th>Stored</th><th>Action</th></tr></thead>
    <tbody>${hist.map((h) => {
      const riskCls = h.risk_level === "High" ? "badge-danger" : h.risk_level === "Medium" ? "badge-warning" : "badge-success";
      return `
        <tr>
          <td style="font-size:0.78rem;">${escapeHtml(h.analyzed_at.slice(0, 16).replace("T", " "))}</td>
          <td style="font-size:0.8rem;">${escapeHtml(h.model_label)}${h.model_probability !== null ? ` (${(h.model_probability * 100).toFixed(1)}%)` : ""}</td>
          <td><span class="badge ${riskCls}">${escapeHtml(h.risk_level)}</span></td>
          <td style="font-size:0.78rem;">${h.store_text_opt_in && h.stored_message ? escapeHtml(h.stored_message.slice(0, 40)) + (h.stored_message.length > 40 ? "..." : "") : `Hash: ${escapeHtml(h.message_hash.slice(0, 10))}...`}</td>
          <td><button type="button" class="btn btn-danger btn-sm del-hist" data-id="${h.id}">Delete</button></td>
        </tr>
      `;
    }).join("")}</tbody></table></div>`;

  wrap.querySelectorAll(".del-hist").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const ok = await confirmDialog({ title: "Delete Analysis Record?", message: "Delete this history entry?", confirmText: "Delete" });
      if (!ok) return;
      await api.delete(`/fraud/history/${btn.dataset.id}`);
      showToast("History item deleted.", "success");
      await loadHistory();
    });
  });
}

const form = document.getElementById("fraud-form");
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  clearFieldErrors(form);
  const message = msgInput.value.trim();
  if (!message) {
    applyFieldErrors(form, { message: "Please paste a message to analyse." });
    return;
  }

  const btn = document.getElementById("analyze-btn");
  setButtonBusy(btn, true, "Analysing...");
  try {
    const res = await api.post("/fraud/analyze", {
      message,
      store_message_text: document.getElementById("store_opt_in").checked,
    });
    const d = res.data;
    const mr = d.model_result;
    const rb = d.rule_based_analysis;

    document.getElementById("fraud-result-section").classList.remove("hidden");
    document.getElementById("res-timestamp").textContent = `Model: ${mr.model_version}`;
    document.getElementById("res-model-label").textContent = mr.label;
    document.getElementById("res-model-proba").innerHTML = mr.supports_probability && mr.fraud_probability !== null
      ? `Model probability (class 1): <strong>${(mr.fraud_probability * 100).toFixed(1)}%</strong> (${mr.fraud_probability})`
      : "Probability not exposed by model.";
    document.getElementById("res-model-summary").textContent = mr.responsible_summary;

    const riskBadge = document.getElementById("res-risk-badge");
    riskBadge.textContent = rb.risk_level;
    riskBadge.className = `badge ${rb.risk_level === "High" ? "badge-danger" : rb.risk_level === "Medium" ? "badge-warning" : "badge-success"}`;

    const flagsEl = document.getElementById("res-red-flags");
    flagsEl.innerHTML = rb.red_flags?.length
      ? rb.red_flags.map((f) => `<li>${escapeHtml(f)}</li>`).join("")
      : "<li>No rule-based red flags matched in this text.</li>";

    document.getElementById("res-highlighted-text").innerHTML = buildHighlightedHtml(message, rb.matched_terms);
    document.getElementById("res-advice-list").innerHTML = (d.safety_recommendations || [])
      .map((tip) => `<li>${escapeHtml(tip)}</li>`)
      .join("");

    await loadHistory();
  } catch (err) {
    applyFieldErrors(form, err.fields);
    showToast(err.message, "error");
  } finally {
    setButtonBusy(btn, false);
  }
});

document.getElementById("clear-msg-btn").addEventListener("click", () => {
  msgInput.value = "";
  charCount.textContent = "0 / 2000 characters";
  document.getElementById("fraud-result-section").classList.add("hidden");
});

await Promise.all([loadModelInfo(), loadHistory()]);
