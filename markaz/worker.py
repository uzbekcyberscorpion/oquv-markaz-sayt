"""Fon jarayoni: Telegram botni ishlatadi (long polling) va har daqiqada avtomatik ishlarni bajaradi.

Ishga tushirish:  python -m markaz.worker
Docker'da:       docker-compose.yml dagi "worker" xizmati.
"""
import logging
import time

from . import bot, create_app, db, jobs, services

log = logging.getLogger("markaz.worker")


def run():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    app = create_app()
    if not app.config.get("BOT_TOKEN"):
        log.error("BOT_TOKEN .env faylida yozilmagan — bot va eslatmalar ishlamaydi.")
        while True:  # konteyner qayta-qayta ishga tushmasligi uchun kutib turamiz
            time.sleep(3600)
    with app.app_context():
        services.tg_api("deleteWebhook", {})
        me = services.tg_api("getMe", {}) or {}
        log.info("Bot ishga tushdi: @%s", (me.get("result") or {}).get("username", "?"))
    offset, last_jobs = 0, 0.0
    while True:
        with app.app_context():
            try:
                if time.time() - last_jobs >= 60:
                    last_jobs = time.time()
                    done = jobs.run_due()
                    if done:
                        log.info("Bajarildi: %s", ", ".join(done))
                res = services.tg_api("getUpdates", {"offset": offset, "timeout": 25,
                                                     "allowed_updates": ["message"]}, timeout=35)
                if not res or not res.get("ok"):
                    time.sleep(5)
                    continue
                for update in res["result"]:
                    offset = update["update_id"] + 1
                    try:
                        bot.handle_update(update)
                    except Exception:
                        log.exception("Xabarni qayta ishlashda xato")
                        db.db().rollback()
            except Exception:
                log.exception("Worker siklida xato")
                time.sleep(5)
            finally:
                db.close_db()


if __name__ == "__main__":
    run()
