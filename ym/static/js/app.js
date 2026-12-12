import { $, h, api, fmtMs, toast, debounce, colorOf } from "./util.js";
import { Player } from "./player.js";
import { S, icon, ib, cover, mosaic, likedCover, avatar, likeBtn, paintLike, sheet, promptName, trackRow, trackMenu, shelfCard, empty, tint, addToPlaylist, errorState, notice } from "./ui.js";
import { accountView, settingsView, premiumView, accountMenu } from "./account.js";

const main = () => $("#main");
const go = hash => { location.hash = hash; };
const CATS = ["Pop", "Hip-Hop", "Bollywood", "Punjabi", "Rock", "Romance", "Lo-Fi", "Party", "Workout", "Focus", "Indie", "Chill"];
const greet = () => { const t = new Date().getHours(); return t < 12 ? "Good morning" : t < 18 ? "Good afternoon" : "Good evening"; };
const headRow = (title, extra = [], eyebrow = "") => h("div", { class: "pagehead" }, h("button", { class: "avbtn", onclick: () => accountMenu(), "aria-label": "Account" }, avatar()), h("div", { class: "ptext" }, eyebrow ? h("p", { class: "eyebrow", text: eyebrow }) : null, h("h1", { text: title })), extra);
const shelf = (title, items, render, link) => h("div", null, h("h2", { class: "sec" }, title, link || ""), h("div", { class: "shelf" }, items.map(render)));
const playBtn = (list, onclick) => h("button", { class: "pbtn", "aria-label": "Play", onclick: onclick || (() => list.length && S.P.playList(list, 0)) }, icon("play"));
async function view(el, fn) {
  el.replaceChildren(h("div", { class: "page" }, h("div", { class: "loading" }, h("i"), h("i"), h("i"))));
  try { el.replaceChildren(await fn()); } catch (e) { el.replaceChildren(h("div", { class: "page" }, errorState(e, () => view(el, fn)))); }
}

