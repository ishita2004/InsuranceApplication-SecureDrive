import { api, session } from "../api.js";
import { icon } from "../icons.js";
import { emptyState, formJSON, html, label, money, mount, toast, toastError, todayISO, withBusy } from "../ui.js";
import { FIR_REQUIRED_ABOVE, bindRowLinks, claimRows } from "./dashboard.js";

export { FIR_REQUIRED_ABOVE };
const STATUSES = ["SUBMITTED", "IN_REVIEW", "APPROVED", "REJECTED", "CLOSED"];

export async function claimsView(root, params, query) {
  const staff = session.isStaff();
  const status = query.get("status") || "";
  const claims = await api("claim", "/claims", { query: { status } });
  mount(root, html`
    <div class="page-head">
      <div><h1>${staff ? "Claims queue" : "My claims"}</h1>
        <p class="muted">${staff ? "Every claim across the portfolio." : "Track the progress of your claims."}</p></div>
      ${staff ? "" : html`<a class="btn" href="#/claims/new">${icon("plus", "sm")} File a claim</a>`}
    </div>
    <div class="row spread">
      <div class="segmented" role="group" aria-label="Filter by status">
        <button type="button" data-status="" class="${status ? "" : "on"}" aria-pressed="${!status}">All</button>
        ${STATUSES.map((s) => html`<button type="button" data-status="${s}" class="${s === status ? "on" : ""}"
          aria-pressed="${s === status}">${label(s)}</button>`)}
      </div>
      <div class="input-icon">${icon("search", "sm")}<input id="claim-search" type="search"
        placeholder="Search claim, policy, category…" aria-label="Search claims"></div>
    </div>
    <div class="card" id="claims-table">${claimRows(claims, { staff, empty: status ? `No ${label(status).toLowerCase()} claims.`
      : "No claims yet." })}</div>`);

  root.querySelectorAll("[data-status]").forEach((b) => b.addEventListener("click", () => {
    window.location.hash = b.dataset.status ? `#/claims?status=${b.dataset.status}` : "#/claims";
  }));
  const table = root.querySelector("#claims-table");
  root.querySelector("#claim-search").addEventListener("input", (e) => {
    const q = e.target.value.trim().toLowerCase();
    const filtered = claims.filter((c) => !q || [c.claim_number, c.policy_number, c.classification.category,
      c.incident_location, c.status].some((v) => String(v).toLowerCase().replaceAll("_", " ").includes(q)));
    mount(table, filtered.length || !q ? claimRows(filtered, { staff }) : emptyState("search", "No matching claims"));
    bindRowLinks(table);
  });
  bindRowLinks(root);
}

