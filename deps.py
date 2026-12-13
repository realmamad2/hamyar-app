"""FastAPI dependencies: session-based require_user and the admin-token guard."""
from __future__ import annotations

import os
import time
import datetime as _dt

from fastapi import Request

from . import queries, security
from .db import db_conn
from .errors import HttpError


def _load_session_user(request: Request) -> dict | None:
    token = request.cookies.get(security.SESSION_COOKIE)
    if not token:
        return None
    user_id = security.verify_session_token(token)
    if not user_id:
        return None
    with db_conn() as conn:
        return queries.fetch_user(conn, user_id)


def get_current_user(request: Request) -> dict | None:
    """Return the current user or None (used by GET /me — does NOT touch lastSeen)."""
    return _load_session_user(request)


def require_user(request: Request) -> dict:
    """Return the current user or raise 401; throttled-updates lastSeenAt."""
    enriched = _load_session_user(request)
    if enriched is None:
        raise HttpError(401, "ابتدا وارد شوید.")
    # Throttled last-seen update (max once per 30s), mirroring touchLastSeen.
    row = enriched["row"]
    try:
        last = _dt.datetime.fromisoformat(str(row["lastSeenAt"]).replace("Z", "+00:00")).timestamp() * 1000
    except Exception:
        last = 0.0
    if (time.time() * 1000) - last > 30 * 1000:
        try:
            with db_conn() as conn:
                conn.execute('UPDATE "User" SET "lastSeenAt" = ? WHERE "id" = ?', (security.iso_now(), row["id"]))
            enriched["row"]["lastSeenAt"] = security.iso_now()
        except Exception:
            pass
    return enriched


def require_admin(request: Request) -> bool:
    """Validate the x-admin-token header against ADMIN_TOKEN, else raise 401."""
    token = request.headers.get("x-admin-token")
    expected = os.environ.get("ADMIN_TOKEN") or "hamyar-admin-secret"
    if token != expected:
        raise HttpError(401, "دسترسی ادمین لازم است.")
    return True
