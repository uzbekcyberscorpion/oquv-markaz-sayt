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
                "/aloqa", "/sitemap.xml", "/robots.txt", "/kabinet/kirish", "/admin/login"]:
        assert client.get(url).status_code == 200, url
    assert client.get("/kurslar/yoq").status_code == 404
    assert "Ingliz tili" in client.get("/").get_data(as_text=True)


def test_lead_form(app, client):
    assert client.post("/api/lead", json={"name": "A", "phone": "1"}).status_code == 400
    assert client.post("/api/lead", json={"name": "Ali", "phone": "+998 90 123 45 67", "course": "IELTS"}).json["ok"]
    client.post("/api/lead", json={"name": "Bot", "phone": "+998901234567", "website": "spam"})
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
    client.post("/api/lead", json={"name": "Vali Valiyev", "phone": "+998 90 111 22 33", "course": "Ingliz tili"})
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
    post(client, "/admin/login", {"username": "dilnoza", "password": "ustoz123"})
    assert client.get("/admin").status_code == 403
    assert client.get(f"/admin/guruhlar/{groups[0]['id']}").status_code == 200
    assert client.get(f"/admin/guruhlar/{groups[1]['id']}").status_code == 403
    assert client.get("/admin/tolovlar").status_code == 403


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
