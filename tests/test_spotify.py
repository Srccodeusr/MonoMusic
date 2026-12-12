"""Spotify client behaviour: the 10-per-call search ceiling (Feb 2026), and 403 handling that keeps Spotify's own reason.
No network: requests.get / requests.post are replaced with canned responses.   Run: python -m unittest tests.test_spotify -v"""
import os, sys, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ym.cache import MemoryCache
from ym.spotify import Spotify, SpotifyError, SEARCH_MAX


class Resp:
    def __init__(self, status, body): self.status_code, self._b, self.text = status, body, str(body)
    def json(self): return self._b


class FakeSettings(dict):
    def get(self, k, default=""): return super().get(k, default)


def track(i): return {"id": f"{i:022d}", "name": f"Song {i}", "artists": [{"id": "a", "name": "Artist"}], "album": {"id": "b", "name": "Album", "images": []}, "duration_ms": 1000}
TOKEN = Resp(200, {"access_token": "tok", "expires_in": 3600})


def client(): return Spotify(FakeSettings({"spotify.client_id": "id", "spotify.client_secret": "secret"}), MemoryCache())


class SpotifyTests(unittest.TestCase):
    def test_search_never_asks_for_more_than_ten(self):
        asked = []
        def fake_get(url, params=None, **kw):
            asked.append(dict(params)); n, off = params["limit"], params.get("offset", 0)
            return Resp(200, {"tracks": {"items": [track(off + i) for i in range(n)]}})
        with mock.patch("requests.post", return_value=TOKEN), mock.patch("requests.get", side_effect=fake_get):
            out = client().search_tracks("anything", 25)
        self.assertEqual(len(out), 25)
        self.assertTrue(all(a["limit"] <= SEARCH_MAX for a in asked), asked)
        self.assertEqual([a.get("offset", 0) for a in asked], [0, 10, 20])
        self.assertEqual(len({t["id"] for t in out}), 25)                       # no duplicates across pages

    def test_search_all_is_clamped(self):
        seen = {}
        def fake_get(url, params=None, **kw): seen.update(params); return Resp(200, {})
        with mock.patch("requests.post", return_value=TOKEN), mock.patch("requests.get", side_effect=fake_get):
            client().search_all("x", 50)
        self.assertEqual(seen["limit"], SEARCH_MAX)

    def test_403_keeps_spotifys_reason_and_gives_a_hint(self):
        body = {"error": {"status": 403, "message": "Active premium subscription required for the owner of the app."}}
        with mock.patch("requests.post", return_value=TOKEN), mock.patch("requests.get", return_value=Resp(403, body)):
            with self.assertRaises(SpotifyError) as cm: client().search_tracks("x", 5)
        e = cm.exception
        self.assertEqual((e.code, e.status), ("spotify_forbidden", 502))
        self.assertIn("Active premium subscription required", str(e))
        self.assertIn("Development Mode", e.hint)

    def test_403_fails_fast_for_a_short_while(self):
        sp = client(); calls = []
        def fake_get(url, **kw): calls.append(url); return Resp(403, {"error": {"message": "nope"}})
        with mock.patch("requests.post", return_value=TOKEN), mock.patch("requests.get", side_effect=fake_get):
            for q in ("a", "b", "c"):
                with self.assertRaises(SpotifyError): sp.search_tracks(q, 5)
        self.assertEqual(len(calls), 1)                                          # 2nd and 3rd are refused locally, Spotify isn't hammered
        sp.reset()
        with mock.patch("requests.post", return_value=TOKEN), mock.patch("requests.get", side_effect=fake_get):
            with self.assertRaises(SpotifyError): sp.search_tracks("d", 5)
        self.assertEqual(len(calls), 2)                                          # reset() (admin "Test connection") tries again

    def test_bad_credentials_are_reported_distinctly(self):
        with mock.patch("requests.post", return_value=Resp(400, {"error": "invalid_client", "error_description": "Invalid client secret"})):
            with self.assertRaises(SpotifyError) as cm: client().search_tracks("x", 5)
        self.assertEqual(cm.exception.code, "spotify_credentials"); self.assertIn("Invalid client secret", cm.exception.hint)

    def test_check_reports_ok_and_failure(self):
        with mock.patch("requests.post", return_value=TOKEN), mock.patch("requests.get", return_value=Resp(200, {"tracks": {"items": []}})):
            self.assertTrue(client().check()[0])
        with mock.patch("requests.post", return_value=TOKEN), mock.patch("requests.get", return_value=Resp(403, {"error": {"message": "nope"}})):
            ok, msg, hint = client().check()
        self.assertFalse(ok); self.assertIn("nope", msg); self.assertTrue(hint)


if __name__ == "__main__": unittest.main()
