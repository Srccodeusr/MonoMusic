import { h, api, toast, $ } from "./util.js";
import { S, icon, avatar, sheet, empty, tint, promptName } from "./ui.js";
import { PRESETS, BANDS } from "./player.js";

const go = hash => { location.hash = hash; };
const when = t => new Date(t * 1000).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
const ago = t => { const s = Math.floor(Date.now() / 1000 - t); return s < 90 ? "just now" : s < 5400 ? Math.round(s / 60) + " min ago" : s < 129600 ? Math.round(s / 3600) + " h ago" : Math.round(s / 86400) + " days ago"; };
const kv = (k, v) => h("div", { class: "kv" }, h("span", { text: k }), h("b", { text: v }));
const back = title => h("div", { class: "pagehead" }, h("button", { class: "ibtn", "aria-label": "Back", onclick: () => history.back() }, icon("left")), h("h1", { text: title }));

export function accountMenu() {
  const u = S.me.user, close = () => d.remove(), item = (ic, label, fn, cls = "") => h("button", { class: "it " + cls, onclick: () => { close(); fn(); } }, icon(ic), label);
  const d = h("div", { class: "drawer", onclick: e => e.target === d && close() }, h("div", { class: "pn", role: "menu" }, h("div", { class: "who" }, avatar(), h("div", null, h("b", { text: u.name }), h("a", { class: "muted", href: "#/account", onclick: close, text: "View account" }))),
    item("user", "Account", () => go("#/account")), item("gear", "Settings and privacy", () => go("#/settings")), item("clock", "Recents", () => go("#/history")), u.premium ? null : item("premium", "Upgrade to Premium", () => go("#/premium")),
    item("logout", "Log out", async () => { await api("/api/auth/logout", { method: "POST" }).catch(() => {}); localStorage.removeItem("mm_onb"); location.href = "/login"; })));
  document.body.append(d);
}

// ---------------- Account ----------------
export async function accountView() {
  const a = await api("/api/account"), page = h("div", { class: "page narrow" }, back("Account"));
  const prof = h("div", { class: "card" }, h("div", { style: "display:flex;gap:16px;align-items:center;margin-bottom:12px" }, avatar("lg"), h("div", null, h("b", { style: "font-size:22px;display:block", text: a.name }), h("span", { class: "muted", text: a.email }))),
    kv("Member since", when(a.created)), kv("Email", a.verified ? "Verified" : "Not verified"));
  if (!a.verified) prof.append(h("button", { class: "pill dark", style: "margin:8px 8px 0 0", text: "Resend verification email", onclick: async () => { try { await api("/api/account/verify/resend", { method: "POST" }); toast("Verification email sent"); } catch (e) { toast(e.message); } } }));
  prof.append(h("button", { class: "pill out", style: "margin:8px 8px 0 0", text: "Edit name", onclick: () => promptName("Edit your name", "Save", async n => { try { await api("/api/account", { method: "PUT", body: { name: n } }); S.me.user.name = n; toast("Name updated"); go("#/account"); location.reload(); } catch (e) { toast(e.message); } }) }));
  const plan = h("div", { class: "plancard " + (a.premium ? "pro" : "free") }, h("h3", { text: a.premium ? "MonoMusic Premium" : "MonoMusic Free" }), h("div", { text: a.premium ? `Active until ${when(a.premium_until)}. No ads between songs.` : "Ads play between songs. Upgrade to remove them." }),
    h("a", { class: "pill " + (a.premium ? "" : "dark"), style: "margin-top:14px", href: "#/premium", text: a.premium ? "Manage plan" : "Go Premium" }));
  const pw = { current: h("input", { type: "password", autocomplete: "current-password", placeholder: "Current password" }), next: h("input", { type: "password", autocomplete: "new-password", placeholder: "New password (10+ characters)" }) };
  const sec = h("div", { class: "card" }, h("h3", { text: "Password" }), h("div", { class: "sub", text: a.has_password ? "Changing it signs you out of your other devices." : "You sign in with a connected account, so you have no password." }));
  if (a.has_password) sec.append(pw.current, h("div", { style: "height:8px" }), pw.next, h("button", { class: "pill green", style: "margin-top:12px", text: "Update password", onclick: async () => { try { await api("/api/auth/password", { method: "POST", body: { current: pw.current.value, password: pw.next.value } }); pw.current.value = pw.next.value = ""; toast("Password updated"); } catch (e) { toast(e.message); } } }));
  const dev = h("div", { class: "card" }, h("h3", { text: "Devices" }), h("div", { class: "sub", text: "Where you're signed in. Remove any you don't recognise." }),
    a.sessions.map(s => h("div", { class: "sess" }, icon("device"), h("div", { class: "x" }, h("b", null, s.current ? h("span", { class: "dot" }) : "", s.device), h("div", { class: "muted", style: "font-size:12px", text: (s.current ? "This device · " : "") + "active " + ago(s.last_seen) })),
      s.current ? null : h("button", { class: "pill out", style: "padding:6px 12px", text: "Sign out", onclick: async () => { await api("/api/account/sessions/revoke", { method: "POST", body: { sid: s.sid } }); go("#/account"); route2(); } }))));
  if (a.sessions.length > 1) dev.append(h("button", { class: "pill dark", style: "margin-top:12px", text: "Sign out everywhere else", onclick: async () => { await api("/api/account/sessions/revoke-others", { method: "POST" }); toast("Signed out of other devices"); route2(); } }));
  const conn = h("div", { class: "card" }, h("h3", { text: "Connected accounts" }), ...["google", "github", "discord"].map(p => kv(p[0].toUpperCase() + p.slice(1), a.providers.includes(p) ? "Connected" : "Not connected")),
    kv("Spotify playback", a.spotify ? "Connected" : "Not connected"), a.spotify ? null : (S.me.spotify.configured ? h("a", { class: "pill green", style: "margin-top:10px", href: "/auth/spotify/start", text: "Connect Spotify" }) : null));
  const danger = h("div", { class: "card" }, h("h3", { text: "Delete account" }), h("div", { class: "sub", text: "Permanently removes your account, playlists and history. This can't be undone." }),
    h("button", { class: "pill red", text: "Delete my account", onclick: () => {
      const inp = h("input", { type: a.has_password ? "password" : "text", placeholder: a.has_password ? "Enter your password" : "Type DELETE" }), m = h("div", { class: "scrim", onclick: e => e.target === m && m.remove() }, h("div", { class: "sheet", style: "padding:20px" }, h("h3", { style: "padding:0 0 12px;border:0;font-size:20px", text: "Delete your account?" }), inp,
        h("div", { style: "display:flex;gap:10px;justify-content:flex-end;margin-top:16px" }, h("button", { class: "pill out", text: "Cancel", onclick: () => m.remove() }), h("button", { class: "pill red", text: "Delete forever", onclick: async () => { try { await api("/api/account/delete", { method: "POST", body: a.has_password ? { password: inp.value } : { confirm: inp.value } }); location.href = "/login"; } catch (e) { toast(e.message); } } }))));
      document.body.append(m); } }));
  page.append(prof, plan, sec, dev, conn, danger); return page;
}
const route2 = () => window.dispatchEvent(new Event("hashchange"));

