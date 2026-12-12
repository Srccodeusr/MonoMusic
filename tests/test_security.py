import hashlib, hmac, json, os, re, sys, tempfile, time, unittest
d = tempfile.mkdtemp()
os.environ.update(YM_ENV="dev", DATA_DIR=d, DATABASE_PATH=d + "/t.db", APP_MASTER_KEY="ab" * 32, ADMIN_PATH="c-testadminpath", PUBLIC_BASE_URL="http://localhost:8000")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ym import security as sec
from ym.app import create_app

APP = create_app(); CTX = APP.ctx
TRACK = {"id": "A" * 22, "title": "Song", "artist": "Artist", "artists": [{"id": "x", "name": "Artist"}], "album": "Al", "album_id": None, "img": "", "ms": 1000, "explicit": False, "uri": "", "year": "2020"}
CTX.spotify.track = lambda tid: dict(TRACK, id=tid)            # no network in tests
PW = "Tr0ub4dor&3-horse-staple"

def client():
    c = APP.test_client(); c.get("/login"); return c
def H(c):
    t = c.get_cookie("ym_sid") and CTX.db.one("SELECT csrf FROM sessions WHERE id_hash=?", (sec.hash_token(c.get_cookie("ym_sid").value),))
    return {"X-CSRF-Token": t["csrf"] if t else c.get_cookie("ym_pre").value}
def signup(email, c=None):
    c = c or client(); r = c.post("/api/auth/register", headers=H(c), json={"email": email, "name": "Tester", "password": PW}); assert r.status_code == 200, r.get_json(); return c

