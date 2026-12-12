import { $, h, api, toast } from "./util.js";
const base = $('meta[name="base"]').content, root = $("#root"), A = (p, o = {}) => api("/api" + p, { ...o, base });
const when = t => t ? new Date(t * 1000).toLocaleString() : "—", money = c => (c / 100).toLocaleString(undefined, { style: "currency", currency: "USD" });
const NS = "http://www.w3.org/2000/svg", ic = d => { const s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("fill", "none"); s.setAttribute("stroke", "currentColor"); s.setAttribute("stroke-width", "2"); s.setAttribute("stroke-linecap", "round"); s.setAttribute("stroke-linejoin", "round"); p.setAttribute("d", d); s.append(p); return s; };
const IC = { dash: "M3 3h8v8H3zM13 3h8v5h-8zM13 11h8v10h-8zM3 13h8v8H3z", users: "M16 11a3 3 0 100-6M12 11a3 3 0 100-6 3 3 0 000 6zM3 20a6 6 0 0112 0M16 14a6 6 0 015 6", ads: "M3 11v2l11 5V6zM17 9a4 4 0 010 6", plans: "M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z", pay: "M3 6h18v12H3zM3 10h18", set: "M12 8.5a3.5 3.5 0 100 7 3.5 3.5 0 000-7zM4 12h2M18 12h2M12 4v2M12 18v2", log: "M5 4h14v16H5zM9 9h6M9 13h6", menu: "M3 6h18M3 12h18M3 18h18" };

function login() {
  const err = h("div", { class: "msg", hidden: true });
  const f = h("form", { class: "card", onsubmit: async e => { e.preventDefault(); try { await api("/login", { method: "POST", body: Object.fromEntries(new FormData(f)), base }); location.reload(); } catch (x) { err.textContent = x.message; err.hidden = false; } } },
    h("div", { class: "brand", style: "padding:0 0 14px" }, h("i", { text: "♪" }), "MonoMusic", h("small", { text: "ADMIN" })), h("div", { class: "eyebrow", text: "Restricted area" }), h("div", { class: "h1", style: "margin-top:6px", text: "Sign in" }), err,
    h("label", { text: "Email" }), h("input", { name: "email", type: "email", required: true, autocomplete: "username" }), h("label", { text: "Password" }), h("input", { name: "password", type: "password", required: true, autocomplete: "current-password" }),
    h("label", { text: "Authenticator code" }), h("input", { name: "totp", inputmode: "numeric", pattern: "[0-9]{6}", maxlength: 6, required: true, autocomplete: "one-time-code" }), h("button", { class: "btn solid", style: "width:100%;justify-content:center;margin-top:18px", text: "Continue" }));
  root.append(h("div", { class: "login" }, f));
}
const head = (crumb, title, sub) => [h("div", { class: "eyebrow crumb", text: crumb }), h("div", { class: "h1", text: title }), sub ? h("p", { class: "sub", text: sub }) : null];
const table = (cols, rows) => h("div", { class: "table" }, h("table", null, h("tr", null, cols.map(c => h("th", { text: c }))), rows.length ? rows : h("tr", null, h("td", { colspan: cols.length, style: "color:#666", text: "Nothing here yet." }))));

