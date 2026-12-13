"""Hamyar platform constants — Persian labels, plans, levels, limits.

A faithful port of src/lib/constants.ts and the email allow/disallow lists from
src/lib/api-helpers.ts. Kept as plain Python data so it can be shared by the API
server, the seed script and the license generator without import gymnastics.
"""
from __future__ import annotations

# ---- Subject categories (valid `category` values) ----
SUBJECTS = (
    "ریاضی", "فیزیک", "شیمی", "برنامه‌نویسی", "زبان", "آمار", "طراحی",
    "نوشتار علمی", "ارائه", "اکسل", "کنکور",
)
SUBJECTS_SET = frozenset(SUBJECTS)

# ---- School/university grade options ----
GRADES = (
    "متوسطه اول",
    "متوسطه دوم (تجربی)",
    "متوسطه دوم (ریاضی)",
    "متوسطه دوم (انسانی)",
    "دانشجوی کارشناسی",
    "دانشجوی کارشناسی ارشد",
    "دانشجوی دکتری",
    "سایر",
)
GRADES_SET = frozenset(GRADES)

# ---- Registration goals ----
GOALS = (
    "کمک گرفتن در درس‌ها",
    "کمک کردن به دیگران",
    "هر دو",
)
GOALS_SET = frozenset(GOALS)

# ---- Request cost types ----
COST_TYPES = ({"value": "free", "label": "رایگان"}, {"value": "paid", "label": "با توافق"})

# ---- Request statuses (value / Persian label / color) ----
STATUSES = (
    {"value": "open", "label": "باز", "color": "emerald"},
    {"value": "in_progress", "label": "در جریان", "color": "amber"},
    {"value": "completed", "label": "تمام‌شده", "color": "slate"},
)
VALID_STATUSES = ("open", "in_progress", "completed")

INVITATION_STATUSES = ("pending", "accepted", "rejected")
LICENSE_STATUSES = ("unused", "redeemed")
VERIFICATION_STATUSES = ("pending", "approved", "rejected")


def status_label(status: str) -> str:
    for s in STATUSES:
        if s["value"] == status:
            return s["label"]
    return status


def status_color(status: str) -> str:
    for s in STATUSES:
        if s["value"] == status:
            return s["color"]
    return "slate"


# ---- Helper level tiers (computed server-side from reviews) ----
LEVELS = (
    {"level": 1, "name": "تازه‌وارد", "min_reviews": 0, "min_avg": 0.0, "next_reviews": 3, "next_avg": 4.0},
    {"level": 2, "name": "همیار", "min_reviews": 3, "min_avg": 4.0, "next_reviews": 10, "next_avg": 4.3},
    {"level": 3, "name": "مربی", "min_reviews": 10, "min_avg": 4.3, "next_reviews": 25, "next_avg": 4.5},
    {"level": 4, "name": "مربی ارشد", "min_reviews": 25, "min_avg": 4.5, "next_reviews": 25, "next_avg": 4.5},
)


def level_name(level: int) -> str:
    for l in LEVELS:
        if l["level"] == level:
            return l["name"]
    return "تازه‌وارد"


# ---- License plans ----
PlanType = str  # one of plan1/plan2/plan3/konkur
PLAN_TYPES = ("plan1", "plan2", "plan3", "konkur")

LICENSE_PLANS = (
    {
        "id": "plan1", "name": "لایسنس پایه", "price": "۳۰٬۰۰۰ تومان",
        "duration_days": 30, "color": "emerald",
        "description": "برای درخواست‌دهنده‌ها: چت و ثبت درخواست.",
        "features": ["ثبت درخواست (تا ۱۵ درخواست فعال)", "گفتگو و پیام‌رسانی با همیارها", "ارسال فایل تا ۱۰ مگابایت"],
    },
    {
        "id": "plan2", "name": "لایسنس همیار", "price": "۵۰٬۰۰۰ تومان",
        "duration_days": 30, "color": "teal",
        "description": "برای همیارها: پذیرش درخواست و کمک.",
        "features": ["پذیرش درخواست (تا ۳۰ درخواست فعال)", "ارسال پیام به درخواست‌کننده‌ها", "کسب امتیاز و بالا رفتن سطح"],
    },
    {
        "id": "plan3", "name": "لایسنس ویژه", "price": "۹۰٬۰۰۰ تومان",
        "duration_days": 30, "color": "amber",
        "description": "امکانات کامل + نشان همیار ویژه.",
        "features": ["درخواست‌های نامحدود", "ارسال فایل تا ۱۰۰ مگابایت در گفتگو", "اولویت نمایش درخواست‌های شما", "نشان همیار ویژه در پروفایل"],
    },
    {
        "id": "konkur", "name": "لایسنس کنکور", "price": "۴۰٬۰۰۰ تومان",
        "duration_days": 30, "color": "purple",
        "description": "دسترسی به درخواست‌ها و مربیان کنکور.",
        "features": ["ثبت درخواست مخصوص کنکور", "پذیرش درخواست‌های کنکور (برای همیارها)", "دسترسی به مربیان تخصصی کنکور"],
    },
)

