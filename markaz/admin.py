"""Admin panel (CRM): arizalar, o'quvchilar, guruhlar, davomat, baholar, to'lovlar, kontent."""
import csv
import io
import re
import secrets

from flask import Blueprint, Response, abort, current_app, flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from . import ai, bot, db, demo, hooks, jobs, services
from .auth import staff_required

bp = Blueprint("admin", __name__, url_prefix="/admin")

admin_only = staff_required("admin")
any_staff = staff_required("admin", "teacher")


def form(name, default=""):
    return request.form.get(name, default).strip()


def back(default):
    return redirect(request.form.get("back") or request.referrer or default)


def csv_response(filename, header, rows):
    buf = io.StringIO()
    buf.write("﻿")  # Excel o'zbekcha harflarni to'g'ri ochishi uchun
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(header)
    writer.writerows(rows)
    return Response(buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


# ---------- Bosh sahifa ----------
@bp.get("")
@bp.get("/")
@admin_only
def dashboard(user):
    month = services.this_month()
    debts = services.debtors()
    stats = {
        "new_leads": db.scalar("SELECT COUNT(*) AS n FROM leads WHERE status='yangi'"),
        "students": db.scalar("SELECT COUNT(*) AS n FROM students WHERE status='active'"),
        "groups": db.scalar("SELECT COUNT(*) AS n FROM class_groups WHERE status='active'"),
        "month_income": db.scalar("SELECT COALESCE(SUM(amount),0) AS s FROM payments WHERE month=?", (month,)),
        "month_spent": db.scalar("SELECT COALESCE(SUM(amount),0) AS s FROM expenses WHERE date LIKE ?", (month + "%",)),
        "debt_total": sum(d["debt"] for d in debts),
        "debtors": len({d["student_id"] for d in debts}),
    }
    income = db.all("""SELECT month, SUM(amount) AS total FROM payments
                       GROUP BY month ORDER BY month DESC LIMIT 6""")[::-1]
    peak = max([r["total"] for r in income] or [1])
    return render_template("admin/dashboard.html", user=user, stats=stats, income=income, peak=peak or 1,
                           leads=db.all("SELECT * FROM leads ORDER BY id DESC LIMIT 6"), debts=debts[:6])


@bp.post("/demo/qayta-yuklash")
@admin_only
def demo_reload(user):
    if not demo.enabled():
        abort(404)
    demo.load()
    flash("Namunaviy maʼlumotlar qaytadan yaratildi", "ok")
    return redirect(url_for("admin.dashboard"))


# ---------- Arizalar ----------
@bp.get("/arizalar")
@admin_only
def leads(user):
    status = request.args.get("status")
    q = request.args.get("q", "").strip()
    sql, params = "SELECT * FROM leads WHERE 1=1", []
    if status in services.LEAD_STATUSES:
        sql += " AND status=?"
        params.append(status)
    if q:
        sql += " AND (LOWER(name) LIKE ? OR phone LIKE ?)"
        params += [f"%{q.lower()}%", f"%{q}%"]
    rows = db.all(sql + " ORDER BY id DESC LIMIT 500", tuple(params))
    counts = {r["status"]: r["n"] for r in db.all("SELECT status, COUNT(*) AS n FROM leads GROUP BY status")}
    groups = db.all("SELECT id, name FROM class_groups WHERE status='active' ORDER BY name")
    return render_template("admin/leads.html", user=user, leads=rows, counts=counts, total=sum(counts.values()),
                           current=status, q=q, groups=groups)


@bp.post("/arizalar/<int:lead_id>")
@admin_only
def update_lead(user, lead_id):
    status = form("status")
    if status not in services.LEAD_STATUSES:
        abort(400)
    db.run("UPDATE leads SET status=?, note=? WHERE id=?", (status, form("note")[:300], lead_id))
    return back(url_for("admin.leads"))


@bp.post("/arizalar/<int:lead_id>/oquvchi")
@admin_only
def lead_to_student(user, lead_id):
    lead = db.one("SELECT * FROM leads WHERE id=?", (lead_id,)) or abort(404)
    existing = db.one("SELECT id FROM students WHERE lead_id=?", (lead_id,))
    if existing:
        return redirect(url_for("admin.student", student_id=existing["id"]))
    sid = db.insert("students", {"full_name": lead["name"], "phone": lead["phone"], "lead_id": lead_id,
                                 "status": "active", "created_at": services.now_str()})
    group_id = services.to_int(form("group_id"))
    if group_id:
        db.insert("enrollments", {"student_id": sid, "group_id": group_id, "joined_at": services.today()})
    db.run("UPDATE leads SET status='yozildi' WHERE id=?", (lead_id,))
    flash(f"{lead['name']} oʻquvchilar roʻyxatiga qoʻshildi", "ok")
    return redirect(url_for("admin.student", student_id=sid))


@bp.post("/arizalar/<int:lead_id>/ochirish")
@admin_only
def delete_lead(user, lead_id):
    db.run("DELETE FROM leads WHERE id=?", (lead_id,))
    flash("Ariza oʻchirildi", "ok")
    return redirect(url_for("admin.leads"))


@bp.get("/arizalar.csv")
@admin_only
def leads_csv(user):
    rows = db.all("SELECT * FROM leads ORDER BY id DESC")
    return csv_response("arizalar.csv", ["ID", "Ism", "Telefon", "Kurs", "Holat", "Izoh", "Sana"],
                        [[r["id"], r["name"], r["phone"], r["course"], services.LEAD_STATUSES.get(r["status"], r["status"]),
                          r["note"], r["created_at"]] for r in rows])


# ---------- O'quvchilar ----------
@bp.get("/oquvchilar")
@admin_only
def students(user):
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "active")
    group_id = services.to_int(request.args.get("group"))
    sql = "SELECT DISTINCT s.* FROM students s LEFT JOIN enrollments e ON e.student_id=s.id WHERE 1=1"
    params = []
    if status in ("active", "left"):
        sql += " AND s.status=?"
        params.append(status)
    if group_id:
        sql += " AND e.group_id=? AND (e.left_at IS NULL OR e.left_at='')"
        params.append(group_id)
    if q:
        sql += " AND (LOWER(s.full_name) LIKE ? OR s.phone LIKE ?)"
        params += [f"%{q.lower()}%", f"%{q}%"]
    rows = db.all(sql + " ORDER BY s.full_name", tuple(params))
    debt = {}
    for b in services.balances():
        debt[b["student_id"]] = debt.get(b["student_id"], 0) + b["debt"]
    groups_of = {}
    for r in db.all("""SELECT e.student_id, g.name FROM enrollments e JOIN class_groups g ON g.id=e.group_id
                       WHERE e.left_at IS NULL OR e.left_at=''"""):
        groups_of.setdefault(r["student_id"], []).append(r["name"])
    return render_template("admin/students.html", user=user, students=rows, debt=debt, groups_of=groups_of,
                           q=q, status=status, group_id=group_id,
                           groups=db.all("SELECT id, name FROM class_groups ORDER BY name"))


