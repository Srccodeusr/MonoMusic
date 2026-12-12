// Playback engine: Spotify Web Playback SDK (user's own Spotify Premium) -> YouTube IFrame fallback -> HTMLAudio for ads.
import { api, toast, $ } from "./util.js";

export const PRESETS = {
  Flat: [0, 0, 0, 0, 0], Acoustic: [3, 2, 1, 2, 3], "Bass Boost": [7, 5, 0, 0, 0], "Speed Up": [0, 0, 1, 3, 4], Cinema: [5, 2, -1, 3, 5],
  "Concert Hall": [3, 1, 0, 3, 4], Gaming: [4, 2, 0, 3, 2], "Hard Bass": [10, 7, 0, -1, 1], "Jazz Club": [3, 2, -1, 2, 3], Karaoke: [0, 0, -8, 0, 0],
  "Lo-Fi": [3, 2, 0, -4, -8], "Rock & Metal": [5, 3, -2, 3, 5], Nightcore: [-1, 0, 2, 5, 6], Phonk: [8, 4, -2, 0, 1], "Vintage Radio": [-6, 1, 5, 2, -8],
};
export const BANDS = [["60 Hz", "Sub Bass"], ["230 Hz", "Bass"], ["910 Hz", "Mid / Vocal"], ["3.6 kHz", "Presence"], ["14 kHz", "Treble"]];
const FREQ = [60, 230, 910, 3600, 14000];

export class Player extends EventTarget {
  constructor(me) {
    super(); this.me = me; this.queue = []; this.i = -1; this.cur = null; this.playing = false; this.pos = 0; this.dur = 0; this.ad = null; this.sinceAd = 0;
    this.vol = (me.user.prefs.volume ?? 80) / 100; this.repeat = me.user.prefs.repeat || "off"; this.shuffle = !!me.user.prefs.shuffle;
    this.mode = null; this.eq = me.user.prefs.eq || [0, 0, 0, 0, 0]; this.audio = new Audio(); this.audio.addEventListener("error", () => this.ad && this.endAd());
    this.audio.addEventListener("ended", () => this.ad ? this.endAd() : this.ended()); this.audio.addEventListener("timeupdate", () => this.audio.src && this.tick(this.audio.currentTime * 1000, this.audio.duration * 1000));
    setInterval(() => this.poll(), 500);
  }
  emit(n, d) { this.dispatchEvent(new CustomEvent(n, { detail: d })); }
  get premium() { return this.me.user.premium; }

  // ---- queue ----
  async playList(tracks, start = 0) { this.queue = tracks.slice(); this.i = start; await this.load(); }
  add(t, next = false) { next ? this.queue.splice(this.i + 1, 0, t) : this.queue.push(t); this.emit("queue"); toast(next ? "Playing next" : "Added to queue"); }
  async playIndex(i) { this.i = i; await this.load(); }
  async next(auto = false) {
    if (!this.queue.length) return;
    if (auto && this.repeat === "one") return this.load();
    let n = this.shuffle && this.queue.length > 1 ? Math.floor(Math.random() * this.queue.length) : this.i + 1;
    if (n >= this.queue.length) { if (this.repeat === "all") n = 0; else if (auto && this.me.user.prefs.autoplay !== false) return this.autoplayMore(); else return this.stopAll(); }
    this.i = n; if (auto && await this.maybeAd()) return; await this.load();
  }
  async prev() { if (this.pos > 3000) return this.seek(0); this.i = Math.max(0, this.i - 1); await this.load(); }
  async autoplayMore() {
    try { const { items } = await api("/api/recs?seed=" + this.cur.id); const have = new Set(this.queue.map(t => t.id)); const add = items.filter(t => !have.has(t.id));
      if (add.length) { this.queue.push(...add); this.i++; this.emit("queue"); await this.load(); } else this.stopAll(); } catch { this.stopAll(); }
  }
  ended() { this.next(true); }
  stopAll() { this.playing = false; this.emit("state"); }

