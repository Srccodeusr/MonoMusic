#!/usr/bin/env python3
"""Your Music: one-file launcher. Run:  python start.py
Does every setup step automatically (safe to run again; it never overwrites existing keys or admins):
  1. installs missing Python packages        4. creates the database + first admin (with 2FA secret)
  2. creates .env with a fresh 256-bit key   5. prints your secret admin URL
  3. picks host/port (works on Pterodactyl)  6. starts the production server (gunicorn)
Options:  --check  do setup only, don't start the server      --dev  run the single-process dev server
          --interactive  ask for the admin email/password (needs a real terminal; NOT for panel consoles)
Admin: --reset-admin re-applies the admin email/password and prints a new 2FA key.
Optional env vars: PUBLIC_BASE_URL, PORT/SERVER_PORT, ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_NAME, WORKERS, REDIS_URL"""
import importlib.util, os, pathlib, re, secrets, subprocess, sys
from urllib.parse import urlparse

ROOT = pathlib.Path(__file__).resolve().parent
os.chdir(ROOT); sys.path.insert(0, str(ROOT))
say = lambda m: print(f"[start] {m}", flush=True)

if sys.version_info < (3, 10): sys.exit("Python 3.10+ is required (found %s)" % sys.version.split()[0])

# ---------- 1. dependencies ----------
NEED = {"flask": "Flask>=3.0", "cryptography": "cryptography>=42", "requests": "requests>=2.31", "gunicorn": "gunicorn>=22"}
def missing(): return [pkg for mod, pkg in NEED.items() if importlib.util.find_spec(mod) is None]
def pip(args):
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q", *args], capture_output=True, text=True)
    if r.returncode: pip.err = (r.stderr.strip().splitlines() or ["unknown error"])[-1]
    return r.returncode == 0
pip.err = ""
miss = missing()
if miss:
    say("Installing packages: " + ", ".join(miss))
    ok = pip(["-r", "requirements.txt"]) or pip(["--user", "-r", "requirements.txt"]) or pip(["--break-system-packages", "-r", "requirements.txt"])
    if not ok: say(f"pip could not install everything ({pip.err}). Run: pip install -r requirements.txt")
    importlib.invalidate_caches()

# ---------- 2. .env (never overwrites existing values) ----------
env_file, example = ROOT / ".env", ROOT / ".env.example"
text = env_file.read_text() if env_file.exists() else example.read_text()
def getv(k):
    m = re.search(rf"^{k}=([^\s#]*)", text, re.M); return m.group(1).strip() if m else ""
def setv(k, v):
    global text
    if re.search(rf"^{k}=", text, re.M): text = re.sub(rf"^{k}=[^\n]*", lambda _: f"{k}={v}", text, count=1, flags=re.M)
    else: text += f"\n{k}={v}\n"

port = os.environ.get("PORT") or os.environ.get("SERVER_PORT") or "8000"
changed = False
if not (getv("APP_MASTER_KEY") or os.environ.get("APP_MASTER_KEY")):
    setv("APP_MASTER_KEY", secrets.token_hex(32)); changed = True
    say("Generated a new 256-bit APP_MASTER_KEY in .env. BACK THIS UP: without it, encrypted data can't be read.")
base = os.environ.get("PUBLIC_BASE_URL") or getv("PUBLIC_BASE_URL")
sip = os.environ.get("SERVER_IP", "").strip()                      # set by Pterodactyl/Wings for the server's allocation
sip = sip if sip and sip not in ("0.0.0.0", "127.0.0.1") else ""
setup_mode = False
if not base or "example.com" in base or (urlparse(base).hostname in ("localhost", "127.0.0.1") and sip):
    base = f"http://{sip or 'localhost'}:{port}"; setv("PUBLIC_BASE_URL", base); changed = True; setup_mode = True
elif os.environ.get("PUBLIC_BASE_URL") and getv("PUBLIC_BASE_URL") != base: setv("PUBLIC_BASE_URL", base); changed = True
host = urlparse(base).hostname or "localhost"
hosts = getv("ALLOWED_HOSTS")
if setup_mode:
    setv("ALLOWED_HOSTS", "*"); changed = True               # first run on an unknown address: accept any Host until a domain is set
    say(f"SETUP MODE: serving at {base} and accepting any Host header. Once you have a domain, set PUBLIC_BASE_URL=https://yourdomain and ALLOWED_HOSTS=yourdomain in .env.")
