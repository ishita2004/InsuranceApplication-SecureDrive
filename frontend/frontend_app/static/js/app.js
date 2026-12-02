// Router + application shell.
import { api, session } from "./api.js";
import { icon } from "./icons.js";
import { html, initials, label, mergeNotifications, mount, skeleton, toastError } from "./ui.js";
import { notificationsView, profileView, staffAdminView } from "./views/account.js";
import { loginView, registerView } from "./views/auth.js";
import { claimDetailView } from "./views/claim-detail.js";
import { claimsView, newClaimView } from "./views/claims.js";
import { dashboardView } from "./views/dashboard.js";
import { newPolicyView, policiesView } from "./views/policies.js";

const STAFF = ["ADJUSTER", "ADMIN"];
const ALL = ["CUSTOMER", ...STAFF];
const ROUTES = [
  { pattern: /^\/login$/, view: loginView, public: true, title: "Sign in" },
  { pattern: /^\/register$/, view: registerView, public: true, title: "Create account" },
  { pattern: /^\/dashboard$/, view: dashboardView, roles: ALL, nav: "dashboard", title: "Dashboard" },
  { pattern: /^\/policies$/, view: policiesView, roles: ALL, nav: "policies", title: "Policies" },
  { pattern: /^\/policies\/new$/, view: newPolicyView, roles: ["CUSTOMER"], nav: "policies", title: "Buy a policy" },
  { pattern: /^\/claims$/, view: claimsView, roles: ALL, nav: "claims", title: "Claims" },
  { pattern: /^\/claims\/new$/, view: newClaimView, roles: ["CUSTOMER"], nav: "claims", title: "File a claim" },
  { pattern: /^\/claims\/(?<id>[\w-]+)$/, view: claimDetailView, roles: ALL, nav: "claims", title: "Claim" },
  { pattern: /^\/notifications$/, view: notificationsView, roles: ALL, nav: "notifications", title: "Notifications" },
  { pattern: /^\/profile$/, view: profileView, roles: ALL, nav: "profile", title: "Profile" },
  { pattern: /^\/admin\/staff$/, view: staffAdminView, roles: ["ADMIN"], nav: "staff", title: "Staff accounts" },
];

export const SHIELD = html`<svg viewBox="0 0 32 32" aria-hidden="true"><path d="M16 2 4 7v8c0 7.5 5.1 13.4 12 15 6.9-1.6 12-7.5 12-15V7z"/></svg>`;

function navItems(role) {
  const staff = STAFF.includes(role);
  return [
    { id: "dashboard", href: "#/dashboard", text: "Dashboard", icon: "dashboard" },
    { id: "claims", href: "#/claims", text: staff ? "Claims queue" : "My claims", icon: "claim" },
    { id: "policies", href: "#/policies", text: staff ? "Policies" : "My policies", icon: "policy" },
    { id: "notifications", href: "#/notifications", text: "Notifications", icon: "bell", count: true },
    { id: "profile", href: "#/profile", text: "Profile", icon: "user" },
    ...(role === "ADMIN"
      ? [{ id: "staff", href: "#/admin/staff", text: "Staff accounts", icon: "users", section: "Administration" }] : []),
  ];
}

function renderShell(app, user, active) {
  mount(app, html`
    <div class="shell">
      <aside class="sidebar" id="sidebar" aria-label="Main navigation">
        <div class="brand"><span class="brand-mark">${SHIELD}</span> SecureDrive</div>
        <nav class="nav">
          ${navItems(user.role).map((item) => html`
            ${item.section ? html`<div class="nav-section">${item.section}</div>` : ""}
            <a href="${item.href}" class="${item.id === active ? "active" : ""}"
              ${item.id === active ? html`aria-current="page"` : ""}>
              ${icon(item.icon)}<span class="label">${item.text}</span>
              ${item.count ? html`<span class="count hidden" id="unread-count"></span>` : ""}</a>`)}
        </nav>
        <div class="sidebar-foot">
          <div class="me"><span class="avatar">${initials(user.name)}</span>
            <div class="grow"><div class="who">${user.name}</div><div class="role">${label(user.role)} · ${user.email}</div></div></div>
          <button class="btn ghost sm" id="logout">${icon("logout", "sm")} Sign out</button>
        </div>
      </aside>
      <div class="backdrop" id="backdrop"></div>
      <div class="content">
        <header class="topbar">
          <div class="brand"><span class="brand-mark">${SHIELD}</span> SecureDrive</div>
          <button id="menu" aria-controls="sidebar" aria-expanded="false" aria-label="Open menu">${icon("menu")}</button>
        </header>
        <main class="main" id="view" tabindex="-1"></main>
      </div>
    </div>`);
  const sidebar = app.querySelector("#sidebar");
  const backdrop = app.querySelector("#backdrop");
  const menu = app.querySelector("#menu");
  const toggle = (open) => {
    sidebar.classList.toggle("open", open);
    backdrop.classList.toggle("open", open);
    menu.setAttribute("aria-expanded", String(open));
  };
  menu.addEventListener("click", () => toggle(!sidebar.classList.contains("open")));
  backdrop.addEventListener("click", () => toggle(false));
  app.querySelector("#logout").addEventListener("click", () => { session.clear(); window.location.hash = "#/login"; });
  return app.querySelector("#view");
}

async function refreshUnread() {
  const badgeEl = document.getElementById("unread-count");
  if (!badgeEl) return;
  try {
    const unread = mergeNotifications(await api("notification", "/notifications", { query: { unread_only: true } }));
    badgeEl.textContent = unread.length > 99 ? "99+" : unread.length;
    badgeEl.classList.toggle("hidden", unread.length === 0);
  } catch { /* the badge is best-effort */ }
}

async function route() {
  const app = document.getElementById("app");
  const [path, queryString = ""] = (window.location.hash.slice(1) || "/dashboard").split("?");
  const user = session.get();
  const match = ROUTES.map((r) => ({ r, m: path.match(r.pattern) })).find(({ m }) => m);

  if (!match) { window.location.hash = "#/dashboard"; return; }
  const { r: routeDef, m } = match;
  document.title = `${routeDef.title} · SecureDrive Insurance`;
  if (routeDef.public) {
    if (user) { window.location.hash = "#/dashboard"; return; }
    routeDef.view(app);
    return;
  }
  if (!user) { window.location.hash = "#/login"; return; }
  if (!routeDef.roles.includes(user.role)) { window.location.hash = "#/dashboard"; return; }

  const view = renderShell(app, user, routeDef.nav);
  mount(view, skeleton());
  refreshUnread();
  try {
    await routeDef.view(view, m.groups || {}, new URLSearchParams(queryString), refreshUnread);
    window.scrollTo(0, 0);
  } catch (error) {
    mount(view, html`<div class="card card-body"><div class="alert error">${icon("alert")}
      <div class="alert-body"><strong>Could not load this page.</strong>${error.message || ""}</div></div></div>`);
    toastError(error);
  }
}

window.addEventListener("hashchange", route);
route();
