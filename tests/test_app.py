import re

import pytest

from markaz import create_app, db, services


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DB_PATH": str(tmp_path / "test.db"), "ADMIN_PASSWORD": "admin123",
                       "SECRET_KEY": "test", "DATABASE_URL": ""})


@pytest.fixture
def client(app):
    return app.test_client()


def csrf(client, url):
    html = client.get(url).get_data(as_text=True)
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


def post(client, url, data, page=None):
    data = {**data, "csrf": csrf(client, page or url)}
    return client.post(url, data=data)


def login_admin(client):
    r = post(client, "/admin/login", {"username": "admin", "password": "admin123"})
    assert r.status_code == 302


def q(app, sql, params=()):
    with app.app_context():
        return db.all(sql, params)


def test_public_pages(client):
    for url in ["/", "/kurslar", "/kurslar/ingliz-tili", "/ustozlar", "/natijalar", "/yangiliklar",
                "/aloqa", "/maxfiylik", "/sitemap.xml", "/robots.txt", "/kabinet/kirish", "/admin/login"]:
        assert client.get(url).status_code == 200, url
    assert client.get("/kurslar/yoq").status_code == 404
    assert "Ingliz tili" in client.get("/").get_data(as_text=True)


def test_lead_form(app, client):
    assert client.post("/api/lead", json={"name": "A", "phone": "1"}).status_code == 400
    assert client.post("/api/lead", json={"name": "Ali", "phone": "+998901234567"}).status_code == 400  # rozilik yo'q
    assert client.post("/api/lead", json={"name": "Ali", "phone": "+998 90 123 45 67", "course": "IELTS",
                                          "consent": "1"}).json["ok"]
    client.post("/api/lead", json={"name": "Bot", "phone": "+998901234567", "website": "spam", "consent": "1"})
    rows = q(app, "SELECT * FROM leads")
    assert [r["name"] for r in rows] == ["Ali"]


def test_admin_requires_login_and_csrf(client):
    assert client.get("/admin").status_code == 302
    assert client.post("/admin/login", data={"username": "admin", "password": "admin123"}).status_code == 400
    r = post(client, "/admin/login", {"username": "admin", "password": "notogri"})
    assert "notoʻgʻri" in r.get_data(as_text=True)


def test_full_flow(app, client):
    login_admin(client)
    assert client.get("/admin").status_code == 200

    # Ariza -> o'quvchi
    client.post("/api/lead", json={"name": "Vali Valiyev", "phone": "+998 90 111 22 33", "course": "Ingliz tili",
                                   "consent": "1"})
    lead_id = q(app, "SELECT id FROM leads")[0]["id"]
    group_id = q(app, "SELECT id, price FROM class_groups ORDER BY id")[0]["id"]
    r = post(client, f"/admin/arizalar/{lead_id}/oquvchi", {"group_id": group_id}, page="/admin/arizalar")
    assert r.status_code == 302
    student = q(app, "SELECT * FROM students")[0]
    assert student["full_name"] == "Vali Valiyev"
    assert q(app, "SELECT status FROM leads")[0]["status"] == "yozildi"

    # Qarz: bir oylik narx
    with app.app_context():
        price = db.one("SELECT price FROM class_groups WHERE id=?", (group_id,))["price"]
        assert services.balances(student["id"])[0]["debt"] == price

    # To'lov
    page = f"/admin/oquvchilar/{student['id']}"
    assert client.get(page).status_code == 200
    post(client, f"{page}/tolov", {"amount": str(price), "month": services.this_month(),
                                   "group_id": group_id, "method": "click"}, page=page)
    with app.app_context():
        assert services.balances(student["id"])[0]["debt"] == 0
    assert "Qarzdorlar yoʻq" in client.get("/admin/qarzdorlar").get_data(as_text=True)

    # Davomat va baho
    gpage = f"/admin/guruhlar/{group_id}/davomat"
    post(client, gpage, {"date": "2026-12-01"}, page=gpage)  # hech kim belgilanmagan -> kelmadi
    assert q(app, "SELECT present FROM attendance")[0]["present"] == 0
    post(client, gpage, {"date": "2026-12-01", "present": str(student["id"])}, page=gpage)
    rows = q(app, "SELECT present FROM attendance")
    assert len(rows) == 1 and rows[0]["present"] == 1
    bpage = f"/admin/guruhlar/{group_id}/baholar"
    post(client, bpage, {"title": "Oylik test", "max_score": "50", f"score_{student['id']}": "70"}, page=bpage)
    assert q(app, "SELECT score FROM grades")[0]["score"] == 50  # maksimaldan oshmaydi

    # O'quvchi kabineti
    post(client, f"{page}/parol", {"password": "parol123"}, page=page)
    client.post("/admin/logout", data={"csrf": csrf(client, "/admin")})
    r = post(client, "/kabinet/kirish", {"phone": "90 111 22 33", "password": "parol123"})
    assert r.status_code == 302
    html = client.get("/kabinet").get_data(as_text=True)
    assert "Oylik test" in html and "Salom, Vali" in html
    assert client.get("/admin").status_code == 302  # o'quvchi admin emas


