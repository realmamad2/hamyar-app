"""Request routes: list/create/detail/update/delete + state transitions.

Port of src/app/api/v1/requests/route.ts, [id]/route.ts, [id]/accept,
[id]/complete, [id]/block, [id]/unblock, [id]/session.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from .. import constants, queries, security
from ..db import db_conn
from ..deps import require_user
from ..errors import HttpError, parse_json_body
from ..serializers import public_request_enriched, compute_level, has_plan

router = APIRouter(prefix="/api/v1/requests", tags=["requests"])

PAGE_SIZE = 10


@router.get("")
async def requests_list(request: Request, user=Depends(require_user)):
    status = request.query_params.get("status")
    category = request.query_params.get("category")
    featured = request.query_params.get("featured")
    mine = request.query_params.get("mine") == "1"
    q = (request.query_params.get("q") or "").strip()
    try:
        page = max(1, int(request.query_params.get("page") or "1"))
    except (TypeError, ValueError):
        page = 1

    clauses: list[str] = []
    params: list = []
    if status in constants.VALID_STATUSES:
        clauses.append('"status" = ?'); params.append(status)
    if category in constants.SUBJECTS_SET:
        clauses.append('"category" = ?'); params.append(category)
    if featured in ("1", "true"):
        clauses.append('"featured" = 1')
    if q:
        like = f"%{q}%"
        clauses.append('("title" LIKE ? OR "description" LIKE ?)'); params += [like, like]
    if mine:
        clauses.append('"ownerId" = ?'); params.append(user["row"]["id"])
    else:
        clauses.append('("isListed" = 1 OR "ownerId" = ?)'); params.append(user["row"]["id"])

    where = " AND ".join(clauses) if clauses else "1=1"
    with db_conn() as conn:
        total = conn.execute(f'SELECT COUNT(*) FROM "Request" WHERE {where}', params).fetchone()[0]
        rows = conn.execute(
            f'SELECT * FROM "Request" WHERE {where} ORDER BY "featured" DESC, "createdAt" DESC LIMIT ? OFFSET ?',
            params + [PAGE_SIZE, (page - 1) * PAGE_SIZE],
        ).fetchall()
        enriched = [queries.fetch_request(conn, r["id"]) for r in rows]
    last_page = max(1, -(-total // PAGE_SIZE))
    return {
        "data": [public_request_enriched(e) for e in enriched],
        "current_page": page, "last_page": last_page, "total": total,
    }


@router.post("")
async def requests_create(request: Request, user=Depends(require_user)):
    body = await parse_json_body(request)
    title = (body.get("title") or "").strip() if isinstance(body.get("title"), str) else ""
    description = (body.get("description") or "").strip() if isinstance(body.get("description"), str) else ""
    category = (body.get("category") or "").strip() if isinstance(body.get("category"), str) else ""
    cost_type = "paid" if body.get("cost_type") == "paid" else "free"
    is_listed = body.get("is_listed") is not False
    featured = body.get("featured") is True

    errors: dict[str, list[str]] = {}
    if len(title) < 5:
        errors["title"] = ["عنوان دست‌کم ۵ نویسه باشد."]
    if len(description) < 10:
        errors["description"] = ["توضیح دست‌کم ۱۰ نویسه باشد."]
    if category not in constants.SUBJECTS_SET:
        errors["category"] = ["موضوع را از فهرست انتخاب کنید."]
    if errors:
        raise HttpError(422, "اطلاعات ناقص است.", errors)

    if not user["row"]["canAsk"]:
        raise HttpError(403, "درخواست‌کردن برای شما غیرفعال است. از بخش «من» فعال کنید.")
    plans = [p["planType"] for p in user["plans"]]
    if "plan1" not in plans and "plan3" not in plans:
        raise HttpError(403, "برای ثبت درخواست به لایسنس پایه یا ویژه نیاز دارید.", {"plan": ["license_required"]})
    if category == "کنکور" and "konkur" not in plans:
        raise HttpError(403, "برای ثبت درخواست کنکور به لایسنس کنکور نیاز دارید.", {"plan": ["license_required"]})
    if "plan3" not in plans:
        with db_conn() as conn:
            active = conn.execute(
                'SELECT COUNT(*) FROM "Request" WHERE "ownerId"=? AND "status" IN ("open","in_progress")',
                (user["row"]["id"],),
            ).fetchone()[0]
        if active >= constants.PLAN1_REQUEST_LIMIT:
            raise HttpError(
                403,
                f"سقف درخواست‌های فعال ({constants.PLAN1_REQUEST_LIMIT}) پر شده است. برای درخواست نامحدود، لایسنس ویژه بگیرید.",
                {"plan": ["limit_reached"]},
            )

    now = security.iso_now()
    req_id = security.cuid()
    with db_conn() as conn:
        conn.execute(
            'INSERT INTO "Request" ("id","title","description","category","costType","status","ownerId",'
            '"isListed","featured","createdAt","updatedAt") VALUES (?,?,?,?,?,"open",?,?,?,?,?)',
            (req_id, title, description, category, cost_type, user["row"]["id"],
             1 if is_listed else 0, 1 if featured else 0, now, now),
        )
        enriched = queries.fetch_request(conn, req_id)
    return JSONResponse(public_request_enriched(enriched), status_code=201)


@router.get("/{req_id}")
async def request_detail(req_id: str, user=Depends(require_user)):
    with db_conn() as conn:
        enriched = queries.fetch_request(conn, req_id)
    if not enriched:
        raise HttpError(404, "درخواست پیدا نشد.")
    return public_request_enriched(enriched)


@router.patch("/{req_id}")
async def request_update(req_id: str, request: Request, user=Depends(require_user)):
    with db_conn() as conn:
        enriched = queries.fetch_request(conn, req_id)
        if not enriched:
            raise HttpError(404, "درخواست پیدا نشد.")
        if enriched["row"]["ownerId"] != user["row"]["id"]:
            raise HttpError(403, "فقط سازنده‌ی درخواست می‌تواند آن را ویرایش کند.")
        if enriched["row"]["status"] == "completed":
            raise HttpError(409, "درخواست‌های تمام‌شده قابل ویرایش نیستند.")
        body = await parse_json_body(request)
        data: dict = {}
        errors: dict[str, list[str]] = {}
        if isinstance(body.get("title"), str):
            t = body["title"].strip()
            if len(t) < 5:
                errors["title"] = ["عنوان دست‌کم ۵ نویسه باشد."]
            else:
                data["title"] = t
        if isinstance(body.get("description"), str):
            d = body["description"].strip()
            if len(d) < 10:
                errors["description"] = ["توضیح دست‌کم ۱۰ نویسه باشد."]
            else:
                data["description"] = d
        if isinstance(body.get("category"), str):
            if body["category"] not in constants.SUBJECTS_SET:
                errors["category"] = ["موضوع نامعتبر است."]
            else:
                data["category"] = body["category"]
        if body.get("cost_type") is not None:
            data["costType"] = "paid" if body.get("cost_type") == "paid" else "free"
        if isinstance(body.get("is_listed"), bool):
            data["isListed"] = 1 if body["is_listed"] else 0
        if isinstance(body.get("featured"), bool):
            data["featured"] = 1 if body["featured"] else 0
        if errors:
            raise HttpError(422, "اطلاعات ناقص است.", errors)
        if data:
            cols = ", ".join(f'"{k}" = ?' for k in data)
            conn.execute(f'UPDATE "Request" SET {cols}, "updatedAt"=? WHERE "id"=?',
                         list(data.values()) + [security.iso_now(), req_id])
        enriched = queries.fetch_request(conn, req_id)
    return public_request_enriched(enriched)


@router.delete("/{req_id}")
async def request_delete(req_id: str, user=Depends(require_user)):
    with db_conn() as conn:
        enriched = queries.fetch_request(conn, req_id)
        if not enriched:
            raise HttpError(404, "درخواست پیدا نشد.")
        if enriched["row"]["ownerId"] != user["row"]["id"]:
            raise HttpError(403, "فقط سازنده‌ی درخواست می‌تواند آن را حذف کند.")
        conn.execute('DELETE FROM "Request" WHERE "id" = ?', (req_id,))
    return {"ok": True}


@router.post("/{req_id}/accept")
async def request_accept(req_id: str, user=Depends(require_user)):
    with db_conn() as conn:
        enriched = queries.fetch_request(conn, req_id)
        if not enriched:
            raise HttpError(404, "درخواست پیدا نشد.")
        if not user["row"]["canHelp"]:
            raise HttpError(403, "برای همیار شدن، گزینه‌ی «کمک به دیگران» را در پروفایل فعال کنید.")
        if enriched["row"]["ownerId"] == user["row"]["id"]:
            raise HttpError(403, "نمی‌توانید درخواست خودتان را بپذیرید.")
        if enriched["row"]["status"] != "open":
            raise HttpError(409, "این درخواست دیگر باز نیست.")
        level = compute_level(user["reviews"])["level"]
        if enriched["row"]["costType"] == "paid" and level < 2:
            raise HttpError(403, "برای پذیرفتن درخواست‌های هزینه‌دار، باید سطح همیار (۲) یا بالاتر باشید.")
        plans = [p["planType"] for p in user["plans"]]
        if "plan2" not in plans and "plan3" not in plans:
            raise HttpError(403, "برای پذیرفتن درخواست به لایسنس همیار نیاز دارید.", {"plan": ["license_required"]})
        if enriched["row"]["category"] == "کنکور" and "konkur" not in plans:
            raise HttpError(403, "برای پذیرفتن درخواست کنکور به لایسنس کنکور نیاز دارید.", {"plan": ["license_required"]})
        if "plan3" not in plans:
            active = conn.execute(
                'SELECT COUNT(*) FROM "Request" WHERE "helperId"=? AND "status"="in_progress"',
                (user["row"]["id"],),
            ).fetchone()[0]
            if active >= constants.PLAN2_ACCEPT_LIMIT:
                raise HttpError(
                    403,
                    f"سقف درخواست‌های پذیرفته‌شده ({constants.PLAN2_ACCEPT_LIMIT}) پر شده است. برای نامحدود، لایسنس ویژه بگیرید.",
                    {"plan": ["limit_reached"]},
                )
        conn.execute(
            'UPDATE "Request" SET "status"="in_progress", "helperId"=?, "updatedAt"=? WHERE "id"=?',
            (user["row"]["id"], security.iso_now(), req_id),
        )
        enriched = queries.fetch_request(conn, req_id)
    return public_request_enriched(enriched)


@router.post("/{req_id}/complete")
async def request_complete(req_id: str, request: Request, user=Depends(require_user)):
    from ..errors import parse_json_or_empty
    body = await parse_json_or_empty(request)
    with db_conn() as conn:
        enriched = queries.fetch_request(conn, req_id)
        if not enriched:
            raise HttpError(404, "درخواست پیدا نشد.")
        if enriched["row"]["ownerId"] != user["row"]["id"]:
            raise HttpError(403, "تنها درخواست‌دهنده می‌تواند کار را پایان دهد.")
        if not enriched["row"]["helperId"]:
            raise HttpError(403, "هنوز همیاری این درخواست را نپذیرفته است.")

        raw_rating = None if body.get("rating") is None else round(float(body["rating"]))
        want_review = raw_rating is not None and 1 <= raw_rating <= 5
        if raw_rating is not None and not want_review:
            raise HttpError(422, "امتیاز باید بین ۱ تا ۵ باشد.", {"rating": ["امتیاز نامعتبر است."]})

        comment = (body.get("comment") or "").strip() if isinstance(body.get("comment"), str) else None
        if not comment:
            comment = None

        already = conn.execute('SELECT 1 FROM "Review" WHERE "requestId"=?', (req_id,)).fetchone()
        if want_review and not already:
            conn.execute(
                'INSERT INTO "Review" ("id","requestId","fromId","toId","rating","comment","createdAt") '
                'VALUES (?,?,?,?,?,?,?)',
                (security.cuid(), req_id, user["row"]["id"], enriched["row"]["helperId"],
                 raw_rating, comment, security.iso_now()),
            )
        conn.execute(
            'UPDATE "Request" SET "status"="completed", "updatedAt"=? WHERE "id"=?',
            (security.iso_now(), req_id),
        )
        enriched = queries.fetch_request(conn, req_id)
    return public_request_enriched(enriched)


@router.post("/{req_id}/block")
async def request_block(req_id: str, user=Depends(require_user)):
    with db_conn() as conn:
        enriched = queries.fetch_request(conn, req_id)
        if not enriched:
            raise HttpError(404, "درخواست پیدا نشد.")
        if enriched["row"]["ownerId"] != user["row"]["id"] and enriched["row"]["helperId"] != user["row"]["id"]:
            raise HttpError(403, "فقط طرفین گفتگو می‌توانند آن را بلاک کنند.")
        if enriched["row"]["blockedById"]:
            raise HttpError(409, "این گفتگو قبلاً بلاک شده است.")
        conn.execute('UPDATE "Request" SET "blockedById"=?, "updatedAt"=? WHERE "id"=?',
                     (user["row"]["id"], security.iso_now(), req_id))
        enriched = queries.fetch_request(conn, req_id)
    return public_request_enriched(enriched)


@router.post("/{req_id}/unblock")
async def request_unblock(req_id: str, user=Depends(require_user)):
    with db_conn() as conn:
        enriched = queries.fetch_request(conn, req_id)
        if not enriched:
            raise HttpError(404, "درخواست پیدا نشد.")
        if enriched["row"]["ownerId"] != user["row"]["id"] and enriched["row"]["helperId"] != user["row"]["id"]:
            raise HttpError(403, "فقط طرفین گفتگو می‌توانند آن را از بلاک دربیاورند.")
        if not enriched["row"]["blockedById"]:
            raise HttpError(409, "این گفتگو بلاک نیست.")
        conn.execute('UPDATE "Request" SET "blockedById"=NULL, "updatedAt"=? WHERE "id"=?',
                     (security.iso_now(), req_id))
        enriched = queries.fetch_request(conn, req_id)
    return public_request_enriched(enriched)


@router.patch("/{req_id}/session")
async def request_session(req_id: str, request: Request, user=Depends(require_user)):
    body = await parse_json_body(request)
    with db_conn() as conn:
        enriched = queries.fetch_request(conn, req_id)
        if not enriched:
            raise HttpError(404, "درخواست پیدا نشد.")
        if enriched["row"]["helperId"] != user["row"]["id"]:
            raise HttpError(403, "تنها همیار می‌تواند لینک جلسه را تنظیم کند.")
        url = (body.get("session_url") or "").strip() if isinstance(body.get("session_url"), str) else ""
        if not url:
            raise HttpError(422, "لینک جلسه الزامی است.", {"session_url": ["لینک را وارد کنید."]})
        if not security.is_https_url(url):
            raise HttpError(422, "لینک باید با https شروع شود.", {"session_url": ["فقط لینک‌های https مجازند."]})
        conn.execute('UPDATE "Request" SET "sessionUrl"=?, "updatedAt"=? WHERE "id"=?',
                     (url, security.iso_now(), req_id))
        enriched = queries.fetch_request(conn, req_id)
    return public_request_enriched(enriched)