export async function newClaimView(root) {
  const policies = (await api("policy", "/policies")).filter((p) => p.status === "ACTIVE");
  if (!policies.length) {
    mount(root, html`<div class="page-head"><h1>File a claim</h1></div>
      <div class="card">${emptyState("policy", "You need an active policy first",
        html`Claims can only be filed against active cover. <a href="#/policies/new">Buy a policy</a>`)}</div>`);
    return;
  }
  mount(root, html`
    <div class="page-head"><div><div class="crumbs"><a href="#/claims">Claims</a> / New</div><h1>File a claim</h1>
      <p class="muted">Takes about 3 minutes. An adjuster reviews every claim.</p></div></div>
    <div class="detail-grid">
      <form class="card card-body form" id="claim-form">
        <div class="form-grid">
          <div class="section-title">Which vehicle?</div>
          <div class="field full"><label class="req" for="policy_id">Policy</label>
            <select id="policy_id" name="policy_id">${policies.map((p) => html`<option value="${p.id}">
              ${p.vehicle.registration_number} · ${p.vehicle.make} ${p.vehicle.model} (${p.policy_number})</option>`)}</select>
            <span class="help" id="policy-help"></span></div>
          <div class="section-title">What happened?</div>
          <div class="field"><label class="req" for="incident_date">Incident date</label>
            <input id="incident_date" name="incident_date" type="date" max="${todayISO()}" value="${todayISO()}" required></div>
          <div class="field"><label class="req" for="incident_location">Location</label>
            <input id="incident_location" name="incident_location" minlength="3" maxlength="200"
              placeholder="e.g. FC Road, Pune" required></div>
          <div class="field full"><label class="req" for="description">Description</label>
            <textarea id="description" name="description" minlength="20" maxlength="2000" required
              placeholder="Describe the incident and the damage in your own words — what happened, where, and what was damaged."></textarea>
            <span class="help" id="desc-count">0 / 2000 · minimum 20 characters</span></div>
          <div class="section-title">Amount & police report</div>
          <div class="field"><label class="req" for="claimed_amount">Claimed amount (₹)</label>
            <input id="claimed_amount" name="claimed_amount" type="number" min="1" step="0.01" required>
            <span class="help" id="amount-help"></span></div>
          <div class="field"><label id="fir-label" for="fir_number">FIR number</label>
            <input id="fir_number" name="fir_number" pattern="[A-Za-z0-9\\/\\-]{3,30}" placeholder="FIR/123/2026">
            <span class="help">Required above ₹50,000.</span></div>
        </div>
        <div class="row"><button class="btn" type="submit">${icon("check", "sm")} Submit claim</button>
          <a class="btn secondary" href="#/claims">Cancel</a></div>
      </form>
      <aside class="stack">
        <div class="card card-body stack">
          <h2>${icon("info")} Before you submit</h2>
          <ul class="checklist small">
            <li><span class="check-icon ok">${icon("check")}</span><span>Make sure everyone is safe and note the location.</span></li>
            <li><span class="check-icon ok">${icon("check")}</span><span>Take photos of the damage — you can upload them right after submitting.</span></li>
            <li><span class="check-icon wait">${icon("alert")}</span><span>For theft or claims above ₹50,000, file an FIR at the nearest police station.</span></li>
            <li><span class="check-icon ok">${icon("check")}</span><span>Keep repair estimates and invoices.</span></li>
          </ul>
        </div>
        <div class="alert info">${icon("spark")}<div class="alert-body"><strong>Instant triage</strong>
          Your description is classified automatically to route it to the right adjuster. A person makes every decision.</div></div>
      </aside>
    </div>`);

  const form = root.querySelector("#claim-form");
  const byId = Object.fromEntries(policies.map((p) => [p.id, p]));
  const amount = form.querySelector("#claimed_amount");
  const fir = form.querySelector("#fir_number");
  const syncAmount = () => {
    const value = Number(amount.value || 0);
    const needsFir = value > FIR_REQUIRED_ABOVE;
    fir.required = needsFir;
    form.querySelector("#fir-label").classList.toggle("req", needsFir);
    const help = form.querySelector("#amount-help");
    help.textContent = needsFir ? "Above ₹50,000 — FIR number required now, FIR copy before approval."
      : `Up to ${money(byId[form.policy_id.value].sum_insured)} (your insured value).`;
    help.classList.toggle("warn", needsFir);
  };
  const syncPolicy = () => {
    const policy = byId[form.policy_id.value];
    const incident = form.querySelector("#incident_date");
    incident.min = policy.start_date;
    incident.max = policy.end_date < todayISO() ? policy.end_date : todayISO();
    amount.max = policy.sum_insured;
    form.querySelector("#policy-help").textContent =
      `${label(policy.coverage_type)} cover · insured value ${money(policy.sum_insured)}`;
    syncAmount();
  };
  form.policy_id.addEventListener("change", syncPolicy);
  amount.addEventListener("input", syncAmount);
  form.description.addEventListener("input", (e) => {
    root.querySelector("#desc-count").textContent = `${e.target.value.length} / 2000 · minimum 20 characters`;
  });
  syncPolicy();

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    const body = formJSON(form);
    if (!body.fir_number) delete body.fir_number;
    await withBusy(form.querySelector("button[type=submit]"), async () => {
      try {
        const claim = await api("claim", "/claims", { method: "POST", json: body });
        toast(`Claim ${claim.claim_number} submitted`, "ok");
        window.location.hash = `#/claims/${claim.id}`;
      } catch (error) { toastError(error); }
    });
  });
}
