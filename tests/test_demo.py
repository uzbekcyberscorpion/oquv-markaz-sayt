"""Namoyish (demo) rejimi testlari."""
import pytest

from markaz import create_app, db, jobs, services
from test_app import csrf, post, q


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DB_PATH": str(tmp_path / "d.db"), "ADMIN_PASSWORD": "admin123",
                       "SECRET_KEY": "t", "DATABASE_URL": "", "DEMO_MODE": True, "DEMO_CONTACT": "@sotuvchi",
                       "BOT_TOKEN": "1:x"})


@pytest.fixture
def client(app):
    return app.test_client()


def login(client, username, password):
    return post(client, "/admin/login", {"username": username, "password": password})


def test_demo_data_loaded(app):
    n = lambda sql: q(app, sql)[0]["n"]  # noqa: E731
    assert n("SELECT COUNT(*) AS n FROM students") >= 45
    assert n("SELECT COUNT(*) AS n FROM class_groups") == 8
    assert n("SELECT COUNT(*) AS n FROM courses") == 6
    assert n("SELECT COUNT(*) AS n FROM payments") > 100
    assert n("SELECT COUNT(*) AS n FROM attendance") > 300
    assert n("SELECT COUNT(*) AS n FROM expenses") >= 18
    assert n("SELECT COUNT(*) AS n FROM leads") == 34
    with app.app_context():
        debtors = services.debtors()
        assert 3 <= len({d["student_id"] for d in debtors}) <= 20  # ko'rsatish uchun bir qancha qarzdor bor
        assert services.get_settings()["center_name"] == "Ilm Nuri Oʻquv Markazi"
        # Har bir oyda foyda musbat (namunaviy markaz "ishlayapti")
        month = services.this_month()
        income = db.scalar("SELECT SUM(amount) AS s FROM payments WHERE month < ?", (month,))
        spent = db.scalar("SELECT SUM(amount) AS s FROM expenses WHERE date < ?", (month,))
        assert income > spent
        # Qayta ishga tushganda (shu oyda) qayta yuklanmaydi; jobs ham demo'da hech narsa yubormaydi
        before = db.scalar("SELECT MAX(id) AS m FROM students")
        assert jobs.run_due() == []
        assert db.scalar("SELECT MAX(id) AS m FROM students") == before


def test_demo_pages_and_read_only(app, client):
    with app.app_context():  # "faqat ko'rish" rejimi (admin paneldagi tugma bilan yoqiladi)
        services.save_setting("demo_editable", "0")
        db.db().commit()
    home = client.get("/").get_data(as_text=True)
    assert "namuna sayt" in home and "@sotuvchi" in home and "Ilm Nuri" in home
    assert "демо-сайт" in client.get("/ru/").get_data(as_text=True)
    assert "login <b>demo</b>" in client.get("/admin/login").get_data(as_text=True)

    assert login(client, "demo", "demo2026").status_code == 302
    for url in ["/admin", "/admin/arizalar", "/admin/oquvchilar", "/admin/guruhlar", "/admin/tolovlar",
                "/admin/qarzdorlar", "/admin/xarajatlar", "/admin/hisobot", "/admin/bot", "/admin/sozlamalar"]:
        r = client.get(url)
        assert r.status_code == 200, url
    assert "/api/cron?key=" not in client.get("/admin/bot").get_data(as_text=True)
    # O'zgartirish bloklangan
    before = q(app, "SELECT COUNT(*) AS n FROM expenses")[0]["n"]
    r = post(client, "/admin/xarajatlar", {"amount": "1000", "date": services.today(), "category": "ijara"})
    assert r.status_code == 302
    assert q(app, "SELECT COUNT(*) AS n FROM expenses")[0]["n"] == before
    assert "Demo rejimida" in client.get("/admin/xarajatlar").get_data(as_text=True)
    lead = q(app, "SELECT id FROM leads")[0]["id"]
    post(client, f"/admin/arizalar/{lead}/ochirish", {}, page="/admin/arizalar")
    assert q(app, "SELECT COUNT(*) AS n FROM leads")[0]["n"] == 34
    post(client, "/admin/demo/qayta-yuklash", {}, page="/admin")
    # Chiqish ishlaydi
    token = csrf(client, "/admin")
    assert client.post("/admin/logout", data={"csrf": token}).status_code == 302

    # Ustoz paneli
    assert login(client, "ustoz", "demo2026").status_code == 302
    assert "Bugungi darslar" in client.get("/teachers/").get_data(as_text=True)
    gid = q(app, "SELECT g.id FROM class_groups g JOIN users u ON u.teacher_id=g.teacher_id WHERE u.username='ustoz'")[0]["id"]
    before = q(app, "SELECT COUNT(*) AS n FROM grades")[0]["n"]
    page = f"/teachers/guruhlar/{gid}/baholar"
    assert post(client, page, {"title": "X", "max_score": "10"}, page=page).status_code == 302
    assert q(app, "SELECT COUNT(*) AS n FROM grades")[0]["n"] == before  # demo ustoz o'zgartira olmaydi


