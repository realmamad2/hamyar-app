"""Me routes: GET/PATCH /me, GET/POST /me/verify, GET /me/reviews-given."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from .. import constants, queries, security
from ..db import db_conn
from ..deps import get_current_user, require_user
from ..errors import HttpError, parse_json_body
from ..serializers import compute_level, private_user

router = APIRouter(prefix="/api/v1/me", tags=["me"])


@router.get("")
async def me_get(current=Depends(get_current_user)):
    if not current:
        raise HttpError(401, "ابتدا وارد شوید.")
    return {"user": private_user(current["row"], current["reviews"], current["plans"], current["verification"])}


@router.patch("")
async def me_patch(request: Request, user=Depends(require_user)):
    body = await parse_json_body(request)
    data: dict = {}
    if isinstance(body.get("name"), str):
        if len(body["name"].strip()) < 2:
            raise HttpError(422, "نام دست‌کم ۲ نویسه باشد.", {"name": ["نام کوتاه است."]})
        data["name"] = body["name"].strip()
    if isinstance(body.get("bio"), str):
        data["bio"] = body["bio"].strip()[:500]
    if isinstance(body.get("grade"), str):
        if body["grade"] not in constants.GRADES_SET:
            raise HttpError(422, "مقطع نامعتبر است.", {"grade": ["مقطع نامعتبر است."]})
        data["grade"] = body["grade"]
    if isinstance(body.get("skills"), list):
        valid = [s for s in body["skills"] if isinstance(s, str) and s in constants.SUBJECTS_SET]
        data["skills"] = "|".join(valid)
    if isinstance(body.get("can_ask"), bool):
        data["canAsk"] = 1 if body["can_ask"] else 0
    if isinstance(body.get("can_help"), bool):
        data["canHelp"] = 1 if body["can_help"] else 0
    if isinstance(body.get("avatar"), str):
        v = body["avatar"]
        if v and not v.startswith("data:image/"):
            raise HttpError(422, "آواتار نامعتبر است.", {"avatar": ["فقط تصویر مجاز است."]})
        if len(v) > 200_000:
            raise HttpError(422, "تصویر خیلی بزرگ است.", {"avatar": ["حجم تصویر را کمتر کنید."]})
        data["avatar"] = v or None
    if body.get("age") is not None:
        try:
            age = float(body["age"])
        except (TypeError, ValueError):
            age = float("nan")
        import math
        if math.isnan(age) or age < 5 or age > 120:
            raise HttpError(422, "سن نامعتبر است.", {"age": ["سن بین ۵ تا ۱۲۰ باشد."]})
        data["age"] = round(age)
    if isinstance(body.get("is_konkur_mentor"), bool):
        data["isKonkurMentor"] = 1 if body["is_konkur_mentor"] else 0

    with db_conn() as conn:
        if data:
            cols = ", ".join(f'"{k}" = ?' for k in data)
            params = list(data.values()) + [security.iso_now(), user["row"]["id"]]
            conn.execute(f'UPDATE "User" SET {cols}, "updatedAt" = ? WHERE "id" = ?', params)
            # mirror into the in-memory row
            for k, v in data.items():
                user["row"][k] = v
            user["row"]["updatedAt"] = security.iso_now()
            enriched = queries.fetch_user(conn, user["row"]["id"])
        else:
            enriched = user
    return {"user": private_user(enriched["row"], enriched["reviews"], enriched["plans"], enriched["verification"])}


# ---- /me/verify ----
@router.get("/verify")
async def verify_get(user=Depends(require_user)):
    with db_conn() as conn:
        v = conn.execute('SELECT * FROM "Verification" WHERE "userId" = ?', (user["row"]["id"],)).fetchone()
    return {"status": v["status"] if v else None, "submittedAt": security.iso(v["submittedAt"]) if v else None}


@router.post("/verify")
async def verify_post(request: Request, user=Depends(require_user)):
    if not user["row"]["canHelp"]:
        raise HttpError(403, "احراز هویت فقط برای همیارها است.")
    body = await parse_json_body(request)
    img = body.get("idCardImage")
    if not isinstance(img, str) or not img.strip() or not img.startswith("data:image/"):
        raise HttpError(422, "عکس کارت ملی الزامی است.", {"idCardImage": ["فقط تصویر مجاز است."]})
    if len(img) > 1_500_000:
        raise HttpError(422, "تصویر خیلی بزرگ است.", {"idCardImage": ["حجم را کمتر کنید."]})

    with db_conn() as conn:
        existing = conn.execute('SELECT * FROM "Verification" WHERE "userId" = ?', (user["row"]["id"],)).fetchone()
        if existing and existing["status"] == "pending":
            raise HttpError(409, "درخواست احراز هویت شما در حال بررسی است.")
        now = security.iso_now()
        if existing:
            conn.execute(
                'UPDATE "Verification" SET "idCardImage"=?, "status"="pending", "reviewedAt"=NULL, "submittedAt"=? WHERE "userId"=?',
                (img, now, user["row"]["id"]),
            )
        else:
            conn.execute(
                'INSERT INTO "Verification" ("id","userId","idCardImage","status","submittedAt") VALUES (?,?,?,"pending",?)',
                (security.cuid(), user["row"]["id"], img, now),
            )
    return {"ok": True, "status": "pending"}


# ---- /me/reviews-given ----
@router.get("/reviews-given")
async def reviews_given(user=Depends(require_user)):
    with db_conn() as conn:
        rows = conn.execute(
            'SELECT r.*, u."id" AS to_id, u."name" AS to_name, u."grade" AS to_grade '
            'FROM "Review" r JOIN "User" u ON u."id" = r."toId" '
            'WHERE r."fromId" = ? ORDER BY r."createdAt" DESC LIMIT 100',
            (user["row"]["id"],),
        ).fetchall()
        data = []
        for r in rows:
            # NOTE: faithful quirk — to.level_name is set to the helper's GRADE string.
            data.append({
                "id": r["id"],
                "rating": r["rating"],
                "comment": r["comment"],
                "created_at": security.iso(r["createdAt"]),
                "to": {"id": r["to_id"], "name": r["to_name"], "level_name": r["to_grade"] or ""},
            })
    return {"data": data}
