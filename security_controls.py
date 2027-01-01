"""Pure security helpers for FiHay's hosted pilot; no production credentials."""
import hmac
import secrets
from urllib.parse import unquote, urlsplit

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


def csrf_token(session):
    existing = session.get("csrf_token")
    if not isinstance(existing, str) or len(existing) < 32:
        existing = secrets.token_urlsafe(32)
        session["csrf_token"] = existing
    return existing


def valid_csrf(session, supplied):
    expected = session.get("csrf_token")
    return (isinstance(expected, str) and isinstance(supplied, str)
            and len(expected) >= 32 and len(supplied) == len(expected)
            and expected.isascii() and supplied.isascii() and hmac.compare_digest(expected, supplied))


def local_redirect(value):
    """Accept only a local absolute path; reject browser-normalised unsafe paths."""
    if not isinstance(value, str) or not value.startswith("/") or len(value) > 2048:
        return "/"
    decoded = unquote(value)
    if decoded.startswith("//") or "\\" in decoded or any(ord(c) < 32 or ord(c) == 127 for c in decoded):
        return "/"
    try:
        parts = urlsplit(decoded)
    except ValueError:
        return "/"
    return value if not parts.scheme and not parts.netloc else "/"


def matching_upload_signature(extension, content):
    """Basic file-format screening, not malware detection or full parsing."""
    extension = extension.lower()
    if extension in (".jpg", ".jpeg"):
        return content.startswith(b"\xff\xd8\xff")
    if extension == ".png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if extension == ".webp":
        return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    if extension == ".pdf":
        return content.startswith(b"%PDF-")
    return False


def can_manage_membership(actor, existing_role, requested_role=None):
    """Only an owner/platform admin can grant or modify elevated permissions."""
    ordinary = {"Field Officer", "Viewer"}
    known = ordinary | {"Owner", "Manager"}
    if existing_role is not None and existing_role not in known:
        return False
    if requested_role is not None and requested_role not in known:
        return False
    if actor in {"Owner", "Platform Admin"}:
        return True
    return (actor == "Manager" and existing_role in ordinary | {None}
            and requested_role in ordinary | {None})
