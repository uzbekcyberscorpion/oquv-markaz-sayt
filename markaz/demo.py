"""Namoyish (demo) rejimi: mijozlarga ko'rsatish uchun to'liq to'ldirilgan namunaviy markaz.

Yoqish: hostingda DEMO_MODE=1. Shunda:
- bo'sh bazaga (va har oy boshida) namunaviy ma'lumotlar yuklanadi: o'quvchilar, to'lovlar, davomat,
  baholar, xarajatlar, arizalar, botga ulangan ota-onalar;
- "demo" (admin), "ustoz" (ustoz) va namunaviy o'quvchi loginlari ochiladi: hamma narsani (parollarni ham)
  o'zgartirib sinash mumkin, "asl holiga qaytarish" tugmasi esa hammasini — ma'lumotlar, sozlamalar va
  parollarni — boshlang'ich holatga qaytaradi (tugma kirish sahifalarida ham bor);
- saytning tepasida "bu namuna sayt" degan yozuv chiqadi.
"""
import random
from datetime import timedelta

from flask import Blueprint, current_app, flash, redirect, request, session
from werkzeug.security import generate_password_hash

from . import db, seed, services

DEMO_USERS = ("demo", "ustoz")
STUDENT_PHONE = "+998 90 000 00 01"   # namunaviy o'quvchi kabineti uchun

EXTRA_COURSES = [  # seed.COURSES ga qo'shimcha
    ("rus-tili", "Rus tili", "Erkin muloqot va grammatika, maktab oʻquvchilari va kattalar uchun.",
     "Rus tilida erkin gapirish, toʻgʻri yozish va grammatikani amaliy mashgʻulotlar orqali oʻrganasiz.",
     "Haftasiga 3 ta dars\nSuhbat amaliyoti\nOylik nazorat", "6 oy", "Barcha darajalar", 300000,
     ("Русский язык", "Свободное общение и грамматика для школьников и взрослых.", "", "", "6 месяцев", "Все уровни"),
     ("Russian", "Fluent speaking and grammar for school students and adults.", "6 months", "All levels")),
    ("mental-arifmetika", "Mental arifmetika", "5–12 yoshli bolalar uchun tez hisoblash va diqqat.",
     "Abakus yordamida tez hisoblash, xotira va diqqatni rivojlantirish.",
     "Haftasiga 2 ta dars\nOʻyin shaklida\nHar oy musobaqa", "8 oy", "5–12 yosh", 280000,
     ("Ментальная арифметика", "Быстрый счёт и внимание для детей 5–12 лет.", "", "", "8 месяцев", "5–12 лет"),
     ("Mental arithmetic", "Fast calculation and focus for children aged 5–12.", "8 months", "Ages 5–12")),
]
EXTRA_TEACHERS = [("Nodira S.", "Rus tili ustozi", "7 yillik tajriba", "Преподаватель русского", "Опыт 7 лет",
                   "Russian teacher", "7 years of experience"),
                  ("Ulugʻbek T.", "Mental arifmetika ustozi", "3 yillik tajriba", "Преподаватель ментальной арифметики",
                   "Опыт 3 года", "Mental arithmetic teacher", "3 years of experience")]
GROUPS = [  # (nom, kurs slug, ustoz indeksi, kunlar, vaqt, o'quvchilar soni)
    ("Ertalabki", "ingliz-tili", 0, "Du, Chor, Ju", "09:00–11:00", 8),
    ("Kechki", "ingliz-tili", 0, "Du, Chor, Ju", "17:00–19:00", 7),
    ("Kunduzgi", "ielts-tayyorgarlik", 1, "Se, Pay, Sha", "14:00–16:00", 6),
    ("Intensiv", "ielts-tayyorgarlik", 1, "Du, Chor, Ju", "19:00–21:00", 5),
    ("Abituriyent", "matematika", 2, "Se, Pay, Sha", "16:00–18:00", 7),
    ("Python", "dasturlash-asoslari", 3, "Sha, Yak", "10:00–13:00", 5),
    ("Boshlovchi", "rus-tili", 4, "Du, Chor, Ju", "15:00–16:30", 5),
    ("Bolalar", "mental-arifmetika", 5, "Se, Pay", "15:00–16:00", 6),
]
MALE = ["Aziz", "Jasur", "Sardor", "Bekzod", "Javohir", "Otabek", "Doniyor", "Akmal", "Sherzod", "Bobur", "Islom",
        "Asilbek", "Ulugʻbek", "Temur", "Shoxrux", "Abdulloh", "Behruz", "Muhammad", "Elbek", "Sanjar", "Jamshid",
        "Rustam", "Firdavs", "Alisher"]
