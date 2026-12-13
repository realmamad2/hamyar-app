"""Invitation routes: GET /invitations, POST /invitations/{id}/accept|reject."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from .. import queries, security
from ..db import db_conn
from ..deps import require_user
from ..errors import HttpError
from ..serializers import public_request_enriched, public_user

router = APIRouter(prefix="/api/v1/invitations", tags=["invitations"])


def _serialize_invitation(inv_enriched: dict) -> dict:
    inv = inv_enriched["row"]
    req = inv_enriched["request"]
    requester = inv_enriched["requester"]
    return {
        "id": inv["id"],
        "status": inv["status"],
        "message": inv["message"],
        "created_at": security.iso(inv["createdAt"]),
        "responded_at": security.iso(inv["respondedAt"]) if inv["respondedAt"] else None,
        "request": public_request_enriched(req),
        "requester": public_user(requester["row"], requester["reviews"], requester["plans"], requester["verification"]),
    }


@router.get("")
async def invitations_list(request: Request, user=Depends(require_user)):
    role = request.query_params.get("role") or "helper"
    status = request.query_params.get("status")
    if role == "requester":
        clause = '"requesterId" = ?'
    else:
        clause = '"helperId" = ?'
    params: list = [user["row"]["id"]]
    if status in ("pending", "accepted", "rejected"):
        clause += ' AND "status" = ?'
        params.append(status)
    with db_conn() as conn:
        rows = conn.execute(
            f'SELECT * FROM "HelpInvitation" WHERE {clause} ORDER BY "createdAt" DESC LIMIT 100',
            params,
        ).fetchall()
        enriched = [queries.fetch_invitation(conn, r["id"]) for r in rows]
    return {"data": [_serialize_invitation(e) for e in enriched]}


@router.post("/{inv_id}/accept")
async def invitation_accept(inv_id: str, user=Depends(require_user)):
    with db_conn() as conn:
        inv = queries.fetch_invitation(conn, inv_id)
        if not inv:
            raise HttpError(404, "درخواست پیدا نشد.")
        if inv["row"]["helperId"] != user["row"]["id"]:
            raise HttpError(403, "فقط همیار می‌تواند این درخواست را بپذیرد یا رد کند.")
        if inv["row"]["status"] != "pending":
            raise HttpError(409, "این درخواست قبلاً پاسخ داده شده است.")
        now = security.iso_now()
        conn.execute('UPDATE "HelpInvitation" SET "status"="accepted", "respondedAt"=? WHERE "id"=?', (now, inv_id))
        conn.execute('UPDATE "Request" SET "status"="in_progress", "helperId"=?, "updatedAt"=? WHERE "id"=?',
                     (user["row"]["id"], now, inv["row"]["requestId"]))
        queries.create_notification(
            conn, inv["row"]["requesterId"], "invite_accepted", "درخواست شما پذیرفته شد",
            f"{user['row']['name']} درخواست کمک شما را پذیرفت: «{inv['request']['row']['title']}»",
            inv["row"]["requestId"], inv_id,
        )
        inv = queries.fetch_invitation(conn, inv_id)
    return _serialize_invitation(inv)


@router.post("/{inv_id}/reject")
async def invitation_reject(inv_id: str, user=Depends(require_user)):
    with db_conn() as conn:
        inv = queries.fetch_invitation(conn, inv_id)
        if not inv:
            raise HttpError(404, "درخواست پیدا نشد.")
        if inv["row"]["helperId"] != user["row"]["id"]:
            raise HttpError(403, "فقط همیار می‌تواند این درخواست را بپذیرد یا رد کند.")
        if inv["row"]["status"] != "pending":
            raise HttpError(409, "این درخواست قبلاً پاسخ داده شده است.")
        now = security.iso_now()
        conn.execute('UPDATE "HelpInvitation" SET "status"="rejected", "respondedAt"=? WHERE "id"=?', (now, inv_id))
        queries.create_notification(
            conn, inv["row"]["requesterId"], "invite_rejected", "درخواست شما رد شد",
            f"{user['row']['name']} متأسفانه نتوانست درخواست کمک شما را بپذیرد: «{inv['request']['row']['title']}». می‌توانید از همیاران دیگر کمک بگیرید.",
            inv["row"]["requestId"], inv_id,
        )
        inv = queries.fetch_invitation(conn, inv_id)
    return _serialize_invitation(inv)