  // ---- ads (free tier). Premium never sees them. ----
  async maybeAd() {
    if (this.premium) return false; this.sinceAd++;
    if (this.sinceAd < (this.me.ads_every || 3)) return false;
    try { const { ad } = await api("/api/ads/next"); if (!ad || !ad.audio_url) return false;
      this.sinceAd = 0; this.ad = ad; this.pauseEngines(); this.ctx && this.ctx.resume(); this.audio.src = ad.audio_url; this.audio.volume = this.vol; this.audio.play().catch(() => this.endAd()); this.playing = true; this.emit("ad", ad); this.emit("state"); return true;
    } catch { return false; }
  }
  async endAd() { this.ad = null; this.audio.removeAttribute("src"); this.emit("ad", null); await this.load(); }

  // ---- loading a track on the best available engine ----
  async load() {
    const t = this.queue[this.i]; if (!t) return; this.cur = t; this.pos = 0; this.dur = t.ms; this.playing = true; this.emit("track", t); this.emit("state");
    api("/api/history", { method: "POST", body: { track_id: t.id } }).catch(() => {});
    this.pauseEngines();
    try {
      if (this.me.spotify.linked && t.uri && await this.spotifyPlay(t)) { this.mode = "spotify"; return; }
      if (this.me.youtube && await this.ytPlay(t)) { this.mode = "youtube"; return; }
      if (t.preview && this.previewPlay(t)) { this.mode = "preview"; toast("Playing a 30-second preview. Full songs need a YouTube key (Admin) or a linked Spotify Premium account."); return; }
      this.playing = false; this.emit("state");
      toast(this.me.spotify.configured ? "Connect your Spotify Premium account in Settings to play full tracks." : "No audio source for this song yet. An admin can add a YouTube key to play full songs.");
    } catch (e) { this.playing = false; this.emit("state"); toast(e.message || "Playback failed"); }
  }
  // 30-second clip from the free catalog, played through the same <audio> element the ads use
  previewPlay(t) {
    this.audio.removeAttribute("crossorigin"); this.audio.src = t.preview; this.audio.volume = this.vol;
    this.audio.play().then(() => { this.playing = true; this.emit("state"); }).catch(() => { this.playing = false; this.emit("state"); });
    this.dur = 30000; return true;
  }
  pauseEngines() { try { this.mode === "preview" && this.audio.pause(); } catch {} try { this.sp && this.mode === "spotify" && this.sp.pause(); } catch {} try { this.yt && this.yt.pauseVideo && this.yt.pauseVideo(); } catch {} }