FEMALE = ["Malika", "Dilnoza", "Madina", "Nilufar", "Shahzoda", "Sevara", "Zarina", "Gulnoza", "Kamola", "Feruza",
          "Mohira", "Diyora", "Nodira", "Laylo", "Munisa", "Charos", "Sabina", "Oydin", "Robiya", "Iroda", "Zilola",
          "Maftuna", "Xadicha", "Ruxshona"]
SURNAMES = ["Karimov", "Rahimov", "Toshmatov", "Yusupov", "Aliyev", "Qodirov", "Ergashev", "Nazarov", "Saidov",
            "Mirzayev", "Xolmatov", "Abdullayev", "Usmonov", "Hamidov", "Sobirov", "Rasulov"]


def _name(rnd, first=None):
    female = first in FEMALE if first else rnd.random() < 0.5
    first = first or rnd.choice(FEMALE if female else MALE)
    return f"{first} {rnd.choice(SURNAMES)}{'a' if female else ''}"


LEAD_NOTES = ["Kechki guruh soʻradi", "Sinov darsiga yozildi", "Narxni soʻradi", "Ota-onasi qoʻngʻiroq qildi",
              "Telegram AI bot. IELTS 6.5 maqsad", "Telegram AI bot. 10 yoshli farzandi uchun", "Instagram'dan",
              "Dam olish kunlari qulay", ""]


def enabled():
    return bool(current_app.config.get("DEMO_MODE"))


def editable():
    """Demo rejimida o'zgartirish yoqilganmi (admin paneldagi tugma bilan almashtiriladi)."""
    return enabled() and services.get_settings().get("demo_editable", "1") == "1"


def is_demo_user(user):
    return enabled() and bool(user) and user.get("username") in DEMO_USERS


def password():
    return current_app.config.get("DEMO_PASSWORD") or "demo2026"


def _months_back(n):
    y, m = map(int, services.this_month().split("-"))
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return out[::-1]


def _phone(rnd, prefix=None):
    return f"+998 {prefix or rnd.choice(['90', '91', '93', '94', '97', '99', '88', '33'])} " \
           f"{rnd.randint(100, 999)} {rnd.randint(10, 99)} {rnd.randint(10, 99)}"


# Asl holiga qaytarishda saqlanadigan sozlamalar (sayt egasining hisoblagichlari va demo rejimi tugmasi)
KEEP_SETTINGS = ("google_verification", "yandex_verification", "yandex_metrika", "google_analytics",
                 "demo_editable")


def _wipe():
    for table in ("attendance", "grades", "payments", "enrollments", "students", "class_groups", "leads",
                  "expenses", "tg_chats", "faqs", "testimonials", "news", "courses", "teachers"):
        db.run(f"DELETE FROM {table}")
    db.run("DELETE FROM sent_log WHERE key NOT LIKE ?", ("demo-load:%",))
    db.run(f"DELETE FROM settings WHERE key NOT IN ({', '.join('?' * len(KEEP_SETTINGS))})", KEEP_SETTINGS)
    _reset_users()


def _reset_users():
    """Sinov paytida qo'shilgan yoki o'zgartirilgan hisoblar: faqat "admin" qoladi va uning paroli
    ADMIN_PASSWORD ga qaytadi; demo loginlar load() da qaytadan yaratiladi."""
    admin_pw = current_app.config.get("ADMIN_PASSWORD")
    if not admin_pw:  # admin paroli berilmagan: haqiqiy adminlarga tegmaymiz
        db.run("DELETE FROM users WHERE username IN (?, ?) OR role<>?", (*DEMO_USERS, "admin"))
        return
    db.run("DELETE FROM users WHERE username<>?", ("admin",))
    values = {"password_hash": generate_password_hash(admin_pw), "role": "admin", "active": 1, "teacher_id": None,
              "full_name": "Administrator"}
    if db.one("SELECT id FROM users WHERE username=?", ("admin",)):
        db.run("UPDATE users SET password_hash=?, role=?, active=?, teacher_id=?, full_name=? WHERE username=?",
               (*values.values(), "admin"))
    else:
        db.insert("users", {"username": "admin", "created_at": services.now_str(), **values})


