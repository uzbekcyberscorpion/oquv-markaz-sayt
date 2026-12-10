"""Bo'sh bazaga namunaviy kontent (keyin admin paneldan o'zgartiriladi)."""
from . import db, services

COURSES = [
    ("ingliz-tili", "Ingliz tili", "Noldan B2 darajagacha: gapirish, tinglash, grammatika.",
     "Kurs davomida ingliz tilini noldan B2 darajagacha oʻrganasiz. Har bir dars amaliy mashg'ulotlarga boy.",
     "Haftasiga 3 ta dars\nA1 dan B2 gacha darajalar\nHar hafta suhbat klubi", "6 oy", "Boshlangʻich", 350000),
    ("ielts-tayyorgarlik", "IELTS tayyorgarlik", "Barcha boʻlimlar boʻyicha mashqlar va sinov imtihonlari.",
     "IELTS imtihonining toʻrt boʻlimi boʻyicha tizimli tayyorgarlik va har oylik mock imtihonlar.",
     "Listening, Reading, Writing, Speaking\nHar oy sinov imtihoni\nYozma ishlarga fikr-mulohaza", "3 oy", "B1+", 500000),
    ("matematika", "Matematika", "Maktab dasturi va abituriyentlar uchun tayyorgarlik.",
     "Maktab dasturini mustahkamlash va oliy taʼlim muassasalariga kirish testlariga tayyorgarlik.",
     "Maktab dasturi va test mashqlari\nHaftasiga 3 ta dars\nOylik nazorat ishlari", "9 oy", "Barcha darajalar", 300000),
    ("dasturlash-asoslari", "Dasturlash asoslari", "Python bilan birinchi loyihangizgacha.",
     "Python tilida dasturlash asoslarini oʻrganib, kurs oxirida oʻz loyihangizni yaratasiz.",
     "Python asoslari\nHar oy kichik loyiha\nNoldan boshlovchilar uchun", "4 oy", "Boshlangʻich", 450000),
]

TEACHERS = [
    ("Dilnoza A.", "Ingliz tili ustozi", "6 yillik tajriba"),
    ("Jasur K.", "IELTS ustozi", "5 yillik tajriba"),
    ("Malika R.", "Matematika ustozi", "8 yillik tajriba"),
    ("Sardor B.", "Dasturlash ustozi", "4 yillik tajriba"),
]

GROUPS = [  # (nom, kurs indeksi, ustoz indeksi, kunlar, vaqt)
    ("Ertalabki", 0, 0, "Du, Chor, Ju", "09:00–11:00"),
    ("Kunduzgi", 1, 1, "Se, Pay, Sha", "14:00–16:00"),
    ("Kechki", 2, 2, "Du–Ju", "18:00–20:00"),
    ("Dam olish kuni", 3, 3, "Sha, Yak", "10:00–13:00"),
]

FAQS = [
    ("Sinov darsi haqiqatan bepulmi?", "Ha. Birinchi sinov darsi bepul, keyin guruhga yozilish-yozilmaslikni oʻzingiz hal qilasiz."),
    ("Guruhda necha kishi boʻladi?", "Guruhlarda 8–10 nafar oʻquvchi boʻladi, shuning uchun har biriga eʼtibor yetadi."),
    ("Toʻlovni qanday qilish mumkin?", "Naqd, karta, Click yoki Payme orqali har oy boshida toʻlaysiz."),
    ("Darsni qoldirsam nima boʻladi?", "Ustoz qoʻshimcha material beradi, davomat esa shaxsiy kabinetingizda koʻrinadi."),
]

TESTIMONIALS = [
    ("Aziza", "Ustozlar juda eʼtiborli, 4 oyda gapirishdan qoʻrqmaydigan boʻldim.", "IELTS 7.0"),
    ("Bekzod", "Matematikadan test natijam ancha oshdi, oylik testlar juda foydali boʻldi.", "DTM 189 ball"),
    ("Madina", "Dasturlash kursidan keyin birinchi saytimni yaratdim.", "Python loyiha"),
]


def seed_content():
    course_ids, teacher_ids = [], []
    for i, (slug, title, short, desc, feats, dur, level, price) in enumerate(COURSES):
        course_ids.append(db.insert("courses", {"slug": slug, "title": title, "short": short, "description": desc,
                                                "features": feats, "duration": dur, "level": level,
                                                "price": price, "sort": i}))
    for i, (name, subject, exp) in enumerate(TEACHERS):
        teacher_ids.append(db.insert("teachers", {"name": name, "subject": subject, "experience": exp, "sort": i}))
    for name, ci, ti, days, time in GROUPS:
        price = COURSES[ci][7]
        db.insert("class_groups", {"name": f"{COURSES[ci][1]} — {name}", "course_id": course_ids[ci],
                                   "teacher_id": teacher_ids[ti], "days": days, "time": time,
                                   "price": price, "start_date": services.today(), "created_at": services.now_str()})
    for i, (q, a) in enumerate(FAQS):
        db.insert("faqs", {"question": q, "answer": a, "sort": i})
    for i, (name, text, result) in enumerate(TESTIMONIALS):
        db.insert("testimonials", {"name": name, "text": text, "result": result, "sort": i})