PLAN1_REQUEST_LIMIT = 15
PLAN2_ACCEPT_LIMIT = 30
PLAN3_FILE_LIMIT = 100 * 1024 * 1024  # 100 MB

SUBSCRIPTION = {
    "name": "حق اشتراک ماهانه همیار",
    "price": "۵۰٬۰۰۰ تومان",
    "features": [
        "درخواست‌های نامحدود",
        "اولویت نمایش درخواست‌های شما",
        "نشان همیار ویژه در پروفایل",
        "پشتیبانی از فایل‌های بزرگ‌تر در گفتگو",
    ],
    "note": "پرداخت حق اشتراک فعلاً فعال نیست و فقط توضیح داده می‌شود.",
}

LICENSE_PURCHASE_URL = "https://hamyar.example.com/buy"
LICENSE_PURCHASE_NOTE = "آدرس سایت خرید لایسنس بعداً توسط سازنده اضافه می‌شود."

TELEGRAM_CHANNEL = {
    "url": "https://t.me/hamyar_app",
    "label": "کانال تلگرام همیار",
    "description": "عضو شوید تا از نسخه‌های جدید و امکانات تازه باخبر شوید.",
}
INSTAGRAM_CHANNEL = {
    "url": "https://instagram.com/hamyar_app",
    "label": "اینستاگرام همیار",
    "description": "اطلاع‌رسانی‌های برنامه و امکانات جدید.",
}

APP_VERSION = "1.0.0"
LATEST_VERSION = "1.0.0"  # mock: same as current -> "no update"

FEATURED = {
    "label": "درخواست ویژه",
    "price": "۲۰٬۰۰۰ تومان",
    "description": "درخواست شما در دسته‌بندی «ویژه» و بالاتر از بقیه نمایش داده می‌شود تا سریع‌تر پاسخ بگیرید. هزینه به سازنده‌ی برنامه پرداخت می‌شود (فعلاً فقط توضیحی).",
}

# ---- File upload limits ----
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
ALLOWED_FILE_TYPES = frozenset({
    "image/png", "image/jpeg", "image/webp", "image/gif", "application/pdf",
    "text/plain", "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/msword", "application/zip",
})
ALLOWED_FILE_EXTS = frozenset({"png", "jpg", "jpeg", "webp", "gif", "pdf", "txt", "xls", "xlsx", "doc", "docx", "zip"})

# ---- Online threshold ----
ONLINE_THRESHOLD_MS = 60 * 1000  # 1 minute
LAST_SEEN_THROTTLE_MS = 30 * 1000  # requireUser touches lastSeen at most every 30s

# ---- Trusted email providers (registration allow-list) ----
TRUSTED_EMAIL_PROVIDERS = frozenset({
    # Google
    "gmail.com", "googlemail.com",
    # Yahoo
    "yahoo.com", "yahoo.co.uk", "yahoo.fr", "yahoo.de", "yahoo.es", "yahoo.it",
    "yahoo.ca", "yahoo.com.au", "yahoo.co.in", "yahoo.co.jp", "yahoo.com.br",
    "yahoo.com.sg", "yahoo.com.mx", "yahoo.ar", "ymail.com", "rocketmail.com",
    # Microsoft
    "outlook.com", "outlook.co.uk", "hotmail.com", "hotmail.co.uk", "hotmail.fr",
    "hotmail.de", "hotmail.it", "live.com", "live.co.uk", "live.fr", "live.de",
    "msn.com", "windowslive.com",
    # Apple
    "icloud.com", "me.com", "mac.com",
    # Privacy-focused
    "protonmail.com", "proton.me", "pm.me", "tutanota.com", "tuta.io",
    "fastmail.com", "hey.com",
    # Others
    "aol.com", "gmx.com", "gmx.net", "gmx.de", "yandex.com", "yandex.ru",
    "zoho.com", "mail.com", "email.com", "usa.com", "europe.com", "asia.com",
    "facebook.com", "vk.com",
})

DISPOSABLE_DOMAINS = frozenset({
    "mailinator.com", "tempmail.com", "temp-mail.org", "10minutemail.com",
    "guerrillamail.com", "yopmail.com", "trashmail.com", "throwawaymail.com",
    "fakeinbox.com", "sharklasers.com", "getnada.com", "maildrop.cc",
    "dispostable.com", "tempmailo.com", "emailondeck.com", "mohmal.com",
    "tempmailaddress.com", "tempr.email", "throwam.com", "trbvm.com",
    "vomoto.com", "cacmail.com", "mailnesia.com", "tmpmail.org",
    "1secmail.com", "1secmail.net", "1secmail.org", "esiix.com",
    "kzccv.com", "icznn.com", "wwjmp.com", "linshiyou.com",
    "mvrht.com", "mvrht.net", "regbypass.com", "bheps.com",
    "blockdas.com", "mailcatch.com", "spam4.me", "trbvn.com",
    "irish2me.com", "sovmail.com", "yomail.info", "coolimpool.com",
    "emltmp.com", "tmpeml.com", "tempmaildemo.com", "tmails.net",
    "mailtemp.uk", "tempmail.blog", "fexpost.com", "tmail.ws",
})

# ---- Demo license code prefix/format (matches gen_licenses.ts) ----
LICENSE_CODE_PREFIX = "HAMYR"
