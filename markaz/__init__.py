import os
import secrets

from dotenv import load_dotenv
from flask import Flask, abort, g, request, session
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash

from . import db, demo, i18n, services

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def create_app(test_config=None):
    load_dotenv()
    app = Flask(__name__, static_folder=os.path.join(ROOT, "static"), static_url_path="",
                template_folder=os.path.join(ROOT, "templates"))
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        SECRET_KEY_FIXED=bool(os.environ.get("SECRET_KEY")),
        CRON_KEY=os.environ.get("CRON_KEY", ""),
        DEMO_MODE=os.environ.get("DEMO_MODE", "") == "1",
        DEMO_PASSWORD=os.environ.get("DEMO_PASSWORD", ""),
        DEMO_PHONE=os.environ.get("DEMO_PHONE", ""),
        DEMO_CONTACT=os.environ.get("DEMO_CONTACT", ""),
        BOT_TOKEN=os.environ.get("BOT_TOKEN", ""),
        CHAT_ID=os.environ.get("CHAT_ID", ""),
        ADMIN_BOT_TOKEN=os.environ.get("ADMIN_BOT_TOKEN", ""),  # ixtiyoriy: hisobotlar uchun alohida bot
        ANTHROPIC_API_KEY=os.environ.get("ANTHROPIC_API_KEY", ""),
        AI_MODEL=os.environ.get("AI_MODEL", "claude-opus-5-5"),
        AI_EFFORT=os.environ.get("AI_EFFORT", "low"),
        ADMIN_PASSWORD=os.environ.get("ADMIN_PASSWORD", ""),
        DB_PATH=os.environ.get("DB_PATH", os.path.join(ROOT, "leads.db")),
        DATABASE_URL=os.environ.get("DATABASE_URL", ""),
        SITE_URL=os.environ.get("SITE_URL", "").rstrip("/"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "") == "1",
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
    )
    if test_config:
        app.config.update(test_config)

    if os.environ.get("BEHIND_PROXY") == "1":  # Caddy/Nginx ortida: haqiqiy IP va https ni bilish uchun
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    app.teardown_appcontext(db.close_db)

    @app.before_request
    def set_lang():
        g.lang = i18n.lang_of(request.path)

    @app.before_request
    def csrf_protect():
        if request.method == "POST" and not request.path.startswith(("/api/", "/ru/api/", "/en/api/")):
            token = session.get("csrf")
            if not token or token != request.form.get("csrf"):
                abort(400, "Sahifa eskirgan. Qaytadan urinib koʻring.")

    app.before_request(demo.guard)

    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return session["csrf"]

    @app.context_processor
    def inject():
        lang = g.get("lang", "uz")
        site = services.get_settings()
        return {"csrf_token": csrf_token, "site": site, "festive": services.festive_on(site),
                "LEAD_STATUSES": services.LEAD_STATUSES, "PAY_METHODS": services.PAY_METHODS,
                "LEAD_SOURCES": services.LEAD_SOURCES, "EXPENSE_CATEGORIES": services.EXPENSE_CATEGORIES,
                "_": i18n.gettext, "lang": lang, "L": i18n.PREFIX.get(lang, ""), "LANG_NAMES": i18n.NAMES,
                "alt_paths": i18n.alt_paths(request.path), "demo": demo.context()}

    app.jinja_env.filters["money"] = services.money
    app.jinja_env.filters["lines"] = lambda s: [x.strip() for x in (s or "").splitlines() if x.strip()]
    app.jinja_env.filters["course_icon"] = services.course_icon
    app.jinja_env.filters["tr"] = i18n.tr
    app.jinja_env.filters["days"] = i18n.days
    app.jinja_env.filters["initials"] = lambda s: "".join(w[0] for w in (s or "?").split()[:2]).upper()

    from .public import bp as public_bp
    from .auth import bp as auth_bp
    from .admin import bp as admin_bp
    from .cabinet import bp as cabinet_bp
    from .hooks import bp as hooks_bp
    from .teacher import bp as teacher_bp
    for bp in (public_bp, auth_bp, admin_bp, cabinet_bp, hooks_bp, teacher_bp, demo.bp):
        app.register_blueprint(bp)
    app.register_blueprint(public_bp, url_prefix="/ru", name="public_ru")  # rus tilidagi sayt
    app.register_blueprint(public_bp, url_prefix="/en", name="public_en")  # ingliz tilidagi sayt

    with app.app_context():
        db.init_db()
        bootstrap(app)
        db.close_db()
    return app


def bootstrap(app):
    """Birinchi ishga tushishda admin foydalanuvchi va namunaviy kontent yaratadi."""
    if not db.scalar("SELECT COUNT(*) AS n FROM users"):
        password = app.config["ADMIN_PASSWORD"]
        if password:
            db.insert("users", {"username": "admin", "password_hash": generate_password_hash(password),
                                "role": "admin", "full_name": "Administrator",
                                "created_at": services.now_str()})
    from .seed import fill_english, fill_russian, seed_content
    if not db.scalar("SELECT COUNT(*) AS n FROM courses"):
        seed_content()
    fill_russian()
    fill_english()
    # Eski namunaviy Telegram manzili (kanal yo'q edi) -> markaz boti
    db.run("UPDATE settings SET value=? WHERE key=? AND value=?", ("namuna_academy_bot", "telegram", "namuna_academy"))
    demo.refresh_if_needed()
