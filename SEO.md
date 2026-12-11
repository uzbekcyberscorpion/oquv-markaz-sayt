# Sayt mijozlarga tezroq topilishi uchun

Saytning texnik qismi tayyor: sarlavhalar, tavsiflar, `sitemap.xml`, ikki tilli sahifalar (`hreflang`) va qidiruv tizimlari uchun tuzilgan maʼlumot (schema.org).
Quyidagi ishlarni siz **bir marta** bajarasiz. Har biri 5–15 daqiqa oladi.

Barcha kodlar admin panelda kiritiladi: **⚙️ Sozlamalar → Qidiruv tizimlari va statistika**.
Butun meta-tegni yoki kodni nusxalab joylasangiz ham boʻladi: tizim kerakli qiymatni oʻzi ajratib oladi.

> Bu ishlar uchun sayt haqiqiy domenda (masalan, `markaz.uz`) ochiq boʻlishi kerak.

---

## 1. Google Search Console: Google qidiruviga qoʻshish

1. https://search.google.com/search-console ga Google hisobingiz bilan kiring.
2. **Mulk qoʻshish → URL prefiksi** ni tanlang va saytingiz manzilini yozing: `https://markaz.uz`.
3. Tasdiqlash usullaridan **HTML teg** ni tanlang. Sizga shunday teg beriladi:
   `<meta name="google-site-verification" content="AbC123...">`
4. Uni admin paneldagi **Google Search Console tasdiqlash kodi** maydoniga joylang va **Saqlash** ni bosing.
5. Search Console'ga qaytib **Tasdiqlash** ni bosing.
6. Chap menyudagi **Sitemaps** boʻlimida `sitemap.xml` ni yozib, **Yuborish** ni bosing.

Google saytni 3–14 kun ichida indekslaydi. Search Console'da qaysi soʻzlar bilan qidirib kirishganini koʻrasiz.

## 2. Yandex Webmaster: Yandex qidiruviga qoʻshish

1. https://webmaster.yandex.ru ga Yandex hisobingiz bilan kiring.
2. **Saytni qoʻshish** ni bosing va manzilni yozing.
3. **Meta-teg** usulini tanlang: `<meta name="yandex-verification" content="1a2b3c...">`
4. Uni admin paneldagi **Yandex Webmaster tasdiqlash kodi** maydoniga joylang va saqlang, soʻng **Tekshirish** ni bosing.
5. **Indekslash → Sitemap fayllari** boʻlimida `https://markaz.uz/sitemap.xml` ni qoʻshing.
6. **Sayt haqida maʼlumot → Hudud** boʻlimida shaharni (masalan, Toshkent) belgilang.

## 3. Yandex Metrika: saytga kim va qayerdan kirayotganini koʻrish

1. https://metrika.yandex.ru ga kiring va **Hisoblagich qoʻshish** ni bosing.
2. Sayt manzilini yozing va **Vebvizor** ni yoqing (mijoz saytda nima qilganini video kabi koʻrsatadi).
3. Hisoblagich yaratilgach, uning **raqami** chiqadi (masalan, `98765432`).
4. Raqamni admin paneldagi **Yandex Metrika hisoblagich raqami** maydoniga joylang.
5. **Maqsad qoʻshing**, shunda saytdan nechta ariza kelgani koʻrinadi:
   **Sozlamalar → Maqsadlar → Maqsad qoʻshish → JavaScript hodisasi**, identifikator: `lead`.

## 4. Google Analytics (ixtiyoriy)

1. https://analytics.google.com da yangi hisob va mulk yarating.
2. **Veb-oqim** qoʻshing. Sizga `G-XXXXXXXXXX` koʻrinishidagi ID beriladi.
3. Uni admin paneldagi **Google Analytics ID** maydoniga joylang.

Arizalar `generate_lead` hodisasi sifatida avtomatik yoziladi.

> Statistika faqat ochiq sayt sahifalarida ishlaydi. Admin panel va oʻquvchi kabinetida ishlamaydi.

---

## 5. Xaritalarga qoʻshish: "yaqin atrofdagi oʻquv markaz" qidiruvi uchun

Odamlar koʻpincha "IELTS kurslari Chilonzor" kabi qidiradi. Bunday qidiruvda birinchi boʻlib **xaritadagi korxonalar** chiqadi.
Bu bepul va eng koʻp yangi mijoz olib keladigan ish.

### Google Business Profile (Google Maps)

1. https://business.google.com ga kiring va **Korxonani qoʻshish** ni bosing.
2. Markaz nomini, toifasini (**Oʻquv markazi** / *Education center*, **Til maktabi** / *Language school*) va manzilini kiriting.
3. Xaritada aniq nuqtani belgilang, telefon va sayt manzilini yozing.
4. Google tasdiqlash usulini taklif qiladi (SMS, qoʻngʻiroq, video yoki pochta orqali kod).
5. Tasdiqlagach, quyidagilarni toʻldiring:
   - ish vaqti;
   - **kamida 10 ta rasm**: bino tashqarisi, kirish joyi, sinflar, dars jarayoni;
   - kurslar roʻyxati va qisqa tavsif.
6. Oʻquvchilardan **fikr (otziv) qoldirishni** soʻrang. Fikrlar soni va reyting qidiruvdagi oʻringa eng koʻp taʼsir qiladi.

### Yandex Biznes (Yandex Kartalar)

1. https://yandex.ru/sprav ga kiring va **Tashkilot qoʻshish** ni bosing.
2. Nom, manzil, toifa (**Oʻquv markazi**, **Chet tillari kurslari**), telefon, sayt va ish vaqtini kiriting.
3. Telefon orqali tasdiqlang, rasmlar va xizmatlar narxini qoʻshing.

### 2GIS

1. https://account.2gis.com ga kiring yoki 2GIS ilovasida **Tashkilot qoʻshish** ni tanlang.
2. Maʼlumotlarni xuddi yuqoridagidek toʻldiring.

### Xaritani saytga qoʻyish

Google Maps'da markazingizni toping, **Ulashish → Xaritani joylashtirish** ni bosing va koddagi `src="..."` ichidagi havolani nusxalang.
Uni admin paneldagi **Google/Yandex xarita havolasi** maydoniga joylang. Xarita **Aloqa** sahifasida chiqadi.

---

## 6. Doimiy ishlar (eng katta taʼsir)

- **Har oy 1–2 ta yangilik yoki maqola** joylang: "IELTS 7.0 olgan oʻquvchimiz", "Yangi guruh ochildi". Yangi kontent saytni qidiruvda yuqoriga koʻtaradi.
- **Har bir kursning tavsifini batafsil yozing** (kamida 3–4 gap), oʻzbekcha va ruscha. Qidiruv tizimlari matnli sahifalarni yaxshi koʻradi.
- **Natijalar** boʻlimiga haqiqiy oʻquvchilar natijalarini qoʻshing.
- **Sayt havolasini** Instagram, Telegram kanali va Google/Yandex xaritadagi profilga qoʻying.
- Rus tilidagi maydonlarni ham toʻldiring: **⚙️ Sozlamalar** va har bir kurs, ustoz va savoldagi 🇷🇺 maydonlar.