class T(unittest.TestCase):
    def setUp(self): CTX.cache._d.clear()

    def test_encryption_and_binding(self):
        k = CTX.keys; blob = k.encrypt("secret", "users:email:1")
        self.assertNotIn(b"secret", blob); self.assertEqual(k.decrypt(blob, "users:email:1"), "secret")
        with self.assertRaises(Exception): k.decrypt(blob, "users:email:2")          # ciphertext can't be moved to another row
        with self.assertRaises(Exception): sec.Keys("short")                           # 64-hex key enforced

    def test_email_not_stored_in_clear(self):
        signup("clear@example.com"); raw = open(d + "/t.db", "rb").read() + (open(d + "/t.db-wal", "rb").read() if os.path.exists(d + "/t.db-wal") else b"")
        self.assertNotIn(b"clear@example.com", raw)

    def test_password_engine(self):
        for bad in ("short1!", "password123", "aaaaaaaaaaaa1", "qwertyuiop12", "alice@example.com"):
            self.assertTrue(sec.password_errors(bad, "alice@example.com", "Alice"), bad)
        self.assertFalse(sec.password_errors(PW, "alice@example.com", "Alice"))
        h = sec.hash_password(PW, CTX.keys); self.assertTrue(sec.verify_password(PW, h, CTX.keys)); self.assertFalse(sec.verify_password(PW + "x", h, CTX.keys))
        self.assertNotEqual(h, sec.hash_password(PW, CTX.keys))                         # unique salts

    def test_csrf_required(self):
        c = client(); self.assertEqual(c.post("/api/auth/login", json={}).status_code, 403)
        c2 = signup("csrf@example.com"); self.assertEqual(c2.post("/api/auth/logout").status_code, 403)
        self.assertEqual(c2.post("/api/auth/logout", headers=dict(H(c2), Origin="https://evil.example")).status_code, 403)

    def test_login_generic_error_and_lockout(self):
        signup("lock@example.com"); c = client()
        a = c.post("/api/auth/login", headers=H(c), json={"email": "lock@example.com", "password": "wrongwrong1!"})
        b = c.post("/api/auth/login", headers=H(c), json={"email": "nobody@example.com", "password": "wrongwrong1!"})
        self.assertEqual((a.status_code, a.get_json()), (b.status_code, b.get_json()))   # no account enumeration
        for _ in range(8): CTX.cache._d.clear(); c.post("/api/auth/login", headers=H(c), json={"email": "lock@example.com", "password": "nopenope12!"})
        CTX.cache._d.clear(); r = c.post("/api/auth/login", headers=H(c), json={"email": "lock@example.com", "password": PW})
        self.assertEqual(r.status_code, 429)                                              # correct password refused while locked

    def test_ip_rate_limit(self):
        c = client(); codes = [c.post("/api/auth/login", headers=H(c), json={"email": "x@y.zz", "password": "x"}).status_code for _ in range(12)]
        self.assertIn(429, codes)

    def test_forgot_and_reset(self):
        c = signup("reset@example.com"); other = client()
        r1 = other.post("/api/auth/forgot", headers=H(other), json={"email": "reset@example.com"}); r2 = other.post("/api/auth/forgot", headers=H(other), json={"email": "ghost@example.com"})
        self.assertEqual(r1.get_json(), r2.get_json())
        tok = sec.new_token(); uid = CTX.db.one("SELECT id FROM users WHERE email_idx=?", (CTX.keys.blind_index("reset@example.com"),))["id"]
        CTX.db.x("INSERT INTO tokens VALUES(?,?,?,?,0)", (sec.hash_token(tok), uid, "reset", int(time.time()) + 600))
        self.assertEqual(other.post("/api/auth/reset", headers=H(other), json={"token": tok, "password": "password123"}).status_code, 400)
        self.assertEqual(other.post("/api/auth/reset", headers=H(other), json={"token": tok, "password": "Brand-new_Passphrase-77"}).status_code, 200)
        self.assertEqual(other.post("/api/auth/reset", headers=H(other), json={"token": tok, "password": "Another-Passphrase-88"}).status_code, 400)   # single use
        self.assertEqual(c.get("/api/me").status_code, 401)                                                                                         # old sessions killed

    def test_no_cross_account_access(self):
        a, b = signup("a@example.com"), signup("b@example.com")
        pid = a.post("/api/playlists", headers=H(a), json={"name": "Mine"}).get_json()["id"]
        self.assertEqual(a.get(f"/api/playlists/{pid}").status_code, 200)
        self.assertEqual(b.get(f"/api/playlists/{pid}").status_code, 404)
        self.assertEqual(b.delete(f"/api/playlists/{pid}", headers=H(b)).status_code, 404)
        self.assertEqual(b.post(f"/api/playlists/{pid}/items", headers=H(b), json={"track_id": "A" * 22}).status_code, 404)
        a.put("/api/likes/" + "A" * 22, headers=H(a)); self.assertEqual(b.get("/api/likes").get_json()["items"], [])
        self.assertEqual(client().get("/api/likes").status_code, 401)

    def test_admin_hidden_and_gated(self):
        u = signup("user@example.com")
        self.assertEqual(u.get("/admin").status_code, 404); self.assertEqual(u.get("/c-testadminpath/api/settings").status_code, 404)
        uid = CTX.db.one("SELECT id FROM users WHERE email_idx=?", (CTX.keys.blind_index("user@example.com"),))["id"]
        sc = sec.totp_secret(); CTX.db.x("UPDATE users SET role='admin', totp_enc=? WHERE id=?", (CTX.keys.encrypt(sc, f"users:totp:{uid}"), uid))
        self.assertEqual(u.get("/c-testadminpath/api/settings").status_code, 404)                 # admin role alone is not enough
        c = client(); bad = c.post("/c-testadminpath/login", headers=H(c), json={"email": "user@example.com", "password": PW, "totp": "000000"})
        self.assertEqual(bad.status_code, 401)
        ok = c.post("/c-testadminpath/login", headers=H(c), json={"email": "user@example.com", "password": PW, "totp": sec.totp_at(sc, time.time())})
        self.assertEqual(ok.status_code, 200)
        r = c.put("/c-testadminpath/api/settings", headers=H(c), json={"stripe.secret_key": "sk_test_123", "site.name": "Tune"}); self.assertEqual(r.status_code, 200)
        items = {i["key"]: i for i in c.get("/c-testadminpath/api/settings").get_json()["items"]}
        self.assertTrue(items["stripe.secret_key"]["is_set"]); self.assertIsNone(items["stripe.secret_key"]["value"])   # secrets write-only
        raw = open(d + "/t.db", "rb").read(); self.assertNotIn(b"sk_test_123", raw)                                      # encrypted at rest

    def test_webhook_signature_and_premium(self):
        CTX.settings.set("stripe.webhook_secret", "whsec_test")
        c = signup("pay@example.com"); uid = CTX.db.one("SELECT id FROM users WHERE email_idx=?", (CTX.keys.blind_index("pay@example.com"),))["id"]
        CTX.db.x("INSERT INTO payments VALUES(?,?,?,?,?,?,?,?,?)", ("p1", uid, "monthly", CTX.keys.blind_index("pi_1"), CTX.keys.encrypt("pi_1", "payments:p1"), 499, "usd", "pending", 1))
        ev = json.dumps({"type": "payment_intent.succeeded", "data": {"object": {"id": "pi_1", "amount_received": 499, "currency": "usd"}}}).encode(); t = str(int(time.time()))
        sig = lambda b, s="whsec_test": f"t={t},v1=" + hmac.new(s.encode(), t.encode() + b"." + b, hashlib.sha256).hexdigest()
        self.assertEqual(c.post("/api/billing/webhook", data=ev, headers={"Stripe-Signature": sig(ev, "wrong")}).status_code, 400)
        self.assertEqual(c.post("/api/billing/webhook", data=ev, headers={"Stripe-Signature": sig(ev)}).status_code, 200)
        first = CTX.db.one("SELECT premium_until FROM users WHERE id=?", (uid,))["premium_until"]; self.assertGreater(first, time.time())
        c.post("/api/billing/webhook", data=ev, headers={"Stripe-Signature": sig(ev)})              # replay must not extend again
        self.assertEqual(CTX.db.one("SELECT premium_until FROM users WHERE id=?", (uid,))["premium_until"], first)
        self.assertTrue(c.get("/api/me").get_json()["user"]["premium"]); self.assertIsNone(c.get("/api/ads/next").get_json()["ad"])

    def test_oauth_state_is_bound_and_single_use(self):
        from ym import oauth
        CTX.settings.set("oauth.google.client_id", "id"); CTX.settings.set("oauth.google.client_secret", "s"); CTX.settings.set("oauth.google.enabled", "1")
        c = client(); r = c.get("/auth/google/start"); self.assertEqual(r.status_code, 302)
        state = re.search(r"state=([^&]+)", r.headers["Location"]).group(1); self.assertIn("code_challenge_method=S256", r.headers["Location"])
        evil = client(); self.assertIn("e=oauth", evil.get(f"/auth/google/callback?state={state}&code=x").headers["Location"])   # other browser can't use it
        self.assertIn("e=oauth", c.get(f"/auth/google/callback?state={state}&code=x").headers["Location"])                        # already consumed

    def test_headers_and_404(self):
        r = client().get("/login"); h = r.headers
        self.assertIn("frame-ancestors 'none'", h["Content-Security-Policy"]); self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertNotIn("unsafe-inline", h["Content-Security-Policy"])
        for p in ("/.env", "/data/ym.db", "/.git/config", "/ym/config.py", "/static/../.env", "/manage.py"): self.assertEqual(client().get(p).status_code, 404, p)
        c = client(); [c.get(f"/scan{i}") for i in range(30)]; self.assertEqual(c.get("/login").status_code, 429)             # scanner gets blocked
        self.assertEqual(APP.test_client().get("/login", headers={"Host": "evil.example"}).status_code, 400)

if __name__ == "__main__": unittest.main(verbosity=2)
