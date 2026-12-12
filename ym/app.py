import json, re, time
from types import SimpleNamespace
from flask import Flask, g, request, jsonify, render_template, redirect, make_response, abort

from . import config, security as sec, oauth, mailer
from .cache import make_cache, allow
from .db import DB
from .settings import Settings
from .spotify import Spotify
from .deezer import Deezer
from .catalog import Catalog

SID = "__Host-ym_sid" if config.SECURE else "ym_sid"
PRE = "__Host-ym_pre" if config.SECURE else "ym_pre"
SESSION_ABS, SESSION_IDLE = 90 * 86400, 60 * 86400      # sliding: every visit pushes expiry out another 90 days
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,24}$")
EXEMPT_CSRF = {"billing_webhook"}

def device_label(ua: str) -> str:
    br = next((n for k, n in (("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"), ("Safari/", "Safari")) if k in ua), "Browser")
    os_ = next((n for k, n in (("Android", "Android"), ("iPhone", "iPhone"), ("iPad", "iPad"), ("Windows", "Windows"), ("Mac OS", "Mac"), ("Linux", "Linux")) if k in ua), "device")
    return f"{br} on {os_}"

def create_app():
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.config.update(MAX_CONTENT_LENGTH=256 * 1024, JSON_SORT_KEYS=False)
    keys = sec.Keys(config.master_key()); db = DB(config.DB_PATH); cache = make_cache(config.REDIS_URL)
    settings = Settings(db, keys)
    ctx = SimpleNamespace(keys=keys, db=db, cache=cache, settings=settings, spotify=Spotify(settings, cache),
                          admin=config.admin_path(), dummy=sec.hash_password("dummy-password-for-timing", keys))
    ctx.deezer = Deezer(settings, cache); ctx.catalog = Catalog(settings, ctx.spotify, ctx.deezer)
    app.ctx = ctx
    _seed(db)

    # ---------------- helpers ----------------
    def client_ip():
        if config.TRUST_PROXY:
            xff = request.headers.get("X-Forwarded-For", "")
            if xff: return xff.split(",")[-1].strip()[:45]
        return request.remote_addr or "0.0.0.0"

    def limit(scope, n, per, who=None):
        if not allow(cache, f"{scope}:{who or g.ip}", n, per):
            abort(make_response(jsonify(error="Too many requests. Please slow down."), 429, {"Retry-After": str(per)}))

    def public_user(u):
        return {"id": u["id"], "name": u["name"], "premium": u["premium_until"] > time.time(),
                "premium_until": u["premium_until"], "prefs": json.loads(u["prefs"] or "{}"), "verified": bool(u["email_verified"])}

    def user_email(u): return keys.decrypt(u["email_enc"], f"users:email:{u['id']}")

    def create_user(email, name, pw_hash=None, verified=0):
        uid = sec.new_id(); email = email.strip().lower()
        db.x("INSERT INTO users(id,email_enc,email_idx,email_verified,name,pw_hash,created) VALUES(?,?,?,?,?,?,?)",
             (uid, keys.encrypt(email, f"users:email:{uid}"), keys.blind_index(email), verified, name[:40], pw_hash, int(time.time())))
        return db.one("SELECT * FROM users WHERE id=?", (uid,))

    def issue_session(resp, user_id, admin=False):
        tok, now = sec.new_token(), int(time.time())
        db.x("INSERT INTO sessions(id_hash,user_id,csrf,created,last_seen,expires,ua_hash,admin_until,device) VALUES(?,?,?,?,?,?,?,?,?)",
             (sec.hash_token(tok), user_id, sec.new_token(16), now, now, now + SESSION_ABS, "", now + 1800 if admin else 0, device_label(request.headers.get("User-Agent", ""))))
        resp.set_cookie(SID, tok, max_age=SESSION_ABS, httponly=True, secure=config.SECURE, samesite="Lax", path="/")
        return resp

    def end_session(resp):
        if g.get("session"): db.x("DELETE FROM sessions WHERE id_hash=?", (g.session["id_hash"],))
        resp.delete_cookie(SID, path="/"); return resp

    ctx.helpers = SimpleNamespace(limit=limit, public_user=public_user, user_email=user_email, create_user=create_user,
                                  issue_session=issue_session, end_session=end_session, ip=lambda: g.ip)

    # ---------------- request guard ----------------
    @app.before_request
    def guard():
        g.ip, g.user, g.session, g.pre, g.renew = client_ip(), None, None, None, None
        if "*" not in config.ALLOWED_HOSTS and request.host.split(":")[0].lower() not in config.ALLOWED_HOSTS: abort(400)
        if cache.get(f"block:{g.ip}"): abort(make_response(jsonify(error="Blocked temporarily"), 429, {"Retry-After": "900"}))
        limit("global", 300, 60)
        tok = request.cookies.get(SID)
        if tok:
            now, row = int(time.time()), db.one("SELECT * FROM sessions WHERE id_hash=?", (sec.hash_token(tok),))
            if row and row["expires"] > now and now - row["last_seen"] < SESSION_IDLE:
                u = db.one("SELECT * FROM users WHERE id=?", (row["user_id"],))
                if u and u["status"] == "active":
                    g.user, g.session = u, row
                    if now - row["last_seen"] > 3600:
                        db.x("UPDATE sessions SET last_seen=?, expires=? WHERE id_hash=?", (now, now + SESSION_ABS, row["id_hash"])); g.renew = tok
            elif row:
                db.x("DELETE FROM sessions WHERE id_hash=?", (row["id_hash"],))
        g.pre = request.cookies.get(PRE) or sec.new_token(16)
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.endpoint not in EXEMPT_CSRF:
            origin = request.headers.get("Origin")
            if origin and origin.split("://", 1)[-1].lower() not in (request.host.lower(), config.BASE_URL.split("://", 1)[-1].lower()): abort(403)
            sent = request.headers.get("X-CSRF-Token", "")
            want = g.session["csrf"] if g.session else request.cookies.get(PRE, "")
            if not sent or not want or not sec.hmac.compare_digest(sent, want): abort(make_response(jsonify(error="CSRF check failed"), 403))

    @app.after_request
    def headers(resp):
        csp = ("default-src 'self'; script-src 'self' https://sdk.scdn.co https://www.youtube.com https://js.stripe.com; "
               "frame-src https://www.youtube.com https://js.stripe.com https://hooks.stripe.com https://sdk.scdn.co; "
               "img-src 'self' data: https://i.scdn.co https://*.scdn.co https://*.dzcdn.net https://i.ytimg.com https://*.stripe.com; "
               "media-src 'self' https:; connect-src 'self' https://api.stripe.com https://*.spotify.com wss://*.spotify.com https://*.scdn.co; style-src 'self'; font-src 'self'; "
               "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        resp.headers.update({"Content-Security-Policy": csp, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer", "Cross-Origin-Opener-Policy": "same-origin",
            "Permissions-Policy": "payment=(self), autoplay=(self), geolocation=(), camera=(), microphone=()"})
        if config.SECURE: resp.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        if request.path.startswith("/static/"):
            # code/styles revalidate (ETag) so a redesign never sits stale in the cache; art and fonts rarely change
            resp.headers["Cache-Control"] = "public, max-age=86400" if request.path.rsplit(".", 1)[-1] in ("jpg", "png", "svg", "woff2", "ico") else "no-cache"
        else: resp.headers["Cache-Control"] = "no-store"
        if g.get("renew"): resp.set_cookie(SID, g.renew, max_age=SESSION_ABS, httponly=True, secure=config.SECURE, samesite="Lax", path="/")
        if not request.cookies.get(PRE) and g.get("pre"):
            resp.set_cookie(PRE, g.pre, httponly=True, secure=config.SECURE, samesite="Lax", path="/", max_age=86400 * 30)
        resp.headers.pop("Server", None)
        return resp

    # ---------------- errors ----------------
    def err(code, msg):
        if code == 404:                                  # scanners get throttled, then blocked
            if not allow(cache, f"404:{g.get('ip','?')}", 25, 600): cache.set(f"block:{g.ip}", 1, 900)
        if request.path.startswith("/api/") or request.is_json or request.path.startswith("/" + ctx.admin + "/api"):
            return jsonify(error=msg), code
        return render_template("error.html", code=code, msg=msg, pre=g.get("pre", "")), code
    for c, m in {400: "Bad request", 401: "Please sign in", 403: "Forbidden", 404: "This page could not be found", 405: "Method not allowed",
                 413: "Request too large", 429: "Too many requests"}.items():
        app.register_error_handler(c, lambda e, c=c, m=m: err(c, m))
    app.register_error_handler(500, lambda e: err(500, "Something went wrong on our side"))

    # ---------------- pages ----------------
    def page(tpl, **kw): return render_template(tpl, pre=g.pre, csrf=(g.session["csrf"] if g.session else g.pre),
                                                site=settings.get("site.name") or "MonoMusic", **kw)

    @app.get("/")
    def home():
        if not g.user: return redirect("/login")
        return page("shell.html")

    for mode in ("login", "register", "forgot", "reset", "verify"):
        def view(mode=mode):
            if g.user and mode in ("login", "register"): return redirect("/")
            return page("auth.html", mode=mode, providers=oauth.enabled(settings))
        app.add_url_rule(f"/{mode}", f"page_{mode}", view)

    @app.get("/favicon.ico")
    def favicon(): return "", 204

    @app.get("/robots.txt")
    def robots(): return "User-agent: *\nDisallow: /api/\nDisallow: /auth/\n", 200, {"Content-Type": "text/plain"}

    # ---------------- auth API ----------------
    def body():
        j = request.get_json(silent=True)
        return j if isinstance(j, dict) else {}

    def s(v, n): return v.strip()[:n] if isinstance(v, str) else ""

    @app.post("/api/auth/register")
    def register():
        limit("reg", 5, 3600); j = body()
        email, name, pw = s(j.get("email"), 254).lower(), s(j.get("name"), 40), j.get("password") if isinstance(j.get("password"), str) else ""
        if not EMAIL_RE.match(email) or len(name) < 2: return jsonify(error="Enter a valid name and email."), 400
        errs = sec.password_errors(pw, email, name)
        if not errs and config.HIBP and sec.pwned(pw): errs = ["That password appears in known data breaches. Choose another."]
        if errs: return jsonify(error=" ".join(errs), problems=errs), 400
        if db.one("SELECT 1 FROM users WHERE email_idx=?", (keys.blind_index(email),)):
            return jsonify(error="That email is already registered. Try signing in."), 409
        u = create_user(email, name, sec.hash_password(pw, keys))
        _send_token(u, email, "verify", 86400, "Verify your email", "Confirm your email address:\n{url}\n\nIf this wasn't you, ignore this message.")
        db.audit(u["id"], "register", g.ip)
        return issue_session(jsonify(ok=True), u["id"])

    @app.post("/api/auth/login")
    def login():
        limit("login", 10, 300); j = body()
        email, pw = s(j.get("email"), 254).lower(), j.get("password") if isinstance(j.get("password"), str) else ""
        u, now = db.one("SELECT * FROM users WHERE email_idx=?", (keys.blind_index(email),)), int(time.time())
        bad = jsonify(error="Invalid email or password."), 401
        if not u or not u["pw_hash"]:
            sec.verify_password(pw, ctx.dummy, keys); return bad        # equalise timing
        if u["locked_until"] > now: return jsonify(error="Too many attempts. Try again later."), 429
        if not sec.verify_password(pw, u["pw_hash"], keys):
            f = u["failed"] + 1
            db.x("UPDATE users SET failed=?, locked_until=? WHERE id=?", (f, now + min(900 * 2 ** (f - 8), 86400) if f >= 8 else 0, u["id"]))
            db.audit(u["id"], "login.fail", g.ip); return bad
        if u["status"] != "active": return bad
        if sec.needs_rehash(u["pw_hash"]): db.x("UPDATE users SET pw_hash=? WHERE id=?", (sec.hash_password(pw, keys), u["id"]))
        db.x("UPDATE users SET failed=0, locked_until=0 WHERE id=?", (u["id"],)); db.audit(u["id"], "login", g.ip)
        return issue_session(jsonify(ok=True), u["id"])               # new session id on every login (no fixation)

    @app.post("/api/auth/logout")
    def logout(): return end_session(jsonify(ok=True))

    @app.post("/api/auth/forgot")
    def forgot():
        limit("forgot", 5, 3600); email = s(body().get("email"), 254).lower()
        if EMAIL_RE.match(email):
            limit("forgot-acct", 3, 3600, keys.blind_index(email))
            u = db.one("SELECT * FROM users WHERE email_idx=?", (keys.blind_index(email),))
            if u and u["status"] == "active":
                _send_token(u, email, "reset", 1800, "Reset your password",
                            "Use this link within 30 minutes to choose a new password:\n{url}\n\nDidn't ask for this? Ignore it; your password is unchanged.")
        return jsonify(ok=True, message="If that email has an account, a reset link is on its way.")   # identical either way

    @app.post("/api/auth/reset")
    def reset():
        limit("reset", 10, 3600); j = body(); tok, pw = s(j.get("token"), 100), j.get("password") if isinstance(j.get("password"), str) else ""
        row = db.one("SELECT * FROM tokens WHERE hash=? AND purpose='reset'", (sec.hash_token(tok),))
        if not row or row["used"] or row["expires"] < time.time(): return jsonify(error="This reset link is invalid or has expired."), 400
        u = db.one("SELECT * FROM users WHERE id=?", (row["user_id"],))
        errs = sec.password_errors(pw, user_email(u), u["name"])
        if not errs and config.HIBP and sec.pwned(pw): errs = ["That password appears in known data breaches."]
        if errs: return jsonify(error=" ".join(errs), problems=errs), 400
        db.x("UPDATE tokens SET used=1 WHERE hash=?", (row["hash"],))
        db.x("UPDATE users SET pw_hash=?, failed=0, locked_until=0 WHERE id=?", (sec.hash_password(pw, keys), u["id"]))
        db.x("DELETE FROM sessions WHERE user_id=?", (u["id"],))      # log out every device
        db.audit(u["id"], "password.reset", g.ip); return jsonify(ok=True)

    @app.post("/api/auth/verify")
    def verify():
        row = db.one("SELECT * FROM tokens WHERE hash=? AND purpose='verify'", (sec.hash_token(s(body().get("token"), 100)),))
        if not row or row["used"] or row["expires"] < time.time(): return jsonify(error="Invalid or expired link."), 400
        db.x("UPDATE tokens SET used=1 WHERE hash=?", (row["hash"],)); db.x("UPDATE users SET email_verified=1 WHERE id=?", (row["user_id"],))
        return jsonify(ok=True)

    @app.post("/api/auth/password")
    def change_password():
        if not g.user: abort(401)
        limit("chpw", 5, 900, g.user["id"]); j = body()
        cur, new = j.get("current") or "", j.get("password") if isinstance(j.get("password"), str) else ""
        if not g.user["pw_hash"] or not sec.verify_password(cur, g.user["pw_hash"], keys): return jsonify(error="Current password is wrong."), 403
        errs = sec.password_errors(new, user_email(g.user), g.user["name"])
        if errs: return jsonify(error=" ".join(errs)), 400
        db.x("UPDATE users SET pw_hash=? WHERE id=?", (sec.hash_password(new, keys), g.user["id"]))
        db.x("DELETE FROM sessions WHERE user_id=? AND id_hash<>?", (g.user["id"], g.session["id_hash"]))
        return jsonify(ok=True)

    def _send_token(u, email, purpose, ttl, subject, template):
        tok = sec.new_token(); db.x("INSERT INTO tokens VALUES(?,?,?,?,0)", (sec.hash_token(tok), u["id"], purpose, int(time.time()) + ttl))
        mailer.send(ctx, email, subject, template.format(url=f"{config.BASE_URL}/{purpose}#{tok}"))   # token in #fragment: never logged or sent in Referer

    # ---------------- OAuth2 login / Spotify link ----------------
    def cb_url(p): return f"{config.BASE_URL}/auth/{p}/callback"

    @app.get("/auth/<provider>/start")
    def oauth_start(provider):
        limit("oauth", 20, 300)
        if provider == "spotify":
            if not g.user: return redirect("/login")
            if not ctx.spotify.configured(): abort(404)
            return redirect(oauth.start_url(ctx, "spotify", cb_url("spotify"), g.pre, g.user["id"]))
        if provider not in oauth.enabled(settings): abort(404)
        return redirect(oauth.start_url(ctx, provider, cb_url(provider), g.pre))

    @app.get("/auth/<provider>/callback")
    def oauth_cb(provider):
        limit("oauth-cb", 20, 300)
        st = oauth.take_state(ctx, request.args.get("state", ""), request.cookies.get(PRE, "-"))
        code = request.args.get("code")
        if not st or st["p"] != provider or not code: return redirect("/login?e=oauth")
        tok = oauth.exchange(ctx, provider, code, st["v"], cb_url(provider))
        if not tok or "access_token" not in tok: return redirect("/login?e=oauth")
        if provider == "spotify":
            if not g.user or g.user["id"] != st["u"] or not tok.get("refresh_token"): return redirect("/?e=spotify")
            db.x("INSERT INTO spotify_links VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET refresh_enc=excluded.refresh_enc, updated=excluded.updated",
                 (g.user["id"], keys.encrypt(tok["refresh_token"], f"spotify:{g.user['id']}"), int(time.time())))
            return redirect("/?spotify=linked")
        try: p = oauth.profile(provider, tok["access_token"])
        except Exception: return redirect("/login?e=oauth")
        if not p or not p["sub"] or p["sub"] == "None": return redirect("/login?e=oauth")
        ident = db.one("SELECT user_id FROM identities WHERE provider=? AND subject=?", (provider, p["sub"]))
        if ident: uid = ident["user_id"]
        else:
            if not p["email"] or not p["verified"]: return redirect("/login?e=noemail")
            if db.one("SELECT 1 FROM users WHERE email_idx=?", (keys.blind_index(p["email"]),)):
                # Never auto-link by email: a pre-registered (unverified) local account could be an account-takeover trap.
                return redirect("/login?e=exists")
            uid = create_user(p["email"], (p["name"] or p["email"].split("@")[0])[:40], None, 1)["id"]
            db.x("INSERT INTO identities VALUES(?,?,?)", (provider, p["sub"], uid))
        u = db.one("SELECT status FROM users WHERE id=?", (uid,))
        if not u or u["status"] != "active": return redirect("/login?e=oauth")
        db.audit(uid, f"login.{provider}", g.ip); return issue_session(redirect("/"), uid)

    from . import views, account
    views.register(app, ctx); account.register(app, ctx)
    return app


def _seed(db):
    if not db.one("SELECT 1 FROM plans"):
        for pid, name, cents, days in (("monthly", "Premium Monthly", 499, 30), ("yearly", "Premium Yearly", 3999, 365)):
            db.x("INSERT INTO plans(id,name,price_cents,days) VALUES(?,?,?,?)", (pid, name, cents, days))
