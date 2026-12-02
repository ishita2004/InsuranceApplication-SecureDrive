import { ApiError, api, session } from "../api.js";
import { icon } from "../icons.js";
import {
  ago, badge, bindDropzone, date, datetime, emptyState, html, initials, label, modal, money, mount, toast, toastError,
  widthClass, withBusy,
} from "../ui.js";
import { FIR_REQUIRED_ABOVE } from "./dashboard.js";

const TRANSITIONS = {
  SUBMITTED: ["IN_REVIEW", "REJECTED"],
  IN_REVIEW: ["APPROVED", "REJECTED"],
  APPROVED: ["CLOSED"],
  REJECTED: ["CLOSED"],
  CLOSED: [],
};
const ACTION = {
  IN_REVIEW: { text: "Start review", cls: "", icon: "search" },
  APPROVED: { text: "Approve", cls: "success", icon: "check" },
  REJECTED: { text: "Reject", cls: "danger", icon: "x" },
  CLOSED: { text: "Close claim", cls: "secondary", icon: "check" },
};
const DOC_TYPES = ["FIR", "PHOTO", "REPAIR_ESTIMATE", "DRIVING_LICENSE", "REGISTRATION_CERTIFICATE", "MEDICAL_REPORT", "OTHER"];

const optional = (promise) => promise.catch((error) => {
  if (error instanceof ApiError && error.status === 404) return null;
  throw error;
});

const sizeText = (bytes) => (bytes > 1_048_576 ? `${(bytes / 1_048_576).toFixed(1)} MB` : `${Math.ceil(bytes / 1024)} KB`);

export async function claimDetailView(root, { id }) {
  const user = session.get();
  const staff = session.isStaff();
  const [claim, history, documents] = await Promise.all([
    api("claim", `/claims/${id}`), api("claim", `/claims/${id}/history`), api("document", `/claims/${id}/documents`),
  ]);
  const [assessment, customer] = staff ? await Promise.all([
    optional(api("fraud", `/fraud/assessments/${id}`)), optional(api("customer", `/customers/${claim.customer_id}`)),
  ]) : [null, null];
  const owner = claim.customer_id === user.id;
  const firNeeded = Number(claim.claimed_amount) > FIR_REQUIRED_ABOVE;

  mount(root, html`
    <div class="page-head">
      <div>
        <div class="crumbs"><a href="#/claims">Claims</a> / ${claim.claim_number}</div>
        <div class="title-row"><h1>${claim.claim_number}</h1>${badge(claim.status)}</div>
        <p class="muted">Filed ${datetime(claim.created_at)} · policy ${claim.policy_number}</p>
      </div>
      <div class="row"><div class="hero-amount">${money(claim.claimed_amount)}</div>
        <button class="btn secondary" id="refresh" aria-label="Refresh">${icon("refresh", "sm")}</button></div>
    </div>
    <div class="card">${stepper(claim, history)}</div>
    <div class="detail-grid">
      <div class="stack">
        ${summaryCard(claim)}
        ${documentsCard(claim, documents, owner, firNeeded)}
        ${timelineCard(history)}
      </div>
      <div class="stack side">
        ${staff ? actionsCard(claim, firNeeded) : customerGuidance(claim, firNeeded)}
        ${staff ? copilotCard() : ""}
        ${triageCard(claim)}
        ${staff ? fraudCard(claim, assessment) : ""}
        ${staff && customer ? customerCard(customer) : ""}
      </div>
    </div>`);

  const reload = () => claimDetailView(root, { id });
  root.querySelector("#refresh").addEventListener("click", reload);
  bindDocuments(root, claim, reload);
  if (staff) {
    bindStaffActions(root, claim, reload);
    bindCopilot(root, claim);
  }
}

