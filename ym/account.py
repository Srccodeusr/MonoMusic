"""Account section: profile, plan, devices (sessions), connected logins, email verification, account deletion."""
import re, time
from functools import wraps
from flask import g, jsonify, request, abort

from . import security as sec, mailer, config

def register(app, ctx):
    db, keys, H = ctx.db, ctx.keys, ctx.helpers
    now = lambda: int(time.time())

    def need(fn):
        @wraps(fn)
        def w(*a, **k):
            if not g.user: abort(401)
            return fn(*a, **k)
        return w
    def body():
        j = request.get_json(silent=True); return j if isinstance(j, dict) else {}

    @app.get("/api/account")
    @need
    def account():
        u = g.user; sess = db.all("SELECT id_hash,created,last_seen,device FROM sessions WHERE user_id=? AND expires>? ORDER BY last_seen DESC", (u["id"], now()))
        return jsonify(name=u["name"], email=H.user_email(u), verified=bool(u["email_verified"]), created=u["created"], has_password=bool(u["pw_hash"]),
                       premium=u["premium_until"] > now(), premium_until=u["premium_until"],
                       providers=[r["provider"] for r in db.all("SELECT provider FROM identities WHERE user_id=?", (u["id"],))],
                       spotify=bool(db.one("SELECT 1 FROM spotify_links WHERE user_id=?", (u["id"],))),
                       sessions=[{"sid": r["id_hash"][:16], "device": r["device"] or "Unknown device", "created": r["created"], "last_seen": r["last_seen"],
                                  "current": r["id_hash"] == g.session["id_hash"]} for r in sess])

    @app.put("/api/account")
    @need
    def rename():
        name = re.sub(r"[\x00-\x1f]", "", str(body().get("name", ""))).strip()[:40]
        if len(name) < 2: return jsonify(error="Name must be at least 2 characters."), 400
        db.x("UPDATE users SET name=? WHERE id=?", (name, g.user["id"])); return jsonify(ok=True, name=name)

    @app.post("/api/account/sessions/revoke")
    @need
    def revoke():
        sid = str(body().get("sid", ""))
        if not re.fullmatch(r"[0-9a-f]{16}", sid): return jsonify(error="Bad request"), 400
        db.x("DELETE FROM sessions WHERE user_id=? AND substr(id_hash,1,16)=? AND id_hash<>?", (g.user["id"], sid, g.session["id_hash"])); return jsonify(ok=True)

    @app.post("/api/account/sessions/revoke-others")
    @need
    def revoke_others():
        db.x("DELETE FROM sessions WHERE user_id=? AND id_hash<>?", (g.user["id"], g.session["id_hash"])); return jsonify(ok=True)

    @app.post("/api/account/verify/resend")
    @need
    def resend():
        H.limit("resend", 3, 3600, g.user["id"])
        if g.user["email_verified"]: return jsonify(ok=True)
        tok = sec.new_token(); db.x("INSERT INTO tokens VALUES(?,?,?,?,0)", (sec.hash_token(tok), g.user["id"], "verify", now() + 86400))
        mailer.send(ctx, H.user_email(g.user), "Verify your email", f"Confirm your email address:\n{config.BASE_URL}/verify#{tok}\n")
        return jsonify(ok=True)

    @app.post("/api/account/delete")
    @need
    def delete():
        H.limit("del", 5, 900, g.user["id"]); j = body(); u = g.user
        if u["pw_hash"]:
            if not sec.verify_password(str(j.get("password", "")), u["pw_hash"], keys): return jsonify(error="Wrong password."), 403
        elif j.get("confirm") != "DELETE": return jsonify(error='Type DELETE to confirm.'), 403
        db.audit(u["id"], "account.delete", g.ip)
        db.x("UPDATE payments SET user_id=NULL WHERE user_id=?", (u["id"],))      # keep financial records, drop the person
        db.x("DELETE FROM users WHERE id=?", (u["id"],))
        return H.end_session(jsonify(ok=True))
