"""Lidlar bo'limi testlari: mijoz telefon raqamini qoldirganda panelga lid
bo'lib tushishi, narx/sana raqamlari lid yaratmasligi va operator izohi
bilan "kim oldi" yozuvi saqlanishi.

    python -m unittest tests.test_lidlar -v

"REGRESSIYA" bilan boshlangan testlar — ishlab chiqish paytida real
o'lchangan xatolar (narxni telefon deb olish, qoldiq matnni ism deb olish).
"""
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import db  # noqa: E402


class LidTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        db.DB_PATH = pathlib.Path(self._tmp.name) / "test.db"
        db.init_db()
        self.account_id = db.seed_ig_account("Test Klinika", "test-ig-id", "test-token")
        self.conv = db.create_conversation("dm", "777", self.account_id)

    def tearDown(self):
        self._tmp.cleanup()

    def xabar(self, text):
        """Mijoz xabari keldi deb hisoblaymiz (store_incoming ichidagi yo'l)."""
        db.add_message(self.conv, "customer", text)
        return db.capture_lead_from_message(self.account_id, self.conv, "777", text)


class TelefonAjratish(unittest.TestCase):
    def test_turli_formatlar(self):
        for matn, kutilgan in [
            ("901162727", "+998901162727"),
            ("+998 90 116 27 27", "+998901162727"),
            ("998901162727", "+998901162727"),
            ("tel: 93-123-45-67", "+998931234567"),
            ("Durdona 901162727", "+998901162727"),
        ]:
            self.assertEqual(kutilgan, db.extract_phone(matn), matn)

    def test_regressiya_narx_telefon_emas(self):
        """REGRESSIYA: narx ham uzun raqamlar ketma-ketligi. "120 400 000 so'm"
        (9 ta raqam!) telefon deb olinsa, har narx savolidan soxta lid tug'ilardi."""
        for matn in ["1 450 000", "510 000 so'm", "120 400 000 so'm", "2026-12-26", "3 365 000"]:
            self.assertIsNone(db.extract_phone(matn), matn)

    def test_regressiya_qoldiq_matn_ism_emas(self):
        """REGRESSIYA: raqam olib tashlangach qolgan matn ism deb olinardi —
        "120 400 000 so'm" dan "So'm", "2026-12-26 kuni boraman" dan
        "Kuni Boraman" chiqardi."""
        for matn in ["120 400 000 so'm", "2026-12-26 kuni boraman", "narxi 1 450 000"]:
            self.assertIsNone(db.extract_lead_name(matn), matn)

    def test_ism_ajratish(self):
        self.assertEqual("Durdona", db.extract_lead_name("Durdona"))
        self.assertEqual("Karimova Dilnoza", db.extract_lead_name("Karimova Dilnoza 901162727"))
        # Murojaat/fe'l so'zlari ism emas
        self.assertIsNone(db.extract_lead_name("menga qongiroq qiling"))
        self.assertIsNone(db.extract_lead_name("rahmat"))


class LidYaratish(LidTestCase):
    def test_telefon_kelganda_lid_ochiladi(self):
        self.assertIsNotNone(self.xabar("Durdona 901162727"))
        lidlar = db.list_leads(self.account_id)
        self.assertEqual(1, len(lidlar))
        self.assertEqual("+998901162727", lidlar[0]["phone"])
        self.assertEqual("Durdona", lidlar[0]["name"])
        self.assertEqual("yangi", lidlar[0]["status"])

    def test_telefonsiz_xabar_lid_ochmaydi(self):
        self.assertIsNone(self.xabar("Assalomu alaykum, MRT narxi qancha"))
        self.assertEqual([], db.list_leads(self.account_id))

    def test_ism_alohida_xabarda_kelsa_topiladi(self):
        """AI "ism-familiya va telefon qoldiring" deb so'raganda mijoz ko'pincha
        avval ismni, keyin raqamni ALOHIDA xabarda yuboradi."""
        db.add_message(self.conv, "operator", "Ism-familiyangiz va telefon raqamingizni qoldirsangiz")
        self.xabar("Durdona")                      # hali lid yo'q
        self.assertEqual([], db.list_leads(self.account_id))
        self.xabar("901162727")                    # endi lid ochiladi
        lid = db.list_leads(self.account_id)[0]
        self.assertEqual("Durdona", lid["name"])
        self.assertEqual("+998901162727", lid["phone"])

    def test_regressiya_soralmagan_joyda_ism_taxmin_qilinmaydi(self):
        """REGRESSIYA (tarixdagi 16 lidda o'lchangan): oldingi xabarlar
        titkilanib, "Хоп", "Нега", "dish" kabi so'zlar ism deb olinardi.
        Endi ism FAQAT u so'ralgandan keyin qabul qilinadi."""
        self.xabar("Xop")
        self.xabar("901162727")
        self.assertEqual("", db.list_leads(self.account_id)[0]["name"])

    def test_klinikaning_oz_raqami_lid_ochmaydi(self):
        """Mijoz javobga BIZNING raqamni ko'chirib yozsa ("1831 ga qo'ng'iroq
        qildim, 71 207 00 17 javob bermadi") — bu yangi mijoz emas."""
        db.add_kb_fact("Telefon", "telefon", "Call-markaz: 1831. Yozilish uchun: +998 71 207 00 17", self.account_id)
        self.assertIsNone(self.xabar("+998 71 207 00 17 javob bermadi"))
        self.assertEqual([], db.list_leads(self.account_id))

    def test_bitta_suhbatga_bitta_lid(self):
        self.xabar("901162727")
        self.xabar("Karimova Dilnoza")             # keyin ismini aytdi
        lidlar = db.list_leads(self.account_id)
        self.assertEqual(1, len(lidlar))
        self.assertEqual("Karimova Dilnoza", lidlar[0]["name"])


