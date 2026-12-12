"""Chooses where songs, artists and albums come from. Default: Deezer (free, no key). Optional: Spotify, if the admin sets
`catalog.provider = spotify` and the Spotify keys are valid. Everything else in the app just talks to this object."""


class Catalog:
    def __init__(self, settings, spotify, deezer): self.s, self.spotify, self.deezer = settings, spotify, deezer

    @property
    def active(self):
        return self.spotify if (self.s.get("catalog.provider") or "deezer").strip().lower() == "spotify" and self.spotify.configured() else self.deezer

    @property
    def name(self): return "spotify" if self.active is self.spotify else "deezer"

    def __getattr__(self, attr):                      # search_tracks, search_all, track, album, artist, artist_albums, check, ...
        return getattr(self.active, attr)
