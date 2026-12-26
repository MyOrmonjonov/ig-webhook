"""Yangi dizayn (templates/dizayn/, static/dizayn/) testlari. Tarmoqqa chiqmaydi,
Instagram'ga ham, AI provayderiga ham so'rov yubormaydi:
`python -m unittest tests.test_dizayn -v`

Eng muhimi — test_sinov_oynasi_haqiqiy_javobni_korsatadi: paneldagi "Savolni
sinab ko'ring" oynasi try_ai_auto_reply() bilan bir xil javob berishini
tekshiradi. O'sha funksiyada tartib o'zgarib, api_kb_test() da o'zgarmay
qolsa, shu test qizil chiqadi.
"""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ILDIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ILDIZ))

# app.py import bo'lganda bazani ochadi va .env'ni o'qiydi. Haqiqiy baza va
# haqiqiy kalitlar testga aralashmasligi uchun hammasini OLDINDAN beramiz
# (load_dotenv mavjud o'zgaruvchining ustiga yozmaydi).
_vaqtincha = tempfile.TemporaryDirectory()
os.environ.update(
    APP_SECRET="test", ACCESS_TOKEN="test", VERIFY_TOKEN="test", SECRET_KEY="test",
    IG_BUSINESS_ID="", LLM_API_KEY="", DIZAYN="yangi",
)
import db  # noqa: E402

db.DB_PATH = Path(_vaqtincha.name) / "test.db"
import app as asosiy  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

PAROL = "sinov-parol"


class DizaynTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init_db()
        cls.akk = db.seed_ig_account("Test Klinika", "test-ig-id", "test-token")
        db.set_ig_account_ai_enabled(cls.akk, True)
        db.set_ai_delay_seconds(0)
        parol = generate_password_hash(PAROL, method="pbkdf2:sha256:1000")
        db.create_user("rahbar", parol, "admin")
        db.create_user("gavhar", parol, "operator")
        db.add_kb_fact("Ish vaqti", "ish vaqti, qachon ochiq", "Har kuni 08:00–20:00 ishlaymiz.", cls.akk)
        db.add_kb_service("EKG", "70 000 so'm", "Natija shu zahoti tayyor.", cls.akk, "ekg, yurak")
        db.add_kb_service("Uyga hamshira chaqirish", "", "", cls.akk, "uyga hamshira")
        db.add_kb_doctor("Karimov Dilshod — Nevrolog", "Du–Ju 09:00–14:00", cls.akk, "nevrolog, asab")

    def kir(self, nom):
        c = asosiy.app.test_client()
        r = c.post("/login", data={"username": nom, "password": PAROL})
        self.assertEqual(r.status_code, 302)
        return c

    def menyu(self, c, yol="/"):
        r = c.get(yol)
        self.assertEqual(r.status_code, 200, yol)
        return re.search(r'data-bolim="(\w+)" data-rol="(\w+)" data-ism="(\w+)" data-bor="([\w ]+)"', r.text).groups()

    # --- kirish -------------------------------------------------------------
    def test_kirish_sahifasida_haqiqiy_forma(self):
        t = asosiy.app.test_client().get("/login").text
        for bolak in ('method="post" action="/login"', 'name="username"', 'type="password"', "/static/dizayn/js/sayt.js"):
            self.assertIn(bolak, t)
        self.assertNotIn("data-rol", t)

    def test_notogri_parolda_xato_matni_chiqadi(self):
        r = asosiy.app.test_client().post("/login", data={"username": "rahbar", "password": "notogri"})
        self.assertRegex(r.text, r'id="kir-xato" role="alert">Login yoki parol')
        self.assertNotIn("data-rol", r.text)

    # --- ruxsatlar ----------------------------------------------------------
    def test_admin_faqat_serverda_bor_bolimlarni_koradi(self):
        manzillar = {r.rule for r in asosiy.app.url_map.iter_rules()}
        kutilgan = [b for m, b in asosiy.DIZAYN_BOLIMLARI.items() if m in manzillar]
        c = self.kir("rahbar")
        for yol, bolim in asosiy.DIZAYN_BOLIMLARI.items():
            if yol in manzillar:
                b, rol, ism, bor = self.menyu(c, yol)
                self.assertEqual((b, rol, ism, bor.split()), (bolim, "admin", "rahbar", kutilgan))

    def test_operatorga_mijoz_bolimlari_ochiq_sozlamalar_yopiq(self):
        """Oddiy operator uchta mijoz bo'limini ko'radi — Inbox, Lidlar,
        Javobsiz savollar; sozlamalar (bilim bazasi, AI, statistika) yopiq.
        Lid va javobsiz savol — mijoz bilan ishlashning o'zi, sozlama emas."""
        c = self.kir("gavhar")
        self.assertEqual(self.menyu(c), ("inbox", "operator", "gavhar", "inbox lidlar javobsiz"))
        self.assertEqual(c.get("/leads").status_code, 200)
        self.assertEqual(c.get("/unanswered").status_code, 200)
        self.assertEqual(c.get("/kb").status_code, 302)
        self.assertEqual(c.post("/settings/kb-test", json={"account": self.akk, "text": "ekg"}).status_code, 403)

    def test_operator_javobsiz_savolga_javob_qosha_oladi(self):
        """Operator javobsiz savolni ko'radi va javobini bazaga qo'sha oladi
        (Inbox'dagi qo'lda javob allaqachon avtomatik fakt yaratadi), lekin
        mavjud faktni TAHRIRLAY yoki O'CHIRA olmaydi."""
        db.log_unanswered_question(self.akk, None, None, "Lazer epilyatsiya bormi")
        c = self.kir("gavhar")
        royxat = c.get(f"/settings/unanswered?account={self.akk}").get_json()
        self.assertIn("Lazer epilyatsiya bormi", [x["sample_text"] for x in royxat])

        r = c.post("/settings/kb-facts", json={"account": self.akk, "label": "Lazer epilyatsiya",
                                               "keywords": "", "answer": "Ha, bormi degan savolga javob."})
        self.assertEqual(201, r.status_code)
        fakt_id = r.get_json()["id"]
        self.assertEqual(403, c.post(f"/settings/kb-facts/{fakt_id}", json={"label": "x", "answer": "y"}).status_code)
        self.assertEqual(403, c.post(f"/settings/kb-facts/{fakt_id}/delete").status_code)

    # --- Lidlar ---------------------------------------------------------------
    def test_lid_api_royxat_izoh_va_kim_olgani(self):
        """Operator lidlar ro'yxatini oladi, izoh yozadi va holatini belgilaydi;
        javobda lidni KIM olgani (operator_name) ko'rinadi."""
        suhbat = db.create_conversation("dm", "lid-mijoz-1", self.akk)
        db.add_message(suhbat, "customer", "Durdona 901162727")
        lid_id = db.capture_lead_from_message(self.akk, suhbat, "lid-mijoz-1", "Durdona 901162727")
        c = self.kir("gavhar")

        royxat = c.get(f"/settings/leads?account={self.akk}").get_json()
        lid = next(x for x in royxat if x["id"] == lid_id)
        self.assertEqual(("Durdona", "+998901162727", "yangi"), (lid["name"], lid["phone"], lid["status"]))
        self.assertEqual(suhbat, lid["conversation_id"])

        r = c.post("/settings/leads/update", json={"id": lid_id, "status": "yozildi", "note": "28-dekabrga yozildi"})
        self.assertEqual(200, r.status_code)
        saqlangan = db.get_lead(lid_id)
        self.assertEqual(("yozildi", "28-dekabrga yozildi", "gavhar"),
                         (saqlangan["status"], saqlangan["note"], saqlangan["operator_name"]))

        # Yopilgan lid oddiy ro'yxatda yo'q, "hammasi" da bor.
        self.assertNotIn(lid_id, [x["id"] for x in c.get(f"/settings/leads?account={self.akk}").get_json()])
        self.assertIn(lid_id, [x["id"] for x in c.get(f"/settings/leads?account={self.akk}&include_closed=1").get_json()])

    def test_lid_notogri_holat_rad_etiladi(self):
        suhbat = db.create_conversation("dm", "lid-mijoz-2", self.akk)
        lid_id = db.capture_lead_from_message(self.akk, suhbat, "lid-mijoz-2", "935554433")
        c = self.kir("gavhar")
        r = c.post("/settings/leads/update", json={"id": lid_id, "status": "allaqanday"})
        self.assertEqual(400, r.status_code)
        self.assertEqual("yangi", db.get_lead(lid_id)["status"])

    # --- "Savolni sinab ko'ring" ----------------------------------------------
    def haqiqiy_javob(self, matn):
        """Shu xabar mijozdan kelganda try_ai_auto_reply() nima yuborishi."""
        suhbat = db.create_conversation("dm", f"mijoz-{matn[:30]}", self.akk)
        db.add_message(suhbat, "customer", "oldingi xabar")  # salomlashuv qo'shimchasi faqat birinchi xabarga qo'yiladi
        xabar = db.add_message(suhbat, "customer", matn)
        ketgan = []
        with mock.patch.object(asosiy, "send_dm_reply", lambda kimga, t, akk: ketgan.append(t)), \
                mock.patch.object(asosiy, "run_ai_scoring", lambda *a: None):
            asosiy.try_ai_auto_reply(suhbat, matn, xabar)
        return (ketgan or [""])[0], bool(db.get_conversation(suhbat)["ai_escalated"])

    def test_sinov_oynasi_haqiqiy_javobni_korsatadi(self):
        c = self.kir("rahbar")
        savollar = [
            "Qachon ochiqsizlar, ish vaqti qanday?", "EKG qancha turadi", "уйга ҳамшира чақирса бўладими",
            "nevrolog bormi", "Assalomu alaykum", "👏👏👏", "998901234567", "Kosmosga uchasizlarmi",
        ]

        def llm_javobi(tizim, matn, max_tokens=0, **qolgani):
            # **qolgani: akkauntning o'z kaliti/modeli uzatilishi mumkin
            # (llm.chat_json imzosida api_key_override, model_override va h.k.).
            return {"javob": "", "asos": "bazada yo'q", "operatorga": True}

        for llm_bor in (False, True):
            with mock.patch.object(asosiy.llm, "enabled", lambda *a: llm_bor), \
                    mock.patch.object(asosiy.llm, "chat_json", llm_javobi):
                for matn in savollar:
                    with self.subTest(matn=matn, llm=llm_bor):
                        r = c.post("/settings/kb-test", json={"account": self.akk, "text": matn}).get_json()
                        self.assertEqual((r["answer"], r["to_operator"]), self.haqiqiy_javob(matn))
                        self.assertTrue(r["source"])

    def test_sinov_oynasi_bazaga_yozmaydi(self):
        def soni():
            conn = db.get_conn()
            n = conn.execute("SELECT (SELECT COUNT(*) FROM messages) + (SELECT COUNT(*) FROM conversations)").fetchone()[0]
            conn.close()
            return n
        oldin = soni()
        self.kir("rahbar").post("/settings/kb-test", json={"account": self.akk, "text": "ekg narxi"})
        self.assertEqual(soni(), oldin)


if __name__ == "__main__":
    unittest.main()
