import smtplib, threading
from email.message import EmailMessage
from . import config

def send(ctx, to: str, subject: str, body: str):
    """Fire-and-forget in a thread so response time never reveals whether an account exists."""
    def job():
        s = ctx.settings
        host = s.get("smtp.host")
        if not host:
            if config.DEV: print(f"[mail:dev] to={to} subject={subject}\n{body}\n", flush=True)
            else: ctx.db.audit("system", "mail.not_configured", "", subject)
            return
        try:
            m = EmailMessage(); m["To"], m["Subject"] = to, subject
            m["From"] = s.get("smtp.from") or s.get("smtp.user"); m.set_content(body)
            port = int(s.get("smtp.port") or 587)
            cls = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
            with cls(host, port, timeout=15) as c:
                if port != 465: c.starttls()
                if s.get("smtp.user"): c.login(s.get("smtp.user"), s.get("smtp.password"))
                c.send_message(m)
        except Exception as e:
            ctx.db.audit("system", "mail.failed", "", type(e).__name__)
    threading.Thread(target=job, daemon=True).start()
