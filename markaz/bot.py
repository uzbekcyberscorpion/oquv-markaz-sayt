"""Markaz Telegram boti: kurslar, kursga yozilish, ota-ona kabineti (qarz, davomat, baholar) va AI administrator.

Ishga tushirish: python -m markaz.worker (bot + kunlik avtomatik ishlar).
"""
import json
import logging
from datetime import timedelta

from . import ai, db, services

log = logging.getLogger(__name__)

T = {
    "uz": {
        "courses": "📚 Kurslar", "signup": "📝 Kursga yozilish", "cabinet": "👨‍👩‍👧 Kabinet",
        "contact": "📍 Aloqa", "lang": "🇷🇺 Русский", "cancel": "❌ Bekor qilish", "logout": "🚪 Kabinetdan chiqish",
        "share": "📱 Raqamni yuborish", "unknown_course": "Hali bilmayman",
        "ask_name": "Ismingizni yozing (oʻquvchi yoki ota-ona ismi):",
        "ask_course": "Qaysi kurs sizni qiziqtiradi?",
        "ask_phone": "Telefon raqamingizni yuboring: pastdagi tugmani bosing yoki raqamni yozing.",
        "bad_phone": "Raqam notoʻgʻri koʻrinadi. Masalan: +998 90 123 45 67",
        "signed": "✅ Rahmat, {name}! Arizangiz qabul qilindi. Administrator tez orada bogʻlanadi.",
        "cancelled": "Bekor qilindi.",
        "link": ("Kabinetga kirish uchun markazda roʻyxatdan oʻtgan telefon raqamingizni yuboring "
                 "(pastdagi tugma orqali)."),
        "own_contact": "Iltimos, oʻzingizning raqamingizni pastdagi tugma orqali yuboring.",
        "not_found": "Bu raqam boʻyicha oʻquvchi topilmadi. Markaz administratoriga murojaat qiling: {phone}",
        "logged_out": "Kabinetdan chiqdingiz.",
        "no_courses": "Hozircha kurslar roʻyxati boʻsh.",
        "month": "oyiga", "debt": "Qarz", "no_debt": "Qarz yoʻq ✅", "fee": "Oylik toʻlov",
        "att": "Davomat (30 kun)", "grades": "Soʻnggi baholar", "groups": "Guruhlar",
        "address": "Manzil", "phone": "Telefon", "hours": "Ish vaqti", "menu": "Asosiy menyu",
        "forwarded": "Savolingiz administratorga yetkazildi. Tez orada javob beramiz. Telefon: {phone}",
    },
    "ru": {
        "courses": "📚 Курсы", "signup": "📝 Записаться", "cabinet": "👨‍👩‍👧 Кабинет",
        "contact": "📍 Контакты", "lang": "🇺🇿 Oʻzbekcha", "cancel": "❌ Отмена", "logout": "🚪 Выйти из кабинета",
        "share": "📱 Отправить номер", "unknown_course": "Пока не знаю",
        "ask_name": "Напишите ваше имя (ученика или родителя):",
        "ask_course": "Какой курс вас интересует?",
        "ask_phone": "Отправьте номер телефона: нажмите кнопку ниже или напишите номер.",
        "bad_phone": "Номер выглядит неверно. Например: +998 90 123 45 67",
        "signed": "✅ Спасибо, {name}! Заявка принята. Администратор скоро свяжется с вами.",
        "cancelled": "Отменено.",
        "link": "Чтобы войти в кабинет, отправьте номер телефона, указанный в центре (кнопкой ниже).",
        "own_contact": "Пожалуйста, отправьте свой номер кнопкой ниже.",
        "not_found": "Ученик с этим номером не найден. Обратитесь к администратору: {phone}",
        "logged_out": "Вы вышли из кабинета.",
        "no_courses": "Список курсов пока пуст.",
        "month": "в месяц", "debt": "Долг", "no_debt": "Долга нет ✅", "fee": "Ежемесячная оплата",
        "att": "Посещаемость (30 дней)", "grades": "Последние оценки", "groups": "Группы",
        "address": "Адрес", "phone": "Телефон", "hours": "Время работы", "menu": "Главное меню",
        "forwarded": "Ваш вопрос передан администратору. Скоро ответим. Телефон: {phone}",
    },
}


def t(lang, key, **kw):
    return T.get(lang, T["uz"])[key].format(**kw)


def money(value, lang="uz"):
    return f"{int(value or 0):,}".replace(",", " ") + (" сум" if lang == "ru" else " soʻm")


def tr(row, field, lang):
    return (row.get(f"{field}_ru") if lang == "ru" else "") or row.get(field) or ""


# ---------- Klaviaturalar ----------
def menu_kb(lang):
    return {"keyboard": [[{"text": t(lang, "courses")}, {"text": t(lang, "signup")}],
                         [{"text": t(lang, "cabinet")}, {"text": t(lang, "contact")}],
                         [{"text": t(lang, "lang")}]], "resize_keyboard": True}


def phone_kb(lang):
    return {"keyboard": [[{"text": t(lang, "share"), "request_contact": True}], [{"text": t(lang, "cancel")}]],
            "resize_keyboard": True, "one_time_keyboard": True}