def load():
    """Namunaviy markaz ma'lumotlarini qaytadan yaratadi (eskilari o'chiriladi)."""
    rnd = random.Random(2026)
    _wipe()
    today = services.now()
    months = _months_back(6)

    # --- Sozlamalar ---
    for key, value in {
        "center_name": "Ilm Nuri Oʻquv Markazi", "brand_main": "Ilm Nuri", "brand_accent": "Academy",
        "hero_title": "Bilim — kelajak sari birinchi qadam",
        "hero_text": "Ingliz tili, IELTS, matematika, rus tili, dasturlash va mental arifmetika kurslari. "
                     "Kichik guruhlar, tajribali ustozlar va qulay jadval.",
        "hero_text_ru": "Курсы английского, IELTS, математики, русского языка, программирования и ментальной "
                        "арифметики. Небольшие группы, опытные преподаватели и удобное расписание.",
        "hero_text_en": "English, IELTS, math, Russian, programming and mental arithmetic courses. "
                        "Small groups, experienced teachers and a convenient schedule.",
        "stat_students": "450+", "stat_teachers": "6", "stat_years": "5 yil", "stat_years_ru": "5 лет",
        "stat_years_en": "5 years",
        "address": "Toshkent sh., namuna manzil", "address_ru": "г. Ташкент, адрес-пример",
        "address_en": "Tashkent, sample address",
        "phone": current_app.config.get("DEMO_PHONE") or "+998 00 000 00 00",
        "ai_info": "Birinchi sinov darsi bepul. Aka-uka va opa-singillarga 10% chegirma. "
                   "Toʻlov naqd, karta, Click yoki Payme orqali.",
    }.items():
        services.save_setting(key, value)

    # --- Kurslar va ustozlar ---
    seed.seed_content_courses_teachers()
    for i, (q, a) in enumerate(seed.FAQS):
        db.insert("faqs", {"question": q, "answer": a, "sort": i})
    for i, (name, text, result) in enumerate(seed.TESTIMONIALS):
        db.insert("testimonials", {"name": name, "text": text, "result": result, "sort": i})
    for i, (slug, title, short, desc, feats, dur, level, price, ru, en) in enumerate(EXTRA_COURSES):
        db.insert("courses", {"slug": slug, "title": title, "short": short, "description": desc, "features": feats,
                              "duration": dur, "level": level, "price": price, "sort": 10 + i,
                              "title_ru": ru[0], "short_ru": ru[1], "duration_ru": ru[4], "level_ru": ru[5],
                              "title_en": en[0], "short_en": en[1], "duration_en": en[2], "level_en": en[3]})
    for i, (name, subject, exp, subject_ru, exp_ru, subject_en, exp_en) in enumerate(EXTRA_TEACHERS):
        db.insert("teachers", {"name": name, "subject": subject, "experience": exp, "sort": 10 + i,
                               "subject_ru": subject_ru, "experience_ru": exp_ru,
                               "subject_en": subject_en, "experience_en": exp_en})
    seed.fill_russian()
    seed.fill_english()
    courses = {c["slug"]: c for c in db.all("SELECT * FROM courses")}
    teachers = db.all("SELECT * FROM teachers ORDER BY sort, id")

    # --- Guruhlar va o'quvchilar ---
    names = [_name(rnd, f) for f in MALE + FEMALE]
    rnd.shuffle(names)
    students, idx = [], 0
    for gname, slug, ti, days, time, count in GROUPS:
        c = courses[slug]
        start = months[0] + "-01"
        gid = db.insert("class_groups", {"name": f"{c['title']} — {gname}", "course_id": c["id"],
                                         "teacher_id": teachers[ti]["id"], "days": days, "time": time,
                                         "room": f"{rnd.randint(1, 3)}0{rnd.randint(1, 5)}", "price": c["price"],
                                         "start_date": start, "created_at": start + " 09:00"})
        for _ in range(count):
            r = rnd.random()  # ko'pchilik markaz ochilganidan beri o'qiydi, qolganlari keyin qo'shilgan
            joined = months[0] if r < 0.6 else months[-1] if r > 0.92 else rnd.choice(months[1:-1])
            phone = STUDENT_PHONE if idx == 0 else _phone(rnd)
            sid = db.insert("students", {
                "full_name": names[idx % len(names)], "phone": phone, "parent_phone": _phone(rnd),
                "birth_date": f"{rnd.randint(2008, 2016)}-0{rnd.randint(1, 9)}-1{rnd.randint(0, 9)}",
                "password_hash": generate_password_hash(password()) if idx == 0 else "",
                "status": "active", "created_at": f"{joined}-0{rnd.randint(1, 9)} 10:00"})
            discount = rnd.choice([0] * 8 + [10, 20])
            db.insert("enrollments", {"student_id": sid, "group_id": gid, "joined_at": joined + "-01",
                                      "discount": discount})
            students.append({"id": sid, "group_id": gid, "price": c["price"], "discount": discount,
                             "joined": joined, "days": days})
            idx += 1

    # --- To'lovlar: ko'pchilik vaqtida to'laydi, bir qismi qarzdor ---
    methods = ["naqd", "naqd", "karta", "click", "click", "payme"]
    income = {m: 0 for m in months}
    for s in students:
        fee = services.monthly_fee(s["price"], s["discount"])
        late = rnd.random() < 0.1
        for m in months:
            if m < s["joined"]:
                continue
            if m == months[-1] and (late or rnd.random() < 0.12):
                continue  # shu oy hali to'lamaganlar
            if late and m == months[-2] and rnd.random() < 0.5:
                continue
            amount = fee if rnd.random() > 0.03 else fee // 2
            day = min(28, rnd.randint(1, 10))
            if m == months[-1]:
                day = min(day, today.day)
            db.insert("payments", {"student_id": s["id"], "group_id": s["group_id"], "amount": amount, "month": m,
                                   "method": rnd.choice(methods), "created_at": f"{m}-{day:02d} 1{rnd.randint(0, 8)}:00",
                                   "created_by": "admin"})
            income[m] += amount

    # --- Davomat (oxirgi 4 hafta, guruh kunlariga ko'ra) ---
    day_map = {"Du": 0, "Se": 1, "Chor": 2, "Pay": 3, "Ju": 4, "Sha": 5, "Yak": 6}
    for s in students:
        parts = s["days"].replace("–", ",").replace(" ", "").split(",")
        if s["days"].startswith("Du–Ju"):
            weekdays = {0, 1, 2, 3, 4}
        else:
            weekdays = {day_map[p] for p in parts if p in day_map}
        good = rnd.random() < 0.85
        for back in range(28, -1, -1):
            d = today - timedelta(days=back)
            if d.weekday() in weekdays and d.strftime("%Y-%m") >= s["joined"]:
                present = rnd.random() < (0.95 if good else 0.7)
                db.insert("attendance", {"group_id": s["group_id"], "student_id": s["id"],
                                         "date": d.strftime("%Y-%m-%d"), "present": int(present)})

    # --- Baholar (oylik nazorat ishlari) ---
    for s in students:
        level = rnd.randint(60, 92)
        for m in months[-3:]:
            if m >= s["joined"] and m < months[-1]:
                db.insert("grades", {"group_id": s["group_id"], "student_id": s["id"], "date": f"{m}-25",
                                     "title": "Oylik nazorat", "score": min(100, max(40, level + rnd.randint(-8, 8))),
                                     "max_score": 100})

    # --- Xarajatlar ---
    for m in months:
        is_now = m == months[-1]
        rows = [("ijara", 3_500_000, "Bino ijarasi"), ("kommunal", rnd.randint(6, 9) * 100_000, "Svet, gaz, internet"),
                ("reklama", rnd.choice([800_000, 1_000_000, 1_500_000]), "Instagram reklama"),
                ("oylik", round(income[m] * 0.35, -5) if not is_now else 0, "Ustozlar oyligi")]
        if rnd.random() < 0.4:
            rows.append(("jihoz", rnd.choice([400_000, 650_000, 1_200_000]), "Kitoblar va doska"))
        for cat, amount, note in rows:
            if amount and not (is_now and cat == "oylik"):
                db.insert("expenses", {"date": f"{m}-{rnd.randint(1, max(1, min(25, today.day)) if is_now else 25):02d}",
                                       "category": cat, "amount": amount, "note": note,
                                       "created_at": services.now_str(), "created_by": "admin"})

    # --- Arizalar ---
    titles = [c["title"] for c in courses.values()]
    statuses = ["yangi"] * 4 + ["boglanildi"] * 3 + ["sinov"] * 2 + ["yozildi"] * 4 + ["rad"]
    sources = ["sayt"] * 4 + ["telegram"] * 3 + ["ai"] * 3 + [""]
    for i in range(34):
        when = today - timedelta(days=int(rnd.random() ** 1.6 * 55), hours=rnd.randint(0, 9))
        status = "yangi" if i < 3 else rnd.choice(statuses)
        db.insert("leads", {"name": _name(rnd), "phone": _phone(rnd),
                            "course": rnd.choice(titles), "status": status, "note": rnd.choice(LEAD_NOTES),
                            "source": rnd.choice(sources), "created_at": when.strftime("%Y-%m-%d %H:%M")})

    # --- Telegram botga ulangan ota-onalar ---
    for s in db.all("SELECT parent_phone FROM students ORDER BY id")[::2]:
        db.run("INSERT INTO tg_chats (chat_id, name, lang, phone, updated_at) VALUES (?, ?, ?, ?, ?)",
               (str(rnd.randint(10**8, 10**9)), "Ota-ona", rnd.choice(["uz", "uz", "ru"]),
                services.digits(s["parent_phone"]), services.now_str()))

    # --- Demo loginlar (parol hamma uchun bir xil, eslab qolish oson) ---
    pw = generate_password_hash(password())
    db.insert("users", {"username": "demo", "password_hash": pw, "role": "admin", "full_name": "Demo administrator",
                        "created_at": services.now_str()})
    db.insert("users", {"username": "ustoz", "password_hash": pw, "role": "teacher",
                        "full_name": teachers[0]["name"], "teacher_id": teachers[0]["id"],
                        "created_at": services.now_str()})
    services.save_setting("demo_loaded", services.this_month())


