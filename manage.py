#!/usr/bin/env python3
"""Admin CLI.  python manage.py genkey | create-admin | admin-path"""
import getpass, secrets, sys, time
from ym import security as sec

def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "genkey":
        print(secrets.token_hex(32)); return
    from ym import config
    from ym.app import create_app
    app = create_app(); c = app.ctx
    if cmd == "admin-path": print("/" + c.admin)
    elif cmd == "create-admin":
        email = input("Admin email: ").strip().lower(); name = input("Display name: ").strip() or "Admin"
        pw = getpass.getpass("Password (10+ chars): ")
        from ym.bootstrap import make_admin
        try: t = make_admin(c, email, name, pw)
        except ValueError as e: sys.exit("Weak password: " + str(e))
        print(f"\nAdmin ready. Panel: {config.BASE_URL}/{c.admin}\nAdd this to your authenticator app (shown once):\n  secret: {t}\n  otpauth://totp/YourMusic:{email}?secret={t}&issuer=YourMusic")
    else: print(__doc__)
main()
