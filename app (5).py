import hmac
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps

import requests
from dotenv import load_dotenv
from flask import (Flask, abort, g, jsonify, redirect, render_template_string,
                   request, send_from_directory, session, url_for)

load_dotenv()
BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"]
DB_PATH = os.environ.get("DB_PATH", "leads.db")
DATABASE_URL = os.environ.get("DATABASE_URL")  # bo'lsa Postgres (Neon), bo'lmasa SQLite
TASHKENT = timezone(timedelta(hours=5))

if DATABASE_URL:
    import psycopg2
    import psycopg2.extras

app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

PAGES = {"": "index.html", "kurslar": "kurslar.html", "ustozlar": "ustozlar.html", "aloqa": "aloqa.html"}
ASSETS = {"style.css", "app.js"}
STATUSES = {"yangi": "🆕 Yangi", "boglanildi": "📞 Bogʻlanildi", "yozildi": "✅ Yozildi", "rad": "❌ Rad etdi"}


# ---------- Ma'lumotlar bazasi ----------
def connect():
    if DATABASE_URL:
        return psycopg2.connect(DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def db():
    if "db" not in g:
        g.db = connect()
    return g.db


@app.teardown_appcontext
def close_db(_):
    conn = g.pop("db", None)
    if conn:
        conn.close()


def query(sql, params=(), fetch=False, commit=False, conn=None):
    if DATABASE_URL:
        sql = sql.replace("?", "%s")
    conn = conn or db()
    cur = conn.cursor()
    cur.execute(sql, params)
    rows = cur.fetchall() if fetch else None
    if commit:
        conn.commit()
    cur.close()
    return rows


def init_db():
    id_col = "SERIAL PRIMARY KEY" if DATABASE_URL else "INTEGER PRIMARY KEY AUTOINCREMENT"
    conn = connect()
    query(f"""CREATE TABLE IF NOT EXISTS leads (
        id {id_col},
        name TEXT NOT NULL, phone TEXT NOT NULL, course TEXT,
        status TEXT NOT NULL DEFAULT 'yangi', note TEXT DEFAULT '',
        created_at TEXT NOT NULL)""", commit=True, conn=conn)
    conn.close()


init_db()


# ---------- Sayt sahifalari ----------
@app.get("/")
@app.get("/<name>")
def page(name=""):
    if name in PAGES:
        return send_from_directory(".", PAGES[name])
    if name in ASSETS:
        return send_from_directory(".", name)
    abort(404)


@app.post("/api/lead")
def lead():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()[:100]
    phone = str(data.get("phone", "")).strip()[:30]
    course = str(data.get("course", "")).strip()[:100]
    if len(name) < 2 or sum(c.isdigit() for c in phone) < 9:
        return jsonify(ok=False), 400

    query("INSERT INTO leads (name, phone, course, created_at) VALUES (?, ?, ?, ?)",
          (name, phone, course, datetime.now(TASHKENT).strftime("%Y-%m-%d %H:%M")), commit=True)

    try:  # Telegram ishlamasa ham ariza bazada saqlanib qoladi
        requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                      json={"chat_id": CHAT_ID, "text": f"🆕 Yangi ariza\n👤 {name}\n📞 {phone}\n📚 {course}"},
                      timeout=10)
    except requests.RequestException:
        pass
    return jsonify(ok=True)


# ---------- Admin panel ----------
def login_required(view):
    @wraps(view)
    def wrapper(*a, **kw):
        if not session.get("admin"):
            return redirect(url_for("login"))
        return view(*a, **kw)
    return wrapper