const PAGES = {
  async Dashboard(el) {
    const s = await A("/stats"), st = (l, v, sm) => h("div", { class: "stat" }, h("div", { class: "eyebrow", text: l }), h("b", { text: v }), sm ? h("small", { text: sm }) : null);
    el.append(...head("Overview", "Dashboard", "Live numbers for your platform."), h("div", { class: "grid" }, st("Users", s.users, `+${s.new_24h} in 24h`), st("Premium", s.premium), st("Active sessions", s.sessions), st("Plays (24h)", s.plays_24h), st("Revenue", money(s.revenue)), st("Playlists", s.playlists, `${s.likes} liked songs`)),
      h("div", { class: "card" }, h("h3", { text: "Integrations" }), h("div", { class: "sub", text: "Configure each one under Platform." }), h("div", { class: "status" }, Object.entries(s.providers).map(([k, v]) => h("span", { class: "badge " + (v ? "ok" : "warn"), text: `${k}: ${v ? "ready" : "not set"}` })))),
      h("div", { class: "eyebrow", style: "margin:20px 0 8px", text: "Newest users" }), table(["Name", "Joined"], s.recent.map(r => h("tr", null, h("td", { text: r.name }), h("td", { text: when(r.created) })))));
  },
  async Users(el) {
    const q = h("input", { class: "search", placeholder: "Search by name or exact email" }), out = h("div"); el.append(...head("Manage", "Users", "Grant or revoke Premium, ban accounts."), q, out);
    const load = async () => { const { items } = await A("/users?q=" + encodeURIComponent(q.value)); out.replaceChildren(table(["Email", "Name", "Status", "Premium until", ""], items.map(u => h("tr", null, h("td", { text: u.email }), h("td", { text: u.name }), h("td", null, h("span", { class: "badge " + (u.status === "active" ? "ok" : "bad"), text: u.role === "admin" ? "admin" : u.status })), h("td", { text: when(u.premium_until) }),
      h("td", null, u.role === "admin" ? "" : h("div", { class: "row2", style: "margin:0" }, ...[["grant", "+30d Premium", { days: 30 }], ["revoke", "Revoke"], [u.status === "banned" ? "unban" : "ban", u.status === "banned" ? "Unban" : "Ban"]].map(([action, label, x]) =>
        h("button", { class: "btn sm" + (action === "ban" ? " danger" : ""), text: label, onclick: async () => { if (action === "ban" && !confirm("Ban this user and end their sessions?")) return; await A("/users/" + u.id, { method: "POST", body: { action, ...x } }); toast("Done"); load(); } }))))))));
    }; let t; q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(load, 300); }); load();
  },
  async Ads(el) {
    const f = {}, mk = (k, l) => [h("label", { text: l }), f[k] = h("input", { placeholder: ["title", "weight"].includes(k) ? "" : "https://…" })], list = h("div");
    const load = async () => { const { items } = await A("/ads"); list.replaceChildren(table(["Title", "Audio", "Weight", ""], items.map(a => h("tr", null, h("td", { text: a.title }), h("td", { text: a.audio_url || "—" }), h("td", { text: a.weight }), h("td", null, h("button", { class: "btn sm danger", text: "Delete", onclick: async () => { await A("/ads/" + a.id, { method: "DELETE" }); load(); } })))))); };
    el.append(...head("Manage", "Ads", "Free users hear an ad every N songs and see a sponsored card on Home. Premium users never do. Ad audio hosts must allow CORS if you use the equalizer."), list,
      h("div", { class: "card" }, h("h3", { text: "New ad" }), ...mk("title", "Title"), ...mk("audio_url", "Audio URL (https)"), ...mk("image_url", "Image URL (https)"), ...mk("click_url", "Click-through URL (https)"), ...mk("weight", "Weight (1-100)"),
        h("div", { class: "row2" }, h("button", { class: "btn solid", text: "Add ad", onclick: async () => { try { await A("/ads", { method: "POST", body: Object.fromEntries(Object.entries(f).map(([k, i]) => [k, i.value])) }); Object.values(f).forEach(i => i.value = ""); load(); } catch (e) { toast(e.message); } } })))); load();
  },
  async Plans(el) {
    const { items } = await A("/plans"), f = {}, mk = (k, l, v = "") => [h("label", { text: l }), f[k] = h("input", { value: v })];
    el.append(...head("Manage", "Plans", "Prices are stored here; the amount charged always comes from this table."), table(["ID", "Name", "Price", "Days", "Active"], items.map(p => h("tr", null, h("td", { text: p.id }), h("td", { text: p.name }), h("td", { text: `${(p.price_cents / 100).toFixed(2)} ${p.currency.toUpperCase()}` }), h("td", { text: p.days }), h("td", { text: p.active ? "yes" : "no" })))),
      h("div", { class: "card" }, h("h3", { text: "Add or update a plan" }), h("div", { class: "sub", text: "Using an existing ID updates it." }), ...mk("id", "ID"), ...mk("name", "Name"), ...mk("price_cents", "Price in cents"), ...mk("currency", "Currency", "usd"), ...mk("days", "Days of Premium", "30"),
        h("div", { class: "row2" }, h("button", { class: "btn solid", text: "Save plan", onclick: async () => { try { await A("/plans", { method: "POST", body: Object.fromEntries(Object.entries(f).map(([k, i]) => [k, i.value])) }); show("Plans"); } catch (e) { toast(e.message); } } }))));
  },
  async Payments(el) { const { items } = await A("/payments"); el.append(...head("Manage", "Payments", "Latest 100 payments."), table(["When", "User", "Plan", "Amount", "Status"], items.map(p => h("tr", null, h("td", { text: when(p.created) }), h("td", { text: p.name || "(deleted)" }), h("td", { text: p.plan_id }), h("td", { text: `${(p.amount / 100).toFixed(2)} ${p.currency.toUpperCase()}` }), h("td", null, h("span", { class: "badge " + (p.status === "paid" ? "ok" : "warn"), text: p.status })))))); },
  async Audit(el) { const { items } = await A("/audit"); el.append(...head("Security", "Audit log", "Sign-ins, admin actions and setting changes. Secret values are never logged."), table(["When", "Actor", "Action", "IP", "Detail"], items.map(r => h("tr", null, h("td", { text: when(r.ts) }), h("td", { class: "mono", text: r.actor }), h("td", { text: r.action }), h("td", { class: "mono", text: r.ip }), h("td", { text: r.detail }))))); },
};
const SETTINGS = { "General": ["Site", "Ads"], "Spotify & videos": ["Spotify", "Music videos"], "Login providers": ["Google login", "GitHub login", "Discord login"], "Payments setup": ["Payments (Stripe)"], "Email (SMTP)": ["Email (SMTP)"] };
for (const [name, groups] of Object.entries(SETTINGS)) PAGES[name] = async el => {
  const { items } = await A("/settings"), inputs = {}; el.append(...head("Platform", name, "Values are encrypted at rest. Secrets can be replaced but never read back."));
  for (const g of groups) el.append(h("div", { class: "card" }, h("h3", { text: g }), ...items.filter(i => i.group === g).map(i => { const inp = inputs[i.key] = h("input", { type: i.secret ? "password" : "text", autocomplete: "off", value: i.value || "", placeholder: i.secret ? (i.is_set ? "•••••••• set (leave blank to keep)" : "not set") : "" }); return h("div", null, h("label", { text: i.label }), inp); })));
  const mine = items.filter(i => groups.includes(i.group)).map(i => i.key);
  const result = h("div", { class: "msg", hidden: true });
  const testSpotify = async e => {                       // real token + search call, so a 403 shows Spotify's own reason
    const b = e.currentTarget; b.disabled = true; result.hidden = true;
    try { const r = await A("/spotify-test", { method: "POST" }); result.className = "msg" + (r.ok ? " ok" : ""); result.textContent = r.message + (r.hint ? "\n\n" + r.hint : ""); }
    catch (x) { result.className = "msg"; result.textContent = x.message; }
    result.hidden = false; b.disabled = false;
  };
  el.append(h("div", { class: "row2" }, h("button", { class: "btn solid", text: "Save", onclick: async () => { const body = {}; mine.forEach(k => body[k] = inputs[k].value); await A("/settings", { method: "PUT", body }); toast("Saved"); show(name); } }),
    name === "Email (SMTP)" ? h("button", { class: "btn", text: "Send test email to me", onclick: async () => toast((await A("/test-mail", { method: "POST" })).message) }) : null,
    name === "Spotify & videos" ? h("button", { class: "btn", text: "Test music catalog connection", onclick: testSpotify }) : null), result);
};
const NAV = [["OVERVIEW", [["Dashboard", "dash"]]], ["MANAGE", [["Users", "users"], ["Ads", "ads"], ["Plans", "plans"], ["Payments", "pay"]]], ["PLATFORM", Object.keys(SETTINGS).map(n => [n, "set"])], ["SECURITY", [["Audit", "log"]]]];
let content, side;
async function show(name) {
  side.classList.remove("open"); side.querySelectorAll(".nav").forEach(n => n.classList.toggle("on", n.dataset.p === name)); content.replaceChildren(h("div", { class: "eyebrow", text: "Loading…" }));
  const box = h("div"); try { await PAGES[name](box); } catch (e) { box.replaceChildren(h("div", { class: "msg", text: e.message })); } content.replaceChildren(box); scrollTo(0, 0);
}
function dash() {
  side = h("aside", { class: "side" }, h("div", { class: "brand" }, h("i", { text: "♪" }), "MonoMusic", h("small", { text: "ADMIN" })), NAV.map(([g, items]) => [h("div", { class: "grp", text: g }), ...items.map(([n, i]) => { const b = h("button", { class: "nav", "data-p": n, onclick: () => show(n) }, ic(IC[i]), n); return b; })]));
  content = h("main", { class: "content" });
  root.append(h("div", { class: "shell" }, side, h("div", null, h("div", { class: "top" }, h("button", { "aria-label": "Menu", onclick: () => side.classList.toggle("open") }, ic(IC.menu)), h("b", { style: "color:#fff", text: "MonoMusic Admin" })), content))); show("Dashboard");
}
document.body.dataset.authed === "1" ? dash() : login();
