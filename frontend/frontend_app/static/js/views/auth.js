import { api, signIn } from "../api.js";
import { icon } from "../icons.js";
import { formJSON, html, mount, toast, toastError, withBusy } from "../ui.js";

const SHIELD = html`<svg viewBox="0 0 32 32" aria-hidden="true"><path d="M16 2 4 7v8c0 7.5 5.1 13.4 12 15 6.9-1.6 12-7.5 12-15V7z"/></svg>`;

const feature = (name, title, text) => html`<div class="feature"><span class="stat-icon">${icon(name)}</span>
  <div><strong>${title}</strong><span>${text}</span></div></div>`;

function layout(panel) {
  return html`
    <div class="auth">
      <section class="auth-hero">
        <div class="brand"><span class="brand-mark">${SHIELD}</span> SecureDrive Insurance</div>
        <div>
          <h1>Motor insurance and claims, handled online.</h1>
          <p>Buy cover in minutes, file a claim from the roadside and follow every step until settlement.</p>
          <div class="features">
            ${feature("rupee", "Instant quotes", "Transparent premium for cars and two-wheelers, no agent needed.")}
            ${feature("spark", "Smart triage", "Claims are classified instantly — every decision is made by a person.")}
            ${feature("upload", "Paperless documents", "Upload your FIR and photos straight from your phone.")}
          </div>
        </div>
        <p class="small">© SecureDrive Insurance · demo platform</p>
      </section>
      <section class="auth-panel"><div class="auth-card">
        <div class="brand auth-mobile-brand"><span class="brand-mark">${SHIELD}</span> SecureDrive</div>
        ${panel}
      </div></section>
    </div>`;
}

export function loginView(root) {
  const local = ["localhost", "127.0.0.1"].includes(window.location.hostname);
  mount(root, layout(html`
    <div><h2>Welcome back</h2><p class="muted">Customers, adjusters and administrators all sign in here.</p></div>
    <form class="form" id="login-form" novalidate>
      <div class="field"><label for="email">Email</label>
        <div class="input-icon">${icon("mail", "sm")}<input id="email" name="email" type="email" autocomplete="username"
          placeholder="you@example.com" required></div></div>
      <div class="field"><label for="password">Password</label>
        <input id="password" name="password" type="password" autocomplete="current-password" required></div>
      <button class="btn block" type="submit">Sign in ${icon("arrow", "sm")}</button>
    </form>
    <p class="muted">New customer? <a href="#/register">Create an account</a></p>
    ${local ? html`<div class="demo-box">${icon("info", "sm")}<div><strong>Local demo</strong><br>
      admin@insurer.local / ChangeMeAdmin1 — the admin can create adjuster accounts under “Staff accounts”.</div></div>` : ""}`));

  const form = root.querySelector("#login-form");
  form.querySelector("#email").focus();
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const { email, password } = formJSON(form);
    if (!email || !password) { toast("Enter your email and password.", "error"); return; }
    await withBusy(form.querySelector("button"), async () => {
      try {
        const user = await signIn(email, password);
        toast(`Welcome, ${user.name}`, "ok");
        window.location.hash = "#/dashboard";
      } catch (error) { toastError(error); }
    });
  });
}

export function registerView(root) {
  const maxDob = new Date();
  maxDob.setFullYear(maxDob.getFullYear() - 18);
  mount(root, layout(html`
    <div><h2>Create your account</h2><p class="muted">It takes a minute. You must be 18 or older.</p></div>
    <form class="form" id="register-form">
      <div class="field"><label class="req" for="full_name">Full name</label>
        <input id="full_name" name="full_name" minlength="2" maxlength="100" autocomplete="name" required></div>
      <div class="field"><label class="req" for="email">Email</label>
        <input id="email" name="email" type="email" autocomplete="email" required></div>
      <div class="form-grid">
        <div class="field"><label class="req" for="phone">Mobile number</label>
          <input id="phone" name="phone" pattern="\\+?[0-9]{10,15}" placeholder="+919812345678" autocomplete="tel" required></div>
        <div class="field"><label class="req" for="date_of_birth">Date of birth</label>
          <input id="date_of_birth" name="date_of_birth" type="date" max="${maxDob.toLocaleDateString("en-CA")}" required></div>
      </div>
      <div class="field"><label for="address">Address</label>
        <input id="address" name="address" maxlength="300" autocomplete="street-address"></div>
      <div class="field"><label class="req" for="password">Password</label>
        <input id="password" name="password" type="password" autocomplete="new-password" minlength="10" required>
        <span class="help" id="pw-help">At least 10 characters with upper-case, lower-case and a digit.</span></div>
      <button class="btn block" type="submit">Create account</button>
    </form>
    <p class="muted">Already registered? <a href="#/login">Sign in</a></p>`));

  const form = root.querySelector("#register-form");
  const pw = form.querySelector("#password");
  pw.addEventListener("input", () => {
    const v = pw.value;
    const missing = [v.length < 10 && "10+ characters", !/[A-Z]/.test(v) && "an upper-case letter",
      !/[a-z]/.test(v) && "a lower-case letter", !/\d/.test(v) && "a digit"].filter(Boolean);
    const help = form.querySelector("#pw-help");
    help.textContent = missing.length ? `Still needs ${missing.join(", ")}.` : "Strong password ✓";
    help.classList.toggle("warn", missing.length > 0);
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    const body = formJSON(form);
    if (!body.address) delete body.address;
    await withBusy(form.querySelector("button"), async () => {
      try {
        await api("customer", "/auth/register", { method: "POST", json: body });
        await signIn(body.email, body.password);
        toast("Account created. Welcome to SecureDrive!", "ok");
        window.location.hash = "#/dashboard";
      } catch (error) { toastError(error); }
    });
  });
}
