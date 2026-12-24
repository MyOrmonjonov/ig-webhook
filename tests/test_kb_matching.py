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
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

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

    def test_regression_branch_name_not_matched_to_doctor_with_same_first_name(self):
        # Asl xato (jonli suhbatda topilgan): mijoz "Oybek filialida KT bormi?"
        # deb so'raganda (filial/joy haqida savol), "Oybek" so'zi "Yusubbayev
        # Oybek Zakirjonovich" ismli shifokorga tasodifan mos kelib, mijozga
        # shifokor jadvali (narxga aloqasi yo'q) javob ketgan edi.
        self.doctor("Yusubbayev Oybek Zakirjonovich — Tomir jarrohi (Hospital)")
        match = db.match_kb_doctor("Oybek filialida KT bormi?", self.account_id)
        self.assertIsNone(match, "'filial' so'zi bo'lsa, tasodifiy ism-moslik ishlamasligi kerak")

    def test_doctor_keyword_synonym_still_works_even_with_filial_word(self):
        # Yuqoridagi himoya faqat AVTOMATIK ism-moslashtirishga tegishli —
        # admin ATAYLAB kiritgan sinonim (keywords) baribir ishlashi kerak.
        self.doctor("Yusubbayev Oybek Zakirjonovich — Tomir jarrohi (Hospital)", keywords="Oybek filiali shifokori")
        match = db.match_kb_doctor("Oybek filiali shifokori kim?", self.account_id)
        self.assertIsNotNone(match)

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

    def test_regression_overlapping_service_names_prefer_more_specific_match(self):
        # Asl xato (dr_muhammadaliy, real production): "Sirkoniy" va
        # "Vinir sirkoniy" IKKI ALOHIDA xizmat, lekin "sirkoniy" so'zi
        # ikkisida ham bor. ID tartibida birinchi tekshirilgan "Sirkoniy"
        # xizmati har doim g'alaba qilib ketardi — mijoz aniq "vinir
        # sirkoniy" deb so'ragan taqdirda ham. Endi ko'p so'zli (aniqroq)
        # kalit so'z mos kelgan xizmat ustun bo'lishi kerak.
        self.service("Tish qoplamasi — Sirkoniy", keywords="sirkoniy")
        self.service("Tish qoplamasi — Vinir sirkoniy", keywords="vinir sirkoniy,sirkoniy vinir")
        match = db.match_kb_service("Vinir sirkoniy narxi qancha?", self.account_id)
        self.assertEqual("Tish qoplamasi — Vinir sirkoniy", match["name"])
        # lekin "vinir" so'zi bo'lmasa, oddiy "Sirkoniy" xizmati qolishi kerak.
        match2 = db.match_kb_service("Sirkoniy qoplama narxi qancha?", self.account_id)
        self.assertEqual("Tish qoplamasi — Sirkoniy", match2["name"])

    def test_two_unrelated_services_in_one_message_both_returned(self):
        # REGRESSIYA (real production, dr_muhammadaliy): mijoz bir xabarda
        # ikki ALOHIDA xizmat nomini aytdi ("Implant S/t va tish qoplamasi
        # sirkon"), lekin ilgari bitta ham xizmat moslashmadi (kalit so'z
        # yo'q edi) — mijoz butunlay javobsiz qoldi. Kalit so'z qo'shilgach,
        # IKKALASI ham qaytarilishi kerak (bir-biriga aloqasi yo'q
        # xizmatlar, bittasini tanlab bo'lmaydi).
        self.service("Implant — S/t (Koreya, Megagen)", price="200 $", keywords="s/t,implant s/t")
        self.service("Tish qoplamasi — Sirkoniy", price="100 $", keywords="sirkoniy")
        matches = db.match_kb_services_all("Implant s/t (korea) va tish qoplamasi sirkon", self.account_id)
        names = sorted(m["name"] for m in matches)
        self.assertEqual(
            ["Implant — S/t (Koreya, Megagen)", "Tish qoplamasi — Sirkoniy"],
            names,
        )

    def test_overlapping_match_does_not_also_return_subsumed_service(self):
        # Yuqoridagi ko'p-xizmat qoidasi "vinir sirkoniy" kabi BIR xizmatni
        # ikkiga bo'lib yubormasligi kerak (subsumption tekshiruvi).
        self.service("Tish qoplamasi — Sirkoniy", keywords="sirkoniy")
        self.service("Tish qoplamasi — Vinir", keywords="vinir")
        self.service("Tish qoplamasi — Vinir sirkoniy", keywords="vinir sirkoniy,sirkoniy vinir")
        matches = db.match_kb_services_all("Vinir sirkoniy narxi qancha?", self.account_id)
        self.assertEqual(["Tish qoplamasi — Vinir sirkoniy"], [m["name"] for m in matches])


class RussianDetectionTests(unittest.TestCase):
    """Real production xato: mijoz ruscha yozsa, qotib qolgan ('javob topilmadi')
    matn baribir o'zbekcha ketardi. is_probably_russian() shu tilni aniqlaydi."""

    def test_cyrillic_russian_detected(self):
        self.assertTrue(db.is_probably_russian("Здравствуйте, сколько стоит консультация?"))

    def test_latin_russian_detected(self):
        self.assertTrue(db.is_probably_russian("skolko stoit konsultatsiya vracha?"))

    def test_uzbek_latin_not_detected_as_russian(self):
        self.assertFalse(db.is_probably_russian("konsultatsiya narxi qancha turadi?"))

    def test_uzbek_cyrillic_not_detected_as_russian(self):
        self.assertFalse(db.is_probably_russian("консультация нархи қанча туради?"))

    def test_yeru_letter_alone_is_strong_signal(self):
        # "ы" o'zbek kirillida umuman yo'q harf — faqat ruscha so'zlarda bo'ladi.
        self.assertTrue(db.is_probably_russian("вы работаете?"))


