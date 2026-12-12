# MonoMusic — Python full-stack music web player

Backend: Python 3.11+ / Flask + gunicorn. Frontend: vanilla ES modules (no build step, no Node anywhere).
Data: SQLite (WAL) behind `ym/db.py`; cache + rate limits in memory, or Redis when `REDIS_URL` is set.

## Run (one command)
    python start.py

That single file installs missing packages, creates `.env` with a fresh 256-bit `APP_MASTER_KEY` (never overwrites an existing one),
creates the database, creates the first admin (prints the email, password and 2FA key **once**), prints your secret admin URL,
and starts gunicorn. Safe to run again at any time. Options: `--check` (setup only) and `--dev` (single-process dev server).
Optional env vars: `PUBLIC_BASE_URL`, `PORT`/`SERVER_PORT`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ADMIN_NAME`, `WORKERS`, `REDIS_URL`.
Pterodactyl: use a Python egg and set the startup command to `python start.py` (it reads the allocated port automatically).
BACK UP `.env` (the key) and `data/`: without the key, encrypted data cannot be read.

**Where the songs come from:** by default the app uses Deezer's free public API for search, artists, albums and covers. It needs no
key, so nothing to set up and no Spotify 403. Deezer gives 30-second previews, which play automatically. For full-length songs, add
a YouTube Data API key in the admin panel (or let users link Spotify Premium). To use Spotify as the catalog instead, set
"Song source" to `spotify` under Music catalog and fill in the Spotify keys. Use the "Test music catalog connection" button to check.

Open the admin URL, sign in (password + authenticator code), then fill in Spotify, YouTube, OAuth (Google/GitHub/Discord),
Stripe and SMTP under **Settings**. All values are AES-256-GCM encrypted in the database; secrets are write-only in the UI.
OAuth redirect URIs to register: `https://YOUR_DOMAIN/auth/<google|github|discord|spotify>/callback`.
Stripe webhook: `https://YOUR_DOMAIN/api/billing/webhook` (event `payment_intent.succeeded`).

## Admin login
Default admin: `admin@monomusic.local` (password set in `start.py`, override with `ADMIN_EMAIL` / `ADMIN_PASSWORD`). The first run prints a 2FA key once;
add it to an authenticator app. Lost it? `python start.py --reset-admin` re-applies the credentials and prints a new key. Change the default password after the first login.

## Security design
- Master key (64 hex) -> separate sub-keys. Emails, settings, tokens, payment refs encrypted with AES-256-GCM; AAD binds each value to its row. Email lookup uses a keyed blind index.
- Passwords: scrypt (N=2^15) + per-user salt + server pepper, breach check (HIBP k-anonymity, `HIBP_CHECK=1`), entropy/pattern policy, progressive account lockout, constant-time compare, dummy hash for unknown emails.
- Sessions: random opaque token (only its hash is stored), HttpOnly + SameSite + `__Host-` cookie, UA-bound, idle + absolute expiry, rotated on login, all revoked on password reset.
- CSRF token + Origin check on every state-changing request. Strict CSP (no inline script/style), HSTS, no-sniff, frame-ancestors none, Referrer-Policy no-referrer.
- Every library/playlist query is scoped to the session user; ids are random 128-bit; URL tampering returns 404.
- Rate limits: global, per route, per account; scanners hitting missing pages are auto-blocked. Host-header allowlist.
- Admin: secret path (random on first start or `ADMIN_PATH`), 404 for everyone else, role + password + TOTP, 30-minute step-up session, optional IP allowlist, audit log.
- Payments: the phone's wallet sheet (Google Pay / Apple Pay via Stripe) confirms on the device; card data never reaches this server. Price comes from the DB, the webhook signature is verified, grants are idempotent.
- Nothing sensitive in git: `.env`, `data/`, keys are git-ignored; there are no keys in the code.

## Tests
    python -m unittest tests.test_security -v      # 12 security tests
    python tests/ui_check.py                       # headless-browser walk-through with a fake catalog (needs playwright)