LAYOUT = """<!DOCTYPE html><html lang="uz"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>Admin — Arizalar</title>
<link rel="stylesheet" href="/style.css"><style>
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding:24px 0 8px}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0 20px}
.tabs a{padding:8px 14px;border-radius:999px;border:1px solid var(--border);text-decoration:none;font-size:.9rem}
.tabs a.on{background:var(--accent);color:var(--accent-text);border-color:var(--accent)}
.lead{background:var(--surface);border:1px solid var(--border);border-radius:14px;padding:16px;margin-bottom:12px}
.lead h3{margin:0 0 4px;font-size:1.05rem}.lead small{color:var(--muted)}
.lead form{background:none;border:0;padding:0;margin-top:10px;display:flex;gap:8px;flex-wrap:wrap}
.lead select,.lead input{width:auto;flex:1;min-width:140px;padding:8px}
.box{max-width:380px;margin:60px auto}.err{color:#d33}
</style></head><body><main class="wrap">{{ body|safe }}</main></body></html>"""

LOGIN = """<div class="box"><h2>Admin panel</h2><p class="sub">Arizalarni koʻrish uchun kiring.</p>
<form method="post"><label>Parol<input type="password" name="password" autofocus required></label>
<button class="btn" type="submit">Kirish</button>
{% if error %}<p class="err">Parol notoʻgʻri</p>{% endif %}</form></div>"""

LIST = """<div class="top"><h2>Arizalar ({{ total }})</h2>
<form method="post" action="/admin/logout" style="background:none;border:0;padding:0"><button class="btn ghost sm">Chiqish</button></form></div>
<div class="tabs"><a href="/admin" class="{{ 'on' if not current }}">Hammasi ({{ total }})</a>
{% for key, label in statuses.items() %}<a href="/admin?status={{ key }}" class="{{ 'on' if current == key }}">{{ label }} ({{ counts.get(key, 0) }})</a>{% endfor %}</div>
{% for l in leads %}<div class="lead"><h3>{{ l.name }}</h3>
<div>📞 <a href="tel:{{ l.phone }}">{{ l.phone }}</a> · 📚 {{ l.course }}</div>
<small>{{ l.created_at }} · {{ statuses[l.status] }}</small>
<form method="post" action="/admin/lead/{{ l.id }}">
<select name="status">{% for key, label in statuses.items() %}<option value="{{ key }}" {{ 'selected' if l.status == key }}>{{ label }}</option>{% endfor %}</select>
<input name="note" value="{{ l.note }}" placeholder="Izoh" maxlength="300">
<button class="btn sm" type="submit">Saqlash</button></form></div>
{% else %}<p class="sub">Hozircha ariza yoʻq.</p>{% endfor %}"""


def render(body_tpl, **ctx):
    return render_template_string(LAYOUT, body=render_template_string(body_tpl, **ctx))


@app.route("/admin/login", methods=["GET", "POST"])
def login():
    error = False
    if request.method == "POST":
        if hmac.compare_digest(request.form.get("password", ""), ADMIN_PASSWORD):
            session["admin"] = True
            return redirect(url_for("admin"))
        error = True
    return render(LOGIN, error=error)


@app.post("/admin/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.get("/admin")
@login_required
def admin():
    current = request.args.get("status")
    if current not in STATUSES:
        current = None
    if current:
        rows = query("SELECT * FROM leads WHERE status=? ORDER BY id DESC", (current,), fetch=True)
    else:
        rows = query("SELECT * FROM leads ORDER BY id DESC", fetch=True)
    counts = {r["status"]: r["n"] for r in query("SELECT status, COUNT(*) AS n FROM leads GROUP BY status", fetch=True)}
    return render(LIST, leads=rows, statuses=STATUSES, counts=counts,
                  total=sum(counts.values()), current=current)


@app.post("/admin/lead/<int:lead_id>")
@login_required
def update_lead(lead_id):
    status = request.form.get("status")
    if status not in STATUSES:
        abort(400)
    note = request.form.get("note", "").strip()[:300]
    query("UPDATE leads SET status=?, note=? WHERE id=?", (status, note, lead_id), commit=True)
    return redirect(request.referrer or url_for("admin"))


if __name__ == "__main__":
    app.run(debug=True)