class SelectorEngineTests(KbMatchingTestCase):
    """kb_selector.py — modelga matn yozdirmaydigan yo'lning DETERMINISTIK
    qismlari (LLM chaqirilmaydi): akkaunt lug'ati, ishonchlilik darvozasi,
    niyat aniqlash va harf normalizatsiyasi.

    Bu testlar ko'p-akkauntli sinovda (dr_muhammadaliy + Shox Hospital
    bilim bazalari bilan) real chiqgan xatolarni qaytib chiqmasligi uchun
    yozilgan.
    """

    def setUp(self):
        super().setUp()
        import kb_selector  # noqa: PLC0415 — DB_PATH almashtirilgandan keyin
        self.kb_selector = kb_selector
        self.fact("Manzil", "manzil,qayerda joylashgan", "Manzilimiz: Toshkent, Farobiy 394B.")
        self.fact("Implantatsiya ogrigi", "ogriqlimi,ogriq bormi", "Mutlaqo ogriqsiz, mahalliy ogriqsizlantirish bilan.")
        self.fact("Diabet va implant", "diabet,qandli diabet", "Ha, implant qoyish mumkin.")
        self.service("Implant — Straumann (Shveytsariya)", price="700 $")
        self.service("Tish qoplamasi — Metallokeramika", price="60 $")

    def sel(self):
        return self.kb_selector.AccountSelector(self.account_id)

    # ---------------------------------------------------- akkaunt lug'ati
    def test_unknown_word_from_other_account_topic(self):
        """REGRESSIYA: stomatologiya akkauntiga "okulist narxi" deb yozilganda
        butun implant narxlari ro'yxati ketib qolgan edi — akkauntlar
        aralashib ketardi. Bazada yo'q mavzu so'zi aniqlanishi kerak."""
        self.assertIn("okulist", self.sel().unknown_words("Okulist konsultatsiyasi qancha turadi?"))

    def test_known_topic_word_not_flagged_unknown(self):
        self.assertEqual(set(), self.sel().unknown_words("Manzilingiz qayerda?"))

    def test_price_intent_words_are_not_treated_as_topic(self):
        """REGRESSIYA: "narxi"/"skolko"/"stoit" niyat so'zlari "bazada yo'q
        mavzu" deb hisoblanib, javob bekorga to'xtatilgan edi."""
        self.assertEqual(set(), self.sel().unknown_words("Сколько стоит имплант?"))

    def test_turkish_dotless_i_folded(self):
        """REGRESSIYA: turkcha "fiyatı" va "İmplant" harflari bazadagi
        so'zlar bilan mos kelmay, savol bekorga operatorga ketgan edi."""
        self.assertEqual(set(), self.sel().unknown_words("İmplant fiyatı ne kadar?"))

    # ----------------------------------------- ishonchlilik darvozasi
    def test_gate_rejects_unrelated_fact(self):
        """REGRESSIYA: "parking bormi?" savoliga model manzil faktini,
        "suyagim kam, xavfsizmi?" savoliga "mutlaqo ogriqsiz" faktini
        tanlagan edi — ikkisi ham mijozni chalg'itadi."""
        s = self.sel()
        manzil = next(f for f in s.facts if f["label"] == "Manzil")
        self.assertFalse(s._is_plausible("Mashina qoyadigan joy bormi?", manzil))

    def test_gate_accepts_related_fact(self):
        s = self.sel()
        ogriq = next(f for f in s.facts if f["label"] == "Implantatsiya ogrigi")
        self.assertTrue(s._is_plausible("Implant qoyish ogriqlimi?", ogriq))

    def test_gate_accepts_suffixed_question_word(self):
        """REGRESSIYA: production'da darvoza "Ish vaqtingiz qachon?" savoliga
        TO'G'RI tanlangan "Ish vaqti" faktini rad etgan edi — "vaqtingiz"
        so'zining o'zagi ("vaqtin") bazadagi "vaqti" so'ziga mos kelmasligi
        uchun. Qo'shimchali (uzunroq) savol so'zi ham mos kelishi kerak."""
        self.fact("Ish vaqti", "ish vaqti,qachon ochiq", "Klinika 24 soat ishlaydi.")
        s = self.sel()
        ish = next(f for f in s.facts if f["label"] == "Ish vaqti")
        self.assertTrue(s._is_plausible("Ish vaqtingiz qachon?", ish))
        manzil = next(f for f in s.facts if f["label"] == "Manzil")
        self.assertTrue(s._is_plausible("Manzilingiz qayerda?", manzil))

    def test_gate_reads_keywords_not_only_label_and_answer(self):
        """REGRESSIYA: darvoza `keywords` maydonini UMUMAN o'qimasdi, faqat
        label va answer'ni. Holbuki admin aynan shu maydonga mijoz
        ishlatadigan muqobil so'zlarni yozadi. Natijada "Qayerda
        joylashgansiz?" degan eng oddiy savol ham rad etilardi: na
        label'da ("Manzil"), na answer'da ("Manzilimiz: Toshkent...")
        "joylashgan" so'zi yo'q — u faqat keywords'da bor."""
        s = self.sel()
        manzil = next(f for f in s.facts if f["label"] == "Manzil")
        self.assertTrue(s._is_plausible("Qayerda joylashgansiz?", manzil))

    def test_gate_tolerates_single_letter_typo(self):
        """REGRESSIYA: mijozlar Instagram'da telefondan tez va xato yozadi
        ("telfon", "vqtingiz", "sytingiz"). Xato o'zakning ICHIDA bo'lsa,
        na `_stem_match`, na prefiks yo'li ishlamasdi — ikkalasi ham so'z
        boshidan AYNAN mos kelishini talab qiladi. Shuning uchun model
        TO'G'RI faktni tanlagan bo'lsa ham, darvoza uni rad etib, mijoz
        javobsiz qolardi (19 ta xato yozilgan savoldan 8 tasi)."""
        self.fact("Ish vaqti", "ish vaqti,qachon ochiq", "Klinika 24 soat ishlaydi.")
        self.fact("Telefon / yozilish", "telefon,raqam,bog'lanish", "Call-markaz: 1831")
        s = self.sel()
        ish = next(f for f in s.facts if f["label"] == "Ish vaqti")
        telefon = next(f for f in s.facts if f["label"] == "Telefon / yozilish")
        self.assertTrue(s._is_plausible("ish vqtingiz qanday", ish))
        self.assertTrue(s._is_plausible("telfon raqamingiz", telefon))

    def test_gate_matches_shared_root_in_reverse_direction(self):
        """REGRESSIYA: `_loose_match` o'zakni faqat SAVOL so'zidan kesadi,
        shuning uchun bazadagi "bog'lanish" (o'zak "boglan") mijozning
        "bog'lanaman" so'ziga ulanmasdi — ikkalasi bir xil o'zakdan
        bo'lsa ham. Teskari yo'nalish ham tekshirilishi kerak."""
        self.fact("Telefon / yozilish", "telefon,raqam,bog'lanish", "Call-markaz: 1831")
        s = self.sel()
        telefon = next(f for f in s.facts if f["label"] == "Telefon / yozilish")
        self.assertTrue(s._is_plausible("qanday boglanaman", telefon))

    def test_gate_still_rejects_unrelated_after_typo_tolerance(self):
        """Imlo xatosiga chidamlilik darvozani BO'SHASHTIRMASLIGI kerak:
        xato javob yuborishdan ko'ra javobsiz qoldirish xavfsizroq, shuning
        uchun faqat BITTA tahrir kechiriladi — ikkitasi allaqachon boshqa
        so'z bo'lish xavfini tug'diradi."""
        s = self.sel()
        manzil = next(f for f in s.facts if f["label"] == "Manzil")
        ogriq = next(f for f in s.facts if f["label"] == "Implantatsiya ogrigi")
        for question in (
            "Mashina qoyadigan joy bormi?",
            "kafolat berasizmi",
            "sugurta qabul qilasizmi",
            "tahlil natijasi necha kunda tayyor",
        ):
            self.assertFalse(s._is_plausible(question, manzil), question)
            self.assertFalse(s._is_plausible(question, ogriq), question)

    # ------------------------------------------------ narx ro'yxati
    def test_price_block_only_from_this_account(self):
        block = self.sel().price_block
        self.assertIn("Straumann", block)
        self.assertIn("Metallokeramika", block)
        self.assertNotIn("Okulist", block)

    def test_other_account_prices_not_leaked(self):
        """Ikkinchi akkaunt yaratilsa, birinchisining narxlari unga
        o'tmasligi kerak (ko'p profil uchun asosiy talab)."""
        other = db.seed_ig_account("Boshqa Klinika", "other-ig", "other-token")
        db.add_kb_service("Konsultatsiya — Okulist", "330 000 so'm", "", other, "")
        self.assertNotIn("Okulist", self.sel().price_block)
        self.assertNotIn("Straumann", self.kb_selector.AccountSelector(other).price_block)

    # ------------------------------------------------ niyat aniqlash
    def test_single_unknown_generic_word_does_not_block_price(self):
        """REGRESSIYA (278 ta haqiqiy mijoz xabari bilan sinovda topilgan):
        "Mahsulotingizning narxi qancha?" operatorga ketgan edi — bitta
        umumiy, hech qanday sohaga xos bo'lmagan notanish so'z butun narx
        so'rovini to'xtatgan edi. Haqiqiy boshqa-mavzu holati har doim
        2+ notanish so'zdan iborat bo'lishi kerak."""
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = self.sel().answer(account, "Mahsulotingizning narxi qancha?")
        self.assertIn("700 $", answer)

    def test_isolation_still_blocks_multi_word_foreign_topic(self):
        """Yuqoridagi yumshatish haqiqiy boshqa-akkaunt-mavzusini (2+
        bog'liq notanish so'z) hamon to'xtatishi kerak — bitta akkaunt
        sinovidagi asosiy himoya buzilmasligi kerak."""
        s = self.sel()
        self.assertTrue(s.is_foreign_topic("Okulist konsultatsiyasi qancha turadi?"))
        self.assertTrue(s.is_foreign_topic("Qorin boshligi UZI narxi qancha?"))

    def test_colloquial_verb_form_does_not_block_price(self):
        """REGRESSIYA (ko'p-til sinovida topilgan): "Salom narxlarni
        AYTVORING iltimos" savoli narx ro'yxati o'rniga operatorga ketgan
        edi — "aytvoring" so'zlashuv shakli umumiy so'z deb tanilmay,
        "notanish mavzu" hisoblanib, butun narx so'rovini vetol qilgan edi."""
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = self.sel().answer(account, "Salom narxlarni aytvoring iltimos")
        self.assertIn("700 $", answer)

    def test_bare_price_word_alone_triggers_price(self):
        """REGRESSIYA: "Qancha?" — real mijozlar narxni ko'pincha shu
        tarzda, yakka so'z bilan so'raydi."""
        account = db.get_ig_account(self.account_id)
        for text in ("Qancha?", "qancha", "Narxi?", "narx"):
            answer, reason, silent = self.sel().answer(account, text)
            self.assertIn("700 $", answer, text)

    def test_duration_question_with_qancha_not_hijacked_to_price(self):
        """"qancha" so'zi DAVOMIYLIK savolida ("necha kunda bitadi, qancha
        vaqt ketadi") ham uchraydi — bare-price tekshiruvi buni narxga
        burab yubormasligi kerak (mazmunli boshqa so'zlar borligi uchun)."""
        s = self.sel()
        self.assertFalse(s._is_bare_price_question(db._norm("Qancha vaqtda bitadi?")))

    def test_navbat_triggers_appointment_flow(self):
        """REGRESSIYA: "Qachonga navbat bor, ertagami?" qabulga yozilish
        oqimini boshlamagan edi — "navbat" so'zi niyat ro'yxatida yo'q edi."""
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = self.sel().answer(account, "Qachonga navbat bor ertagami")
        self.assertEqual(self.kb_selector.APPOINTMENT_ASK, answer)

    def test_medical_history_marker_escalates_without_men_word(self):
        """REGRESSIYA (JIDDIY, ko'p-til sinovida topilgan): "Yuragimda
        operatsiya bolgan, implant xavfli bolmasmikan" va "qon suyultiruvchi
        dori ichaman, implant qoysa bolarkanmi" — ikkalasi ham haqiqiy
        shaxsiy tibbiy xavf savoli, lekin "men/menda" so'zini ishlatmagani
        uchun eski tekshiruv ularni TANIMASDI (tasodifan boshqa yo'l bilan
        xavfsiz chiqqan edi, lekin bu kafolatlanmagan edi)."""
        account = db.get_ig_account(self.account_id)
        for text in (
            "Yuragimda operatsiya bolgan, implant xavfli bolmasmikan?",
            "Qon suyultiruvchi dori ichaman, implant qoysa bolarkanmi?",
        ):
            answer, reason, silent = self.sel().answer(account, text)
            self.assertIsNone(answer, text)
            self.assertFalse(silent, text)

    def test_possessive_suffix_alone_detected_as_personal(self):
        s = self.sel()
        self.assertTrue(s._has_personal_framing(db._norm("Yuragimda og'riq bor")))
        self.assertTrue(s._has_personal_framing(db._norm("Bosimimga ta'sir qilarmikan")))
        # tasodifiy "-im" bilan tugaydigan, lekin egalik bo'lmagan so'z
        # (masalan "bilim") yolg'on signal bermasligi kerak
        self.assertFalse(s._has_personal_framing(db._norm("Bilim bazasi haqida savolim bor")))

    def test_suitability_catches_inflected_risk_word(self):
        """REGRESSIYA (murakkab-savol sinovida chiqgan, JIDDIY): "Menda qon
        ketish kasalligi bor, implant qoysam XAVFLI BOLMAYDIMI?" degan
        haqiqiy tibbiy xavf savoli tanilmay, narx ro'yxatiga tushib ketgan
        edi — chunki "xavfli" so'zi qattiq-ibora ro'yxatida yo'q edi
        ("xavfsizmi" bor edi, lekin "xavfli" yo'q). Endi so'z o'zagi
        bo'yicha tekshiriladi, barcha moslama shaklini qamrab oladi."""
        account = db.get_ig_account(self.account_id)
        for text in (
            "Menda qon ketish kasalligi bor, implant qoysam xavfli bolmaydimi?",
            "Mening bosimim baland, implant qoyish xavfi bormi?",
            "Menga zarari bormikan bu operatsiyaning?",
        ):
            answer, reason, silent = self.sel().answer(account, text)
            self.assertIsNone(answer, text)
            self.assertIn("shaxsiy holat", reason)

    def test_personal_suitability_escalates_without_llm(self):
        """Shaxsiy tibbiy holat — LLM umuman chaqirilmasdan operatorga
        ketishi kerak (javob None bo'lishi kerak)."""
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = self.sel().answer(account, "Menda suyak juda kam qolgan, menga implant mumkinmi?")
        self.assertIsNone(answer)
        self.assertFalse(silent)
        self.assertIn("shaxsiy holat", reason)

    def test_general_price_question_answered_from_db_without_llm(self):
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = self.sel().answer(account, "Implant narxi qancha?")
        self.assertIsNotNone(answer)
        self.assertIn("700 $", answer)
        self.assertFalse(silent)

    def test_unknown_topic_price_question_escalates_without_llm(self):
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = self.sel().answer(account, "Okulist konsultatsiyasi qancha turadi?")
        self.assertIsNone(answer)
        self.assertIn("mavzusi emas", reason)

    def test_appointment_intent_answered_without_llm(self):
        """REGRESSIYA: tirik sinovda "korikka qachon borsam boladi?" savoli
        "bu akkaunt mavzusi emas (borsam,korikka)" deb rad etilgan edi —
        holbuki bu butunlay o'rinli qabulga yozilish savoli. Bunday savolga
        LLM chaqirmasdan "qachon kelishni rejalashtirayapsiz?" deb javob
        berilishi kerak."""
        account = db.get_ig_account(self.account_id)
        for text in ("Korikka qachon borsam boladi?", "Qabulga yozilmoqchiman", "Navbat olsam boladimi?"):
            answer, reason, silent = self.sel().answer(account, text)
            self.assertEqual(self.kb_selector.APPOINTMENT_ASK, answer, text)
            self.assertIn("qabulga yozilish", reason)

    def test_vague_info_request_lists_types_without_llm(self):
        """REGRESSIYA: haqiqiy production holati — "To'liqroq malumot
        bering." savoliga tanlovchi hech narsa topa olmay JIM qoldi
        (silent_on_unknown bilan), mijoz 16 daqiqa javobsiz kutib qoldi
        va shifokorning o'zi qo'lda javob yozishga majbur bo'ldi. Bu
        qoida ilgari eski (LLM erkin yozadigan) yo'lda kb_extra_md orqali
        ishlagan, tanlovchiga o'tishda tushib qolgan edi."""
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = self.sel().answer(account, "To'liqroq malumot bering.")
        self.assertIsNotNone(answer)
        self.assertFalse(silent)
        self.assertIn("Straumann", answer)
        self.assertIn("turlar", reason.lower())

    def test_vague_info_request_does_not_leak_price(self):
        """Qoida narxni DARHOL bermaslikni, faqat tur nomlarini sanab,
        aniqlashtirishni so'rashni talab qiladi (admin aniq tasdiqladi:
        "narxi bilan chiqsin demayapman")."""
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = self.sel().answer(account, "Batafsil malumot bering")
        self.assertNotIn("$", answer)

    def test_vague_info_request_each_type_on_own_line(self):
        """Admin real Instagram ko'rinishida tasdiqladi: har bir tur o'z
        qatorida, chiziqchasiz, narxsiz — bu format to'g'ri."""
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = self.sel().answer(account, "Batafsil malumot bering")
        self.assertIn("Straumann", answer)
        self.assertNotIn("- Implant", answer)

    def test_price_question_with_vague_wording_still_shows_price(self):
        """"Batafsil" so'zi narx so'rash bilan birga kelsa (masalan "narxi
        haqida batafsil ayting"), narx niyati ustun bo'lishi kerak —
        umumiy-savol qoidasi narx so'rovini yashirib qo'ymasligi uchun."""
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = self.sel().answer(account, "Implant narxi haqida batafsil ayting")
        self.assertIn("$", answer)

    def test_appointment_second_step_asks_name_and_phone(self):
        """REGRESSIYA: tirik sinovda qabulga yozilish oqimining 2-qadami
        yo'q edi — mijoz "Ertaga 8:00 ga" deb vaqtni aytganda tizim
        "aniq javob bera olmadim" matnini yuborib qo'ygan. Biz vaqtni
        so'ragan bo'lsak, keyingi xabarda ism va telefon so'ralishi kerak."""
        account = db.get_ig_account(self.account_id)
        history = [
            {"sender_type": "customer", "text": "Qachon borsam boladi"},
            {"sender_type": "operator", "text": self.kb_selector.APPOINTMENT_ASK},
        ]
        for text in ("Ertaga 8:00 ga", "Dushanba kuni", "bugun kechqurun"):
            answer, reason, silent = self.sel().answer(account, text, history)
            self.assertEqual(self.kb_selector.APPOINTMENT_DETAILS, answer, text)
            self.assertIn("ism va telefon", reason)

    def test_appointment_second_step_not_triggered_for_new_question(self):
        """Mijoz vaqt o'rniga YANGI savol yozsa, u odatdagi yo'ldan o'tishi
        kerak — ism/telefon so'rab qo'yilmasligi kerak."""
        account = db.get_ig_account(self.account_id)
        history = [{"sender_type": "operator", "text": self.kb_selector.APPOINTMENT_ASK}]
        s = self.sel()
        manzil = next(f for f in s.facts if f["label"] == "Manzil")
        # Savol odatdagi yo'ldan o'tib tanlovchiga borishi kerak — model
        # o'rniga mock qo'yamiz, shunda haqiqiy natija tekshiriladi.
        with patch("llm.chat_json", return_value={"fakt": manzil["id"]}):
            answer, reason, silent = s.answer(account, "Manzilingiz qayerda joylashgan?", history)
        self.assertEqual(manzil["answer"], answer)
        self.assertNotEqual(self.kb_selector.APPOINTMENT_DETAILS, answer)

    def test_appointment_second_step_skipped_when_phone_given(self):
        """Mijoz vaqt bilan birga raqamini ham yozsa, qayta so'ralmaydi —
        bu holat app.py'ning qo'ng'iroq yo'li orqali hal qilinadi."""
        account = db.get_ig_account(self.account_id)
        history = [{"sender_type": "operator", "text": self.kb_selector.APPOINTMENT_ASK}]
        # Raqam borligi uchun bu qadam o'tkazib yuboriladi va savol modelga
        # boradi — testda LLM kaliti yo'q, shuning uchun LLMError kutiladi
        # (ya'ni ism/telefon matni QAYTARILMAYDI).
        import llm  # noqa: PLC0415
        with self.assertRaises(llm.LLMError):
            self.sel().answer(account, "Ertaga 8:00 ga, Aziz Karimov 998901234567", history)

    def test_foreign_topic_no_longer_blocks_non_price_question(self):
        """REGRESSIYA: "bazada yo'q mavzu" qoidasi BARCHA savollarni
        to'xtatardi va oddiy o'zbekcha so'z shakllari ("borsam", "korikka")
        bazada uchramasligi uchun o'rinli savollar ham rad etilgan edi.
        Endi u faqat umumiy narx ro'yxati yo'lini qo'riqlaydi."""
        s = self.sel()
        self.assertTrue(s.is_foreign_topic("Okulist konsultatsiyasi qancha turadi?"))
        # narx so'ralmagan savol bu qoida bilan to'xtatilmaydi — tanlovchi
        # va ishonchlilik darvozasi o'zi xavfsiz ravishda hal qiladi
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = s.answer(account, "Korikka qachon borsam boladi?")
        self.assertIsNotNone(answer)
        self.assertNotIn("mavzusi emas", reason)

    def test_long_price_list_not_sent_as_one_message(self):
        """REGRESSIYA: 72 xizmatli akkauntda butun narx ro'yxati yuborilib,
        Instagram uni rad etgan: "(#100) Length of param message[text] must
        be less than or equal to 2000". Yarim ro'yxat ham yuborilmasligi
        kerak — aniqlashtirish so'raladi."""
        for i in range(90):
            self.service(f"Juda uzun nomli tekshiruv xizmati raqami {i}", price="150 000 so'm")
        s = self.sel()
        self.assertGreater(len(s.price_block), self.kb_selector.MAX_MESSAGE_CHARS)
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = s.answer(account, "Narxlaringiz qancha?")
        self.assertEqual(self.kb_selector.PRICE_TOO_MANY, answer)
        self.assertLessEqual(len(answer), self.kb_selector.MAX_MESSAGE_CHARS)

    def test_short_price_list_still_sent(self):
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = self.sel().answer(account, "Narxlaringiz qancha?")
        self.assertIn("700 $", answer)

    def test_long_type_list_not_sent_as_one_message(self):
        """REGRESSIYA: Shox Hospital'ni (72 xizmat) yangi dvigatelga o'tkazishdan
        OLDIN sinovda topilgan — price_block uchun uzunlik tekshiruvi bor edi,
        lekin "umumiy/mavzusiz savol" ro'yxati (type_names) uchun YO'Q edi.
        Ko'p xizmatli akkauntda bu ro'yxat ham 2000 belgidan oshib, Instagram
        tomonidan rad etilib qolardi."""
        for i in range(90):
            self.service(f"Juda uzun nomli tekshiruv xizmati raqami {i}", price="150 000 so'm")
        s = self.sel()
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = s.answer(account, "Toliqroq malumot bering")
        self.assertEqual(self.kb_selector.TYPE_LIST_TOO_MANY, answer)
        self.assertLessEqual(len(answer), self.kb_selector.MAX_MESSAGE_CHARS)

    def test_unknown_verb_form_does_not_block_known_topic(self):
        """REGRESSIYA: "bitta notanish so'z bo'lsa to'xtatamiz" qoidasi juda
        qattiq edi — "Diabetga implant qoysa boladimi?" savolidagi "qoysa"
        fe'l shakli bazada uchramaganligi uchun, bazada AYNAN javobi bor
        savol ham to'xtab qolgan edi. Mavzu so'zi tanish bo'lsa, notanish
        fe'l shakllari xalal bermasligi kerak."""
        s = self.sel()
        self.assertFalse(s.is_foreign_topic("Diabetga implant qoysa boladimi?"))
        self.assertIn("qoysa", s.unknown_words("Diabetga implant qoysa boladimi?"))

    def test_foreign_topic_detected_when_no_known_word(self):
        s = self.sel()
        self.assertTrue(s.is_foreign_topic("Okulist konsultatsiyasi qancha turadi?"))
        self.assertTrue(s.is_foreign_topic("Mashina qoyadigan joy bormi?"))

    def test_weak_boladimi_alone_does_not_escalate(self):
        """REGRESSIYA: "boladimi" juda keng so'z — u shaxsiy tibbiy holat
        belgisi sifatida ishlatilganda, bazada javobi BOR savol ham
        ("Men uzoqdaman, kelolmasam boladimi?") operatorga ketib qolgan edi."""
        s = self.sel()
        self.assertNotIn("boladimi", self.kb_selector._SUITABILITY_ROOTS)
        self.assertNotIn("boladimi", self.kb_selector._SUITABILITY_PHRASES)


