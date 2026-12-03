"""Bilim bazasi (kb_facts/kb_services/kb_doctors) kalit so'z moslashtirish
testlari — LLM chaqirmaydi, tezkor va bepul, shuning uchun har commit'da
ishlatilishi mumkin: `python -m unittest tests.test_kb_matching -v`

Har bir "REGRESSIYA" bilan boshlangan test — production'da real chiqgan,
keyin tuzatilgan xato. Bular qaytib chiqmasligini kafolatlaydi: agar kimdir
kelajakda `_keyword_phrase_matches` yoki unga bog'liq funksiyalarni
o'zgartirib, xato sinfini (substring moslashtirish) qaytarib qo'ysa, shu
testlar darhol qizil chiqadi — productionda mijozga noto'g'ri javob
ketishidan OLDIN.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import db  # noqa: E402


class KbMatchingTestCase(unittest.TestCase):
    """Har bir test uchun bo'sh, vaqtinchalik SQLite baza."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        db.DB_PATH = __import__("pathlib").Path(self._tmp.name) / "test.db"
        db.init_db()
        self.account_id = db.seed_ig_account("Test Klinika", "test-ig-id", "test-token")

    def tearDown(self):
        self._tmp.cleanup()

    def fact(self, label, keywords, answer="javob matni"):
        db.add_kb_fact(label, keywords, answer, self.account_id)

    def service(self, name, keywords="", price="100 000", description=""):
        db.add_kb_service(name, price, description, self.account_id, keywords)

    def doctor(self, full_name, keywords=""):
        db.add_kb_doctor(full_name, "Dush-Juma 09:00-18:00", self.account_id, keywords)


class RegressionTests(KbMatchingTestCase):
    """2026-11 davomida real production'da chiqgan, tuzatilgan xatolar."""

    def test_regression_yonalish_spam_not_matched_by_bare_keyword(self):
        # Asl xato: "yo'nalish" kalit so'zi "yo'nalishida" ichidan substring
        # sifatida topilib, SMM-spam xabariga klinika yo'nalishlari ro'yxati
        # bilan javob berib yuborgan edi.
        self.fact("Asosiy yo'nalishlar", "qanday yonalish,qaysi yonalish,qanday mutaxassislik")
        match = db.match_kb_fact(
            "Men SMM yo'nalishida faoliyat yuritaman, instagram sahifangizni rivojlantiraman",
            self.account_id,
        )
        self.assertIsNone(match, "SMM-spam xabari klinika yo'nalishlari faktiga mos kelib qolmasligi kerak")

    def test_regression_yonalish_still_matches_real_question(self):
        self.fact("Asosiy yo'nalishlar", "qanday yonalish,qaysi yonalish,qanday mutaxassislik")
        match = db.match_kb_fact("sizlarda qanday yo'nalishlar bor?", self.account_id)
        self.assertIsNotNone(match, "haqiqiy savol hali ham javoblanishi kerak")

    def test_regression_klinika_bare_keyword_not_substring_matched(self):
        # Asl xato: "klinika" kalit so'zi "poliklinika" kabi so'zlar ichida
        # yoki aloqasiz xabarlarda tasodifan topilib qolgan edi.
        self.fact("Klinika haqida", "klinika haqida malumot,klinika qanday")
        match = db.match_kb_fact(
            "Men poliklinikada ishlayman, hamkorlik taklif qilmoqchiman",
            self.account_id,
        )
        self.assertIsNone(match)

    def test_regression_pul_bare_keyword_not_substring_matched(self):
        # Asl xato: "pul" kalit so'zi "ko'pullar"/"pullik" kabi so'zlar
        # ichida tasodifan topilib qolgan edi.
        self.fact("To'lov", "pul otkazish,qanday pul tolash")
        match = db.match_kb_fact(
            "Assalomu alaykum, sizlar ko'pulli ishlayapsizmi hafta oxiri?",
            self.account_id,
        )
        self.assertIsNone(match)

    def test_latent_til_keyword_not_matched_inside_unrelated_word(self):
        # Session davomida topilgan, lekin hali productionda chiqmagan
        # YASHIRIN (latent) xato: "til" kalit so'zi "ishlatilgan",
        # "qoldirilgan" kabi ko'plab so'zlar ichida bor.
        self.fact("Qabul tili", "qaysi tilda,rus tilida,ozbek tilida gaplashasizmi")
        match = db.match_kb_fact(
            "Kecha qoldirilgan buyurtmam haliyam tayyor emasmi?",
            self.account_id,
        )
        self.assertIsNone(match, "'til' sochilgan so'z ichidan noto'g'ri topilmasligi kerak")

    def test_regression_murojat_not_fuzzy_matched_to_doctor_munojat(self):
        # Asl xato: mijoz "murojat" (imlo xatosi) deb yozganda, "Munojat"
        # ismli shifokorga (0.857 o'xshashlik) xato mos kelib ketgan edi.
        self.doctor("Alieva Munojat — Kardiolog")
        match = db.match_kb_doctor("Sizga qanday murojat qilsam bo'ladi?", self.account_id)
        self.assertIsNone(match)

    def test_regression_soat_nechiga_not_matched_to_24_hour_service_name(self):
        # Asl xato: "soat nechiga" so'ragan savol "Reanimatsiya o'rni (24 soat)"
        # xizmat nomidagi "soat" so'ziga tasodifan mos kelib ketgan edi.
        self.service("Reanimatsiya o'rni (24 soat)")
        match = db.match_kb_service("ertaga soat nechiga borsam bo'ladi?", self.account_id)
        self.assertIsNone(match)


