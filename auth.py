"""Auth routes: login, logout, register (port of src/app/api/v1/auth/*)."""
from __future__ import annotations

from fastapi import APIRouter, Request, Response

from .. import constants, queries, security
from ..db import db_conn
from ..errors import HttpError, parse_json_body
from ..serializers import private_user

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login")
async def login(request: Request, response: Response):
    body = await parse_json_body(request)
    email = (body.get("email") or "").strip().lower()
    password = body.get("password") or ""
    if not email or not password:
        raise HttpError(422, "ایمیل و رمز عبور را وارد کنید.", {
            "email": ["ایمیل الزامی است."],
            "password": ["رمز عبور الزامی است."],
        })
    with db_conn() as conn:
        enriched = queries.fetch_user_by_email(conn, email)
    if not enriched or not security.verify_password(password, enriched["row"]["password"]):
        raise HttpError(401, "ایمیل یا رمز عبور نادرست است.")
    security.set_session_cookie(response, enriched["row"]["id"])
    return {"user": private_user(enriched["row"], enriched["reviews"], enriched["plans"], enriched["verification"])}


@router.post("/logout")
async def logout(response: Response):
    security.clear_session_cookie(response)
    return {"ok": True}


@router.post("/register")
async def register(request: Request, response: Response):
    body = await parse_json_body(request)

    # --- field extraction + zod-equivalent validation ---
    errors: dict[str, list[str]] = {}

    name = body.get("name")
    if not isinstance(name, str) or len(name) < 2:
        errors["name"] = ["نام دست‌کم ۲ نویسه باشد."]

    email = body.get("email")
    if not isinstance(email, str):
        errors["email"] = ["ایمیل معتبر نیست."]
    else:
        # zod .email() is permissive; replicate the regex used in validate_email
        if not security.validate_email(email):
            errors["email"] = ["ایمیل معتبر نیست."]

    password = body.get("password")
    if not isinstance(password, str) or len(password) < 6:
        errors["password"] = ["رمز عبور دست‌کم ۶ نویسه باشد."]

    grade = body.get("grade")
    if not isinstance(grade, str) or len(grade) < 1:
        errors["grade"] = ["مقطع را انتخاب کنید."]

    goal = body.get("goal")
    if not isinstance(goal, str) or len(goal) < 1:
        errors["goal"] = ["هدف را انتخاب کنید."]

    if errors:
        raise HttpError(422, "اطلاعات ناقص است.", errors)

    skills_raw = body.get("skills") if isinstance(body.get("skills"), list) else []
    valid_skills = [s for s in skills_raw if isinstance(s, str) and s in constants.SUBJECTS_SET]

    # commitment must be true
    if body.get("commitmentAccepted") is not True:
        raise HttpError(403, "بدون تأیید تعهد، ثبت‌نام ممکن نیست.", {
            "commitmentAccepted": ["پذیرش تعهد الزامی است."],
        })

    # grade/goal enum membership (after the min-length checks above)
    if grade not in constants.GRADES_SET:
        raise HttpError(422, "مقطع نامعتبر است.", {"grade": ["مقطع نامعتبر است."]})
    if goal not in constants.GOALS_SET:
        raise HttpError(422, "هدف نامعتبر است.", {"goal": ["هدف نامعتبر است."]})

    if not security.validate_email(email):
        raise HttpError(422, "ایمیل معتبر نیست.", {"email": ["ایمیل معتبر نیست."]})
    if security.is_disposable_email(email):
        raise HttpError(422, "ایمیل‌های موقت/یک‌بارمصرف پذیرفته نمی‌شوند.", {"email": ["ایمیل موقت مجاز نیست."]})
    if not security.is_trusted_email_provider(email):
        raise HttpError(422, "فقط ایمیل‌های واقعی پذیرفته می‌شوند (مثل Gmail، Yahoo، Outlook، iCloud و...).",
                        {"email": ["از یک ارائه‌دهنده‌ی معتبر استفاده کنید."]})

    can_help = goal in ("کمک کردن به دیگران", "هر دو")
    email_clean = email.strip().lower()
    uid = security.cuid()

    try:
        with db_conn() as conn:
            conn.execute(
                'INSERT INTO "User" ("id","email","password","name","grade","goal","skills",'
                '"canAsk","canHelp","commitmentAccepted","isKonkurMentor","verified","lastSeenAt","createdAt","updatedAt") '
                'VALUES (?,?,?,?,?,?,?,1,?,1,0,0,?,?,?)',
                (
                    uid, email_clean, security.hash_password(password), name.strip(),
                    grade, goal, "|".join(valid_skills), 1 if can_help else 0,
                    security.iso_now(), security.iso_now(), security.iso_now(),
                ),
            )
            enriched = queries.fetch_user(conn, uid)
    except Exception as e:
        # SQLite UNIQUE constraint -> 409
        msg = str(e)
        if "UNIQUE constraint failed" in msg and "email" in msg:
            raise HttpError(409, "این ایمیل قبلاً ثبت شده است.", {"email": ["این ایمیل قبلاً ثبت شده است."]})
        raise

    security.set_session_cookie(response, enriched["row"]["id"])
    response.status_code = 201
    return {"user": private_user(enriched["row"], enriched["reviews"], enriched["plans"], enriched["verification"])}


def _last_user_id(conn, email: str) -> str:
    row = conn.execute('SELECT "id" FROM "User" WHERE "email" = ?', (email,)).fetchone()
    return row["id"]
