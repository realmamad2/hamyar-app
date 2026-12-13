"""Suggestion routes: POST /suggestions."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from .. import security
from ..db import db_conn
from ..deps import require_user
from ..errors import HttpError, parse_json_body

router = APIRouter(prefix="/api/v1/suggestions", tags=["suggestions"])


@router.post("")
async def suggestion_create(request: Request, user=Depends(require_user)):
    body = await parse_json_body(request)
    text = body.get("text")
    if not isinstance(text, str):
        text = ""
    text = text.strip()
    if len(text) < 5:
        raise HttpError(422, "متن پیشنهاد خیلی کوتاه است.", {"text": ["دست‌کم ۵ نویسه."]})
    if len(text) > 1000:
        raise HttpError(422, "متن خیلی طولانی است.", {"text": ["حداکثر ۱۰۰۰ نویسه."]})
    with db_conn() as conn:
        sid = security.cuid()
        conn.execute(
            'INSERT INTO "Suggestion" ("id","userId","text","createdAt") VALUES (?,?,?,?)',
            (sid, user["row"]["id"], text, security.iso_now()),
        )
    return JSONResponse({"ok": True, "id": sid}, status_code=201)
