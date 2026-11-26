"""Production uchun ishga tushirish nuqtasi.

Flask'ning o'z serveri (app.run) faqat development uchun — u bir vaqtda
ko'p so'rovni ko'tara olmaydi va o'zi ham shu haqda ogohlantiradi.
Shuning uchun serverda waitress (production WSGI server) ishlatiladi.

Lokal development uchun oddiygina `python app.py` ishlatilaveradi.
"""
import os

from waitress import serve

from app import app, log

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    log.info("Ijtimoiy Javob Markazi ishga tushdi (waitress) — port %s", port)
    serve(app, host="0.0.0.0", port=port, threads=8)