function stepper(claim, history) {
  const decided = [...history].reverse().find((h) => h.to_status === "APPROVED" || h.to_status === "REJECTED");
  const decision = decided?.to_status;
  // Steps before `current` are complete; `current` is the step the claim is waiting on.
  const current = { SUBMITTED: 1, IN_REVIEW: 1, APPROVED: 3, REJECTED: 3, CLOSED: 4 }[claim.status];
  const when = (status) => history.find((h) => h.to_status === status)?.created_at;
  const steps = [
    { title: "Submitted", sub: ago(when("SUBMITTED")), icon: "claim" },
    { title: "In review", sub: when("IN_REVIEW") ? ago(when("IN_REVIEW")) : "with an adjuster", icon: "search" },
    { title: decision ? label(decision) : "Decision", sub: decision ? ago(decided.created_at) : "approve or reject",
      icon: decision === "REJECTED" ? "x" : "check", rejected: decision === "REJECTED" },
    { title: "Closed", sub: when("CLOSED") ? ago(when("CLOSED")) : "settled", icon: "policy" },
  ];
  return html`<ol class="stepper" aria-label="Claim progress">${steps.map((s, i) => {
    const state = i < current ? (s.rejected ? "rejected" : "done") : i === current ? "current" : "";
    return html`<li class="step ${state}" ${i === current ? html`aria-current="step"` : ""}>
      <span class="dot">${icon(state === "done" ? "check" : s.icon, "sm")}</span>
      <span class="step-label">${s.title}</span><span class="step-sub">${s.sub}</span></li>`;
  })}</ol>`;
}

function summaryCard(claim) {
  return html`<div class="card">
    <div class="card-head"><h2>${icon("claim")} Claim details</h2></div>
    <div class="card-body stack">
      <dl class="kv">
        <dt>Incident date</dt><dd>${date(claim.incident_date)}</dd>
        <dt>Location</dt><dd>${claim.incident_location}</dd>
        <dt>Claimed amount</dt><dd><strong>${money(claim.claimed_amount)}</strong></dd>
        <dt>FIR number</dt><dd>${claim.fir_number ? html`<span class="code">${claim.fir_number}</span>`
          : html`<span class="faint">not provided</span>`}</dd>
      </dl>
      <div><h3>What happened</h3><p class="muted">${claim.description}</p></div>
    </div></div>`;
}

function triageCard(claim) {
  const c = claim.classification;
  return html`<div class="card"><div class="card-head"><h2>${icon("spark")} AI triage</h2>
    <span class="chip">${c.source === "llm" ? "AI model" : "Rules engine"}</span></div>
    <div class="card-body stack">
      <div class="row spread"><div><div class="small muted">Category</div><div class="strong">${label(c.category)}</div></div>
        <div><div class="small muted">Severity</div>${badge(c.severity)}</div></div>
      <div><div class="row spread small"><span class="muted">Confidence</span><strong>${Math.round(c.confidence * 100)}%</strong></div>
        <div class="meter"><span class="${widthClass(c.confidence)}"></span></div></div>
      <p class="tiny faint">Advisory only — used to route the claim. A person makes every decision.</p>
    </div></div>`;
}

function docIcon(d) {
  return d.content_type.startsWith("image/") ? "image" : "file";
}

function documentsCard(claim, documents, owner, firNeeded) {
  const canUpload = owner && claim.status !== "CLOSED";
  const needFir = firNeeded && !claim.has_fir_document;
  return html`<div class="card">
    <div class="card-head"><h2>${icon("file")} Documents</h2><span class="muted small">${documents.length} uploaded</span></div>
    ${documents.length ? documents.map((d) => html`<div class="doc">
      <div class="doc-main"><span class="doc-icon">${icon(docIcon(d))}</span>
        <div class="grow">
          <div class="row"><strong>${label(d.doc_type)}</strong>${badge(d.validation.status)}</div>
          <div class="small muted">${d.filename} · ${sizeText(d.size_bytes)} · ${ago(d.created_at)}</div>
          ${d.validation.issues.map((i) => html`<div class="doc-issue">${icon("alert", "sm")}
            <span>${i.message} <span class="code">${i.code}</span></span></div>`)}
        </div></div>
      <button class="btn sm secondary" data-download="${d.id}" data-name="${d.filename}" aria-label="Download ${d.filename}">
        ${icon("download", "sm")}</button>
    </div>`) : emptyState("file", "No documents yet", canUpload ? "Add photos, your FIR and repair estimates below." : "")}
    ${canUpload ? html`<form class="card-body form" id="upload-form">
      ${needFir ? html`<div class="alert warn">${icon("alert")}<div class="alert-body"><strong>FIR copy needed</strong>
        This claim is above ₹50,000, so it can't be approved until the FIR is uploaded.</div></div>` : ""}
      <div class="field"><label for="doc_type">Document type</label>
        <select id="doc_type" name="doc_type">${DOC_TYPES.map((t) => html`<option value="${t}"
          ${t === "FIR" && needFir ? html`selected` : ""}>${label(t)}</option>`)}</select></div>
      <label class="dropzone" for="file">
        ${icon("upload")}
        <strong data-caption>Drop a file here or click to browse</strong>
        <span class="small muted">PDF, JPEG or PNG · up to 10 MB</span>
        <input id="file" name="file" type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" required>
      </label>
      <div><button class="btn" type="submit">${icon("upload", "sm")} Upload document</button></div>
    </form>` : ""}
  </div>`;
}

