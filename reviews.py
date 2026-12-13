"""Review routes: PATCH/DELETE /reviews/{id}."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from .. import security
from ..db import db_conn
from ..deps import require_user
from ..errors import HttpError, parse_json_body

router = APIRouter(prefix="/api/v1/reviews", tags=["reviews"])


@router.patch("/{review_id}")
async def review_update(review_id: str, request: Request, user=Depends(require_user)):
    body = await parse_json_body(request)
    with db_conn() as conn:
        review = conn.execute('SELECT * FROM "Review" WHERE "id" = ?', (review_id,)).fetchone()
        if not review:
            raise HttpError(404, "نظر پیدا نشد.")
        if review["fromId"] != user["row"]["id"]:
            raise HttpError(403, "فقط می‌توانید نظر خودتان را ویرایش کنید.")
        data: dict = {}
        if body.get("rating") is not None:
            import math
            try:
                rating = round(float(body["rating"]))
            except (TypeError, ValueError):
                rating = None
            if rating is None or not (1 <= rating <= 5) or math.isnan(float(body["rating"])):
                raise HttpError(422, "امتیاز باید بین ۱ تا ۵ باشد.", {"rating": ["امتیاز نامعتبر است."]})
            data["rating"] = rating
        if isinstance(body.get("comment"), str):
            c = body["comment"].strip()[:400]
            data["comment"] = c or None
        if data:
            cols = ", ".join(f'"{k}" = ?' for k in data)
            conn.execute(f'UPDATE "Review" SET {cols} WHERE "id" = ?', list(data.values()) + [review_id])
            review = conn.execute('SELECT * FROM "Review" WHERE "id" = ?', (review_id,)).fetchone()
    return {"ok": True, "rating": review["rating"], "comment": review["comment"]}


@router.delete("/{review_id}")
async def review_delete(review_id: str, user=Depends(require_user)):
    with db_conn() as conn:
        review = conn.execute('SELECT * FROM "Review" WHERE "id" = ?', (review_id,)).fetchone()
        if not review:
            raise HttpError(404, "نظر پیدا نشد.")
        if review["fromId"] != user["row"]["id"]:
            raise HttpError(403, "فقط می‌توانید نظر خودتان را حذف کنید.")
        conn.execute('DELETE FROM "Review" WHERE "id" = ?', (review_id,))
    return {"ok": True}
