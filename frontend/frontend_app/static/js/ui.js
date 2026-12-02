// Rendering helpers. `html` escapes every interpolated value unless it is wrapped with raw()/html().
import { icon } from "./icons.js";

class Raw {
  constructor(value) { this.value = value; }
  toString() { return this.value; }
}

export const raw = (value) => new Raw(String(value));

export function escape(value) {
  return String(value)
    .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

function renderValue(value) {
  if (value === null || value === undefined || value === false) return "";
  if (value instanceof Raw) return value.value;
  if (Array.isArray(value)) return value.map(renderValue).join("");
  return escape(value);
}

export function html(strings, ...values) {
  return raw(strings.reduce((out, part, i) => out + part + (i < values.length ? renderValue(values[i]) : ""), ""));
}

export function mount(root, template) {
  root.innerHTML = String(template);
  return root;
}

// ---------- formatting ----------
const inr = (digits) => new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", minimumFractionDigits: digits, maximumFractionDigits: digits });
const INR0 = inr(0);
const INR2 = inr(2);
export function money(value) {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  return (Number.isInteger(n) ? INR0 : INR2).format(n);
}
const toDate = (value) => new Date(`${value}`.length === 10 ? `${value}T00:00:00` : value);
export const date = (value) => (value ? toDate(value).toLocaleDateString("en-IN",
  { day: "numeric", month: "short", year: "numeric" }) : "—");
export const datetime = (value) => (value ? toDate(value).toLocaleString("en-IN", {
  day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "—");
export function ago(value) {
  if (!value) return "—";
  const seconds = Math.round((Date.now() - toDate(value).getTime()) / 1000);
  if (seconds < 45) return "just now";
  const units = [["minute", 60], ["hour", 3600], ["day", 86400], ["month", 2592000], ["year", 31536000]];
  let unit = units[0];
  for (const candidate of units) if (seconds >= candidate[1]) unit = candidate;
  const n = Math.round(seconds / unit[1]);
  return `${n} ${unit[0]}${n === 1 ? "" : "s"} ago`;
}

const ACRONYMS = new Set(["FIR", "IDV", "AI", "LLM", "RC", "DL"]);
export const label = (value) => {
  if (!value) return "—";
  const words = String(value).replaceAll("_", " ").toLowerCase().split(" ");
  return words.map((w, i) => (ACRONYMS.has(w.toUpperCase()) ? w.toUpperCase()
    : i === 0 ? w.charAt(0).toUpperCase() + w.slice(1) : w)).join(" ");
};
export const todayISO = () => new Date().toLocaleDateString("en-CA");
export const daysUntil = (isoDate) => Math.round((toDate(isoDate) - toDate(todayISO())) / 86_400_000);
export const initials = (name) => (name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join("");
/** Width utility class (w-0 … w-100 in steps of 5) — CSP forbids inline style widths. */
export const widthClass = (fraction) => `w-${Math.max(0, Math.min(100, Math.round((fraction * 100) / 5) * 5))}`;

const BADGE_COLORS = {
  SUBMITTED: "blue", IN_REVIEW: "amber", APPROVED: "green", REJECTED: "red", CLOSED: "grey",
  ACTIVE: "green", EXPIRED: "grey", CANCELLED: "red",
  VALID: "green", NEEDS_REVIEW: "amber", INVALID: "red",
  LOW: "green", MEDIUM: "amber", HIGH: "red",
  SENT: "green", SKIPPED: "grey", FAILED: "red",
  CUSTOMER: "blue", ADJUSTER: "violet", ADMIN: "violet",
};
export const colorOf = (value) => BADGE_COLORS[value] || "grey";
export const badge = (value) => (value ? html`<span class="badge b-${colorOf(value)}">${label(value)}</span>`
  : html`<span class="faint">—</span>`);

export const emptyState = (iconName, title, body = "") => html`
  <div class="empty"><div class="empty-icon">${icon(iconName, "lg")}</div>
    <strong>${title}</strong>${body ? html`<div class="small">${body}</div>` : ""}</div>`;

export const skeleton = () => html`<div class="skeleton" aria-busy="true" aria-label="Loading">
  <div class="sk sk-title"></div><div class="grid grid-4"><div class="sk sk-row"></div><div class="sk sk-row"></div>
  <div class="sk sk-row"></div><div class="sk sk-row"></div></div><div class="sk sk-block"></div></div>`;

/**
 * One entry per event: the in-app and e-mail copies of a message share event type, subject and timestamp
 * (to the second) but differ in channel. Copies on the same channel are separate events and stay separate.
 */
export function mergeNotifications(list) {
  const merged = [];
  const open = new Map();
  for (const n of list) {
    const key = `${n.event_type}|${n.subject}|${n.created_at.slice(0, 19)}`;
    const entry = open.get(key);
    if (entry && !entry.channels.some((c) => c.channel === n.channel)) {
      entry.ids.push(n.id);
      entry.channels.push(n);
      entry.read_at = entry.read_at && n.read_at;
    } else {
      const fresh = { ...n, ids: [n.id], channels: [n] };
      merged.push(fresh);
      open.set(key, fresh);
    }
  }
  return merged;
}

// ---------- error messages ----------
const FRIENDLY = {
  INVALID_CREDENTIALS: "Email or password is incorrect.",
  EMAIL_ALREADY_REGISTERED: "An account with this email already exists.",
  WEAK_PASSWORD: "Password needs 10+ characters with upper-case, lower-case and a digit.",
  UNDERAGE_CUSTOMER: "You must be at least 18 years old to register.",
  ACCOUNT_DISABLED: "This account has been disabled. Please contact support.",
  VEHICLE_ALREADY_INSURED: "This vehicle already has an active policy.",
  INVALID_START_DATE: "Start date must be between today and 60 days ahead.",
  POLICY_NOT_ACTIVE: "Claims can only be filed against an active policy.",
  POLICY_CANCELLED_NOT_RENEWABLE: "Cancelled policies cannot be renewed.",
  RENEWAL_WINDOW_NOT_OPEN: "Renewal opens 30 days before the policy end date.",
  FIR_REQUIRED: "Claims above ₹50,000 need an FIR number.",
  AMOUNT_EXCEEDS_SUM_INSURED: "The claimed amount exceeds the policy's sum insured.",
  INCIDENT_IN_FUTURE: "The incident date cannot be in the future.",
  INCIDENT_OUTSIDE_POLICY_PERIOD: "The incident date is outside the policy period.",
  INVALID_STATUS_TRANSITION: "That status change is not allowed from the claim's current status.",
  REASON_REQUIRED: "Please give a reason for rejecting the claim.",
  FIR_DOCUMENT_REQUIRED: "An FIR document must be uploaded before this claim can be approved.",
  FRAUD_ASSESSMENT_PENDING: "The fraud assessment is still pending for this claim.",
  FRAUD_RISK_HIGH: "This claim has HIGH fraud risk and cannot be approved.",
  UNSUPPORTED_FILE_TYPE: "Only PDF, JPEG and PNG files can be uploaded.",
  FILE_TOO_LARGE: "The file is larger than 10 MB.",
  EMPTY_FILE: "The selected file is empty.",
  DUPLICATE_DOCUMENT: "This file has already been uploaded to this claim.",
  DOCUMENT_LIMIT_REACHED: "This claim already has the maximum number of documents.",
  CLAIM_CLOSED: "Documents cannot be added to a closed claim.",
  UPSTREAM_UNAVAILABLE: "A dependent service is unavailable. Please try again shortly.",
  NETWORK_ERROR: "Cannot reach the server. Is the platform running?",
  VALIDATION_ERROR: "Some fields are invalid. Please check the form.",
};

export function errorText(error) {
  if (error?.code === "VALIDATION_ERROR" && error.details?.errors?.length) {
    const first = error.details.errors[0];
    return `${label(first.loc?.at(-1) || "field")}: ${first.msg}`;
  }
  return FRIENDLY[error?.code] || error?.message || "Something went wrong.";
}

// ---------- toasts & modals ----------
const TOAST_ICONS = { ok: "check", error: "alert", info: "info" };
export function toast(message, kind = "info", code = "") {
  const node = document.createElement("div");
  node.className = `toast ${kind}`;
  node.innerHTML = String(html`${icon(TOAST_ICONS[kind] || "info")}<div>${message}
    ${code ? html`<span class="code-line">${code}</span>` : ""}</div>`);
  document.getElementById("toasts").append(node);
  setTimeout(() => node.remove(), kind === "error" ? 7000 : 3500);
}

export const toastError = (error) => toast(errorText(error), "error", error?.code);

export function modal({ title, body = "", confirmText = "Confirm", danger = false }) {
  const root = document.getElementById("modal-root");
  const previous = document.activeElement;
  return new Promise((resolve) => {
    mount(root, html`
      <div class="modal-backdrop" data-close>
        <form class="card modal" role="dialog" aria-modal="true" aria-labelledby="modal-title">
          <div class="card-head"><h2 id="modal-title">${title}</h2>
            <button type="button" class="btn secondary sm" data-close aria-label="Close">${icon("x", "sm")}</button></div>
          <div class="card-body">
            ${body}
            <div class="row spread">
              <button type="button" class="btn secondary" data-close>Cancel</button>
              <button type="submit" class="btn ${danger ? "danger" : ""}">${confirmText}</button>
            </div>
          </div>
        </form>
      </div>`);
    const form = root.querySelector("form");
    const close = (value) => {
      root.innerHTML = "";
      document.removeEventListener("keydown", onKey);
      previous?.focus?.();
      resolve(value);
    };
    const onKey = (e) => { if (e.key === "Escape") close(null); };
    document.addEventListener("keydown", onKey);
    root.querySelectorAll("[data-close]").forEach((el) => el.addEventListener("click", (e) => {
      if (e.target === el || el.tagName === "BUTTON") close(null);
    }));
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      if (form.reportValidity()) close(new FormData(form));
    });
    form.querySelector("textarea, input, select")?.focus();
  });
}

export function formJSON(form) {
  return Object.fromEntries([...new FormData(form).entries()].map(([k, v]) => [k, typeof v === "string" ? v.trim() : v]));
}

export async function withBusy(button, fn) {
  const content = button.innerHTML;
  button.disabled = true;
  button.textContent = "Working…";
  try { return await fn(); } finally { button.disabled = false; button.innerHTML = content; }
}

/** Wires a .dropzone label containing a file input: drag & drop plus a filename preview. */
export function bindDropzone(zone) {
  const input = zone.querySelector("input[type=file]");
  const caption = zone.querySelector("[data-caption]");
  const show = () => {
    const file = input.files[0];
    zone.classList.toggle("has-file", !!file);
    caption.textContent = file ? `${file.name} · ${Math.ceil(file.size / 1024)} KB` : caption.dataset.caption;
  };
  ["dragenter", "dragover"].forEach((type) => zone.addEventListener(type, (e) => {
    e.preventDefault(); zone.classList.add("drag");
  }));
  ["dragleave", "drop"].forEach((type) => zone.addEventListener(type, () => zone.classList.remove("drag")));
  zone.addEventListener("drop", (e) => {
    e.preventDefault();
    if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; show(); }
  });
  input.addEventListener("change", show);
  return { reset() { input.value = ""; show(); } };
}