def _student_data():
    return {"full_name": form("full_name")[:120], "phone": form("phone")[:30],
            "parent_phone": form("parent_phone")[:30], "birth_date": form("birth_date")[:10],
            "note": form("note")[:500], "status": "left" if form("status") == "left" else "active"}


@bp.route("/oquvchilar/yangi", methods=["GET", "POST"])
@admin_only
def student_new(user):
    if request.method == "POST":
        data = _student_data()
        if len(data["full_name"]) < 2 or len(services.digits(data["phone"])) < 9:
            flash("Ism va telefon raqamni toʻgʻri kiriting", "error")
            return render_template("admin/student_form.html", user=user, s=data,
                                   groups=db.all("SELECT * FROM class_groups WHERE status='active' ORDER BY name"))
        data["created_at"] = services.now_str()
        sid = db.insert("students", data)
        group_id = services.to_int(form("group_id"))
        if group_id:
            db.insert("enrollments", {"student_id": sid, "group_id": group_id, "joined_at": services.today(),
                                      "discount": min(100, max(0, services.to_int(form("discount"))))})
        flash("Oʻquvchi qoʻshildi", "ok")
        return redirect(url_for("admin.student", student_id=sid))
    return render_template("admin/student_form.html", user=user, s={},
                           groups=db.all("SELECT * FROM class_groups WHERE status='active' ORDER BY name"))


@bp.route("/oquvchilar/<int:student_id>/tahrir", methods=["GET", "POST"])
@admin_only
def student_edit(user, student_id):
    s = db.one("SELECT * FROM students WHERE id=?", (student_id,)) or abort(404)
    if request.method == "POST":
        data = _student_data()
        if len(data["full_name"]) < 2 or len(services.digits(data["phone"])) < 9:
            flash("Ism va telefon raqamni toʻgʻri kiriting", "error")
        else:
            db.update("students", student_id, data)
            flash("Saqlandi", "ok")
            return redirect(url_for("admin.student", student_id=student_id))
    return render_template("admin/student_form.html", user=user, s=s, groups=[])


@bp.get("/oquvchilar/<int:student_id>")
@admin_only
def student(user, student_id):
    s = db.one("SELECT * FROM students WHERE id=?", (student_id,)) or abort(404)
    enrollments = db.all("""SELECT e.*, g.name AS group_name, g.price, g.days, g.time, t.name AS teacher_name
                            FROM enrollments e JOIN class_groups g ON g.id=e.group_id
                            LEFT JOIN teachers t ON t.id=g.teacher_id WHERE e.student_id=? ORDER BY e.id""",
                         (student_id,))
    bal = {b["group_id"]: b for b in services.balances(student_id)}
    payments = db.all("""SELECT p.*, g.name AS group_name FROM payments p
                         LEFT JOIN class_groups g ON g.id=p.group_id WHERE p.student_id=? ORDER BY p.id DESC""",
                      (student_id,))
    att = db.one("""SELECT COUNT(*) AS total, COALESCE(SUM(present),0) AS present
                    FROM attendance WHERE student_id=?""", (student_id,))
    grades = db.all("""SELECT gr.*, g.name AS group_name FROM grades gr JOIN class_groups g ON g.id=gr.group_id
                       WHERE gr.student_id=? ORDER BY gr.date DESC, gr.id DESC LIMIT 30""", (student_id,))
    groups = db.all("SELECT id, name, price FROM class_groups WHERE status='active' ORDER BY name")
    return render_template("admin/student.html", user=user, s=s, enrollments=enrollments, bal=bal,
                           payments=payments, att=att, grades=grades, groups=groups,
                           month=services.this_month(), today=services.today())


@bp.post("/oquvchilar/<int:student_id>/guruh")
@admin_only
def student_enroll(user, student_id):
    group_id = services.to_int(form("group_id"))
    if not group_id or not db.one("SELECT id FROM class_groups WHERE id=?", (group_id,)):
        abort(400)
    discount = min(100, max(0, services.to_int(form("discount"))))
    joined = form("joined_at") or services.today()
    existing = db.one("SELECT id FROM enrollments WHERE student_id=? AND group_id=?", (student_id, group_id))
    if existing:
        db.update("enrollments", existing["id"], {"left_at": "", "discount": discount, "joined_at": joined})
    else:
        db.insert("enrollments", {"student_id": student_id, "group_id": group_id,
                                  "joined_at": joined, "discount": discount})
    flash("Guruhga qoʻshildi", "ok")
    return redirect(url_for("admin.student", student_id=student_id))


@bp.post("/oquvchilar/<int:student_id>/guruh/<int:enrollment_id>")
@admin_only
def student_enrollment_update(user, student_id, enrollment_id):
    e = db.one("SELECT * FROM enrollments WHERE id=? AND student_id=?", (enrollment_id, student_id)) or abort(404)
    action = form("action")
    if action == "leave":
        db.update("enrollments", e["id"], {"left_at": services.today()})
        flash("Oʻquvchi guruhdan chiqarildi", "ok")
    elif action == "return":
        db.update("enrollments", e["id"], {"left_at": ""})
    else:
        db.update("enrollments", e["id"], {"discount": min(100, max(0, services.to_int(form("discount"))))})
        flash("Chegirma saqlandi", "ok")
    return redirect(url_for("admin.student", student_id=student_id))


@bp.post("/oquvchilar/<int:student_id>/parol")
@admin_only
def student_password(user, student_id):
    password = form("password")
    if len(password) < 6:
        flash("Parol kamida 6 ta belgidan iborat boʻlsin", "error")
    else:
        db.update("students", student_id, {"password_hash": generate_password_hash(password)})
        flash("Kabinet paroli oʻrnatildi. Oʻquvchi telefon raqami va shu parol bilan kiradi.", "ok")
    return redirect(url_for("admin.student", student_id=student_id))