def test_demo_student_cabinet(client):
    r = post(client, "/kabinet/kirish", {"phone": "+998 90 000 00 01", "password": "demo2026"})
    assert r.status_code == 302
    page = client.get("/kabinet").get_data(as_text=True)
    assert "Guruhlarim" in page
    r = post(client, "/kabinet/parol", {"old": "demo2026", "new": "boshqaparol"}, page="/kabinet")
    assert r.status_code == 302
    client.get("/kabinet")  # flash
    token = csrf(client, "/kabinet")
    client.post("/kabinet/chiqish", data={"csrf": token})
    # parol haqiqatan almashdi
    assert post(client, "/kabinet/kirish", {"phone": "+998900000001", "password": "demo2026"}).status_code == 200
    assert post(client, "/kabinet/kirish", {"phone": "+998900000001", "password": "boshqaparol"}).status_code == 302


def test_real_admin_can_reload(app, client):
    assert login(client, "admin", "admin123").status_code == 302
    assert "Hammasini asl holiga qaytarish" in client.get("/admin").get_data(as_text=True)
    post(client, "/admin/xarajatlar", {"amount": "1000", "date": services.today(), "category": "ijara",
                                       "note": "sinov"})
    assert q(app, "SELECT COUNT(*) AS n FROM expenses WHERE note='sinov'")[0]["n"] == 1
    post(client, "/admin/demo/qayta-yuklash", {}, page="/admin")
    assert q(app, "SELECT COUNT(*) AS n FROM expenses WHERE note='sinov'")[0]["n"] == 0
    assert q(app, "SELECT COUNT(*) AS n FROM users WHERE username='admin'")[0]["n"] == 1


def test_no_demo_without_flag(tmp_path):
    app = create_app({"TESTING": True, "DB_PATH": str(tmp_path / "n.db"), "ADMIN_PASSWORD": "a",
                      "SECRET_KEY": "t", "DATABASE_URL": ""})
    c = app.test_client()
    assert "namuna sayt" not in c.get("/").get_data(as_text=True)
    assert q(app, "SELECT COUNT(*) AS n FROM students")[0]["n"] == 0
    assert q(app, "SELECT COUNT(*) AS n FROM users WHERE username='demo'")[0]["n"] == 0


