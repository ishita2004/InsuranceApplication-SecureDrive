import { api, session } from "../api.js";
import { icon } from "../icons.js";
import {
  badge, date, daysUntil, emptyState, formJSON, html, label, modal, money, mount, toast, toastError, todayISO,
  widthClass, withBusy,
} from "../ui.js";

const RENEWAL_WINDOW_DAYS = 30;

function canRenew(policy, user) {
  if (policy.customer_id !== user.id) return false;
  return policy.status === "EXPIRED" || (policy.status === "ACTIVE" && daysUntil(policy.end_date) <= RENEWAL_WINDOW_DAYS);
}

const canCancel = (policy, user) => policy.status === "ACTIVE" && (policy.customer_id === user.id || user.role === "ADMIN");

function validity(policy) {
  const total = Math.max(1, daysUntil(policy.end_date) - daysUntil(policy.start_date));
  const left = daysUntil(policy.end_date);
  if (policy.status !== "ACTIVE") return html`<div class="small muted">${date(policy.start_date)} – ${date(policy.end_date)}</div>`;
  const remaining = Math.max(0, Math.min(1, left / total));
  const tone = left <= 7 ? "danger" : left <= RENEWAL_WINDOW_DAYS ? "warn" : "";
  return html`<div class="row spread small"><span class="muted">${date(policy.start_date)} – ${date(policy.end_date)}</span>
    <strong>${left} days left</strong></div><div class="meter"><span class="${widthClass(remaining)} ${tone}"></span></div>`;
}

function policyCard(p, user) {
  const two = p.vehicle.vehicle_type === "TWO_WHEELER";
  return html`<article class="card policy-card">
    <div class="policy-top">
      <span class="vehicle-icon">${icon(two ? "bike" : "car")}</span>
      <div class="grow">
        <div class="row spread"><span class="plate">${p.vehicle.registration_number}</span>${badge(p.status)}</div>
        <div class="strong">${p.vehicle.make} ${p.vehicle.model}</div>
        <div class="small muted">${p.vehicle.year} · ${two ? "Two-wheeler" : "Car"} · ${p.policy_number}</div>
      </div>
    </div>
    <div class="policy-meta">
      <div><div class="k">Cover</div><div class="v">${label(p.coverage_type)}</div></div>
      <div><div class="k">Insured value (IDV)</div><div class="v">${money(p.sum_insured)}</div></div>
      <div><div class="k">Annual premium</div><div class="v">${money(p.premium)}</div></div>
      <div><div class="k">Renewals</div><div class="v">${p.renewal_count}</div></div>
    </div>
    <div class="policy-validity">${validity(p)}</div>
    ${p.cancellation_reason ? html`<div class="policy-validity small muted">Cancelled: ${p.cancellation_reason}</div>` : ""}
    <div class="policy-foot">
      ${p.status === "ACTIVE" ? html`<a class="btn sm" href="#/claims/new">${icon("plus", "sm")} File a claim</a>` : html`<span></span>`}
      <div class="row">
        ${canRenew(p, user) ? html`<button class="btn sm" data-renew="${p.id}">${icon("refresh", "sm")} Renew</button>` : ""}
        ${canCancel(p, user) ? html`<button class="btn sm secondary" data-cancel="${p.id}">Cancel</button>` : ""}
      </div>
    </div>
  </article>`;
}

function staffTable(policies, user) {
  return html`<div class="card"><div class="table-wrap"><table class="rtable">
    <thead><tr><th>Policy</th><th>Vehicle</th><th>Cover</th><th class="num">Sum insured</th><th class="num">Premium</th>
      <th>Valid until</th><th>Status</th><th></th></tr></thead>
    <tbody>${policies.map((p) => html`<tr>
      <td class="primary"><span class="cell-title">${p.policy_number}</span></td>
      <td data-label="Vehicle"><span class="plate">${p.vehicle.registration_number}</span>
        <span class="cell-sub">${p.vehicle.make} ${p.vehicle.model}</span></td>
      <td data-label="Cover">${label(p.coverage_type)}</td>
      <td data-label="Sum insured" class="num">${money(p.sum_insured)}</td>
      <td data-label="Premium" class="num">${money(p.premium)}</td>
      <td data-label="Valid until">${date(p.end_date)}</td>
      <td data-label="Status">${badge(p.status)}</td>
      <td data-label="">${canCancel(p, user) ? html`<button class="btn sm secondary" data-cancel="${p.id}">Cancel</button>` : ""}</td>
    </tr>`)}</tbody></table></div></div>`;
}

