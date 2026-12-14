"""Telegram bot, AI administrator, avtomatik ishlar, xarajatlar va hisobot testlari."""
from types import SimpleNamespace

import pytest

from markaz import ai, bot, create_app, db, jobs, services
from test_app import login_admin, post, q


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DB_PATH": str(tmp_path / "t.db"), "ADMIN_PASSWORD": "admin123",
                       "SECRET_KEY": "t", "DATABASE_URL": "", "BOT_TOKEN": "", "ANTHROPIC_API_KEY": ""})


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def sent(monkeypatch):
    """Telegramga yuborilgan xabarlarni ushlab qoladi."""
    box = []
    monkeypatch.setattr(services, "tg_send",
                        lambda chat_id, text, kb=None, token=None: box.append((str(chat_id), text, kb)))
    return box


def msg(text=None, chat=100, contact=None, user=None):
    user = user or {"id": chat, "first_name": "Olim", "username": "olim", "language_code": "uz"}
    m = {"chat": {"id": chat, "type": "private"}, "from": user}
    if text is not None:
        m["text"] = text
    if contact:
        m["contact"] = contact
    return {"update_id": 1, "message": m}


def add_student(app, phone="+998 90 111 22 33", parent="+998 91 777 88 99"):
    with app.app_context():
        sid = db.insert("students", {"full_name": "Aziz Karimov", "phone": phone, "parent_phone": parent,
                                     "created_at": services.now_str()})
        gid = db.one("SELECT id FROM class_groups ORDER BY id")["id"]
        db.insert("enrollments", {"student_id": sid, "group_id": gid, "joined_at": services.this_month() + "-01"})
        return sid, gid


def test_bot_menu_and_signup(app, sent):
    with app.app_context():
        bot.handle_update(msg("/start"))
        assert "xush kelibsiz" in sent[-1][1]
        bot.handle_update(msg("📚 Kurslar"))
        assert "Ingliz tili" in sent[-1][1] and "soʻm" in sent[-1][1]
        bot.handle_update(msg("📍 Aloqa"))
        assert "Manzil" in sent[-1][1]
        # Yozilish: ism -> kurs -> raqam
        bot.handle_update(msg("📝 Kursga yozilish"))
        bot.handle_update(msg("Olim Valiyev"))
        assert any(b["text"] == "Ingliz tili" for row in sent[-1][2]["keyboard"] for b in row)
        bot.handle_update(msg("Ingliz tili"))
        bot.handle_update(msg("12"))
        assert "notoʻgʻri" in sent[-1][1]
        bot.handle_update(msg(contact={"phone_number": "998901234567", "user_id": 100}))
        assert "qabul qilindi" in sent[-1][1]
        lead = db.one("SELECT * FROM leads")
        assert (lead["name"], lead["course"], lead["source"]) == ("Olim Valiyev", "Ingliz tili", "telegram")
        # Rus tiliga o'tish
        bot.handle_update(msg("🇷🇺 Русский"))
        bot.handle_update(msg("📚 Курсы"))
        assert "Английский" in sent[-1][1] and "сум" in sent[-1][1]


def test_bot_cabinet_requires_own_contact(app, sent):
    add_student(app)
    with app.app_context():
        bot.handle_update(msg("👨‍👩‍👧 Kabinet"))
        assert "telefon" in sent[-1][1]
        # Birovning kontakti bilan kirib bo'lmaydi
        bot.handle_update(msg(contact={"phone_number": "+998917778899", "user_id": 555}))
        assert "oʻzingizning" in sent[-1][1]
        assert db.one("SELECT phone FROM tg_chats")["phone"] == ""
        # Ota-onaning o'z raqami
        bot.handle_update(msg(contact={"phone_number": "+998917778899", "user_id": 100}))
        assert "Aziz Karimov" in sent[-1][1] and "Qarz" in sent[-1][1]
        bot.handle_update(msg("👨‍👩‍👧 Kabinet"))
        assert "Aziz Karimov" in sent[-1][1]
        bot.handle_update(msg("🚪 Kabinetdan chiqish"))
        assert db.one("SELECT phone FROM tg_chats")["phone"] == ""
        # Noma'lum raqam
        bot.handle_update(msg("👨‍👩‍👧 Kabinet"))
        bot.handle_update(msg(contact={"phone_number": "+998935550000", "user_id": 100}))
        assert "topilmadi" in sent[-1][1]


def test_free_question_without_ai_goes_to_admin(app, sent, monkeypatch):
    notes = []
    monkeypatch.setattr(services, "notify", notes.append)
    with app.app_context():
        bot.handle_update(msg("Dam olish kunlari dars bormi?"))
    assert "administratorga" in sent[-1][1]
    assert "Dam olish" in notes[-1]


