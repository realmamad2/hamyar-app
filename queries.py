"""Reusable SQLite fetch helpers that return enriched rows ready for serializers.

Each ``fetch_*`` function takes an open connection and returns either ``None``
or a dict with the base row plus the relations the serializer needs
(``reviews``/``plans``/``verification`` for users; ``owner``/``helper``
enriched dicts for requests). Keeping these in one place lets the routers stay
short and faithful to the original Prisma ``include`` semantics.
"""
from __future__ import annotations

import sqlite3
from typing import Any

from . import security
from .db import db_conn


def _enrich_user(conn: sqlite3.Connection, row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    user_id = row["id"]
    reviews = conn.execute('SELECT * FROM "Review" WHERE "toId" = ?', (user_id,)).fetchall()
    plans = conn.execute('SELECT * FROM "UserPlan" WHERE "userId" = ?', (user_id,)).fetchall()
    verif = conn.execute('SELECT * FROM "Verification" WHERE "userId" = ?', (user_id,)).fetchone()
    return {"row": dict(row), "reviews": reviews, "plans": plans, "verification": verif}


def fetch_user(conn: sqlite3.Connection, user_id: str) -> dict | None:
    row = conn.execute('SELECT * FROM "User" WHERE "id" = ?', (user_id,)).fetchone()
    return _enrich_user(conn, row)


def fetch_user_by_email(conn: sqlite3.Connection, email: str) -> dict | None:
    row = conn.execute('SELECT * FROM "User" WHERE "email" = ?', (email,)).fetchone()
    return _enrich_user(conn, row)


def _enrich_user_brief(conn: sqlite3.Connection, row: sqlite3.Row | None) -> dict | None:
    """Like _enrich_user but only loads reviews (enough for level/public_user)."""
    if row is None:
        return None
    reviews = conn.execute('SELECT * FROM "Review" WHERE "toId" = ?', (row["id"],)).fetchall()
    plans = conn.execute('SELECT * FROM "UserPlan" WHERE "userId" = ?', (row["id"],)).fetchall()
    verif = conn.execute('SELECT * FROM "Verification" WHERE "userId" = ?', (row["id"],)).fetchone()
    return {"row": dict(row), "reviews": reviews, "plans": plans, "verification": verif}


def fetch_request(conn: sqlite3.Connection, req_id: str) -> dict | None:
    row = conn.execute('SELECT * FROM "Request" WHERE "id" = ?', (req_id,)).fetchone()
    if row is None:
        return None
    owner = _enrich_user_brief(conn, conn.execute('SELECT * FROM "User" WHERE "id" = ?', (row["ownerId"],)).fetchone())
    helper = None
    if row["helperId"]:
        helper = _enrich_user_brief(conn, conn.execute('SELECT * FROM "User" WHERE "id" = ?', (row["helperId"],)).fetchone())
    return {"row": dict(row), "owner": owner, "helper": helper}


def fetch_message(conn: sqlite3.Connection, msg_id: str) -> dict | None:
    row = conn.execute('SELECT * FROM "Message" WHERE "id" = ?', (msg_id,)).fetchone()
    if row is None:
        return None
    from_row = conn.execute('SELECT "id", "name" FROM "User" WHERE "id" = ?', (row["fromId"],)).fetchone()
    return {"row": dict(row), "from": dict(from_row) if from_row else None}


def fetch_invitation(conn: sqlite3.Connection, inv_id: str) -> dict | None:
    row = conn.execute('SELECT * FROM "HelpInvitation" WHERE "id" = ?', (inv_id,)).fetchone()
    if row is None:
        return None
    req = fetch_request(conn, row["requestId"])
    requester = _enrich_user_brief(conn, conn.execute('SELECT * FROM "User" WHERE "id" = ?', (row["requesterId"],)).fetchone())
    helper = _enrich_user_brief(conn, conn.execute('SELECT * FROM "User" WHERE "id" = ?', (row["helperId"],)).fetchone())
    return {"row": dict(row), "request": req, "requester": requester, "helper": helper}


def fetch_review(conn: sqlite3.Connection, review_id: str) -> dict | None:
    row = conn.execute('SELECT * FROM "Review" WHERE "id" = ?', (review_id,)).fetchone()
    if row is None:
        return None
    return {"row": dict(row)}


def fetch_notification(conn: sqlite3.Connection, notif_id: str) -> dict | None:
    return conn.execute('SELECT * FROM "Notification" WHERE "id" = ?', (notif_id,)).fetchone()


def fetch_license(conn: sqlite3.Connection, code: str) -> sqlite3.Row | None:
    return conn.execute('SELECT * FROM "License" WHERE "code" = ?', (code,)).fetchone()


def create_notification(conn: sqlite3.Connection, user_id: str, ntype: str, title: str,
                        body: str | None, request_id: str | None = None, invitation_id: str | None = None) -> None:
    conn.execute(
        'INSERT INTO "Notification" ("id","userId","type","title","body","requestId","invitationId","read","createdAt") '
        'VALUES (?,?,?,?,?,?,?,0,?)',
        (security.cuid(), user_id, ntype, title, body, request_id, invitation_id, security.iso_now()),
    )
