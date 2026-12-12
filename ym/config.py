"""Bootstrap config from environment / .env. Everything else (OAuth, SMTP, Stripe,
Spotify keys) lives encrypted in the database and is edited from the admin panel."""
import os, pathlib, secrets, sys

BASE = pathlib.Path(__file__).resolve().parent.parent

def _load_env():
    f = BASE / ".env"
    if f.exists():
        for line in f.read_text().splitlines():
            line = line.split(" #")[0].strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
_load_env()

ENV = os.environ.get("YM_ENV", "production")
DEV = ENV == "dev"
DATA_DIR = pathlib.Path(os.environ.get("DATA_DIR", BASE / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = os.environ.get("DATABASE_PATH", str(DATA_DIR / "ym.db"))
REDIS_URL = os.environ.get("REDIS_URL", "")
BASE_URL = os.environ.get("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")
ALLOWED_HOSTS = [h.strip().lower() for h in os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
TRUST_PROXY = os.environ.get("TRUST_PROXY", "0") == "1"
ADMIN_IPS = [i.strip() for i in os.environ.get("ADMIN_ALLOWED_IPS", "").split(",") if i.strip()]
HIBP = os.environ.get("HIBP_CHECK", "0") == "1"
SECURE = BASE_URL.startswith("https://")

def master_key() -> str:
    k = os.environ.get("APP_MASTER_KEY", "")
    if k:
        return k
    if not DEV:
        sys.exit("APP_MASTER_KEY missing. Run `python manage.py genkey` and put it in .env")
    f = DATA_DIR / "dev.key"          # dev only; data/ is git-ignored
    if not f.exists():
        f.write_text(secrets.token_hex(32)); f.chmod(0o600)
    return f.read_text().strip()

def admin_path() -> str:
    p = os.environ.get("ADMIN_PATH", "").strip("/ ")
    if not p:
        f = DATA_DIR / "admin_path"
        if not f.exists():
            f.write_text("c-" + secrets.token_urlsafe(18)); f.chmod(0o600)
            print(f"[ym] Admin panel path generated: /{f.read_text()}  (stored in {f})", flush=True)
        p = f.read_text().strip()
    return p