def test_demo_editable_mode(app, client):
    """Standart holatda demo loginlar hamma narsani (parollarni ham) o'zgartira oladi va tiklay oladi."""
    assert login(client, "demo", "demo2026").status_code == 302
    assert "parollarni ham" in client.get("/admin").get_data(as_text=True)
    post(client, "/admin/xarajatlar", {"amount": "1000", "date": services.today(), "category": "ijara",
                                       "note": "demo-sinov"})
    assert q(app, "SELECT COUNT(*) AS n FROM expenses WHERE note='demo-sinov'")[0]["n"] == 1
    # namunaviy ota-onalarga (o'ylab topilgan Telegram ID) hech qachon xabar ketmaydi
    sent = []
    import markaz.services as _s
    orig = _s.tg_send
    _s.tg_send = lambda *a, **k: sent.append(a)
    try:
        with app.app_context():
            assert jobs.debt_reminders() == 0
            g = db.one("SELECT * FROM class_groups")
            assert jobs.absence_alerts(g, services.today(), db.all("SELECT * FROM students")) == 0
    finally:
        _s.tg_send = orig
    assert sent == []
    # demo loginlarning parollarini ham o'zgartirish mumkin
    uid = q(app, "SELECT id FROM users WHERE username='ustoz'")[0]["id"]
    post(client, f"/admin/foydalanuvchilar/{uid}", {"action": "password", "password": "buzdim123"},
         page="/admin/foydalanuvchilar")
    assert login(app.test_client(), "ustoz", "buzdim123").status_code == 302
    sid = q(app, "SELECT id FROM students WHERE phone='+998 90 000 00 01'")[0]["id"]
    post(client, f"/admin/oquvchilar/{sid}/parol", {"password": "buzdim123"}, page=f"/admin/oquvchilar/{sid}")
    assert post(app.test_client(), "/kabinet/kirish",
                {"phone": "+998900000001", "password": "demo2026"}).status_code == 200
    # demo admin hammasini tiklaydi: ma'lumotlar va parollar asl holiga qaytadi, sessiyasi uzilmaydi
    post(client, "/admin/demo/qayta-yuklash", {}, page="/admin")
    assert q(app, "SELECT COUNT(*) AS n FROM expenses WHERE note='demo-sinov'")[0]["n"] == 0
    assert client.get("/admin").status_code == 200
    assert login(app.test_client(), "ustoz", "demo2026").status_code == 302
    assert post(app.test_client(), "/kabinet/kirish",
                {"phone": "+998900000001", "password": "demo2026"}).status_code == 302
    # rejimni faqat haqiqiy admin almashtiradi
    assert post(client, "/admin/demo/rejim", {"editable": "0"}, page="/admin").status_code == 404
    admin = app.test_client()
    login(admin, "admin", "admin123")
    post(admin, "/admin/demo/rejim", {"editable": "0"}, page="/admin")
    post(client, "/admin/xarajatlar", {"amount": "1000", "date": services.today(), "category": "ijara",
                                       "note": "demo-sinov2"})
    assert q(app, "SELECT COUNT(*) AS n FROM expenses WHERE note='demo-sinov2'")[0]["n"] == 0


def test_public_reset_restores_everything(app, client):
    """Hamma parollar almashtirilib hech kim kira olmasa ham, kirish sahifasidagi tugma hammasini tiklaydi."""
    assert "Hammasini asl holiga qaytarish" in client.get("/admin/login").get_data(as_text=True)
    assert "/demo/tiklash" in client.get("/teachers/login").get_data(as_text=True)
    assert "/demo/tiklash" in client.get("/kabinet/kirish").get_data(as_text=True)
    login(client, "admin", "admin123")
    for uid in [r["id"] for r in q(app, "SELECT id FROM users")]:
        post(client, f"/admin/foydalanuvchilar/{uid}", {"action": "password", "password": "buzdim123"},
             page="/admin/foydalanuvchilar")
    post(client, "/admin/foydalanuvchilar", {"username": "begona", "password": "begona123", "role": "admin",
                                             "full_name": "Begona"}, page="/admin/foydalanuvchilar")
    with app.app_context():
        db.run("DELETE FROM faqs")
        services.save_setting("center_name", "Buzilgan nom")
        services.save_setting("google_analytics", "G-SAQLANSIN")
    anon = app.test_client()
    assert login(anon, "admin", "admin123").status_code == 200
    r = post(anon, "/demo/tiklash", {"next": "/admin/login"}, page="/admin/login")
    assert r.status_code == 302 and r.headers["Location"].endswith("/admin/login")
    assert "demo2026" in anon.get("/admin/login").get_data(as_text=True)
    for user, pw in (("admin", "admin123"), ("demo", "demo2026"), ("ustoz", "demo2026")):
        assert login(app.test_client(), user, pw).status_code == 302, user
    assert post(app.test_client(), "/kabinet/kirish",
                {"phone": "+998900000001", "password": "demo2026"}).status_code == 302
    assert q(app, "SELECT COUNT(*) AS n FROM users WHERE username='begona'")[0]["n"] == 0
    assert q(app, "SELECT COUNT(*) AS n FROM faqs")[0]["n"] > 0
    settings = {r["key"]: r["value"] for r in q(app, "SELECT key, value FROM settings")}
    assert settings["center_name"] == "Ilm Nuri Oʻquv Markazi"
    assert settings["google_analytics"] == "G-SAQLANSIN"
    # haqiqiy admin sessiyasi tiklashdan keyin ham ishlaydi
    assert client.get("/admin").status_code == 200
    # ketma-ket bosish cheklangan (bir daqiqada bir marta)
    post(anon, "/demo/tiklash", {"next": "/admin/login"}, page="/admin/login")
    assert "bir daqiqadan keyin" in anon.get("/admin/login").get_data(as_text=True)
