"""JSON API (library, search, recommendations, lyrics, videos, ads), billing and the hidden admin panel."""
import hashlib, hmac, json, random, re, time
from functools import wraps
import requests
from flask import g, request, jsonify, abort, render_template, make_response

from . import config, security as sec, mailer
from .settings import SCHEMA
from .spotify import SpotifyError, ID_RE

def register(app, ctx):
    db, keys, cache, settings, sp, H = ctx.db, ctx.keys, ctx.cache, ctx.settings, ctx.catalog, ctx.helpers
    now = lambda: int(time.time())

    def api(fn):
        @wraps(fn)
        def w(*a, **k):
            if not g.user: abort(401)
            try: return fn(*a, **k)
            except SpotifyError as e: return jsonify(error=str(e), code=e.code, hint=e.hint), e.status
        return w

    def jbody():
        j = request.get_json(silent=True); return j if isinstance(j, dict) else {}
    def clean(v, n): return re.sub(r"[\x00-\x1f]", "", v).strip()[:n] if isinstance(v, str) else ""

    # ---------------- profile / preferences ----------------
    @app.get("/api/me")
    @api
    def me():
        u = H.public_user(g.user)
        linked = bool(db.one("SELECT 1 FROM spotify_links WHERE user_id=?", (g.user["id"],)))
        return jsonify(user=u, csrf=g.session["csrf"], site=settings.get("site.name") or "MonoMusic", ads_every=int(settings.get("ads.every_n_songs") or 3),
                       spotify={"configured": ctx.spotify.configured(), "linked": linked}, catalog=sp.name,
                       stripe=bool(settings.get("stripe.publishable_key") and settings.get("stripe.secret_key")),
                       stripe_pk=settings.get("stripe.publishable_key"), stripe_country=(settings.get("stripe.country") or "US")[:2].upper(), youtube=bool(settings.get("youtube.api_key")))

    @app.put("/api/prefs")
    @api
    def put_prefs():
        j, cur = jbody(), json.loads(g.user["prefs"] or "{}")
        lst = lambda v, n, m: [clean(x, m) for x in v[:n] if isinstance(x, str)] if isinstance(v, list) else None
        num = lambda v, lo, hi: max(lo, min(hi, float(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        upd = {"languages": lst(j.get("languages"), 12, 24), "artists": lst(j.get("artists"), 30, 60),
               "onboarded": j["onboarded"] if isinstance(j.get("onboarded"), bool) else None,
               "autoplay": j["autoplay"] if isinstance(j.get("autoplay"), bool) else None,
               "shuffle": j["shuffle"] if isinstance(j.get("shuffle"), bool) else None,
               "normalize": j["normalize"] if isinstance(j.get("normalize"), bool) else None,
               "repeat": j["repeat"] if j.get("repeat") in ("off", "all", "one") else None,
               "quality": j["quality"] if j.get("quality") in ("low", "normal", "high") else None,
               "volume": num(j.get("volume"), 0, 100), "preset": clean(j.get("preset"), 20) or None,
               "eq": [num(x, -12, 12) or 0 for x in j["eq"][:5]] if isinstance(j.get("eq"), list) and len(j["eq"]) == 5 else None}
        cur.update({k: v for k, v in upd.items() if v is not None})
        db.x("UPDATE users SET prefs=? WHERE id=?", (json.dumps(cur), g.user["id"])); return jsonify(prefs=cur)

    # ---------------- discovery ----------------
    @app.get("/api/home")
    @api
    def home_data():
        P = json.loads(g.user["prefs"] or "{}"); artists = (P.get("artists") or ["The Weeknd", "Taylor Swift", "Arijit Singh"])[:6]
        langs = (P.get("languages") or ["English"])[:3]
        seen, uniq = set(), lambda ts: [t for t in ts if not (t["id"] in seen or seen.add(t["id"]))]
        failures = []
        def found(q, n):                      # one failing Spotify call must not blank the whole home page
            try: return sp.search_tracks(q, n)
            except SpotifyError as e: failures.append(e); return []
        videos = uniq([t for a in artists[:3] for t in found(f'artist:"{a}"', 6)])[:12]
        mixes = uniq([t for a in artists[3:6] or artists[:2] for t in found(f"{a} hits", 6)])[:12]
        trending = uniq([t for l in langs for t in found(f"{l} hits {time.gmtime().tm_year}", 8)])[:16]
        hist = [json.loads(r["track"]) for r in db.all("SELECT track FROM history WHERE user_id=? ORDER BY played DESC LIMIT 12", (g.user["id"],))]
        recent, seen_r = [], set()
        for r in db.all("SELECT track FROM history WHERE user_id=? ORDER BY played DESC LIMIT 40", (g.user["id"],)):
            tr = json.loads(r["track"])
            if tr["id"] not in seen_r: seen_r.add(tr["id"]); recent.append(tr)
        notice = None
        if failures:
            if not (videos or mixes or trending or hist): raise failures[0]          # nothing at all to show: let the page explain why
            f = failures[0]; notice = {"message": str(f), "code": f.code, "hint": f.hint}   # otherwise show what we have, plus a note
        return jsonify(recent=recent[:8], ad=pick_ad(), notice=notice, sections=[{"id": "videos", "title": "Music videos for you", "kind": "videos", "items": videos},
                                 {"id": "mixes", "title": "Song mixes", "kind": "list", "items": mixes},
                                 {"id": "trending", "title": "Trending hits", "kind": "cards", "items": trending},
                                 {"id": "heavy", "title": "Heavy rotation", "kind": "cards", "items": hist}])

    @app.get("/api/search")
    @api
    def search():
        H.limit("search", 60, 60, g.user["id"]); q = clean(request.args.get("q", ""), 80)
        if len(q) < 2: return jsonify(tracks=[], artists=[], albums=[], playlists=[], library=[])
        res = sp.search_all(q)
        like = "%" + q.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        lib = [json.loads(r["track"]) for r in db.all("SELECT track FROM likes WHERE user_id=? AND lower(track) LIKE ? ESCAPE '\\' LIMIT 5", (g.user["id"], like))]
        if res["tracks"] or res["artists"]:
            db.x("INSERT INTO queries(term,n,last) VALUES(?,1,?) ON CONFLICT(term) DO UPDATE SET n=MIN(n+1,100000), last=excluded.last", (q.lower(), now()))
        res["library"] = lib; return jsonify(res)

    @app.get("/api/suggest")
    @api
    def suggest():
        H.limit("suggest", 120, 60, g.user["id"]); q = clean(request.args.get("q", ""), 60).lower()
        if len(q) < 2: return jsonify(items=[])
        esc = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        out = [{"text": r["term"], "type": "popular"} for r in db.all("SELECT term FROM queries WHERE term LIKE ? ESCAPE '\\' ORDER BY n DESC LIMIT 4", (esc + "%",))]
        try:
            res = sp.search_all(q, 4)
            out += [{"text": a["name"], "type": "artist", "img": a["img"]} for a in res["artists"][:3]]
            out += [{"text": t["title"] + " – " + t["artist"], "type": "track", "id": t["id"], "img": t["img"]} for t in res["tracks"][:3]]
        except SpotifyError: pass
        seen, items = set(), []
        for o in out:
            if o["text"].lower() not in seen: seen.add(o["text"].lower()); items.append(o)
        return jsonify(items=items[:8])

    @app.get("/api/recs")
    @api
    def recs():
        """Own recommender (Spotify's /recommendations is closed to new apps): weight artists by what the user liked/played."""
        seed = request.args.get("seed", ""); weights = {}
        for r in db.all("SELECT track FROM likes WHERE user_id=? ORDER BY added DESC LIMIT 30", (g.user["id"],)):
            for a in json.loads(r["track"])["artists"]: weights[a["name"]] = weights.get(a["name"], 0) + 2
        for r in db.all("SELECT track FROM history WHERE user_id=? ORDER BY played DESC LIMIT 30", (g.user["id"],)):
            for a in json.loads(r["track"])["artists"]: weights[a["name"]] = weights.get(a["name"], 0) + 1
        if sp.valid_id(seed):
            for a in sp.track(seed)["artists"]: weights[a["name"]] = weights.get(a["name"], 0) + 5
        if not weights: weights = {a: 1 for a in (json.loads(g.user["prefs"] or "{}").get("artists") or ["The Weeknd"])}
        top = sorted(weights, key=weights.get, reverse=True)[:4]; pool, seen = [], {seed}
        for a in top:
            for t in sp.search_tracks(f'artist:"{a}"', 10):
                if t["id"] not in seen: seen.add(t["id"]); pool.append((weights[a] + random.random(), t))
        pool.sort(key=lambda x: -x[0]); return jsonify(items=[t for _, t in pool[:12]])

    @app.get("/api/album/<aid>")
    @api
    def album(aid): return jsonify(sp.album(aid))

    @app.get("/api/artist/<aid>")
    @api
    def artist(aid):
        a = sp.artist(aid)
        return jsonify(artist=a, tracks=sp.search_tracks(f'artist:"{a["name"]}"', 10), albums=sp.artist_albums(aid))

    DEFAULT_ARTISTS = ["Arijit Singh", "Diljit Dosanjh", "Shreya Ghoshal", "Sidhu Moose Wala", "Karan Aujla", "AP Dhillon", "Atif Aslam", "Taylor Swift",
                       "The Weeknd", "Anuv Jain", "Kishore Kumar", "B Praak", "Drake", "Billie Eilish", "Bad Bunny", "Dua Lipa"]

    @app.get("/api/onboarding/artists")
    @api
    def onboarding_artists():
        from concurrent.futures import ThreadPoolExecutor
        def one(n):
            try:
                r = sp.search_all(n, 1)["artists"]; return {"id": r[0]["id"], "name": r[0]["name"], "img": r[0]["img"]} if r else {"id": "", "name": n, "img": ""}
            except SpotifyError: return {"id": "", "name": n, "img": ""}
        with ThreadPoolExecutor(6) as ex: return jsonify(items=list(ex.map(one, DEFAULT_ARTISTS)))

    @app.get("/api/artist/<aid>/albums")
    @api
    def artist_albums(aid): return jsonify(items=sp.artist_albums(aid))

    # ---------------- lyrics + videos (server-side so keys stay secret) ----------------
    @app.get("/api/lyrics/<tid>")
    @api
    def lyrics(tid):
        t = sp.track(tid); ck = f"lyr:{tid}"; hit = cache.get(ck)
        if hit is None:
            try:
                r = requests.get("https://lrclib.net/api/get", params={"artist_name": t["artists"][0]["name"], "track_name": t["title"],
                                 "album_name": t["album"], "duration": round(t["ms"] / 1000)}, headers={"User-Agent": "YourMusic/1.0"}, timeout=6)
                j = r.json() if r.status_code == 200 else {}
            except Exception: j = {}
            hit = {"synced": j.get("syncedLyrics") or "", "plain": j.get("plainLyrics") or ""}
            cache.set(ck, hit, 7 * 86400 if (hit["synced"] or hit["plain"]) else 3600)
        return jsonify(hit)

    @app.get("/api/video/<tid>")
    @api
    def video(tid):
        key = settings.get("youtube.api_key")
        if not key: return jsonify(video=None, reason="not_configured")
        ck = f"vid:{tid}"; hit = cache.get(ck)
        if hit is None:
            t = sp.track(tid); hit = {"video": None}
            try:
                r = requests.get("https://www.googleapis.com/youtube/v3/search", params={"part": "snippet", "type": "video", "maxResults": 1,
                    "videoEmbeddable": "true", "videoCategoryId": "10", "q": f"{t['artist']} {t['title']} official video", "key": key}, timeout=6)
                it = (r.json().get("items") or [None])[0] if r.status_code == 200 else None
                if it: hit = {"video": it["id"]["videoId"], "title": it["snippet"]["title"]}
            except Exception: pass
            cache.set(ck, hit, 7 * 86400 if hit["video"] else 600)
        return jsonify(hit)

    # ---------------- library: likes / playlists / history (always scoped to the session user) ----------------
    @app.get("/api/likes")
    @api
    def likes(): return jsonify(items=[json.loads(r["track"]) for r in db.all("SELECT track FROM likes WHERE user_id=? ORDER BY added DESC LIMIT 500", (g.user["id"],))])

    @app.put("/api/likes/<tid>")
    @api
    def like(tid):
        H.limit("like", 120, 60, g.user["id"]); t = sp.track(tid)
        db.x("INSERT OR IGNORE INTO likes VALUES(?,?,?,?)", (g.user["id"], tid, json.dumps(t), now())); return jsonify(ok=True)

    @app.delete("/api/likes/<tid>")
    @api
    def unlike(tid): db.x("DELETE FROM likes WHERE user_id=? AND track_id=?", (g.user["id"], tid)); return jsonify(ok=True)

    def playlist_rows():
        rows = db.all("SELECT p.id,p.name,(SELECT COUNT(*) FROM playlist_items i WHERE i.playlist_id=p.id) n FROM playlists p WHERE p.user_id=? ORDER BY created DESC LIMIT 100", (g.user["id"],))
        out = []
        for r in rows:
            covers = [json.loads(x["track"]).get("img", "") for x in db.all("SELECT track FROM playlist_items WHERE playlist_id=? ORDER BY pos LIMIT 4", (r["id"],))]
            out.append({**dict(r), "covers": [c for c in covers if c]})
        return out

    @app.get("/api/playlists")
    @api
    def playlists(): return jsonify(items=playlist_rows())

    @app.get("/api/library")
    @api
    def library():
        n = db.one("SELECT COUNT(*) c FROM likes WHERE user_id=?", (g.user["id"],))["c"]
        return jsonify(liked={"n": n}, playlists=playlist_rows())

    @app.post("/api/playlists")
    @api
    def new_playlist():
        name = clean(jbody().get("name"), 60)
        if not name: return jsonify(error="Name required"), 400
        if db.one("SELECT COUNT(*) c FROM playlists WHERE user_id=?", (g.user["id"],))["c"] >= 200: return jsonify(error="Playlist limit reached"), 400
        pid = sec.new_id(); db.x("INSERT INTO playlists VALUES(?,?,?,?)", (pid, g.user["id"], name, now())); return jsonify(id=pid, name=name)

    def own_pl(pid):                       # ownership check on EVERY playlist access -> no IDOR via URL tampering
        p = db.one("SELECT * FROM playlists WHERE id=? AND user_id=?", (pid, g.user["id"]))
        if not p: abort(404)
        return p

    @app.get("/api/playlists/<pid>")
    @api
    def playlist(pid):
        p = own_pl(pid)
        return jsonify(id=p["id"], name=p["name"], items=[json.loads(r["track"]) for r in db.all("SELECT track FROM playlist_items WHERE playlist_id=? ORDER BY pos", (pid,))])

    @app.delete("/api/playlists/<pid>")
    @api
    def del_playlist(pid): own_pl(pid); db.x("DELETE FROM playlists WHERE id=?", (pid,)); return jsonify(ok=True)

    @app.post("/api/playlists/<pid>/items")
    @api
    def pl_add(pid):
        own_pl(pid); tid = clean(jbody().get("track_id"), 30); t = sp.track(tid)
        pos = db.one("SELECT COALESCE(MAX(pos),0)+1 p FROM playlist_items WHERE playlist_id=?", (pid,))["p"]
        db.x("INSERT OR IGNORE INTO playlist_items VALUES(?,?,?,?)", (pid, tid, json.dumps(t), pos)); return jsonify(ok=True)

    @app.delete("/api/playlists/<pid>/items/<tid>")
    @api
    def pl_del(pid, tid): own_pl(pid); db.x("DELETE FROM playlist_items WHERE playlist_id=? AND track_id=?", (pid, tid)); return jsonify(ok=True)

    @app.get("/api/history")
    @api
    def history(): return jsonify(items=[json.loads(r["track"]) for r in db.all("SELECT track FROM history WHERE user_id=? ORDER BY played DESC LIMIT 100", (g.user["id"],))])

    @app.post("/api/history")
    @api
    def add_history():
        H.limit("hist", 120, 60, g.user["id"]); t = sp.track(clean(jbody().get("track_id"), 30))
        db.x("INSERT INTO history(user_id,track_id,track,played) VALUES(?,?,?,?)", (g.user["id"], t["id"], json.dumps(t), now()))
        db.x("DELETE FROM history WHERE user_id=? AND id NOT IN (SELECT id FROM history WHERE user_id=? ORDER BY id DESC LIMIT 300)", (g.user["id"], g.user["id"]))
        return jsonify(ok=True)

    # ---------------- ads (free tier only) ----------------
    def pick_ad():
        if g.user["premium_until"] > now(): return None
        ads = db.all("SELECT id,title,audio_url,image_url,click_url,weight FROM ads WHERE active=1")
        if not ads: return None
        a = random.choices(ads, weights=[max(1, x["weight"]) for x in ads])[0]; return {k: a[k] for k in ("id", "title", "audio_url", "image_url", "click_url")}

    @app.get("/api/ads/next")
    @api
    def next_ad(): return jsonify(ad=pick_ad())

    # ---------------- Spotify Web Playback SDK token (user's own linked account) ----------------
    @app.get("/api/spotify/token")
    @api
    def sp_token():
        H.limit("sptok", 30, 60, g.user["id"]); from . import oauth
        ck = f"spt:{g.user['id']}"; tok = cache.get(ck)
        if tok: return jsonify(token=tok)
        row = db.one("SELECT refresh_enc FROM spotify_links WHERE user_id=?", (g.user["id"],))
        if not row: return jsonify(error="Spotify not linked"), 404
        j = oauth.refresh_spotify(ctx, keys.decrypt(row["refresh_enc"], f"spotify:{g.user['id']}"))
        if not j: db.x("DELETE FROM spotify_links WHERE user_id=?", (g.user["id"],)); return jsonify(error="Spotify link expired"), 404
        cache.set(ck, j["access_token"], max(60, j["expires_in"] - 120)); return jsonify(token=j["access_token"])

    # ---------------- billing: wallet sheet on the device -> Stripe -> signed webhook ----------------
    @app.get("/api/billing/plans")
    @api
    def plans(): return jsonify(items=[dict(r) for r in db.all("SELECT id,name,price_cents,currency,days FROM plans WHERE active=1 ORDER BY price_cents")])

    @app.post("/api/billing/intent")
    @api
    def intent():
        H.limit("intent", 10, 600, g.user["id"]); sk = settings.get("stripe.secret_key")
        plan = db.one("SELECT * FROM plans WHERE id=? AND active=1", (clean(jbody().get("plan_id"), 20),))
        if not sk or not plan: return jsonify(error="Payments are not available right now."), 503
        pid = sec.new_id()
        r = requests.post("https://api.stripe.com/v1/payment_intents", auth=(sk, ""), timeout=10, headers={"Idempotency-Key": pid}, data={
            "amount": plan["price_cents"], "currency": plan["currency"], "payment_method_types[]": "card",   # amount comes from DB, never the client
            "metadata[payment_id]": pid, "metadata[user_id]": g.user["id"], "metadata[plan_id]": plan["id"], "description": plan["name"]})
        if r.status_code != 200: return jsonify(error="Payment provider error."), 502
        j = r.json()
        db.x("INSERT INTO payments VALUES(?,?,?,?,?,?,?,?,?)", (pid, g.user["id"], plan["id"], keys.blind_index(j["id"]), keys.encrypt(j["id"], f"payments:{pid}"),
             plan["price_cents"], plan["currency"], "pending", now()))
        return jsonify(client_secret=j["client_secret"], amount=plan["price_cents"], currency=plan["currency"], label=plan["name"])

    def stripe_sig_ok(payload: bytes, header: str, secret: str) -> bool:
        try:
            parts = dict(p.split("=", 1) for p in header.split(","))
            if abs(now() - int(parts["t"])) > 300: return False
            good = hmac.new(secret.encode(), parts["t"].encode() + b"." + payload, hashlib.sha256).hexdigest()
            return any(hmac.compare_digest(good, v) for k, v in [p.split("=", 1) for p in header.split(",")] if k == "v1")
        except Exception: return False

    @app.post("/api/billing/webhook")
    def billing_webhook():
        secret = settings.get("stripe.webhook_secret")
        if not secret or not stripe_sig_ok(request.get_data(), request.headers.get("Stripe-Signature", ""), secret): abort(400)
        try: ev = json.loads(request.get_data())          # parse the exact bytes that were signed
        except ValueError: abort(400)
        if isinstance(ev, dict) and ev.get("type") == "payment_intent.succeeded":
            o = ev["data"]["object"]; pay = db.one("SELECT * FROM payments WHERE ref_idx=?", (keys.blind_index(o["id"]),))
            if pay and pay["status"] == "pending" and o.get("amount_received") == pay["amount"] and o.get("currency") == pay["currency"]:
                plan = db.one("SELECT days FROM plans WHERE id=?", (pay["plan_id"],)); u = db.one("SELECT premium_until FROM users WHERE id=?", (pay["user_id"],))
                db.x("UPDATE payments SET status='paid' WHERE id=?", (pay["id"],))
                db.x("UPDATE users SET premium_until=? WHERE id=?", (max(now(), u["premium_until"]) + plan["days"] * 86400, pay["user_id"]))
                db.audit(pay["user_id"], "premium.paid", "", pay["plan_id"])
        return jsonify(received=True)

    # ======================= admin panel (secret path, password + TOTP, 30-min step-up session) =======================
    A = "/" + ctx.admin

    def admin_gate():
        if config.ADMIN_IPS and g.ip not in config.ADMIN_IPS: abort(404)
    def admin_ok(): return bool(g.user and g.user["role"] == "admin" and g.session["admin_until"] > now())
    def admin_only(fn):
        @wraps(fn)
        def w(*a, **k):
            admin_gate()
            if not admin_ok(): abort(404)             # indistinguishable from any other missing page
            return fn(*a, **k)
        return w

    @app.get(A)
    def admin_page():
        admin_gate()
        return render_template("admin.html", base=A, authed=admin_ok(), pre=g.pre, csrf=(g.session["csrf"] if g.session else g.pre), site="Admin")

    @app.post(A + "/login")
    def admin_login():
        admin_gate(); H.limit("admin-login", 5, 600); j = jbody()
        email, pw, code = clean(j.get("email"), 254).lower(), j.get("password") or "", j.get("totp") or ""
        u = db.one("SELECT * FROM users WHERE email_idx=?", (keys.blind_index(email),))
        ok = bool(u and u["role"] == "admin" and u["pw_hash"] and u["totp_enc"] and u["status"] == "active")
        pwok = sec.verify_password(pw, u["pw_hash"] if ok else ctx.dummy, keys)
        totp = ok and sec.totp_ok(keys.decrypt(u["totp_enc"], f"users:totp:{u['id']}"), code)
        if not (ok and pwok and totp): db.audit(u["id"] if u else "?", "admin.login.fail", g.ip); return jsonify(error="Invalid credentials."), 401
        db.audit(u["id"], "admin.login", g.ip)
        if g.session: db.x("DELETE FROM sessions WHERE id_hash=?", (g.session["id_hash"],))
        return H.issue_session(jsonify(ok=True), u["id"], admin=True)

    @app.get(A + "/api/settings")
    @admin_only
    def a_settings(): return jsonify(items=settings.admin_view())

    @app.put(A + "/api/settings")
    @admin_only
    def a_settings_put():
        for k, v in jbody().items():
            if k in SCHEMA and isinstance(v, str) and len(v) < 2000:
                if SCHEMA[k][2] and v == "": continue          # blank secret = keep existing
                settings.set(k, v.strip()); db.audit(g.user["id"], "settings.set", g.ip, k)   # value itself is never logged
        return jsonify(ok=True)

    @app.get(A + "/api/users")
    @admin_only
    def a_users():
        q = clean(request.args.get("q", ""), 254).lower()
        rows = db.all("SELECT * FROM users WHERE email_idx=? OR lower(name) LIKE ? ORDER BY created DESC LIMIT 100", (keys.blind_index(q), f"%{q}%")) if q else \
               db.all("SELECT * FROM users ORDER BY created DESC LIMIT 100")
        return jsonify(items=[{"id": r["id"], "email": H.user_email(r), "name": r["name"], "role": r["role"], "status": r["status"],
                               "premium_until": r["premium_until"], "created": r["created"]} for r in rows])

    @app.post(A + "/api/users/<uid>")
    @admin_only
    def a_user_act(uid):
        j = jbody(); act = j.get("action"); u = db.one("SELECT * FROM users WHERE id=?", (uid,))
        if not u or u["role"] == "admin": abort(404)
        if act == "grant": db.x("UPDATE users SET premium_until=? WHERE id=?", (max(now(), u["premium_until"]) + min(int(j.get("days", 30)), 3650) * 86400, uid))
        elif act == "revoke": db.x("UPDATE users SET premium_until=0 WHERE id=?", (uid,))
        elif act in ("ban", "unban"):
            db.x("UPDATE users SET status=? WHERE id=?", ("banned" if act == "ban" else "active", uid))
            if act == "ban": db.x("DELETE FROM sessions WHERE user_id=?", (uid,))
        else: return jsonify(error="Unknown action"), 400
        db.audit(g.user["id"], f"admin.user.{act}", g.ip, uid); return jsonify(ok=True)

    def https_url(v): return v if isinstance(v, str) and re.match(r"^https://[^\s]{4,480}$", v) else ""

    @app.get(A + "/api/ads")
    @admin_only
    def a_ads(): return jsonify(items=[dict(r) for r in db.all("SELECT * FROM ads")])

    @app.post(A + "/api/ads")
    @admin_only
    def a_ads_add():
        j = jbody(); title = clean(j.get("title"), 80)
        if not title: return jsonify(error="Title required"), 400
        db.x("INSERT INTO ads VALUES(?,?,?,?,?,?,1)", (sec.new_id(), title, https_url(j.get("audio_url")), https_url(j.get("image_url")),
             https_url(j.get("click_url")), max(1, min(int(j.get("weight") or 1), 100)))); return jsonify(ok=True)

    @app.delete(A + "/api/ads/<aid>")
    @admin_only
    def a_ads_del(aid): db.x("DELETE FROM ads WHERE id=?", (aid,)); return jsonify(ok=True)

    @app.get(A + "/api/plans")
    @admin_only
    def a_plans(): return jsonify(items=[dict(r) for r in db.all("SELECT * FROM plans")])

    @app.post(A + "/api/plans")
    @admin_only
    def a_plans_set():
        j = jbody(); pid = re.sub(r"[^a-z0-9-]", "", clean(j.get("id"), 20).lower())
        if not pid or not clean(j.get("name"), 60): return jsonify(error="id and name required"), 400
        db.x("INSERT INTO plans VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name, price_cents=excluded.price_cents, currency=excluded.currency, days=excluded.days, active=excluded.active",
             (pid, clean(j.get("name"), 60), max(50, int(j.get("price_cents") or 0)), clean(j.get("currency") or "usd", 3).lower(), max(1, int(j.get("days") or 30)), 1 if j.get("active", True) else 0))
        return jsonify(ok=True)

    @app.get(A + "/api/stats")
    @admin_only
    def a_stats():
        c = lambda sql, a=(): db.one(sql, a)[0]
        day = now() - 86400
        return jsonify(users=c("SELECT COUNT(*) FROM users"), new_24h=c("SELECT COUNT(*) FROM users WHERE created>?", (day,)),
                       premium=c("SELECT COUNT(*) FROM users WHERE premium_until>?", (now(),)), sessions=c("SELECT COUNT(*) FROM sessions WHERE expires>?", (now(),)),
                       plays_24h=c("SELECT COUNT(*) FROM history WHERE played>?", (day,)), likes=c("SELECT COUNT(*) FROM likes"), playlists=c("SELECT COUNT(*) FROM playlists"),
                       revenue=c("SELECT COALESCE(SUM(amount),0) FROM payments WHERE status='paid'"), ads=c("SELECT COUNT(*) FROM ads WHERE active=1"),
                       providers={"spotify": ctx.spotify.configured(), "catalog": sp.name, "youtube": bool(settings.get("youtube.api_key")), "stripe": bool(settings.get("stripe.secret_key")),
                                  "smtp": bool(settings.get("smtp.host")), "google": settings.get("oauth.google.enabled") == "1"},
                       recent=[{"name": r["name"], "created": r["created"]} for r in db.all("SELECT name,created FROM users ORDER BY created DESC LIMIT 6")])

    @app.get(A + "/api/payments")
    @admin_only
    def a_payments():
        rows = db.all("SELECT p.id,p.plan_id,p.amount,p.currency,p.status,p.created,u.name FROM payments p LEFT JOIN users u ON u.id=p.user_id ORDER BY p.created DESC LIMIT 100")
        return jsonify(items=[dict(r) for r in rows])

    @app.get(A + "/api/audit")
    @admin_only
    def a_audit(): return jsonify(items=[dict(r) for r in db.all("SELECT ts,actor,action,ip,detail FROM audit ORDER BY id DESC LIMIT 200")])

    @app.post(A + "/api/spotify-test")
    @admin_only
    def a_spotify_test():
        H.limit("sp-test", 10, 300, g.user["id"])
        ok, message, hint = sp.check()
        return jsonify(ok=ok, message=message, hint=hint)

    @app.post(A + "/api/test-mail")
    @admin_only
    def a_testmail():
        mailer.send(ctx, H.user_email(g.user), "Test email", "Your SMTP settings work."); return jsonify(ok=True, message="Sent (check your inbox and the audit log).")
