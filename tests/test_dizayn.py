"""Yangi dizayn (templates/dizayn/, static/dizayn/) testlari. Tarmoqqa chiqmaydi:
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
HAMMASI = "inbox bilim ai javobsiz sharhlar operatorlar statistika"


class DizaynTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Boshqa test fayli DB_PATH'ni o'ziga o'zgartirib ketgan bo'lishi mumkin.
        db.DB_PATH = Path(_vaqtincha.name) / "test.db"
        db.init_db()
        db.set_ai_delay_seconds(0)
        cls.akk = db.seed_ig_account("Test Klinika", "ig-1", "token")
        cls.boshqa = db.seed_ig_account("Boshqa Klinika", "ig-2", "token")
        db.set_ig_account_ai_enabled(cls.akk, True)
        parol = generate_password_hash(PAROL, method="pbkdf2:sha256:1000")
        for nom, rol, akk in (("platforma", "admin", None), ("ega", "owner", cls.akk),
                              ("bogliq", "operator", cls.akk), ("erkin", "operator", None)):
            user_id = db.create_user(nom, parol, rol)
            if akk:
                db.bind_user_to_account(user_id, akk)
        db.add_kb_fact("Ish vaqti", "ish vaqti, qachon ochiq", "Har kuni 08:00–20:00 ishlaymiz.", cls.akk)
        db.add_kb_service("EKG", "70 000 so'm", "Natija shu zahoti tayyor.", cls.akk, "ekg, yurak")
        db.add_kb_service("Uyga hamshira chaqirish", "", "", cls.akk, "uyga hamshira")
        db.add_kb_doctor("Karimov Dilshod — Nevrolog", "Du–Ju 09:00–14:00", cls.akk, "nevrolog, asab")

    def setUp(self):
        db.DB_PATH = Path(_vaqtincha.name) / "test.db"

    def kir(self, nom):
        c = asosiy.app.test_client()
        self.assertEqual(c.post("/login", data={"username": nom, "password": PAROL}).status_code, 302)
        return c

    def sahifa(self, c, yol="/"):
        r = c.get(yol)
        self.assertEqual(r.status_code, 200, yol)
        d = dict(re.findall(r'data-(bolim|rol|ism|bor|huquq)="([^"]*)"', re.search(r"<body[^>]*>", r.text)[0]))
        return d["bolim"], d["rol"], d["bor"], d["huquq"]

    def sozla(self, **ustunlar):
        conn = db.get_conn()
        for nom, qiymat in ustunlar.items():
            conn.execute(f"UPDATE ig_accounts SET {nom}=? WHERE id=?", (qiymat, self.akk))
        conn.commit()
        conn.close()

    # --- kirish -------------------------------------------------------------
    def test_kirish_sahifasida_haqiqiy_forma(self):
        t = asosiy.app.test_client().get("/login").text
        for bolak in ('method="post" action="/login"', 'name="username"', 'type="password"', "/js/sayt.js"):
            self.assertTrue(bolak in t, bolak)
        self.assertFalse("data-rol" in t)

    def test_notogri_parolda_xato_matni_chiqadi(self):
        t = asosiy.app.test_client().post("/login", data={"username": "ega", "password": "notogri"}).text
        self.assertTrue(re.search(r'id="kir-xato" role="alert">Login yoki parol', t))
        self.assertFalse("data-rol" in t)

    def test_fayl_manzilida_deploy_belgisi_bor(self):
        c = asosiy.app.test_client()
        manzil = re.search(r'src="(/dizayn/[^/]+/js/sayt\.js)"', c.get("/login").text)[1]
        self.assertIn(asosiy.ASSET_V, manzil)
        r = c.get(manzil)
        self.assertEqual((r.status_code, r.mimetype), (200, "text/javascript"))
        self.assertIn("max-age=31536000", r.headers["Cache-Control"])
        self.assertEqual(c.get("/dizayn/1/../../app.py").status_code, 404)
        self.assertEqual(c.get("/dizayn/1/..%2f..%2fapp.py").status_code, 404)

    # --- ruxsatlar ----------------------------------------------------------
    def test_har_kimga_oz_menyusi(self):
        for nom, rol, bolimlar, huquqlar in (
            ("platforma", "admin", HAMMASI, "rahbar baza platforma"),
            ("ega", "owner", HAMMASI.replace(" operatorlar", ""), "rahbar baza"),
            ("bogliq", "operator", "inbox", "baza"),  # akkauntga mahkamlangan, lekin egasi emas
            ("erkin", "operator", "inbox", ""),
        ):
            with self.subTest(nom):
                self.assertEqual(self.sahifa(self.kir(nom)), ("inbox", rol, bolimlar, huquqlar))

    def test_oddiy_operatorga_boshqaruv_sahifalari_yopiq(self):
        for nom in ("bogliq", "erkin"):
            c = self.kir(nom)
            for yol in ("/kb", "/ai", "/unanswered", "/reviews", "/stats"):
                with self.subTest(nom=nom, yol=yol):
                    r = c.get(yol)
                    self.assertEqual((r.status_code, r.headers.get("Location")), (302, "/"))
            self.assertEqual(c.get("/users").status_code, 403)

    def test_menyudagi_har_bir_sahifa_va_uning_apisi_ochiladi(self):
        yollar = {
            "inbox": ("/", "/conversations"), "bilim": ("/kb", "/settings/kb-facts?account={0}"),
            "ai": ("/ai", "/settings/ai?account={0}"), "javobsiz": ("/unanswered", "/settings/unanswered?account={0}"),
            "sharhlar": ("/reviews", "/settings/google-reviews?account={0}"),
            "operatorlar": ("/users", "/users/data"), "statistika": ("/stats", "/stats/data"),
        }
        for nom in ("platforma", "ega", "bogliq", "erkin"):
            c = self.kir(nom)
            menyu = self.sahifa(c)[2].split()
            for bolim, (yol, api) in yollar.items():
                if bolim in menyu:
                    with self.subTest(nom=nom, bolim=bolim):
                        self.assertEqual(self.sahifa(c, yol)[0], bolim)
                        self.assertEqual(c.get(api.format(self.akk)).status_code, 200)

    def test_inboxdagi_tayyor_javoblar_baza_huquqi_bilan_bir_xil(self):
        # data-huquq'da "baza" bo'lsa, Inbox bilim bazasini so'raydi — server ham ochiq bo'lishi kerak
        for nom in ("platforma", "ega", "bogliq", "erkin"):
            c = self.kir(nom)
            with self.subTest(nom):
                ochiq = "baza" in self.sahifa(c)[3].split()
                for tur in ("facts", "services", "doctors"):
                    r = c.get(f"/settings/kb-{tur}?account={self.akk}")
                    self.assertEqual(r.status_code, 200 if ochiq else 403)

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
        c = self.kir("ega")
        savollar = [
            "Qachon ochiqsizlar, ish vaqti qanday?", "EKG qancha turadi", "уйга ҳамшира чақирса бўладими",
            "EKG va uyga hamshira narxi", "nevrolog bormi", "Assalomu alaykum", "👏👏👏", "998901234567",
            "Kosmosga uchasizlarmi", "Скажите, вы летаете в космос", "Qabulga yozilmoqchiman",
            "Menda allergiya bor, xavfli emasmi", "Shunchaki gapirdim", "qo'ng'iroq qilib yuboring",
        ]

        def llm_javobi(tizim, matn, *a, **k):
            if "Shunchaki gapirdim" in matn:
                return {"savol_emas": True, "asos": "suhbatga oid gap", "fakt": "SAVOL_EMAS"}
            return {"javob": "", "asos": "bazada yo'q", "operatorga": True, "savol_emas": False, "fakt": "YOQ"}

        try:
            for dvigatel in (0, 1):
                for jim in (0, 1):
                    for llm_bor in (False, True):
                        self.sozla(use_selector_engine=dvigatel, silent_on_unknown=jim,
                                   callback_reply="Raqamingizni qoldiring." if jim else None)
                        with mock.patch.object(asosiy.llm, "enabled", lambda *a, _bor=llm_bor: _bor), \
                                mock.patch.object(asosiy.llm, "chat_json", llm_javobi):
                            for matn in savollar:
                                with self.subTest(matn=matn, dvigatel=dvigatel, jim=jim, llm=llm_bor):
                                    r = c.post("/settings/kb-test", json={"account": self.akk, "text": matn}).get_json()
                                    self.assertEqual((r["answer"], r["to_operator"]), self.haqiqiy_javob(matn))
                                    self.assertTrue(r["source"])
        finally:
            self.sozla(use_selector_engine=0, silent_on_unknown=0, callback_reply=None)

    def test_sinov_oynasi_bazaga_yozmaydi(self):
        def soni():
            conn = db.get_conn()
            n = conn.execute(
                "SELECT (SELECT COUNT(*) FROM messages) + (SELECT COUNT(*) FROM conversations) "
                "+ (SELECT COUNT(*) FROM unanswered_questions)"
            ).fetchone()[0]
            conn.close()
            return n
        oldin = soni()
        for matn in ("ekg narxi", "Kosmosga uchasizlarmi"):
            self.kir("ega").post("/settings/kb-test", json={"account": self.akk, "text": matn})
        self.assertEqual(soni(), oldin)

    def test_sinov_oynasi_begona_akkauntni_ochmaydi(self):
        self.assertEqual(self.kir("erkin").post("/settings/kb-test", json={"account": self.akk, "text": "ekg"}).status_code, 403)
        # klinika egasi boshqa raqam yuborsa ham, javob O'Z akkaunti bazasidan keladi
        r = self.kir("ega").post("/settings/kb-test", json={"account": self.boshqa, "text": "ekg narxi"}).get_json()
        self.assertEqual(r["source"], "Xizmatlar: EKG")


if __name__ == "__main__":
    unittest.main()