export async function policiesView(root) {
  const user = session.get();
  const staff = session.isStaff();
  const policies = await api("policy", "/policies");
  const order = { ACTIVE: 0, EXPIRED: 1, CANCELLED: 2 };
  policies.sort((a, b) => order[a.status] - order[b.status]);
  mount(root, html`
    <div class="page-head">
      <div><h1>${staff ? "Policies" : "My policies"}</h1>
        <p class="muted">${staff ? `${policies.length} policies across all customers.` : "Your vehicles and their cover."}</p></div>
      ${staff ? "" : html`<a class="btn" href="#/policies/new">${icon("plus", "sm")} Buy a policy</a>`}
    </div>
    ${!policies.length ? html`<div class="card">${emptyState("policy", "No policies yet",
        staff ? "" : html`Get an instant quote — it takes under a minute. <a href="#/policies/new">Start now</a>`)}</div>`
      : staff ? staffTable(policies, user) : html`<div class="policy-grid">${policies.map((p) => policyCard(p, user))}</div>`}`);

  root.querySelectorAll("[data-cancel]").forEach((button) => button.addEventListener("click", async () => {
    const result = await modal({
      title: "Cancel policy", confirmText: "Cancel policy", danger: true,
      body: html`<div class="alert warn">${icon("alert")}<div class="alert-body">A cancelled policy can't be renewed or
        reinstated, and claims can no longer be filed against it.</div></div>
        <div class="field"><label class="req" for="reason">Reason</label>
        <input id="reason" name="reason" minlength="3" maxlength="200" required placeholder="e.g. Sold the vehicle"></div>`,
    });
    if (!result) return;
    try {
      await api("policy", `/policies/${button.dataset.cancel}/cancel`, { method: "POST", json: { reason: result.get("reason") } });
      toast("Policy cancelled", "ok");
      policiesView(root);
    } catch (error) { toastError(error); }
  }));

  root.querySelectorAll("[data-renew]").forEach((button) => button.addEventListener("click", () =>
    withBusy(button, async () => {
      try {
        const policy = await api("policy", `/policies/${button.dataset.renew}/renew`, { method: "POST" });
        toast(`Renewed until ${date(policy.end_date)} for ${money(policy.premium)}`, "ok");
        policiesView(root);
      } catch (error) { toastError(error); }
    })));
}