class LidYangilash(LidTestCase):
    def test_izoh_va_kim_olgani_saqlanadi(self):
        lid_id = self.xabar("Durdona 901162727")
        db.update_lead(lid_id, "nigora", status="yozildi", note="28-dekabrga kardiologga yozildi")
        lid = db.get_lead(lid_id)
        self.assertEqual("yozildi", lid["status"])
        self.assertEqual("28-dekabrga kardiologga yozildi", lid["note"])
        self.assertEqual("nigora", lid["operator_name"])
        self.assertIsNotNone(lid["updated_at"])

    def test_yopilgan_lid_royxatdan_chiqadi(self):
        lid_id = self.xabar("Durdona 901162727")
        db.update_lead(lid_id, "nigora", status="yozildi")
        self.assertEqual([], db.list_leads(self.account_id))
        self.assertEqual(1, len(db.list_leads(self.account_id, include_closed=True)))

    def test_akkauntlar_aralashmaydi(self):
        """Ko'p-mijozlilik: boshqa akkauntning lidi bu ro'yxatda ko'rinmasligi shart."""
        boshqa = db.seed_ig_account("Boshqa", "ig-2", "token-2")
        conv2 = db.create_conversation("dm", "888", boshqa)
        db.capture_lead_from_message(boshqa, conv2, "888", "Dilnoza 935554433")
        self.xabar("Durdona 901162727")
        self.assertEqual(1, len(db.list_leads(self.account_id)))
        self.assertEqual(1, len(db.list_leads(boshqa)))


class LidStatistika(LidTestCase):
    def qosh(self, ig, matn, operator=None, holat=None):
        conv = db.create_conversation("dm", ig, self.account_id)
        db.add_message(conv, "customer", matn)
        lid = db.capture_lead_from_message(self.account_id, conv, ig, matn)
        if operator:
            db.update_lead(lid, operator, status=holat)
        return lid

    def test_operatorlar_kesimida_hisob(self):
        """Rahbar ko'radigan jadval: kim nechta lid olgan va natijasi nima."""
        self.qosh("c1", "Ali 901112233", "nigora", "yozildi")
        self.qosh("c2", "Vali 901112244", "nigora", "rad")
        self.qosh("c3", "Soli 901112255", "gavhar", "boglandi")
        self.qosh("c4", "Hali 901112266")                      # hech kim olmagan

        stat = {x["operator_name"]: x for x in db.get_lead_stats(self.account_id)}
        self.assertEqual({"nigora", "gavhar", ""}, set(stat))
        self.assertEqual((2, 1, 1, 0), (stat["nigora"]["jami"], stat["nigora"]["yozildi"],
                                        stat["nigora"]["rad"], stat["nigora"]["yangi"]))
        self.assertEqual((1, 1), (stat["gavhar"]["jami"], stat["gavhar"]["boglandi"]))
        # Qo'lga olinmagan lidlar alohida qatorda — e'tibordan chetda qolmasin
        self.assertEqual((1, 1), (stat[""]["jami"], stat[""]["yangi"]))
        # Eng ko'p "qabulga yozildi" qilgan birinchi turadi
        self.assertEqual("nigora", db.get_lead_stats(self.account_id)[0]["operator_name"])

    def test_suhbatga_kim_javob_berganini_korsatadi(self):
        """Jadvaldagi "Suhbatga javob bergan" ustuni: AI yoki operator ismi."""
        lid = self.xabar("Ali 901112233")
        db.add_message(self.conv, "operator", "Narxi 300 000 so'm", operator_name="AI yordamchisi")
        self.assertEqual("AI yordamchisi", db.list_leads(self.account_id)[0]["javob_bergan"])
        db.add_message(self.conv, "operator", "Qo'ng'iroq qildik", operator_name="nigora")
        self.assertEqual("nigora", db.list_leads(self.account_id)[0]["javob_bergan"])


if __name__ == "__main__":
    unittest.main()