  async spotifyPlay(t) {
    if (!this.sp) {
      await new Promise((res, rej) => {
        window.onSpotifyWebPlaybackSDKReady = res; const s = document.createElement("script"); s.src = "https://sdk.scdn.co/spotify-player.js"; s.onerror = () => rej(new Error("Spotify SDK blocked")); document.head.append(s);
      });
      this.sp = new window.Spotify.Player({ name: "Your Music (web)", volume: this.vol, getOAuthToken: async cb => { try { cb((await api("/api/spotify/token")).token); } catch { this.me.spotify.linked = false; } } });
      this.sp.addListener("player_state_changed", s => { if (!s) return; this.pos = s.position; this.dur = s.duration; this.playing = !s.paused;
        if (s.paused && s.position === 0 && s.track_window.previous_tracks.length && !this.endedGuard) { this.endedGuard = true; setTimeout(() => this.endedGuard = false, 1500); this.ended(); } this.emit("state"); });
      this.sp.addListener("account_error", () => toast("Spotify Premium is required to play full tracks.")); this.sp.addListener("authentication_error", () => toast("Spotify link expired. Reconnect in Preferences."));
      this.deviceId = await new Promise(r => { this.sp.addListener("ready", ({ device_id }) => r(device_id)); this.sp.connect(); setTimeout(() => r(null), 8000); });
    }
    if (!this.deviceId) return false;
    const { token } = await api("/api/spotify/token");
    const r = await fetch("https://api.spotify.com/v1/me/player/play?device_id=" + this.deviceId, { method: "PUT", headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" }, body: JSON.stringify({ uris: [t.uri] }) });
    return r.status === 204 || r.status === 202;
  }

  async ytPlay(t) {
    const v = await api("/api/video/" + t.id); if (!v.video) return false; this.videoId = v.video;
    if (!window.YT) await new Promise(res => { window.onYouTubeIframeAPIReady = res; const s = document.createElement("script"); s.src = "https://www.youtube.com/iframe_api"; document.head.append(s); });
    if (!this.yt) {
      await new Promise(res => { this.yt = new window.YT.Player(this.ytEl(), { width: "100%", height: "100%", videoId: v.video, playerVars: { autoplay: 1, playsinline: 1, rel: 0, modestbranding: 1 },
        events: { onReady: res, onStateChange: e => { if (e.data === 0) this.ended(); this.playing = e.data === 1; this.emit("state"); } } }); });
    } else this.yt.loadVideoById(v.video);
    this.yt.setVolume(this.vol * 100); this.emit("video", v.video); return true;
  }
  ytEl() { let e = $("#ytplayer"); if (!e) { e = document.createElement("div"); e.id = "ytplayer"; ($("#ytholder") || document.body).append(e); } return e; }

  // ---- controls ----
  toggle() {
    if (this.ad) { this.audio.paused ? this.audio.play() : this.audio.pause(); this.playing = !this.audio.paused; return this.emit("state"); }
    if (this.mode === "spotify") this.sp.togglePlay(); else if (this.mode === "youtube") (this.playing ? this.yt.pauseVideo() : this.yt.playVideo()); else if (this.mode === "preview") { this.audio.paused ? this.audio.play() : this.audio.pause(); this.playing = !this.audio.paused; this.emit("state"); } else if (this.cur) this.load();
  }
  seek(ms) { if (this.ad) return; if (this.mode === "spotify") this.sp.seek(ms); else if (this.mode === "youtube") this.yt.seekTo(ms / 1000, true); else if (this.mode === "preview") this.audio.currentTime = ms / 1000; this.pos = ms; this.emit("tick"); }
  setVol(v) { this.vol = v; this.audio.volume = v; this.sp && this.sp.setVolume(v); this.yt && this.yt.setVolume && this.yt.setVolume(v * 100); }
  tick(p, d) { this.pos = p; if (d) this.dur = d; this.emit("tick"); }
  poll() { if (this.mode === "youtube" && !this.ad && this.yt && this.yt.getCurrentTime && this.playing) this.tick(this.yt.getCurrentTime() * 1000, this.yt.getDuration() * 1000); }

  // ---- equalizer: Web Audio chain. Works on audio we can decode (ads, future downloads/uploads);
  // Spotify (DRM) and YouTube iframes are cross-origin streams that browsers don't allow us to process. ----
  setEq(bands) {
    this.eq = bands;
    if (!this.ctx) {
      if (bands.every(b => !b)) return;                      // flat: don't touch the audio path at all
      const AC = window.AudioContext || window.webkitAudioContext; if (!AC) return; this.ctx = new AC();
      this.audio.crossOrigin = "anonymous";                  // required by Web Audio; ad hosts must then send CORS headers (or be same-origin)
      this.filters = FREQ.map((f, i) => { const n = this.ctx.createBiquadFilter(); n.type = i === 0 ? "lowshelf" : i === 4 ? "highshelf" : "peaking"; n.frequency.value = f; n.Q.value = 1; return n; });
      const src = this.ctx.createMediaElementSource(this.audio); [src, ...this.filters, this.ctx.destination].reduce((a, b) => (a.connect(b), b));
    }
    this.filters.forEach((f, i) => f.gain.value = bands[i]);
  }
}
