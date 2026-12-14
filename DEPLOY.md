# Saytni oʻz serveringizga oʻrnatish

Har qanday Linux VPS'da ishlaydi: Ahost, UzCloud, Hetzner, DigitalOcean va boshqalar.
Tizim toʻrt qismdan iborat va hammasi Docker'da ishlaydi:

| Qism | Vazifasi |
|---|---|
| `app` | Sayt (Flask + gunicorn) |
| `db` | PostgreSQL baza |
| `caddy` | Veb-server: domen va **bepul HTTPS sertifikat** (avtomatik yangilanadi) |
| `backup` | Har kuni bazaning zaxira nusxasi `backups/` papkasiga, 14 kun saqlanadi |

## 1. Server tanlash

- **Minimal:** 1 CPU, 1–2 GB RAM, 20 GB disk, **Ubuntu 22.04 yoki 24.04**
- Server sotib olgach, sizga **IP manzil** va **root paroli** (yoki SSH kalit) beriladi.

## 2. Domenni serverga yoʻnaltirish (domen boʻlsa)

Domen sotib olgan joyingizda (masalan, cctld.uz roʻyxatchisi) DNS boʻlimida ikkita yozuv qoʻshing:

| Turi | Nomi | Qiymati |
|---|---|---|
| A | `@` | server IP manzili |
| A | `www` | server IP manzili |

DNS yangilanishi 10 daqiqadan bir necha soatgacha davom etadi. Domen hali boʻlmasa, sayt IP manzil orqali ochiladi, domenni keyin ham qoʻshsa boʻladi (5-boʻlim).

## 3. Oʻrnatish

Kompyuteringizdan serverga ulaning (Windows'da PowerShell, Mac'da Terminal):

```bash
ssh root@SERVER_IP
```

Serverda:

```bash
apt update && apt install -y git
git clone https://github.com/uzbekcyberscorpion/oquv-markaz-sayt.git
cd oquv-markaz-sayt
sudo bash deploy/install.sh
```

Skript ikki narsani soʻraydi: **domen** (yoʻq boʻlsa Enter) va **admin paroli**. Qolganini oʻzi qiladi:
Docker'ni oʻrnatadi, firewall'ni sozlaydi, maxfiy kalitlarni yaratadi va saytni ishga tushiradi.

> Repozitoriya **private** boʻlsa, `git clone` GitHub login soʻraydi. Parol oʻrniga
> GitHub → Settings → Developer settings → **Personal access tokens** dan olingan tokenni kiriting.

Tayyor! Saytni `https://domeningiz.uz` (yoki `http://SERVER_IP`) da oching. Admin panel: `/admin/login`, login `admin`.

## 4. Render'dagi maʼlumotlarni koʻchirish (Neon bazasidan)

Render'dagi sayt Neon bazasidan foydalangan boʻlsa, undagi arizalar, oʻquvchilar va toʻlovlarni yangi serverga oʻtkazing.
Neon'dagi ulanish manzili Render → Environment → `DATABASE_URL` da turadi.

```bash
cd ~/oquv-markaz-sayt
docker compose stop app
docker compose exec -T db psql -U markaz -d markaz -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
docker run --rm postgres:17-alpine pg_dump --no-owner --no-acl "NEON_DATABASE_URL" \
  | docker compose exec -T db psql -U markaz -d markaz -q
docker compose start app
```

`NEON_DATABASE_URL` oʻrniga Neon manzilini qoʻying (qoʻshtirnoq ichida qoldiring).
Hammasi koʻchganini tekshirgandan keyin Render'dagi saytni oʻchirsangiz boʻladi.

## 5. Kundalik ishlar

| Vazifa | Buyruq (`oquv-markaz-sayt` papkasida) |
|---|---|
| GitHub'dagi yangi versiyani oʻrnatish | `sudo bash deploy/update.sh` |
| Holatni koʻrish | `docker compose ps` |
| Sayt loglari (xatolar) | `docker compose logs app --tail 100` |
| Bot va eslatmalar loglari | `docker compose logs worker --tail 100` |
| Qayta ishga tushirish | `docker compose restart app` |
| Zaxira nusxalar roʻyxati | `ls -lh backups/` |
| Zaxiradan tiklash | `sudo bash deploy/restore.sh backups/FAYL.sql.gz` |
| Sozlamalarni oʻzgartirish | `nano .env`, keyin `docker compose up -d` |

**Domenni keyinroq qoʻshish:** `nano .env` da quyidagilarni yozing, soʻng `docker compose up -d`:

```
DOMAIN=markaz.uz, www.markaz.uz
SITE_URL=https://markaz.uz
COOKIE_SECURE=1
```

## 5a. Telegram bot va AI administrator

