"""Security primitives for Hamyar (FastAPI port).

Replicates src/lib/auth.ts exactly so that:

* passwords hashed by the original Node ``crypto.scryptSync`` can be verified
  here (and vice-versa) — the salt is the **UTF-8 bytes of the hex string**,
  matching Node's string-salt semantics;
* session tokens use the same ``<base64url(userId)>.<base64url(HMAC_SHA256)>``
  format and the same ``hamyar_session`` cookie name.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time

# scrypt parameters matching Node's crypto.scryptSync defaults (N=16384, r=8, p=1).
_SCRYPT_N = 16384
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 64
# Node's scryptSync caps memory at 32 MB by default; lift it to be safe.
_SCRYPT_MAXMEM = 64 * 1024 * 1024

SESSION_COOKIE = "hamyar_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 30  # 30 days


def get_secret() -> str:
    return os.environ.get("AUTH_SECRET") or "hamyar-dev-secret-change-me-in-production"


# ---- Password hashing (scrypt, salt stored as hex string, "salt:hash") ----
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16).hex()  # 32 hex chars
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),  # Node treats the hex string as the salt bytes
        n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN, maxmem=_SCRYPT_MAXMEM,
    )
    return f"{salt}:{derived.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt_str, hash_hex = stored.split(":", 1)
    except ValueError:
        return False
    test = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt_str.encode("utf-8"),
        n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN, maxmem=_SCRYPT_MAXMEM,
    ).hex()
    # timing-safe compare (constant time over equal-length hex strings)
    if len(hash_hex) != len(test):
        return False
    return hmac.compare_digest(hash_hex, test)


# ---- Session token (HMAC-SHA256 signed, base64url, no padding) ----
def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)


def create_session_token(user_id: str) -> str:
    payload = _b64url(user_id.encode("utf-8"))
    sig = _b64url(hmac.new(get_secret().encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest())
    return f"{payload}.{sig}"


def verify_session_token(token: str) -> str | None:
    parts = token.split(".")
    if len(parts) != 2:
        return None
    payload, sig = parts
    expected = _b64url(hmac.new(get_secret().encode("utf-8"), payload.encode("ascii"), hashlib.sha256).digest())
    if len(sig) != len(expected):
        return None
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        return _b64url_decode(payload).decode("utf-8")
    except Exception:
        return None


# ---- Cookie helpers (operate on a Starlette Response) ----
def set_session_cookie(response, user_id: str) -> None:
    token = create_session_token(user_id)
    response.set_cookie(
        SESSION_COOKIE, token,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=SESSION_MAX_AGE,
        secure=os.environ.get("NODE_ENV") == "production",
    )


def clear_session_cookie(response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


# ---- ID generator (cuid-compatible-ish, unique enough for SQLite PKs) ----
_BASE36 = "0123456789abcdefghijklmnopqrstuvwxyz"


def _to_base36(n: int) -> str:
    if n == 0:
        return "0"
    out = []
    while n > 0:
        out.append(_BASE36[n % 36])
        n //= 36
    return "".join(reversed(out))


# ---- Date helpers (ISO 8601 with milliseconds + Z, matching Date.toISOString) ----
def iso_now() -> str:
    import datetime as _dt
    t = _dt.datetime.now(_dt.timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def iso(value) -> str | None:
    import datetime as _dt
    if value is None or value == "":
        return None
    if isinstance(value, str):
        return value
    if isinstance(value, _dt.datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=_dt.timezone.utc)
        return value.strftime("%Y-%m-%dT%H:%M:%S.") + f"{value.microsecond // 1000:03d}Z"
    return str(value)


def cuid() -> str:
    """Generate a Prisma-cuid-style id: 'c' + base36(timestamp ms) + random base36."""
    t = _to_base36(int(time.time() * 1000))
    # 16 random base36 chars split into two chunks (mirrors cuid's randomness block)
    r1 = _to_base36(secrets.randbelow(36**8)).rjust(8, "0")
    r2 = _to_base36(secrets.randbelow(36**8)).rjust(8, "0")
    return f"c{t}{r1}{r2}"


# ---- Misc small utilities shared by routes ----
def is_https_url(value: str) -> bool:
    from urllib.parse import urlsplit
    try:
        u = urlsplit(value)
        return u.scheme == "https"
    except Exception:
        return False


def validate_email(email: str) -> bool:
    import re
    return re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email) is not None


def email_domain(email: str) -> str:
    return email.strip().lower().split("@", 1)[-1] if "@" in email else ""


def is_trusted_email_provider(email: str) -> bool:
    from .constants import TRUSTED_EMAIL_PROVIDERS
    return email_domain(email) in TRUSTED_EMAIL_PROVIDERS


def is_disposable_email(email: str) -> bool:
    from .constants import DISPOSABLE_DOMAINS
    return email_domain(email) in DISPOSABLE_DOMAINS


def to_persian_digits(value) -> str:
    fa = "۰۱۲۳۴۵۶۷۸۹"
    return "".join(fa[int(ch)] if ch.isdigit() else ch for ch in str(value))


def persian_relative_time(iso: str) -> str:
    import datetime as _dt
    now = time.time() * 1000
    try:
        then = _dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000
    except Exception:
        then = now
    diff = max(0, now - then)
    minutes = int(diff // 60000)
    if minutes < 1:
        return "همین حالا"
    if minutes < 60:
        return f"{to_persian_digits(minutes)} دقیقه پیش"
    hours = minutes // 60
    if hours < 24:
        return f"{to_persian_digits(hours)} ساعت پیش"
    days = hours // 24
    if days < 30:
        return f"{to_persian_digits(days)} روز پیش"
    months = days // 30
    if months < 12:
        return f"{to_persian_digits(months)} ماه پیش"
    return f"{to_persian_digits(months // 12)} سال پیش"
