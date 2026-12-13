"""Seed demo data for the Hamyar FastAPI backend.

Run from the project root:
    python scripts/seed.py

Replicates scripts/seed.ts: demo users, reviews (driving helper levels),
sample requests/messages, demo license plans, and the verified mentor badge.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

# Make the `app` package importable when run as a plain script.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import constants, security  # noqa: E402
from app.db import db_conn, init_db  # noqa: E402


def _now() -> str:
    return security.iso_now()


def _in(days: int) -> str:
    import datetime as _dt
    t = _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(days=days)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def _user(conn, **fields) -> str:
    uid = security.cuid()
    cols = ["id", "email", "password", "name", "canAsk", "canHelp", "commitmentAccepted",
            "skills", "isKonkurMentor", "verified", "lastSeenAt", "createdAt", "updatedAt"]
    vals = [uid, fields["email"], fields["password"], fields["name"], 1, fields["can_help"], 1,
            "|".join(fields.get("skills", [])), 1 if fields.get("is_konkur_mentor") else 0,
            1 if fields.get("verified") else 0, _now(), _now(), _now()]
    extra_cols = ["grade", "goal", "bio", "age"]
    extra_vals = [fields.get("grade"), fields.get("goal"), fields.get("bio"), fields.get("age")]
    all_cols = cols + extra_cols
    placeholders = ",".join("?" * len(all_cols))
    conn.execute(
        f'INSERT INTO "User" ({",".join(chr(34) + c + chr(34) for c in all_cols)}) VALUES ({placeholders})',
        vals + extra_vals,
    )
    return SimpleNamespace(id=uid)


def _make_reviews(conn, helper_id: str, from_ids: list[str], count: int, ratings: list[int]) -> None:
    samples = [
        "عالی، خیلی کمکم کرد.",
        "صبور و دقیق، ممنون.",
        "خوب بود ولی می‌توانست سریع‌تر باشد.",
        "توضیحات شفاف بود.",
        "بهترین همیاری که تا حالا داشتم.",
    ]
    for i in range(count):
        from_id = from_ids[i % len(from_ids)]
        rid = security.cuid()
        conn.execute(
            'INSERT INTO "Request" ("id","title","description","category","costType","status","ownerId",'
            '"helperId","isListed","featured","createdAt","updatedAt") VALUES (?,?,?,?,?,?,?,?,0,0,?,?)',
            (rid, f"درخواست نمونه {i + 1}", "درخواست نمایشی برای ساخت نظرات.",
             constants.SUBJECTS[i % len(constants.SUBJECTS)],
             "paid" if i % 3 == 0 else "free", "completed", from_id, helper_id, _now(), _now()),
        )
        conn.execute(
            'INSERT INTO "Review" ("id","requestId","fromId","toId","rating","comment","createdAt") VALUES (?,?,?,?,?,?,?)',
            (security.cuid(), rid, from_id, helper_id, ratings[i % len(ratings)], samples[i % len(samples)], _now()),
        )


def main() -> None:
    os.environ.setdefault("DATABASE_URL", "sqlite:///db/hamyar.db")
    init_db()
    pw = security.hash_password("123456")
    in30 = _in(30)

    with db_conn() as conn:
        # clean (order respects FKs)
        conn.execute('DELETE FROM "Notification"')
        conn.execute('DELETE FROM "HelpInvitation"')
        conn.execute('DELETE FROM "Review"')
        conn.execute('DELETE FROM "Message"')
        conn.execute('DELETE FROM "UserPlan"')
        conn.execute('DELETE FROM "License"')
        conn.execute('DELETE FROM "Verification"')
        conn.execute('DELETE FROM "Suggestion"')
        conn.execute('DELETE FROM "Request"')
        conn.execute('DELETE FROM "User"')

        mentor = _user(conn, email="sara@hamyar.app", password=pw, name="دکتر سارا محمدی",
                       grade="دانشجوی دکتری", goal="کمک کردن به دیگران",
                       bio="آموزش ریاضی و فیزیک با بیش از ۸ سال تجربه. مربی رسمی کنکور.",
                       skills=["ریاضی", "فیزیک", "آمار", "کنکور"], can_help=True, is_konkur_mentor=True, age=34)
        coach = _user(conn, email="ali@hamyar.app", password=pw, name="علی رضایی",
                      grade="دانشجوی کارشناسی ارشد", goal="هر دو",
                      bio="برنامه‌نویس پایتون و جاوااسکریپت. کمک در پروژه‌های دانشگاهی.",
                      skills=["برنامه‌نویسی", "اکسل", "نوشتار علمی"], can_help=True)
        helper = _user(conn, email="maryam@hamyar.app", password=pw, name="مریم کریمی",
                       grade="دانشجوی کارشناسی", goal="کمک کردن به دیگران",
                       bio="زبان انگلیسی و آلمانی. همراه در مکالمه و نوشتن.",
                       skills=["زبان", "نوشتار علمی", "ارائه"], can_help=True)
        newcomer = _user(conn, email="hossein@hamyar.app", password=pw, name="حسین نوری",
                         grade="متوسطه دوم (تجربی)", goal="هر دو",
                         bio="علاقه‌مند به شیمی و طراحی. تازه‌کار اما پرانگیزه.",
                         skills=["شیمی", "طراحی"], can_help=True)
        student1 = _user(conn, email="negar@hamyar.app", password=pw, name="نگار احمدی",
                         grade="متوسطه دوم (ریاضی)", goal="کمک گرفتن در درس‌ها",
                         bio="دبیرستانی، مشکل در مشتق و انتگرال.",
                         skills=["ریاضی"], can_help=False)
        student2 = _user(conn, email="pouya@hamyar.app", password=pw, name="پویا کاظمی",
                         grade="دانشجوی کارشناسی", goal="کمک گرفتن در درس‌ها",
                         bio="نیاز به کمک در پروژه‌ی پایگاه داده.",
                         skills=["برنامه‌نویسی"], can_help=False)

        _make_reviews(conn, mentor.id, [student1.id, student2.id], 25, [5, 5, 5, 4, 5])
        _make_reviews(conn, coach.id, [student1.id, student2.id], 10, [5, 4, 5, 4, 4])
        _make_reviews(conn, helper.id, [student1.id, student2.id], 3, [5, 4, 4])

        # specific requests
        def _req(owner, status="open", helper_id=None, category="ریاضی", cost="free", title="", desc="", featured=0, listed=1, session=None):
            rid = security.cuid()
            conn.execute(
                'INSERT INTO "Request" ("id","title","description","category","costType","status","ownerId",'
                '"helperId","sessionUrl","isListed","featured","createdAt","updatedAt") VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (rid, title, desc, category, cost, status, owner, helper_id, session, listed, featured, _now(), _now()),
            )
            return rid

        r1 = _req(student1.id, "open", category="ریاضی", cost="free",
                  title="کمک در مشتق توابع ترکیبی",
                  desc="برای امتحان ریاضی پیش‌نیاز می‌خوام، مشتق توابع لگاریتمی و نمایی رو خوب یاد نگرفتم.")
        r2 = _req(student2.id, "open", category="برنامه‌نویسی", cost="paid",
                  title="طراحی پایگاه داده فروشگاه آنلاین",
                  desc="پروژه‌ی دانشگاهی است، نیاز به راهنمایی برای نرمال‌سازی و طراحی ER دارم.")
        r3 = _req(student1.id, "in_progress", helper_id=helper.id, category="زبان", cost="free",
                  title="مکالمه انگلیسی برای آمادگی تافل",
                  desc="هفته‌ای دو جلسه مکالمه، سطح B2، تمرین speaking بخش مستقل.",
                  session="https://meet.hamyar.app/abc123")

        def _msg(req, frm, body=None, link=None):
            conn.execute(
                'INSERT INTO "Message" ("id","requestId","fromId","body","link","createdAt") VALUES (?,?,?,?,?,?)',
                (security.cuid(), req, frm, body, link, _now()),
            )

        _msg(r3, student1.id, body="سلام، ساعت ۵ بعدازظهر خوبه؟")
        _msg(r3, helper.id, body="سلام، باشه. لینک جلسه رو فرستادم.")
        _msg(r3, helper.id, link="https://meet.hamyar.app/abc123")

        r4 = _req(student2.id, "completed", helper_id=coach.id, category="اکسل", cost="free",
                  title="آموزش پایه‌ی اکسل و جدول پيووت",
                  desc="برای کار کارمندی نیاز دارم، از صفر شروع کنم.")
        conn.execute(
            'INSERT INTO "Review" ("id","requestId","fromId","toId","rating","comment","createdAt") VALUES (?,?,?,?,?,?,?)',
            (security.cuid(), r4, student2.id, coach.id, 5, "خیلی صبور و دقیق بود. ممنون!", _now()),
        )

        more = [
            ("حل تمرین فیزیک ۲ - الکتریسیته", "فیزیک", "free"),
            ("نوشتن چکیده مقاله ISI", "نوشتار علمی", "free"),
            ("طراحی لوگو با فتوشاپ", "طراحی", "paid"),
            ("آمار توصیفی با R", "آمار", "free"),
            ("ارائه‌ی پایان‌نامه تمرین", "ارائه", "paid"),
            ("شیمی آلی - واکنش‌های جانشینی", "شیمی", "free"),
            ("آمادگی کنکور ریاضی - آنالیز", "کنکور", "paid"),
            ("برنامه‌ریزی مطالعه کنکور تجربی", "کنکور", "free"),
        ]
        for i, (title, category, cost) in enumerate(more):
            owner = student1.id if i % 2 == 0 else student2.id
            _req(owner, "open", category=category, cost=cost, title=title,
                 desc=f"توضیح نمونه برای درخواست «{title}». این یک درخواست نمایشی است.",
                 featured=1 if i == 6 else 0)

        # demo plans
        def _plan(uid, plan_type):
            conn.execute(
                'INSERT INTO "UserPlan" ("id","userId","planType","expiresAt","createdAt") VALUES (?,?,?,?,?)',
                (security.cuid(), uid, plan_type, in30, _now()),
            )

        for uid, pt in [
            (student1.id, "plan1"), (student2.id, "plan1"),
            (mentor.id, "plan2"), (mentor.id, "plan3"), (mentor.id, "konkur"),
            (coach.id, "plan2"), (helper.id, "plan2"), (newcomer.id, "plan1"),
        ]:
            _plan(uid, pt)

        # mentor verified + approved verification
        conn.execute('UPDATE "User" SET "verified"=1 WHERE "id"=?', (mentor.id,))
        conn.execute(
            'INSERT INTO "Verification" ("id","userId","idCardImage","status","submittedAt","reviewedAt") VALUES (?,?,?,"approved",?,?)',
            (security.cuid(), mentor.id, "data:image/png;base64,", _now(), _now()),
        )

        # report levels
        from app.serializers import compute_level
        for uid in [mentor.id, coach.id, helper.id, newcomer.id]:
            reviews = conn.execute('SELECT * FROM "Review" WHERE "toId"=?', (uid,)).fetchall()
            u = conn.execute('SELECT * FROM "User" WHERE "id"=?', (uid,)).fetchone()
            meta = compute_level(reviews)
            print(f"{u['name']}: سطح {meta['level']} ({meta['level_name']}) - {meta['reviews_count']} نظر، میانگین {meta['rating_avg']}")

    print("\nSeed complete.")
    print("Demo accounts (password: 123456):")
    print("  negar@hamyar.app   (دانش‌آموز)")
    print("  sara@hamyar.app    (مربی ارشد)")
    print("  ali@hamyar.app     (مربی)")
    print("  maryam@hamyar.app  (همیار)")
    print("  hossein@hamyar.app (تازه‌وارد)")


if __name__ == "__main__":
    main()
