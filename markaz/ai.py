"""AI administrator: Telegram'da mijozlar savollariga markaz ma'lumotlari asosida javob beradi
va telefon raqamini qoldirganlarni arizalar ro'yxatiga yozadi (Claude API)."""
import json
import logging

from flask import current_app

from . import db, services

log = logging.getLogger(__name__)

MAX_HISTORY = 12          # bot eslab qoladigan oxirgi xabarlar soni
MAX_TOOL_ROUNDS = 4       # bitta javobda tool chaqiruvlari chegarasi

TOOLS = [{
    "name": "register_lead",
    "description": ("Mijozni kursga yozilish arizasi sifatida markaz CRM tizimiga yozadi. Faqat mijoz o'z ismi "
                    "va telefon raqamini aniq bergan va yozilmoqchi ekanini bildirganda chaqiring. "
                    "Raqamni o'zingiz to'qimang."),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Mijozning ismi"},
            "phone": {"type": "string", "description": "Telefon raqami, mijoz yozganidek"},
            "course": {"type": "string", "description": "Qiziqqan kurs nomi, noma'lum bo'lsa bo'sh satr"},
            "note": {"type": "string", "description": "Qisqa izoh: daraja, qulay vaqt va h.k. Bo'lmasa bo'sh satr"},
        },
        "required": ["name", "phone", "course", "note"],
        "additionalProperties": False,
    },
}]


def enabled():
    return bool(current_app.config.get("ANTHROPIC_API_KEY")) and services.get_settings().get("ai_enabled") == "1"


def _client():
    import anthropic
    return anthropic.Anthropic(api_key=current_app.config["ANTHROPIC_API_KEY"], timeout=60, max_retries=2)


def knowledge():
    """Markaz haqidagi ochiq ma'lumotlar: kurslar, guruhlar jadvali, savol-javoblar, aloqa."""
    s = services.get_settings()
    lines = [f"Markaz: {s['center_name']}", f"Manzil: {s['address']}", f"Telefon: {s['phone']}",
             f"Ish vaqti: {s['work_hours']}"]
    if s.get("telegram"):
        lines.append(f"Telegram: @{s['telegram']}")
    lines.append("\nKURSLAR:")
    for c in db.all("SELECT * FROM courses WHERE active=1 ORDER BY sort, id"):
        lines.append(f"- {c['title']} ({c['title_ru'] or c['title']}): oyiga {c['price']:,} so'm".replace(",", " ")
                     + f"; davomiyligi: {c['duration']}; daraja: {c['level']}. {c['short']}")
    groups = db.all("""SELECT g.name, g.days, g.time, c.title FROM class_groups g
                       LEFT JOIN courses c ON c.id=g.course_id WHERE g.status='active' ORDER BY c.title, g.time""")
    if groups:
        lines.append("\nGURUHLAR JADVALI:")
        lines += [f"- {g['title'] or ''}: {g['name']}, kunlari {g['days']}, soat {g['time']}" for g in groups]
    faqs = db.all("SELECT question, answer FROM faqs ORDER BY sort, id")
    if faqs:
        lines.append("\nKO'P SO'RALADIGAN SAVOLLAR:")
        lines += [f"S: {f['question']}\nJ: {f['answer']}" for f in faqs]
    if s.get("ai_info"):
        lines.append("\nQO'SHIMCHA MA'LUMOT (admin yozgan):\n" + s["ai_info"])
    return "\n".join(lines)


def system_prompt():
    s = services.get_settings()
    return f"""Siz "{s['center_name']}" o'quv markazining Telegram'dagi administratorisiz.
Vazifangiz: ota-onalar va o'quvchilarning kurslar, narxlar, jadval, manzil haqidagi savollariga qisqa,
samimiy va aniq javob berish hamda ularni sinov darsiga yoki kursga yozish.

Qoidalar:
- Mijoz qaysi tilda yozsa (o'zbek yoki rus), o'sha tilda javob bering. O'zbekcha lotin yozuvida, ʻ va ʼ belgilari bilan.
- Faqat quyidagi ma'lumotlarga tayaning. Ma'lumot bo'lmasa, to'qimang: administrator telefon orqali aniqlab berishini ayting.
- Chegirma, kafolat yoki narx bo'yicha o'zingizdan va'da bermang.
- Javoblar qisqa bo'lsin: 1-4 gap, kerak bo'lsa ro'yxat. Markdown sarlavhalarisiz.
- Mijoz yozilmoqchi bo'lsa, ismi va telefon raqamini so'rang, ikkalasi ham bo'lgach register_lead toolini chaqiring
  va administrator tez orada bog'lanishini ayting.
- O'quvchining to'lovi, qarzi, davomati haqida so'rashsa: botdagi "Kabinet" tugmasi orqali ko'rish mumkinligini ayting.
- Markazga aloqasi yo'q mavzularda qisqa va xushmuomala rad eting.

MARKAZ MA'LUMOTLARI:
{knowledge()}"""


