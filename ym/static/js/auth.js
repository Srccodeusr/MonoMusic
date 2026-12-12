import { $, h, api } from "./util.js";
import { mountCat } from "./cat.js";
const mode = document.body.dataset.mode, providers = (document.body.dataset.providers || "").split(",").filter(Boolean);
const NAMES = { google: "Google", github: "GitHub", discord: "Discord" };
const C = {
  login: ["Log in", "Continue to your music.", ["email", "password"], "Log in"],
  register: ["Create account", "Start listening in seconds. Upgrade to Premium anytime.", ["name", "email", "password"], "Create account"],
  forgot: ["Reset password", "We'll email you a link that works for 30 minutes.", ["email"], "Send reset link"],
  reset: ["New password", "You'll be signed out of all devices.", ["password"], "Update password"],
  verify: ["Verifying your email…", "", [], ""],
};
const [title, sub, fields, cta] = C[mode];
$("#title").textContent = title; $("#sub").textContent = sub; $("#sub").hidden = !sub;
const msg = (t, ok) => { const m = $("#msg"); m.textContent = t; m.hidden = !t; m.className = "msg" + (ok ? " ok" : ""); };
const ERR = { oauth: "Sign-in with that provider failed. Please try again.", exists: "An account with that email already exists. Sign in with your password instead.", noemail: "That provider didn't share a verified email address." };
const qe = new URLSearchParams(location.search).get("e"); if (qe && ERR[qe]) msg(ERR[qe]);

const F = { email: ["Email", "email", "email", "you@example.com"], password: ["Password", "password", mode === "login" ? "current-password" : "new-password", mode === "login" ? "Your password" : "At least 10 characters"], name: ["Name", "text", "name", "What should we call you?"] };
const f = $("#f"); let meter;
for (const k of fields) {
  const [label, type, ac, ph] = F[k];
  const input = h("input", { id: k, name: k, type, autocomplete: ac, placeholder: ph, required: true, maxlength: 128 });
  const head = h("div", { class: "lbl" }, h("label", { for: k, text: label }), k === "password" && mode === "login" ? h("a", { href: "/forgot", text: "Forgot password?" }) : null);
  let box = input;
  if (k === "password") {                                       // show/hide: a real button so it works by keyboard and screen reader
    const eye = h("button", { type: "button", class: "eye", "aria-label": "Show password", "aria-pressed": "false", onclick: () => {
      const show = input.type === "password"; input.type = show ? "text" : "password"; eye.setAttribute("aria-pressed", show); eye.setAttribute("aria-label", show ? "Hide password" : "Show password"); eye.classList.toggle("on", show); } });
    eye.append(eyeIcon());
    box = h("div", { class: "pwbox" }, input, eye);
  }
  f.append(h("div", { class: "fld" }, head, box));
  if (k === "password" && mode !== "login") { meter = h("i"); f.append(h("div", { class: "meter" }, meter)); }
}
function eyeIcon() {                                              // built with createElementNS (no innerHTML of data, CSP-safe)
  const NS = "http://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg"); s.setAttribute("viewBox", "0 0 24 24");
  for (const d of ["M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z", "M12 15a3 3 0 100-6 3 3 0 000 6z"]) { const p = document.createElementNS(NS, "path"); p.setAttribute("d", d); s.append(p); }
  return s;
}
if (cta) f.append(h("button", { class: "pill cta", type: "submit", text: cta }));
if (meter) $("#password").addEventListener("input", e => {          // quick visual hint only; the server enforces the real policy
  const v = e.target.value; let s = Math.min(v.length / 14, 1) * 60 + (/[A-Z]/.test(v) + /[a-z]/.test(v) + /\d/.test(v) + /[^\w]/.test(v)) * 10;
  meter.style.width = Math.min(s, 100) + "%"; meter.style.background = s < 50 ? "#7a7a7a" : s < 80 ? "#c4c4c4" : "#ffffff";
});
if (["login", "register"].includes(mode) && providers.length) {
  $("#oauth").append(h("div", { class: "sep", text: "or continue with" }), h("div", { class: "oauthrow" }, providers.map(p => h("a", { class: "pill dark oauthbtn", href: `/auth/${p}/start`, text: NAMES[p] }))));
}
const L = { login: [["No account yet?", "Sign up", "/register"]], register: [["Already have an account?", "Log in", "/login"]], forgot: [["", "Back to log in", "/login"]], reset: [["", "Back to log in", "/login"]], verify: [["", "Continue", "/"]] };
$("#links").append(...L[mode].map(([lead, t, u]) => h("p", {}, lead ? lead + " " : "", h("a", { href: u, text: t }))));

const token = decodeURIComponent(location.hash.slice(1));
if (location.hash) history.replaceState(null, "", location.pathname);   // remove the token from the address bar immediately
if (mode === "verify") api("/api/auth/verify", { method: "POST", body: { token } }).then(() => { $("#title").textContent = "Email verified"; }).catch(e => { $("#title").textContent = "Link problem"; msg(e.message); });
f.addEventListener("submit", async ev => {
  ev.preventDefault(); msg(""); const b = f.querySelector("button[type=submit]"); b.disabled = true;
  const body = Object.fromEntries(new FormData(f)); if (mode === "reset") body.token = token;
  try {
    const r = await api(`/api/auth/${mode}`, { method: "POST", body });
    if (mode === "forgot") { msg(r.message, true); f.reset(); } else if (mode === "reset") { msg("Password updated. Redirecting to log in…", true); setTimeout(() => location.href = "/login", 1200); } else location.href = "/";
  } catch (e) { msg(e.message); } finally { b.disabled = false; }
});
mountCat($("#cat"));
