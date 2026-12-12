import secrets
from . import security as sec

def make_admin(ctx, email, name, pw):
    """Create (or promote) an admin with a password and a TOTP secret. Returns the TOTP secret (shown once)."""
    email = email.strip().lower()
    errs = sec.password_errors(pw, email, name)
    if errs: raise ValueError(" ".join(errs))
    row = ctx.db.one("SELECT id FROM users WHERE email_idx=?", (ctx.keys.blind_index(email),))
    uid = row["id"] if row else ctx.helpers.create_user(email, name, None, 1)["id"]
    t = sec.totp_secret()
    ctx.db.x("UPDATE users SET role='admin', pw_hash=?, totp_enc=?, email_verified=1 WHERE id=?",
             (sec.hash_password(pw, ctx.keys), ctx.keys.encrypt(t, f"users:totp:{uid}"), uid))
    return t

def random_password():
    while True:
        pw = secrets.token_urlsafe(16)
        if not sec.password_errors(pw): return pw
