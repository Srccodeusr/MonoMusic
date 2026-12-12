"""Boots the app with a FAKE Spotify catalog (no network/keys) and drives it in headless Chromium (mobile + desktop)."""
import os, sys, tempfile, threading, time
d = tempfile.mkdtemp()
os.environ.update(YM_ENV="dev", DATA_DIR=d, DATABASE_PATH=d + "/u.db", APP_MASTER_KEY="cd" * 32, ADMIN_PATH="c-uitest", PUBLIC_BASE_URL="http://localhost:8765", ALLOWED_HOSTS="localhost")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ym import spotify as S, security as sec
from ym.app import create_app
from ym.bootstrap import make_admin
NAMES = ["Midnight Drive", "Golden Hour", "Neon Rain", "Paper Planes", "Slow Burn", "Echoes", "Daydream", "Afterglow", "Static", "Wildfire", "Lowlight", "Parade"]
def fake_get(self, path, params=None, ttl=600):
    def t(i, art="Demo Artist"):
        tid = (f"T{i:03d}" + "x" * 22)[:22]
        return {"id": tid, "name": NAMES[i % 12] + f" {i}", "artists": [{"id": "a" * 22, "name": art}], "duration_ms": 180000 + i * 1000, "explicit": i % 5 == 0, "uri": "spotify:track:" + tid,
                "album": {"id": "b" * 22, "name": "Demo Album", "images": [], "release_date": "2024-01-01"}}
    if path == "/search":
        n = int((params or {}).get("limit", 10)); q = (params or {}).get("q", "Demo")
        return {"tracks": {"items": [t(i) for i in range(n)]}, "artists": {"items": [{"id": "a" * 22, "name": q[:20], "images": []}]},
                "albums": {"items": [{"id": "b" * 22, "name": "Demo Album", "artists": [{"name": "Demo Artist"}], "images": []}]}, "playlists": {"items": []}}
    if path.startswith("/tracks/"): return t(int(path[9:12]) if path[8] == "T" else 1)
    if path.startswith("/artists/") and path.endswith("/albums"): return {"items": [{"id": "b" * 22, "name": "Demo Album", "release_date": "2024-01-01", "images": []}]}
    if path.startswith("/artists/"): return {"id": "a" * 22, "name": "Demo Artist", "images": [], "followers": {"total": 12345}}
    if path.startswith("/albums/"): return {"id": "b" * 22, "name": "Demo Album", "artists": [{"name": "Demo Artist"}], "images": [], "release_date": "2024-01-01", "tracks": {"items": [t(i) for i in range(5)]}}
    return {"items": []}
