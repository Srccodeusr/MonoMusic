"""Generic OAuth2 authorization-code + PKCE + state for Google / GitHub / Discord, and the
per-user Spotify link used by the Web Playback SDK. Provider secrets come from the encrypted settings table."""
import base64, hashlib, json, secrets, time
from urllib.parse import urlencode
import requests

PROVIDERS = {
    "google": dict(auth="https://accounts.google.com/o/oauth2/v2/auth", token="https://oauth2.googleapis.com/token",
                   info="https://openidconnect.googleapis.com/v1/userinfo", scope="openid email profile"),
    "github": dict(auth="https://github.com/login/oauth/authorize", token="https://github.com/login/oauth/access_token",
                   info="https://api.github.com/user", emails="https://api.github.com/user/emails", scope="read:user user:email"),
    "discord": dict(auth="https://discord.com/oauth2/authorize", token="https://discord.com/api/oauth2/token",
                    info="https://discord.com/api/users/@me", scope="identify email"),
}
SPOTIFY_SCOPE = "streaming user-read-email user-read-private user-modify-playback-state user-read-playback-state"

def enabled(settings):
    return [p for p in PROVIDERS if settings.get(f"oauth.{p}.enabled") == "1" and settings.get(f"oauth.{p}.client_id")
            and settings.get(f"oauth.{p}.client_secret")]

def _pkce():
    v = secrets.token_urlsafe(64)
    return v, base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()

def start_url(ctx, provider, redirect_uri, browser_id, spotify_user=None):
    """Returns authorize URL; state+verifier live server-side, bound to the browser's pre-session id."""
    state, (verifier, challenge) = secrets.token_urlsafe(24), _pkce()
    ctx.db.x("DELETE FROM oauth_states WHERE exp<?", (int(time.time()),))
    ctx.db.x("INSERT INTO oauth_states VALUES(?,?,?)", (state, json.dumps({"p": provider, "v": verifier, "b": browser_id, "u": spotify_user}), int(time.time()) + 600))
    if provider == "spotify":
        base, cid, scope = "https://accounts.spotify.com/authorize", ctx.settings.get("spotify.client_id"), SPOTIFY_SCOPE
    else:
        base, cid, scope = PROVIDERS[provider]["auth"], ctx.settings.get(f"oauth.{provider}.client_id"), PROVIDERS[provider]["scope"]
    q = dict(client_id=cid, response_type="code", redirect_uri=redirect_uri, scope=scope, state=state,
             code_challenge=challenge, code_challenge_method="S256")
    return base + "?" + urlencode(q)

def take_state(ctx, state, browser_id):
    row = ctx.db.one("SELECT data, exp FROM oauth_states WHERE state=?", (state,))
    ctx.db.x("DELETE FROM oauth_states WHERE state=?", (state,))      # single use
    if not row or row["exp"] < time.time(): return None
    d = json.loads(row["data"])
    return d if d["b"] == browser_id else None

def exchange(ctx, provider, code, verifier, redirect_uri):
    if provider == "spotify":
        cid, sec, url = ctx.settings.get("spotify.client_id"), ctx.settings.get("spotify.client_secret"), "https://accounts.spotify.com/api/token"
    else:
        cid, sec, url = ctx.settings.get(f"oauth.{provider}.client_id"), ctx.settings.get(f"oauth.{provider}.client_secret"), PROVIDERS[provider]["token"]
    r = requests.post(url, data=dict(grant_type="authorization_code", code=code, redirect_uri=redirect_uri, client_id=cid,
                                      client_secret=sec, code_verifier=verifier), headers={"Accept": "application/json"}, timeout=10)
    return r.json() if r.status_code == 200 else None

def profile(provider, access_token):
    """-> dict(sub, email, verified, name) or None. Only *verified* emails are ever trusted."""
    H = {"Authorization": "Bearer " + access_token, "Accept": "application/json", "User-Agent": "YourMusic"}
    P = PROVIDERS[provider]
    j = requests.get(P["info"], headers=H, timeout=10).json()
    if provider == "google":
        return dict(sub=str(j.get("sub")), email=j.get("email"), verified=bool(j.get("email_verified")), name=j.get("name") or "")
    if provider == "discord":
        return dict(sub=str(j.get("id")), email=j.get("email"), verified=bool(j.get("verified")), name=j.get("global_name") or j.get("username") or "")
    em = requests.get(P["emails"], headers=H, timeout=10).json()
    prim = next((e for e in em if isinstance(e, dict) and e.get("primary") and e.get("verified")), None)
    return dict(sub=str(j.get("id")), email=prim and prim["email"], verified=bool(prim), name=j.get("name") or j.get("login") or "")

def refresh_spotify(ctx, refresh_token):
    r = requests.post("https://accounts.spotify.com/api/token", data=dict(grant_type="refresh_token", refresh_token=refresh_token,
        client_id=ctx.settings.get("spotify.client_id"), client_secret=ctx.settings.get("spotify.client_secret")), timeout=10)
    return r.json() if r.status_code == 200 else None
