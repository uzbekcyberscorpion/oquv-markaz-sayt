"""Ochiq sayt sahifalari va ariza API."""
from flask import Blueprint, Response, abort, current_app, g, jsonify, render_template, request, url_for

from . import db, i18n, services
from .i18n import gettext as _

bp = Blueprint("public", __name__)


def active_courses():
    return db.all("SELECT * FROM courses WHERE active=1 ORDER BY sort, id")


def schedule():
    return db.all("""SELECT g.*, c.title AS course_title, c.title_ru AS course_title_ru, c.title_en AS course_title_en, c.slug AS course_slug, t.name AS teacher_name
                     FROM class_groups g LEFT JOIN courses c ON c.id=g.course_id
                     LEFT JOIN teachers t ON t.id=g.teacher_id
                     WHERE g.status='active' ORDER BY c.sort, g.id""")


@bp.get("/")
def home():
    faqs = db.all("SELECT * FROM faqs ORDER BY sort, id")
    faq_ld = {"@context": "https://schema.org", "@type": "FAQPage",
              "mainEntity": [{"@type": "Question", "name": f["question"],
                              "acceptedAnswer": {"@type": "Answer", "text": f["answer"]}} for f in faqs]} if faqs else None
    return render_template("public/home.html", page="home", courses=active_courses(), faqs=faqs, faq_ld=faq_ld,
                           teachers=db.all("SELECT * FROM teachers WHERE active=1 ORDER BY sort, id LIMIT 4"),
                           testimonials=db.all("SELECT * FROM testimonials WHERE active=1 ORDER BY sort, id"),
                           news=db.all("SELECT * FROM news WHERE published=1 ORDER BY id DESC LIMIT 3"))


@bp.get("/kurslar")
def courses():
    return render_template("public/courses.html", page="kurslar", courses=active_courses(), groups=schedule())


@bp.get("/kurslar/<slug>")
def course(slug):
    item = db.one("SELECT * FROM courses WHERE slug=? AND active=1", (slug,))
    if not item:
        abort(404)
    groups = [g for g in schedule() if g["course_id"] == item["id"]]
    return render_template("public/course.html", page="kurslar", course=item, groups=groups,
                           courses=active_courses())


@bp.get("/ustozlar")
def teachers():
    return render_template("public/teachers.html", page="ustozlar",
                           teachers=db.all("SELECT * FROM teachers WHERE active=1 ORDER BY sort, id"))


@bp.get("/natijalar")
def results():
    return render_template("public/results.html", page="natijalar",
                           testimonials=db.all("SELECT * FROM testimonials WHERE active=1 ORDER BY sort, id"))


@bp.get("/yangiliklar")
def news_list():
    return render_template("public/news.html", page="yangiliklar",
                           items=db.all("SELECT * FROM news WHERE published=1 ORDER BY id DESC"))


@bp.get("/yangiliklar/<slug>")
def news_item(slug):
    item = db.one("SELECT * FROM news WHERE slug=? AND published=1", (slug,))
    if not item:
        abort(404)
    return render_template("public/news_item.html", page="yangiliklar", item=item)


@bp.get("/aloqa")
def contact():
    return render_template("public/contact.html", page="aloqa", courses=active_courses(),
                           selected=request.args.get("kurs", ""))


@bp.post("/api/lead")
def lead():
    data = request.get_json(silent=True) or request.form
    if str(data.get("website", "")).strip():  # spam-bot tuzog'i (yashirin maydon)
        return jsonify(ok=True)
    name = str(data.get("name", "")).strip()[:100]
    phone = str(data.get("phone", "")).strip()[:30]
    course = str(data.get("course", "")).strip()[:100]
    if len(name) < 2 or len(services.digits(phone)) < 9:
        return jsonify(ok=False, error=_("Ism va telefon raqamni toʻgʻri kiriting")), 400
    if str(data.get("consent", "")).lower() not in ("1", "true", "on", "yes"):
        return jsonify(ok=False, error=_("Maʼlumotlarni qayta ishlashga rozilik bering")), 400
    note = {"ru": "Sayt: rus tilida", "en": "Sayt: ingliz tilida"}.get(g.get("lang"), "")
    tag = {"ru": " (RU)", "en": " (EN)"}.get(g.get("lang"), "")
    db.insert("leads", {"name": name, "phone": phone, "course": course, "status": "yangi",
                        "note": note, "source": "sayt", "created_at": services.now_str()})
    services.notify(f"🆕 Yangi ariza{tag}\n👤 {name}\n📞 {phone}\n📚 {course}")
    return jsonify(ok=True)


@bp.get("/maxfiylik")
def privacy():
    return render_template("public/privacy.html", page="maxfiylik")


@bp.get("/health")
def health():
    """Server monitoringi uchun: sayt va baza ishlayaptimi."""
    try:
        db.scalar("SELECT 1 AS ok")
    except Exception:
        return jsonify(ok=False), 503
    return jsonify(ok=True)


# ---------- SEO ----------
def _base():
    return current_app.config["SITE_URL"] or request.url_root.rstrip("/")


def _only_main_site():
    if request.blueprint in ("public_ru", "public_en"):  # /ru/robots.txt kabi nusxalar kerak emas
        abort(404)


@bp.get("/robots.txt")
def robots():
    _only_main_site()
    body = f"User-agent: *\nDisallow: /admin\nDisallow: /kabinet\nSitemap: {_base()}/sitemap.xml\n"
    return Response(body, mimetype="text/plain")


@bp.get("/sitemap.xml")
def sitemap():
    _only_main_site()
    paths = [url_for(f"public.{p}") for p in ("home", "courses", "teachers", "results", "news_list", "contact", "privacy")]
    paths += [url_for("public.course", slug=c["slug"]) for c in active_courses()]
    paths += [url_for("public.news_item", slug=n["slug"])
              for n in db.all("SELECT slug FROM news WHERE published=1")]
    base = _base()
    urls = ""
    for p in paths:
        versions = i18n.alt_paths(p)
        alt = "".join(f'<xhtml:link rel="alternate" hreflang="{code}" href="{base}{v}"/>' for code, v in versions.items())
        urls += "".join(f"<url><loc>{base}{v}</loc>{alt}</url>" for v in versions.values())
    xml = ('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
           f'xmlns:xhtml="http://www.w3.org/1999/xhtml">{urls}</urlset>')
    return Response(xml, mimetype="application/xml")


@bp.app_errorhandler(404)
def not_found(e):
    return render_template("public/error.html", code=404, message=_("Sahifa topilmadi")), 404


@bp.app_errorhandler(403)
def forbidden(e):
    return render_template("public/error.html", code=403, message=_("Bu sahifaga ruxsatingiz yoʻq")), 403


@bp.app_errorhandler(400)
def bad_request(e):
    return render_template("public/error.html", code=400, message=getattr(e, "description", "Notoʻgʻri soʻrov")), 400
