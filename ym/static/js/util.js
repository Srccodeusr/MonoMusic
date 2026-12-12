// Tiny DOM + fetch helpers. Everything is built with textContent/createElement, never innerHTML, so API data can't inject markup.
export const $ = (s, r = document) => r.querySelector(s);
export function h(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === "class") e.className = v; else if (k === "style") e.style.cssText = v; else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (k === "value") e.value = v; else e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat(Infinity)) if (c != null && c !== false) e.append(c.nodeType ? c : document.createTextNode(String(c)));
  return e;
}
export const csrf = () => $('meta[name="csrf"]').content;
export async function api(path, { method = "GET", body, base = "" } = {}) {
  const r = await fetch(base + path, { method, credentials: "same-origin", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf() }, body: body ? JSON.stringify(body) : undefined });
  let j = {}; try { j = await r.json(); } catch {}
  if (!r.ok) { const e = new Error(j.error || "Something went wrong"); e.status = r.status; e.code = j.code || ""; e.hint = j.hint || ""; throw e; }
  return j;
}
export const fmtMs = ms => { const s = Math.max(0, Math.floor(ms / 1000)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
export function toast(msg) { const t = $("#toast"); if (!t) return; t.textContent = msg; t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => t.hidden = true, 3200); }
export const debounce = (f, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; };

// ---- colours: dominant colour of cover art (drives the soft ambient glow behind headers); deterministic fallback when there is no art ----
const _cc = new Map();
export function hueColor(s) {
  let x = 7; for (const c of s || "x") x = (x * 31 + c.charCodeAt(0)) >>> 0;
  const hh = (x % 360) / 360, q = 0.55 * (1 + 0.35), p = 2 * 0.35 - q, f = t => { t = (t + 1) % 1; return t < 1 / 6 ? p + (q - p) * 6 * t : t < 1 / 2 ? q : t < 2 / 3 ? p + (q - p) * (2 / 3 - t) * 6 : p; };
  return [f(hh + 1 / 3), f(hh), f(hh - 1 / 3)].map(v => Math.round(v * 255 * 0.8));
}
export function colorOf(url, seed) {
  const k = url || "seed:" + seed; if (_cc.has(k)) return Promise.resolve(_cc.get(k));
  const done = c => { _cc.set(k, c); return c; };
  if (!url) return Promise.resolve(done(hueColor(seed)));
  return new Promise(res => {
    const im = new Image(); im.crossOrigin = "anonymous";
    im.onload = () => { try { const c = document.createElement("canvas"); c.width = c.height = 8; const x = c.getContext("2d"); x.drawImage(im, 0, 0, 8, 8);
      const d = x.getImageData(0, 0, 8, 8).data; let r = 0, g = 0, b = 0, n = d.length / 4; for (let i = 0; i < d.length; i += 4) { r += d[i]; g += d[i + 1]; b += d[i + 2]; }
      res(done([r / n, g / n, b / n].map(v => Math.round(v * 0.72)))); } catch { res(done(hueColor(seed))); } };
    im.onerror = () => res(done(hueColor(seed))); im.src = url;
  });
}
export const rgb = (c, a = 1) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
