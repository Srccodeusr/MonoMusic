"""Spotify Web API client (server-side only: client secret never reaches the browser).

Spotify's Development Mode rules changed in Feb 2026: search `limit` is capped at 10 (it used to be 50), and an app
needs a Premium account behind it with at most five authorised users. When Spotify refuses a call we now keep its own
explanation, so the UI (and the admin "Test connection" button) can say *why* instead of just "error 403".
"""
import base64, re, time
import requests

API, ACCOUNTS = "https://api.spotify.com/v1", "https://accounts.spotify.com"
ID_RE = re.compile(r"^[0-9A-Za-z]{22}$")
SEARCH_MAX = 10                                   # Spotify search `limit` ceiling since Feb 2026

HINT_FORBIDDEN = ("Spotify is refusing this app's requests. Apps in Spotify's Development Mode now need a Premium account "
                  "behind them and are limited to five authorised users. Open the app in the Spotify developer dashboard, "
                  "check the owner account and the user list (or request extended access), then try again.")
HINT_CREDENTIALS = "Re-enter the Client ID and Client secret in the admin panel under Spotify & videos."


class SpotifyError(Exception):
    """`str(e)` is a short, user-safe sentence; `code` is stable for the frontend; `hint` says what to do about it."""
    def __init__(self, msg, status=502, code="spotify_error", hint=""):
        super().__init__(msg); self.status, self.code, self.hint = status, code, hint


def _reason(r):
    """Spotify's own explanation for a failed call (their error bodies never contain our secrets)."""
    try: j = r.json()
    except Exception: return (r.text or "")[:160].strip()
    if not isinstance(j, dict): return ""
    e = j.get("error")
    if isinstance(e, dict): return str(e.get("message") or "")[:200]
    return str(j.get("error_description") or e or "")[:200]


def slim_track(t):
    if not t or not t.get("id"): return None
    imgs = (t.get("album") or {}).get("images") or []
    return {"id": t["id"], "title": t.get("name", ""), "artist": ", ".join(a["name"] for a in t.get("artists", [])),
            "artists": [{"id": a.get("id"), "name": a["name"]} for a in t.get("artists", [])],
            "album": (t.get("album") or {}).get("name", ""), "album_id": (t.get("album") or {}).get("id"),
            "img": imgs[1]["url"] if len(imgs) > 1 else (imgs[0]["url"] if imgs else ""),
            "ms": t.get("duration_ms", 0), "explicit": bool(t.get("explicit")), "uri": t.get("uri", ""), "preview": t.get("preview_url") or "",
            "year": ((t.get("album") or {}).get("release_date") or "")[:4]}


