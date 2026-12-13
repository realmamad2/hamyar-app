"""Admin routes (x-admin-token guarded).

Note the casing quirks: admin endpoints return camelCase Prisma-shape fields
directly (userName, userEmail, createdAt, planType, durationDays, ...), unlike
the snake_case user-facing endpoints. This is intentional to match the original.
"""
from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from .. import constants, queries, security
from ..db import db_conn
from ..deps import require_admin
from ..errors import HttpError, parse_json_body

router = APIRouter(prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _raw_license(row) -> dict:
    return {
        "id": row["id"], "code": row["code"], "planType": row["planType"],
        "durationDays": row["durationDays"], "status": row["status"],
        "redeemedById": row["redeemedById"], "redeemedAt": security.iso(row["redeemedAt"]),
        "expiresAt": security.iso(row["expiresAt"]), "createdAt": security.iso(row["createdAt"]),
    }


@router.get("/licenses")
async def admin_licenses_list():
    with db_conn() as conn:
        rows = conn.execute('SELECT * FROM "License" ORDER BY "createdAt" DESC LIMIT 200').fetchall()
    return {"data": [_raw_license(r) for r in rows]}


@router.post("/licenses")
async def admin_licenses_create(request: Request):
    body = await parse_json_body(request)
    plan_type = body.get("planType")
    if plan_type not in constants.PLAN_TYPES:
        raise HttpError(422, "نوع پلن نامعتبر است.", {"planType": ["plan1/plan2/plan3/konkur"]})
    try:
        duration_days = max(1, min(365, int(body.get("durationDays") or 30)))
    except (TypeError, ValueError):
        duration_days = 30
    try:
        count = max(1, min(100, int(body.get("count") or 1)))
    except (TypeError, ValueError):
        count = 1

    codes: list[str] = []
    with db_conn() as conn:
        for _ in range(count):
            # generate a unique HAMYR-XXXX-XXXX-XXXX code
            while True:
                code = f"{constants.LICENSE_CODE_PREFIX}-{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}"
                if not conn.execute('SELECT 1 FROM "License" WHERE "code" = ?', (code,)).fetchone():
                    break
            conn.execute(
                'INSERT INTO "License" ("id","code","planType","durationDays","status","createdAt") '
                'VALUES (?,?,?,?,"unused",?)',
                (security.cuid(), code, plan_type, duration_days, security.iso_now()),
            )
            codes.append(code)
    return JSONResponse({"ok": True, "codes": codes}, status_code=201)


@router.get("/suggestions")
async def admin_suggestions_list():
    with db_conn() as conn:
        rows = conn.execute(
            'SELECT s.*, u."name" AS userName, u."email" AS userEmail '
            'FROM "Suggestion" s JOIN "User" u ON u."id" = s."userId" '
            'ORDER BY s."createdAt" DESC LIMIT 200',
        ).fetchall()
    return {"data": [
        {"id": r["id"], "text": r["text"], "userName": r["userName"],
         "userEmail": r["userEmail"], "createdAt": security.iso(r["createdAt"])}
        for r in rows
    ]}


@router.get("/verifications")
async def admin_verifications_list(request: Request):
    status = request.query_params.get("status") or "pending"
    with db_conn() as conn:
        if status == "all":
            rows = conn.execute(
                'SELECT v.*, u."name" AS userName, u."email" AS userEmail '
                'FROM "Verification" v JOIN "User" u ON u."id" = v."userId" '
                'ORDER BY v."submittedAt" DESC LIMIT 100',
            ).fetchall()
        else:
            rows = conn.execute(
                'SELECT v.*, u."name" AS userName, u."email" AS userEmail '
                'FROM "Verification" v JOIN "User" u ON u."id" = v."userId" '
                'WHERE v."status" = ? ORDER BY v."submittedAt" DESC LIMIT 100',
                (status,),
            ).fetchall()
    return {"data": [
        {"id": r["id"], "userId": r["userId"], "userName": r["userName"],
         "userEmail": r["userEmail"], "idCardImage": r["idCardImage"],
         "status": r["status"], "submittedAt": security.iso(r["submittedAt"])}
        for r in rows
    ]}


@router.post("/verifications/{verif_id}/approve")
async def admin_verifications_approve(verif_id: str):
    with db_conn() as conn:
        v = conn.execute('SELECT * FROM "Verification" WHERE "id" = ?', (verif_id,)).fetchone()
        if not v:
            raise HttpError(404, "درخواست احراز هویت پیدا نشد.")
        now = security.iso_now()
        conn.execute('UPDATE "Verification" SET "status"="approved", "reviewedAt"=? WHERE "id"=?', (now, verif_id))
        conn.execute('UPDATE "User" SET "verified"=1 WHERE "id"=?', (v["userId"],))
    return {"ok": True, "status": "approved"}


@router.post("/verifications/{verif_id}/reject")
async def admin_verifications_reject(verif_id: str):
    with db_conn() as conn:
        v = conn.execute('SELECT * FROM "Verification" WHERE "id" = ?', (verif_id,)).fetchone()
        if not v:
            raise HttpError(404, "درخواست احراز هویت پیدا نشد.")
        now = security.iso_now()
        conn.execute('UPDATE "Verification" SET "status"="rejected", "reviewedAt"=? WHERE "id"=?', (now, verif_id))
        conn.execute('UPDATE "User" SET "verified"=0 WHERE "id"=?', (v["userId"],))
    return {"ok": True, "status": "rejected"}
