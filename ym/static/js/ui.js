// Shared UI: icons, covers, rows, sheets, like/playlist actions. State lives in the S singleton.
import { h, api, toast, fmtMs, colorOf, rgb, hueColor } from "./util.js";
export const S = { me: null, P: null, likes: new Set(), lib: null };

const NS = "http://www.w3.org/2000/svg";
const I = { // [path, mode] f = filled, s = stroked
  home: ["M12 2.7 3 9.4V21h6.5v-6.5h5V21H21V9.4z", "f"], homeo: ["M4 10.2 12 4l8 6.2V20h-5.5v-6h-5v6H4z", "s"], search: ["M10.5 3.5a7 7 0 100 14 7 7 0 000-14zM16 16l4.5 4.5", "s"], lib: ["M5 4v16M10 4v16M15.2 5.5l4 14.5", "s"],
  premium: ["M3 8l4.5 4L12 5l4.5 7L21 8l-2 11H5z", "s"], plus: ["M12 5v14M5 12h14", "s"],
  play: ["M7.5 4.8v14.4a.8.8 0 001.2.7l11.5-7.2a.8.8 0 000-1.4L8.7 4.1a.8.8 0 00-1.2.7z", "f"], pause: ["M6 4h4v16H6zM14 4h4v16h-4z", "f"], prev: ["M6 5h2v14H6zM20 5v14L9 12z", "f"], next: ["M16 5h2v14h-2zM4 5v14l11-7z", "f"],
  shuf: ["M16 3h5v5M4 20 21 3M21 16v5h-5M15 15l6 6M4 4l5 5", "s"], rep: ["M17 2l4 4-4 4M3 11V9a3 3 0 013-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 01-3 3H3", "s"],
  heart: ["M12 20.5S3.5 15 3.5 9A4.6 4.6 0 0112 6.6 4.6 4.6 0 0120.5 9c0 6-8.5 11.5-8.5 11.5z", "s"], heartf: ["M12 20.5S3.5 15 3.5 9A4.6 4.6 0 0112 6.6 4.6 4.6 0 0120.5 9c0 6-8.5 11.5-8.5 11.5z", "f"],
  check: ["M12 2a10 10 0 100 20 10 10 0 000-20zm-1.6 14.6L6.2 12.4l1.4-1.4 2.8 2.8 6-6 1.4 1.4z", "f"], dots: ["M12 6.5a1.8 1.8 0 100-3.6 1.8 1.8 0 000 3.6zM12 13.8a1.8 1.8 0 100-3.6 1.8 1.8 0 000 3.6zM12 21.1a1.8 1.8 0 100-3.6 1.8 1.8 0 000 3.6z", "f"],
  down: ["M5 9l7 7 7-7", "s"], left: ["M15 5l-7 7 7 7", "s"], right: ["M9 5l7 7-7 7", "s"], x: ["M6 6l12 12M18 6L6 18", "s"], device: ["M8 3h8a1 1 0 011 1v16a1 1 0 01-1 1H8a1 1 0 01-1-1V4a1 1 0 011-1zM12 17.5a2.5 2.5 0 100-5 2.5 2.5 0 000 5zM12 7h.01", "s"],
  queue: ["M3 6h14M3 12h14M3 18h8M16 15l6 3.5-6 3.5z", "s"], mic: ["M12 15a3 3 0 003-3V6a3 3 0 00-6 0v6a3 3 0 003 3zM5.5 11a6.5 6.5 0 0013 0M12 17.5V21", "s"], clock: ["M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v5.5l3.5 2", "s"],
  gear: ["M12 8.5a3.5 3.5 0 100 7 3.5 3.5 0 000-7zM19 12l2-1-1-3-2.3.3-1.4-1.3.3-2.3-3-1-1 2h-2l-1-2-3 1 .3 2.3-1.4 1.3L4 8l-1 3 2 1v2l-2 1 1 3 2.3-.3 1.4 1.3-.3 2.3 3 1 1-2h2l1 2 3-1-.3-2.3 1.4-1.3L20 17l1-3-2-1z", "s"],
  user: ["M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0", "s"], vol: ["M3 9v6h4l5 4V5L7 9zM16 8.5a5 5 0 010 7", "s"], trash: ["M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13", "s"], logout: ["M9 4H5v16h4M16 8l4 4-4 4M20 12H9", "s"], note: ["M9 18V5l11-2v13M9 18a3 3 0 11-6 0 3 3 0 016 0zM20 16a3 3 0 11-6 0 3 3 0 016 0z", "s"],
  warn: ["M12 3.5 2.8 19.5h18.4zM12 10v4.5M12 17.2v.1", "s"], refresh: ["M20 11a8 8 0 00-14.5-4M4 4v4h4M4 13a8 8 0 0014.5 4M20 20v-4h-4", "s"],
};
export function icon(name, extra = {}) {
  const [d, mode] = I[name] || I.note, s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path");
  s.setAttribute("viewBox", "0 0 24 24"); p.setAttribute("d", d);
  if (mode === "s") { s.setAttribute("fill", "none"); s.setAttribute("stroke", "currentColor"); s.setAttribute("stroke-width", extra.bold ? "3" : "2"); s.setAttribute("stroke-linecap", "round"); s.setAttribute("stroke-linejoin", "round"); }
  else s.setAttribute("fill", "currentColor");
  s.setAttribute("aria-hidden", "true"); s.append(p); return s;
}
export const ib = (n, label, fn, cls = "") => h("button", { class: "ibtn " + cls, title: label, "aria-label": label, onclick: e => { e.stopPropagation(); fn(e); } }, icon(n));

