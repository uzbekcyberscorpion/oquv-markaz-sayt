import os

import requests
from dotenv import load_dotenv
from flask import Flask, abort, jsonify, request, send_from_directory

load_dotenv()
BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

app = Flask(__name__)

# Faqat shu fayllar ochiladi (app.py va .env hech qachon ko'rinmaydi)
PAGES = {"": "index.html", "kurslar": "kurslar.html", "ustozlar": "ustozlar.html", "aloqa": "aloqa.html"}
ASSETS = {"style.css", "app.js"}


@app.get("/")
@app.get("/<name>")
def page(name=""):
    if name in PAGES:
        return send_from_directory(".", PAGES[name])
    if name in ASSETS:
        return send_from_directory(".", name)
    abort(404)


@app.post("/api/lead")
def lead():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()[:100]
    phone = str(data.get("phone", "")).strip()[:30]
    course = str(data.get("course", "")).strip()[:100]

    if len(name) < 2 or sum(c.isdigit() for c in phone) < 9:
        return jsonify(ok=False), 400

    text = f"🆕 Yangi ariza\n👤 {name}\n📞 {phone}\n📚 {course}"
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json={"chat_id": CHAT_ID, "text": text},
            timeout=10,
        )
    except requests.RequestException:
        return jsonify(ok=False), 502
    return jsonify(ok=r.ok), (200 if r.ok else 502)


if __name__ == "__main__":
    app.run(debug=True)