@bp.post("/oquvchilar/<int:student_id>/ochirish")
@admin_only
def student_delete(user, student_id):
    db.run("DELETE FROM students WHERE id=?", (student_id,))
    flash("Oʻquvchi oʻchirildi", "ok")
    return redirect(url_for("admin.students"))


@bp.get("/oquvchilar.csv")
@admin_only
def students_csv(user):
    debt = {}
    for b in services.balances():
        debt[b["student_id"]] = debt.get(b["student_id"], 0) + b["debt"]
    rows = db.all("SELECT * FROM students ORDER BY full_name")
    return csv_response("oquvchilar.csv", ["ID", "F.I.Sh", "Telefon", "Ota-ona telefoni", "Tug'ilgan sana",
                                           "Holat", "Qarz", "Qo'shilgan"],
                        [[r["id"], r["full_name"], r["phone"], r["parent_phone"], r["birth_date"],
                          "Faol" if r["status"] == "active" else "Ketgan", debt.get(r["id"], 0), r["created_at"]]
                         for r in rows])


# ---------- To'lovlar ----------
@bp.post("/oquvchilar/<int:student_id>/tolov")
@admin_only
def payment_add(user, student_id):
    amount = services.to_int(form("amount"))
    month = form("month")[:7] or services.this_month()
    method = form("method") if form("method") in services.PAY_METHODS else "naqd"
    if amount <= 0:
        flash("Summani toʻgʻri kiriting", "error")
        return redirect(url_for("admin.student", student_id=student_id))
    s = db.one("SELECT full_name FROM students WHERE id=?", (student_id,)) or abort(404)
    db.insert("payments", {"student_id": student_id, "group_id": services.to_int(form("group_id")) or None,
                           "amount": amount, "month": month, "method": method, "note": form("note")[:200],
                           "created_at": services.now_str(), "created_by": user["username"]})
    services.notify(f"💰 Toʻlov qabul qilindi\n👤 {s['full_name']}\n💵 {services.money(amount)} ({month})")
    flash(f"{services.money(amount)} toʻlov qabul qilindi", "ok")
    return redirect(url_for("admin.student", student_id=student_id))


@bp.post("/tolovlar/<int:payment_id>/ochirish")
@admin_only
def payment_delete(user, payment_id):
    db.run("DELETE FROM payments WHERE id=?", (payment_id,))
    flash("Toʻlov oʻchirildi", "ok")
    return back(url_for("admin.payments"))


@bp.get("/tolovlar")
@admin_only
def payments(user):
    month = request.args.get("month") or services.this_month()
    rows = db.all("""SELECT p.*, s.full_name, g.name AS group_name FROM payments p
                     JOIN students s ON s.id=p.student_id LEFT JOIN class_groups g ON g.id=p.group_id
                     WHERE p.month=? ORDER BY p.id DESC""", (month,))
    by_method = {}
    for r in rows:
        by_method[r["method"]] = by_method.get(r["method"], 0) + r["amount"]
    if request.args.get("format") == "csv":
        return csv_response(f"tolovlar-{month}.csv", ["Sana", "O'quvchi", "Guruh", "Oy", "Summa", "Usul", "Izoh", "Kim"],
                            [[r["created_at"], r["full_name"], r["group_name"] or "", r["month"], r["amount"],
                              services.PAY_METHODS.get(r["method"], r["method"]), r["note"], r["created_by"]]
                             for r in rows])
    return render_template("admin/payments.html", user=user, rows=rows, month=month,
                           total=sum(r["amount"] for r in rows), by_method=by_method)


@bp.get("/qarzdorlar")
@admin_only
def debtors(user):
    rows = services.debtors()
    linked = {r["student_id"] for r in rows
              if bot.linked_chats(db.one("SELECT * FROM students WHERE id=?", (r["student_id"],)))}
    return render_template("admin/debtors.html", user=user, rows=rows, total=sum(r["debt"] for r in rows),
                           linked=linked, bot_on=bool(current_app.config.get("BOT_TOKEN")))


@bp.post("/qarzdorlar/eslatma")
@admin_only
def debtors_remind(user):
    if not current_app.config.get("BOT_TOKEN"):
        flash("Telegram bot ulanmagan (BOT_TOKEN)", "error")
    else:
        n = jobs.debt_reminders()
        flash(f"{n} ta eslatma yuborildi" if n else "Yangi eslatma yoʻq: bu oy hammasiga yuborilgan yoki "
              "qarzdorlar botga ulanmagan", "ok")
    return redirect(url_for("admin.debtors"))


# ---------- Xarajatlar ----------
@bp.route("/xarajatlar", methods=["GET", "POST"])
@admin_only
def expenses(user):
    if request.method == "POST":
        amount = services.to_int(form("amount"))
        date = form("date")[:10] or services.today()
        category = form("category") if form("category") in services.EXPENSE_CATEGORIES else "boshqa"
        if amount <= 0 or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
            flash("Summa va sanani toʻgʻri kiriting", "error")
        else:
            db.insert("expenses", {"date": date, "category": category, "amount": amount, "note": form("note")[:200],
                                   "created_at": services.now_str(), "created_by": user["username"]})
            flash(f"{services.money(amount)} xarajat yozildi", "ok")
        return redirect(url_for("admin.expenses", month=date[:7]))
    month = (request.args.get("month") or services.this_month())[:7]
    rows = db.all("SELECT * FROM expenses WHERE date LIKE ? ORDER BY date DESC, id DESC", (month + "%",))
    by_cat = {}
    for r in rows:
        by_cat[r["category"]] = by_cat.get(r["category"], 0) + r["amount"]
    if request.args.get("format") == "csv":
        return csv_response(f"xarajatlar-{month}.csv", ["Sana", "Turi", "Summa", "Izoh", "Kim"],
                            [[r["date"], services.EXPENSE_CATEGORIES.get(r["category"], r["category"]), r["amount"],
                              r["note"], r["created_by"]] for r in rows])
    return render_template("admin/expenses.html", user=user, rows=rows, month=month, today=services.today(),
                           total=sum(r["amount"] for r in rows), by_cat=sorted(by_cat.items(), key=lambda x: -x[1]))


@bp.post("/xarajatlar/<int:expense_id>/ochirish")
@admin_only
def expense_delete(user, expense_id):
    db.run("DELETE FROM expenses WHERE id=?", (expense_id,))
    flash("Xarajat oʻchirildi", "ok")
    return back(url_for("admin.expenses"))


