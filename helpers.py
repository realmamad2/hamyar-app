"""Helper routes: GET /helpers, GET /helpers/{id}, POST /helpers/{id}/invite."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from .. import constants, queries, security
from ..db import db_conn
from ..deps import require_user
from ..errors import HttpError, parse_json_body
from ..serializers import public_user, compute_level, public_request_enriched

router = APIRouter(prefix="/api/v1/helpers", tags=["helpers"])


@router.get("")
async def helpers_list(request: Request, user=Depends(require_user)):
    import urllib.parse
    q = (request.query_params.get("q") or "").strip()
    skill = request.query_params.get("skill")
    konkur = request.query_params.get("konkur") == "1"

    clauses = ['"canHelp" = 1']
    params: list = []
    if q:
        like = f"%{q}%"
        clauses.append('("name" LIKE ? OR "bio" LIKE ? OR "skills" LIKE ?)')
        params += [like, like, like]
    if skill and skill in constants.SUBJECTS_SET:
        clauses.append('"skills" LIKE ?')
        params.append(f"%{skill}%")
    if konkur:
        clauses.append('"isKonkurMentor" = 1')
    where = " AND ".join(clauses)

    with db_conn() as conn:
        rows = conn.execute(
            f'SELECT * FROM "User" WHERE {where} ORDER BY "createdAt" DESC LIMIT 50',
            params,
        ).fetchall()
        enriched = [queries.fetch_user(conn, r["id"]) for r in rows]

    # Rank: isKonkurMentor desc, computed level desc, ratingAvg desc.
    def rank_key(e):
        meta = compute_level(e["reviews"])
        return (-int(bool(e["row"]["isKonkurMentor"])), -meta["level"], -meta["rating_avg"])

    enriched.sort(key=rank_key)
    return {"data": [public_user(e["row"], e["reviews"], e["plans"], e["verification"]) for e in enriched]}


@router.get("/{helper_id}")
async def helper_detail(helper_id: str, user=Depends(require_user)):
    with db_conn() as conn:
        enriched = queries.fetch_user(conn, helper_id)
        if not enriched:
            raise HttpError(404, "همیار پیدا نشد.")
        reviews = conn.execute(
            'SELECT r.*, f."id" AS from_id, f."name" AS from_name '
            'FROM "Review" r JOIN "User" f ON f."id" = r."fromId" '
            'WHERE r."toId" = ? ORDER BY r."createdAt" DESC LIMIT 50',
            (helper_id,),
        ).fetchall()
    return {
        "helper": public_user(enriched["row"], enriched["reviews"], enriched["plans"], enriched["verification"]),
        "reviews": [
            {
                "id": r["id"], "rating": r["rating"], "comment": r["comment"],
                "created_at": security.iso(r["createdAt"]),
                "from": {"id": r["from_id"], "name": r["from_name"]},
            }
            for r in reviews
        ],
    }


@router.post("/{helper_id}/invite")
async def helper_invite(helper_id: str, request: Request, user=Depends(require_user)):
    requester = user
    with db_conn() as conn:
        helper = queries.fetch_user(conn, helper_id)
        if not helper:
            raise HttpError(404, "همیار پیدا نشد.")
        if helper["row"]["id"] == requester["row"]["id"]:
            raise HttpError(403, "نمی‌توانید از خودتان درخواست کمک کنید.")
        if not helper["row"]["canHelp"]:
            raise HttpError(403, "این کاربر کمک‌کردن را غیرفعال کرده است.")
        # re-invite block
        rejected = conn.execute(
            'SELECT 1 FROM "HelpInvitation" WHERE "requesterId"=? AND "helperId"=? AND "status"="rejected" LIMIT 1',
            (requester["row"]["id"], helper["row"]["id"]),
        ).fetchone()
        if rejected:
            raise HttpError(403, "این همیار قبلاً درخواست شما را رد کرده است و نمی‌توانید دوباره درخواست بفرستید.")
        pending = conn.execute(
            'SELECT 1 FROM "HelpInvitation" WHERE "requesterId"=? AND "helperId"=? AND "status"="pending" LIMIT 1',
            (requester["row"]["id"], helper["row"]["id"]),
        ).fetchone()
        if pending:
            raise HttpError(409, "یک درخواست در انتظار برای این همیار دارید.")

        body = await parse_json_body(request)
        title = (body.get("title") or "").strip() if isinstance(body.get("title"), str) else ""
        description = (body.get("description") or "").strip() if isinstance(body.get("description"), str) else ""
        category = (body.get("category") or "").strip() if isinstance(body.get("category"), str) else ""
        cost_type = "paid" if body.get("cost_type") == "paid" else "free"
        message = (body.get("message") or "").strip() if isinstance(body.get("message"), str) else None
        if not message:
            message = None

        errors: dict[str, list[str]] = {}
        if len(title) < 5:
            errors["title"] = ["عنوان دست‌کم ۵ نویسه باشد."]
        if len(description) < 10:
            errors["description"] = ["توضیح دست‌کم ۱۰ نویسه باشد."]
        if category not in constants.SUBJECTS_SET:
            errors["category"] = ["موضوع را انتخاب کنید."]
        if errors:
            raise HttpError(422, "اطلاعات ناقص است.", errors)

        if not requester["row"]["canAsk"]:
            raise HttpError(403, "درخواست‌کردن برای شما غیرفعال است.")
        has_p1 = "plan1" in [p["planType"] for p in requester["plans"]]
        has_p3 = "plan3" in [p["planType"] for p in requester["plans"]]
        if not has_p1 and not has_p3:
            raise HttpError(403, "برای درخواست کمک به لایسنس پایه یا ویژه نیاز دارید.", {"plan": ["license_required"]})
        if category == "کنکور" and "konkur" not in [p["planType"] for p in requester["plans"]]:
            raise HttpError(403, "برای درخواست کنکور به لایسنس کنکور نیاز دارید.", {"plan": ["license_required"]})

        now = security.iso_now()
        req_id = security.cuid()
        conn.execute(
            'INSERT INTO "Request" ("id","title","description","category","costType","status","ownerId",'
            '"isListed","featured","createdAt","updatedAt") VALUES (?,?,?,?,?,"open",?,0,0,?,?)',
            (req_id, title, description, category, cost_type, requester["row"]["id"], now, now),
        )
        inv_id = security.cuid()
        conn.execute(
            'INSERT INTO "HelpInvitation" ("id","requestId","requesterId","helperId","status","message","createdAt") '
            'VALUES (?,?,?,?, "pending", ?, ?)',
            (inv_id, req_id, requester["row"]["id"], helper["row"]["id"], message, now),
        )
        queries.create_notification(
            conn, helper["row"]["id"], "invite_request", "درخواست کمک جدید",
            f"{requester['row']['name']} از شما کمک خواست: «{title}»", req_id, inv_id,
        )
        inv = queries.fetch_invitation(conn, inv_id)
        req_enriched = inv["request"]

    return JSONResponse({
        "id": inv["row"]["id"],
        "status": inv["row"]["status"],
        "message": inv["row"]["message"],
        "created_at": security.iso(inv["row"]["createdAt"]),
        "responded_at": security.iso(inv["row"]["respondedAt"]) if inv["row"]["respondedAt"] else None,
        "request": public_request_enriched(req_enriched),
        "requester": public_user(requester["row"], requester["reviews"], requester["plans"], requester["verification"]),
    }, status_code=201)
