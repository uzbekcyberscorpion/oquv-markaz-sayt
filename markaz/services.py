"""Umumiy yordamchi funksiyalar: vaqt, sozlamalar, Telegram, qarzdorlik hisobi."""
import re
from datetime import datetime, timedelta, timezone

import requests
from flask import current_app, g, has_request_context

from . import db

TASHKENT = timezone(timedelta(hours=5))

LEAD_STATUSES = {"yangi": "🆕 Yangi", "boglanildi": "📞 Bogʻlanildi", "sinov": "🧪 Sinov darsida",
                 "yozildi": "✅ Yozildi", "rad": "❌ Rad etdi"}
PAY_METHODS = {"naqd": "Naqd", "karta": "Karta", "click": "Click", "payme": "Payme", "otkazma": "Oʻtkazma"}
WEEKDAYS = ["Du", "Se", "Chor", "Pay", "Ju", "Sha", "Yak"]

DEFAULT_SETTINGS = {
    "center_name": "Namuna Oʻquv Markazi",
    "brand_main": "Namuna",
    "brand_accent": "Academy",
    "hero_title": "Bilim — kelajak sari birinchi qadam",
    "hero_text": "Ingliz tili, IELTS, matematika va dasturlash kurslari. Kichik guruhlar, tajribali ustozlar va qulay jadval.",
    "stat_students": "500+",
    "stat_teachers": "12",
    "stat_years": "5 yil",
    "address": "Toshkent shahri, manzilni shu yerga yozing",
    "phone": "+998 XX XXX XX XX",
    "telegram": "namuna_academy_bot",
    "instagram": "",
    "work_hours": "Dushanba–Shanba, 09:00–20:00",
    "map_embed": "",
    # Rus tilidagi versiya
    "hero_title_ru": "Знания — первый шаг к будущему",
    "hero_text_ru": "Курсы английского языка, IELTS, математики и программирования. Небольшие группы, опытные преподаватели и удобное расписание.",
    "stat_years_ru": "5 лет",
    "address_ru": "",
    "work_hours_ru": "Понедельник–Суббота, 09:00–20:00",
    # Ingliz tilidagi versiya
    "hero_title_en": "Knowledge is the first step to the future",
    "hero_text_en": "English, IELTS, math and programming courses. Small groups, experienced teachers and a convenient schedule.",
    "stat_years_en": "5 years",
    "address_en": "",
    "work_hours_en": "Monday–Saturday, 09:00–20:00",
    # Yangi yil bezagi: auto — 10-dekabrdan 14-yanvargacha o'zi yoqiladi
    "festive": "auto",
    # Demo rejimida demo loginlar ham o'zgartira oladimi ("1") yoki faqat ko'radimi ("0")
    "demo_editable": "1",
    # Qidiruv tizimlari va statistika
    "google_verification": "",
    "yandex_verification": "",
    "yandex_metrika": "",
    "google_analytics": "",
    # Telegram bot va avtomatik ishlar
    "bot_welcome": "Assalomu alaykum! {center} botiga xush kelibsiz. Kurslar, narxlar va jadval haqida soʻrang yoki kursga yoziling.",
    "bot_welcome_ru": "Здравствуйте! Добро пожаловать в бот {center}. Спрашивайте о курсах, ценах и расписании или запишитесь на курс.",
    "ai_enabled": "1",
    "ai_info": "",
    "report_time": "09:00",
    "reminder_day": "5",
    "absence_notify": "1",
}

LEAD_SOURCES = {"sayt": "🌐 Sayt", "telegram": "✈️ Telegram", "ai": "🤖 AI bot", "": "✍️ Qoʻlda"}
EXPENSE_CATEGORIES = {"oylik": "👩‍🏫 Ish haqi", "ijara": "🏢 Ijara", "kommunal": "💡 Kommunal",
                      "reklama": "📣 Reklama", "jihoz": "🪑 Jihoz va kitoblar", "soliq": "🧾 Soliq",
                      "boshqa": "📦 Boshqa"}


def now():
    return datetime.now(TASHKENT)


def now_str():
    return now().strftime("%Y-%m-%d %H:%M")


def today():
    return now().strftime("%Y-%m-%d")


def this_month():
    return now().strftime("%Y-%m")


def lang():
    return g.get("lang", "uz") if has_request_context() else "uz"


def money(value):
    unit = {"ru": " сум", "en": " UZS"}.get(lang(), " soʻm")
    try:
        return f"{int(value or 0):,}".replace(",", " ") + unit
    except (TypeError, ValueError):
        return "0" + unit


def slugify(text):
    table = str.maketrans({"ʻ": "", "ʼ": "", "'": "", "`": "", "‘": "", "’": ""})
    text = text.lower().translate(table)
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "sahifa"


def unique_slug(table, title, exclude_id=None):
    base = slugify(title)
    slug, n = base, 2
    while True:
        row = db.one(f"SELECT id FROM {table} WHERE slug=?", (slug,))
        if not row or row["id"] == exclude_id:
            return slug
        slug, n = f"{base}-{n}", n + 1