class IntakeFlowTests(SelectorEngineTests):
    """Akkauntga xos ko'p bosqichli oqim (account["intake_flows"]):
    dr_muhammadaliy uchun "Ha, implant qo'ydirmoqchiman" -> "Nechta
    tishingiz yo'q?" -> "Qachonga implant qo'ydirishni reja qilyapsiz?"
    -> ism/telefon so'rash. Kodda soha so'zi yo'q — hammasi JSON orqali,
    shuning uchun bu testlar ham faqat FIKTIV trigger/savol matnlaridan
    foydalanadi."""

    STEP1 = "Nechta tishingiz yo'q?"
    STEP2 = "Qachonga implant qo'ydirishni reja qilyapsiz?"

    def set_flow(self):
        db.set_account_intake_flows(self.account_id, [
            {"trigger": ["ha implant qoydirmoqchiman", "implant qoydirmoqchiman"],
             "steps": [self.STEP1, self.STEP2]},
        ])

    def test_trigger_asks_first_step(self):
        self.set_flow()
        account = db.get_ig_account(self.account_id)
        answer, reason, silent = self.sel().answer(account, "Ha, implant qo'ydirmoqchiman")
        self.assertEqual(self.STEP1, answer)
        self.assertIn("maxsus oqim boshlandi", reason)

    def test_after_first_step_asks_second_step(self):
        self.set_flow()
        account = db.get_ig_account(self.account_id)
        history = [{"sender_type": "operator", "text": self.STEP1}]
        answer, reason, silent = self.sel().answer(account, "2 ta tishim yo'q", history)
        self.assertEqual(self.STEP2, answer)

    def test_after_second_step_asks_name_and_phone(self):
        self.set_flow()
        account = db.get_ig_account(self.account_id)
        history = [
            {"sender_type": "customer", "text": "2 ta tishim yo'q"},
            {"sender_type": "operator", "text": self.STEP2},
        ]
        answer, reason, silent = self.sel().answer(account, "Keyingi oyga rejalashtiryapman", history)
        self.assertEqual(self.kb_selector.APPOINTMENT_DETAILS, answer)
        self.assertIn("ism va telefon", reason)

    def test_flow_does_not_affect_other_accounts(self):
        """Bitta akkauntga qo'shilgan oqim BOSHQA akkauntda ishlamasligi
        kerak — bu ma'lumot darajasida sozlanadi, shuning uchun har bir
        akkaunt o'z account["intake_flows"]'ini o'qiydi."""
        self.set_flow()
        other = db.seed_ig_account("Boshqa klinika", "other-ig-id", "other-token")
        other_account = db.get_ig_account(other)
        answer, reason, silent = self.kb_selector.AccountSelector(other).answer(
            other_account, "Ha, implant qo'ydirmoqchiman"
        )
        self.assertNotEqual(self.STEP1, answer)
        self.assertEqual("tanlovchi: akkauntda fakt yo'q", reason)

    def test_no_flow_configured_is_noop(self):
        """intake_flows bo'sh bo'lsa, trigger matni oddiy savol sifatida
        odatdagi yo'ldan (tanlovchi modeliga) o'tishi kerak — qotib
        qolgan STEP1 matni qaytarilmasligi kerak. Testda LLM kaliti yo'q,
        shuning uchun model yo'liga tushgani LLMError bilan tasdiqlanadi."""
        account = db.get_ig_account(self.account_id)
        import llm  # noqa: PLC0415
        with self.assertRaises(llm.LLMError):
            self.sel().answer(account, "Ha, implant qo'ydirmoqchiman")

    def test_phone_number_reply_skips_flow_continuation(self):
        """Mijoz birinchi savolga javob o'rniga to'g'ridan-to'g'ri telefon
        raqami yozsa, oqim davom etmaydi — app.py'ning qo'ng'iroq yo'li
        ishlaydi (qabulga yozilish oqimidagi bir xil qoida)."""
        self.set_flow()
        account = db.get_ig_account(self.account_id)
        history = [{"sender_type": "operator", "text": self.STEP1}]
        import llm  # noqa: PLC0415
        with self.assertRaises(llm.LLMError):
            self.sel().answer(account, "998901234567", history)