S.Spotify.get = fake_get; S.Spotify.configured = lambda self: True
app = create_app(); ctx = app.ctx
ADMIN_TOTP = make_admin(ctx, "admin@monomusic.local", "Admin", "MonoMusicSystem")
ctx.settings.set("catalog.provider", "spotify")     # this harness fakes the Spotify catalog (the default catalog is Deezer; see tests/test_deezer.py)
ctx.db.x("INSERT INTO ads(id,title,audio_url,image_url,click_url,weight,active) VALUES('ad1','Visa','','','https://example.com',1,1)")
from werkzeug.serving import make_server
srv = make_server("localhost", 8765, app, threaded=True); threading.Thread(target=srv.serve_forever, daemon=True).start()
from playwright.sync_api import sync_playwright
out = "/home/claude/shots"; os.makedirs(out, exist_ok=True); U = "http://localhost:8765"
MOBILE = dict(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
with sync_playwright() as p:
    b = p.chromium.launch(); ctxm = b.new_context(**MOBILE); pg = ctxm.new_page(); errs = []
    pg.on("console", lambda m: m.type == "error" and "404" not in m.text and errs.append(m.text)); pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
    pg.goto(U + "/register"); pg.fill("#name", "Demo User"); pg.fill("#email", "demo@example.com"); pg.fill("#password", "Tr0ub4dor&3-horse-staple"); pg.wait_for_timeout(400); pg.screenshot(path=f"{out}/m1_register.png")
    pg.click("button[type=submit]"); pg.wait_for_selector(".onb"); pg.click("button.chip:has-text('English')"); pg.screenshot(path=f"{out}/m2_onb1.png"); pg.click("text=Next"); pg.wait_for_selector(".bub button"); pg.wait_for_timeout(300); pg.click(".bub button >> nth=0"); pg.click(".bub button >> nth=2"); pg.screenshot(path=f"{out}/m3_onb2.png"); pg.click("text=Done")
    pg.wait_for_selector(".shelf .sc"); pg.wait_for_timeout(500); pg.screenshot(path=f"{out}/m4_home.png")
    # --- remembering: reload must NOT show onboarding and must stay signed in
    pg.reload(); pg.wait_for_selector(".shelf .sc"); print("onboarding repeats after reload:", pg.locator(".onb").count() > 0)
    # --- remembering: new browser context with a DIFFERENT user agent but the same cookie jar (old code logged you out here)
    c2 = b.new_context(**MOBILE, user_agent="Mozilla/5.0 (X11; Linux x86_64) Desktop Site Mode"); c2.add_cookies(ctxm.cookies()); p2 = c2.new_page(); p2.goto(U + "/"); p2.wait_for_timeout(1500)
    print("still signed in with a different user-agent:", p2.locator(".shelf .sc").count() > 0); c2.close()
    pg.click(".shelf .sc >> nth=0"); pg.wait_for_selector(".mini:not([hidden])"); pg.wait_for_timeout(500); pg.screenshot(path=f"{out}/m5_mini.png")
    pg.click(".mini .t"); pg.wait_for_selector(".nowfs.open"); pg.wait_for_timeout(700); pg.screenshot(path=f"{out}/m6_now.png"); pg.click(".nowfs .top .ibtn >> nth=0"); pg.wait_for_timeout(400)
    pg.click(".bottomnav a >> nth=1"); pg.wait_for_selector(".cat"); pg.screenshot(path=f"{out}/m7_search.png")
    pg.fill(".main .sbar input", "demo"); pg.wait_for_selector(".sug button"); pg.keyboard.press("Enter"); pg.wait_for_selector(".main .row"); pg.screenshot(path=f"{out}/m8_results.png")
    pg.click(".main .row .like >> nth=0"); pg.wait_for_timeout(300)
    pg.click(".bottomnav a >> nth=2"); pg.wait_for_selector(".main .row"); pg.screenshot(path=f"{out}/m9_library.png")
    pg.click(".bottomnav button:has-text('Create')"); pg.click(".sheet .it"); pg.fill(".sheet input", "Gym Mix"); pg.click("text=Create >> nth=-1"); pg.wait_for_selector(".hero"); pg.screenshot(path=f"{out}/m10_playlist.png")
    pg.goto(U + "/#/account"); pg.wait_for_selector(".plancard"); pg.screenshot(path=f"{out}/m11_account.png", full_page=True)
    pg.goto(U + "/#/settings"); pg.wait_for_selector(".presets"); pg.screenshot(path=f"{out}/m12_settings.png")
    pg.goto(U + "/#/premium"); pg.wait_for_selector(".plan"); pg.screenshot(path=f"{out}/m13_premium.png")
    pg.click("body >> text=Back", timeout=2000) if False else None
    # --- desktop
    dctx = b.new_context(viewport={"width": 1366, "height": 800}); dctx.add_cookies(ctxm.cookies()); dp = dctx.new_page(); dp.on("pageerror", lambda e: errs.append("DESKTOP PAGEERROR " + str(e)))
    dp.goto(U + "/"); dp.wait_for_selector(".shelf .sc"); dp.click(".shelf .sc >> nth=1"); dp.wait_for_timeout(700); dp.screenshot(path=f"{out}/d1_home.png")
    dp.goto(U + "/#/liked"); dp.wait_for_selector(".main .row"); dp.wait_for_timeout(300); dp.screenshot(path=f"{out}/d2_liked.png")
    dp.click(".topbar button[aria-label=Account]"); dp.wait_for_selector(".drawer .pn"); dp.screenshot(path=f"{out}/d3_menu.png"); dp.keyboard.press("Escape"); dp.mouse.click(5, 400)
    ap = b.new_page(viewport={"width": 1366, "height": 800}); ap.on("pageerror", lambda e: errs.append("ADMIN PAGEERROR " + str(e)))
    ap.goto(U + "/c-uitest"); ap.fill("input[name=email]", "admin@monomusic.local"); ap.fill("input[name=password]", "MonoMusicSystem"); ap.fill("input[name=totp]", sec.totp_at(ADMIN_TOTP, time.time())); ap.screenshot(path=f"{out}/a1_login.png"); ap.click("button.btn.solid")
    ap.wait_for_selector(".stat"); ap.wait_for_timeout(400); ap.screenshot(path=f"{out}/a2_dash.png"); ap.click(".nav[data-p=Users]"); ap.wait_for_selector("table"); ap.click(".nav[data-p='Login providers']"); ap.wait_for_selector(".card input"); ap.screenshot(path=f"{out}/a3_settings.png")
    am = b.new_context(**MOBILE); am.add_cookies(ap.context.cookies()); amp = am.new_page(); amp.goto(U + "/c-uitest"); amp.wait_for_selector(".stat"); amp.click(".top button"); amp.wait_for_timeout(300); amp.screenshot(path=f"{out}/a4_mobile.png")
    ep = ctxm.new_page(); ep.goto(U + "/nope-nope"); ep.screenshot(path=f"{out}/m14_404.png")
    print("JS errors:", errs or "none"); b.close()
srv.shutdown()