function timelineCard(history) {
  return html`<div class="card"><div class="card-head"><h2>${icon("clock")} Activity</h2></div><div class="card-body">
    <ul class="timeline">${[...history].reverse().map((h) => html`<li>
      <div class="row">${badge(h.to_status)}<span class="small muted">${h.from_status ? `from ${label(h.from_status)}` : "claim filed"}</span></div>
      <div class="small faint">${datetime(h.created_at)} · by ${label(h.actor_role).toLowerCase()}</div>
      ${h.reason ? html`<div class="small">“${h.reason}”</div>` : ""}
    </li>`)}</ul></div></div>`;
}

function customerGuidance(claim, firNeeded) {
  const next = {
    SUBMITTED: ["An adjuster will pick up your claim shortly.", "clock"],
    IN_REVIEW: ["An adjuster is assessing your claim. Make sure all documents are uploaded.", "search"],
    APPROVED: ["Your claim is approved. Settlement is being processed.", "check"],
    REJECTED: ["Your claim was rejected. See the activity log for the reason.", "x"],
    CLOSED: ["This claim is closed.", "policy"],
  }[claim.status];
  return html`<div class="card"><div class="card-head"><h2>${icon("info")} What happens next</h2></div><div class="card-body stack">
    <div class="row"><span class="stat-icon teal">${icon(next[1])}</span><p class="grow">${next[0]}</p></div>
    ${firNeeded ? html`<div class="alert ${claim.has_fir_document ? "ok" : "warn"}">${icon(claim.has_fir_document ? "check" : "alert")}
      <div class="alert-body">${claim.has_fir_document ? "FIR document received." : "FIR document still needed (claims above ₹50,000)."}</div></div>` : ""}
  </div></div>`;
}

function check(state, title, detail) {
  const iconName = { ok: "check", bad: "x", wait: "clock", na: "minus" }[state];
  return html`<li><span class="check-icon ${state}">${icon(iconName)}</span>
    <div><div class="strong small">${title}</div><div class="tiny muted">${detail}</div></div></li>`;
}

function actionsCard(claim, firNeeded) {
  const fraud = claim.fraud;
  const targets = TRANSITIONS[claim.status];
  const firState = !firNeeded ? "na" : claim.has_fir_document ? "ok" : "bad";
  const assessState = !fraud.review_required ? (fraud.score !== null ? "ok" : "na") : fraud.score !== null ? "ok" : "wait";
  const riskState = !fraud.risk_level ? "wait" : fraud.risk_level === "HIGH" ? "bad" : "ok";
  const blocked = firState === "bad" || riskState === "bad" || (fraud.review_required && fraud.score === null);
  return html`<div class="card"><div class="card-head"><h2>${icon("policy")} Adjuster actions</h2></div><div class="card-body stack">
    <div class="stack"><h3>Approval checklist</h3><ul class="checklist">
      ${check(firState, "FIR document", !firNeeded ? "Not required (≤ ₹50,000)" : claim.has_fir_document ? "Received" : "Missing — required above ₹50,000")}
      ${check(assessState, "Fraud assessment", fraud.score !== null ? `Completed · score ${fraud.score}`
        : fraud.review_required ? "Pending — required at or above the review threshold" : "Not required")}
      ${check(riskState, "Fraud risk", fraud.risk_level ? `${label(fraud.risk_level)}${fraud.risk_level === "HIGH" ? " — blocks approval" : ""}`
        : "Not scored yet")}
    </ul></div>
    ${targets.includes("APPROVED") && blocked ? html`<div class="alert warn">${icon("alert")}
      <div class="alert-body">Approval will be refused until the checklist is complete.</div></div>` : ""}
    ${targets.length ? html`<div class="row">${targets.map((t) => html`<button class="btn ${ACTION[t].cls}" data-transition="${t}">
      ${icon(ACTION[t].icon, "sm")} ${ACTION[t].text}</button>`)}</div>`
      : html`<p class="muted small">No further actions — the claim is closed.</p>`}
  </div></div>`;
}

