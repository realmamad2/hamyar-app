"""Response serializers (port of publicUser/privateUser/publicRequest/publicMessage).

SQLite stores booleans as 0/1 and dates as ISO text, so these helpers translate
Row dicts into the exact snake_case JSON the original Next.js server emitted —
including the documented camelCase quirks (admin endpoints, /licenses/redeem,
/me/verify) which are handled at the call sites, not here.
"""
from __future__ import annotations

import datetime as _dt
from typing import Any, Iterable

from .constants import LEVELS, ONLINE_THRESHOLD_MS, level_name
from .security import iso, iso_now  # noqa: F401  (re-exported for convenience)


# ---- booleans (SQLite stores 0/1) ----
def _to_bool(v) -> bool:
    return bool(v) and v != 0 and v != "0" and v != "false"


# ---- level + plan computation ----
def compute_level(reviews: Iterable[Any]) -> dict:
    ratings = [int(r["rating"]) for r in reviews] if reviews else []
    count = len(ratings)
    avg = (sum(ratings) / count) if count > 0 else 0.0
    level = 1
    for tier in LEVELS:
        if tier["level"] == 1:
            continue
        if count >= tier["min_reviews"] and avg >= tier["min_avg"]:
            level = tier["level"]
    return {
        "level": level,
        "level_name": level_name(level),
        "reviews_count": count,
        "rating_avg": round(avg, 1),
    }


def active_plans(plans: Iterable[Any]) -> list[str]:
    import time
    now_ms = time.time() * 1000
    out: list[str] = []
    for p in plans or []:
        exp = p["expiresAt"]
        try:
            exp_ms = _dt.datetime.fromisoformat(str(exp).replace("Z", "+00:00")).timestamp() * 1000
        except Exception:
            continue
        if exp_ms > now_ms:
            out.append(p["planType"])
    return out


def has_plan(plans: Iterable[Any], plan: str) -> bool:
    return plan in active_plans(plans)


def is_online(last_seen_at) -> bool:
    import time
    try:
        t = _dt.datetime.fromisoformat(str(last_seen_at).replace("Z", "+00:00")).timestamp() * 1000
    except Exception:
        return False
    return (time.time() * 1000) - t < ONLINE_THRESHOLD_MS


# ---- user serializers ----
def public_user(user: dict, reviews: Iterable[Any] | None, plans: Iterable[Any] | None, verification: Any | None) -> dict:
    meta = compute_level(reviews or [])
    skills_raw = user.get("skills") or ""
    return {
        "id": user["id"],
        "name": user["name"],
        "grade": user.get("grade"),
        "bio": user.get("bio"),
        "skills": [s for s in str(skills_raw).split("|") if s],
        "can_ask": _to_bool(user.get("canAsk")),
        "can_help": _to_bool(user.get("canHelp")),
        "level": meta["level"],
        "level_name": meta["level_name"],
        "reviews_count": meta["reviews_count"],
        "rating_avg": meta["rating_avg"],
        "avatar": user.get("avatar") or None,
        "age": user.get("age") if user.get("age") is not None else None,
        "is_konkur_mentor": _to_bool(user.get("isKonkurMentor")),
        "verified": _to_bool(user.get("verified")),
        "plans": active_plans(plans),
        "last_seen_at": iso(user.get("lastSeenAt")),
        "online": is_online(user.get("lastSeenAt")),
    }


def private_user(user: dict, reviews, plans, verification) -> dict:
    base = public_user(user, reviews, plans, verification)
    base.update({
        "email": user["email"],
        "goal": user.get("goal"),
        "commitment_accepted": _to_bool(user.get("commitmentAccepted")),
        "verification_status": verification["status"] if verification else None,
    })
    return base


# ---- request + message serializers ----
def public_request(req: dict, owner: dict | None, helper: dict | None,
                   owner_reviews=None, owner_plans=None, owner_verif=None,
                   helper_reviews=None, helper_plans=None, helper_verif=None) -> dict:
    owner_pub = public_user(owner, owner_reviews, owner_plans, owner_verif) if owner else None
    helper_pub = public_user(helper, helper_reviews, helper_plans, helper_verif) if helper else None
    return {
        "id": req["id"],
        "title": req["title"],
        "description": req["description"],
        "category": req["category"],
        "cost_type": req.get("costType") or "free",
        "status": req.get("status") or "open",
        "session_url": req.get("sessionUrl"),
        "owner": owner_pub,
        "helper": helper_pub,
        "is_listed": _to_bool(req.get("isListed")),
        "featured": _to_bool(req.get("featured")),
        "blocked": bool(req.get("blockedById")),
        "blocked_by_id": req.get("blockedById") or None,
        "created_at": iso(req.get("createdAt")),
    }


def public_message(msg: dict, from_user: dict) -> dict:
    return {
        "id": msg["id"],
        "from": {"id": from_user["id"], "name": from_user["name"]},
        "body": msg.get("body"),
        "link": msg.get("link"),
        "attachment_url": msg.get("attachmentUrl") or None,
        "attachment_name": msg.get("attachmentName") or None,
        "attachment_size": msg.get("attachmentSize") if msg.get("attachmentSize") is not None else None,
        "created_at": iso(msg.get("createdAt")),
    }


def public_request_enriched(req_enriched: dict) -> dict:
    """Convenience wrapper around public_request for the enriched dict from queries.fetch_request."""
    if req_enriched is None:
        return None
    owner = req_enriched.get("owner")
    helper = req_enriched.get("helper")
    return public_request(
        req_enriched["row"],
        owner["row"] if owner else None,
        helper["row"] if helper else None,
        owner["reviews"] if owner else None, owner["plans"] if owner else None, owner["verification"] if owner else None,
        helper["reviews"] if helper else None, helper["plans"] if helper else None, helper["verification"] if helper else None,
    )
