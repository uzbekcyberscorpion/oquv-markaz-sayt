# Oʻquv markaz sayti va boshqaruv tizimi

Flask asosidagi toʻliq tizim: ochiq sayt, admin panel (CRM), ustoz paneli va oʻquvchi kabineti.

## Imkoniyatlar

**Ochiq sayt.** Barcha kontent admin paneldan tahrirlanadi.
- Bosh sahifa: kurslar, ustozlar, natijalar, yangiliklar, FAQ
- Kurslar roʻyxati va har bir kurs sahifasi (`/kurslar/<slug>`), dars jadvali
- Ustozlar, natijalar va fikrlar, yangiliklar va eʼlonlar
- Aloqa: ariza formasi (spam himoyasi bilan), xarita, ijtimoiy tarmoqlar
- **Ikki til:** oʻzbekcha (`/`) va ruscha (`/ru/`). Ruscha matnlar admin panelda kiritiladi, boʻsh boʻlsa oʻzbekchasi koʻrsatiladi
- Maxfiylik siyosati sahifasi va ariza formasida shaxsiy maʼlumotlarga rozilik belgisi
- SEO: `sitemap.xml` (hreflang bilan), `robots.txt`, meta, OpenGraph, schema.org (markaz, kurslar, FAQ)
- Google Search Console, Yandex Webmaster, Yandex Metrika va Google Analytics admin paneldan ulanadi. Qoʻllanma: [SEO.md](SEO.md)

**Admin panel (`/admin`)**
- Bosh panel: yangi arizalar, faol oʻquvchilar, oylik tushum, umumiy qarz, tushum grafigi
- Arizalar: holatlar, izoh, qidiruv, arizani bir bosishda oʻquvchiga aylantirish, CSV eksport
- Oʻquvchilar: profil, ota-ona telefoni, guruhlar, chegirma (%), kabinet paroli, CSV eksport
- Guruhlar: kurs, ustoz, kunlar, vaqt, xona, narx
- Davomat (sana boʻyicha) va baholar (test natijalari)
- Toʻlovlar: oy va usul boʻyicha (naqd, karta, Click, Payme), oylik hisobot, CSV
- Qarzdorlar: avtomatik hisob (qoʻshilgan oydan shu oygacha toʻlov, chegirma bilan, minus toʻlangan summa), Telegram orqali eslatma
- Xarajatlar: ish haqi, ijara, kommunal, reklama va boshqalar, oy boʻyicha, CSV
- Moliya hisoboti: 12 oylik tushum, xarajat va foyda, arizalar konversiyasi, arizalar manbasi, kurslar boʻyicha oʻquvchilar
- Kontent: kurslar, ustozlar, natijalar, savollar, yangiliklar
- Sozlamalar: markaz nomi, telefon, manzil, Telegram, Instagram, xarita, bosh sahifa matni
- Foydalanuvchilar: admin va ustoz hisoblari

**Ustozlar paneli (`/teachers`).** Admin paneldan alohida. Ustoz login yoki telefon raqami va oʻz paroli bilan kiradi
(parolni rahbar Admin → Ustozlar → ustoz → «🔑 Ustoz kabineti» boʻlimida beradi). Bu yerda faqat oʻz guruhlari:
bugungi darslar, oʻquvchilar roʻyxati, davomat, baholar va parolni oʻzgartirish. Toʻlovlar va qarzlar koʻrinmaydi.

**Oʻquvchi kabineti (`/kabinet`).** Oʻquvchi telefon raqami va admin bergan parol bilan kiradi. Guruhlari, jadvali, davomati, baholari, toʻlovlari va qarzini koʻradi, parolini oʻzgartira oladi.