class Spotify:
    def __init__(self, settings, cache): self.s, self.cache = settings, cache

    def valid_id(self, x): return bool(ID_RE.match(x or ""))

    def configured(self): return bool(self.s.get("spotify.client_id") and self.s.get("spotify.client_secret"))

    def reset(self):
        """Forget the cached token and any remembered refusals (used by the admin "Test connection" button)."""
        self.cache.delete("sp:token")
        for area in ("search", "tracks", "albums", "artists"): self.cache.delete(f"sp:403:{area}")

    def _forbidden(self, reason):
        return SpotifyError("Spotify refused this request (403)" + (f": {reason}" if reason else ""), 502, "spotify_forbidden", HINT_FORBIDDEN)

    def _app_token(self):
        tok = self.cache.get("sp:token")
        if tok: return tok
        if not self.configured():
            raise SpotifyError("Spotify is not configured yet", 503, "spotify_not_configured", "An admin needs to add the Client ID and secret under Spotify & videos.")
        basic = base64.b64encode(f"{self.s.get('spotify.client_id')}:{self.s.get('spotify.client_secret')}".encode()).decode()
        r = requests.post(f"{ACCOUNTS}/api/token", data={"grant_type": "client_credentials"},
                          headers={"Authorization": f"Basic {basic}"}, timeout=8)
        if r.status_code == 403: raise self._forbidden(_reason(r))
        if r.status_code == 429: raise SpotifyError("Spotify is busy, retry shortly", 429, "spotify_rate")
        if r.status_code != 200:
            raise SpotifyError("Spotify rejected the app credentials", 502, "spotify_credentials", (_reason(r) + ". " if _reason(r) else "") + HINT_CREDENTIALS)
        j = r.json(); self.cache.set("sp:token", j["access_token"], max(60, j["expires_in"] - 120))
        return j["access_token"]

    def get(self, path, params=None, ttl=600):
        ck = f"sp:{path}:{sorted((params or {}).items())}"
        hit = self.cache.get(ck)
        if hit is not None: return hit
        area = path.strip("/").split("/", 1)[0]
        refused = self.cache.get(f"sp:403:{area}")                 # Spotify just said no to this area: fail fast, don't hammer it
        if refused is not None: raise self._forbidden(refused)
        for attempt in (0, 1):
            r = requests.get(API + path, params=params, headers={"Authorization": "Bearer " + self._app_token()}, timeout=8)
            if r.status_code == 401 and attempt == 0: self.cache.delete("sp:token"); continue
            break
        if r.status_code == 429: raise SpotifyError("Spotify rate limit, retry shortly", 429, "spotify_rate")
        if r.status_code == 403:
            reason = _reason(r); self.cache.set(f"sp:403:{area}", reason, 30); raise self._forbidden(reason)
        if r.status_code != 200:
            reason = _reason(r)
            raise SpotifyError(f"Spotify error {r.status_code}" + (f": {reason}" if reason else ""), 502, "spotify_error")
        j = r.json(); self.cache.set(ck, j, ttl); return j

    def search_tracks(self, q, limit=20):
        """Up to `limit` tracks. Spotify now returns at most 10 per call, so bigger asks are paged (offset 0, 10, 20)."""
        out, seen = [], set()
        for offset in range(0, 30, SEARCH_MAX):
            want = min(SEARCH_MAX, limit - len(out))
            if want <= 0: break
            items = self.get("/search", {"q": q[:100], "type": "track", "limit": want, "offset": offset} if offset else {"q": q[:100], "type": "track", "limit": want}).get("tracks", {}).get("items", [])
            for t in (slim_track(x) for x in items):
                if t and t["id"] not in seen: seen.add(t["id"]); out.append(t)
            if len(items) < want: break
        return out

    def search_all(self, q, limit=8):
        j = self.get("/search", {"q": q[:100], "type": "track,artist,album,playlist", "limit": min(limit, SEARCH_MAX)})
        pick = lambda it: [{"id": i["id"], "name": i["name"], "img": (i.get("images") or [{}])[0].get("url", "")} for i in it if i]
        return {"tracks": [x for x in (slim_track(t) for t in j.get("tracks", {}).get("items", [])) if x],
                "artists": pick(j.get("artists", {}).get("items", [])),
                "albums": [{"id": a["id"], "name": a["name"], "artist": ", ".join(x["name"] for x in a.get("artists", [])),
                            "img": (a.get("images") or [{}])[0].get("url", "")} for a in j.get("albums", {}).get("items", []) if a],
                "playlists": pick(j.get("playlists", {}).get("items", []))}

    def track(self, tid):
        if not ID_RE.match(tid): raise SpotifyError("bad id", 400, "bad_id")
        return slim_track(self.get(f"/tracks/{tid}", ttl=86400))

    def album(self, aid):
        if not ID_RE.match(aid): raise SpotifyError("bad id", 400, "bad_id")
        a = self.get(f"/albums/{aid}", ttl=3600)
        out = {"id": a["id"], "name": a["name"], "artist": ", ".join(x["name"] for x in a["artists"]),
               "img": (a.get("images") or [{}])[0].get("url", ""), "year": a.get("release_date", "")[:4], "tracks": []}
        for t in a["tracks"]["items"]:
            t["album"] = {"id": a["id"], "name": a["name"], "images": a.get("images", []), "release_date": a.get("release_date")}
            out["tracks"].append(slim_track(t))
        return out

    def artist(self, aid):
        if not ID_RE.match(aid): raise SpotifyError("bad id", 400, "bad_id")
        a = self.get(f"/artists/{aid}", ttl=3600)
        return {"id": a["id"], "name": a["name"], "img": (a.get("images") or [{}])[0].get("url", ""), "followers": (a.get("followers") or {}).get("total", 0)}

    def artist_albums(self, aid):
        if not ID_RE.match(aid): raise SpotifyError("bad id", 400, "bad_id")
        j = self.get(f"/artists/{aid}/albums", {"include_groups": "album,single", "limit": 20}, ttl=3600)
        return [{"id": a["id"], "name": a["name"], "year": a.get("release_date", "")[:4],
                 "img": (a.get("images") or [{}])[0].get("url", "")} for a in j.get("items", [])]

    def check(self):
        """Admin "Test connection": real token + one tiny search. Returns (ok, message, hint)."""
        self.reset()
        try:
            self._app_token(); self.get("/search", {"q": "test", "type": "track", "limit": 1}, ttl=1)
        except SpotifyError as e: return False, str(e), e.hint
        except requests.RequestException as e: return False, "Couldn't reach Spotify: " + e.__class__.__name__, "Check this server's internet access."
        return True, "Spotify answered normally (token and search both work).", ""