def refresh_if_needed():
    """Demo rejimida: bo'sh bazaga yoki yangi oy boshlanganda ma'lumotlarni yangilaydi (sanalar eskirmasin).
    Bir nechta jarayon bir vaqtda ishga tushsa ham faqat bittasi yuklaydi."""
    month = services.this_month()
    if enabled() and services.get_settings().get("demo_loaded") != month and services.once(f"demo-load:{month}"):
        load()
        return True
    return False


# ---------- Demo loginlar: to'liq sinash yoki faqat ko'rish (admin paneldagi tugma) ----------
ALLOWED_POSTS = ("/admin/login", "/admin/logout", "/kabinet/kirish", "/kabinet/chiqish", "/ustoz", "/ustoz/kirish",
                 "/teachers/login", "/teachers/chiqish", "/demo/tiklash")


def guard():
    if not enabled() or request.method != "POST" or request.path in ALLOWED_POSTS:
        return None
    if editable():
        return None
    if request.path.startswith(("/admin", "/teachers")):
        uid = session.get("teacher_uid" if request.path.startswith("/teachers") else "user_id")
        user = db.one("SELECT username FROM users WHERE id=?", (uid,)) if uid else None
        blocked = is_demo_user(user)
    else:
        blocked = request.path.startswith("/kabinet") and bool(session.get("student_id"))
    if blocked:
        flash("Demo rejimida oʻzgartirish oʻchirilgan — bu faqat koʻrish uchun.", "error")
        return redirect(request.referrer or request.path)
    return None