function fraudCard(claim, assessment) {
  if (!assessment) {
    return html`<div class="card"><div class="card-head"><h2>${icon("shieldAlert")} Fraud assessment</h2></div>
      <div class="card-body stack"><p class="muted small">No assessment yet.</p>
      <div><button class="btn secondary sm" id="rerun-fraud">${icon("refresh", "sm")} Run analysis</button></div></div></div>`;
  }
  return html`<div class="card"><div class="card-head"><h2>${icon("shieldAlert")} Fraud assessment</h2>${badge(assessment.risk_level)}</div>
    <div class="card-body stack">
      <div><div class="row spread"><span class="hero-amount">${assessment.score}<span class="small muted"> / 100</span></span>
        <span class="tiny muted">${label(assessment.trigger)} · ${ago(assessment.created_at)}</span></div>
        <div class="meter"><span class="${widthClass(assessment.score / 100)} lvl-${assessment.risk_level}"></span></div>
        <div class="row spread tiny faint"><span>Low</span><span>30</span><span>60</span><span>High</span></div></div>
      ${assessment.signals.length ? html`<ul class="checklist">${assessment.signals.map((s) => html`<li>
        <span class="check-icon bad">${icon("alert")}</span>
        <div class="grow"><div class="row spread"><span class="code">${s.code}</span><span class="small strong">+${s.weight}</span></div>
          <div class="tiny muted">${s.detail}</div></div></li>`)}</ul>`
        : html`<div class="alert ok">${icon("check")}<div class="alert-body">No risk signals found.</div></div>`}
      ${assessment.narrative ? html`<div class="alert info">${icon("spark")}<div class="alert-body">${assessment.narrative}</div></div>` : ""}
      ${claim.status !== "CLOSED" ? html`<div><button class="btn secondary sm" id="rerun-fraud">${icon("refresh", "sm")} Re-run analysis</button></div>` : ""}
    </div></div>`;
}

function customerCard(customer) {
  return html`<div class="card"><div class="card-head"><h2>${icon("user")} Customer</h2></div><div class="card-body stack">
    <div class="row"><span class="avatar">${initials(customer.full_name)}</span>
      <div class="grow"><div class="strong">${customer.full_name}</div><div class="small muted">Customer since ${date(customer.created_at)}</div></div></div>
    <dl class="kv stacked small"><dt>Email</dt><dd>${customer.email}</dd><dt>Phone</dt><dd>${customer.phone}</dd></dl>
  </div></div>`;
}

function bindDocuments(root, claim, reload) {
  root.querySelectorAll("[data-download]").forEach((button) => button.addEventListener("click", () =>
    withBusy(button, async () => {
      try {
        const response = await api("document", `/documents/${button.dataset.download}/content`, { raw: true });
        const url = URL.createObjectURL(await response.blob());
        const link = Object.assign(document.createElement("a"), { href: url, download: button.dataset.name });
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 5000);
      } catch (error) { toastError(error); }
    })));

  const form = root.querySelector("#upload-form");
  if (!form) return;
  const caption = form.querySelector("[data-caption]");
  caption.dataset.caption = caption.textContent;
  bindDropzone(form.querySelector(".dropzone"));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.file.files.length) { toast("Choose a file to upload.", "error"); return; }
    await withBusy(form.querySelector("button[type=submit]"), async () => {
      try {
        const doc = await api("document", `/claims/${claim.id}/documents`, { method: "POST", form: new FormData(form) });
        const status = doc.validation.status;
        toast(`${label(doc.doc_type)} uploaded — ${label(status)}`, status === "INVALID" ? "error" : "ok",
          doc.validation.issues.map((i) => i.code).join(", "));
        reload();
      } catch (error) { toastError(error); }
    });
  });
}

