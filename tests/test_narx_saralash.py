"""Katta narx jadvali uchun xizmat saralagichi (MedPlus'dan 2382 ta xizmat).

    python -m unittest tests.test_narx_saralash -v

Nega kerak: jadval kichik bo'lsa hammasi modelga ketaveradi, lekin 2382 ta
xizmat ~145 000 belgi — har xabar ~45 000 token bo'lib ketardi. Shuning
uchun modelga faqat savolga mos xizmatlar yuboriladi. Bu saralash NOTO'G'RI
ishlasa, mijoz narxini so'ragan xizmat modelga umuman ko'rinmaydi va AI
"bizda yo'q" deb javob beradi — shuning uchun har bir tuzoq shu yerda
qotirib qo'yilgan.
"""
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import db  # noqa: E402


class SaralashTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        db.DB_PATH = pathlib.Path(self._tmp.name) / "test.db"
        db.init_db()
        self.akk = db.seed_ig_account("Test Klinika", "test-ig-id", "test-token")
        # MedPlus'dagi kabi: ruscha nomlar, "TURKUM — nom" ko'rinishi
        self.xizmat("МРТ — МРТ головного мозга", "150 000")
        self.xizmat("МРТ — МРТ коленного сустава левого", "578 000")
        self.xizmat("МСКТ — МСКТ грудной клетки", "481 000")
        self.xizmat("УЗД — УЗИ органов брюшной полости", "300 000")
        self.xizmat("УЗД — УЗИ почек", "150 000")
        self.xizmat("Группа — Общий анализ крови BS 720", "110 000")
        self.xizmat("ГЕМАТОЛОГИЯ — Ретикулоциты крови", "90 000")
        self.xizmat("ИССЛЕДОВАНИЯ МОЧИ — Общий анализ мочи", "96 000")
        self.xizmat("Кардиолог — Консультация", "300 000")
        self.xizmat("ОБЩАЯ ХИРУРГИЯ — дренирование абсцесса брюшной полости", "4 852 000")

    def tearDown(self):
        self._tmp.cleanup()

    def xizmat(self, nom, narx):
        db.add_kb_service(nom, narx, "", self.akk, "")

    def birinchi(self, savol):
        top = db.select_services_for_question(self.akk, savol)
        return top[0]["name"] if top else None

    def ichida(self, savol, bolak):
        return any(bolak.lower() in r["name"].lower()
                   for r in db.select_services_for_question(self.akk, savol))


class OzbekchaSavolRuschaNom(SaralashTestCase):
    """Mijoz o'zbekcha yozadi, MedPlus nomi ruscha — lug'at ikkalasini bog'laydi."""

    def test_bosh_miya_mrt(self):
        self.assertIn("головного мозга", self.birinchi("bosh miya MRT narxi qancha"))

    def test_tizza_bogimi(self):
        self.assertIn("коленного сустава", self.birinchi("tizza bo'g'imi MRT qancha"))

    def test_kokrak_qafasi_mskt(self):
        self.assertIn("грудной клетки", self.birinchi("MSKT ko'krak qafasi narxi"))

    def test_ruscha_savol_ham_ishlaydi(self):
        self.assertIn("головного мозга", self.birinchi("сколько стоит МРТ головного мозга"))

    def test_kirill_ozbekcha(self):
        self.assertTrue(self.ichida("бош мия МРТ нархи", "головного мозга"))


class OlchanganTuzoqlar(SaralashTestCase):
    def test_regressiya_boshligi_bosh_deb_oqilmaydi(self):
        """REGRESSIYA: "bo'shlig'i" ("boshligi") so'zi "bosh" kaliti bilan
        mos kelib, UZI savoliga bosh miya MRT'si chiqib qolardi."""
        self.assertIn("брюшной полости", self.birinchi("UZI qorin bo'shlig'i narxi"))

    def test_regressiya_tolik_moslik_yuqori_turadi(self):
        """REGRESSIYA: "umumiy qon tahlili" so'ralganda "Общий анализ крови"
        ro'yxatga umuman tushmasdi — "крови" so'zi o'nlab tahlilda bor,
        shuning uchun to'liq mos kelgan qatorga qo'shimcha ball beriladi."""
        self.assertIn("Общий анализ крови", self.birinchi("umumiy qon tahlili narxi"))

    def test_regressiya_nodir_soz_butun_ballni_olmaydi(self):
        """REGRESSIYA: "УЗИ" so'zi operatsiya nomida bir marta uchragani uchun
        (kamyob = qimmat) o'sha operatsiya UZI savolida birinchi o'ringa
        chiqib qolgandi. Endi ball so'z emas, TUSHUNCHA bo'yicha."""
        self.assertNotIn("абсцесса", self.birinchi("UZI qorin bo'shlig'i narxi"))

    def test_turkum_mosligi_ball_qoshadi(self):
        self.assertIn("УЗИ почек", self.birinchi("buyrak UZI narxi"))


class JadvalKattaBolgandaSaralanadi(SaralashTestCase):
    def test_kichik_bazada_hammasi_ketadi(self):
        """Boshqa akkauntlarda (72 ta xizmat) hech narsa o'zgarmasligi shart."""
        md = db.build_kb_markdown(self.akk, savol="bosh miya MRT")
        self.assertIn("УЗИ почек", md)          # savolga aloqasiz, lekin jadval kichik

    def test_katta_bazada_faqat_moslari(self):
        for i in range(db.XIZMAT_SARALASH_CHEGARASI + 5):
            self.xizmat("СТОМАТОЛОГИЯ — Пломба N%d" % i, "100 000")
        md = db.build_kb_markdown(self.akk, savol="bosh miya MRT narxi")
        self.assertIn("головного мозга", md)
        self.assertNotIn("Пломба", md)
        # Model "bizda yo'q" deb yubormasligi uchun yo'nalishlar ro'yxati qo'shiladi
        self.assertIn("yo'nalishlar", md.lower())
        self.assertIn("СТОМАТОЛОГИЯ", md)

    def test_savolsiz_chaqiruvda_hammasi_qoladi(self):
        for i in range(db.XIZMAT_SARALASH_CHEGARASI + 5):
            self.xizmat("СТОМАТОЛОГИЯ — Пломба N%d" % i, "100 000")
        md = db.build_kb_markdown(self.akk)
        self.assertIn("Пломба", md)


if __name__ == "__main__":
    unittest.main()
