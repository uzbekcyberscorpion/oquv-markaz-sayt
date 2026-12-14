"""Uch tillilik: o'zbekcha (asosiy), ruscha (/ru/...) va inglizcha (/en/...).

Shablondagi matnlar: {{ _("Kurslar") }} — rus/ingliz tilida RU/EN lug'atidan olinadi.
Bazadagi matnlar: {{ c|tr("title") }} — title_ru / title_en bo'lsa o'shani, bo'lmasa title ni ko'rsatadi.
"""
import re

from flask import g

from .i18n_en import EN
from .i18n_ru import RU

LANGS = ("uz", "ru", "en")
EXTRA = ("ru", "en")  # o'zbekchadan tashqari tillar (ularning manzili /ru, /en bilan boshlanadi)
PREFIX = {"uz": "", "ru": "/ru", "en": "/en"}
NAMES = {"uz": "Oʻzbekcha", "ru": "Русский", "en": "English"}
DICTS = {"ru": RU, "en": EN}


def current():
    return g.get("lang", "uz")


def lang_of(path):
    for code in EXTRA:
        if path == "/" + code or path.startswith(f"/{code}/"):
            return code
    return "uz"


def gettext(text):
    table = DICTS.get(current())
    return table.get(text, text) if table else text


def tr(row, field):
    if not row:
        return ""
    lang = current()
    if lang in EXTRA:
        value = row.get(f"{field}_{lang}")
        if value:
            return value
    return row.get(field) or ""


DAYS = {
    "ru": {"du": "Пн", "se": "Вт", "chor": "Ср", "pay": "Чт", "ju": "Пт", "sha": "Сб", "yak": "Вс"},
    "en": {"du": "Mon", "se": "Tue", "chor": "Wed", "pay": "Thu", "ju": "Fri", "sha": "Sat", "yak": "Sun"},
}


def days(text):
    """'Du, Chor, Ju' -> 'Пн, Ср, Пт' / 'Mon, Wed, Fri'."""
    table = DAYS.get(current())
    if not table or not text:
        return text or ""
    return re.sub(r"[A-Za-zʻ']+", lambda m: table.get(m.group(0).lower(), m.group(0)), text)


def alt_paths(path):
    """Joriy sahifaning har bir tildagi manzili (til almashtirgich va hreflang uchun)."""
    lang = lang_of(path)
    uz = path[len(PREFIX[lang]):] or "/" if lang != "uz" else path
    return {code: (PREFIX[code] + uz if uz != "/" else PREFIX[code] + "/") for code in LANGS}
