"""Akkauntlar orasidagi chegara va o'chirish amallari testlari. Tarmoqqa chiqmaydi:
`python -m unittest tests.test_ruxsat_va_ochirish -v`

Har biri — ko'p-mijozlilik qo'shilganda chiqqan xato (batafsili db.py va app.py
dagi izohlarda).
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# app.py import bo'lganda .env'ni o'qiydi — haqiqiy kalitlar testga aralashmasin.
_vaqtincha = tempfile.TemporaryDirectory()
os.environ.update(
    APP_SECRET="test", ACCESS_TOKEN="test", VERIFY_TOKEN="test", SECRET_KEY="test",
    IG_BUSINESS_ID="", LLM_API_KEY="",
)
import db  # noqa: E402

db.DB_PATH = Path(_vaqtincha.name) / "test.db"
import app as asosiy  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

PAROL = "sinov-parol"


class RuxsatVaOchirishTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.DB_PATH = Path(_vaqtincha.name) / "test.db"
        db.init_db()
        cls.akk = db.seed_ig_account("Test Klinika", "ig-1", "token")
        cls.yashirin = db.seed_ig_account("Yashirin Klinika", "ig-2", "token")
        db.set_account_hidden_from_operators(cls.yashirin, True)
        cls.parol = generate_password_hash(PAROL, method="pbkdf2:sha256:1000")
        db.create_user("platforma", cls.parol, "admin")
        db.bind_user_to_account(db.create_user("ega", cls.parol, "owner"), cls.akk)

    def setUp(self):
        db.DB_PATH = Path(_vaqtincha.name) / "test.db"

    def kir(self, nom):
        c = asosiy.app.test_client()
        self.assertEqual(c.post("/login", data={"username": nom, "password": PAROL}).status_code, 302)
        return c

    def test_sla_hamma_klinikaga_umumiy_shuning_uchun_faqat_platforma_ozgartiradi(self):
        oldin = db.get_sla_minutes()
        self.assertEqual(self.kir("ega").post("/settings/sla", json={"minutes": 77}).status_code, 403)
        self.assertEqual(db.get_sla_minutes(), oldin)
        self.assertEqual(self.kir("platforma").post("/settings/sla", json={"minutes": 20}).status_code, 200)
        self.assertEqual(db.get_sla_minutes(), 20)

    def test_yashirin_akkaunt_admin_statistikasida_ham_korinmaydi(self):
        for akk, matn in ((self.akk, "ochiq shikoyat"), (self.yashirin, "yashirin shikoyat")):
            s = db.create_conversation("dm", f"norozi-{akk}", akk)
            m = db.add_message(s, "customer", matn)
            db.save_customer_flag(m, True, "negative", 5, "xizmat", "sabab")
            db.save_ai_score(db.add_message(s, "operator", matn), 1, 1, 20, True, "sabab")
            db.set_ai_escalated(s, True)
        c = self.kir("platforma")
        for yol in ("/stats/complaints", "/stats/flagged"):
            for q in ("", f"?account={self.yashirin}"):
                with self.subTest(yol + q):
                    self.assertFalse("yashirin shikoyat" in str(c.get(yol + q).get_json()))
        self.assertTrue("ochiq shikoyat" in str(c.get("/stats/complaints").get_json()))
        self.assertEqual(c.get("/conversations/escalated-count").get_json()["count"], db.get_escalated_count(self.akk))

    def test_bogliq_operatorni_ochirib_boladi(self):
        for kim in ("ega", "platforma"):
            with self.subTest(kim):
                user_id = db.create_user(f"vaqtincha-{kim}", self.parol, "operator")
                db.bind_user_to_account(user_id, self.akk)
                self.assertEqual(self.kir(kim).post(f"/users/{user_id}/delete").status_code, 200)
                self.assertIsNone(db.get_user_by_id(user_id))

    def test_ai_organgan_faktni_ochirib_boladi_va_savol_royxatga_qaytadi(self):
        savol = "Tizza protezi qilasizlarmi"
        s = db.create_conversation("dm", "proteza", self.akk)
        m = db.add_message(s, "customer", savol)
        db.log_unanswered_question(self.akk, s, m, savol)
        fakt = db.auto_learn_fact_from_reply(self.akk, s, "Aziz aka, sizni ertaga soat o'nga yozdim.")
        self.assertIsNotNone(fakt)
        ochiq = lambda: [x["sample_text"] for x in db.list_unanswered_questions(self.akk)]  # noqa: E731
        self.assertNotIn(savol, ochiq())
        self.assertEqual(self.kir("ega").post(f"/settings/kb-facts/{fakt}/delete").status_code, 200)
        self.assertIsNone(db.get_kb_fact(fakt))
        self.assertIn(savol, ochiq())
        # shu suhbatdagi keyingi gap o'sha savolga javob sifatida qayta o'rganilmasin
        self.assertIsNone(db.auto_learn_fact_from_reply(self.akk, s, "Rahmat, sog' bo'ling, yaxshi boring."))


if __name__ == "__main__":
    unittest.main()
