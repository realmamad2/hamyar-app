"""Message routes: GET/POST/DELETE /requests/{id}/messages.

POST supports two modes mirroring the original:
* multipart/form-data with a ``body`` field and/or a ``file`` field (validated
  against type/extension and size limits that scale with the user's plan);
* application/json with ``body`` and/or ``link`` (link must be https).
"""
from __future__ import annotations

import os
import time
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, Request, UploadFile
from fastapi.responses import JSONResponse

from .. import constants, queries, security
from ..db import db_conn
from ..deps import require_user
from ..errors import HttpError, parse_json_body
from ..serializers import public_message

router = APIRouter(prefix="/api/v1/requests", tags=["messages"])

UPLOAD_DIR = Path("public/uploads/messages")
UPLOAD_PUBLIC_PREFIX = "/uploads/messages"


def _ext_of(filename: str) -> str:
    base = os.path.basename(filename or "")
    if "." in base:
        return base.rsplit(".", 1)[-1].lower()
    return ""


@router.get("/{req_id}/messages")
async def messages_list(req_id: str, request: Request, user=Depends(require_user)):
    after = request.query_params.get("after")
    with db_conn() as conn:
        enriched = queries.fetch_request(conn, req_id)
        if not enriched:
            raise HttpError(404, "درخواست پیدا نشد.")
        if enriched["row"]["ownerId"] != user["row"]["id"] and enriched["row"]["helperId"] != user["row"]["id"]:
            raise HttpError(403, "گفتگو فقط برای درخواست‌دهنده و همیار باز است.")
        if after:
            rows = conn.execute(
                'SELECT m.*, u."id" AS from_id, u."name" AS from_name FROM "Message" m '
                'JOIN "User" u ON u."id" = m."fromId" '
                'WHERE m."requestId" = ? AND m."id" > ? ORDER BY m."createdAt" ASC LIMIT 200',
                (req_id, after),
            ).fetchall()
        else:
            rows = conn.execute(
                'SELECT m.*, u."id" AS from_id, u."name" AS from_name FROM "Message" m '
                'JOIN "User" u ON u."id" = m."fromId" '
                'WHERE m."requestId" = ? ORDER BY m."createdAt" ASC LIMIT 200',
                (req_id,),
            ).fetchall()
    return {"data": [public_message(dict(r), {"id": r["from_id"], "name": r["from_name"]}) for r in rows]}


@router.post("/{req_id}/messages")
async def messages_create(req_id: str, request: Request, user=Depends(require_user)):
    content_type = (request.headers.get("content-type") or "").lower()

    with db_conn() as conn:
        enriched = queries.fetch_request(conn, req_id)
        if not enriched:
            raise HttpError(404, "درخواست پیدا نشد.")
        if enriched["row"]["ownerId"] != user["row"]["id"] and enriched["row"]["helperId"] != user["row"]["id"]:
            raise HttpError(403, "گفتگو فقط برای درخواست‌دهنده و همیار باز است.")
        if enriched["row"]["status"] == "completed":
            raise HttpError(409, "این کار پایان یافته و گفتگو بسته است.")
        if enriched["row"]["blockedById"]:
            raise HttpError(403, "این گفتگو بلاک شده و پیام‌ها غیرفعال است.")
        plans = [p["planType"] for p in user["plans"]]
        if not ("plan1" in plans or "plan2" in plans or "plan3" in plans):
            raise HttpError(403, "برای چت به لایسنس فعال نیاز دارید.", {"plan": ["license_required"]})
        file_limit = constants.PLAN3_FILE_LIMIT if "plan3" in plans else constants.MAX_FILE_SIZE

        body_text: str | None = None
        link: str | None = None
        attachment_url: str | None = None
        attachment_name: str | None = None
        attachment_size: int | None = None

        if content_type.startswith("multipart/form-data"):
            try:
                form = await request.form()
            except Exception:
                raise HttpError(400, "درخواست نامعتبر است.")
            raw_body = form.get("body")
            body_text = raw_body.strip() if isinstance(raw_body, str) and raw_body.strip() else None
            upload = form.get("file")
            if not isinstance(upload, UploadFile):
                upload = None
            if body_text is None and upload is None:
                raise HttpError(422, "پیام خالی است.", {"body": ["متن یا فایل وارد کنید."]})
            if upload is not None:
                content = await upload.read()
                size = len(content)
                if size > file_limit:
                    if "plan3" in plans:
                        raise HttpError(413, "حجم فایل بیشتر از ۱۰۰ مگابایت است.", {"file": ["حداکثر ۱۰۰ مگابایت."]})
                    raise HttpError(
                        413,
                        "حجم فایل بیشتر از ۱۰ مگابایت است. برای ۱۰۰ مگابایت، لایسنس ویژه بگیرید.",
                        {"file": ["حداکثر ۱۰ مگابایت (با لایسنس ویژه ۱۰۰ مگابایت)."]},
                    )
                ctype = (upload.content_type or "").lower()
                ext = _ext_of(upload.filename or "")
                ok_by_type = ctype in constants.ALLOWED_FILE_TYPES
                ok_by_ext = ext in constants.ALLOWED_FILE_EXTS
                if not ok_by_type and not ok_by_ext:
                    raise HttpError(422, "نوع فایل مجاز نیست.", {"file": ["فقط تصویر، PDF، متن، اکسل، ورد یا ZIP."]})
                safe_ext = ext or "bin"
                filename = f"{int(time.time() * 1000)}-{secrets.token_hex(4)}.{safe_ext}"
                UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
                (UPLOAD_DIR / filename).write_bytes(content)
                attachment_url = f"{UPLOAD_PUBLIC_PREFIX}/{filename}"
                attachment_name = (upload.filename or "")[:120]
                attachment_size = size
        else:
            body = await parse_json_body(request)
            b = body.get("body")
            l = body.get("link")
            body_text = b.strip() if isinstance(b, str) and b.strip() else None
            link = l.strip() if isinstance(l, str) and l.strip() else None
            if body_text is None and link is None:
                raise HttpError(422, "پیام خالی است.", {"body": ["متن یا لینک وارد کنید."]})
            if link and not security.is_https_url(link):
                raise HttpError(422, "لینک باید با https شروع شود.", {"link": ["فقط لینک‌های https مجازند."]})

        msg_id = security.cuid()
        now = security.iso_now()
        conn.execute(
            'INSERT INTO "Message" ("id","requestId","fromId","body","link",'
            '"attachmentUrl","attachmentName","attachmentSize","createdAt") '
            'VALUES (?,?,?,?,?,?,?,?,?)',
            (msg_id, req_id, user["row"]["id"], body_text, link,
             attachment_url, attachment_name, attachment_size, now),
        )
        msg = queries.fetch_message(conn, msg_id)
    return JSONResponse(public_message(msg["row"], msg["from"]), status_code=201)


@router.delete("/{req_id}/messages")
async def messages_clear(req_id: str, user=Depends(require_user)):
    with db_conn() as conn:
        enriched = queries.fetch_request(conn, req_id)
        if not enriched:
            raise HttpError(404, "درخواست پیدا نشد.")
        if enriched["row"]["ownerId"] != user["row"]["id"] and enriched["row"]["helperId"] != user["row"]["id"]:
            raise HttpError(403, "فقط طرفین گفتگو می‌توانند آن را پاک کنند.")
        conn.execute('DELETE FROM "Message" WHERE "requestId" = ?', (req_id,))
    return {"ok": True, "cleared": True}