def test_teacher_sees_only_own_groups(app, client):
    login_admin(client)
    groups = q(app, "SELECT id, teacher_id FROM class_groups ORDER BY id")
    post(client, "/admin/foydalanuvchilar", {"username": "dilnoza", "password": "ustoz123", "role": "teacher",
                                            "teacher_id": groups[0]["teacher_id"]})
    client.post("/admin/logout", data={"csrf": csrf(client, "/admin")})
    # admin sahifasidan kirsa ham — ustozlar paneliga yo'naltiriladi
    r = post(client, "/admin/login", {"username": "dilnoza", "password": "ustoz123"})
    assert r.headers["Location"].endswith("/teachers/")
    for page in ("/admin", "/admin/tolovlar", f"/admin/guruhlar/{groups[0]['id']}"):
        assert client.get(page).headers["Location"].endswith("/teachers/")
    assert client.get(f"/teachers/guruhlar/{groups[0]['id']}").status_code == 200
    assert client.get(f"/teachers/guruhlar/{groups[1]['id']}").status_code == 404
    assert client.get(f"/teachers/guruhlar/{groups[1]['id']}/davomat").status_code == 404


def test_content_crud_and_settings(app, client):
    login_admin(client)
    form_page = "/admin/kontent/yangiliklar/yangi"
    post(client, form_page, {"title": "Yangi guruh ochildi", "body": "Matn", "published": "1"}, page=form_page)
    slug = q(app, "SELECT slug FROM news")[0]["slug"]
    assert slug == "yangi-guruh-ochildi"
    assert client.get(f"/yangiliklar/{slug}").status_code == 200

    post(client, "/admin/sozlamalar", {"phone": "+998 71 200 00 00", "center_name": "Test Markaz",
                                      "telegram": "@test_markaz"})
    html = client.get("/aloqa").get_data(as_text=True)
    assert "+998 71 200 00 00" in html and "t.me/test_markaz" in html

    # Guruhi bor kursni o'chirib bo'lmaydi
    course_id = q(app, "SELECT id FROM courses ORDER BY id")[0]["id"]
    post(client, f"/admin/kontent/kurslar/{course_id}/ochirish", {}, page="/admin/kontent/kurslar")
    assert q(app, "SELECT id FROM courses WHERE id=?", (course_id,))


def test_csv_exports(client):
    login_admin(client)
    for url in ["/admin/arizalar.csv", "/admin/oquvchilar.csv", "/admin/tolovlar?format=csv"]:
        r = client.get(url)
        assert r.status_code == 200 and r.mimetype == "text/csv"


def test_months_between():
    assert services.months_between("2026-01-15", "2026-03") == 3
    assert services.months_between("2025-12-01", "2026-01") == 2
    assert services.months_between("2026-05-01", "2026-03") == 0
    assert services.monthly_fee(300000, 10) == 270000