Bot alohida `worker` jarayonida ishlaydi (`docker compose up -d` uni ham ishga tushiradi). U:
- mijozlarga kurslar, narxlar, manzilni koʻrsatadi va kursga yozib oladi (ariza CRMga tushadi);
- erkin savollarga AI administrator sifatida oʻzbek va rus tilida javob beradi;
- ota-onaga raqami orqali kabinet ochadi: qarz, davomat, baholar;
- qarzdorlarga oyiga bir marta eslatma, darsga kelmaganda ota-onaga xabar yuboradi;
- har kuni ertalab sizga hisobot yuboradi.

**1. Bot yaratish.** Telegram'da @BotFather ga `/newbot` yozing, nom bering va berilgan tokenni oling.

**2. Admin chatining ID raqami.** Xabarlar boradigan guruh yarating va botni unga qoʻshing.
Guruhga biror xabar yozing, soʻng brauzerda oching: `https://api.telegram.org/bot<TOKEN>/getUpdates`.
`"chat":{"id":-100...}` dagi raqam — `CHAT_ID`. (Bu sahifani bot hali ishga tushmasdan oching:
worker ishlayotgan boʻlsa, xabarlarni oʻzi oladi.)

**Ikki bot (ixtiyoriy).** Mijozlar boti va hisobot botini ajratish mumkin. @BotFather da ikkinchi bot
yarating va uning tokenini `ADMIN_BOT_TOKEN` ga yozing. Shunda yangi arizalar, toʻlovlar va ertalabki
hisobot shu botdan keladi, mijozlarga esa `BOT_TOKEN` boti javob beradi. Hisobot botiga Telegram'da
avval `/start` yozing (yoki uni `CHAT_ID` guruhiga qoʻshing): aks holda bot sizga yoza olmaydi.

**3. AI kaliti (ixtiyoriy).** platform.claude.com da hisob oching, **API Keys** boʻlimida kalit yarating
va balansni toʻldiring. Kalitsiz ham bot ishlaydi: erkin savollar administratorga yuboriladi.

**4. `.env` ga yozing** va qayta ishga tushiring:

```
BOT_TOKEN=123456:ABC...
CHAT_ID=-100123456789
ANTHROPIC_API_KEY=sk-ant-...
```

```bash
docker compose up -d
docker compose logs worker --tail 20   # «Bot ishga tushdi: @...» chiqishi kerak
```

**5. Sozlash.** Admin panel → **🤖 Telegram bot va AI**: salomlashuv matni, AI uchun qoʻshimcha maʼlumot
(chegirmalar, sinov darsi, toʻlov usullari), hisobot vaqti, qarz eslatmasi kuni. Shu sahifada AI javobini sinab koʻrish mumkin.

**Bepul Render'da (worker'siz).** Render'ning bepul tarifida alohida fon jarayoni yoʻq, shuning uchun:
1. Render → saytingiz → **Environment** boʻlimiga `BOT_TOKEN`, `CHAT_ID`, `ANTHROPIC_API_KEY` qoʻshing.
   `SECRET_KEY` ham yozilgan boʻlishi shart (uzun tasodifiy satr), aks holda bot ulanishi uziladi.
   Saqlang: sayt qayta ishga tushadi.
2. Admin panel → **🤖 Telegram bot va AI** → **«🔗 Botni shu saytga ulash»** tugmasini bosing.
3. Shu sahifadagi **cron manzilini** nusxalang. cron-job.org da bepul hisob ochib, shu manzilni
   **har 10 daqiqada** chaqiradigan vazifa yarating. Ertalabki hisobot va eslatmalar shu orqali ishlaydi,
   sayt esa «uxlab» qolmaydi.
4. Telegram'da botga `/start` yozib tekshiring.

**AI xarajati.** Har bir javob uchun Claude API ga toʻlanadi (soʻz miqdoriga qarab). Odatiy savol-javob
bir necha sentga tushadi. Aniq sarfni platform.claude.com dagi **Usage** sahifasida kuzating
va u yerda oylik limit qoʻying. Arzonroq model uchun `.env` ga `AI_MODEL=claude-sonnet-5-5`
yoki `AI_MODEL=claude-haiku-5-5` yozish mumkin (sifatini sinab koʻring).

## 6. Muhim

- **Zaxira nusxalarni boshqa joyda ham saqlang.** `backups/` papkasi shu serverda turadi.
  Server butunlay ishdan chiqsa, ular ham yoʻqoladi. Haftada bir marta kompyuteringizga yuklab oling:
  `scp root@SERVER_IP:~/oquv-markaz-sayt/backups/*.sql.gz .`
- `.env` faylida parollar bor: uni hech kimga yubormang va GitHub'ga yuklamang (u `.gitignore` da).
- Sayt holatini kuzatish uchun bepul monitoring (masalan, UptimeRobot) ga `https://domeningiz.uz/health` manzilini qoʻshing.
  Sayt ishlamay qolsa, sizga xabar keladi.