**Telegram bot va AI administrator** (`python -m markaz.worker`, Docker'da `worker` xizmati):
- Mijozlar uchun: kurslar va narxlar, manzil, kursga yozilish (ariza CRMga tushadi), oʻzbek va rus tili
- AI administrator (Claude API): erkin savollarga markaz maʼlumotlari asosida javob beradi, raqamini qoldirganlarni arizaga yozadi
- Ota-ona kabineti: oʻz telefon raqami orqali kiradi, qarz, davomat va baholarni koʻradi
- Avtomatik: qarzdorlarga oyiga bir marta eslatma, darsga kelmaganda ota-onaga xabar, har kuni ertalab egasiga hisobot
- Admin guruhiga: yangi ariza, qabul qilingan toʻlov, darsga kelmaganlar

Sozlash: [DEPLOY.md](DEPLOY.md) → «Telegram bot va AI administrator».

**Xavfsizlik:** parollar hash qilinadi, barcha formalarda CSRF himoyasi bor, login urinishlari cheklangan, rollar boʻyicha ruxsatlar tekshiriladi.

## Namoyish (demo) rejimi

Mijozlarga tizimni koʻrsatish uchun: hostingda `DEMO_MODE=1` yozing. Shunda:
- bazaga toʻliq namunaviy markaz yuklanadi: 6 kurs, 8 guruh, ~50 oʻquvchi, 6 oylik toʻlovlar, davomat,
  baholar, xarajatlar, arizalar, qarzdorlar (sanalar har oy avtomatik yangilanadi);
- faqat koʻrish uchun loginlar ochiladi: `demo` (rahbar paneli), `ustoz` (ustoz paneli), parol `demo2026`;
  oʻquvchi kabineti: `+998 90 000 00 01` / `demo2026`;
- sayt tepasida «Bu namuna sayt» yozuvi va `DEMO_CONTACT` dagi Telegram'ga havola chiqadi;
- oʻzingizning `admin` loginingiz bilan hamma narsani oʻzgartira olasiz, bosh panelda
  «Demo maʼlumotlarni yangilash» tugmasi bor.

**Haqiqiy markaz saytida yoqmang:** demo rejim bazadagi oʻquvchi, toʻlov va arizalarni oʻchirib yuboradi.

## Ishga tushirish

```bash
pip install -r requirements.txt
cp .env.example .env   # qiymatlarni toʻldiring
python app.py          # http://127.0.0.1:5000
```

Birinchi ishga tushishda `admin` loginli foydalanuvchi `ADMIN_PASSWORD` paroli bilan yaratiladi va namunaviy kontent qoʻshiladi.

Productionda: `gunicorn app:app`.

**Oʻz serveringizga (VPS) oʻrnatish:** [DEPLOY.md](DEPLOY.md). Docker, PostgreSQL, avtomatik HTTPS va kunlik zaxira nusxa bir buyruq bilan oʻrnatiladi.

## Testlar

```bash
pip install pytest
python -m pytest
```

## Tuzilma

```
app.py              kirish nuqtasi
markaz/
  __init__.py       ilova, CSRF, filtrlar
  db.py             SQLite/PostgreSQL qatlami va sxema
  services.py       sozlamalar, Telegram, qarz hisobi
  auth.py           kirish va rollar
  public.py         ochiq sayt
  admin.py          admin panel
  teacher.py        ustozlar paneli (/teachers)
  lessons.py        guruh, davomat va baholar (ikkala panel uchun umumiy)
  cabinet.py        oʻquvchi kabineti
  bot.py            Telegram bot (menyu, yozilish, ota-ona kabineti)
  ai.py             AI administrator (Claude API)
  jobs.py           ertalabki hisobot, qarz eslatmalari, darsga kelmaganlik xabari
  worker.py         fon jarayoni: bot + har daqiqalik avtomatik ishlar
  seed.py           namunaviy kontent
templates/          Jinja shablonlari (public, admin, cabinet, auth)
static/             style.css, admin.css, app.js
tests/              pytest testlari
deploy/             server skriptlari: install, update, restore, backup, Caddyfile
Dockerfile, docker-compose.yml, gunicorn.conf.py
```