COURSE_ICONS = [("ielts", "🎯"), ("ingliz", "🇬🇧"), ("english", "🇬🇧"), ("rus", "🇷🇺"), ("koreys", "🇰🇷"),
                ("arab", "🇸🇦"), ("nemis", "🇩🇪"), ("turk", "🇹🇷"), ("matem", "📐"), ("fizika", "⚛️"),
                ("kimyo", "🧪"), ("biolog", "🧬"), ("tarix", "📜"), ("dastur", "💻"), ("python", "🐍"),
                ("kompyuter", "🖥️"), ("dizayn", "🎨"), ("buxgalter", "📊"), ("mental", "🧠"), ("sat", "📝")]


def course_icon(title):
    t = (title or "").lower()
    return next((icon for key, icon in COURSE_ICONS if key in t), "📘")


def digits(phone):
    return re.sub(r"\D", "", phone or "")


def to_int(value, default=0):
    try:
        return int(str(value).replace(" ", "").replace(",", ""))
    except (TypeError, ValueError):
        return default


# ---------- Sozlamalar ----------
def get_settings():
    data = dict(DEFAULT_SETTINGS)
    for row in db.all("SELECT key, value FROM settings"):
        data[row["key"]] = row["value"]
    return data


def festive_on(settings=None):
    """Yangi yil bezagi ko'rsatiladimi: "on", "off" yoki "auto" (10-dekabr — 14-yanvar)."""
    mode = (settings or get_settings()).get("festive", "auto")
    if mode in ("on", "off"):
        return mode == "on"
    d = now()
    return (d.month == 12 and d.day >= 10) or (d.month == 1 and d.day <= 14)


def save_setting(key, value):
    if db.one("SELECT key FROM settings WHERE key=?", (key,)):
        db.run("UPDATE settings SET value=? WHERE key=?", (value, key))
    else:
        db.run("INSERT INTO settings (key, value) VALUES (?, ?)", (key, value))


# ---------- Telegram ----------
def tg_api(method, payload, timeout=10, token=None):
    """Telegram Bot API chaqiruvi. Xato bo'lsa None qaytaradi (asosiy amal to'xtamaydi).

    token berilmasa — mijozlar boti (BOT_TOKEN).
    """
    token = token or current_app.config.get("BOT_TOKEN")
    if not token:
        return None
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/{method}", json=payload, timeout=timeout)
        return r.json()
    except (requests.RequestException, ValueError):
        return None


def tg_send(chat_id, text, reply_markup=None, token=None):
    if not chat_id or current_app.config.get("TESTING"):
        return None
    payload = {"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    return tg_api("sendMessage", payload, token=token)


def admin_bot_token():
    """Hisobot va bildirishnomalar boti: ADMIN_BOT_TOKEN bo'lsa o'sha, bo'lmasa mijozlar boti."""
    return current_app.config.get("ADMIN_BOT_TOKEN") or current_app.config.get("BOT_TOKEN")


def notify(text):
    """Admin (markaz egasi) ga xabar: yangi ariza, to'lov, hisobot va h.k. Telegram javobini qaytaradi."""
    return tg_send(current_app.config.get("CHAT_ID"), text, token=admin_bot_token())


def once(key):
    """Bir xil eslatma ikki marta yuborilmasligi uchun: birinchi chaqiruvda True, keyin False."""
    if db.one("SELECT id FROM sent_log WHERE key=?", (key,)):
        return False
    try:
        db.insert("sent_log", {"key": key, "created_at": now_str()})
    except Exception:  # parallel jarayon allaqachon yozgan bo'lsa
        db.db().rollback()
        return False
    return True


def phone_key(phone):
    """Raqamni solishtirish uchun oxirgi 9 ta raqam (998 kodi bilan yoki usiz bir xil)."""
    return digits(phone)[-9:]


# ---------- To'lov va qarzdorlik ----------
def months_between(start_month, end_month):
    """'2026-01' dan '2026-03' gacha (ikkalasi ham kiradi) oylar soni."""
    try:
        y1, m1 = map(int, start_month[:7].split("-"))
        y2, m2 = map(int, end_month[:7].split("-"))
    except ValueError:
        return 0
    return max(0, (y2 - y1) * 12 + (m2 - m1) + 1)


def monthly_fee(price, discount):
    return max(0, int(price or 0) * (100 - int(discount or 0)) // 100)


def balances(student_id=None):
    """Har bir (o'quvchi, guruh) uchun: kutilgan summa, to'langan, qarz."""
    sql = """SELECT e.student_id, e.group_id, e.joined_at, e.left_at, e.discount,
                    s.full_name, s.phone, g.name AS group_name, g.price
             FROM enrollments e JOIN students s ON s.id = e.student_id
             JOIN class_groups g ON g.id = e.group_id WHERE s.status = 'active'"""
    params = ()
    if student_id:
        sql += " AND e.student_id = ?"
        params = (student_id,)
    rows = db.all(sql, params)
    paid = {(p["student_id"], p["group_id"]): p["total"] for p in db.all(
        "SELECT student_id, group_id, SUM(amount) AS total FROM payments GROUP BY student_id, group_id")}
    current = this_month()
    result = []
    for r in rows:
        end = r["left_at"][:7] if r["left_at"] else current
        fee = monthly_fee(r["price"], r["discount"])
        expected = fee * months_between(r["joined_at"], end)
        got = int(paid.get((r["student_id"], r["group_id"]), 0) or 0)
        result.append({**r, "fee": fee, "expected": expected, "paid": got, "debt": expected - got})
    return result


def debtors():
    return sorted((b for b in balances() if b["debt"] > 0), key=lambda b: -b["debt"])