elif not hosts or "example.com" in hosts:
    setv("ALLOWED_HOSTS", ",".join(dict.fromkeys([host, "localhost", "127.0.0.1"]))); changed = True
elif hosts.strip() == "*": say("WARNING: ALLOWED_HOSTS=* (setup mode). Set it to your real domain in .env for production.")
if base.startswith("https://") and getv("TRUST_PROXY") in ("", "0") and not env_file.exists(): setv("TRUST_PROXY", "1"); changed = True
if not getv("YM_ENV"): setv("YM_ENV", "production"); changed = True
if changed or not env_file.exists():
    env_file.write_text(text if text.endswith("\n") else text + "\n")
    try: env_file.chmod(0o600)
    except OSError: pass

# optional extras
if os.environ.get("REDIS_URL") or getv("REDIS_URL"):
    if importlib.util.find_spec("redis") is None: say("REDIS_URL set: installing redis client"); pip(["redis>=5"]) or pip(["--user", "redis>=5"])

# ---------- 3/4. database + admin ----------
from ym import config                       # noqa: E402  (reads the .env we just wrote)
from ym.app import create_app                # noqa: E402
from ym.bootstrap import make_admin, random_password   # noqa: E402
app = create_app(); ctx = app.ctx
# Admin account. Defaults are the credentials the owner asked for; override with ADMIN_EMAIL / ADMIN_PASSWORD env vars.
# CHANGE THE PASSWORD ONCE YOU'RE IN: the default is guessable (the panel is still protected by the secret URL + 2FA code).
ADMIN_EMAIL = (os.environ.get("ADMIN_EMAIL") or "admin@monomusic.local").strip().lower()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD") or "MonoMusicSystem"
ADMIN_NAME = os.environ.get("ADMIN_NAME", "Admin")
row = ctx.db.one("SELECT id, role FROM users WHERE email_idx=?", (ctx.keys.blind_index(ADMIN_EMAIL),))
if "--interactive" in sys.argv:
    ADMIN_EMAIL = input("Admin email: ").strip().lower() or ADMIN_EMAIL
    import getpass; ADMIN_PASSWORD = getpass.getpass("Admin password: ") or ADMIN_PASSWORD; row = None
if "--reset-admin" in sys.argv or not row or row["role"] != "admin":
    try: totp = make_admin(ctx, ADMIN_EMAIL, ADMIN_NAME, ADMIN_PASSWORD)
    except ValueError as e: sys.exit(f"[start] Admin password rejected: {e}")
    old = ctx.db.one("SELECT id FROM users WHERE email_idx=? AND role='admin'", (ctx.keys.blind_index("admin@yourmusic.local"),))   # earlier auto-generated admin
    if old and ADMIN_EMAIL != "admin@yourmusic.local": ctx.db.x("DELETE FROM users WHERE id=?", (old["id"],)); say("Removed the old auto-generated admin (admin@yourmusic.local).")
    bar = "=" * 64
    print(f"\n{bar}\n ADMIN ACCOUNT READY (the 2FA key is shown only now, save it)\n   email:    {ADMIN_EMAIL}\n   password: (as configured)"
          f"\n   2FA key:  {totp}   (authenticator app > enter a setup key, time-based)\n{bar}\n", flush=True)
say(f"Admin panel:  {config.BASE_URL}/{ctx.admin}")
say("Site:         " + config.BASE_URL)
say("Next: open the admin panel > Settings and add Spotify, OAuth, Stripe, SMTP keys.")
if "--check" in sys.argv: say("Setup complete (--check): not starting the server."); sys.exit(0)

# ---------- 5. run ----------
bind = f"0.0.0.0:{port}"
if "--dev" in sys.argv or importlib.util.find_spec("gunicorn") is None:
    if "--dev" not in sys.argv: say("gunicorn not available: falling back to the single-process dev server (not for production).")
    from werkzeug.serving import run_simple
    run_simple("0.0.0.0", int(port), app, threaded=True)
else:
    say(f"Starting gunicorn on {bind}")
    os.execv(sys.executable, [sys.executable, "-m", "gunicorn", "-w", os.environ.get("WORKERS", "1"), "--threads", "8", "-b", bind,
                              "--access-logfile", "-", "--forwarded-allow-ips", "*" if config.TRUST_PROXY else "127.0.0.1", "wsgi:app"])
