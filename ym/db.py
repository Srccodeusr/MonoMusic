"""Thin DB layer. SQLite (WAL) today; all queries go through DB.* so Postgres can replace it later."""
import sqlite3, threading, time

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id TEXT PRIMARY KEY, email_enc BLOB NOT NULL, email_idx TEXT UNIQUE NOT NULL, email_verified INTEGER DEFAULT 0,
  name TEXT NOT NULL, pw_hash TEXT, role TEXT DEFAULT 'user', status TEXT DEFAULT 'active', totp_enc BLOB,
  premium_until INTEGER DEFAULT 0, prefs TEXT DEFAULT '{}', failed INTEGER DEFAULT 0, locked_until INTEGER DEFAULT 0,
  created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS identities(provider TEXT, subject TEXT, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  PRIMARY KEY(provider, subject));
CREATE TABLE IF NOT EXISTS sessions(id_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  csrf TEXT NOT NULL, created INTEGER, last_seen INTEGER, expires INTEGER, ua_hash TEXT, admin_until INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  purpose TEXT, expires INTEGER, used INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value BLOB, secret INTEGER DEFAULT 0, updated INTEGER);
CREATE TABLE IF NOT EXISTS likes(user_id TEXT REFERENCES users(id) ON DELETE CASCADE, track_id TEXT, track TEXT, added INTEGER,
  PRIMARY KEY(user_id, track_id));
CREATE TABLE IF NOT EXISTS playlists(id TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id) ON DELETE CASCADE, name TEXT, created INTEGER);
CREATE TABLE IF NOT EXISTS playlist_items(playlist_id TEXT REFERENCES playlists(id) ON DELETE CASCADE, track_id TEXT, track TEXT,
  pos INTEGER, PRIMARY KEY(playlist_id, track_id));
CREATE TABLE IF NOT EXISTS history(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
  track_id TEXT, track TEXT, played INTEGER);
CREATE TABLE IF NOT EXISTS queries(term TEXT PRIMARY KEY, n INTEGER DEFAULT 1, last INTEGER);
CREATE TABLE IF NOT EXISTS ads(id TEXT PRIMARY KEY, title TEXT, audio_url TEXT, image_url TEXT, click_url TEXT,
  weight INTEGER DEFAULT 1, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS plans(id TEXT PRIMARY KEY, name TEXT, price_cents INTEGER, currency TEXT DEFAULT 'usd',
  days INTEGER, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS payments(id TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id), plan_id TEXT, ref_idx TEXT UNIQUE,
  ref_enc BLOB, amount INTEGER, currency TEXT, status TEXT, created INTEGER);
CREATE TABLE IF NOT EXISTS spotify_links(user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, refresh_enc BLOB, updated INTEGER);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, actor TEXT, action TEXT, ip TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS oauth_states(state TEXT PRIMARY KEY, data TEXT, exp INTEGER);
CREATE INDEX IF NOT EXISTS i_hist ON history(user_id, played DESC);
"""

class DB:
    def __init__(self, path):
        self.path, self.tl = path, threading.local()
        c = self._c(); c.executescript(SCHEMA)
        cols = [r[1] for r in c.execute("PRAGMA table_info(sessions)")]
        if "device" not in cols: c.execute("ALTER TABLE sessions ADD COLUMN device TEXT")      # migrate older databases in place
        c.commit()
    def _c(self):
        c = getattr(self.tl, "c", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=10); c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA foreign_keys=ON"); c.execute("PRAGMA synchronous=NORMAL")
            self.tl.c = c
        return c
    def x(self, sql, a=()):
        c = self._c(); cur = c.execute(sql, a); c.commit(); return cur
    def one(self, sql, a=()): return self._c().execute(sql, a).fetchone()
    def all(self, sql, a=()): return self._c().execute(sql, a).fetchall()
    def audit(self, actor, action, ip="", detail=""):
        self.x("INSERT INTO audit(ts,actor,action,ip,detail) VALUES(?,?,?,?,?)", (int(time.time()), actor, action, ip, detail[:500]))