// ---- covers ----
export function cover(item, cls = "") {
  const name = item.title || item.name || "?";
  if (item.img) return h("div", { class: "cv " + cls }, h("img", { src: item.img, alt: "", loading: "lazy" }));
  return h("div", { class: "cv ph " + cls }, name.trim().charAt(0).toUpperCase());          // monochrome placeholder: the artwork is the only colour on screen
}
export function mosaic(covers) {
  if (!covers || !covers.length) return h("div", { class: "cv ph" }, icon("note"));
  if (covers.length < 4) return h("div", { class: "cv" }, h("img", { src: covers[0], alt: "" }));
  return h("div", { class: "cv mos" }, covers.slice(0, 4).map(c => h("img", { src: c, alt: "" })));
}
export const likedCover = () => h("div", { class: "cv liked" }, icon("heartf"));
export const avatar = (cls = "") => h("div", { class: "avatar " + cls }, (S.me.user.name || "?").charAt(0).toUpperCase());

// ---- actions ----
export async function toggleLike(t) {
  try {
    if (S.likes.has(t.id)) { await api("/api/likes/" + t.id, { method: "DELETE" }); S.likes.delete(t.id); toast("Removed from Favorites"); }
    else { await api("/api/likes/" + t.id, { method: "PUT" }); S.likes.add(t.id); toast("Added to Favorites"); }
    document.querySelectorAll(`[data-like="${t.id}"]`).forEach(b => paintLike(b, t.id)); S.refreshLib && S.refreshLib();
  } catch (e) { toast(e.message); }
}
export function paintLike(b, id) { const on = S.likes.has(id); b.classList.toggle("on", on); b.replaceChildren(icon(on ? "heartf" : "heart")); b.setAttribute("aria-pressed", on); }
export function likeBtn(t, cls = "") { const b = h("button", { class: "ibtn like " + cls, "aria-label": "Like", onclick: e => { e.stopPropagation(); toggleLike(t); } }); b.dataset.like = t.id; paintLike(b, t.id); return b; }

export function sheet(title, items) {
  const close = () => m.remove();
  const m = h("div", { class: "scrim", onclick: e => e.target === m && close() }, h("div", { class: "sheet", role: "dialog" }, title ? h("h3", { class: "ell", text: title }) : null,
    items.map(it => h("button", { class: "it " + (it.cls || ""), onclick: () => { close(); it.fn(); } }, icon(it.icon), it.label))));
  document.body.append(m); return close;
}
export function promptName(title, cta, fn) {
  const inp = h("input", { placeholder: "Playlist name", maxlength: 60, autofocus: true }), m = h("div", { class: "scrim", onclick: e => e.target === m && m.remove() },
    h("div", { class: "sheet pad", role: "dialog" }, h("h3", { class: "dlgtitle", text: title }), inp, h("div", { class: "dlgbtns" },
      h("button", { class: "pill dark", text: "Cancel", onclick: () => m.remove() }), h("button", { class: "pill", text: cta, onclick: async () => { if (!inp.value.trim()) return; m.remove(); await fn(inp.value.trim()); } }))));
  document.body.append(m); setTimeout(() => inp.focus(), 50);
}
export async function addToPlaylist(t) {
  const { items } = await api("/api/playlists"), add = async id => { await api(`/api/playlists/${id}/items`, { method: "POST", body: { track_id: t.id } }); toast("Added to playlist"); S.refreshLib && S.refreshLib(); };
  sheet("Add to playlist", [{ icon: "plus", label: "New playlist", fn: () => promptName("Name your playlist", "Create", async n => { const r = await api("/api/playlists", { method: "POST", body: { name: n } }); await add(r.id); }) },
    ...items.map(p => ({ icon: "note", label: `${p.name} · ${p.n}`, fn: () => add(p.id) }))]);
}
export function trackMenu(t, extra = []) {
  sheet(`${t.title} · ${t.artist}`, [
    { icon: S.likes.has(t.id) ? "heartf" : "heart", label: S.likes.has(t.id) ? "Remove from Favorites" : "Add to Favorites", fn: () => toggleLike(t) },
    { icon: "plus", label: "Add to playlist", fn: () => addToPlaylist(t) }, { icon: "queue", label: "Add to queue", fn: () => S.P.add(t) },
    ...(t.album_id ? [{ icon: "note", label: "Go to album", fn: () => location.hash = "#/album/" + t.album_id }] : []),
    ...(t.artists && t.artists[0] && t.artists[0].id ? [{ icon: "user", label: "Go to artist", fn: () => location.hash = "#/artist/" + t.artists[0].id }] : []), ...extra]);
}

