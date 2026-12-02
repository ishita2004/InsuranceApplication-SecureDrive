import { api, session } from "../api.js";
import { icon } from "../icons.js";
import {
  ago, badge, colorOf, date, daysUntil, emptyState, html, label, mergeNotifications, money, mount, widthClass,
} from "../ui.js";

export const FIR_REQUIRED_ABOVE = 50000;
const OPEN = new Set(["SUBMITTED", "IN_REVIEW", "APPROVED"]);

export const stat = (iconName, color, title, value, hint = "") => html`
  <div class="card stat"><span class="stat-icon ${color}">${icon(iconName)}</span>
    <div><div class="label">${title}</div><div class="value">${value}</div><div class="hint">${hint}</div></div></div>`;

export function claimRows(claims, { staff = false, empty = "No claims yet." } = {}) {
  if (!claims.length) return emptyState("claim", empty);
  return html`<div class="table-wrap"><table class="rtable">
    <thead><tr><th>Claim</th><th>Category</th><th>Severity</th><th class="num">Amount</th>
      <th>Status</th>${staff ? html`<th>Fraud risk</th><th>Age</th>` : html`<th>Updated</th>`}</tr></thead>
    <tbody>${claims.map((c) => html`
      <tr class="clickable" data-href="#/claims/${c.id}" tabindex="0">
        <td class="primary"><a class="cell-title" href="#/claims/${c.id}">${c.claim_number}</a>
          <div class="cell-sub">${c.policy_number} · incident ${date(c.incident_date)}</div></td>
        <td data-label="Category">${label(c.classification.category)}</td>
        <td data-label="Severity">${badge(c.classification.severity)}</td>
        <td data-label="Amount" class="num">${money(c.claimed_amount)}</td>
        <td data-label="Status">${badge(c.status)}</td>
        ${staff ? html`<td data-label="Fraud risk">${c.fraud?.risk_level ? badge(c.fraud.risk_level)
          : html`<span class="faint small">pending</span>`}</td><td data-label="Age" class="small muted">${ago(c.created_at)}</td>`
          : html`<td data-label="Updated" class="small muted">${ago(c.updated_at)}</td>`}
      </tr>`)}</tbody></table></div>`;
}

export function bindRowLinks(root) {
  root.querySelectorAll("tr[data-href]").forEach((row) => {
    const go = () => { window.location.hash = row.dataset.href; };
    row.addEventListener("click", (e) => { if (!e.target.closest("a, button")) go(); });
    row.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
  });
}

function bars(rows, total) {
  return html`<div class="bars">${rows.map(([name, n, color]) => html`<div class="bar-row">
    <span class="muted">${label(name)}</span>
    <div class="meter"><span class="${widthClass(total ? n / total : 0)} c-${color}"></span></div>
    <span class="n">${n}</span></div>`)}</div>`;
}

export async function dashboardView(root) {
  const user = session.get();
  if (session.isStaff()) return staffDashboard(root, user);
  const [policies, claims, rawNotifications] = await Promise.all([
    api("policy", "/policies"), api("claim", "/claims"), api("notification", "/notifications", { query: { unread_only: true } }),
  ]);
  const notifications = mergeNotifications(rawNotifications);
  const active = policies.filter((p) => p.status === "ACTIVE");
  const open = claims.filter((c) => OPEN.has(c.status));
  const tasks = [
    ...claims.filter((c) => OPEN.has(c.status) && Number(c.claimed_amount) > FIR_REQUIRED_ABOVE && !c.has_fir_document)
      .map((c) => ({ icon: "upload", color: "amber", title: `Upload the FIR for ${c.claim_number}`,
        text: "Claims above ₹50,000 can't be approved without it.", href: `#/claims/${c.id}`, cta: "Upload" })),
    ...policies.filter((p) => p.status === "EXPIRED" || (p.status === "ACTIVE" && daysUntil(p.end_date) <= 30))
      .map((p) => ({ icon: "clock", color: "blue", title: `Renew ${p.vehicle.registration_number}`,
        text: p.status === "EXPIRED" ? "This policy has expired — you are not covered."
          : `Cover ends in ${daysUntil(p.end_date)} days.`, href: "#/policies", cta: "Renew" })),
  ];

  mount(root, html`
    <div class="page-head">
      <div><h1>Hello, ${user.name.split(" ")[0]} 👋</h1><p class="muted">Here is your cover and claims at a glance.</p></div>
      <div class="row"><a class="btn secondary" href="#/policies/new">${icon("policy", "sm")} Buy a policy</a>
        <a class="btn" href="#/claims/new">${icon("plus", "sm")} File a claim</a></div>
    </div>
    <div class="grid grid-4">
      ${stat("policy", "teal", "Active policies", active.length, `${policies.length} in total`)}
      ${stat("claim", "blue", "Open claims", open.length, `${claims.length} filed overall`)}
      ${stat("rupee", "violet", "Sum insured", money(active.reduce((s, p) => s + Number(p.sum_insured), 0)), "across active cover")}
      ${stat("bell", "amber", "Unread", notifications.length, html`<a href="#/notifications">View notifications</a>`)}
    </div>
    ${tasks.length ? html`<div class="card"><div class="card-head"><h2>${icon("alert")} Needs your attention</h2></div>
      <div class="card-body tasks">${tasks.map((t) => html`<div class="task">
        <span class="stat-icon ${t.color}">${icon(t.icon)}</span>
        <div class="grow"><strong>${t.title}</strong><div class="small muted">${t.text}</div></div>
        <a class="btn sm secondary" href="${t.href}">${t.cta}</a></div>`)}</div></div>` : ""}
    <div class="card">
      <div class="card-head"><h2>${icon("claim")} Recent claims</h2><a href="#/claims">All claims</a></div>
      ${claimRows(claims.slice(0, 5), { empty: "No claims yet — we hope it stays that way." })}
    </div>`);
  bindRowLinks(root);
}

