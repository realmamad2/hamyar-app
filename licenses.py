"""License routes: POST /licenses/redeem."""
from __future__ import annotations

import datetime as _dt

from fastapi import APIRouter, Depends, Request

from .. import queries, security
from ..db import db_conn
from ..deps import require_user
from ..errors import HttpError, parse_json_body
from ..serializers import private_user

router = APIRouter(prefix="/api/v1/licenses", tags=["licenses"])


@router.post("/redeem")
async def license_redeem(request: Request, user=Depends(require_user)):
    body = await parse_json_body(request)
    code = (body.get("code") or "").strip().upper() if isinstance(body.get("code"), str) else ""
    if not code:
        raise HttpError(422, "کد لایسنس را وارد کنید.", {"code": ["کد الزامی است."]})
    with db_conn() as conn:
        lic = queries.fetch_license(conn, code)
        if not lic:
            raise HttpError(404, "کد لایسنس معتبر نیست.")
        if lic["status"] == "redeemed":
            raise HttpError(409, "این کد قبلاً استفاده شده است.")
        expires_at = _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(days=int(lic["durationDays"]))
        expires_iso = expires_at.strftime("%Y-%m-%dT%H:%M:%S.") + f"{expires_at.microsecond // 1000:03d}Z"
        now = security.iso_now()
        conn.execute(
            'UPDATE "License" SET "status"="redeemed", "redeemedById"=?, "redeemedAt"=?, "expiresAt"=? WHERE "id"=?',
            (user["row"]["id"], now, expires_iso, lic["id"]),
        )
        conn.execute(
            'INSERT INTO "UserPlan" ("id","userId","planType","expiresAt","licenseId","createdAt") VALUES (?,?,?,?,?,?)',
            (security.cuid(), user["row"]["id"], lic["planType"], expires_iso, lic["id"], now),
        )
        enriched = queries.fetch_user(conn, user["row"]["id"])
    return {
        "ok": True,
        "planType": lic["planType"],
        "expiresAt": expires_iso,
        "user": private_user(enriched["row"], enriched["reviews"], enriched["plans"], enriched["verification"]),
    }