// ---- rows / cards ----
export function trackRow(t, list, i, o = {}) {
  const cur = S.P.cur && S.P.cur.id === t.id;
  return h("div", { class: "row" + (cur ? " cur" : ""), role: "button", tabindex: 0, "data-tid": t.id, onclick: () => S.P.playList(list, i), onkeydown: e => e.key === "Enter" && S.P.playList(list, i) },
    o.num ? h("span", { class: "n", text: i + 1 }) : cover(t), h("div", { class: "x" }, h("div", { class: "t ell" }, t.explicit ? h("span", { class: "e", text: "E" }) : null, t.title), h("div", { class: "s ell", text: t.artist })),
    o.like !== false ? likeBtn(t, "sm") : null, ib("dots", "More options", () => trackMenu(t, o.extra || []), "sm"));
}
export const shelfCard = (item, onclick, o = {}) => h("button", { class: "sc" + (o.wide ? " wide" : "") + (o.round ? " round" : ""), onclick },
  h("div", { class: "cv-wrap" }, o.cv || cover(item, ""), o.badge ? h("span", { class: "badge", text: o.badge }) : null), h("b", { class: "ell", text: item.title || item.name }), h("span", { text: o.sub ?? item.artist ?? "" }));
export const empty = (title, sub, btn) => h("div", { class: "empty" }, h("h3", { text: title }), h("div", { text: sub }), btn || null);
export const tint = c => h("div", { class: "tint", style: `background:radial-gradient(60% 90% at 22% 0%,${rgb(c, 0.55)} 0%,${rgb(c, 0.16)} 55%,transparent 80%)` });   // soft ambient light from the cover art

// Friendly explanation for a failed page load. Spotify problems get plain words, with the technical reason one click away.
const WHY = {
  spotify_forbidden: ["Spotify turned this request down", "The music catalog answered with a 403 (forbidden). That's a setting on the Spotify app behind this site, not something you did."],
  spotify_not_configured: ["Music catalog not connected yet", "This site needs Spotify keys before it can show songs. An admin can add them in the admin panel."],
  spotify_credentials: ["Spotify rejected the app's keys", "The Client ID or secret saved for this site isn't being accepted."],
  spotify_rate: ["Spotify is busy right now", "Too many requests were sent at once. Give it a few seconds and try again."],
  spotify_error: ["The music catalog isn't answering", "Spotify returned an unexpected response."],
  catalog_unreachable: ["Can't reach the music catalog", "The server couldn't connect to the song catalog. Check the connection and try again."],
  catalog_rate: ["The music catalog is busy", "Too many requests were sent at once. Give it a few seconds and try again."],
  catalog_error: ["The music catalog isn't answering", "It returned an unexpected response."],
};
export function errorState(e, retry) {
  const [title, body] = WHY[e.code] || ["Something went wrong", e.message || "Please try again."], tech = [e.status && `HTTP ${e.status}`, e.code, e.message].filter(Boolean).join(" · ");
  return h("div", { class: "state" }, h("div", { class: "stateic" }, icon("warn")), h("h3", { text: title }), h("p", { text: body }),
    h("div", { class: "statebtns" }, retry ? h("button", { class: "pill", onclick: retry }, icon("refresh"), "Try again") : null, h("a", { class: "pill dark", href: "#/", text: "Back home" })),
    e.hint || tech ? h("details", { class: "tech" }, h("summary", { text: "Technical details" }), e.hint ? h("p", { text: e.hint }) : null, h("code", { text: tech })) : null);
}
export const notice = n => h("div", { class: "notice", role: "status" }, icon("warn"), h("div", {}, h("b", { text: "Showing what we have" }), h("span", { text: " — " + n.message + ". Your library, history and favorites still work." })));
export { colorOf, rgb, hueColor, fmtMs };