class FakeClaude:
    """Avval register_lead toolini chaqiradi, keyin matn bilan javob beradi."""

    def __init__(self):
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.calls.append(kw)
        if len(self.calls) == 1:
            return SimpleNamespace(stop_reason="tool_use", content=[
                SimpleNamespace(type="thinking", thinking=""),
                SimpleNamespace(type="tool_use", id="tu1", name="register_lead",
                                input={"name": "Malika", "phone": "+998 97 123 45 67", "course": "IELTS",
                                       "note": "kechki guruh"})])
        return SimpleNamespace(stop_reason="end_turn",
                               content=[SimpleNamespace(type="text", text="Rahmat, Malika! Administrator bogʻlanadi.")])


def test_ai_answers_and_registers_lead(app, sent, monkeypatch):
    app.config["ANTHROPIC_API_KEY"] = "test-key"
    fake = FakeClaude()
    monkeypatch.setattr(ai, "_client", lambda: fake)
    with app.app_context():
        assert ai.enabled()
        bot.handle_update(msg("IELTS ga yozilmoqchiman, Malika, +998 97 123 45 67"))
        assert sent[-1][1] == "Rahmat, Malika! Administrator bogʻlanadi."
        lead = db.one("SELECT * FROM leads")
        assert (lead["name"], lead["source"]) == ("Malika", "ai")
        # Tizim prompti markaz ma'lumotlarini o'z ichiga oladi, ikkinchi so'rovda tool natijasi bor
        first, second = fake.calls
        assert "Ingliz tili" in first["system"][0]["text"]
        assert first["model"] == "claude-opus-5-5"
        assert second["messages"][-1]["content"][0]["type"] == "tool_result"
        # Tarix saqlanadi (faqat matn)
        history = ai.load_history(db.one("SELECT history FROM tg_chats")["history"])
        assert [m["role"] for m in history] == ["user", "assistant"]
        # Admin AI ni o'chirsa, savol administratorga boradi
        services.save_setting("ai_enabled", "0")
        assert not ai.enabled()


def test_ai_failure_falls_back(app, sent, monkeypatch):
    app.config["ANTHROPIC_API_KEY"] = "test-key"

    def boom():
        raise RuntimeError("tarmoq yo'q")
    monkeypatch.setattr(ai, "_client", boom)
    with app.app_context():
        bot.handle_update(msg("Salom"))
    assert "administratorga" in sent[-1][1]


def test_debt_reminders_once_per_month(app, sent):
    sid, _ = add_student(app)
    with app.app_context():
        db.run("INSERT INTO tg_chats (chat_id, lang, phone, updated_at) VALUES ('200', 'uz', '998917778899', 'x')")
        db.run("INSERT INTO tg_chats (chat_id, lang, phone, updated_at) VALUES ('300', 'ru', '998901112233', 'x')")
        assert jobs.debt_reminders() == 2
        assert jobs.debt_reminders() == 0  # shu oyda qayta yuborilmaydi
        texts = {c: t for c, t, _ in sent}
        assert "Aziz Karimov" in texts["200"] and "soʻm" in texts["200"]
        assert "оплате" in texts["300"]


def test_run_due_sends_report_once(app, sent, monkeypatch):
    notes = []
    monkeypatch.setattr(services, "notify", notes.append)
    with app.app_context():
        services.save_setting("reminder_day", "0")
        early = services.now().replace(hour=8, minute=0)
        assert jobs.run_due(early) == []
        late = services.now().replace(hour=9, minute=5)
        assert jobs.run_due(late) == ["report"]
        assert jobs.run_due(late) == []
    assert "Kunlik hisobot" in notes[0]


def test_absence_alert_to_parent(app, client, sent):
    sid, gid = add_student(app)
    with app.app_context():
        db.run("INSERT INTO tg_chats (chat_id, lang, phone, updated_at) VALUES ('200', 'uz', '998917778899', 'x')")
    login_admin(client)
    r = post(client, f"/admin/guruhlar/{gid}/davomat", {"date": "x"}, page=f"/admin/guruhlar/{gid}/davomat")
    assert r.status_code == 302
    assert q(app, "SELECT date FROM attendance")[0]["date"] == services.today()  # noto'g'ri sana -> bugun
    parent = [t for c, t, _ in sent if c == "200"]
    assert len(parent) == 1 and "kelmadi" in parent[0]
    # Qayta saqlansa ota-onaga ikkinchi xabar ketmaydi
    post(client, f"/admin/guruhlar/{gid}/davomat", {}, page=f"/admin/guruhlar/{gid}/davomat")
    assert len([1 for c, _, _ in sent if c == "200"]) == 1


