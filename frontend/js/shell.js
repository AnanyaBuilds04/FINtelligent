// Authenticated App Shell: sidebar, mobile drawer, notification bell, and user menu.

import { api, setCsrfToken } from "./api.js";
import { escapeHtml, showToast } from "./ui.js";

const NAV_ITEMS = [
  { href: "/dashboard", key: "dashboard", label: "Dashboard", icon: "grid" },
  { href: "/salary-planner", key: "salary", label: "Smart Salary Planner", icon: "pie" },
  { href: "/budget-manager", key: "budget", label: "Family Budget Manager", icon: "wallet" },
  { href: "/bills-emi", key: "bills", label: "Bills & EMI Reminder", icon: "calendar" },
  { href: "/benefits-finder", key: "benefits", label: "Govt Benefits Finder", icon: "landmark" },
  { href: "/fraud-guardian", key: "fraud", label: "Fraud Guardian (ML)", icon: "shield" },
  { href: "/profile", key: "profile", label: "Profile & Settings", icon: "user" },
];

const ICONS = {
  grid: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/></svg>',
  pie: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21.21 15.89A10 10 0 1 1 8 2.83"/><path d="M22 12A10 10 0 0 0 12 2v10z"/></svg>',
  wallet: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1"/><path d="M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4"/></svg>',
  calendar: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>',
  landmark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="3" y1="22" x2="21" y2="22"/><line x1="6" y1="18" x2="6" y2="11"/><line x1="10" y1="18" x2="10" y2="11"/><line x1="14" y1="18" x2="14" y2="11"/><line x1="18" y1="18" x2="18" y2="11"/><polygon points="12 2 20 7 4 7"/></svg>',
  shield: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
  user: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
  bell: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="18" height="18"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>',
  menu: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" width="20" height="20"><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="18" x2="21" y2="18"/></svg>',
};