function bindStaffActions(root, claim, reload) {
  root.querySelectorAll("[data-transition]").forEach((button) => button.addEventListener("click", async () => {
    const target = button.dataset.transition;
    let reason = null;
    if (target === "REJECTED" || target === "APPROVED") {
      const result = await modal({
        title: `${ACTION[target].text} ${claim.claim_number}`,
        confirmText: ACTION[target].text, danger: target === "REJECTED",
        body: html`<p class="muted small">${money(claim.claimed_amount)} · ${label(claim.classification.category)}</p>
          <div class="field"><label class="${target === "REJECTED" ? "req" : ""}" for="reason">
          ${target === "REJECTED" ? "Reason (shared with the customer)" : "Note (optional)"}</label>
          <textarea id="reason" name="reason" maxlength="500" ${target === "REJECTED" ? html`required` : ""}></textarea></div>`,
      });
      if (!result) return;
      reason = result.get("reason").trim() || null;
    }
    await withBusy(button, async () => {
      try {
        await api("claim", `/claims/${claim.id}/transition`, { method: "POST", json: { to_status: target, reason } });
        toast(`Claim moved to ${label(target)}`, "ok");
        reload();
      } catch (error) { toastError(error); }
    });
  }));

  root.querySelector("#rerun-fraud")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    try {
      const result = await api("fraud", "/fraud/analyze", { method: "POST", json: { claim_id: claim.id } });
      toast(`Fraud score ${result.score} (${label(result.risk_level)})`, "ok");
      reload();
    } catch (error) { toastError(error); }
  }));
}

// ---------- Adjuster copilot (claim-service POST /assistant/ask, BR-CLM-018 … 025) ----------

const COPILOT_SUGGESTIONS = [
  "What must I check before approving this claim?",
  "Does this claim need an FIR document?",
  "Can I share the fraud score with the customer?",
];

function copilotCard() {
  return html`<div class="card"><div class="card-head"><h2>${icon("spark")} Ask the copilot</h2>
    <span class="chip">Approved sources</span></div>
    <form class="card-body stack" id="copilot-form">
      <div class="field"><label for="copilot-question">Question about policy wording or claims procedure</label>
        <textarea id="copilot-question" name="question" minlength="5" maxlength="1000" required
          placeholder="e.g. Does this claim need an FIR document?"></textarea></div>
      <div class="row">${COPILOT_SUGGESTIONS.map((q) => html`<button type="button" class="btn sm secondary"
        data-suggest="${q}">${q}</button>`)}</div>
      <div><button class="btn" type="submit">${icon("search", "sm")} Ask</button></div>
      <div id="copilot-answer" aria-live="polite"></div>
      <p class="tiny faint">Answers quote approved guidance only, with sources. Advisory — you make the decision.</p>
    </form></div>`;
}

function copilotAnswer(result) {
  if (!result.supported) {
    return html`<div class="alert warn">${icon("alert")}<div class="alert-body">${result.answer}</div></div>`;
  }
  return html`<div class="stack">
    <div class="alert info">${icon("spark")}<div class="alert-body">${result.answer}</div></div>
    <div class="stack"><h3>Sources</h3><ol class="checklist">${result.citations.map((c) => html`<li>
      <span class="check-icon ok">${c.number}</span>
      <div class="grow"><div class="strong small">${c.title} · ${c.section}</div>
        <div class="tiny muted">Version ${c.version} · effective ${date(c.effective_date)}</div>
        <div class="tiny faint">“${c.excerpt}”</div></div></li>`)}</ol></div>
    <p class="tiny faint">${result.source === "llm" ? "Written by the AI model from the sources above." : "Quoted from the sources above."}</p>
  </div>`;
}

function bindCopilot(root, claim) {
  const form = root.querySelector("#copilot-form");
  if (!form) return;
  const output = form.querySelector("#copilot-answer");
  form.querySelectorAll("[data-suggest]").forEach((button) => button.addEventListener("click", () => {
    form.question.value = button.dataset.suggest;
    form.requestSubmit();
  }));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const question = form.question.value.trim();
    if (question.length < 5) { toast("Type a question of at least 5 characters.", "error"); return; }
    await withBusy(form.querySelector("button[type=submit]"), async () => {
      try {
        const result = await api("claim", "/assistant/ask", { method: "POST", json: { question, claim_id: claim.id } });
        mount(output, copilotAnswer(result));
      } catch (error) {
        mount(output, "");
        toastError(error);
      }
    });
  });
}