class GeneralMatchingTests(KbMatchingTestCase):
    """Oddiy, kutilgan holatlar — regressiya emas, lekin fix hech narsani
    buzmagani uchun tekshiriladi."""

    def test_multiword_keyword_matches_with_different_word_order_suffix(self):
        self.fact("Ish vaqti", "ish vaqti")
        # "vaqti" -> "vaqtlari" (qo'shimcha farqi) — _stem_match buni kechirishi kerak.
        match = db.match_kb_fact("ish vaqtlari qachon tugaydi?", self.account_id)
        self.assertIsNotNone(match)

    def test_short_keyword_requires_whole_word_not_substring(self):
        self.fact("Narx", "narx")
        # "narx" so'zi "narxlar" ichida ham _stem_match orqali mos kelishi kerak.
        self.assertIsNotNone(db.match_kb_fact("narxlar qancha turadi?", self.account_id))
        # lekin butunlay boshqa so'z ichida tasodifan chiqmasligi kerak
        self.assertIsNone(db.match_kb_fact("bu ajoyib tanlov ekan", self.account_id))

    def test_service_keyword_still_matches_legit_synonym(self):
        self.service("Kardiologiya konsultatsiyasi", keywords="yurak, yurak doktori, kardiolog")
        self.assertIsNotNone(db.match_kb_service("kardiolog bormi sizlarda?", self.account_id))

    def test_doctor_keyword_still_matches_legit_synonym(self):
        self.doctor("Yunusova Dilnoza — Stomatolog", keywords="tish doktori")
        self.assertIsNotNone(db.match_kb_doctor("tish doktori bor-yo'qligini bilmoqchiman", self.account_id))

    def test_unrelated_message_matches_nothing(self):
        self.fact("Ish vaqti", "ish vaqti")
        self.service("Kardiologiya konsultatsiyasi", keywords="yurak, kardiolog")
        self.doctor("Yunusova Dilnoza — Stomatolog", keywords="tish doktori")
        self.assertIsNone(db.match_kb_fact("bugun ob-havo juda issiq ekan", self.account_id))
        self.assertIsNone(db.match_kb_service("bugun ob-havo juda issiq ekan", self.account_id))
        self.assertIsNone(db.match_kb_doctor("bugun ob-havo juda issiq ekan", self.account_id))

    def test_regression_bare_phone_number_is_callback_not_reaction(self):
        # Asl xato: bitta ham harf bo'lmagan telefon raqami ("998476656")
        # is_reaction_only() tomonidan "stiker, javob kerak emas" deb xato
        # tutilib, qo'ng'iroq so'rovi butunlay o'tkazib yuborilgan edi.
        # app.py'dagi haqiqiy shart: "is_reaction_only and not is_callback_request".
        phone = "998901234567"
        self.assertTrue(db.is_reaction_only(phone), "raqamda harf yo'q, shu o'zi reaksiyaga o'xshaydi")
        self.assertTrue(db.is_callback_request(phone), "lekin bu aslida qo'ng'iroq so'rovi")
        treated_as_no_reply_needed = db.is_reaction_only(phone) and not db.is_callback_request(phone)
        self.assertFalse(treated_as_no_reply_needed, "telefon raqami 'javob kerak emas' deb belgilanmasligi kerak")

    def test_emoji_reaction_is_not_callback_request(self):
        self.assertTrue(db.is_reaction_only("👏👏👏"))
        self.assertFalse(db.is_callback_request("👏👏👏"))

    def test_cyrillic_keyword_matches_latin_customer_text(self):
        self.fact("Narx", "нарх")
        self.assertIsNotNone(db.match_kb_fact("narxlaringiz qancha?", self.account_id))


if __name__ == "__main__":
    unittest.main()