export async function initShell(activeKey, pageTitle) {
  const me = await api.get("/auth/me");
  const user = me.data.user;
  setCsrfToken(me.data.csrf_token);

  const shellRoot = document.getElementById("app-shell");
  if (!shellRoot) return user;

  const existingMain = document.getElementById("page-main-content");
  const initials = (user.full_name || "U")
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((s) => s[0].toUpperCase())
    .join("");

  const sidebar = document.createElement("aside");
  sidebar.className = "sidebar";
  sidebar.setAttribute("aria-label", "Main Navigation");
  sidebar.innerHTML = `
    <div class="sidebar-brand">
      <div class="brand-mark">₹</div>
      <div>
        <div class="brand-title">FINtelligent</div>
        <div class="brand-subtitle">Family Finance &amp; Security</div>
      </div>
    </div>
    <nav class="sidebar-nav">
      <div class="nav-section-label">Platform</div>
      ${NAV_ITEMS.map(
        (item) => `
          <a href="${item.href}" class="nav-link ${item.key === activeKey ? "active" : ""}">
            ${ICONS[item.icon]}
            <span>${escapeHtml(item.label)}</span>
          </a>
        `
      ).join("")}
    </nav>
    <div class="sidebar-footer">
      <div>Currency: <strong>INR (₹)</strong></div>
      <div>Indian FY: Apr – Mar</div>
    </div>
  `;

  const backdrop = document.createElement("div");
  backdrop.className = "sidebar-backdrop";

  const mainArea = document.createElement("div");
  mainArea.className = "main-area";

  const topbar = document.createElement("header");
  topbar.className = "topbar";
  topbar.innerHTML = `
    <div class="topbar-left">
      <button type="button" class="mobile-menu-btn" id="mobile-menu-btn" aria-label="Toggle navigation">${ICONS.menu}</button>
      <h1 class="topbar-title">${escapeHtml(pageTitle)}</h1>
    </div>
    <div class="topbar-actions">
      <button type="button" class="icon-btn" id="bell-btn" aria-label="Bill and EMI Reminders" aria-expanded="false">
        ${ICONS.bell}
        <span class="bell-badge hidden" id="bell-count">0</span>
      </button>
      <div class="dropdown-panel hidden" id="bell-panel" role="region" aria-label="In-app reminders">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.5rem;">
          <strong style="font-size:0.88rem;">Upcoming &amp; Overdue Alerts</strong>
          <a href="/bills-emi" style="font-size:0.8rem;">View all</a>
        </div>
        <div id="bell-items" style="font-size:0.82rem; color:var(--color-text-secondary);">Loading...</div>
      </div>

      <button type="button" class="user-pill" id="user-menu-btn" aria-expanded="false">
        <span class="user-avatar">${escapeHtml(initials)}</span>
        <span id="topbar-user-name">${escapeHtml(user.full_name)}</span>
      </button>
      <div class="dropdown-panel hidden" id="user-menu-panel" style="width:220px;">
        <div style="padding:0.4rem 0.5rem; border-bottom:1px solid var(--color-border); margin-bottom:0.4rem;">
          <div style="font-weight:700; font-size:0.88rem;">${escapeHtml(user.full_name)}</div>
          <div style="font-size:0.78rem; color:var(--color-text-muted);">${escapeHtml(user.email)}</div>
        </div>
        <a href="/profile" class="btn btn-secondary btn-sm" style="width:100%; justify-content:flex-start; margin-bottom:0.4rem;">Profile &amp; Settings</a>
        <button type="button" id="logout-btn" class="btn btn-danger btn-sm" style="width:100%; justify-content:flex-start;">Log Out</button>
      </div>
    </div>
  `;

  mainArea.appendChild(topbar);
  if (existingMain) {
    existingMain.classList.add("page-content");
    mainArea.appendChild(existingMain);
  }

  shellRoot.innerHTML = "";
  shellRoot.appendChild(backdrop);
  shellRoot.appendChild(sidebar);
  shellRoot.appendChild(mainArea);

  const toggleSidebar = (open) => {
    sidebar.classList.toggle("open", open);
    backdrop.classList.toggle("open", open);
  };
  document.getElementById("mobile-menu-btn").addEventListener("click", () => {
    toggleSidebar(!sidebar.classList.contains("open"));
  });
  backdrop.addEventListener("click", () => toggleSidebar(false));

  const bellBtn = document.getElementById("bell-btn");
  const bellPanel = document.getElementById("bell-panel");
  const userBtn = document.getElementById("user-menu-btn");
  const userPanel = document.getElementById("user-menu-panel");

  bellBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    userPanel.classList.add("hidden");
    bellPanel.classList.toggle("hidden");
    bellBtn.setAttribute("aria-expanded", String(!bellPanel.classList.contains("hidden")));
  });

  userBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    bellPanel.classList.add("hidden");
    userPanel.classList.toggle("hidden");
    userBtn.setAttribute("aria-expanded", String(!userPanel.classList.contains("hidden")));
  });

  document.addEventListener("click", (e) => {
    if (!bellPanel.contains(e.target) && !bellBtn.contains(e.target)) bellPanel.classList.add("hidden");
    if (!userPanel.contains(e.target) && !userBtn.contains(e.target)) userPanel.classList.add("hidden");
  });

  document.getElementById("logout-btn").addEventListener("click", async () => {
    try {
      await api.post("/auth/logout", {});
      window.location.href = "/login";
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  refreshRemindersBell().catch(() => {});
  return user;
}

export async function refreshRemindersBell() {
  const res = await api.get("/obligations/overview");
  const data = res.data;
  const count = data.counts?.notifications || 0;
  const badge = document.getElementById("bell-count");
  const itemsEl = document.getElementById("bell-items");
  if (!badge || !itemsEl) return;

  if (count > 0) {
    badge.textContent = String(count);
    badge.classList.remove("hidden");
  } else {
    badge.classList.add("hidden");
  }

  const notes = data.notifications || [];
  if (!notes.length) {
    itemsEl.innerHTML = '<div style="padding:0.4rem 0;">No overdue or due-within-7-days obligations.</div>';
    return;
  }

  itemsEl.innerHTML = notes
    .slice(0, 6)
    .map((n) => {
      const cls = n.severity === "overdue" ? "badge-danger" : n.severity === "urgent" ? "badge-warning" : "badge-info";
      return `
        <div style="padding:0.45rem 0; border-bottom:1px solid var(--color-border);">
          <span class="badge ${cls}" style="margin-bottom:0.2rem;">${escapeHtml(n.severity.toUpperCase())}</span>
          <div>${escapeHtml(n.message)}</div>
        </div>
      `;
    })
    .join("");
}
