"""Deezer public API client: the free music catalog (no API key, no account, no 403 for new apps).

Gives search, artists, albums, cover art and 30-second previews. Full-length audio is *not* part of it, which is why the
player falls back to the preview clip unless a YouTube key or a linked Spotify Premium account is available.
Deezer answers HTTP 200 even for failures and puts the reason in {"error": {...}}; code 4 = quota (about 50 requests / 5 s).
"""
import re
from concurrent.futures import ThreadPoolExecutor
import requests
from .spotify import SpotifyError

API = "https://api.deezer.com"
ID_RE = re.compile(r"^[0-9]{1,12}$")
UA = {"User-Agent": "MonoMusic/1.0"}


def _s(v): return "" if v is None else str(v)


def slim_track(t, album=None):
    """Deezer track -> the same compact shape the frontend already uses for Spotify tracks."""
    if not t or not t.get("id") or t.get("readable") is False: return None
    al = t.get("album") or album or {}
    arts = t.get("contributors") or ([t["artist"]] if t.get("artist") else [])
    arts = [a for a in arts if a and a.get("name")]
    return {"id": _s(t["id"]), "title": t.get("title", ""), "artist": ", ".join(a["name"] for a in arts),
            "artists": [{"id": _s(a.get("id")), "name": a["name"]} for a in arts],
            "album": al.get("title", ""), "album_id": _s(al.get("id")) or None,
            "img": al.get("cover_medium") or al.get("cover_big") or al.get("cover") or "",
            "ms": int(t.get("duration") or 0) * 1000, "explicit": bool(t.get("explicit_lyrics")), "uri": "",
            "preview": t.get("preview") or "", "year": (al.get("release_date") or t.get("release_date") or "")[:4]}


class Deezer:
    def __init__(self, settings, cache): self.s, self.cache = settings, cache

    def configured(self): return True                       # nothing to set up: the API is open
    def valid_id(self, x): return bool(ID_RE.match(x or ""))
    def reset(self): pass

    def get(self, path, params=None, ttl=600, fresh=False):
        ck = f"dz:{path}:{sorted((params or {}).items())}"
        hit = None if fresh else self.cache.get(ck)
        if hit is not None: return hit
        try: r = requests.get(API + path, params=params, headers=UA, timeout=8)
        except requests.RequestException:
            raise SpotifyError("Couldn't reach the music catalog", 502, "catalog_unreachable", "The server can't reach api.deezer.com. Check its internet access / firewall.")
        if r.status_code == 429: raise SpotifyError("The music catalog is busy, retry shortly", 429, "catalog_rate")
        try: j = r.json()
        except ValueError: j = None
        if r.status_code != 200 or not isinstance(j, (dict, list)):
            raise SpotifyError(f"Music catalog error {r.status_code}", 502, "catalog_error")
        err = j.get("error") if isinstance(j, dict) else None
        if err:
            code, msg = (err.get("code") if isinstance(err, dict) else None), (err.get("message") if isinstance(err, dict) else str(err))
            if code == 4: raise SpotifyError("The music catalog is busy, retry shortly", 429, "catalog_rate", "Deezer allows about 50 requests per 5 seconds.")
            if code in (800, 801) or (isinstance(err, dict) and err.get("type") == "DataException"): raise SpotifyError("Not found", 404, "not_found")
            raise SpotifyError(f"Music catalog error: {str(msg)[:160]}", 502, "catalog_error")
        self.cache.set(ck, j, ttl); return j

    # ---- search ----
    def search_tracks(self, q, limit=20):
        items = self.get("/search", {"q": q[:100], "limit": max(1, min(limit, 50))}).get("data", [])
        out, seen = [], set()
        for t in (slim_track(x) for x in items):
            if t and t["id"] not in seen: seen.add(t["id"]); out.append(t)
        return out[:limit]

    def search_all(self, q, limit=8):
        q, n = q[:100], max(1, min(limit, 25))
        def one(kind): return self.get("/search" + kind, {"q": q, "limit": n}).get("data", [])
        with ThreadPoolExecutor(3) as ex: tr, ar, al = [f.result() for f in (ex.submit(one, ""), ex.submit(one, "/artist"), ex.submit(one, "/album"))]
        return {"tracks": [x for x in (slim_track(t) for t in tr) if x],
                "artists": [{"id": _s(a["id"]), "name": a["name"], "img": a.get("picture_medium") or a.get("picture_big") or ""} for a in ar if a.get("id")],
                "albums": [{"id": _s(a["id"]), "name": a["title"], "artist": (a.get("artist") or {}).get("name", ""),
                            "img": a.get("cover_medium") or a.get("cover_big") or ""} for a in al if a.get("id")],
                "playlists": []}

    # ---- lookups ----
    def track(self, tid):
        if not self.valid_id(tid): raise SpotifyError("bad id", 400, "bad_id")
        return slim_track(self.get(f"/track/{tid}", ttl=86400)) or self._gone()

    def _gone(self): raise SpotifyError("This track isn't available", 404, "not_found")

    def album(self, aid):
        if not self.valid_id(aid): raise SpotifyError("bad id", 400, "bad_id")
        a = self.get(f"/album/{aid}", ttl=3600)
        out = {"id": _s(a["id"]), "name": a.get("title", ""), "artist": (a.get("artist") or {}).get("name", ""),
               "img": a.get("cover_xl") or a.get("cover_big") or "", "year": (a.get("release_date") or "")[:4], "tracks": []}
        for t in (a.get("tracks") or {}).get("data", []):
            s = slim_track(t, album={"id": a["id"], "title": a.get("title", ""), "cover_medium": a.get("cover_medium"), "cover_big": a.get("cover_big"), "release_date": a.get("release_date")})
            if s: out["tracks"].append(s)
        return out

    def artist(self, aid):
        if not self.valid_id(aid): raise SpotifyError("bad id", 400, "bad_id")
        a = self.get(f"/artist/{aid}", ttl=3600)
        return {"id": _s(a["id"]), "name": a.get("name", ""), "img": a.get("picture_xl") or a.get("picture_big") or "", "followers": a.get("nb_fan", 0)}

    def artist_albums(self, aid):
        if not self.valid_id(aid): raise SpotifyError("bad id", 400, "bad_id")
        j = self.get(f"/artist/{aid}/albums", {"limit": 20}, ttl=3600)
        return [{"id": _s(a["id"]), "name": a.get("title", ""), "year": (a.get("release_date") or "")[:4], "img": a.get("cover_medium") or a.get("cover_big") or ""} for a in j.get("data", []) if a.get("id")]

    def check(self):
        """Admin "Test connection": one tiny search. Returns (ok, message, hint)."""
        try: n = len(self.get("/search", {"q": "test", "limit": 1}, ttl=1, fresh=True).get("data", []))
        except SpotifyError as e: return False, str(e), e.hint
        return True, "Deezer answered normally" + ("" if n else " (but returned no results for a test search)") + ".", ""