def test_expenses_and_report_pages(app, client):
    login_admin(client)
    post(client, "/admin/xarajatlar", {"amount": "2 000 000", "date": services.today(), "category": "ijara",
                                       "note": "Ijara"})
    post(client, "/admin/xarajatlar", {"amount": "-5", "date": services.today(), "category": "ijara"})
    rows = q(app, "SELECT * FROM expenses")
    assert [(r["amount"], r["category"]) for r in rows] == [(2000000, "ijara")]
    page = client.get("/admin/xarajatlar").get_data(as_text=True)
    assert "2 000 000 soʻm" in page
    assert client.get("/admin/xarajatlar?format=csv").status_code == 200
    report = client.get("/admin/hisobot").get_data(as_text=True)
    assert "Moliya" in report and "−" not in report
    assert "-2 000 000 soʻm" in report  # tushumsiz oyda foyda manfiy
    dash = client.get("/admin").get_data(as_text=True)
    assert "Shu oy foyda" in dash
    post(client, f"/admin/xarajatlar/{rows[0]['id']}/ochirish", {}, page="/admin/xarajatlar")
    assert q(app, "SELECT * FROM expenses") == []


def test_bot_settings_page(app, client):
    login_admin(client)
    page = client.get("/admin/bot").get_data(as_text=True)
    assert "Kunlik hisobot" in page and "BOT_TOKEN" in page
    post(client, "/admin/bot", {"bot_welcome": "Salom!", "ai_info": "Sinov darsi bepul", "report_time": "25:99",
                                "reminder_day": "40", "ai_enabled": "1"})
    with app.app_context():
        s = services.get_settings()
    assert (s["bot_welcome"], s["ai_info"], s["report_time"], s["reminder_day"]) == ("Salom!", "Sinov darsi bepul", "09:00", "28")
    assert (s["ai_enabled"], s["absence_notify"]) == ("1", "0")
    with app.app_context():
        assert "Sinov darsi bepul" in ai.system_prompt()
    assert client.get("/admin/qarzdorlar").status_code == 200


def test_telegram_webhook_and_cron(app, client, sent, monkeypatch):
    from markaz import hooks
    app.config["BOT_TOKEN"] = "123:abc"
    with app.test_request_context():
        secret, key = hooks.webhook_secret(), hooks.cron_key()
    update = msg("/start")
    update["update_id"] = 77
    # Maxfiy kalitsiz yoki noto'g'ri kalit bilan rad etiladi
    assert client.post("/api/telegram", json=update).status_code == 403
    assert client.post("/api/telegram", json=update,
                       headers={"X-Telegram-Bot-Api-Secret-Token": "notogri"}).status_code == 403
    h = {"X-Telegram-Bot-Api-Secret-Token": secret}
    assert client.post("/api/telegram", json=update, headers=h).status_code == 200
    assert "xush kelibsiz" in sent[-1][1]
    # Telegram bir xabarni qayta yuborsa, ikkinchi javob ketmaydi
    n = len(sent)
    assert client.post("/api/telegram", json=update, headers=h).status_code == 200
    assert len(sent) == n
    # Xato bo'lsa ham Telegram'ga 200 qaytadi
    monkeypatch.setattr(bot, "handle_update", lambda u: 1 / 0)
    assert client.post("/api/telegram", json={"update_id": 78}, headers=h).status_code == 200
    # Cron
    notes = []
    monkeypatch.setattr(services, "notify", notes.append)
    assert client.get("/api/cron?key=notogri").status_code == 403
    r = client.get(f"/api/cron?key={key}")
    assert r.status_code == 200 and r.json["ok"]
    # Admin sahifasida ulash tugmasi va cron manzili ko'rinadi
    login_admin(client)
    monkeypatch.setattr(services, "tg_api", lambda method, payload, timeout=10: {"ok": True, "result": {}})
    page = client.get("/admin/bot").get_data(as_text=True)
    assert "/api/cron?key=" + key in page and "Botni shu saytga ulash" in page
    r = post(client, "/admin/bot/webhook", {}, page="/admin/bot")
    assert r.status_code == 302


def test_webhook_disabled_without_token(client):
    assert client.post("/api/telegram", json={}).status_code == 404


def test_reports_go_through_admin_bot(app, monkeypatch):
    """ADMIN_BOT_TOKEN bo'lsa: hisobot va bildirishnomalar alohida botdan, mijozlarga javob asosiy botdan."""
    calls = []
    monkeypatch.setattr(services, "tg_api", lambda method, payload, timeout=10, token=None:
                        calls.append((payload.get("chat_id"), token or "CLIENT")) or {"ok": True})
    app.config.update(TESTING=False, BOT_TOKEN="CLIENT", ADMIN_BOT_TOKEN="ADMIN", CHAT_ID="42")
    with app.test_request_context():
        services.notify("Kunlik hisobot")
        services.tg_send("777", "Salom, mijoz")
        app.config["ADMIN_BOT_TOKEN"] = ""
        services.notify("Yangi ariza")
    assert calls == [("42", "ADMIN"), ("777", "CLIENT"), ("42", "CLIENT")]
