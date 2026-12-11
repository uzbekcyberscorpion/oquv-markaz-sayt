"""Ikki tillilik: o'zbekcha (asosiy) va ruscha (/ru/... manzillarda).

Shablondagi matnlar: {{ _("Kurslar") }} — rus tilida RU lug'atidan olinadi.
Bazadagi matnlar: {{ c|tr("title") }} — title_ru bo'lsa o'shani, bo'lmasa title ni ko'rsatadi.
"""
import re

from flask import g

from .i18n_ru import RU


def gettext(text):
    if g.get("lang") == "ru":
        return RU.get(text, text)
    return text


def tr(row, field):
    if not row:
        return ""
    if g.get("lang") == "ru":
        value = row.get(field + "_ru")
        if value:
            return value
    return row.get(field) or ""


DAYS_RU = {"du": "Пн", "se": "Вт", "chor": "Ср", "pay": "Чт", "ju": "Пт", "sha": "Сб", "yak": "Вс"}


def days(text):
    """'Du, Chor, Ju' -> 'Пн, Ср, Пт' (rus tilida)."""
    if g.get("lang") != "ru" or not text:
        return text or ""
    return re.sub(r"[A-Za-zʻ']+", lambda m: DAYS_RU.get(m.group(0).lower(), m.group(0)), text)


def alt_paths(path):
    """Joriy sahifaning o'zbekcha va ruscha manzillari (til almashtirgich va hreflang uchun)."""
    if path == "/ru" or path.startswith("/ru/"):
        uz = path[3:] or "/"
    else:
        uz = path
    ru = "/ru" + uz if uz != "/" else "/ru/"
    return {"uz": uz, "ru": ru}
