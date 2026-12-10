"""O'quvchi shaxsiy kabineti: guruhlar, davomat, baholar, to'lovlar."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import db, services
from .auth import student_required

bp = Blueprint("cabinet", __name__, url_prefix="/kabinet")


@bp.get("")
@bp.get("/")
@student_required
def home(student):
    sid = student["id"]
    groups = db.all("""SELECT g.*, e.discount, c.title AS course_title, t.name AS teacher_name
                       FROM enrollments e JOIN class_groups g ON g.id=e.group_id
                       LEFT JOIN courses c ON c.id=g.course_id LEFT JOIN teachers t ON t.id=g.teacher_id
                       WHERE e.student_id=? AND (e.left_at IS NULL OR e.left_at='') ORDER BY g.name""", (sid,))
    bal = services.balances(sid)
    att = db.one("SELECT COUNT(*) AS total, COALESCE(SUM(present),0) AS present FROM attendance WHERE student_id=?",
                 (sid,))
    recent_att = db.all("""SELECT a.date, a.present, g.name AS group_name FROM attendance a
                           JOIN class_groups g ON g.id=a.group_id WHERE a.student_id=?
                           ORDER BY a.date DESC LIMIT 12""", (sid,))
    grades = db.all("""SELECT gr.*, g.name AS group_name FROM grades gr JOIN class_groups g ON g.id=gr.group_id
                       WHERE gr.student_id=? ORDER BY gr.date DESC, gr.id DESC LIMIT 20""", (sid,))
    payments = db.all("""SELECT p.*, g.name AS group_name FROM payments p LEFT JOIN class_groups g ON g.id=p.group_id
                         WHERE p.student_id=? ORDER BY p.id DESC LIMIT 24""", (sid,))
    return render_template("cabinet/home.html", student=student, groups=groups, att=att, recent_att=recent_att,
                           grades=grades, payments=payments, debt=sum(b["debt"] for b in bal),
                           fee=sum(b["fee"] for b in bal if not b["left_at"]))


@bp.post("/parol")
@student_required
def change_password(student):
    old = request.form.get("old", "")
    new = request.form.get("new", "")
    if not check_password_hash(student["password_hash"], old):
        flash("Joriy parol notoʻgʻri", "error")
    elif len(new) < 6:
        flash("Yangi parol kamida 6 belgi boʻlsin", "error")
    else:
        db.update("students", student["id"], {"password_hash": generate_password_hash(new)})
        flash("Parol oʻzgartirildi", "ok")
    return redirect(url_for("cabinet.home") + "#sozlamalar")