# ---------- Rus tili, SEO, rozilik ----------
def test_russian_site(app, client):
    for url in ["/ru/", "/ru/kurslar", "/ru/kurslar/ingliz-tili", "/ru/ustozlar", "/ru/natijalar",
                "/ru/yangiliklar", "/ru/aloqa", "/ru/maxfiylik"]:
        assert client.get(url).status_code == 200, url
    html = client.get("/ru/").get_data(as_text=True)
    assert 'lang="ru"' in html and "Английский язык" in html and "Частые вопросы" in html
    assert "сум" in html and 'hreflang="uz"' in html and 'href="/"' in html  # til almashtirgich
    assert "Пн, Ср, Пт" in client.get("/ru/kurslar").get_data(as_text=True)
    uz = client.get("/").get_data(as_text=True)
    assert 'lang="uz"' in uz and 'href="/ru/"' in uz
    assert client.get("/ru/robots.txt").status_code == 404
    assert "/ru/kurslar" in client.get("/sitemap.xml").get_data(as_text=True)

    client.post("/ru/api/lead", json={"name": "Иван", "phone": "+998901234567", "consent": "1"})
    assert q(app, "SELECT note FROM leads")[0]["note"] == "Sayt: rus tilida"


def test_all_template_strings_translated():
    import glob
    from markaz.i18n_en import EN
    from markaz.i18n_ru import RU
    missing = set()
    for f in glob.glob("templates/public/*.html"):
        for m in re.finditer(r"""_\(\s*(["'])(.*?)\1\s*\)""", open(f).read()):
            for code, table in (("ru", RU), ("en", EN)):
                if m.group(2) not in table:
                    missing.add((code, m.group(2)))
    assert not missing, missing
    assert set(RU) == set(EN), set(RU) ^ set(EN)


def test_russian_fallback_and_admin_edit(app, client):
    login_admin(client)
    page = "/admin/kontent/kurslar/yangi"
    post(client, page, {"title": "Koreys tili", "short": "Hangul va suhbat", "price": "400000", "active": "1"}, page=page)
    assert "Koreys tili" in client.get("/ru/kurslar").get_data(as_text=True)  # ruschasi yo'q -> o'zbekchasi
    cid = q(app, "SELECT id FROM courses WHERE title='Koreys tili'")[0]["id"]
    edit = f"/admin/kontent/kurslar/{cid}"
    post(client, edit, {"title": "Koreys tili", "short": "Hangul", "price": "400000", "active": "1",
                        "title_ru": "Корейский язык"}, page=edit)
    assert "Корейский язык" in client.get("/ru/kurslar").get_data(as_text=True)


def test_seo_settings(client):
    login_admin(client)
    post(client, "/admin/sozlamalar", {
        "google_verification": '<meta name="google-site-verification" content="abcDEF123_xyz-987" />',
        "yandex_verification": "1a2b3c4d5e6f7a8b",
        "yandex_metrika": "ym(98765432, 'init', {})",
        "google_analytics": "g-ab12cd34ef",
    })
    html = client.get("/").get_data(as_text=True)
    assert 'content="abcDEF123_xyz-987"' in html and 'content="1a2b3c4d5e6f7a8b"' in html
    assert "ym(98765432" in html and "G-AB12CD34EF" in html
    assert "ym(98765432" not in client.get("/admin").get_data(as_text=True)  # adminda statistika yo'q

    post(client, "/admin/sozlamalar", {"yandex_metrika": "<script>alert(1)</script>"})
    assert "alert(1)" not in client.get("/").get_data(as_text=True)


def test_migration_adds_columns(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)  # eski versiyadagi jadval: _ru ustunlarsiz
    conn.execute("""CREATE TABLE courses (id INTEGER PRIMARY KEY AUTOINCREMENT, slug TEXT NOT NULL UNIQUE,
        title TEXT NOT NULL, short TEXT DEFAULT '', description TEXT DEFAULT '', features TEXT DEFAULT '',
        duration TEXT DEFAULT '', level TEXT DEFAULT '', price INTEGER NOT NULL DEFAULT 0,
        active INTEGER NOT NULL DEFAULT 1, sort INTEGER NOT NULL DEFAULT 0)""")
    conn.execute("INSERT INTO courses (slug, title, short) VALUES ('ingliz-tili', 'Ingliz tili', "
                 "'Noldan B2 darajagacha: gapirish, tinglash, grammatika.')")
    conn.commit()
    conn.close()
    app = create_app({"TESTING": True, "DB_PATH": str(path), "ADMIN_PASSWORD": "x" * 8, "SECRET_KEY": "t",
                      "DATABASE_URL": ""})
    rows = q(app, "SELECT title_ru FROM courses")
    assert rows[0]["title_ru"] == "Английский язык"


