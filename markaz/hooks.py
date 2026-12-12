"""Bepul hostinglar (masalan, Render) uchun: alohida worker jarayonisiz ishlash.

- /api/telegram  — Telegram webhook: bot xabarlari to'g'ridan-to'g'ri saytga keladi.
- /api/cron      — tashqi cron-xizmat (cron-job.org) har 5-10 daqiqada chaqiradi:
                   ertalabki hisobot va eslatmalar shu yerda bajariladi.
"""
import hashlib
import hmac
import logging

from flask import Blueprint, abort, current_app, jsonify, request

from . import bot, db, jobs, services

log = logging.getLogger(__name__)
bp = Blueprint("hooks", __name__)


def _derived(name):
    """SECRET_KEY va BOT_TOKEN dan barqaror maxfiy kalit (alohida sozlash shart emas)."""
    base = f"{current_app.config['SECRET_KEY']}:{current_app.config.get('BOT_TOKEN', '')}:{name}"
    return hashlib.sha256(base.encode()).hexdigest()[:40]


def webhook_secret():
    return _derived("telegram-webhook")


def cron_key():
    return current_app.config.get("CRON_KEY") or _derived("cron")


def base_url():
    url = current_app.config.get("SITE_URL") or request.host_url.rstrip("/")
    if url.startswith("http://") and "localhost" not in url and "127.0.0.1" not in url:
        url = "https://" + url[len("http://"):]  # Telegram faqat https manzilni qabul qiladi
    return url


@bp.post("/api/telegram")
def telegram():
    if not current_app.config.get("BOT_TOKEN"):
        abort(404)
    got = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(got, webhook_secret()):
        abort(403)
    update = request.get_json(silent=True) or {}
    update_id = update.get("update_id")
    # Telegram javob kechiksa xabarni qayta yuboradi: bir xabarga ikki marta javob bermaslik uchun
    if update_id is not None and not services.once(f"tg-update:{update_id}"):
        return jsonify(ok=True)
    try:
        bot.handle_update(update)
    except Exception:
        log.exception("Telegram xabarini qayta ishlashda xato")
        db.db().rollback()
    return jsonify(ok=True)  # har doim 200: aks holda Telegram bir xabarni qayta-qayta yuboradi


@bp.route("/api/cron", methods=["GET", "POST"])
def cron():
    if not hmac.compare_digest(request.args.get("key", ""), cron_key()):
        abort(403)
    return jsonify(ok=True, done=jobs.run_due())


def set_webhook():
    """Telegram'ga xabarlarni shu saytga yuborishni aytadi. Telegram javobini qaytaradi."""
    return services.tg_api("setWebhook", {"url": base_url() + "/api/telegram",
                                          "secret_token": webhook_secret(),
                                          "allowed_updates": ["message"], "drop_pending_updates": False})


def webhook_info():
    res = services.tg_api("getWebhookInfo", {}) or {}
    return res.get("result") or {}