async function staffDashboard(root, user) {
  const claims = await api("claim", "/claims");
  const count = (status) => claims.filter((c) => c.status === status).length;
  const queue = claims.filter((c) => c.status === "SUBMITTED" || c.status === "IN_REVIEW")
    .sort((a, b) => a.created_at.localeCompare(b.created_at));
  const highRisk = claims.filter((c) => c.fraud?.risk_level === "HIGH" && OPEN.has(c.status));
  const exposure = claims.filter((c) => OPEN.has(c.status)).reduce((s, c) => s + Number(c.claimed_amount), 0);
  const byStatus = ["SUBMITTED", "IN_REVIEW", "APPROVED", "REJECTED", "CLOSED"].map((s) => [s, count(s), colorOf(s)]);
  const categories = {};
  claims.forEach((c) => { categories[c.classification.category] = (categories[c.classification.category] || 0) + 1; });
  const byCategory = Object.entries(categories).sort((a, b) => b[1] - a[1]).map(([k, n]) => [k, n, "blue"]);

  mount(root, html`
    <div class="page-head">
      <div><h1>Claims operations</h1><p class="muted">Good to see you, ${user.name.split(" ")[0]}.
        ${queue.length ? `${queue.length} claim${queue.length === 1 ? "" : "s"} waiting for action.` : "The queue is clear."}</p></div>
      <a class="btn" href="#/claims">${icon("claim", "sm")} Open claims queue</a>
    </div>
    <div class="grid grid-4">
      ${stat("clock", "blue", "Awaiting triage", count("SUBMITTED"), "status submitted")}
      ${stat("search", "amber", "In review", count("IN_REVIEW"), "being assessed")}
      ${stat("rupee", "violet", "Open exposure", money(exposure), "claimed on open claims")}
      ${stat("shieldAlert", "red", "High fraud risk", highRisk.length, "open claims flagged")}
    </div>
    <div class="grid grid-2">
      <div class="card"><div class="card-head"><h2>${icon("chart")} Claims by status</h2></div>
        <div class="card-body">${claims.length ? bars(byStatus, claims.length) : emptyState("chart", "No claims yet")}</div></div>
      <div class="card"><div class="card-head"><h2>${icon("spark")} Claims by AI category</h2></div>
        <div class="card-body">${claims.length ? bars(byCategory, claims.length) : emptyState("chart", "No claims yet")}</div></div>
    </div>
    <div class="card"><div class="card-head"><h2>${icon("clock")} Needs action</h2><span class="muted small">oldest first</span></div>
      ${claimRows(queue.slice(0, 10), { staff: true, empty: "Nothing waiting — the queue is clear." })}</div>
    ${highRisk.length ? html`<div class="card"><div class="card-head"><h2>${icon("shieldAlert")} High-risk claims</h2></div>
      ${claimRows(highRisk, { staff: true })}</div>` : ""}`);
  bindRowLinks(root);
}