// ================= views =================
const routes = {
  async home() {
    const d = await api("/api/home"), page = h("div", { class: "page" }), body = h("div");
    const chips = ["All", "Music", "Videos", "Mixes"].map((c, i) => h("button", { class: "chip" + (i ? "" : " on"), text: c, onclick: e => { chips.forEach(x => x.classList.remove("on")); e.target.classList.add("on"); draw(c); } }));
    const lib = S.lib || await api("/api/library"), tiles = [];
    tiles.push(h("button", { class: "qt", onclick: () => go("#/liked") }, likedCover(), h("b", { text: "Favorites" })));
    lib.playlists.slice(0, 5).forEach(p => tiles.push(h("button", { class: "qt", onclick: () => go("#/playlist/" + p.id) }, mosaic(p.covers), h("b", { text: p.name }))));
    d.recent.forEach((t, i) => tiles.length < 8 && tiles.push(h("button", { class: "qt", onclick: () => S.P.playList(d.recent, i) }, cover(t), h("b", { text: t.title }))));
    function draw(c) {
      body.replaceChildren();
      if (c === "All") body.append(h("div", { class: "quick" }, tiles));
      if (c === "All" && d.ad) body.append(h("div", { class: "ad" }, h("div", { class: "art" }, d.ad.image_url ? h("img", { src: d.ad.image_url, alt: "" }) : null, h("span", { class: "lbl", text: "Advertisement" })),
        h("div", { class: "foot" }, h("b", { text: d.ad.title }), d.ad.click_url ? h("a", { class: "pill", href: d.ad.click_url, target: "_blank", rel: "noopener noreferrer sponsored", text: "Learn more" }) : null)));
      for (const s of d.sections) {
        if (!s.items.length) continue; if (c === "Videos" && s.kind !== "videos") continue; if (c === "Mixes" && s.id !== "mixes") continue; if (c === "Music" && s.kind === "videos") continue;
        if (s.id === "heavy" && c === "All") { body.append(shelf("Pick up where you left off", s.items, (t, i) => shelfCard(t, () => S.P.playList(s.items, i)))); continue; }
        body.append(shelf(s.id === "trending" ? "Picked for you" : s.title, s.items, (t, i) => shelfCard(t, () => S.P.playList(s.items, i), s.kind === "videos" ? { wide: true, badge: fmtMs(t.ms) } : {})));
      }
      if (!body.children.length) body.append(empty("Nothing here yet", "Play something and we'll fill this in."));
    }
    draw("All"); const first = (S.me.user.name || "").split(" ")[0] || "there";
    page.append(headRow(`${greet()}, ${first}`, [], "Home"), h("div", { class: "chips" }, chips), ...(d.notice ? [notice(d.notice)] : []), body); return page;
  },

  async search(q) {
    const page = h("div", { class: "page" }), box = searchBox(q); page.append(h("div", { class: "mobileonly" }, headRow("Search", [], "Discover")), box);
    if (!q) { page.append(h("h2", { class: "sec", text: "Browse all" }), h("div", { class: "browse" }, CATS.map((n, i) => h("button", { class: "cat", onclick: () => go("#/search?q=" + encodeURIComponent(n + " music")) }, h("span", { class: "n", text: String(i + 1).padStart(2, "0") }), n)))); return page; }
    const r = await api("/api/search?q=" + encodeURIComponent(q)), body = h("div"); let f = "All";
    const chips = ["All", "Songs", "Artists", "Albums"].map(c => h("button", { class: "chip" + (c === "All" ? " on" : ""), text: c, onclick: e => { chips.forEach(x => x.classList.remove("on")); e.target.classList.add("on"); f = c; draw(); } }));
    const draw = () => {
      body.replaceChildren(); const all = f === "All";
      if (all && r.tracks[0]) { const t = r.tracks[0]; body.append(h("h2", { class: "sec", text: "Top result" }), h("button", { class: "topres", onclick: () => S.P.playList(r.tracks, 0) }, cover(t, "big"), h("b", { text: t.title }), h("span", { class: "muted", text: "Song • " + t.artist }))); }
      if ((all || f === "Songs") && r.library.length) body.append(h("h2", { class: "sec", text: "In your library" }), h("div", { class: "rows" }, r.library.map((t, i) => trackRow(t, r.library, i))));
      if ((all || f === "Songs") && r.tracks.length) body.append(h("h2", { class: "sec", text: "Songs" }), h("div", { class: "rows" }, r.tracks.map((t, i) => trackRow(t, r.tracks, i))));
      if ((all || f === "Artists") && r.artists.length) body.append(shelf("Artists", r.artists, a => shelfCard(a, () => go("#/artist/" + a.id), { round: true, sub: "Artist" })));
      if ((all || f === "Albums") && r.albums.length) body.append(shelf("Albums", r.albums, a => shelfCard(a, () => go("#/album/" + a.id), { sub: a.artist })));
      if (!body.children.length) body.append(empty(`No results for “${q}”`, "Check the spelling or try fewer words."));
    };
    draw(); page.append(h("div", { class: "chips" }, chips), body); return page;
  },

  async library() {
    const lib = await api("/api/library"); S.lib = lib; const page = h("div", { class: "page" });
    page.append(headRow("Library", [ib("plus", "Create", () => createMenu())], "Yours"), h("div", { class: "rows" }, libRows(lib, true)));
    return page;
  },

  async liked() {
    const { items } = await api("/api/likes"); S.likes = new Set(items.map(t => t.id)); const c = [69, 10, 245].map((v, i) => [80, 60, 190][i]);
    const page = h("div", { class: "page" }, tint([80, 56, 180]), h("div", { class: "hero" }, likedCover(), h("h1", { text: "Favorites" }), h("div", { class: "by", text: `${items.length} songs` })),
      h("div", { class: "actions" }, h("span", { class: "sp" }), items.length ? playBtn(items) : null));
    page.append(items.length ? h("div", { class: "rows" }, items.map((t, i) => trackRow(t, items, i))) : empty("Songs you love will appear here", "Save songs by tapping the heart.", h("a", { class: "pill", href: "#/search", text: "Find songs" }))); return page;
  },
  async history() {
    const { items } = await api("/api/history"), page = h("div", { class: "page" }, headRow("Recents", [], "History"));
    page.append(items.length ? h("div", { class: "rows" }, items.map((t, i) => trackRow(t, items, i))) : empty("Nothing played yet", "Your listening history shows up here.")); return page;
  },
  async playlist(id) {
    const p = await api("/api/playlists/" + id), col = await colorOf(p.items[0] && p.items[0].img, p.name);
    const page = h("div", { class: "page" }, tint(col), h("div", { class: "hero" }, mosaic(p.items.map(t => t.img).filter(Boolean)), h("h1", { text: p.name }), h("div", { class: "by", text: `${S.me.user.name} • ${p.items.length} songs` })),
      h("div", { class: "actions" }, ib("dots", "More", () => sheet(p.name, [{ icon: "trash", label: "Delete playlist", cls: "red", fn: async () => { await api("/api/playlists/" + id, { method: "DELETE" }); toast("Playlist deleted"); S.refreshLib(); go("#/library"); } }])), h("span", { class: "sp" }), p.items.length ? playBtn(p.items) : null));
    page.append(p.items.length ? h("div", { class: "rows" }, p.items.map((t, i) => trackRow(t, p.items, i, { extra: [{ icon: "trash", label: "Remove from this playlist", fn: async () => { await api(`/api/playlists/${id}/items/${t.id}`, { method: "DELETE" }); route(); } }] })))
      : empty("Let's find something for your playlist", "Search for songs and tap ⋯ to add them.", h("a", { class: "pill", href: "#/search", text: "Search" }))); return page;
  },
  async album(id) {
    const a = await api("/api/album/" + id), col = await colorOf(a.img, a.name);
    return h("div", { class: "page" }, tint(col), h("div", { class: "hero" }, cover(a), h("h1", { text: a.name }), h("div", { class: "by", text: `Album • ${a.artist} • ${a.year}` })),
      h("div", { class: "actions" }, h("span", { class: "sp" }), playBtn(a.tracks)), h("div", { class: "rows" }, a.tracks.map((t, i) => trackRow(t, a.tracks, i, { num: true }))));
  },
  async artist(id) {
    const d = await api("/api/artist/" + id), col = await colorOf(d.artist.img, d.artist.name);
    return h("div", { class: "page" }, tint(col), h("div", { class: "hero round" }, cover(d.artist), h("h1", { text: d.artist.name }), h("div", { class: "by", text: d.artist.followers ? d.artist.followers.toLocaleString() + " followers" : "Artist" })),
      h("div", { class: "actions" }, h("span", { class: "sp" }), playBtn(d.tracks)), h("h2", { class: "sec", text: "Popular" }), h("div", { class: "rows" }, d.tracks.slice(0, 7).map((t, i) => trackRow(t, d.tracks, i, { num: true }))),
      d.albums.length ? shelf("Discography", d.albums, a => shelfCard(a, () => go("#/album/" + a.id), { sub: a.year })) : null);
  },
  async queue() {
    const P = S.P, page = h("div", { class: "page" }, headRow("Queue", [], "Up next"));
    if (P.cur) page.append(h("h2", { class: "sec", text: "Now playing" }), h("div", { class: "rows" }, trackRow(P.cur, [P.cur], 0)));
    const up = P.queue.slice(P.i + 1);
    page.append(h("h2", { class: "sec" }, "Next in queue", up.length ? h("button", { class: "chip", text: "Clear", onclick: () => { P.queue = P.cur ? [P.cur] : []; P.i = 0; route(); } }) : ""),
      up.length ? h("div", { class: "rows" }, up.map((t, k) => trackRow(t, P.queue, P.i + 1 + k))) : empty("Your queue is empty", "Add songs with ⋯ → Add to queue."));
    const rec = h("div"); page.append(h("h2", { class: "sec", text: "Recommended" }), rec);
    api("/api/recs" + (P.cur ? "?seed=" + P.cur.id : "")).then(r => rec.replaceChildren(h("div", { class: "rows" }, r.items.map((t, i) => trackRow(t, r.items, i))))).catch(e => rec.replaceChildren(h("div", { class: "muted", text: e.message }))); return page;
  },
  async lyrics() { const page = h("div", { class: "page" }, headRow("Lyrics", [], "Sing along")); if (!S.P.cur) return page.append(empty("Play a song to see lyrics", "Synced lyrics follow the track.")) || page; page.append(await lyricsBlock(S.P.cur, true)); return page; },
  async premium() { return premiumView(); }, async account() { return accountView(); }, async settings() { return settingsView(); },
};
function libRows(lib, withLiked = false) {
  const rows = lib.playlists.map(p => { const b = h("button", { class: "row", onclick: () => go("#/playlist/" + p.id) }, mosaic(p.covers), h("div", { class: "x" }, h("div", { class: "t ell", text: p.name }), h("div", { class: "s", text: withLiked ? `Playlist • ${S.me.user.name}` : "Playlist" }))); b.dataset.pl = p.id; return b; });
  if (!withLiked) return rows.length ? rows : [h("p", { class: "sidehint", text: "No playlists yet. Tap + to make one." })];
  return [h("button", { class: "row", onclick: () => go("#/liked") }, likedCover(), h("div", { class: "x" }, h("div", { class: "t", text: "Favorites" }), h("div", { class: "s", text: `Playlist • ${lib.liked.n} songs` }))), ...rows];
}
function createMenu() {
  sheet("Create", [{ icon: "note", label: "New playlist", fn: () => promptName("Name your playlist", "Create", async n => { const r = await api("/api/playlists", { method: "POST", body: { name: n } }); await S.refreshLib(); go("#/playlist/" + r.id); }) }]);
}
let lyricTick = null;
async function lyricsBlock(t, solo) {
  const l = await api("/api/lyrics/" + t.id), card = h("div", { class: solo ? "" : "lyrcard" }); lyricTick = null; if (!solo) card.append(h("h3", { text: "Lyrics" }));
  if (l.synced) {
    const lines = l.synced.split("\n").map(s => /^\[(\d+):(\d+(?:\.\d+)?)\](.*)$/.exec(s)).filter(Boolean).map(m => [(+m[1] * 60 + +m[2]) * 1000, m[3].trim() || "♪"]), wrap = h("div", { class: "lyr" }, lines.map(([ms, tx]) => h("p", { text: tx, onclick: () => S.P.seek(ms) }))); card.append(wrap); let last = -2;
    lyricTick = () => { let k = lines.findIndex(x => x[0] > S.P.pos) - 1; if (k < -1) k = lines.length - 1; if (k === last) return; last = k; [...wrap.children].forEach((p, j) => p.className = j === k ? "on" : j < k ? "past" : ""); if (solo && wrap.children[k]) wrap.children[k].scrollIntoView({ block: "center", behavior: "smooth" }); };
  } else if (l.plain) card.append(h("div", { class: "plain", text: l.plain })); else card.append(h("div", { class: "muted", text: "No lyrics found for this track." }));
  return card;
}