def _register_lead(args, chat):
    name = str(args.get("name", "")).strip()[:100]
    phone = str(args.get("phone", "")).strip()[:30]
    if len(name) < 2 or len(services.digits(phone)) < 9:
        return "Xato: ism yoki telefon raqami to'liq emas. Mijozdan qayta so'rang.", True
    course = str(args.get("course", "")).strip()[:100]
    note = ("Telegram AI bot. " + str(args.get("note", "")).strip())[:300]
    db.insert("leads", {"name": name, "phone": phone, "course": course, "status": "yangi", "note": note,
                        "source": "ai", "created_at": services.now_str()})
    username = chat.get("username")
    services.notify(f"🤖 AI bot yangi ariza qabul qildi\n👤 {name}\n📞 {phone}\n📚 {course or '—'}"
                    + (f"\n✈️ @{username}" if username else "") + (f"\n📝 {args.get('note')}" if args.get("note") else ""))
    return "Ariza saqlandi. Administrator mijoz bilan bog'lanadi.", False


def answer(history, text, chat=None):
    """history: [{"role": "user"|"assistant", "content": str}, ...]. Javob matni va yangi tarixni qaytaradi."""
    chat = chat or {}
    cfg = current_app.config
    history = history[-MAX_HISTORY:]
    while history and history[0]["role"] != "user":  # suhbat foydalanuvchi xabaridan boshlanishi shart
        history = history[1:]
    messages = [*history, {"role": "user", "content": text[:2000]}]
    convo = list(messages)  # shu javob davomidagi tool chaqiruvlari bilan to'liq suhbat
    reply = ""
    for _ in range(MAX_TOOL_ROUNDS + 1):
        response = _client().beta.messages.create(
            model=cfg.get("AI_MODEL") or "claude-opus-5-5",
            max_tokens=2000,
            system=[{"type": "text", "text": system_prompt(), "cache_control": {"type": "ephemeral"}}],
            tools=TOOLS,
            messages=convo,
            output_config={"effort": cfg.get("AI_EFFORT") or "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            break
        reply = "\n".join(b.text for b in response.content if b.type == "text").strip()
        tool_calls = [b for b in response.content if b.type == "tool_use"]
        if response.stop_reason != "tool_use" or not tool_calls:
            break
        convo.append({"role": "assistant", "content": response.content})
        results = []
        for call in tool_calls:
            if call.name == "register_lead" and isinstance(call.input, dict):
                result, is_error = _register_lead(call.input, chat)
            else:
                result, is_error = f"Noma'lum tool: {call.name}", True
            results.append({"type": "tool_result", "tool_use_id": call.id, "content": result, "is_error": is_error})
        convo.append({"role": "user", "content": results})
    if not reply:
        reply = fallback_text()
    # Keyingi suhbat uchun faqat matnni saqlaymiz (fikrlash bloklari qayta yuborilmaydi)
    new_history = [*messages, {"role": "assistant", "content": reply}][-MAX_HISTORY:]
    return reply, new_history


def fallback_text(lang="uz"):
    s = services.get_settings()
    if lang == "ru":
        return f"Ваш вопрос передан администратору. Также можно позвонить: {s['phone']}"
    return f"Savolingiz administratorga yetkazildi. Tezroq javob uchun qoʻngʻiroq qiling: {s['phone']}"


def load_history(raw):
    try:
        data = json.loads(raw or "[]")
        return [m for m in data if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)]
    except (ValueError, AttributeError):
        return []
