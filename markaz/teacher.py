"""Ustozlar paneli (/teachers): admin paneldan alohida, faqat ustozlar uchun.

Ustoz login (yoki telefon raqami) va o'z paroli bilan kiradi. Bu yerda faqat o'z guruhlari:
bugungi darslar, o'quvchilar ro'yxati, davomat, baholar va o'z parolini o'zgartirish.
To'lovlar, qarzlar va boshqa boshqaruv bo'limlari bu panelda yo'q.
"""
from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import auth, db, lessons, services

bp = Blueprint("teacher", __name__, url_prefix="/teachers")
WEEKDAY_NAMES = ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"]


def current_teacher():
    uid = session.get("teacher_uid")
    if not uid:
        return None
    return db.one("""SELECT u.*, t.name AS teacher_name, t.subject AS subject FROM users u
                     LEFT JOIN teachers t ON t.id=u.teacher_id
                     WHERE u.id=? AND u.active=1 AND u.role='teacher'""", (uid,))


def teacher_required(view):
    @wraps(view)
    def wrapper(*a, **kw):
        teacher = current_teacher()
        if not teacher:
            return redirect(url_for("teacher.login", next=request.path))
        return view(*a, teacher=teacher, **kw)
    return wrapper


def find_teacher(login, password):
    """Login (foydalanuvchi nomi) yoki ustoz profilidagi telefon raqami + parol."""
    login = (login or "").strip()
    user = db.one("SELECT * FROM users WHERE LOWER(username)=? AND active=1 AND role='teacher'", (login.lower(),))
    if user and check_password_hash(user["password_hash"], password):
        return user
    if len(services.digits(login)) >= 9:
        return auth.teacher_by_phone(login, password)
    return None


def sign_in(user):
    session.pop("user_id", None)  # admin sessiyasi bilan aralashmasin
    session["teacher_uid"] = user["id"]
    target = request.args.get("next") or ""
    return redirect(target if target.startswith("/teachers") else url_for("teacher.home"))


def _own_group(teacher, group_id):
    g = lessons.group(group_id)
    if not g or not teacher["teacher_id"] or g["teacher_id"] != teacher["teacher_id"]:
        abort(404)  # boshqa ustozning guruhi borligini ham bildirmaymiz
    return g


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET" and current_teacher():
        return redirect(url_for("teacher.home"))
    if request.method == "POST":
        key = "teacher:" + (request.remote_addr or "")
        if auth._too_many(key):
            flash("Juda koʻp urinish. 10 daqiqadan keyin qayta urinib koʻring.", "error")
            return render_template("teacher/login.html"), 429
        user = find_teacher(request.form.get("login"), request.form.get("password", ""))
        if user:
            return sign_in(user)
        auth._fail(key)
        flash("Login yoki parol notoʻgʻri. Parolni markaz rahbaridan oling.", "error")
    return render_template("teacher/login.html")


@bp.post("/chiqish")
def logout():
    session.pop("teacher_uid", None)
    return redirect(url_for("teacher.login"))


@bp.get("/")
@teacher_required
def home(teacher):
    groups = lessons.teacher_groups(teacher["teacher_id"])
    active = [g for g in groups if g["status"] == "active"]
    weekday = services.now().weekday()
    today_groups = [g for g in active if lessons.has_lesson_on(g["days"], weekday)]
    return render_template("teacher/home.html", teacher=teacher, groups=groups, active=active,
                           today_groups=today_groups, students=sum(g["n"] for g in active),
                           weekday=WEEKDAY_NAMES[weekday], today=services.today())


@bp.get("/guruhlar")
@teacher_required
def groups(teacher):
    return render_template("teacher/groups.html", teacher=teacher,
                           groups=lessons.teacher_groups(teacher["teacher_id"]), today=services.today())


@bp.get("/guruhlar/<int:group_id>")
@teacher_required
def group(teacher, group_id):
    g = _own_group(teacher, group_id)
    att, recent, tests = lessons.group_overview(group_id)
    return render_template("teacher/group.html", teacher=teacher, g=g, students=lessons.group_students(group_id),
                           att=att, lessons=recent, tests=tests, today=services.today())


@bp.route("/guruhlar/<int:group_id>/davomat", methods=["GET", "POST"])
@teacher_required
def attendance(teacher, group_id):
    g = _own_group(teacher, group_id)
    date = lessons.clean_date(request.values.get("date"))
    students = lessons.group_students(group_id)
    if request.method == "POST":
        sent = lessons.save_attendance(g, date, students, request.form.getlist("present"))
        if sent:
            flash(f"{sent} ta ota-onaga Telegram orqali xabar yuborildi", "ok")
        flash(f"{date} davomati saqlandi", "ok")
        return redirect(url_for("teacher.attendance", group_id=group_id, date=date))
    return render_template("teacher/attendance.html", teacher=teacher, g=g, students=students,
                           marks=lessons.attendance_marks(group_id, date), date=date)


@bp.route("/guruhlar/<int:group_id>/baholar", methods=["GET", "POST"])
@teacher_required
def grades(teacher, group_id):
    g = _own_group(teacher, group_id)
    students = lessons.group_students(group_id)
    if request.method == "POST":
        title = request.form.get("title", "").strip()[:100]
        if not title:
            flash("Test nomini kiriting", "error")
            return redirect(url_for("teacher.grades", group_id=group_id))
        max_score = max(1, services.to_int(request.form.get("max_score"), 100))
        date = lessons.clean_date(request.form.get("date"))
        saved = lessons.save_grades(group_id, students, title, max_score, date,
                                    {s["id"]: request.form.get(f"score_{s['id']}", "") for s in students})
        flash(f"{saved} ta natija saqlandi", "ok")
        return redirect(url_for("teacher.grades", group_id=group_id))
    return render_template("teacher/grades.html", teacher=teacher, g=g, students=students,
                           rows=lessons.group_grades(group_id), today=services.today())


@bp.post("/baholar/<int:grade_id>/ochirish")
@teacher_required
def grade_delete(teacher, grade_id):
    gr = db.one("SELECT * FROM grades WHERE id=?", (grade_id,)) or abort(404)
    _own_group(teacher, gr["group_id"])
    db.run("DELETE FROM grades WHERE id=?", (grade_id,))
    flash("Natija oʻchirildi", "ok")
    return redirect(url_for("teacher.grades", group_id=gr["group_id"]))


@bp.route("/parol", methods=["GET", "POST"])
@teacher_required
def password(teacher):
    if request.method == "POST":
        new = request.form.get("new", "")
        if not check_password_hash(teacher["password_hash"], request.form.get("current", "")):
            flash("Hozirgi parol notoʻgʻri", "error")
        elif len(new) < 6:
            flash("Yangi parol kamida 6 ta belgidan iborat boʻlsin", "error")
        elif new != request.form.get("repeat", ""):
            flash("Yangi parollar bir xil emas", "error")
        else:
            db.update("users", teacher["id"], {"password_hash": generate_password_hash(new)})
            flash("Parol oʻzgartirildi", "ok")
            return redirect(url_for("teacher.home"))
    return render_template("teacher/password.html", teacher=teacher)
