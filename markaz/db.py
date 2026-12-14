"""Ma'lumotlar bazasi: DATABASE_URL bo'lsa PostgreSQL (masalan Neon), bo'lmasa SQLite."""
import sqlite3

from flask import current_app, g


def _pg():
    return bool(current_app.config.get("DATABASE_URL"))


def connect():
    url = current_app.config.get("DATABASE_URL")
    if url:
        import psycopg2
        import psycopg2.extras
        return psycopg2.connect(url, cursor_factory=psycopg2.extras.RealDictCursor)
    conn = sqlite3.connect(current_app.config["DB_PATH"])
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def db():
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(_=None):
    conn = g.pop("db", None)
    if conn:
        conn.close()


def _sql(sql):
    return sql.replace("?", "%s") if _pg() else sql


def all(sql, params=()):
    cur = db().cursor()
    cur.execute(_sql(sql), params)
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    return rows


def one(sql, params=()):
    rows = all(sql, params)
    return rows[0] if rows else None


def scalar(sql, params=()):
    row = one(sql, params)
    return next(iter(row.values())) if row else None


def run(sql, params=()):
    conn = db()
    cur = conn.cursor()
    cur.execute(_sql(sql), params)
    conn.commit()
    cur.close()


def insert(table, data):
    """Qator qo'shadi va yangi id ni qaytaradi."""
    cols = ", ".join(data)
    marks = ", ".join("?" for _ in data)
    sql = f"INSERT INTO {table} ({cols}) VALUES ({marks})"
    conn = db()
    cur = conn.cursor()
    if _pg():
        cur.execute(_sql(sql) + " RETURNING id", tuple(data.values()))
        new_id = cur.fetchone()["id"]
    else:
        cur.execute(sql, tuple(data.values()))
        new_id = cur.lastrowid
    conn.commit()
    cur.close()
    return new_id


def update(table, row_id, data):
    sets = ", ".join(f"{k}=?" for k in data)
    run(f"UPDATE {table} SET {sets} WHERE id=?", (*data.values(), row_id))


SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id {pk}, name TEXT NOT NULL, phone TEXT NOT NULL, course TEXT,
    status TEXT NOT NULL DEFAULT 'yangi', note TEXT DEFAULT '', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS users (
    id {pk}, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'teacher', full_name TEXT NOT NULL DEFAULT '',
    teacher_id INTEGER, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS courses (
    id {pk}, slug TEXT NOT NULL UNIQUE, title TEXT NOT NULL, short TEXT DEFAULT '',
    description TEXT DEFAULT '', features TEXT DEFAULT '', duration TEXT DEFAULT '',
    level TEXT DEFAULT '', price INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1, sort INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS teachers (
    id {pk}, name TEXT NOT NULL, subject TEXT DEFAULT '', experience TEXT DEFAULT '',
    bio TEXT DEFAULT '', photo_url TEXT DEFAULT '', phone TEXT DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1, sort INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS class_groups (
    id {pk}, name TEXT NOT NULL, course_id INTEGER REFERENCES courses(id),
    teacher_id INTEGER REFERENCES teachers(id), days TEXT DEFAULT '', time TEXT DEFAULT '',
    room TEXT DEFAULT '', price INTEGER NOT NULL DEFAULT 0, start_date TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS students (
    id {pk}, full_name TEXT NOT NULL, phone TEXT NOT NULL, parent_phone TEXT DEFAULT '',
    birth_date TEXT DEFAULT '', password_hash TEXT DEFAULT '', note TEXT DEFAULT '',
    lead_id INTEGER, status TEXT NOT NULL DEFAULT 'active', created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS enrollments (
    id {pk}, student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    group_id INTEGER NOT NULL REFERENCES class_groups(id) ON DELETE CASCADE,
    joined_at TEXT NOT NULL, left_at TEXT DEFAULT '', discount INTEGER NOT NULL DEFAULT 0,
    UNIQUE (student_id, group_id));
CREATE TABLE IF NOT EXISTS attendance (
    id {pk}, group_id INTEGER NOT NULL REFERENCES class_groups(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    date TEXT NOT NULL, present INTEGER NOT NULL DEFAULT 1,
    UNIQUE (group_id, student_id, date));
CREATE TABLE IF NOT EXISTS payments (
    id {pk}, student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    group_id INTEGER REFERENCES class_groups(id) ON DELETE SET NULL,
    amount INTEGER NOT NULL, month TEXT NOT NULL, method TEXT DEFAULT 'naqd',
    note TEXT DEFAULT '', created_at TEXT NOT NULL, created_by TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS grades (
    id {pk}, group_id INTEGER NOT NULL REFERENCES class_groups(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    date TEXT NOT NULL, title TEXT NOT NULL, score INTEGER NOT NULL, max_score INTEGER NOT NULL DEFAULT 100);
CREATE TABLE IF NOT EXISTS testimonials (
    id {pk}, name TEXT NOT NULL, text TEXT NOT NULL, result TEXT DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1, sort INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS faqs (
    id {pk}, question TEXT NOT NULL, answer TEXT NOT NULL, sort INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS news (
    id {pk}, slug TEXT NOT NULL UNIQUE, title TEXT NOT NULL, body TEXT DEFAULT '',
    published INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS expenses (
    id {pk}, date TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'boshqa', amount INTEGER NOT NULL,
    note TEXT DEFAULT '', created_at TEXT NOT NULL, created_by TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS tg_chats (
    chat_id TEXT PRIMARY KEY, name TEXT DEFAULT '', lang TEXT NOT NULL DEFAULT 'uz',
    username TEXT DEFAULT '', phone TEXT DEFAULT '', state TEXT DEFAULT '', data TEXT DEFAULT '', history TEXT DEFAULT '', updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sent_log (
    id {pk}, key TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
"""


# Mavjud bazalarga keyin qo'shilgan ustunlar (ALTER TABLE migratsiyasi).
# Rus va ingliz tilidagi matnlar: bo'sh bo'lsa saytda o'zbekchasi ko'rsatiladi.
NEW_COLUMNS = {
    "courses": ["title_ru", "short_ru", "description_ru", "features_ru", "duration_ru", "level_ru",
                "title_en", "short_en", "description_en", "features_en", "duration_en", "level_en"],
    "teachers": ["subject_ru", "experience_ru", "bio_ru", "subject_en", "experience_en", "bio_en"],
    "testimonials": ["text_ru", "result_ru", "text_en", "result_en"],
    "faqs": ["question_ru", "answer_ru", "question_en", "answer_en"],
    "news": ["title_ru", "body_ru", "title_en", "body_en"],
    "leads": ["source"],
}


def _columns(cur, table):
    if _pg():
        cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name=%s", (table,))
        return {r["column_name"] for r in cur.fetchall()}
    cur.execute(f"PRAGMA table_info({table})")
    return {r[1] for r in cur.fetchall()}


def init_db():
    pk = "SERIAL PRIMARY KEY" if _pg() else "INTEGER PRIMARY KEY AUTOINCREMENT"
    conn = connect()
    cur = conn.cursor()
    for stmt in SCHEMA.format(pk=pk).split(";"):
        if stmt.strip():
            cur.execute(stmt)
    for table, cols in NEW_COLUMNS.items():
        existing = _columns(cur, table)
        for col in cols:
            if col not in existing:
                cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
    conn.commit()
    cur.close()
    conn.close()