def context():
    if not enabled():
        return {"on": False}
    return {"on": True, "editable": editable(), "password": password(), "student_phone": STUDENT_PHONE,
            "contact": (current_app.config.get("DEMO_CONTACT") or "").lstrip("@")}


# ---------- Kirish sahifalaridagi "asl holiga qaytarish" tugmasi ----------
bp = Blueprint("demo", __name__)


def reset():
    """Hammasini asl holiga qaytaradi. Kim kirgan bo'lsa, sessiyasi saqlanadi (hisob qayta yaratilgan bo'lsa ham)."""
    who = {}
    for key in ("user_id", "teacher_uid"):
        if session.get(key):
            row = db.one("SELECT username FROM users WHERE id=?", (session[key],))
            who[key] = row and row["username"]
    load()
    for key, username in who.items():
        row = db.one("SELECT id FROM users WHERE username=? AND active=1", (username,)) if username else None
        if row:
            session[key] = row["id"]
        else:
            session.pop(key, None)
    if session.get("student_id"):
        row = db.one("SELECT id FROM students WHERE phone=?", (STUDENT_PHONE,))
        session["student_id"] = row["id"]  # o'quvchilar qayta yaratildi — namunaviy o'quvchiga o'tadi


@bp.post("/demo/tiklash")
def public_reset():
    """Parollar almashtirilib hech kim kira olmay qolsa ham: kirish sahifasidan hammasini tiklash."""
    if not enabled():
        return ("", 404)
    back = request.form.get("next", "")
    back = back if back.startswith("/") and not back.startswith("//") else "/admin/login"
    if not services.once(f"demo-load:reset:{services.now_str()[:16]}"):
        flash("Hozirgina tiklandi — bir daqiqadan keyin yana urinib koʻring.", "error")
        return redirect(back)
    reset()
    flash(f"Hammasi asl holiga qaytarildi. Parollar: {password()}", "ok")
    return redirect(back)