export function newPolicyView(root) {
  const year = new Date().getFullYear();
  const maxStart = new Date();
  maxStart.setDate(maxStart.getDate() + 60);
  mount(root, html`
    <div class="page-head"><div><div class="crumbs"><a href="#/policies">Policies</a> / New</div><h1>Buy a policy</h1>
      <p class="muted">Tell us about the vehicle and get an instant quote.</p></div></div>
    <div class="detail-grid">
      <form class="card card-body form" id="policy-form">
        <div class="form-grid">
          <div class="section-title">Vehicle</div>
          <div class="field full"><span class="strong small">Vehicle type</span><div class="choice-grid">
            <label class="choice"><input type="radio" name="vehicle_type" value="CAR" checked>${icon("car")}
              <div><strong>Car</strong><span>Hatchback, sedan, SUV</span></div></label>
            <label class="choice"><input type="radio" name="vehicle_type" value="TWO_WHEELER">${icon("bike")}
              <div><strong>Two-wheeler</strong><span>Scooter or motorcycle · 40% cheaper</span></div></label>
          </div></div>
          <div class="field"><label class="req" for="registration_number">Registration number</label>
            <input id="registration_number" name="registration_number" placeholder="MH12AB1234" required autocapitalize="characters"
              pattern="[A-Za-z]{2}[ \\-]?[0-9]{1,2}[ \\-]?[A-Za-z]{0,3}[ \\-]?[0-9]{4}"></div>
          <div class="field"><label class="req" for="year">Manufacturing year</label>
            <select id="year" name="year">${Array.from({ length: year - 1989 }, (_, i) => year - i)
              .map((y) => html`<option>${y}</option>`)}</select></div>
          <div class="field"><label class="req" for="make">Make</label>
            <input id="make" name="make" maxlength="50" placeholder="e.g. Maruti Suzuki" required></div>
          <div class="field"><label class="req" for="model">Model</label>
            <input id="model" name="model" maxlength="50" placeholder="e.g. Swift" required></div>
          <div class="section-title">Cover</div>
          <div class="field full"><span class="strong small">Coverage</span><div class="choice-grid">
            <label class="choice"><input type="radio" name="coverage_type" value="COMPREHENSIVE" checked>${icon("policy")}
              <div><strong>Comprehensive</strong><span>Own damage, theft, fire, floods + third party</span></div></label>
            <label class="choice"><input type="radio" name="coverage_type" value="THIRD_PARTY">${icon("users")}
              <div><strong>Third party only</strong><span>Legal minimum — covers others, not your vehicle</span></div></label>
          </div></div>
          <div class="field"><label class="req" for="sum_insured">Insured declared value (₹)</label>
            <input id="sum_insured" name="sum_insured" type="number" min="10000" max="50000000" step="1000" required
              placeholder="e.g. 600000"><span class="help">Roughly the vehicle's current market value.</span></div>
          <div class="field"><label for="start_date">Cover starts</label>
            <input id="start_date" name="start_date" type="date" value="${todayISO()}" min="${todayISO()}"
              max="${maxStart.toLocaleDateString("en-CA")}"><span class="help">Up to 60 days ahead.</span></div>
        </div>
        <div class="row"><button class="btn" type="submit" id="quote-btn">${icon("rupee", "sm")} Get quote</button></div>
      </form>
      <div class="stack" id="quote-panel">
        <div class="card card-body stack"><h2>${icon("rupee")} Your quote</h2>
          <p class="muted small">Premium = insured value × base rate (3% comprehensive, 1.5% third party) × vehicle-age
          factor × vehicle-type factor. Minimum ₹1,000.</p>
          <div class="empty">${icon("info", "lg")}<span class="small">Fill in the details and press “Get quote”.</span></div></div>
      </div>
    </div>`);

  const form = root.querySelector("#policy-form");
  const panel = root.querySelector("#quote-panel");
  const payload = () => {
    const f = formJSON(form);
    return {
      vehicle: { registration_number: f.registration_number.replace(/[\s-]/g, "").toUpperCase(), make: f.make,
        model: f.model, year: Number(f.year), vehicle_type: f.vehicle_type },
      coverage_type: f.coverage_type, sum_insured: f.sum_insured,
    };
  };
  form.addEventListener("input", () => { if (panel.dataset.quoted) panel.dataset.stale = "1"; });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    const body = payload();
    await withBusy(root.querySelector("#quote-btn"), async () => {
      try {
        const quote = await api("policy", "/policies/quote", { method: "POST", json: body });
        delete panel.dataset.stale;
        panel.dataset.quoted = "1";
        mount(panel, html`<div class="quote">
          <div><div class="muted small">Annual premium</div><div class="premium">${money(quote.premium)}</div>
            <div class="small muted">for ${body.vehicle.make} ${body.vehicle.model} · <span class="plate">${body.vehicle.registration_number}</span></div></div>
          <div class="divider"></div>
          <dl class="kv small">
            <dt>Insured value</dt><dd>${money(quote.sum_insured)}</dd>
            <dt>Base rate (${label(body.coverage_type)})</dt><dd>${(Number(quote.breakdown.base_rate) * 100).toFixed(1)}%</dd>
            <dt>Vehicle age factor</dt><dd>× ${quote.breakdown.age_factor}</dd>
            <dt>Vehicle type factor</dt><dd>× ${quote.breakdown.type_factor}</dd>
          </dl>
          <button class="btn block" id="buy-btn">${icon("check", "sm")} Buy this policy</button>
          <p class="tiny muted">Cover runs for 12 months from the start date.</p></div>`);
        panel.querySelector("#buy-btn").addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
          if (panel.dataset.stale) { toast("Details changed — please get a fresh quote first.", "error"); return; }
          try {
            const startDate = formJSON(form).start_date;
            const policy = await api("policy", "/policies", { method: "POST",
              json: { ...body, ...(startDate ? { start_date: startDate } : {}) } });
            toast(`Policy ${policy.policy_number} is active`, "ok");
            window.location.hash = "#/policies";
          } catch (error) { toastError(error); }
        }));
      } catch (error) { toastError(error); }
    });
  });
}
