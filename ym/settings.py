"""Admin-editable settings. Every value is AES-256-GCM encrypted at rest (AAD = key name).
Secrets are write-only: the admin UI can replace them but never read them back."""
import time

# key: (group, label, is_secret)
SCHEMA = {
    "site.name": ("Site", "Site name", False),
    "ads.every_n_songs": ("Ads", "Play an ad every N songs (free users)", False),
    "catalog.provider": ("Music catalog", "Song source: deezer (free, no key, default) or spotify", False),
    "spotify.client_id": ("Spotify", "Client ID", False),
    "spotify.client_secret": ("Spotify", "Client secret", True),
    "youtube.api_key": ("Music videos", "YouTube Data API key", True),
    "oauth.google.client_id": ("Google login", "Client ID", False),
    "oauth.google.client_secret": ("Google login", "Client secret", True),
    "oauth.google.enabled": ("Google login", "Enabled (1/0)", False),
    "oauth.github.client_id": ("GitHub login", "Client ID", False),
    "oauth.github.client_secret": ("GitHub login", "Client secret", True),
    "oauth.github.enabled": ("GitHub login", "Enabled (1/0)", False),
    "oauth.discord.client_id": ("Discord login", "Client ID", False),
    "oauth.discord.client_secret": ("Discord login", "Client secret", True),
    "oauth.discord.enabled": ("Discord login", "Enabled (1/0)", False),
    "stripe.publishable_key": ("Payments (Stripe)", "Publishable key", False),
    "stripe.secret_key": ("Payments (Stripe)", "Secret key", True),
    "stripe.country": ("Payments (Stripe)", "Your business country code (e.g. US, IN, GB)", False),
    "stripe.webhook_secret": ("Payments (Stripe)", "Webhook signing secret", True),
    "smtp.host": ("Email (SMTP)", "Host", False),
    "smtp.port": ("Email (SMTP)", "Port (587 STARTTLS / 465 SSL)", False),
    "smtp.user": ("Email (SMTP)", "Username", False),
    "smtp.password": ("Email (SMTP)", "Password", True),
    "smtp.from": ("Email (SMTP)", "From address", False),
}

class Settings:
    def __init__(self, db, keys):
        self.db, self.keys, self._c = db, keys, {}

    def get(self, k, default=""):
        hit = self._c.get(k)
        if hit and hit[1] > time.time():
            return hit[0]
        row = self.db.one("SELECT value FROM settings WHERE key=?", (k,))
        v = default
        if row:
            try: v = self.keys.decrypt(row["value"], "settings:" + k)
            except Exception: v = default
        self._c[k] = (v, time.time() + 10)          # short TTL: safe with several workers
        return v

    def set(self, k, v):
        if k not in SCHEMA: raise KeyError(k)
        self.db.x("INSERT INTO settings(key,value,secret,updated) VALUES(?,?,?,?) "
                  "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated=excluded.updated",
                  (k, self.keys.encrypt(str(v), "settings:" + k), int(SCHEMA[k][2]), int(time.time())))
        self._c.pop(k, None)

    def admin_view(self):
        out = []
        for k, (g, label, secret) in SCHEMA.items():
            val = self.get(k)
            out.append({"key": k, "group": g, "label": label, "secret": secret, "is_set": bool(val),
                        "value": None if secret else val})
        return out
