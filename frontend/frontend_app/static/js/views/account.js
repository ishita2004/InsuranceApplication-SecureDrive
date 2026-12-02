import { api, session } from "../api.js";
import { icon } from "../icons.js";
import {
  ago, badge, datetime, emptyState, formJSON, html, initials, label, mergeNotifications, mount, toast, toastError, todayISO,
  withBusy,
} from "../ui.js";

const EVENT_STYLE = {
  "customer.registered": ["user", "teal"],
  "policy.purchased": ["policy", "green"], "policy.renewed": ["refresh", "green"], "policy.cancelled": ["x", "red"],
  "claim.submitted": ["claim", "blue"], "claim.status_changed": ["arrow", "violet"],
  "document.uploaded": ["file", "amber"], "fraud.assessed": ["shieldAlert", "red"],
};

function dayGroup(value) {
  const day = new Date(value).toLocaleDateString("en-CA");
  if (day === todayISO()) return "Today";
  const y = new Date();
  y.setDate(y.getDate() - 1);
  if (day === y.toLocaleDateString("en-CA")) return "Yesterday";
  return "Earlier";
}

export async function notificationsView(root, _params, _query, refreshCounts) {
  const items = mergeNotifications(await api("notification", "/notifications"));
  const unread = items.filter((n) => !n.read_at);
  const groups = [];
  for (const n of items) {
    const name = dayGroup(n.created_at);
    if (!groups.length || groups.at(-1).name !== name) groups.push({ name, items: [] });
    groups.at(-1).items.push(n);
  }
  mount(root, html`
    <div class="page-head">
      <div><h1>Notifications</h1><p class="muted">${unread.length ? `${unread.length} unread of ${items.length}` : "You're all caught up."}</p></div>
      ${unread.length ? html`<button class="btn secondary" id="read-all">${icon("check", "sm")} Mark all as read</button>` : ""}
    </div>
    <div class="card">${items.length ? groups.map((g) => html`<div class="notif-group">${g.name}</div>
      ${g.items.map((n) => {
        const [iconName, color] = EVENT_STYLE[n.event_type] || ["bell", "teal"];
        return html`<div class="notif ${n.read_at ? "" : "unread"}">
          <span class="n-icon stat-icon ${color}">${icon(iconName)}</span>
          <div class="body">
            <div class="row spread"><strong>${n.subject}</strong>
              <span class="tiny muted" title="${datetime(n.created_at)}">${ago(n.created_at)}</span></div>
            <div class="small muted">${n.body}</div>
            <div class="channels tiny faint">${n.channels.map((c) => html`<span>
              ${icon(c.channel === "EMAIL" ? "mail" : c.channel === "STAFF_ALERT" ? "shieldAlert" : "bell", "sm")}
              ${label(c.channel)}${c.status !== "SENT" ? html` · ${label(c.status).toLowerCase()}` : ""}</span>`)}</div>
          </div>
          ${n.read_at ? "" : html`<button class="btn sm secondary" data-read="${n.ids.join(",")}" aria-label="Mark as read">${icon("check", "sm")}</button>`}
        </div>`;
      })}`) : emptyState("bell", "No notifications yet", "We'll let you know when something happens.")}</div>`);

  const markRead = (id) => api("notification", `/notifications/${id}/read`, { method: "POST" });
  const done = () => { refreshCounts(); notificationsView(root, _params, _query, refreshCounts); };
  root.querySelectorAll("[data-read]").forEach((button) => button.addEventListener("click", () =>
    withBusy(button, async () => {
      try { await Promise.all(button.dataset.read.split(",").map(markRead)); done(); } catch (error) { toastError(error); }
    })));
  root.querySelector("#read-all")?.addEventListener("click", (e) => withBusy(e.currentTarget, async () => {
    try { await Promise.all(unread.flatMap((n) => n.ids).map(markRead)); done(); } catch (error) { toastError(error); }
  }));
}