# ---------- Moliya va o'sish hisoboti ----------
def _last_months(n=12):
    y, m = map(int, services.this_month().split("-"))
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    return out[::-1]


@bp.get("/hisobot")
@admin_only
def report(user):
    months = _last_months(12)
    income = {r["month"]: r["s"] for r in db.all("SELECT month, SUM(amount) AS s FROM payments GROUP BY month")}
    spent = {}
    for r in db.all("SELECT date, amount FROM expenses"):
        spent[r["date"][:7]] = spent.get(r["date"][:7], 0) + r["amount"]
    leads, won = {}, {}
    for r in db.all("SELECT created_at, status FROM leads"):
        k = r["created_at"][:7]
        leads[k] = leads.get(k, 0) + 1
        won[k] = won.get(k, 0) + (r["status"] == "yozildi")
    joined = {}
    for r in db.all("SELECT created_at FROM students"):
        joined[r["created_at"][:7]] = joined.get(r["created_at"][:7], 0) + 1
    rows = [{"month": m, "income": int(income.get(m) or 0), "spent": spent.get(m, 0), "leads": leads.get(m, 0),
             "won": won.get(m, 0), "joined": joined.get(m, 0)} for m in months]
    for r in rows:
        r["profit"] = r["income"] - r["spent"]
    while len(rows) > 3 and not any(rows[0][k] for k in ("income", "spent", "leads", "joined")):
        rows.pop(0)  # tizim ishlatilmagan boshlang'ich oylarni ko'rsatmaymiz
    peak = max([max(r["income"], r["spent"]) for r in rows] + [1])
    sources = db.all("""SELECT source, COUNT(*) AS n, SUM(CASE WHEN status='yozildi' THEN 1 ELSE 0 END) AS won
                        FROM leads GROUP BY source ORDER BY n DESC""")
    courses = db.all("""SELECT c.title, COUNT(DISTINCT e.student_id) AS students FROM courses c
                        LEFT JOIN class_groups g ON g.course_id=c.id
                        LEFT JOIN enrollments e ON e.group_id=g.id AND (e.left_at IS NULL OR e.left_at='')
                        GROUP BY c.id, c.title ORDER BY students DESC""")
    total = {k: sum(r[k] for r in rows) for k in ("income", "spent", "profit", "leads", "won")}
    return render_template("admin/report.html", user=user, rows=rows, peak=peak, sources=sources,
                           courses=courses, total=total)


# ---------- Telegram bot va AI ----------
BOT_SETTINGS = [("bot_welcome", "Botdagi salomlashuv matni"), ("bot_welcome_ru", "🇷🇺 Salomlashuv (rus tilida)"),
                ("ai_info", "AI administrator uchun qoʻshimcha maʼlumot"), ("report_time", "Kunlik hisobot vaqti"),
                ("reminder_day", "Qarz eslatmasi har oyning nechanchi kuni")]


@bp.route("/bot", methods=["GET", "POST"])
@admin_only
def bot_settings(user):
    if request.method == "POST":
        for key, _ in BOT_SETTINGS:
            value = form(key)[:3000]
            if key == "report_time" and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
                value = "09:00"
            if key == "reminder_day":
                value = str(min(28, max(0, services.to_int(value))))
            services.save_setting(key, value)
        for key in ("ai_enabled", "absence_notify"):
            services.save_setting(key, "1" if request.form.get(key) else "0")
        flash("Bot sozlamalari saqlandi", "ok")
        return redirect(url_for("admin.bot_settings"))
    cfg = current_app.config
    stats = {"chats": db.scalar("SELECT COUNT(*) AS n FROM tg_chats"),
             "linked": db.scalar("SELECT COUNT(*) AS n FROM tg_chats WHERE phone<>''"),
             "leads": db.scalar("SELECT COUNT(*) AS n FROM leads WHERE source IN ('telegram', 'ai')"),
             "ai_leads": db.scalar("SELECT COUNT(*) AS n FROM leads WHERE source='ai'")}
    live = not cfg.get("TESTING")
    webhook = hooks.webhook_info() if cfg.get("BOT_TOKEN") and live else {}
    names = {}  # botlarning @username lari (Telegram'dan)
    for key in ("BOT_TOKEN", "ADMIN_BOT_TOKEN"):
        if cfg.get(key) and live:
            me = services.tg_api("getMe", {}, timeout=5, token=cfg[key]) or {}
            names[key] = (me.get("result") or {}).get("username", "")
    return render_template("admin/bot.html", user=user, fields=BOT_SETTINGS, stats=stats,
                           webhook=webhook, webhook_url=hooks.base_url() + "/api/telegram",
                           cron_url=hooks.base_url() + "/api/cron?key=" + hooks.cron_key(),
                           secret_fixed=cfg.get("SECRET_KEY_FIXED") or cfg.get("TESTING"),
                           bot_on=bool(cfg.get("BOT_TOKEN")), chat_on=bool(cfg.get("CHAT_ID")),
                           admin_bot_on=bool(cfg.get("ADMIN_BOT_TOKEN")), names=names,
                           report_on=bool(services.admin_bot_token() and cfg.get("CHAT_ID")),
                           ai_key=bool(cfg.get("ANTHROPIC_API_KEY")), ai_model=cfg.get("AI_MODEL"),
                           report_preview=jobs.daily_report())


@bp.post("/bot/webhook")
@admin_only
def bot_webhook(user):
    if not current_app.config.get("BOT_TOKEN"):
        flash("Avval BOT_TOKEN ni hosting sozlamalariga yozing", "error")
    else:
        res = hooks.set_webhook() or {}
        if res.get("ok"):
            flash("Bot saytga ulandi (webhook). Telegram'da botga /start yozib tekshiring.", "ok")
        else:
            flash(f"Telegram rad etdi: {res.get('description') or 'javob yoʻq'}", "error")
    return redirect(url_for("admin.bot_settings"))


@bp.post("/bot/hisobot")
@admin_only
def bot_send_report(user):
    if not services.admin_bot_token() or not current_app.config.get("CHAT_ID"):
        flash("ADMIN_BOT_TOKEN (yoki BOT_TOKEN) va CHAT_ID hosting sozlamalarida yozilmagan", "error")
    else:
        res = jobs.send_daily_report() or {}
        if res.get("ok") or current_app.config.get("TESTING"):
            flash("Hisobot Telegram'ga yuborildi", "ok")
        else:
            flash("Telegram rad etdi: " + (res.get("description") or "javob yoʻq")
                  + ". Hisobot botiga Telegram'da /start yozganingizni va CHAT_ID toʻgʻriligini tekshiring.", "error")
    return redirect(url_for("admin.bot_settings"))


