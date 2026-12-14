"""Guruh, davomat va baholar: admin panel va ustozlar paneli uchun umumiy mantiq."""
import re

from . import db, jobs, services

WEEKDAY_KEYS = ["du", "se", "chor", "pay", "ju", "sha", "yak"]


def group(group_id):
    return db.one("""SELECT g.*, c.title AS course_title, t.name AS teacher_name FROM class_groups g
                     LEFT JOIN courses c ON c.id=g.course_id LEFT JOIN teachers t ON t.id=g.teacher_id
                     WHERE g.id=?""", (group_id,))


def group_students(group_id):
    return db.all("""SELECT s.* FROM students s JOIN enrollments e ON e.student_id=s.id
                     WHERE e.group_id=? AND (e.left_at IS NULL OR e.left_at='') AND s.status='active'
                     ORDER BY s.full_name""", (group_id,))


def teacher_groups(teacher_id):
    return db.all("""SELECT g.*, c.title AS course_title,
                            (SELECT COUNT(*) FROM enrollments e JOIN students s ON s.id=e.student_id
                             WHERE e.group_id=g.id AND (e.left_at IS NULL OR e.left_at='') AND s.status='active') AS n,
                            (SELECT COUNT(*) FROM attendance a WHERE a.group_id=g.id AND a.date=?) AS marked_today
                     FROM class_groups g LEFT JOIN courses c ON c.id=g.course_id
                     WHERE g.teacher_id=? ORDER BY g.status, g.time, g.name""", (services.today(), teacher_id or -1))


def has_lesson_on(days_text, weekday):
    """'Du, Chor, Ju' yoki 'Du–Ju' kabi yozuvda shu hafta kuni (0=Du) bormi."""
    text = (days_text or "").lower().replace("ʻ", "").replace("'", "")
    keys = re.findall(r"[a-z]+", text)
    if not keys:
        return False
    if re.search(r"[a-z]+\s*[–—-]\s*[a-z]+", text):  # oraliq: Du–Ju
        a, b = re.findall(r"([a-z]+)\s*[–—-]\s*([a-z]+)", text)[0]
        if a in WEEKDAY_KEYS and b in WEEKDAY_KEYS:
            i, j = WEEKDAY_KEYS.index(a), WEEKDAY_KEYS.index(b)
            if i <= weekday <= j:
                return True
    return WEEKDAY_KEYS[weekday] in keys


def clean_date(value):
    value = (value or "")[:10]
    return value if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) else services.today()


def attendance_marks(group_id, date):
    return {r["student_id"]: r["present"] for r in
            db.all("SELECT student_id, present FROM attendance WHERE group_id=? AND date=?", (group_id, date))}


def save_attendance(g, date, students, present_ids):
    """Davomatni saqlaydi, rahbarga va (bugungi dars bo'lsa) ota-onalarga xabar beradi.
    Telegram orqali xabar yuborilgan ota-onalar sonini qaytaradi."""
    present = {str(x) for x in present_ids}
    for s in students:
        db.run("""INSERT INTO attendance (group_id, student_id, date, present) VALUES (?, ?, ?, ?)
                  ON CONFLICT (group_id, student_id, date) DO UPDATE SET present=excluded.present""",
               (g["id"], s["id"], date, 1 if str(s["id"]) in present else 0))
    absent = [s for s in students if str(s["id"]) not in present]
    sent = 0
    if absent:
        services.notify(f"🚫 Darsga kelmadi ({g['name']}, {date}):\n" + "\n".join(s["full_name"] for s in absent))
        if date == services.today():  # ota-onalarga faqat bugungi dars haqida xabar
            full = [db.one("SELECT * FROM students WHERE id=?", (s["id"],)) for s in absent]
            sent = jobs.absence_alerts(g, date, full)
    return sent


def save_grades(group_id, students, title, max_score, date, scores):
    """scores: {student_id: '85'}. Bo'sh qoldirilganlar saqlanmaydi. Saqlanganlar sonini qaytaradi."""
    saved = 0
    for s in students:
        raw = str(scores.get(s["id"], "")).strip()
        if raw != "":
            db.insert("grades", {"group_id": group_id, "student_id": s["id"], "date": date, "title": title,
                                 "score": min(max_score, max(0, services.to_int(raw))), "max_score": max_score})
            saved += 1
    return saved


def group_grades(group_id):
    return db.all("""SELECT gr.*, s.full_name FROM grades gr JOIN students s ON s.id=gr.student_id
                     WHERE gr.group_id=? ORDER BY gr.date DESC, gr.title, s.full_name""", (group_id,))


def group_overview(group_id):
    """Guruh sahifasi uchun: davomat foizi, soʻnggi darslar va testlar."""
    att = {r["student_id"]: r for r in db.all("""SELECT student_id, COUNT(*) AS total, SUM(present) AS present
                                                 FROM attendance WHERE group_id=? GROUP BY student_id""", (group_id,))}
    lessons = db.all("SELECT DISTINCT date FROM attendance WHERE group_id=? ORDER BY date DESC LIMIT 10", (group_id,))
    tests = db.all("""SELECT title, date, max_score, COUNT(*) AS n, AVG(score) AS avg FROM grades
                      WHERE group_id=? GROUP BY title, date, max_score ORDER BY date DESC LIMIT 10""", (group_id,))
    return att, lessons, tests