export async function profileView(root) {
  const me = await api("customer", "/customers/me");
  mount(root, html`
    <div class="page-head"><div><h1>Profile</h1><p class="muted">Manage your contact details.</p></div></div>
    <div class="detail-grid">
      <form class="card card-body form" id="profile-form">
        <div class="form-grid">
          <div class="field"><label class="req" for="full_name">Full name</label>
            <input id="full_name" name="full_name" value="${me.full_name}" minlength="2" maxlength="100" required></div>
          <div class="field"><label class="req" for="phone">Mobile number</label>
            <input id="phone" name="phone" value="${me.phone}" pattern="\\+?[0-9]{10,15}" required></div>
          <div class="field full"><label for="address">Address</label>
            <input id="address" name="address" value="${me.address || ""}" maxlength="300"></div>
        </div>
        <div class="row"><button class="btn" type="submit">${icon("check", "sm")} Save changes</button></div>
      </form>
      <div class="card card-body stack">
        <div class="row"><span class="avatar xl">${initials(me.full_name)}</span>
          <div class="grow"><h2>${me.full_name}</h2>${badge(me.role)}</div></div>
        <dl class="kv stacked small">
          <dt>Email</dt><dd>${me.email}</dd>
          ${me.date_of_birth ? html`<dt>Date of birth</dt><dd>${me.date_of_birth}</dd>` : ""}
          <dt>Member since</dt><dd>${datetime(me.created_at)}</dd>
        </dl>
        <p class="tiny faint">Email and role can't be changed here — contact support.</p>
      </div>
    </div>`);
  const form = root.querySelector("#profile-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    const body = formJSON(form);
    if (!body.address) delete body.address;
    await withBusy(form.querySelector("button"), async () => {
      try {
        const updated = await api("customer", "/customers/me", { method: "PUT", json: body });
        session.set({ ...session.get(), name: updated.full_name });
        toast("Profile updated", "ok");
        window.dispatchEvent(new HashChangeEvent("hashchange"));
      } catch (error) { toastError(error); }
    });
  });
}

export function staffAdminView(root) {
  mount(root, html`
    <div class="page-head"><div><h1>Staff accounts</h1>
      <p class="muted">Create adjuster and administrator accounts. Customers register themselves.</p></div></div>
    <div class="detail-grid">
      <form class="card card-body form" id="staff-form">
        <div class="form-grid">
          <div class="field full"><span class="strong small">Role</span><div class="choice-grid">
            <label class="choice"><input type="radio" name="role" value="ADJUSTER" checked>${icon("search")}
              <div><strong>Adjuster</strong><span>Reviews, approves and rejects claims</span></div></label>
            <label class="choice"><input type="radio" name="role" value="ADMIN">${icon("users")}
              <div><strong>Administrator</strong><span>Adjuster rights plus staff management</span></div></label>
          </div></div>
          <div class="field"><label class="req" for="full_name">Full name</label>
            <input id="full_name" name="full_name" minlength="2" maxlength="100" required></div>
          <div class="field"><label class="req" for="email">Work email</label>
            <input id="email" name="email" type="email" required></div>
          <div class="field"><label class="req" for="phone">Phone</label>
            <input id="phone" name="phone" pattern="\\+?[0-9]{10,15}" required></div>
          <div class="field"><label class="req" for="password">Temporary password</label>
            <input id="password" name="password" type="password" minlength="10" autocomplete="new-password" required>
            <span class="help">10+ characters with upper-case, lower-case and a digit.</span></div>
        </div>
        <div><button class="btn" type="submit">${icon("plus", "sm")} Create account</button></div>
      </form>
      <div class="alert info">${icon("info")}<div class="alert-body"><strong>Sharing credentials</strong>
        Send the temporary password through a separate channel from the email address.</div></div>
    </div>`);
  const form = root.querySelector("#staff-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    await withBusy(form.querySelector("button[type=submit]"), async () => {
      try {
        const staff = await api("customer", "/admin/staff", { method: "POST", json: formJSON(form) });
        toast(`${label(staff.role)} account created for ${staff.email}`, "ok");
        form.reset();
      } catch (error) { toastError(error); }
    });
  });
}