class EchoDedupTests(KbMatchingTestCase):
    """REGRESSIYA (JIDDIY, real production'da chiqqan): AI/operator panel
    orqali yuborilgan xabar Instagram'dan "echo" bo'lib qaytganda, EKRANDA
    IKKINCHI MARTA, xuddi operator Instagram ilovasidan qo'lda yozgandek
    ko'rinib qolgan edi (screenshot orqali bildirilgan). Sabab: Instagram
    sinxron yuborish javobidagi xabar ID'si va webhook-echo ID'si BUTUNLAY
    BOSHQA formatda — ID bo'yicha solishtirish hech qachon mos kelmaydi.
    Endi matn+vaqt bo'yicha tekshiriladi (db.recent_own_message_matches)."""

    def setUp(self):
        super().setUp()
        self.conv_id = db.create_conversation("dm", "customer123", self.account_id)

    def test_recent_own_message_detected_as_duplicate(self):
        db.add_message(self.conv_id, "operator", "Narxi 200 $.", operator_name="AI yordamchisi")
        self.assertTrue(db.recent_own_message_matches(self.conv_id, "Narxi 200 $."))

    def test_different_text_not_matched(self):
        db.add_message(self.conv_id, "operator", "Narxi 200 $.", operator_name="AI yordamchisi")
        self.assertFalse(db.recent_own_message_matches(self.conv_id, "Boshqa matn."))

    def test_old_own_message_not_matched(self):
        """30 soniyadan eski xabar endi "hozirgi echo" deb hisoblanmaydi —
        bu holda haqiqatan operator Instagram ilovasidan YANGI, boshqa
        vaqtda bir xil matn yozgan bo'lishi mumkin."""
        old_time = (db.datetime.now(db.timezone.utc) - db.timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        db.add_message(self.conv_id, "operator", "Narxi 200 $.", sent_at=old_time, operator_name="AI yordamchisi")
        self.assertFalse(db.recent_own_message_matches(self.conv_id, "Narxi 200 $."))

    def test_customer_message_not_counted_as_own(self):
        db.add_message(self.conv_id, "customer", "Narxi 200 $.")
        self.assertFalse(db.recent_own_message_matches(self.conv_id, "Narxi 200 $."))


class ReplyToCommentsSettingTests(KbMatchingTestCase):
    """REGRESSIYA (real production, dr_muhammadaliy, skrinshot orqali
    bildirilgan): post ostidagi IZOH (masalan "rahmat, men ham implant
    qo'ydirganman") savol emas, lekin AI buni savol deb tutib, aloqasiz
    tayyor javob yuborib yuborgan. Akkaunt darajasida izohlarga javobni
    o'chirish imkoniyati qo'shildi — standart YOQILGAN (eski xatti-harakat
    saqlanadi)."""

    def test_default_is_enabled(self):
        account = db.get_ig_account(self.account_id)
        self.assertEqual(1, account["reply_to_comments"])

    def test_can_be_disabled_and_persists(self):
        db.set_ig_account_reply_to_comments(self.account_id, False)
        account = db.get_ig_account(self.account_id)
        self.assertEqual(0, account["reply_to_comments"])

    def test_disabling_comments_does_not_affect_other_accounts(self):
        other = db.seed_ig_account("Boshqa klinika", "other-ig-id", "other-token")
        db.set_ig_account_reply_to_comments(self.account_id, False)
        other_account = db.get_ig_account(other)
        self.assertEqual(1, other_account["reply_to_comments"])


class AutoLearnFactTests(KbMatchingTestCase):
    """Foydalanuvchi so'rovi: "avtomat bo'lishi kerak, operator aralashishi
    kerak emas" — AI javob berolmagan savolga operator qo'lda javob
    yozsa, shu savol-javob juftligi admin tasdig'isiz, AVTOMATIK yangi
    kb_fact sifatida saqlanadi."""

    def setUp(self):
        super().setUp()
        self.conv_id = db.create_conversation("dm", "customer123", self.account_id)

    def log_question(self, text="3D rentgen bor-yoqligini bilmoqchiman"):
        msg_id = db.add_message(self.conv_id, "customer", text)
        db.log_unanswered_question(self.account_id, self.conv_id, msg_id, text)
        return text

    def test_substantial_reply_creates_new_fact(self):
        question = self.log_question()
        fact_id = db.auto_learn_fact_from_reply(
            self.account_id, self.conv_id, "Hozir bizda 3D rentgen yoq, lekin yaqin atrofda bor."
        )
        self.assertIsNotNone(fact_id)
        fact = next(f for f in db.list_kb_facts(self.account_id) if f["id"] == fact_id)
        self.assertEqual("Hozir bizda 3D rentgen yoq, lekin yaqin atrofda bor.", fact["answer"])
        # yangi fakt ENDI shunga o'xshash kelajakdagi savolga mos kelishi kerak
        match = db.match_kb_fact("3D rentgeningiz bor-yoqligini aytib yuboring", self.account_id)
        self.assertIsNotNone(match)
        self.assertEqual(fact_id, match["id"])

    def test_regression_synonym_verb_in_future_question_still_matches(self):
        # Asl xato (production'da to'g'ridan-to'g'ri tekshirilgan): savol
        # "Garov pulini qaytarib BERASIZLARMI?" ("ber-" o'zagi), kelajakda
        # xuddi shu mavzu "Garov pulim qaytariLADIMI?" deb ("qaytar-"
        # o'zagi) SO'ZMA-SO'Z BOSHQACHA so'ralishi mumkin. Ilgari BARCHA
        # so'z (shu jumladan "berasizlarmi") bitta AND'langan iborada
        # talab qilinganda, bu ikkinchi savol UMUMAN mos kelmay qolgan edi.
        self.log_question("Garov pulini qaytarib berasizlarmi?")
        fact_id = db.auto_learn_fact_from_reply(
            self.account_id, self.conv_id,
            "Ha, agar davolanishdan voz kechsangiz, garov puli toliq qaytariladi.",
        )
        self.assertIsNotNone(fact_id)
        match = db.match_kb_fact("Garov pulim qaytariladimi?", self.account_id)
        self.assertIsNotNone(match)
        self.assertEqual(fact_id, match["id"])

    def test_resolves_the_unanswered_group(self):
        self.log_question("3D rentgen bor-yoqligini bilmoqchiman")
        db.auto_learn_fact_from_reply(self.account_id, self.conv_id, "Hozir bizda 3D rentgen yoq.")
        unresolved = db.list_unanswered_questions(self.account_id, include_resolved=False)
        self.assertEqual(0, len(unresolved))

    def test_short_reply_does_not_create_fact(self):
        # REGRESSIYA xavfi: "ha", "mayli" kabi juda qisqa javoblar umumiy
        # fakt sifatida qayta ishlatish uchun juda kontekstga bog'liq.
        self.log_question()
        fact_id = db.auto_learn_fact_from_reply(self.account_id, self.conv_id, "Ha, mayli.")
        self.assertIsNone(fact_id)
        self.assertEqual(0, len(db.list_kb_facts(self.account_id)))

    def test_reply_ending_in_question_does_not_create_fact(self):
        # Operator hali ANIQLASHTIRMOQCHI — bu yakuniy javob emas.
        self.log_question()
        fact_id = db.auto_learn_fact_from_reply(
            self.account_id, self.conv_id, "Qaysi filialimiz haqida so'rayapsiz?"
        )
        self.assertIsNone(fact_id)

    def test_no_pending_question_learns_nothing(self):
        fact_id = db.auto_learn_fact_from_reply(self.account_id, self.conv_id, "Yaxshi, albatta yordam beramiz.")
        self.assertIsNone(fact_id)

    def test_does_not_double_learn_same_question(self):
        self.log_question()
        first = db.auto_learn_fact_from_reply(self.account_id, self.conv_id, "Hozir bizda 3D rentgen yoq.")
        self.assertIsNotNone(first)
        second = db.auto_learn_fact_from_reply(self.account_id, self.conv_id, "Yana boshqa gap bormi, aytavering.")
        self.assertIsNone(second)
        self.assertEqual(1, len(db.list_kb_facts(self.account_id)))

    def test_other_account_unaffected(self):
        other = db.seed_ig_account("Boshqa klinika", "other-ig-id", "other-token")
        other_conv = db.create_conversation("dm", "other_customer", other)
        self.log_question()
        fact_id = db.auto_learn_fact_from_reply(other, other_conv, "Bu akkauntga tegishli emas edi.")
        self.assertIsNone(fact_id)
        self.assertEqual(0, len(db.list_kb_facts(other)))


class LlmRetryAndChainTests(unittest.TestCase):
    """llm.py — qayta urinish va zahira model zanjiri. Tarmoqqa chiqmaydi
    (requests.post mock qilinadi), shuning uchun tez va bepul ishlaydi.

    Bu testlar real o'lchovda chiqgan muammolarga asoslangan: bepul tarifli
    provider 14 chaqiruvdan 5 tasida "provider capacity is exhausted" (429)
    qaytargan, "o'ylovchi" modellar esa token chegarasi kichik bo'lsa
    BO'SH javob bergan.
    """

    def setUp(self):
        import llm  # noqa: PLC0415
        self.llm = llm
        self._sleep = patch("llm.time.sleep", lambda *_: None)
        self._sleep.start()
        os.environ["LLM_API_KEY"] = "test-key"
        os.environ["LLM_BASE_URL"] = "https://primary.example/v1"

    def tearDown(self):
        self._sleep.stop()
        os.environ.pop("LLM_API_KEY", None)
        os.environ.pop("LLM_BASE_URL", None)

    @staticmethod
    def _resp(status, payload=None, text=""):
        r = MagicMock()
        r.status_code = status
        r.text = text or json.dumps(payload or {})
        r.json.return_value = payload or {}
        return r

    @classmethod
    def _ok(cls, content):
        return cls._resp(200, {"choices": [{"message": {"content": content}}]})

    @classmethod
    def _busy(cls):
        return cls._resp(429, {"error": {"message": "provider capacity is exhausted"}})

    def test_retries_on_429_then_succeeds(self):
        calls = [self._busy(), self._busy(), self._ok('{"fakt": 46}')]
        with patch("llm.requests.post", side_effect=calls) as post:
            out = self.llm.chat_json("s", "u")
        self.assertEqual({"fakt": 46}, out)
        self.assertEqual(3, post.call_count)

    def test_gives_up_after_retries(self):
        with patch("llm.requests.post", return_value=self._busy()) as post:
            with self.assertRaises(self.llm.LLMError):
                self.llm.chat_json("s", "u")
        # 1 asosiy urinish + 3 qayta urinish
        self.assertEqual(4, post.call_count)

    def test_permanent_error_not_retried(self):
        """402 (balans yo'q) yoki 401 (kalit xato) — qayta urinishdan foyda yo'q."""
        with patch("llm.requests.post", return_value=self._resp(402, {"error": {"message": "insufficient credits"}})) as post:
            with self.assertRaises(self.llm.LLMError):
                self.llm.chat_json("s", "u")
        self.assertEqual(1, post.call_count)

    def test_empty_content_raises_clear_error(self):
        """REGRESSIYA: "o'ylovchi" model butun token chegarasini ichki
        fikrlashga sarflab, content'ni bo'sh qoldirgan — eski kod buni
        tushunarsiz "JSON o'qib bo'lmadi:" xatosiga aylantirardi."""
        with patch("llm.requests.post", return_value=self._ok("")):
            with self.assertRaises(self.llm.LLMError) as ctx:
                self.llm.chat_json("s", "u")
        self.assertIn("bo'sh javob", str(ctx.exception))

    def test_fallback_model_used_when_primary_fails(self):
        calls = [self._ok(""), self._ok('{"fakt": 50}')]
        with patch("llm.requests.post", side_effect=calls) as post:
            out = self.llm.chat_json("s", "u", model_override="asosiy", fallback_model="zahira")
        self.assertEqual({"fakt": 50}, out)
        self.assertEqual(2, post.call_count)
        self.assertEqual("asosiy", post.call_args_list[0].kwargs["json"]["model"])
        self.assertEqual("zahira", post.call_args_list[1].kwargs["json"]["model"])

    def test_fallback_not_called_when_primary_works(self):
        """Zanjir token sarfini oshirmasligi kerak — zahira model FAQAT
        asosiy ishlamaganda chaqiriladi."""
        with patch("llm.requests.post", return_value=self._ok('{"fakt": 41}')) as post:
            out = self.llm.chat_json("s", "u", model_override="asosiy", fallback_model="zahira")
        self.assertEqual({"fakt": 41}, out)
        self.assertEqual(1, post.call_count)

    def test_invalid_json_falls_back(self):
        calls = [self._ok("bu JSON emas"), self._ok('{"fakt": 52}')]
        with patch("llm.requests.post", side_effect=calls) as post:
            out = self.llm.chat_json("s", "u", model_override="asosiy", fallback_model="zahira")
        self.assertEqual({"fakt": 52}, out)
        self.assertEqual(2, post.call_count)

    def test_full_chain_tries_each_provider_in_order(self):
        """To'liq zanjir (candidates): har biri O'Z manzili/kaliti/modeli
        bilan BUTUNLAY BOSHQA provider bo'lishi mumkin (OpenAI -> Numes ->
        mahalliy Ollama kabi) — oldingisi ishlamasa keyingisi sinaladi."""
        # 429 (o'tkazib yuborilgan) emas, 402 (doimiy) ishlatiladi — aks
        # holda _post'ning o'z ichidagi 429-qayta-urinishi bitta bosqich
        # uchun qo'shimcha chaqiruv sarflab, hisobni chalkashtirib yuboradi.
        calls = [self._resp(402, {"error": {"message": "insufficient credits"}}), self._ok(""), self._ok('{"fakt": 51}')]
        candidates = [
            {"base_url": "https://a.example/v1", "api_key": "ka", "model": "model-a"},
            {"base_url": "https://b.example/v1", "api_key": "kb", "model": "model-b"},
            {"base_url": "https://c.example/v1", "api_key": "kc", "model": "model-c"},
        ]
        with patch("llm.requests.post", side_effect=calls) as post:
            out = self.llm.chat_json("s", "u", candidates=candidates)
        self.assertEqual({"fakt": 51}, out)
        self.assertEqual(3, post.call_count)
        urls = [c.args[0] for c in post.call_args_list]
        self.assertEqual(
            ["https://a.example/v1/chat/completions",
             "https://b.example/v1/chat/completions",
             "https://c.example/v1/chat/completions"],
            urls,
        )

    def test_chain_empty_fields_ignore_outer_overrides(self):
        """REGRESSIYA (deploydan oldin topilgan): birinchi bosqich bo'sh
        base_url/api_key bilan "global .env (OpenAI)" degan ma'noda
        ishlatilsa, tashqi api_key_override (masalan akkauntning Numes
        kaliti) unga sirpanib kirib, OpenAI manziliga Numes kaliti bilan
        murojaat qilib 401 bilan yiqilishi MUMKIN EMAS."""
        candidates = [{"base_url": "", "api_key": "", "model": "global-model"}]
        with patch("llm.requests.post", return_value=self._ok('{"fakt": 1}')) as post:
            self.llm.chat_json(
                "s", "u", candidates=candidates,
                api_key_override="numes-key-should-not-leak",
                base_url_override="https://numes.example/v1",
            )
        sent_key = post.call_args_list[0].kwargs["headers"]["Authorization"]
        self.assertNotIn("numes-key-should-not-leak", sent_key)
        self.assertEqual("https://primary.example/v1/chat/completions", post.call_args_list[0].args[0])

    def test_full_chain_stops_at_first_success(self):
        candidates = [
            {"base_url": "https://a.example/v1", "api_key": "ka", "model": "model-a"},
            {"base_url": "https://b.example/v1", "api_key": "kb", "model": "model-b"},
        ]
        with patch("llm.requests.post", return_value=self._ok('{"fakt": 1}')) as post:
            self.llm.chat_json("s", "u", candidates=candidates)
        self.assertEqual(1, post.call_count)

    def test_base_url_override_used(self):
        """Akkaunt bo'yicha boshqa provider — ilgari manzil faqat global
        .env'dan olinardi va bitta akkauntni ko'chirish imkonsiz edi."""
        with patch("llm.requests.post", return_value=self._ok('{"fakt": 1}')) as post:
            self.llm.chat_json("s", "u", base_url_override="https://boshqa.example/api/v1/")
        self.assertEqual(
            "https://boshqa.example/api/v1/chat/completions",
            post.call_args_list[0].args[0],
        )

    def test_global_base_url_when_no_override(self):
        with patch("llm.requests.post", return_value=self._ok('{"fakt": 1}')) as post:
            self.llm.chat_json("s", "u")
        self.assertEqual(
            "https://primary.example/v1/chat/completions",
            post.call_args_list[0].args[0],
        )


if __name__ == "__main__":
    unittest.main()