// ================= search box with suggestions (used on the Search page and the desktop top bar) =================
function searchBox(q = "") {
  const input = h("input", { placeholder: "Search songs, artists, albums", "aria-label": "Search", autocomplete: "off", maxlength: 80, value: q }), sug = h("div", { class: "sug", hidden: true });
  const run = s => { sug.hidden = true; go("#/search?q=" + encodeURIComponent(s)); };
  const fetchSug = debounce(async () => { const v = input.value.trim(); if (v.length < 2) return sug.hidden = true;
    try { const { items } = await api("/api/suggest?q=" + encodeURIComponent(v)); sug.replaceChildren(...items.map(s => h("button", { onclick: () => run(s.text) }, s.img ? cover({ img: s.img, name: s.text }) : icon("search"), h("span", { class: "ell", text: s.text }), h("small", { text: s.type })))); sug.hidden = !items.length; } catch {} }, 180);
  input.addEventListener("input", fetchSug); input.addEventListener("keydown", e => { if (e.key === "Enter" && input.value.trim()) run(input.value.trim()); if (e.key === "Escape") sug.hidden = true; });
  input.addEventListener("focus", () => { if (innerWidth >= 900 && !location.hash.startsWith("#/search")) go("#/search"); });
  document.addEventListener("click", e => { if (!e.target.closest(".sbar")) sug.hidden = true; });
  return h("div", { class: "sbar" }, icon("search"), input, sug);
}