def test_english_site(client):
    home = client.get("/en/").get_data(as_text=True)
    assert 'lang="en"' in home and "Book a free lesson" in home and "Programming basics" in home
    assert 'hreflang="en" href="http://localhost/en/"' in home
    assert 'href="/ru/"' in home and 'href="/"' in home  # til tanlash ro'yxati
    page = client.get("/en/kurslar").get_data(as_text=True)
    assert "Courses and prices" in page and "UZS" in page and "6 months" in page
    assert "Privacy policy" in client.get("/en/maxfiylik").get_data(as_text=True)
    assert client.get("/en/robots.txt").status_code == 404
    assert "/en/kurslar" in client.get("/sitemap.xml").get_data(as_text=True)
    r = client.post("/en/api/lead", json={"name": "John", "phone": "+998 90 123 45 67", "consent": True})
    assert r.get_json()["ok"]


def test_festive_decoration(app, client):
    from markaz import services
    login_admin(client)
    post(client, "/admin/sozlamalar", {"festive": "on"}, page="/admin/sozlamalar")
    html = client.get("/").get_data(as_text=True)
    assert 'class="garland"' in html and 'canvas class="snow"' in html
    post(client, "/admin/sozlamalar", {"festive": "off"}, page="/admin/sozlamalar")
    assert "garland" not in client.get("/").get_data(as_text=True)
    post(client, "/admin/sozlamalar", {"festive": "xyz"}, page="/admin/sozlamalar")
    with app.app_context():
        assert services.get_settings()["festive"] == "auto"


def test_old_telegram_placeholder_fixed(tmp_path):
    from markaz import create_app, db
    cfg = {"TESTING": True, "DB_PATH": str(tmp_path / "x.db"), "ADMIN_PASSWORD": "a", "DATABASE_URL": ""}
    app = create_app(cfg)
    with app.app_context():
        db.run("INSERT INTO settings (key, value) VALUES ('telegram', 'namuna_academy')")
        db.db().commit()
    app = create_app(cfg)
    assert 't.me/namuna_academy_bot' in app.test_client().get("/aloqa").get_data(as_text=True)


def test_teacher_cabinet_password_and_phone_login(app, client):
    import re as _re
    login_admin(client)
    tid = q(app, "SELECT id FROM teachers ORDER BY id")[0]["id"]
    page = f"/admin/kontent/ustozlar/{tid}"
    # telefon yo'q -> parol yaratilmaydi
    post(client, f"/admin/ustozlar/{tid}/kabinet", {"action": "generate"}, page=page)
    assert not q(app, "SELECT id FROM users WHERE teacher_id=?", (tid,))
    with app.app_context():
        db.run("UPDATE teachers SET phone='+998 90 555 44 33' WHERE id=?", (tid,))
        db.db().commit()
    r = post(client, f"/admin/ustozlar/{tid}/kabinet", {"action": "generate"}, page=page)
    html = client.get(r.headers["Location"]).get_data(as_text=True)
    password = _re.search(r"yangi parol: ([a-z0-9]{8})", html).group(1)
    assert "🔑 ochiq" in client.get("/admin/kontent/ustozlar").get_data(as_text=True)
    # boshqa ustozga xuddi shu raqam bilan kabinet ochilmaydi
    other = q(app, "SELECT id FROM teachers ORDER BY id")[1]["id"]
    with app.app_context():
        db.run("UPDATE teachers SET phone='998905554433' WHERE id=?", (other,))
        db.db().commit()
    post(client, f"/admin/ustozlar/{other}/kabinet", {"action": "generate"}, page=f"/admin/kontent/ustozlar/{other}")
    assert not q(app, "SELECT id FROM users WHERE teacher_id=?", (other,))

    teacher = app.test_client()
    bad = post(teacher, "/teachers/login", {"login": "90 555 44 33", "password": "notogri"})
    assert bad.status_code == 200 and "notoʻgʻri" in bad.get_data(as_text=True)
    ok = post(teacher, "/teachers/login", {"login": "90 555 44 33", "password": password})
    assert ok.status_code == 302 and ok.headers["Location"].endswith("/teachers/")
    assert "Bugungi darslar" in teacher.get("/teachers/").get_data(as_text=True)
    assert teacher.get("/admin").headers["Location"].endswith("/teachers/")  # admin panelga kirolmaydi
    # rahbar parolni o'zi yozadi; telefon bilan xodimlar sahifasidan ham kirish mumkin
    post(client, f"/admin/ustozlar/{tid}/kabinet", {"action": "set", "password": "yangi123"}, page=page)
    t2 = app.test_client()
    assert post(t2, "/admin/login", {"username": "+998905554433", "password": "yangi123"}).status_code == 302
    assert t2.get("/teachers/").status_code == 200
    # kabinet yopilsa kira olmaydi
    post(client, f"/admin/ustozlar/{tid}/kabinet", {"action": "close"}, page=page)
    assert post(app.test_client(), "/teachers/login", {"login": "905554433", "password": "yangi123"}).status_code == 200
    assert app.test_client().get("/ustoz").headers["Location"].endswith("/teachers/login")  # eski manzil