@bp.post("/bot/sinov")
@admin_only
def bot_ai_test(user):
    question = form("question")[:500]
    answer = ""
    if not current_app.config.get("ANTHROPIC_API_KEY"):
        flash("ANTHROPIC_API_KEY .env faylida yozilmagan", "error")
    elif question:
        try:
            answer, _ = ai.answer([], question, {"username": "admin-sinov"})
        except Exception as e:  # kalit noto'g'ri, tarmoq va h.k.
            flash(f"AI xizmatiga ulanib boʻlmadi: {type(e).__name__}", "error")
    return render_template("admin/bot_test.html", user=user, question=question, answer=answer)


# ---------- Guruhlar ----------
def _can_access_group(user, group):
    return user["role"] == "admin" or (user["teacher_id"] and group["teacher_id"] == user["teacher_id"])


def _group_or_404(user, group_id):
    g = db.one("""SELECT g.*, c.title AS course_title, t.name AS teacher_name FROM class_groups g
                  LEFT JOIN courses c ON c.id=g.course_id LEFT JOIN teachers t ON t.id=g.teacher_id
                  WHERE g.id=?""", (group_id,)) or abort(404)
    if not _can_access_group(user, g):
        abort(403)
    return g


def _group_students(group_id):
    return db.all("""SELECT s.* FROM students s JOIN enrollments e ON e.student_id=s.id
                     WHERE e.group_id=? AND (e.left_at IS NULL OR e.left_at='') AND s.status='active'
                     ORDER BY s.full_name""", (group_id,))


@bp.get("/guruhlar")
@any_staff
def groups(user):
    sql = """SELECT g.*, c.title AS course_title, t.name AS teacher_name,
                    (SELECT COUNT(*) FROM enrollments e JOIN students s ON s.id=e.student_id
                     WHERE e.group_id=g.id AND (e.left_at IS NULL OR e.left_at='') AND s.status='active') AS n
             FROM class_groups g LEFT JOIN courses c ON c.id=g.course_id
             LEFT JOIN teachers t ON t.id=g.teacher_id"""
    if user["role"] == "admin":
        rows = db.all(sql + " ORDER BY g.status, g.name")
    else:
        rows = db.all(sql + " WHERE g.teacher_id=? ORDER BY g.status, g.name", (user["teacher_id"] or -1,))
    return render_template("admin/groups.html", user=user, groups=rows)


# Ustozlar kirgandan keyin ochiladigan sahifa
bp.add_url_rule("/mening-guruhlarim", "my_groups", groups)


def _group_data():
    return {"name": form("name")[:100], "course_id": services.to_int(form("course_id")) or None,
            "teacher_id": services.to_int(form("teacher_id")) or None, "days": form("days")[:60],
            "time": form("time")[:40], "room": form("room")[:40], "price": services.to_int(form("price")),
            "start_date": form("start_date")[:10], "status": "finished" if form("status") == "finished" else "active"}


@bp.route("/guruhlar/yangi", methods=["GET", "POST"])
@bp.route("/guruhlar/<int:group_id>/tahrir", methods=["GET", "POST"])
@admin_only
def group_form(user, group_id=None):
    g = db.one("SELECT * FROM class_groups WHERE id=?", (group_id,)) if group_id else {}
    if group_id and not g:
        abort(404)
    if request.method == "POST":
        data = _group_data()
        if len(data["name"]) < 2:
            flash("Guruh nomini kiriting", "error")
            g = {**(g or {}), **data}
        else:
            if group_id:
                db.update("class_groups", group_id, data)
            else:
                data["created_at"] = services.now_str()
                group_id = db.insert("class_groups", data)
            flash("Guruh saqlandi", "ok")
            return redirect(url_for("admin.group", group_id=group_id))
    return render_template("admin/group_form.html", user=user, g=g,
                           courses=db.all("SELECT id, title, price FROM courses ORDER BY sort, id"),
                           teachers=db.all("SELECT id, name FROM teachers ORDER BY sort, id"))


@bp.post("/guruhlar/<int:group_id>/ochirish")
@admin_only
def group_delete(user, group_id):
    db.run("DELETE FROM class_groups WHERE id=?", (group_id,))
    flash("Guruh oʻchirildi", "ok")
    return redirect(url_for("admin.groups"))


@bp.get("/guruhlar/<int:group_id>")
@any_staff
def group(user, group_id):
    g = _group_or_404(user, group_id)
    students_ = _group_students(group_id)
    bal = {b["student_id"]: b for b in services.balances() if b["group_id"] == group_id}
    att = {r["student_id"]: r for r in db.all("""SELECT student_id, COUNT(*) AS total, SUM(present) AS present
                                                 FROM attendance WHERE group_id=? GROUP BY student_id""", (group_id,))}
    lessons = db.all("SELECT DISTINCT date FROM attendance WHERE group_id=? ORDER BY date DESC LIMIT 10", (group_id,))
    tests = db.all("""SELECT title, date, max_score, COUNT(*) AS n, AVG(score) AS avg FROM grades
                      WHERE group_id=? GROUP BY title, date, max_score ORDER BY date DESC LIMIT 10""", (group_id,))
    return render_template("admin/group.html", user=user, g=g, students=students_, bal=bal, att=att,
                           lessons=lessons, tests=tests, today=services.today())


