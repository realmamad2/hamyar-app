"""Notification routes: GET/PATCH /notifications, PATCH /notifications/{id}/read."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from .. import security
from ..db import db_conn
from ..deps import require_user
from ..errors import HttpError

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


@router.get("")
async def notifications_list(request: Request, user=Depends(require_user)):
    unread = request.query_params.get("unread") == "1"
    clause = '"userId" = ?'
    params: list = [user["row"]["id"]]
    if unread:
        clause += ' AND "read" = 0'
    with db_conn() as conn:
        rows = conn.execute(
            f'SELECT * FROM "Notification" WHERE {clause} ORDER BY "createdAt" DESC LIMIT 50',
            params,
        ).fetchall()
    return {"data": [
        {
            "id": r["id"], "type": r["type"], "title": r["title"], "body": r["body"],
            "request_id": r["requestId"], "invitation_id": r["invitationId"],
            "read": bool(r["read"]), "created_at": security.iso(r["createdAt"]),
        }
        for r in rows
    ]}


@router.patch("")
async def notifications_read_all(user=Depends(require_user)):
    with db_conn() as conn:
        conn.execute('UPDATE "Notification" SET "read" = 1 WHERE "userId" = ? AND "read" = 0', (user["row"]["id"],))
    return {"ok": True}


@router.patch("/{notif_id}/read")
async def notification_read(notif_id: str, user=Depends(require_user)):
    with db_conn() as conn:
        n = conn.execute('SELECT * FROM "Notification" WHERE "id" = ?', (notif_id,)).fetchone()
        if not n:
            raise HttpError(404, "اعلان پیدا نشد.")
        if n["userId"] != user["row"]["id"]:
            raise HttpError(403, "دسترسی مجاز نیست.")
        conn.execute('UPDATE "Notification" SET "read" = 1 WHERE "id" = ?', (notif_id,))
    return {"ok": True, "read": True}
