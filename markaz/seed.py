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
    course_ids, teacher_ids = seed_content_courses_teachers()
    for name, ci, ti, days, time in GROUPS:
        price = COURSES[ci][7]
        db.insert("class_groups", {"name": f"{COURSES[ci][1]} — {name}", "course_id": course_ids[ci],
                                   "teacher_id": teacher_ids[ti], "days": days, "time": time,
                                   "price": price, "start_date": services.today(), "created_at": services.now_str()})
    for i, (q, a) in enumerate(FAQS):
        db.insert("faqs", {"question": q, "answer": a, "sort": i})
    for i, (name, text, result) in enumerate(TESTIMONIALS):
        db.insert("testimonials", {"name": name, "text": text, "result": result, "sort": i})


def seed_content_courses_teachers():
    course_ids, teacher_ids = [], []
    for i, (slug, title, short, desc, feats, dur, level, price) in enumerate(COURSES):
        course_ids.append(db.insert("courses", {"slug": slug, "title": title, "short": short, "description": desc,
                                                "features": feats, "duration": dur, "level": level,
                                                "price": price, "sort": i}))
    for i, (name, subject, exp) in enumerate(TEACHERS):
        teacher_ids.append(db.insert("teachers", {"name": name, "subject": subject, "experience": exp, "sort": i}))
    return course_ids, teacher_ids


# ---------- Rus tilidagi tarjimalar ----------
COURSES_RU = {
    "ingliz-tili": ("Английский язык", "С нуля до уровня B2: разговор, аудирование, грамматика.",
                    "За время курса вы изучите английский с нуля до уровня B2. Каждое занятие насыщено практикой.",
                    "3 занятия в неделю\nУровни от A1 до B2\nРазговорный клуб каждую неделю", "6 месяцев", "Начальный"),
    "ielts-tayyorgarlik": ("Подготовка к IELTS", "Практика по всем разделам и пробные экзамены.",
                           "Системная подготовка по четырём разделам IELTS и ежемесячные пробные экзамены.",
                           "Listening, Reading, Writing, Speaking\nПробный экзамен каждый месяц\nРазбор письменных работ",
                           "3 месяца", "B1+"),
    "matematika": ("Математика", "Школьная программа и подготовка абитуриентов.",
                   "Закрепление школьной программы и подготовка к вступительным тестам в вузы.",
                   "Школьная программа и тесты\n3 занятия в неделю\nЕжемесячные контрольные", "9 месяцев", "Все уровни"),
    "dasturlash-asoslari": ("Основы программирования", "От основ Python до первого проекта.",
                            "Изучите основы программирования на Python и создадите свой проект к концу курса.",
                            "Основы Python\nМини-проект каждый месяц\nДля начинающих с нуля", "4 месяца", "Начальный"),
}
TEACHERS_RU = {
    "Dilnoza A.": ("Преподаватель английского", "Опыт 6 лет"),
    "Jasur K.": ("Преподаватель IELTS", "Опыт 5 лет"),
    "Malika R.": ("Преподаватель математики", "Опыт 8 лет"),
    "Sardor B.": ("Преподаватель программирования", "Опыт 4 года"),
}
FAQS_RU = {
    FAQS[0][0]: ("Пробный урок действительно бесплатный?", "Да. Первый пробный урок бесплатный, после него вы сами решаете, записываться ли в группу."),
    FAQS[1][0]: ("Сколько человек в группе?", "В группах 8–10 учеников, поэтому каждому уделяется внимание."),
    FAQS[2][0]: ("Как можно оплатить?", "Наличными, картой, через Click или Payme в начале каждого месяца."),
    FAQS[3][0]: ("Что будет, если я пропущу урок?", "Преподаватель даст дополнительные материалы, а посещаемость видна в личном кабинете."),
}
TESTIMONIALS_RU = {
    "Aziza": ("Преподаватели очень внимательные, за 4 месяца я перестала бояться говорить.", "IELTS 7.0"),
    "Bekzod": ("Мой результат по математике заметно вырос, ежемесячные тесты очень помогли.", "DTM 189 баллов"),
    "Madina": ("После курса программирования я создала свой первый сайт.", "Проект на Python"),
}


def fill_russian():
    """Namunaviy yozuvlarga ruscha matn qo'shadi (admin o'zgartirmagan va ruschasi bo'sh bo'lsa)."""
    for slug, title, short, *_ in COURSES:
        ru = COURSES_RU[slug]
        db.run("""UPDATE courses SET title_ru=?, short_ru=?, description_ru=?, features_ru=?, duration_ru=?, level_ru=?
                  WHERE slug=? AND title=? AND short=? AND title_ru=''""", (*ru, slug, title, short))
    for name, subject, _ in TEACHERS:
        db.run("UPDATE teachers SET subject_ru=?, experience_ru=? WHERE name=? AND subject=? AND subject_ru=''",
               (*TEACHERS_RU[name], name, subject))
    for question, _ in FAQS:
        db.run("UPDATE faqs SET question_ru=?, answer_ru=? WHERE question=? AND question_ru=''",
               (*FAQS_RU[question], question))
    for name, text, _ in TESTIMONIALS:
        db.run("UPDATE testimonials SET text_ru=?, result_ru=? WHERE name=? AND text=? AND text_ru=''",
               (*TESTIMONIALS_RU[name], name, text))
