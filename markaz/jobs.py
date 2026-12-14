"""Avtomatik ishlar: ertalabki hisobot, qarz eslatmalari, darsga kelmaganlik haqida ota-onaga xabar."""
from datetime import timedelta

from . import bot, db, demo, services


def daily_report(day=None):
    """Kechagi kun natijalari va umumiy holat (markaz egasi uchun)."""
    day = day or (services.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    month = day[:7]
    leads = db.all("SELECT source FROM leads WHERE created_at LIKE ?", (day + "%",))
    by_source = {}
    for lead in leads:
        label = services.LEAD_SOURCES.get(lead["source"] or "", lead["source"])
        by_source[label] = by_source.get(label, 0) + 1
    paid_day = db.scalar("SELECT COALESCE(SUM(amount),0) AS s FROM payments WHERE created_at LIKE ?", (day + "%",))
    paid_month = db.scalar("SELECT COALESCE(SUM(amount),0) AS s FROM payments WHERE month=?", (month,))
    spent_month = db.scalar("SELECT COALESCE(SUM(amount),0) AS s FROM expenses WHERE date LIKE ?", (month + "%",))
    absent = db.scalar("SELECT COUNT(*) AS n FROM attendance WHERE date=? AND present=0", (day,))
    new_waiting = db.scalar("SELECT COUNT(*) AS n FROM leads WHERE status='yangi'")
    debts = services.debtors()
    debt_total = sum(d["debt"] for d in debts)
    m = services.money
    lines = [f"📊 Kunlik hisobot — {day}", "",
             f"📥 Yangi arizalar: {len(leads)}" + (" (" + ", ".join(f"{k}: {v}" for k, v in by_source.items()) + ")"
                                                  if by_source else ""),
             f"⏳ Javob kutayotgan arizalar: {new_waiting}",
             f"💰 Kecha tushum: {m(paid_day)}",
             f"📈 {month} oyi tushumi: {m(paid_month)}",
             f"📉 {month} oyi xarajati: {m(spent_month)}",
             f"💵 {month} oyi foydasi: {m(paid_month - spent_month)}",
             f"🚫 Kecha darsga kelmaganlar: {absent}",
             f"⚠️ Umumiy qarz: {m(debt_total)} ({len({d['student_id'] for d in debts})} kishi)"]
    if debts:
        lines += ["", "Eng katta qarzlar:"] + [f"• {d['full_name']} — {m(d['debt'])}" for d in debts[:5]]
    return "\n".join(lines)


def send_daily_report(day=None):
    return services.notify(daily_report(day))


def debt_reminders(month=None):
    """Telegram botga ulangan qarzdor o'quvchi/ota-onalarga oyiga bir marta muloyim eslatma yuboradi.
    Yuborilgan xabarlar sonini qaytaradi."""
    if demo.enabled():  # namunaviy ota-onalarning Telegram ID lari o'ylab topilgan — begonalarga yozmaslik uchun
        return 0
    month = month or services.this_month()
    phone = services.get_settings()["phone"]
    by_student = {}
    for d in services.debtors():
        by_student.setdefault(d["student_id"], []).append(d)
    sent = 0
    for student_id, rows in by_student.items():
        student = db.one("SELECT * FROM students WHERE id=?", (student_id,))
        total = sum(r["debt"] for r in rows)
        for chat in bot.linked_chats(student):
            if not services.once(f"debt:{student_id}:{chat['chat_id']}:{month}"):
                continue
            if chat["lang"] == "ru":
                text = (f"Здравствуйте! Напоминаем об оплате обучения.\n🎓 {student['full_name']}\n"
                        f"💵 К оплате: {bot.money(total, 'ru')}\nЕсли вы уже оплатили, просто проигнорируйте это "
                        f"сообщение. Вопросы: {phone}")
            else:
                text = (f"Assalomu alaykum! Oʻqish toʻlovi haqida eslatma.\n🎓 {student['full_name']}\n"
                        f"💵 Toʻlanishi kerak: {bot.money(total)}\nAgar toʻlagan boʻlsangiz, bu xabarga eʼtibor "
                        f"bermang. Savollar uchun: {phone}")
            services.tg_send(chat["chat_id"], text)
            sent += 1
    return sent


def absence_alerts(group, date, students):
    """Darsga kelmagan o'quvchining ota-onasiga xabar (bir kunda bir marta)."""
    if demo.enabled() or services.get_settings().get("absence_notify") != "1":
        return 0
    sent = 0
    for s in students:
        for chat in bot.linked_chats(s):
            if not services.once(f"absent:{s['id']}:{group['id']}:{date}:{chat['chat_id']}"):
                continue
            if chat["lang"] == "ru":
                text = f"ℹ️ {s['full_name']} сегодня ({date}) не пришёл(ла) на занятие группы «{group['name']}»."
            else:
                text = f"ℹ️ {s['full_name']} bugun ({date}) «{group['name']}» guruhi darsiga kelmadi."
            services.tg_send(chat["chat_id"], text)
            sent += 1
    return sent


def run_due(now=None):
    """Har daqiqada chaqiriladi: vaqti kelgan ishlarni bir martadan bajaradi."""
    now = now or services.now()
    if demo.refresh_if_needed():
        return ["demo"]
    if demo.enabled():
        return []  # namoyish markazidagi soxta ota-onalarga xabar yuborilmaydi
    settings = services.get_settings()
    today = now.strftime("%Y-%m-%d")
    done = []
    report_time = settings.get("report_time") or "09:00"
    if now.strftime("%H:%M") >= report_time and services.once(f"report:{today}"):
        send_daily_report()
        done.append("report")
    day = services.to_int(settings.get("reminder_day"), 0)
    if 1 <= day <= 28 and now.day >= day and 10 <= now.hour < 20:
        if debt_reminders(now.strftime("%Y-%m")):
            done.append("debt")
    return done