@bp.route("/guruhlar/<int:group_id>/davomat", methods=["GET", "POST"])
@any_staff
def attendance(user, group_id):
    g = _group_or_404(user, group_id)
    date = (request.values.get("date") or "")[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        date = services.today()
    students_ = _group_students(group_id)
    if request.method == "POST":
        present = set(request.form.getlist("present"))
        for s in students_:
            db.run("""INSERT INTO attendance (group_id, student_id, date, present) VALUES (?, ?, ?, ?)
                      ON CONFLICT (group_id, student_id, date) DO UPDATE SET present=excluded.present""",
                   (group_id, s["id"], date, 1 if str(s["id"]) in present else 0))
        absent = [s for s in students_ if str(s["id"]) not in present]
        if absent:
            services.notify(f"🚫 Darsga kelmadi ({g['name']}, {date}):\n" + "\n".join(s["full_name"] for s in absent))
            if date == services.today():  # ota-onalarga faqat bugungi dars haqida xabar
                full = [db.one("SELECT * FROM students WHERE id=?", (s["id"],)) for s in absent]
                sent = jobs.absence_alerts(g, date, full)
                if sent:
                    flash(f"{sent} ta ota-onaga Telegram orqali xabar yuborildi", "ok")
        flash(f"{date} davomati saqlandi", "ok")
        return redirect(url_for("admin.attendance", group_id=group_id, date=date))
    marks = {r["student_id"]: r["present"] for r in
             db.all("SELECT student_id, present FROM attendance WHERE group_id=? AND date=?", (group_id, date))}
    return render_template("admin/attendance.html", user=user, g=g, students=students_, marks=marks, date=date)


@bp.route("/guruhlar/<int:group_id>/baholar", methods=["GET", "POST"])
@any_staff
def grades(user, group_id):
    g = _group_or_404(user, group_id)
    students_ = _group_students(group_id)
    if request.method == "POST":
        title = form("title")[:100]
        max_score = max(1, services.to_int(form("max_score"), 100))
        date = form("date")[:10] or services.today()
        if not title:
            flash("Test nomini kiriting", "error")
            return redirect(url_for("admin.grades", group_id=group_id))
        saved = 0
        for s in students_:
            raw = form(f"score_{s['id']}")
            if raw != "":
                db.insert("grades", {"group_id": group_id, "student_id": s["id"], "date": date, "title": title,
                                     "score": min(max_score, max(0, services.to_int(raw))), "max_score": max_score})
                saved += 1
        flash(f"{saved} ta natija saqlandi", "ok")
        return redirect(url_for("admin.grades", group_id=group_id))
    rows = db.all("""SELECT gr.*, s.full_name FROM grades gr JOIN students s ON s.id=gr.student_id
                     WHERE gr.group_id=? ORDER BY gr.date DESC, gr.title, s.full_name""", (group_id,))
    return render_template("admin/grades.html", user=user, g=g, students=students_, rows=rows,
                           today=services.today())


@bp.post("/baholar/<int:grade_id>/ochirish")
@any_staff
def grade_delete(user, grade_id):
    gr = db.one("SELECT * FROM grades WHERE id=?", (grade_id,)) or abort(404)
    _group_or_404(user, gr["group_id"])
    db.run("DELETE FROM grades WHERE id=?", (grade_id,))
    return redirect(url_for("admin.grades", group_id=gr["group_id"]))


# ---------- Kontent: umumiy CRUD ----------
# (maydon, sarlavha, turi). Turlar: text, textarea, int, bool, url
CONTENT = {
    "kurslar": {"table": "courses", "title": "Kurslar", "one": "kurs", "order": "sort, id", "slug": "title",
                "list": ["title", "duration", "price", "active"],
                "fields": [("title", "Nomi", "text"), ("short", "Qisqa tavsif", "text"),
                           ("description", "Batafsil tavsif", "textarea"),
                           ("features", "Afzalliklar (har biri yangi qatorda)", "textarea"),
                           ("duration", "Davomiyligi", "text"), ("level", "Daraja", "text"),
                           ("price", "Oylik narx (soʻm)", "int"), ("sort", "Tartib raqami", "int"),
                           ("active", "Saytda koʻrsatish", "bool"),
                           ("title_ru", "🇷🇺 Nomi (rus tilida)", "text"), ("short_ru", "🇷🇺 Qisqa tavsif", "text"),
                           ("description_ru", "🇷🇺 Batafsil tavsif", "textarea"),
                           ("features_ru", "🇷🇺 Afzalliklar (har biri yangi qatorda)", "textarea"),
                           ("duration_ru", "🇷🇺 Davomiyligi", "text"), ("level_ru", "🇷🇺 Daraja", "text")]},
    "ustozlar": {"table": "teachers", "title": "Ustozlar", "one": "ustoz", "order": "sort, id",
                 "list": ["name", "subject", "experience", "active"],
                 "fields": [("name", "Ismi", "text"), ("subject", "Fani", "text"),
                            ("experience", "Tajribasi", "text"), ("bio", "Qisqacha maʼlumot", "textarea"),
                            ("photo_url", "Rasm havolasi (URL)", "url"), ("phone", "Telefon (saytda chiqmaydi)", "text"),
                            ("sort", "Tartib raqami", "int"), ("active", "Saytda koʻrsatish", "bool"),
                            ("subject_ru", "🇷🇺 Fani (rus tilida)", "text"), ("experience_ru", "🇷🇺 Tajribasi", "text"),
                            ("bio_ru", "🇷🇺 Qisqacha maʼlumot", "textarea")]},
    "fikrlar": {"table": "testimonials", "title": "Natijalar va fikrlar", "one": "fikr", "order": "sort, id",
                "list": ["name", "result", "active"],
                "fields": [("name", "Oʻquvchi ismi", "text"), ("result", "Natija (masalan IELTS 7.0)", "text"),
                           ("text", "Fikri", "textarea"), ("sort", "Tartib raqami", "int"),
                           ("active", "Saytda koʻrsatish", "bool"),
                           ("result_ru", "🇷🇺 Natija (rus tilida)", "text"), ("text_ru", "🇷🇺 Fikri", "textarea")]},
    "savollar": {"table": "faqs", "title": "Koʻp beriladigan savollar", "one": "savol", "order": "sort, id",
                 "list": ["question"],
                 "fields": [("question", "Savol", "text"), ("answer", "Javob", "textarea"),
                            ("sort", "Tartib raqami", "int"),
                            ("question_ru", "🇷🇺 Savol (rus tilida)", "text"), ("answer_ru", "🇷🇺 Javob", "textarea")]},
    "yangiliklar": {"table": "news", "title": "Yangiliklar va eʼlonlar", "one": "yangilik", "order": "id DESC",
                    "slug": "title", "list": ["title", "created_at", "published"],
                    "fields": [("title", "Sarlavha", "text"), ("body", "Matn", "textarea"),
                               ("published", "Eʼlon qilingan", "bool"),
                               ("title_ru", "🇷🇺 Sarlavha (rus tilida)", "text"), ("body_ru", "🇷🇺 Matn", "textarea")]},
}
# Har bir 🇷🇺 maydonning 🇬🇧 inglizcha jufti (title_ru -> title_en)
for _spec in CONTENT.values():
    _spec["fields"] += [(key[:-3] + "_en", label.replace("🇷🇺", "🇬🇧").replace("rus tilida", "ingliz tilida"), kind)
                        for key, label, kind in _spec["fields"] if key.endswith("_ru")]

LABELS = {"title": "Nomi", "duration": "Davomiyligi", "price": "Narx", "active": "Saytda", "name": "Ism",
          "subject": "Fan", "experience": "Tajriba", "result": "Natija", "question": "Savol",
          "created_at": "Sana", "published": "Eʼlon"}


def _content(kind):
    return CONTENT.get(kind) or abort(404)


@bp.get("/kontent/<kind>")
@admin_only
def content_list(user, kind):
    c = _content(kind)
    rows = db.all(f"SELECT * FROM {c['table']} ORDER BY {c['order']}")
    cabinets = set()
    if kind == "ustozlar":
        cabinets = {r["teacher_id"] for r in db.all("SELECT teacher_id FROM users WHERE role='teacher' AND active=1")}
    return render_template("admin/content_list.html", user=user, c=c, kind=kind, rows=rows,
                           labels=LABELS, sections=CONTENT, cabinets=cabinets)


@bp.route("/kontent/<kind>/yangi", methods=["GET", "POST"])
@bp.route("/kontent/<kind>/<int:item_id>", methods=["GET", "POST"])
@admin_only
def content_form(user, kind, item_id=None):
    c = _content(kind)
    item = db.one(f"SELECT * FROM {c['table']} WHERE id=?", (item_id,)) if item_id else {}
    if item_id and not item:
        abort(404)
    if request.method == "POST":
        data = {}
        for name, _, ftype in c["fields"]:
            if ftype == "bool":
                data[name] = 1 if request.form.get(name) else 0
            elif ftype == "int":
                data[name] = services.to_int(form(name))
            elif ftype == "url":
                val = form(name)[:500]
                data[name] = val if val.startswith(("https://", "http://", "/")) or not val else ""
            else:
                data[name] = form(name)[:5000]
        first = c["fields"][0][0]
        if len(data[first]) < 2:
            flash(f"«{c['fields'][0][1]}» maydonini toʻldiring", "error")
            item = {**(item or {}), **data}
        else:
            if c.get("slug"):
                data["slug"] = services.unique_slug(c["table"], data[c["slug"]], exclude_id=item_id)
            if c["table"] == "news" and not item_id:
                data["created_at"] = services.now_str()
            if item_id:
                db.update(c["table"], item_id, data)
            else:
                db.insert(c["table"], data)
            flash("Saqlandi", "ok")
            return redirect(url_for("admin.content_list", kind=kind))
    account = teacher_account(item_id) if kind == "ustozlar" and item_id else None
    return render_template("admin/content_form.html", user=user, c=c, kind=kind, item=item or {}, sections=CONTENT,
                           account=account)


# ---------- Ustoz kabineti: har bir ustozga alohida parol ----------
PASSWORD_ABC = "abcdefghjkmnpqrstuvwxyz23456789"  # adashtiradigan belgilarsiz (0/o, 1/l/i)


def teacher_account(teacher_id):
    return db.one("SELECT * FROM users WHERE teacher_id=? AND role='teacher' ORDER BY active DESC, id LIMIT 1",
                  (teacher_id,))


@bp.post("/ustozlar/<int:teacher_id>/kabinet")
@admin_only
def teacher_cabinet(user, teacher_id):
    t = db.one("SELECT * FROM teachers WHERE id=?", (teacher_id,)) or abort(404)
    back = redirect(url_for("admin.content_form", kind="ustozlar", item_id=teacher_id) + "#kabinet")
    account = teacher_account(teacher_id)
    action = form("action")
    if action == "close":
        if account:
            db.update("users", account["id"], {"active": 0})
            flash(f"{t['name']} kabineti yopildi: endi u kira olmaydi.", "ok")
        return back
    key = services.phone_key(t["phone"])
    if len(key) != 9:
        flash("Avval ustozning telefon raqamini yozing va saqlang: u shu raqam bilan kiradi.", "error")
        return back
    for other in db.all("""SELECT t.id, t.name, t.phone FROM teachers t JOIN users u ON u.teacher_id=t.id
                           WHERE u.active=1 AND u.role='teacher' AND t.id<>?""", (teacher_id,)):
        if services.phone_key(other["phone"]) == key:
            flash(f"Bu raqam {other['name']} ustozda ham bor. Har bir ustozning raqami boshqacha boʻlsin.", "error")
            return back
    if action == "generate":
        password = "".join(secrets.choice(PASSWORD_ABC) for _ in range(8))
    else:
        password = form("password")
        if len(password) < 6:
            flash("Parol kamida 6 ta belgidan iborat boʻlsin", "error")
            return back
    data = {"password_hash": generate_password_hash(password), "active": 1, "full_name": t["name"]}
    if account:
        db.update("users", account["id"], data)
    else:
        username = f"ustoz{teacher_id}"
        while db.one("SELECT id FROM users WHERE LOWER(username)=?", (username,)):
            username += "x"
        db.insert("users", {**data, "username": username, "role": "teacher", "teacher_id": teacher_id,
                            "created_at": services.now_str()})
    if action == "generate":
        flash(f"✅ {t['name']} uchun yangi parol: {password} — uni ustozga bering, keyin bu yerda koʻrinmaydi. "
              f"Kirish: saytdagi /ustoz sahifasi, telefon {t['phone']} va shu parol.", "ok")
    else:
        flash(f"✅ Parol oʻrnatildi. {t['name']} /ustoz sahifasidan telefon {t['phone']} va shu parol bilan kiradi.", "ok")
    return back


@bp.post("/kontent/<kind>/<int:item_id>/ochirish")
@admin_only
def content_delete(user, kind, item_id):
    c = _content(kind)
    try:
        if kind == "ustozlar":  # o'chirilgan ustoz kabinetga kira olmasin
            db.run("UPDATE users SET active=0 WHERE teacher_id=? AND role='teacher'", (item_id,))
        db.run(f"DELETE FROM {c['table']} WHERE id=?", (item_id,))
        flash("Oʻchirildi", "ok")
    except Exception:  # masalan, kursga guruhlar bog'langan bo'lsa
        db.db().rollback()
        flash("Oʻchirib boʻlmadi: unga bogʻlangan guruhlar bor. Oʻrniga «Saytda koʻrsatish»ni oʻchiring.", "error")
    return redirect(url_for("admin.content_list", kind=kind))


# ---------- Sozlamalar ----------
SETTINGS_FIELDS = [
    ("center_name", "Markaz nomi"), ("brand_main", "Logotip: asosiy soʻz"), ("brand_accent", "Logotip: rangli soʻz"),
    ("hero_title", "Bosh sahifa sarlavhasi"), ("hero_text", "Bosh sahifa matni"),
    ("stat_students", "Raqam: oʻquvchilar"), ("stat_teachers", "Raqam: ustozlar"), ("stat_years", "Raqam: tajriba"),
    ("address", "Manzil"), ("phone", "Telefon"), ("telegram", "Telegram (@ belgisisiz)"),
    ("instagram", "Instagram (@ belgisisiz)"), ("work_hours", "Ish vaqti"),
    ("map_embed", "Google/Yandex xarita havolasi (iframe src)"),
    ("hero_title_ru", "🇷🇺 Bosh sahifa sarlavhasi (rus tilida)"), ("hero_text_ru", "🇷🇺 Bosh sahifa matni"),
    ("stat_years_ru", "🇷🇺 Raqam: tajriba (masalan, 5 лет)"), ("address_ru", "🇷🇺 Manzil"), ("work_hours_ru", "🇷🇺 Ish vaqti"),
    ("hero_title_en", "🇬🇧 Bosh sahifa sarlavhasi (ingliz tilida)"), ("hero_text_en", "🇬🇧 Bosh sahifa matni"),
    ("stat_years_en", "🇬🇧 Raqam: tajriba (masalan, 5 years)"), ("address_en", "🇬🇧 Manzil"), ("work_hours_en", "🇬🇧 Ish vaqti"),
    ("festive", "🎄 Yangi yil bezagi (qor va chiroqlar)"),
    ("google_verification", "Google Search Console tasdiqlash kodi"),
    ("yandex_verification", "Yandex Webmaster tasdiqlash kodi"),
    ("yandex_metrika", "Yandex Metrika hisoblagich raqami"),
    ("google_analytics", "Google Analytics ID (G-XXXXXXX)"),
]

FESTIVE_MODES = {"auto": "Avtomatik (10-dekabr — 14-yanvar)", "on": "Doim yoqilgan", "off": "Oʻchirilgan"}

# Saytga skript sifatida qo'yiladigan sozlamalar faqat xavfsiz formatda qabul qilinadi
SETTINGS_FORMATS = {
    "google_verification": r"[A-Za-z0-9_-]{10,100}",
    "yandex_verification": r"[A-Za-z0-9]{8,64}",
    "yandex_metrika": r"[0-9]{5,12}",
    "google_analytics": r"G-[A-Z0-9]{4,20}",
}


def _clean_code(key, value):
    """Foydalanuvchi butun meta-teg yoki kodni joylasa ham, faqat qiymatini ajratib oladi."""
    m = re.search(r'content="([^"]+)"', value)
    if m:
        value = m.group(1)
    if key == "yandex_metrika":
        m = re.search(r"ym\((\d+)", value) or re.search(r"(\d{5,12})", value)
        value = m.group(1) if m else value
    if key == "google_analytics":
        m = re.search(r"G-[A-Z0-9]+", value.upper())
        value = m.group(0) if m else value
    return value.strip()


@bp.route("/sozlamalar", methods=["GET", "POST"])
@admin_only
def settings(user):
    if request.method == "POST":
        for key, _ in SETTINGS_FIELDS:
            value = form(key)[:1000]
            if key == "map_embed" and value and not value.startswith("https://"):
                value = ""
            if key == "festive" and value not in FESTIVE_MODES:
                value = "auto"
            if key in SETTINGS_FORMATS and value:
                value = _clean_code(key, value)
                if not re.fullmatch(SETTINGS_FORMATS[key], value):
                    flash(f"«{dict(SETTINGS_FIELDS)[key]}» notoʻgʻri formatda, saqlanmadi", "error")
                    continue
            services.save_setting(key, value.lstrip("@") if key in ("telegram", "instagram") else value)
        flash("Sozlamalar saqlandi", "ok")
        return redirect(url_for("admin.settings"))
    return render_template("admin/settings.html", user=user, fields=SETTINGS_FIELDS, festive_modes=FESTIVE_MODES)


# ---------- Foydalanuvchilar ----------
@bp.route("/foydalanuvchilar", methods=["GET", "POST"])
@admin_only
def users(user):
    if request.method == "POST":
        username = form("username").lower()
        password = form("password")
        role = "admin" if form("role") == "admin" else "teacher"
        if len(username) < 3 or len(password) < 6:
            flash("Login kamida 3, parol kamida 6 belgi boʻlsin", "error")
        elif db.one("SELECT id FROM users WHERE LOWER(username)=?", (username,)):
            flash("Bu login band", "error")
        else:
            db.insert("users", {"username": username, "password_hash": generate_password_hash(password),
                                "role": role, "full_name": form("full_name")[:100],
                                "teacher_id": services.to_int(form("teacher_id")) or None,
                                "created_at": services.now_str()})
            flash("Foydalanuvchi yaratildi", "ok")
        return redirect(url_for("admin.users"))
    rows = db.all("""SELECT u.*, t.name AS teacher_name FROM users u
                     LEFT JOIN teachers t ON t.id=u.teacher_id ORDER BY u.role, u.username""")
    return render_template("admin/users.html", user=user, rows=rows,
                           teachers=db.all("SELECT id, name FROM teachers ORDER BY name"))


@bp.post("/foydalanuvchilar/<int:user_id>")
@admin_only
def user_update(user, user_id):
    action = form("action")
    if user_id == user["id"] and action == "toggle":
        flash("Oʻzingizni oʻchira olmaysiz", "error")
    elif action == "toggle":
        db.run("UPDATE users SET active = 1 - active WHERE id=?", (user_id,))
        flash("Holat oʻzgartirildi", "ok")
    elif action == "password":
        if len(form("password")) < 6:
            flash("Parol kamida 6 belgi boʻlsin", "error")
        else:
            db.update("users", user_id, {"password_hash": generate_password_hash(form("password"))})
            flash("Parol yangilandi", "ok")
    return redirect(url_for("admin.users"))