def courses_kb(lang):
    titles = [tr(c, "title", lang) for c in db.all("SELECT * FROM courses WHERE active=1 ORDER BY sort, id")]
    rows = [[{"text": x} for x in titles[i:i + 2]] for i in range(0, len(titles), 2)]
    return {"keyboard": rows + [[{"text": t(lang, "unknown_course")}], [{"text": t(lang, "cancel")}]],
            "resize_keyboard": True, "one_time_keyboard": True}


# ---------- Suhbat holati ----------
def get_chat(chat_id, user):
    row = db.one("SELECT * FROM tg_chats WHERE chat_id=?", (chat_id,))
    if not row:
        lang = "ru" if (user.get("language_code") or "").startswith("ru") else "uz"
        name = " ".join(x for x in (user.get("first_name"), user.get("last_name")) if x)[:100]
        db.run("INSERT INTO tg_chats (chat_id, name, username, lang, updated_at) VALUES (?, ?, ?, ?, ?)",
               (chat_id, name, (user.get("username") or "")[:64], lang, services.now_str()))
        row = db.one("SELECT * FROM tg_chats WHERE chat_id=?", (chat_id,))
    return row


def save_chat(chat_id, **fields):
    fields["updated_at"] = services.now_str()
    sets = ", ".join(f"{k}=?" for k in fields)
    db.run(f"UPDATE tg_chats SET {sets} WHERE chat_id=?", (*fields.values(), chat_id))


def chat_data(row):
    try:
        return json.loads(row.get("data") or "{}")
    except ValueError:
        return {}


# ---------- Ma'lumot matnlari ----------
def courses_text(lang):
    rows = db.all("SELECT * FROM courses WHERE active=1 ORDER BY sort, id")
    if not rows:
        return t(lang, "no_courses")
    parts = []
    for c in rows:
        line = f"{services.course_icon(c['title'])} {tr(c, 'title', lang)} — {money(c['price'], lang)} {t(lang, 'month')}"
        extra = " · ".join(x for x in (tr(c, "duration", lang), tr(c, "level", lang)) if x)
        parts.append(line + (f"\n   {extra}" if extra else ""))
    return "\n\n".join(parts)


def contact_text(lang):
    s = services.get_settings()
    address = (s.get("address_ru") if lang == "ru" else "") or s["address"]
    hours = (s.get("work_hours_ru") if lang == "ru" else "") or s["work_hours"]
    lines = [f"🏫 {s['center_name']}", f"📍 {t(lang, 'address')}: {address}", f"📞 {t(lang, 'phone')}: {s['phone']}",
             f"🕒 {t(lang, 'hours')}: {hours}"]
    if s.get("instagram"):
        lines.append(f"📷 instagram.com/{s['instagram']}")
    return "\n".join(lines)


def welcome_text(lang):
    s = services.get_settings()
    key = "bot_welcome_ru" if lang == "ru" else "bot_welcome"
    return (s.get(key) or services.DEFAULT_SETTINGS[key]).replace("{center}", s["center_name"])


def students_by_phone(phone):
    key = services.phone_key(phone)
    if len(key) < 9:
        return []
    return [s for s in db.all("SELECT * FROM students WHERE status='active' ORDER BY full_name")
            if key in (services.phone_key(s["phone"]), services.phone_key(s["parent_phone"]))]


def cabinet_text(student, lang):
    sid = student["id"]
    bal = services.balances(sid)
    debt = sum(b["debt"] for b in bal)
    fee = sum(b["fee"] for b in bal if not b["left_at"])
    since = (services.now() - timedelta(days=30)).strftime("%Y-%m-%d")
    att = db.one("""SELECT COUNT(*) AS total, COALESCE(SUM(present),0) AS present FROM attendance
                    WHERE student_id=? AND date>=?""", (sid, since))
    grades = db.all("SELECT title, score, max_score, date FROM grades WHERE student_id=? ORDER BY date DESC, id DESC LIMIT 3",
                    (sid,))
    groups = [b["group_name"] for b in bal if not b["left_at"]]
    lines = [f"🎓 {student['full_name']}"]
    if groups:
        lines.append(f"👥 {t(lang, 'groups')}: {', '.join(groups)}")
    lines.append(f"💵 {t(lang, 'fee')}: {money(fee, lang)}")
    lines.append(f"⚠️ {t(lang, 'debt')}: {money(debt, lang)}" if debt > 0 else f"💚 {t(lang, 'no_debt')}")
    if att["total"]:
        lines.append(f"📅 {t(lang, 'att')}: {att['present']}/{att['total']} ({att['present'] * 100 // att['total']}%)")
    if grades:
        lines.append(f"📝 {t(lang, 'grades')}: " + "; ".join(f"{g['title']} {g['score']}/{g['max_score']}" for g in grades))
    return "\n".join(lines)


def linked_chats(student):
    """O'quvchiga bog'langan Telegram chatlar (o'zi yoki ota-onasi)."""
    keys = {services.phone_key(student.get("phone")), services.phone_key(student.get("parent_phone"))} - {""}
    keys = {k for k in keys if len(k) == 9}
    return [c for c in db.all("SELECT chat_id, lang, phone FROM tg_chats WHERE phone<>''")
            if services.phone_key(c["phone"]) in keys]