// ---------------- Premium ----------------
export async function premiumView() {
  const { items } = await api("/api/billing/plans"), u = S.me.user, page = h("div", { class: "page" }, tint([110, 40, 160]), back("Premium"));
  page.append(h("div", { class: "hero", style: "padding-top:4px" }, h("h1", { style: "font-size:30px", text: u.premium ? "You're on Premium" : "Listen without limits" }),
    h("div", { class: "by", style: "font-size:15px", text: u.premium ? `Active until ${when(u.premium_until)}` : "No ads between songs. Pay with your phone's wallet." })));
  const msg = h("div", { class: "msg", hidden: true }), mount = h("div", { id: "paybtn", style: "margin:16px 0;max-width:420px" });
  page.append(msg, h("div", { class: "plans" }, items.map(p => h("div", { class: "plan" }, h("b", { text: p.name }), h("div", { class: "price", text: (p.price_cents / 100).toLocaleString(undefined, { style: "currency", currency: p.currency.toUpperCase() }) }), h("div", { class: "muted", text: p.days + " days of Premium" }),
    h("button", { class: "pill green", style: "margin-top:14px;width:100%", text: u.premium ? "Extend Premium" : "Get Premium", onclick: () => pay(p, msg, mount) })))), mount); return page;
}
async function pay(plan, msg, mount) {
  const say = (t, ok) => { msg.textContent = t; msg.hidden = false; msg.className = "msg" + (ok ? " ok" : ""); }, me = S.me;
  if (!me.stripe) return say("Payments aren't enabled yet.");
  try {
    if (!window.Stripe) await new Promise((res, rej) => { const s = document.createElement("script"); s.src = "https://js.stripe.com/v3/"; s.onload = res; s.onerror = () => rej(new Error("Couldn't load the payment library")); document.head.append(s); });
    const stripe = window.Stripe(me.stripe_pk), it = await api("/api/billing/intent", { method: "POST", body: { plan_id: plan.id } });
    const pr = stripe.paymentRequest({ country: me.stripe_country, currency: it.currency, total: { label: it.label, amount: it.amount } });
    if (!(await pr.canMakePayment())) return say("No wallet is ready on this device. Add a card to Google Pay or Apple Pay, then try again.");
    mount.replaceChildren(); stripe.elements().create("paymentRequestButton", { paymentRequest: pr, style: { paymentRequestButton: { theme: "light", height: "48px" } } }).mount("#paybtn");
    pr.on("paymentmethod", async ev => {
      const r = await stripe.confirmCardPayment(it.client_secret, { payment_method: ev.paymentMethod.id }, { handleActions: false });
      if (r.error) { ev.complete("fail"); return say(r.error.message); }
      ev.complete("success"); if (r.paymentIntent.status === "requires_action") { const r2 = await stripe.confirmCardPayment(it.client_secret); if (r2.error) return say(r2.error.message); }
      say("Payment received. Activating Premium…", true);
      for (let k = 0; k < 20; k++) { await new Promise(r => setTimeout(r, 1500)); const m = await api("/api/me"); Object.assign(S.me, m); if (m.user.premium) { toast("Premium activated"); return route2(); } }
      say("Payment is processing. Premium turns on automatically in a moment.", true);
    });
    say("Confirm with the wallet button below, on this device.", true);
  } catch (e) { say(e.message); }
}

