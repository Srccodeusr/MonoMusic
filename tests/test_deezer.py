"""Deezer catalog client: response mapping, error handling, provider switch. No network (requests.get is faked)."""
import os, sys, tempfile, unittest
from unittest import mock
d = tempfile.mkdtemp()
os.environ.update(YM_ENV="dev", DATA_DIR=d, DATABASE_PATH=d + "/t.db", APP_MASTER_KEY="ab" * 32, ADMIN_PATH="c-test")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ym.deezer import Deezer, slim_track
from ym.spotify import SpotifyError
from ym.catalog import Catalog
from ym.cache import make_cache


class Resp:
    def __init__(self, j, status=200): self.j, self.status_code = j, status
    def json(self): return self.j


TRACK = {"id": 3135556, "readable": True, "title": "Harder, Better", "duration": 224, "explicit_lyrics": False, "preview": "https://cdn.example/p.mp3",
         "artist": {"id": 27, "name": "Daft Punk"}, "album": {"id": 302127, "title": "Discovery", "cover_medium": "https://img/m.jpg", "cover_big": "https://img/b.jpg"}}
class S:                                                     # tiny settings stand-in
    def __init__(self, **kw): self.kw = kw
    def get(self, k, default=""): return self.kw.get(k, default)


class DeezerTests(unittest.TestCase):
    def setUp(self): self.dz = Deezer(S(), make_cache(""))

    def fake(self, payload, status=200): return mock.patch("ym.deezer.requests.get", return_value=Resp(payload, status))

    def test_track_mapping(self):
        t = slim_track(TRACK)
        self.assertEqual((t["id"], t["title"], t["artist"], t["ms"], t["img"], t["preview"], t["uri"]), ("3135556", "Harder, Better", "Daft Punk", 224000, "https://img/m.jpg", "https://cdn.example/p.mp3", ""))
        self.assertEqual(t["album_id"], "302127"); self.assertEqual(t["artists"][0]["id"], "27")

    def test_search_tracks_dedupes_and_limits(self):
        with self.fake({"data": [TRACK, TRACK, dict(TRACK, id=2)]}) as g:
            out = self.dz.search_tracks("daft", 2)
        self.assertEqual([t["id"] for t in out], ["3135556", "2"]); self.assertEqual(g.call_args.kwargs["params"]["limit"], 2)

    def test_search_all_shapes(self):
        def get(url, params=None, **kw):
            if url.endswith("/artist"): return Resp({"data": [{"id": 27, "name": "Daft Punk", "picture_medium": "https://img/a.jpg"}]})
            if url.endswith("/album"): return Resp({"data": [{"id": 302127, "title": "Discovery", "cover_medium": "https://img/m.jpg", "artist": {"name": "Daft Punk"}}]})
            return Resp({"data": [TRACK]})
        with mock.patch("ym.deezer.requests.get", side_effect=get):
            r = self.dz.search_all("daft", 4)
        self.assertEqual(r["artists"][0], {"id": "27", "name": "Daft Punk", "img": "https://img/a.jpg"})
        self.assertEqual(r["albums"][0]["artist"], "Daft Punk"); self.assertEqual(len(r["tracks"]), 1); self.assertEqual(r["playlists"], [])

    def test_album_tracks_get_album_info(self):
        alb = {"id": 302127, "title": "Discovery", "release_date": "2001-03-07", "cover_xl": "https://img/xl.jpg", "cover_big": "https://img/b.jpg", "artist": {"name": "Daft Punk"},
               "tracks": {"data": [{"id": 1, "title": "One More Time", "duration": 320, "preview": "p", "artist": {"id": 27, "name": "Daft Punk"}}]}}
        with self.fake(alb): a = self.dz.album("302127")
        self.assertEqual((a["year"], a["img"], a["tracks"][0]["album"], a["tracks"][0]["year"]), ("2001", "https://img/xl.jpg", "Discovery", "2001"))

    def test_bad_ids_never_reach_the_network(self):
        with mock.patch("ym.deezer.requests.get") as g:
            for fn in (self.dz.track, self.dz.album, self.dz.artist, self.dz.artist_albums):
                with self.assertRaises(SpotifyError) as c: fn("../../etc/passwd")
                self.assertEqual(c.exception.code, "bad_id")
            g.assert_not_called()

    def test_quota_and_not_found_and_offline(self):
        with self.fake({"error": {"type": "Exception", "message": "Quota limit exceeded", "code": 4}}):
            with self.assertRaises(SpotifyError) as c: self.dz.track("1")
        self.assertEqual((c.exception.code, c.exception.status), ("catalog_rate", 429))
        with self.fake({"error": {"type": "DataException", "message": "no data", "code": 800}}):
            with self.assertRaises(SpotifyError) as c: self.dz.track("2")
        self.assertEqual(c.exception.status, 404)
        import requests
        with mock.patch("ym.deezer.requests.get", side_effect=requests.ConnectionError()):
            with self.assertRaises(SpotifyError) as c: self.dz.track("3")
        self.assertEqual(c.exception.code, "catalog_unreachable")

    def test_check(self):
        with self.fake({"data": [TRACK]}): self.assertTrue(self.dz.check()[0])
        with self.fake({"error": {"message": "x", "code": 1}}): self.assertFalse(self.dz.check()[0])

    def test_provider_switch(self):
        class Sp:
            def __init__(s, ok): s.ok = ok
            def configured(s): return s.ok
        dz = self.dz
        self.assertIs(Catalog(S(), Sp(True), dz).active, dz)                                   # default: Deezer
        self.assertIs(Catalog(S(**{"catalog.provider": "spotify"}), sp := Sp(True), dz).active, sp)
        self.assertIs(Catalog(S(**{"catalog.provider": "spotify"}), Sp(False), dz).active, dz)  # no keys -> never break the site


if __name__ == "__main__": unittest.main()
