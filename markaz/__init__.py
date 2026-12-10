import os
import secrets

from dotenv import load_dotenv
from flask import Flask, abort, request, session
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import generate_password_hash

from . import db, services

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def create_app(test_config=None):
    load_dotenv()
    app = Flask(__name__, static_folder=os.path.join(ROOT, "static"), static_url_path="",
                template_folder=os.path.join(ROOT, "templates"))
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        BOT_TOKEN=os.environ.get("BOT_TOKEN", ""),
        CHAT_ID=os.environ.get("CHAT_ID", ""),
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
    def csrf_protect():
        if request.method == "POST" and not request.path.startswith("/api/"):
            token = session.get("csrf")
            if not token or token != request.form.get("csrf"):
                abort(400, "Sahifa eskirgan. Qaytadan urinib koʻring.")

    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return session["csrf"]

    @app.context_processor
    def inject():
        return {"csrf_token": csrf_token, "site": services.get_settings(),
                "LEAD_STATUSES": services.LEAD_STATUSES, "PAY_METHODS": services.PAY_METHODS}

    app.jinja_env.filters["money"] = services.money
    app.jinja_env.filters["lines"] = lambda s: [x.strip() for x in (s or "").splitlines() if x.strip()]
    app.jinja_env.filters["course_icon"] = services.course_icon
    app.jinja_env.filters["initials"] = lambda s: "".join(w[0] for w in (s or "?").split()[:2]).upper()

    from .public import bp as public_bp
    from .auth import bp as auth_bp
    from .admin import bp as admin_bp
    from .cabinet import bp as cabinet_bp
    for bp in (public_bp, auth_bp, admin_bp, cabinet_bp):
        app.register_blueprint(bp)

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
    if not db.scalar("SELECT COUNT(*) AS n FROM courses"):
        from .seed import seed_content
        seed_content()