def test_teacher_panel_attendance_grades_password(app, client):
    from markaz import lessons
    login_admin(client)
    g = q(app, "SELECT id, teacher_id FROM class_groups ORDER BY id")[0]
    post(client, "/admin/foydalanuvchilar", {"username": "dilnoza", "password": "ustoz123", "role": "teacher",
                                            "teacher_id": g["teacher_id"]})
    post(client, "/admin/oquvchilar/yangi", {"full_name": "Ali Valiyev", "phone": "+998 90 111 11 11",
                                             "group_id": g["id"]}, page="/admin/oquvchilar/yangi")
    sid = q(app, "SELECT id FROM students")[0]["id"]
    if not q(app, "SELECT id FROM enrollments WHERE student_id=?", (sid,)):
        with app.app_context():
            db.insert("enrollments", {"student_id": sid, "group_id": g["id"], "joined_at": "2026-01-01"})
            db.db().commit()
    t = app.test_client()
    assert t.get("/teachers/").headers["Location"].startswith("/teachers/login")
    assert post(t, "/teachers/login", {"login": "dilnoza", "password": "ustoz123"}).status_code == 302
    # admin hisobi bilan ustozlar paneliga kirib bo'lmaydi
    assert post(app.test_client(), "/teachers/login", {"login": "admin", "password": "admin123"}).status_code == 200
    page = f"/teachers/guruhlar/{g['id']}"
    assert "Ali Valiyev" in t.get(page).get_data(as_text=True)
    post(t, page + "/davomat", {"date": "2026-03-02"}, page=page + "/davomat")  # hech kim belgilanmagan -> kelmadi
    assert q(app, "SELECT present FROM attendance WHERE student_id=?", (sid,))[0]["present"] == 0
    post(t, page + "/baholar", {"title": "Test 1", "max_score": "50", "date": "2026-03-02",
                                f"score_{sid}": "70"}, page=page + "/baholar")
    assert q(app, "SELECT score FROM grades WHERE student_id=?", (sid,))[0]["score"] == 50  # maksimaldan oshmaydi
    # parolni o'zgartirish
    post(t, "/teachers/parol", {"current": "xato", "new": "yangi777", "repeat": "yangi777"}, page="/teachers/parol")
    post(t, "/teachers/parol", {"current": "ustoz123", "new": "yangi777", "repeat": "yangi777"}, page="/teachers/parol")
    t.post("/teachers/chiqish", data={"csrf": csrf(t, "/teachers/")})
    assert post(t, "/teachers/login", {"login": "dilnoza", "password": "yangi777"}).status_code == 302
    assert lessons.has_lesson_on("Du–Ju", 3) and not lessons.has_lesson_on("Du–Ju", 5)
    assert lessons.has_lesson_on("Se, Pay, Sha", 5) and not lessons.has_lesson_on("Se, Pay, Sha", 0)