// ================= shell =================
const prog = el => el.style.setProperty("--p", el.value / (+el.max || 100) * 100 + "%");       // filled part of a range slider
function shell() {
  const P = S.P, u = S.me.user, site = S.me.site || "MonoMusic";
  const link = ([ic, label, href]) => h("a", { class: "navlink", href, "data-h": href }, icon(ic), h("span", { text: label }));
  const groups = [["Discover", [["homeo", "Home", "#/"], ["search", "Search", "#/search"]]], ["Your music", [["heart", "Favorites", "#/liked"], ["clock", "Recents", "#/history"], ["queue", "Queue", "#/queue"], ["mic", "Lyrics", "#/lyrics"]]]];
  const nav = [["home", "Home", "#/"], ["search", "Search", "#/search"], ["lib", "Library", "#/library"], ["premium", "Premium", "#/premium"]];
  const bottom = h("nav", { class: "bottomnav", "aria-label": "Main" }, nav.map(([n, l, hr]) => h("a", { href: hr, "data-h": hr }, icon(n === "home" ? "homeo" : n), l)), h("button", { onclick: createMenu, "aria-label": "Create" }, icon("plus"), "Create"));
  const side = h("aside", { class: "side" },
    h("a", { class: "brand", href: "#/" }, h("img", { class: "mark", src: "/static/img/logo.svg", alt: "", width: 26, height: 19 }), h("span", { text: site })),
    h("nav", { class: "navs", "aria-label": "Sections" }, groups.map(([t, items]) => h("div", { class: "ngroup" }, h("p", { class: "ntitle", text: t }), items.map(link)))),
    h("div", { class: "ngroup plgroup" }, h("div", { class: "ntitle row2" }, h("span", { text: "Playlists" }), ib("plus", "New playlist", createMenu, "sm")), h("div", { class: "list", id: "liblist" })),
    h("div", { class: "sidefoot" }, u.premium ? h("span", { class: "tag", text: "Premium" }) : h("a", { class: "upsell", href: "#/premium" }, h("b", { text: "Go Premium" }), h("span", { text: "No ads, higher quality, background play." })),
      h("button", { class: "me", onclick: () => accountMenu(), "aria-label": "Your profile" }, avatar(), h("span", { class: "ell", text: u.name }), icon("gear"))));
  const top = h("header", { class: "topbar" }, searchBox(), h("div", { class: "r" }, u.premium ? null : h("a", { class: "pill sm", href: "#/premium", text: "Go Premium" }), h("button", { class: "avbtn", onclick: () => accountMenu(), "aria-label": "Account" }, avatar())));
  // --- mini player (mobile) ---
  let mini = h("div", { class: "mini", role: "button", onclick: e => !e.target.closest("button") && openNow() }), mcv = h("div"), mt = h("div", { class: "t ell" }), ms = h("div", { class: "s ell" }), mpr = h("i"), mplay = h("button", { class: "play", "aria-label": "Play/Pause", onclick: e => { e.stopPropagation(); P.toggle(); } }, icon("play")), mlike = h("span");
  mini.append(mcv, h("div", { class: "x" }, mt, ms), ib("device", "Devices", () => toast("Devices: playback runs in this browser")), mlike, mplay, h("div", { class: "pr" }, mpr)); mini.hidden = true;
  // --- desktop bar ---
  let bcv = h("div"), bt = h("div", { class: "t ell" }), bs = h("div", { class: "s ell" }), blike = h("span"), cur = h("span", { text: "0:00" }), tot = h("span", { text: "0:00" }), bplay = h("button", { class: "play", "aria-label": "Play/Pause", onclick: () => P.toggle() }, icon("play"));
  const seek = h("input", { type: "range", class: "seek", min: 0, max: 1000, value: 0, "aria-label": "Seek", oninput: e => { prog(e.target); P.dur && P.seek(P.dur * e.target.value / 1000); } });
  const vol = h("input", { type: "range", class: "seek vol", min: 0, max: 100, value: P.vol * 100, "aria-label": "Volume", oninput: e => { prog(e.target); P.setVol(e.target.value / 100); } }); prog(vol); prog(seek);
  const bar = h("div", { class: "bar" }, h("div", { class: "meta" }, bcv, h("div", { class: "mx" }, bt, bs), blike), h("div", { class: "c" }, h("div", { class: "btns" }, ib("shuf", "Shuffle", () => { P.shuffle = !P.shuffle; toast("Shuffle " + (P.shuffle ? "on" : "off")); }), ib("prev", "Previous", () => P.prev()), bplay, ib("next", "Next", () => P.next()), ib("rep", "Repeat", () => { P.repeat = { off: "all", all: "one", one: "off" }[P.repeat]; toast("Repeat: " + P.repeat); })), h("div", { class: "prog" }, cur, seek, tot)),
    h("div", { class: "rt" }, ib("mic", "Lyrics", () => go("#/lyrics")), ib("queue", "Queue", () => go("#/queue")), icon("vol"), vol));
  const adbar = h("div", { class: "adbar", hidden: true });
  $("#app").replaceChildren(side, top, h("main", { class: "main", id: "main" }), bar, mini, adbar, bottom);
  const fresh = () => { const t = P.cur; for (const [cv, tt, ss, lk] of [[mcv, mt, ms, mlike], [bcv, bt, bs, blike]]) { const c = t ? cover(t) : h("div", { class: "cv ph" }, "♪"); cv.replaceWith(c); (cv === mcv ? (mcv = c) : (bcv = c)); tt.textContent = t ? t.title : "Nothing playing"; ss.textContent = t ? t.artist : "Pick something to play"; lk.replaceWith(t ? likeBtn(t, "sm") : h("span")); }
    mini.hidden = !t; document.body.classList.toggle("has-mini", !!t); };
  const paint = () => { for (const b of [mplay, bplay]) b.replaceChildren(icon(P.playing ? "pause" : "play")); };
  // keep references fresh after replaceWith
  const lk = () => { mlike = mini.querySelector(".like") || mlike; blike = bar.querySelector(".like") || blike; };
  P.addEventListener("track", () => { fresh(); lk(); nowUpdate(); if (/^#\/(queue|lyrics)/.test(location.hash)) route(); });
  P.addEventListener("state", () => { paint(); nowPaint(); });
  P.addEventListener("tick", () => { const r = P.dur ? P.pos / P.dur : 0; mpr.style.width = r * 100 + "%"; seek.value = r * 1000; prog(seek); cur.textContent = fmtMs(P.pos); tot.textContent = fmtMs(P.dur); nowTick(); lyricTick && lyricTick(); });
  P.addEventListener("video", () => { $("#ytholder").classList.add("on"); });
  P.addEventListener("ad", e => { const ad = e.detail; adbar.hidden = !ad; if (ad) adbar.replaceChildren(ad.image_url ? h("img", { src: ad.image_url, alt: "" }) : "", h("span", { text: "Ad · " + ad.title }), ad.click_url ? h("a", { class: "pill sm", href: ad.click_url, target: "_blank", rel: "noopener noreferrer sponsored", text: "Learn more" }) : "", h("small", { text: "Premium removes ads" })); });
  S.refreshLib = async () => { S.lib = await api("/api/library"); const l = $("#liblist"); if (l) { l.replaceChildren(...libRows(S.lib)); markPlaylist(); } };
  S.refreshLib(); fresh(); paint();
}
let curPlaylist = "";
const markPlaylist = () => document.querySelectorAll("#liblist .row").forEach(r => r.classList.toggle("on", !!curPlaylist && r.dataset.pl === curPlaylist));

// ================= full-screen player =================
let now = null;
function buildNow() {
  const P = S.P, bg = h("div", { class: "bg" }), art = h("div", { class: "art" }), meta = h("div", { class: "meta" }), seek = h("input", { type: "range", class: "seek", min: 0, max: 1000, value: 0, "aria-label": "Seek", oninput: e => { prog(e.target); P.dur && P.seek(P.dur * e.target.value / 1000); } });
  const cur = h("span", { text: "0:00" }), tot = h("span", { text: "0:00" }), big = h("button", { class: "big", "aria-label": "Play/Pause", onclick: () => P.toggle() }, icon("play")), lyr = h("div");
  const shuf = ib("shuf", "Shuffle", () => { P.shuffle = !P.shuffle; shuf.classList.toggle("on", P.shuffle); }, P.shuffle ? "on" : ""), rep = ib("rep", "Repeat", () => { P.repeat = { off: "all", all: "one", one: "off" }[P.repeat]; rep.classList.toggle("on", P.repeat !== "off"); toast("Repeat: " + P.repeat); }, P.repeat !== "off" ? "on" : "");
  const el = h("div", { class: "nowfs", role: "dialog", "aria-label": "Now playing" }, bg, h("div", { class: "in" }, h("div", { class: "top" }, ib("down", "Close", () => history.back()), h("div", null, h("small", { text: "PLAYING FROM" }), h("b", { text: "Your queue" })), ib("dots", "More", () => P.cur && trackMenu(P.cur))), art, meta,
    seek, h("div", { class: "times" }, cur, tot), h("div", { class: "ctrls" }, shuf, ib("prev", "Previous", () => P.prev()), big, ib("next", "Next", () => P.next()), rep), h("div", { class: "extra" }, ib("device", "Devices", () => toast("Playback runs in this browser")), ib("queue", "Queue", () => go("#/queue"))), lyr));
  document.body.append(el); now = { el, bg, art, meta, seek, cur, tot, big, lyr, id: null };
}
async function nowUpdate() {
  if (!now) return; const t = S.P.cur; if (!t) return; now.art.replaceChildren(t.img ? h("img", { src: t.img, alt: "" }) : cover(t));
  now.meta.replaceChildren(h("div", { class: "x" }, h("b", { class: "ell", text: t.title }), h("span", { class: "ell", text: t.artist })), likeBtn(t));
  now.bg.style.backgroundImage = t.img ? `url("${t.img.replace(/["\\\n\r]/g, "")}")` : "";          // blurred cover art is the ambient light
  if (now.id !== t.id) { now.id = t.id; now.lyr.replaceChildren(); lyricsBlock(t, false).then(b => { if (now.id === t.id) now.lyr.replaceChildren(b); }).catch(() => {}); }
}
const nowPaint = () => now && now.big.replaceChildren(icon(S.P.playing ? "pause" : "play"));
const nowTick = () => { if (!now) return; const P = S.P; now.seek.value = P.dur ? P.pos / P.dur * 1000 : 0; prog(now.seek); now.cur.textContent = fmtMs(P.pos); now.tot.textContent = fmtMs(P.dur); };
function openNow() { if (!S.P.cur) return toast("Pick a song first"); if (!now) buildNow(); location.hash.startsWith("#/now") || (S.back = location.hash || "#/", go("#/now")); }

// ================= router =================
async function route() {
  const hash = location.hash || "#/"; const [path, qs] = hash.slice(1).split("?"), [, name, arg] = path.split("/"), q = new URLSearchParams(qs || "").get("q") || "";
  const isNow = name === "now"; if (isNow) { if (!S.P.cur) return history.back(); if (!now) buildNow(); }
  if (now) { now.el.classList.toggle("open", isNow); document.body.style.overflow = ""; nowUpdate(); nowPaint(); nowTick(); $("#ytholder").classList.toggle("full", isNow && S.P.mode === "youtube"); if (now.art) now.art.classList.toggle("vid", isNow && S.P.mode === "youtube"); }
  if (isNow) return; lyricTick = null;
  const key = { "": "home", search: "search", library: "library", liked: "liked", history: "history", playlist: "playlist", album: "album", artist: "artist", queue: "queue", lyrics: "lyrics", premium: "premium", account: "account", settings: "settings" }[name || ""] || "home";
  const target = "#/" + (key === "home" ? "" : key);
  document.querySelectorAll("[data-h]").forEach(a => a.classList.toggle("on", a.dataset.h === target || (!!a.closest(".bottomnav") && ["liked", "playlist"].includes(key) && a.dataset.h === "#/library")));
  curPlaylist = key === "playlist" ? arg : ""; markPlaylist();
  main().scrollTop = 0; await view(main(), () => routes[key](key === "search" ? q : arg));
  if (key === "queue" || key === "history") for (const r of document.querySelectorAll(".row[data-tid]")) r.classList.toggle("cur", S.P.cur && r.dataset.tid === S.P.cur.id);
}

// ================= onboarding (shown once; marked done the moment it opens so it can never repeat) =================
async function onboarding() {
  localStorage.setItem("mm_onb", "1"); api("/api/prefs", { method: "PUT", body: { onboarded: true } }).catch(() => {}); S.me.user.prefs.onboarded = true;
  const LANGS = ["Hindi", "Punjabi", "English", "Bengali", "Haryanvi", "Tamil", "Telugu", "Malayalam", "Marathi", "Kannada", "Gujarati", "Urdu", "Spanish", "Korean"], langs = new Set(), artists = new Set(); let step = 1;
  const m = h("div", { class: "onb" }), close = async () => { await api("/api/prefs", { method: "PUT", body: { languages: [...langs], artists: [...artists] } }).catch(() => {}); Object.assign(S.me.user.prefs, { languages: [...langs], artists: [...artists] }); m.remove(); route(); };
  const toggle = (set, v, el) => { set.has(v) ? set.delete(v) : set.add(v); el.classList.toggle("on"); };
  let list = null;
  async function draw() {
    const w = h("div", { class: "w" }, h("div", { class: "brand" }, h("img", { class: "mark", src: "/static/img/logo.svg", alt: "", width: 26, height: 19 }), h("span", { text: S.me.site || "MonoMusic" })));
    if (step === 1) w.append(h("h1", { text: "What languages do you listen to?" }), h("p", { class: "muted", text: "We'll use this to personalize your home. Pick as many as you like." }), h("div", { class: "chips wrap" }, LANGS.map(l => h("button", { class: "chip" + (langs.has(l) ? " on" : ""), text: l, onclick: e => toggle(langs, l, e.target) }))));
    else {
      w.append(h("h1", { text: "Choose artists you like" }), h("p", { class: "muted", text: "Tap the ones you love. You can change this any time." }), h("div", { class: "bub", id: "bub" }, h("div", { class: "muted", text: "Loading artists…" })));
      list = list || api("/api/onboarding/artists").then(r => r.items).catch(() => []);
      list.then(items => { const b = w.querySelector("#bub"); if (b) b.replaceChildren(...items.map(a => { const btn = h("button", { class: artists.has(a.name) ? "on" : "", onclick: e => toggle(artists, a.name, btn) }, cover(a), h("span", { class: "ck" }, icon("check")), h("span", { text: a.name })); return btn; })); });
    }
    m.replaceChildren(w, h("div", { class: "foot" }, step === 1 ? h("button", { class: "pill dark", text: "Skip", onclick: close }) : h("button", { class: "pill dark", text: "Back", onclick: () => { step = 1; draw(); } }),
      h("button", { class: "pill wide", text: step === 1 ? "Next" : "Done", onclick: () => step === 1 ? (step = 2, draw()) : close() })));
  }
  document.body.append(m); draw();
}

(async function boot() {
  try { S.me = await api("/api/me"); } catch { window.__monoLoader && window.__monoLoader.hide(); return; }
  S.P = new Player(S.me); S.P.setEq(S.me.user.prefs.eq || [0, 0, 0, 0, 0]); window.addEventListener("hashchange", route);
  try { const l = await api("/api/likes"); S.likes = new Set(l.items.map(t => t.id)); } catch {}
  shell(); await route(); window.__monoLoader && window.__monoLoader.hide();
  if (new URLSearchParams(location.search).get("spotify") === "linked") { S.me.spotify.linked = true; toast("Spotify connected"); history.replaceState(null, "", "/"); }
  if (!S.me.user.prefs.onboarded && !localStorage.getItem("mm_onb")) onboarding();
})();
