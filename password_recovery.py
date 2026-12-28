"""Password recovery helpers. Tokens are bearer secrets; persist only their SHA-256 digests."""
from __future__ import annotations

import hashlib
import hmac
import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlsplit


def token_digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def credential_version(password_hash: str) -> str:
    return token_digest(password_hash)


def session_stamp(password_hash: str) -> str:
    key = os.getenv("SECRET_KEY", "change-this-secret-before-production").encode("utf-8")
    return hmac.new(key, ("fihay-session:" + password_hash).encode("utf-8"), hashlib.sha256).hexdigest()


def mail_configured() -> bool:
    return bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM")
                and (not os.getenv("SMTP_USER") or os.getenv("SMTP_PASSWORD")))


def recovery_url(token: str) -> str:
    # Never build a recovery link from a request's Host header.
    base = os.getenv("PUBLIC_BASE_URL", "https://fihay-frms.onrender.com").rstrip("/")
    parsed = urlsplit(base)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path:
        raise ValueError("PUBLIC_BASE_URL must be an HTTPS origin")
    return f"{base}/reset-password#{token}"


def send_email(to: str, subject: str, body: str) -> None:
    if not mail_configured():
        return
    message = EmailMessage()
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    host = os.environ["SMTP_HOST"]
    security = os.getenv("SMTP_SECURITY", "starttls").lower()
    port = int(os.getenv("SMTP_PORT", "465" if security == "ssl" else "587"))
    context = ssl.create_default_context()
    if security == "ssl":
        connection = smtplib.SMTP_SSL(host, port, timeout=12, context=context)
    elif security == "starttls":
        connection = smtplib.SMTP(host, port, timeout=12)
    else:
        raise ValueError("SMTP_SECURITY must be starttls or ssl")
    with connection as server:
        if security == "starttls":
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
        if os.getenv("SMTP_USER"):
            server.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        server.send_message(message)