# ---------- Asosiy ishlov ----------
def handle_update(update):
    msg = update.get("message")
    if not msg or msg.get("chat", {}).get("type") != "private":
        return
    chat_id = str(msg["chat"]["id"])
    user = msg.get("from") or {}
    row = get_chat(chat_id, user)
    lang = row["lang"] if row["lang"] in T else "uz"
    text = (msg.get("text") or "").strip()
    contact = msg.get("contact")
    state = row.get("state") or ""

    def send(body, kb=None):
        services.tg_send(chat_id, body, kb or menu_kb(lang))

    if text.startswith("/start") or text == "/menu":
        save_chat(chat_id, state="", data="")
        return send(welcome_text(lang))
    if text in (T["uz"]["lang"], T["ru"]["lang"]):
        lang = "ru" if text == T["uz"]["lang"] else "uz"
        save_chat(chat_id, lang=lang)
        return send(welcome_text(lang))
    if text == t(lang, "cancel"):
        save_chat(chat_id, state="", data="")
        return send(t(lang, "cancelled"))

    # --- Kursga yozilish bosqichlari ---
    if state == "ask_name" and text:
        save_chat(chat_id, state="ask_course", data=json.dumps({"name": text[:100]}))
        return send(t(lang, "ask_course"), courses_kb(lang))
    if state == "ask_course" and text:
        data = chat_data(row)
        data["course"] = "" if text == t(lang, "unknown_course") else text[:100]
        save_chat(chat_id, state="ask_phone", data=json.dumps(data))
        return send(t(lang, "ask_phone"), phone_kb(lang))
    if state == "ask_phone" and (contact or text):
        phone = (contact or {}).get("phone_number") or text
        if len(services.digits(phone)) < 9:
            return send(t(lang, "bad_phone"), phone_kb(lang))
        data = chat_data(row)
        name = data.get("name") or row["name"] or "Telegram"
        username = row.get("username")
        db.insert("leads", {"name": name, "phone": phone[:30], "course": data.get("course", ""), "status": "yangi",
                            "note": "Telegram bot" + (" (RU)" if lang == "ru" else "") + (f" @{username}" if username else ""),
                            "source": "telegram", "created_at": services.now_str()})
        services.notify(f"✈️ Telegram botdan yangi ariza\n👤 {name}\n📞 {phone}\n📚 {data.get('course') or '—'}"
                        + (f"\n@{username}" if username else ""))
        save_chat(chat_id, state="", data="")
        return send(t(lang, "signed", name=name))

    # --- Kabinet ---
    if contact and state == "link":
        if str(contact.get("user_id")) != str(user.get("id")):
            return send(t(lang, "own_contact"), phone_kb(lang))  # birovning raqami bilan kirib bo'lmaydi
        found = students_by_phone(contact.get("phone_number"))
        if not found:
            save_chat(chat_id, state="")
            return send(t(lang, "not_found", phone=services.get_settings()["phone"]))
        save_chat(chat_id, state="", phone=services.digits(contact["phone_number"]))
        return send("\n\n".join(cabinet_text(s, lang) for s in found), cabinet_kb(lang))
    if text == t(lang, "cabinet"):
        found = students_by_phone(row.get("phone")) if row.get("phone") else []
        if found:
            return send("\n\n".join(cabinet_text(s, lang) for s in found), cabinet_kb(lang))
        save_chat(chat_id, state="link")
        return send(t(lang, "link"), phone_kb(lang))
    if text == t(lang, "logout"):
        save_chat(chat_id, phone="", state="")
        return send(t(lang, "logged_out"))

    # --- Menyu tugmalari ---
    if text == t(lang, "courses"):
        return send(courses_text(lang))
    if text == t(lang, "contact"):
        return send(contact_text(lang))
    if text == t(lang, "signup"):
        save_chat(chat_id, state="ask_name", data="")
        return send(t(lang, "ask_name"), {"keyboard": [[{"text": t(lang, "cancel")}]], "resize_keyboard": True})

    if not text:
        return send(t(lang, "menu"))

    # --- Erkin savol: AI administrator yoki administratorga yo'naltirish ---
    if ai.enabled():
        try:
            reply, history = ai.answer(ai.load_history(row.get("history")), text,
                                       {"username": row.get("username"), "name": row.get("name")})
            save_chat(chat_id, history=json.dumps(history, ensure_ascii=False))
            return send(reply)
        except Exception:  # AI xizmati ishlamasa ham mijoz javobsiz qolmasin
            log.exception("AI javobida xato")
    who = f"@{row['username']}" if row.get("username") else row.get("name") or chat_id
    services.notify(f"❓ Botga savol ({who}):\n{text[:1000]}")
    return send(t(lang, "forwarded", phone=services.get_settings()["phone"]))


def cabinet_kb(lang):
    kb = menu_kb(lang)
    kb["keyboard"].append([{"text": t(lang, "logout")}])
    return kb