// ---------------- Settings (playback + equalizer) ----------------
async function savePref(k, v) { S.me.user.prefs[k] = v; try { await api("/api/prefs", { method: "PUT", body: { [k]: v } }); } catch (e) { toast(e.message); } }
const toggle = (k, def = true) => h("label", { class: "sw" }, h("input", { type: "checkbox", checked: S.me.user.prefs[k] ?? def, onchange: e => { savePref(k, e.target.checked); if (k === "shuffle") S.P.shuffle = e.target.checked; } }), h("i"));
const row = (t, s, ctl) => h("div", { class: "set" }, h("div", null, h("b", { text: t }), h("span", { text: s })), ctl);
const sel = (k, opts, def) => h("select", { onchange: e => { savePref(k, e.target.value); if (k === "repeat") S.P.repeat = e.target.value; } }, opts.map(([v, l]) => h("option", { value: v, text: l, selected: (S.me.user.prefs[k] || def) === v })));
export async function settingsView() {
  const P = S.P, page = h("div", { class: "page narrow" }, back("Settings and privacy"));
  page.append(h("div", { class: "card" }, h("h3", { text: "Playback" }), row("Autoplay", "Keep playing similar songs when your queue ends", toggle("autoplay")), row("Repeat", "Loop one song or the whole queue", sel("repeat", [["off", "Off"], ["all", "Queue"], ["one", "Song"]], "off")), row("Shuffle", "Play your queue in random order", toggle("shuffle", false)),
    row("Default volume", "Starting volume", h("input", { type: "range", min: 0, max: 100, value: S.me.user.prefs.volume ?? 80, style: "width:130px;padding:0;accent-color:#fff;background:none", onchange: e => savePref("volume", +e.target.value) }))),
    h("div", { class: "card" }, h("h3", { text: "Audio quality" }), row("Streaming quality", "Used for audio hosted on this site", sel("quality", [["low", "Low"], ["normal", "Normal"], ["high", "High"]], "high")), row("Normalize volume", "Balance loudness between tracks", toggle("normalize"))),
    h("div", { class: "card" }, h("h3", { text: "Spotify playback" }), h("div", { class: "sub", text: S.me.spotify.linked ? "Connected. Full tracks play in this browser (needs Spotify Premium)." : "Connect your own Spotify Premium account to stream full tracks here." }),
      S.me.spotify.configured ? h("a", { class: "pill green", href: "/auth/spotify/start", text: S.me.spotify.linked ? "Reconnect Spotify" : "Connect Spotify" }) : h("div", { class: "muted", text: "The site owner hasn't set up Spotify yet." })));
  const cur = S.me.user.prefs.preset || "Flat", bands = (S.me.user.prefs.eq || [0, 0, 0, 0, 0]).slice(), tag = h("b", { text: cur }), db = BANDS.map((_, i) => h("div", { text: bands[i] + " dB" })), pb = {};
  const sl = BANDS.map((_, i) => h("input", { type: "range", min: -12, max: 12, step: 1, value: bands[i], oninput: e => { bands[i] = +e.target.value; db[i].textContent = bands[i] + " dB"; P.setEq(bands); }, onchange: () => savePref("eq", bands.slice()) }));
  const apply = n => { PRESETS[n].forEach((v, i) => { bands[i] = v; sl[i].value = v; db[i].textContent = v + " dB"; }); P.setEq(bands); savePref("eq", bands.slice()); savePref("preset", n); tag.textContent = n; Object.entries(pb).forEach(([k, b]) => b.classList.toggle("on", k === n)); };
  page.append(h("div", { class: "card" }, h("h3", { text: "Equalizer" }), h("div", { class: "sub", text: "5-band EQ with presets. It shapes audio hosted on this site (ads and downloads). Spotify and YouTube streams are protected, and browsers can't process them." }), tag,
    h("div", { class: "eq" }, BANDS.map(([f, n], i) => h("div", { class: "band" }, db[i], sl[i], h("div", { text: f }), h("div", { text: n })))), h("button", { class: "pill dark", text: "Reset to flat", onclick: () => apply("Flat") }),
    h("div", { class: "presets", style: "margin-top:14px" }, Object.keys(PRESETS).map(n => pb[n] = h("button", { class: "preset" + (n === cur ? " on" : ""), onclick: () => apply(n) }, n, h("small", { text: PRESETS[n].join(" / ") }))))));
  return page;
}
