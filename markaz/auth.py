"""Kirish: xodimlar (admin, ustoz) va o'quvchilar uchun."""
import time
from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from . import db, services

bp = Blueprint("auth", __name__)

_attempts = {}  # ip -> [vaqtlar]; parolni taxmin qilishdan oddiy himoya


def _too_many(key, limit=8, window=600):
    now = time.time()
    hits = [t for t in _attempts.get(key, []) if now - t < window]
    _attempts[key] = hits
    return len(hits) >= limit


def _fail(key):
    _attempts.setdefault(key, []).append(time.time())


def current_user():
    uid = session.get("user_id")
    return db.one("SELECT * FROM users WHERE id=? AND active=1", (uid,)) if uid else None


def staff_required(*roles):
    def deco(view):
        @wraps(view)
        def wrapper(*a, **kw):
            user = current_user()
            if not user:
                return redirect(url_for("auth.login", next=request.path))
            if roles and user["role"] not in roles:
                abort(403)
            return view(*a, user=user, **kw)
        return wrapper
    return deco


def student_required(view):
    @wraps(view)
    def wrapper(*a, **kw):
        sid = session.get("student_id")
        student = db.one("SELECT * FROM students WHERE id=? AND status='active'", (sid,)) if sid else None
        if not student:
            return redirect(url_for("auth.student_login"))
        return view(*a, student=student, **kw)
    return wrapper


def _safe_next(target, default):
    return target if target and target.startswith("/") and not target.startswith("//") else default


def teacher_by_phone(phone, password):
    """Ustoz: telefon raqami (ustoz profilidagi) va o'z paroli bilan."""
    key = services.phone_key(phone)
    if len(key) != 9:
        return None
    rows = db.all("""SELECT u.*, t.phone AS teacher_phone FROM users u JOIN teachers t ON t.id=u.teacher_id
                     WHERE u.role='teacher' AND u.active=1 AND t.phone <> ''""")
    for u in rows:
        if services.phone_key(u["teacher_phone"]) == key and check_password_hash(u["password_hash"], password):
            return u
    return None


def _staff_login(user):
    session.clear()
    session["user_id"] = user["id"]
    default = url_for("admin.dashboard") if user["role"] == "admin" else url_for("admin.my_groups")
    return redirect(_safe_next(request.args.get("next"), default))


@bp.route("/admin/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        key = "staff:" + (request.remote_addr or "")
        if _too_many(key):
            flash("Juda koʻp urinish. 10 daqiqadan keyin qayta urinib koʻring.", "error")
            return render_template("auth/login.html", kind="staff"), 429
        username = request.form.get("username", "").strip().lower() or "admin"
        password = request.form.get("password", "")
        user = db.one("SELECT * FROM users WHERE LOWER(username)=? AND active=1", (username,))
        if user and check_password_hash(user["password_hash"], password):
            return _staff_login(user)
        if len(services.digits(username)) >= 9:  # login o'rniga telefon raqam yozilgan bo'lsa
            user = teacher_by_phone(username, password)
            if user:
                return _staff_login(user)
        _fail(key)
        flash("Login yoki parol notoʻgʻri", "error")
    return render_template("auth/login.html", kind="staff")


@bp.route("/ustoz", methods=["GET", "POST"])
@bp.route("/ustoz/kirish", methods=["GET", "POST"])
def teacher_login():
    user = current_user()
    if request.method == "GET" and user:
        return redirect(url_for("admin.dashboard") if user["role"] == "admin" else url_for("admin.my_groups"))
    if request.method == "POST":
        key = "teacher:" + (request.remote_addr or "")
        if _too_many(key):
            flash("Juda koʻp urinish. 10 daqiqadan keyin qayta urinib koʻring.", "error")
            return render_template("auth/login.html", kind="teacher"), 429
        user = teacher_by_phone(request.form.get("phone", ""), request.form.get("password", ""))
        if user:
            return _staff_login(user)
        _fail(key)
        flash("Telefon raqam yoki parol notoʻgʻri. Parolni markaz rahbaridan oling.", "error")
    return render_template("auth/login.html", kind="teacher")


@bp.post("/admin/logout")
def logout():
    user = current_user()
    session.clear()
    return redirect(url_for("auth.teacher_login" if user and user["role"] == "teacher" else "auth.login"))


@bp.route("/kabinet/kirish", methods=["GET", "POST"])
def student_login():
    if request.method == "POST":
        key = "student:" + (request.remote_addr or "")
        if _too_many(key):
            flash("Juda koʻp urinish. 10 daqiqadan keyin qayta urinib koʻring.", "error")
            return render_template("auth/login.html", kind="student"), 429
        phone = services.digits(request.form.get("phone"))[-9:]
        password = request.form.get("password", "")
        found = None
        if len(phone) == 9:
            for s in db.all("SELECT * FROM students WHERE status='active' AND password_hash <> ''"):
                if services.digits(s["phone"])[-9:] == phone and check_password_hash(s["password_hash"], password):
                    found = s
                    break
        if found:
            session.clear()
            session["student_id"] = found["id"]
            return redirect(url_for("cabinet.home"))
        _fail(key)
        flash("Telefon raqam yoki parol notoʻgʻri. Parolni markaz administratoridan oling.", "error")
    return render_template("auth/login.html", kind="student")


@bp.post("/kabinet/chiqish")
def student_logout():
    session.clear()
    return redirect(url_for("auth.student_login"))
