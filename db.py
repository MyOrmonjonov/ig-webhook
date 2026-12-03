import difflib
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Serverda baza alohida papkada (volume) saqlanadi — WAL rejimi bazaning
# yonida `-wal`/`-shm` fayllarini ham yaratadi, shuning uchun bitta fayl emas,
# butun PAPKA ulanishi shart (aks holda konteyner o'chirilganda WAL'dagi
# so'nggi yozuvlar yo'qolishi mumkin edi).
DB_PATH = Path(os.environ.get("DB_PATH") or (Path(__file__).parent / "inbox.db"))


def now_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel TEXT NOT NULL,              -- 'comment' | 'dm' | 'story'
    customer_ig_id TEXT NOT NULL,
    post_ref TEXT,                      -- comment/story uchun: tegishli post yoki story ID (DM uchun NULL)
    status TEXT NOT NULL DEFAULT 'new', -- new | answered | closed
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    first_response_at TEXT,             -- birinchi operator javobi vaqti (FRT hisobi uchun)
    closed_at TEXT,                     -- yopilgan vaqti (TTR hisobi uchun)
    closed_by TEXT                      -- kim yopgani (operator nomi)
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
    sender_type TEXT NOT NULL,          -- 'customer' | 'operator'
    text TEXT NOT NULL,
    raw_id TEXT,                        -- IG comment_id yoki message_id
    sent_at TEXT NOT NULL DEFAULT (datetime('now')),
    operator_name TEXT                  -- sender_type='operator' bo'lsa, kim yozgani
);

CREATE TABLE IF NOT EXISTS customers (
    ig_id TEXT PRIMARY KEY,
    username TEXT,
    name TEXT,
    profile_pic TEXT,
    fetched_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS posts (
    media_id TEXT PRIMARY KEY,
    caption TEXT,
    thumbnail_url TEXT,
    permalink TEXT,
    fetched_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'operator', -- 'admin' | 'operator'
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS kb_facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL,             -- masalan "Ish vaqti" — admin panelda ko'rinadigan nom
    keywords TEXT NOT NULL,          -- vergul bilan ajratilgan kalit so'zlar, masalan "ish vaqti,qachon ochiq,soat necha"
    answer TEXT NOT NULL,            -- mijozga to'g'ridan-to'g'ri yuboriladigan tayyor javob
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS kb_services (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,              -- masalan "Kardiolog konsultatsiyasi"
    price TEXT NOT NULL,             -- masalan "300 000 so'm"
    description TEXT,                -- nima kiradi ichiga / qo'shimcha izoh
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS kb_doctors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,         -- ism-familiya
    schedule TEXT NOT NULL,          -- ish vaqti
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS ig_accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    label TEXT NOT NULL,              -- panelda ko'rsatiladigan nom, masalan "Shox Hospital"
    ig_business_id TEXT NOT NULL UNIQUE,
    access_token TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS ai_scores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id INTEGER NOT NULL UNIQUE REFERENCES messages(id),
    tone_score INTEGER,         -- 1-5
    completeness_score INTEGER, -- 1-5
    overall_score INTEGER,      -- 0-100
    flagged INTEGER NOT NULL DEFAULT 0,
    reasoning TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- MIJOZ xabarining ohangi. ai_scores OPERATOR javobini baholaydi, bu esa
-- aksincha — mijozning o'zi shikoyat qilyaptimi, klinikani yomonlayaptimi,
-- shuni belgilaydi. Rahbar "nechta norozi mijoz bor, kim, qachon yozgan"
-- degan savolga shu jadval orqali javob oladi.
CREATE TABLE IF NOT EXISTS customer_flags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id INTEGER NOT NULL UNIQUE REFERENCES messages(id),
    is_complaint INTEGER NOT NULL DEFAULT 0,
    sentiment TEXT,             -- 'positive' | 'neutral' | 'negative'
    severity INTEGER,           -- 1-5 (5 = eng jiddiy)
    category TEXT,              -- 'kutish vaqti', 'xizmat sifati', 'narx', ...
    reasoning TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_customer_flags_complaint ON customer_flags(is_complaint);
"""

DEFAULT_SLA_MINUTES = 15

# AI javob berishdan oldin operatorga beriladigan imkoniyat (soniya).
# 60 soniya — operator yangi xabarni ko'rib, yozishni boshlashiga yetadi,
# lekin mijozni ham uzoq kutdirmaydi. Paneldan o'zgartiriladi.
DEFAULT_AI_DELAY_SECONDS = 60


def get_setting(key: str, default: str | None = None) -> str | None:
    conn = get_conn()
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else default


def set_setting(key: str, value: str):
    conn = get_conn()
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
    conn.commit()
    conn.close()


def get_sla_minutes() -> int:
    return int(get_setting("sla_minutes", str(DEFAULT_SLA_MINUTES)))


def get_ai_delay_seconds() -> int:
    """AI javob berishdan oldin operatorga necha soniya imkon berishi.

    0 = darhol javob beradi. Bu kutish faqat operator AYNI PAYTDA javob
    yozayotgan holatni ushlash uchun — operator allaqachon javob yozgan
    suhbatlarda AI umuman qatnashmaydi (buni kutish emas, alohida qoida
    hal qiladi)."""
    return int(get_setting("ai_delay_seconds", str(DEFAULT_AI_DELAY_SECONDS)))


def set_ai_delay_seconds(seconds: int):
    set_setting("ai_delay_seconds", str(max(0, int(seconds))))


def get_sync_cutoff() -> str | None:
    """Statistikani 'nol'dan boshlash uchun belgilangan sana-vaqt (UTC,
    'YYYY-MM-DD HH:MM:SS'). Shundan OLDINGI komment/DM'lar sinxronlashda
    qayta import qilinmaydi — aks holda "Tarixni sinxronlash" tugmasi
    Instagram'dagi butun eski tarixni qaytadan tiklab qo'yaverardi."""
    return get_setting("sync_cutoff_at")


def set_sync_cutoff(ts: str | None):
    set_setting("sync_cutoff_at", ts or "")


def get_meta_blocked_until() -> str | None:
    """Instagram/Meta bizning ilovamizni vaqtincha bloklagan bo'lsa, qachongacha
    ekanini qaytaradi (UTC, 'YYYY-MM-DD HH:MM:SS'). Bloklanmagan bo'lsa None."""
    return get_setting("meta_blocked_until")


def set_meta_blocked_until(until: str | None):
    set_setting("meta_blocked_until", until or "")


def get_conn():
    # timeout — yozish uchun qulf band bo'lsa, darrov xato bermay kutadi.
    # Bu kerak, chunki AI javob/baholash fon oqimlari veb-so'rovlar bilan
    # bir vaqtda yozadi; aks holda "database is locked" xatosi chiqardi.
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    # WAL: o'qish va yozish bir-birini bloklamaydi (panel har 3-4 soniyada
    # so'rov yuboradi, shu payt webhook yozayotgan bo'lishi mumkin).
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


MIGRATIONS = [
    "ALTER TABLE conversations ADD COLUMN first_response_at TEXT",
    "ALTER TABLE conversations ADD COLUMN closed_at TEXT",
    "ALTER TABLE conversations ADD COLUMN closed_by TEXT",
    "ALTER TABLE messages ADD COLUMN operator_name TEXT",
    "ALTER TABLE conversations ADD COLUMN ig_account_id INTEGER",
    "ALTER TABLE ig_accounts ADD COLUMN ai_enabled INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE kb_facts ADD COLUMN ig_account_id INTEGER",
    "ALTER TABLE kb_services ADD COLUMN ig_account_id INTEGER",
    "ALTER TABLE kb_doctors ADD COLUMN ig_account_id INTEGER",
    # Xizmat nomining o'zi yetarli emas: mijoz "yurak doktori" deb yozsa,
    # "Kardiolog konsultatsiyasi" topilmaydi. Shuning uchun admin har bir
    # xizmatga o'z sinonimlarini yozib qo'yishi mumkin (kb_facts'dagi kabi).
    "ALTER TABLE kb_services ADD COLUMN keywords TEXT",
    "ALTER TABLE kb_doctors ADD COLUMN keywords TEXT",
    # Salomlashish va "javob topilmadi" matnlari ilgari kodga qattiq yozilgan
    # edi — telefon raqami o'zgarganda kodni tahrirlash kerak bo'lardi va har
    # bir akkaunt uchun bir xil matn ketardi. Endi paneldan boshqariladi.
    "ALTER TABLE ig_accounts ADD COLUMN greeting_reply TEXT",
    "ALTER TABLE ig_accounts ADD COLUMN fallback_reply TEXT",
    "ALTER TABLE ig_accounts ADD COLUMN price_unknown_reply TEXT",
    # Jadvallarga sig'maydigan erkin ma'lumot (filiallar, aksiyalar, to'lov
    # shartlari, tayyorgarlik qoidalari...). AI o'qiydigan bilim bazasining
    # oxiriga qo'shiladi. Markdown ko'rinishida, paneldan tahrirlanadi.
    "ALTER TABLE ig_accounts ADD COLUMN kb_extra_md TEXT",
    # AI savolga ishonchli javob topa olmay, mijozga qisqa raqamga qo'ng'iroq
    # qilishni aytgan holatni belgilaydi — operator buni darhol ko'rib, o'zi
    # javob yozishi kerak. Operator javob yozganda yoki suhbatni yopganda
    # tozalanadi (pastdagi clear_ai_escalated() orqali).
    "ALTER TABLE conversations ADD COLUMN ai_escalated INTEGER NOT NULL DEFAULT 0",
    # WhatsApp — xuddi shu akkauntning (bitta kasalxonaning) qo'shimcha
    # kanali. Bilim bazasi/AI sozlamalari Instagram bilan BIR XIL
    # ig_accounts qatorida saqlanadi — mijoz qaysi kanaldan yozishidan
    # qat'iy nazar, javob bir xil manbadan keladi.
    "ALTER TABLE ig_accounts ADD COLUMN whatsapp_phone_number_id TEXT",
    "ALTER TABLE ig_accounts ADD COLUMN whatsapp_access_token TEXT",
    # Mijoz faqat stiker/emoji yuborsa (masalan "🔥🔥🔥"), AI ataylab javob
    # bermaydi — bu savol emas. Lekin statistikada bunday suhbat "javobsiz"
    # deb hisoblanib, soxta SLA-buzilish ogohlantirishi chiqarardi. Shu
    # bayroq orqali bunday suhbatlar "javobsiz" hisobidan chiqarib tashlanadi.
    "ALTER TABLE conversations ADD COLUMN needs_response INTEGER NOT NULL DEFAULT 1",
]


def init_db():
    conn = get_conn()
    conn.executescript(SCHEMA)
    for stmt in MIGRATIONS:
        try:
            conn.execute(stmt)
        except sqlite3.OperationalError:
            pass  # ustun allaqachon bor — eski bazalarda ham ishlashi uchun
    # Eski (migratsiyadan oldingi) yozuvlar uchun first_response_at'ni orqaga to'ldirish.
    conn.execute(
        "UPDATE conversations SET first_response_at = ("
        "  SELECT MIN(sent_at) FROM messages WHERE conversation_id = conversations.id AND sender_type='operator'"
        ") WHERE first_response_at IS NULL AND EXISTS ("
        "  SELECT 1 FROM messages WHERE conversation_id = conversations.id AND sender_type='operator'"
        ")"
    )
    conn.commit()
    conn.close()


def list_kb_facts(ig_account_id: int):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM kb_facts WHERE ig_account_id=? ORDER BY id", (ig_account_id,)).fetchall()
    conn.close()
    return rows


def add_kb_fact(label: str, keywords: str, answer: str, ig_account_id: int) -> int:
    conn = get_conn()
    cur = conn.execute(
        "INSERT INTO kb_facts (label, keywords, answer, ig_account_id) VALUES (?, ?, ?, ?)",
        (label, keywords, answer, ig_account_id),
    )
    conn.commit()
    fact_id = cur.lastrowid
    conn.close()
    return fact_id


def update_kb_fact(fact_id: int, label: str, keywords: str, answer: str):
    conn = get_conn()
    conn.execute(
        "UPDATE kb_facts SET label=?, keywords=?, answer=? WHERE id=?", (label, keywords, answer, fact_id)
    )
    conn.commit()
    conn.close()


def delete_kb_fact(fact_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM kb_facts WHERE id=?", (fact_id,))
    conn.commit()
    conn.close()


def match_kb_fact(text: str, ig_account_id: int):
    """Mijoz xabari qaysidir faktning kalit so'zlaridan birini o'z ichiga olsa,
    o'sha faktni qaytaradi (LLM chaqirmasdan, zudlik bilan javob berish uchun).
    Faqat SHU akkauntga tegishli faktlar orasidan qidiradi."""
    conn = get_conn()
    facts = conn.execute("SELECT * FROM kb_facts WHERE ig_account_id=? ORDER BY id", (ig_account_id,)).fetchall()
    conn.close()
    text_words = _words(text)
    for fact in facts:
        keywords = [_norm(k.strip()) for k in fact["keywords"].split(",") if k.strip()]
        for kw in keywords:
            if _keyword_phrase_matches(kw, text_words):
                return fact
    return None


def list_kb_services(ig_account_id: int):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM kb_services WHERE ig_account_id=? ORDER BY id", (ig_account_id,)).fetchall()
    conn.close()
    return rows


def add_kb_service(name: str, price: str, description: str, ig_account_id: int, keywords: str = "") -> int:
    conn = get_conn()
    cur = conn.execute(
        "INSERT INTO kb_services (name, price, description, keywords, ig_account_id) VALUES (?, ?, ?, ?, ?)",
        (name, price, description, keywords, ig_account_id),
    )
    conn.commit()
    service_id = cur.lastrowid
    conn.close()
    return service_id


def update_kb_service(service_id: int, name: str, price: str, description: str, keywords: str = ""):
    conn = get_conn()
    conn.execute(
        "UPDATE kb_services SET name=?, price=?, description=?, keywords=? WHERE id=?",
        (name, price, description, keywords, service_id),
    )
    conn.commit()
    conn.close()


def delete_kb_service(service_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM kb_services WHERE id=?", (service_id,))
    conn.commit()
    conn.close()


# O'zbek lotin yozuvida apostrof bor (o', g', ko'z), lekin mijozlar uni
# ko'pincha yozmaydi ("koz shifokori") yoki boshqa belgi bilan yozadi
# (' ' ʻ `). Taqqoslashdan oldin barchasini olib tashlaymiz — shunda
# "ko'z" ham, "koz" ham bir xil ko'rinadi.
_APOSTROPHES = "'‘’ʻʼ`´"

# Mijozlarning katta qismi KIRILL yozuvida yozadi ("Ассалому алейкум",
# "детский врач"), kalit so'zlar esa lotinda. Transliteratsiya ikkalasini
# bir xil ko'rinishga keltiradi. Qo'shimcha foyda: ruscha tibbiy atamalar
# ham o'z-o'zidan mos keladi (педиатр -> pediatr, кардиолог -> kardiolog).
_CYR_TO_LAT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo",
    "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "x", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sh",
    "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya",
    # O'zbek kirillidagi maxsus harflar
    "ў": "o", "қ": "q", "ғ": "g", "ҳ": "h", "ъ": "",
}


def _norm(text: str) -> str:
    out = text.lower()
    for ch in _APOSTROPHES:
        out = out.replace(ch, "")
    if any(ch in _CYR_TO_LAT for ch in out):
        out = "".join(_CYR_TO_LAT.get(ch, ch) for ch in out)
    return out


def _words(text: str) -> set:
    # Oddiy so'z-ajratish, tinish belgilarini kesib tashlab. Butun-so'z
    # tekshiruvi uchun ishlatiladi — masalan "terapiya" so'zi "lazeroterapiya"
    # degan BOSHQA so'zning ichiga tasodifan "mos kelib qolmasligi" uchun
    # (oddiy substring tekshiruvi buni xato moslashtirib yuborardi).
    return {w.strip(".,!?\"()") for w in _norm(text).split()}


def _keyword_phrase_matches(kw: str, text_words: set) -> bool:
    """Admin kiritgan kalit so'z (bitta yoki bir nechta so'zli) mijoz matnida
    bormi — har bir so'z UCHUN ALOHIDA, chegara-xabardor tekshiriladi
    (_stem_match orqali), oddiy substring EMAS.

    MUHIM: bu funksiya yaratilishidan oldin har uchta joy (kb_facts,
    kb_services, kb_doctors) birinchi navbatda `kw in normalized` — ya'ni
    ichma-ich substring — tekshiruvini ishlatardi. Bitta so'zli kalit
    so'zlar uchun bu real production xatolariga olib kelgan edi: "yo'nalish"
    "yo'nalishida" ichida, "klinika" "poliklinika" ichida, "pul" "ko'pul..."
    kabi so'zlar ichida tasodifan topilib, butunlay aloqasiz xabarlarga
    (masalan SMM-spam) noto'g'ri javob chiqarib yuborgan. Har safar bitta
    aniq kalit so'zni torroq qilib (ma'lumot darajasida) tuzatilgan, lekin
    o'zak sabab — kodning o'zi — tegilmagan edi, shuning uchun admin
    kelajakda yana qisqa/bitta so'zli kalit so'z qo'shsa, xato qaytishi
    muqarrar edi. Endi BARCHA kalit so'zlar shu bir xil, so'z-chegarali
    yo'l orqali tekshiriladi — substring yonma-yo'li butunlay olib
    tashlandi."""
    words = kw.split()
    return bool(words) and all(_stem_match(w, text_words) for w in words)


def _stem_match(kw_word: str, text_words) -> bool:
    """O'zbekcha qo'shimchalarni kechiradigan so'z taqqoslash.

    "vaqti" va "vaqtlari" — bir xil o'zak ("vaqt"), lekin oddiy taqqoslashda
    mos kelmaydi. Shuning uchun so'zlarning boshi (o'zagi) solishtiriladi.
    Qisqa so'zlar (3 harfdan kam o'zak) tasodifan mos kelib qolmasligi uchun
    ular to'liq tengligi talab qilinadi.

    O'zak uzunligi SO'Z UZUNLIGIGA moslashtiriladi (kamida 4 harf, lekin
    uzun so'zlar uchun ko'proq). Qattiq 4 harf yetarli emas edi: "telefon"
    (7 harf) so'zining o'zagi ham "tele" bo'lib chiqib, butunlay boshqa
    so'z "telegram" bilan tasodifan mos kelib qolgan edi — ikkisi ham
    "tele" bilan boshlanadi, lekin bir-biriga aloqasi yo'q.
    """
    if kw_word in text_words:
        return True
    if len(kw_word) < 4:
        return False
    stem_len = max(4, round(len(kw_word) * 0.7))
    stem = kw_word[:stem_len]
    return any(len(tw) >= stem_len and tw.startswith(stem) for tw in text_words)


# Kundalik so'zlar. Bular xizmat yoki shifokor nomi ichida uchrashi mumkin,
# lekin O'ZI bilan hech narsani aniqlamaydi. Masalan "Reanimatsiya o'rni
# (24 soat)" nomidagi "soat" — mijoz "ertaga soat nechiga borsam" deb
# so'raganda shu xizmatga mos kelib, reanimatsiya narxi chiqib ketgan edi.
# Shu sababli bu so'zlar moslashtirishda umuman hisobga olinmaydi.
_GENERIC_WORDS = {
    "soat", "soatda", "soatlar", "vaqt", "vaqti", "vaqtda", "kun", "kuni", "kunlari",
    "hafta", "haftada", "oyda", "yili", "ertaga", "bugun", "kecha", "kechqurun",
    "narx", "narxi", "narxlar", "qancha", "qanchadan", "pul", "summa",
    "bola", "bolalar", "katta", "kichik", "yangi", "eski", "umumiy", "oddiy",
    "ish", "ishlar", "joy", "joyi", "orni", "turi", "turlari", "xizmat", "xizmatlar",
    "kerak", "mumkin", "boladi", "bormi", "yoki", "uchun", "bilan", "haqida",
    "murojaat", "murojat", "qilsam", "qilish", "yozilish", "yozilsam", "keldim",
    "iltimos", "rahmat", "salom", "yaxshi", "yomon", "mavjud", "bor", "yoq",
}


def _is_identifying(word: str, min_len: int) -> bool:
    """So'z biror narsani ANIQLAY oladimi — ya'ni u yetarlicha o'ziga xosmi."""
    return len(word) >= min_len and word not in _GENERIC_WORDS


def _name_words(name: str) -> list:
    """Xizmat/shifokor nomini so'zlarga ajratadi, tinish belgilarini kesib
    tashlab (vergul, qavs). Bo'lmasa, "Kardiolog, UZI shifokori" degan
    yozuvdagi "kardiolog," (vergul yopishgan) boshqa joydagi vergulsiz
    "kardiolog" so'zidan BOSHQA token deb hisoblanib, soni noto'g'ri
    sanaladi — natijada umumiy (noyob bo'lmagan) so'z "yagona" deb xato
    aniqlanib qoladi.

    QAVS ICHIDAGI matn butunlay tashlab yuboriladi. Masalan "Konsultatsiya
    — Birlamchi konsultatsiya (terapevt, kardiolog, ..., travmatolog, ...)"
    degan XIZMAT nomida qavs ichidagi har bir mutaxassislik so'zi faqat
    "shu yerda ham bor" degan izoh, ASL nom emas. "travmatolog" so'zi
    tasodifan boshqa hech bir xizmat nomida uchramasa (noyob bo'lib
    qolsa), "Travmatolog bormi?" (bor-yo'qligini so'ragan, NARX emas)
    degan savol ham shu umumiy konsultatsiya-narxi xizmatiga mos kelib,
    noto'g'ri (narx) javob berib yuborgan edi. Qavsni butunlay tashlab
    yuborish bu xato sinfini tag-tugi bilan yo'q qiladi."""
    without_parens = re.sub(r"\([^)]*\)", " ", name)
    return [w.strip(".,!?\"'()") for w in _norm(without_parens).split()]


def _fuzzy_close(a: str, b: str, cutoff: float) -> bool:
    """Ikki so'z "imlo xatosi" darajasida yaqinmi?

    Oddiy difflib nisbati O'ZBEKCHA QO'SHIMCHALARNI imlo xatosi bilan
    adashtirib yuboradi: "yunusov"/"yunusova" (ayol-erkak ismi farqi),
    "mamatov"/"mamatova", "jarroh"/"jarrohi", "umurtqa"/"umurtqasi",
    "moddasi"/"moddasiz" — bularning hammasi 0.85-0.93 nisbatga ega,
    lekin BUTUNLAY BOSHQA odam/tushunchani bildiradi, imlo xatosi emas.
    Bitta so'z ikkinchisining boshidan boshlanib, oxiriga faqat qisqa
    qo'shimcha qo'shilgan bo'lsa (prefiks munosabati) — bu qo'shimcha
    farqi, imlo xatosi emas, shuning uchun mos deb hisoblanmaydi.
    """
    if a == b:
        return True
    if len(a) >= 4 and len(b) >= 4 and (a.startswith(b) or b.startswith(a)):
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= cutoff


def _words_match(name_words, text_words, min_len: int = 5) -> bool:
    """Nom so'zlari mijoz matnida uchraydimi — tasodifiy mos kelishdan himoyalangan.

    Avval bu funksiya har qanday so'zni, hatto imlo xatosi bilan ham (0.85)
    mos deb hisoblardi. Amalda bu xato javoblarga olib keldi:
      - mijoz "murojat" deb yozgan -> shifokor ismi "Munojat" (0.857) chiqdi;
      - mijoz "soat nechiga" deb so'ragan -> "Reanimatsiya o'rni (24 soat)" chiqdi.

    Shuning uchun endi uch qavat himoya bor:
      1) kundalik so'zlar (_GENERIC_WORDS) va juda qisqa so'zlar tashlanadi;
      2) BITTA so'z bo'yicha mos kelish uchun imlo deyarli aniq bo'lishi kerak
         (0.92) — "kariolog"/"kardiolog" (0.94) o'tadi, "murojat"/"munojat"
         (0.857) o'tmaydi — VA bu tekshiruv faqat HAQIQATDA bitta aniqlovchi
         so'z qolganda ishlaydi (boshqa aniqlovchi so'zlar borligida bittasi
         tasodifan mos kelib qolishi yetarli emas);
      3) IKKI va undan ortiq so'z mos kelsa, imlo erkinroq (0.85) — chunki
         ikkita so'zning bir vaqtda tasodifan mos kelishi deyarli imkonsiz.

    Topa olmaslik — xato javob berishdan ko'ra xavfsizroq: bunday holatda
    savol AI'ning bilim bazasi orqali javoblanadi yoki operatorga qoladi.
    """
    candidates = [w for w in name_words if _is_identifying(w, min_len)]
    if not candidates:
        return False

    exact = sum(1 for w in candidates if w in text_words)
    if exact >= 2:
        return True

    def is_close(nw):
        return nw in text_words or any(_fuzzy_close(nw, tw, 0.85) for tw in text_words)

    close = sum(1 for nw in candidates if is_close(nw))
    if close >= 2:
        return True

    # Bitta so'z qolganda — faqat aniq yoki deyarli aniq yozilgan bo'lsa,
    # VA faqat haqiqatan bitta aniqlovchi so'z bo'lsa (boshqalari bor-yo'qligi
    # muhim emas degani emas — ular hisobga olinmay qolib ketmasligi kerak).
    if exact == 1:
        return True
    if len(candidates) == 1:
        nw = candidates[0]
        if any(_fuzzy_close(nw, tw, 0.92) for tw in text_words):
            return True
    return False


def match_kb_service(text: str, ig_account_id: int):
    text_words = _words(text)
    conn = get_conn()
    services = conn.execute(
        "SELECT * FROM kb_services WHERE ig_account_id=? ORDER BY id", (ig_account_id,)
    ).fetchall()
    conn.close()

    # Bir nechta xizmat nomida uchraydigan so'zlar ("konsultatsiyasi", "uzi",
    # "tahlili") AJRATUVCHI emas — ular bo'yicha moslashtirilsa, mijoz "konsultatsiya
    # narxi qancha" deganda tasodifan BIRINCHI konsultatsiya chiqib ketardi.
    # Shuning uchun faqat bitta xizmatda uchraydigan so'zlar hisobga olinadi.
    word_counts = {}
    for s in services:
        for w in set(_name_words(s["name"])):
            if _is_identifying(w, 4):
                word_counts[w] = word_counts.get(w, 0) + 1

    for service in services:
        # 1) Admin yozgan sinonimlar ("yurak, yurak doktori, kardiolog") —
        #    bular ko'p so'zli bo'lishi mumkin, shuning uchun to'liq matndan
        #    qidiriladi.
        for kw in (service["keywords"] or "").split(","):
            kw = _norm(kw.strip())
            if kw and _keyword_phrase_matches(kw, text_words):
                return service
        # 2) Sinonim topilmasa, xizmat nomining AJRATUVCHI so'zlari bo'yicha
        #    (imlo xatolarini kechirib) qidiriladi.
        name_words = [
            w for w in _name_words(service["name"])
            if _is_identifying(w, 4) and word_counts.get(w, 0) == 1
        ]
        if name_words and _words_match(name_words, text_words, min_len=4):
            return service
    return None


def list_kb_doctors(ig_account_id: int):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM kb_doctors WHERE ig_account_id=? ORDER BY id", (ig_account_id,)).fetchall()
    conn.close()
    return rows


def add_kb_doctor(full_name: str, schedule: str, ig_account_id: int, keywords: str = "") -> int:
    conn = get_conn()
    cur = conn.execute(
        "INSERT INTO kb_doctors (full_name, schedule, keywords, ig_account_id) VALUES (?, ?, ?, ?)",
        (full_name, schedule, keywords, ig_account_id),
    )
    conn.commit()
    doctor_id = cur.lastrowid
    conn.close()
    return doctor_id


def update_kb_doctor(doctor_id: int, full_name: str, schedule: str, keywords: str = ""):
    conn = get_conn()
    conn.execute(
        "UPDATE kb_doctors SET full_name=?, schedule=?, keywords=? WHERE id=?",
        (full_name, schedule, keywords, doctor_id),
    )
    conn.commit()
    conn.close()


def delete_kb_doctor(doctor_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM kb_doctors WHERE id=?", (doctor_id,))
    conn.commit()
    conn.close()


def match_kb_doctor(text: str, ig_account_id: int):
    text_words = _words(text)
    conn = get_conn()
    doctors = conn.execute(
        "SELECT * FROM kb_doctors WHERE ig_account_id=? ORDER BY id", (ig_account_id,)
    ).fetchall()
    conn.close()

    # Ism "Familiya Ism — Mutaxassislik (Filial)" ko'rinishida saqlanadi.
    # Avtomatik moslashtirish FAQAT em-dashdan OLDINGI, haqiqiy ISM-FAMILIYA
    # bo'yicha ishlaydi — mutaxassislik/filial so'zi orqali emas. Sabab: bitta
    # mutaxassislikda bitta shifokor bo'lsa ham ("Gastroenterolog narxi
    # qancha?"), mijoz aslida NARX so'ragan, shifokorning jadvalini emas —
    # mutaxassislik so'zi orqali "yagona" shifokorga avtomatik bog'lab
    # qo'yish noto'g'ri javob (narx o'rniga ish jadvali) berib yuborardi.
    # Mutaxassislik bo'yicha ataylab moslashtirish kerak bo'lsa, admin buni
    # shu shifokorning "keywords" maydoniga qo'lda yozib qo'yishi mumkin.
    def _real_name_words(full_name: str) -> list:
        before_dash = full_name.split("—", 1)[0]
        return _name_words(before_dash)

    word_counts = {}
    for d in doctors:
        for w in set(_real_name_words(d["full_name"])):
            if _is_identifying(w, 3):
                word_counts[w] = word_counts.get(w, 0) + 1

    for doctor in doctors:
        for kw in (doctor["keywords"] or "").split(","):
            kw = _norm(kw.strip())
            if kw and _keyword_phrase_matches(kw, text_words):
                return doctor
        name_words = [
            w for w in _real_name_words(doctor["full_name"])
            if _is_identifying(w, 3) and word_counts.get(w, 0) == 1
        ]
        if name_words and _words_match(name_words, text_words):
            return doctor
    return None


# ---------- mijoz xabarini tasniflash (app.py'dan ko'chirilgan — Flask'ga
# bog'liq emas, shuning uchun bu yerda, boshqa matn-moslashtirish
# funksiyalari qatorida, Flask ilovasini import qilmasdan sinaladi) ----------

# Taqqoslash _norm() orqali amalga oshadi: kirill lotinga o'giriladi va
# apostroflar tushiriladi. Shuning uchun bu yerda faqat LOTIN ko'rinishlari
# kerak — "Ассалому алейкум" ham shu ro'yxatga tushadi.
GREETINGS = {
    "salom", "salomlar", "assalom", "assalomu alaykum", "assalom alaykum",
    "assalomu aleykum", "assalom aleykum", "assalomalaykum", "assalomaleykum",
    "assalomu alaykum va rahmatullohi va barakatuh",
    "hi", "hello", "hey",
    # Ruscha salomlashishlar (transliteratsiyadan keyingi ko'rinishi)
    "privet", "zdravstvuyte", "zdrastvuyte", "dobriy den", "dobriy vecher",
}


def is_reaction_only(text: str) -> bool:
    """Mijoz xabari faqat emoji/stiker/belgilardan iborat bo'lsa True (masalan
    '👏👏👏' yoki '❤️'). Bunday xabar savol emas — AI'ga "savolga javob
    berolmadim, qo'ng'iroq qiling" deb yozdirish o'rinsiz bo'lardi, shuning
    uchun bunday xabarlarga AI umuman aralashmaydi, operatorga qoldiriladi."""
    stripped = text.strip()
    return bool(stripped) and not any(ch.isalpha() for ch in stripped)


def is_greeting_only(text: str) -> bool:
    """Mijoz xabari faqat salomlashishdan iborat bo'lsa True. Bunday xabarlar
    tuzilgan jadvallardagi (faktlar/xizmatlar/shifokorlar) hech biriga mos
    kelmaydi, shuning uchun alohida, qotib qolgan (hardcoded) javob beramiz."""
    normalized = _norm(text).strip().strip("!.,? ")
    return normalized in GREETINGS


# Faqat raqam, bo'shliq va +()- belgilaridan iborat, kamida 7 ta raqamli
# xabar — mijoz ko'pincha shunchaki telefon raqamini yuboradi (operator
# qo'ng'iroq qilishi uchun), savol sifatida emas.
_PHONE_ONLY_RE = re.compile(r"^[\d\s+()\-]{6,20}$")


def is_callback_request(text: str) -> bool:
    """Mijoz BIZDAN unga qo'ng'iroq qilishni so'ragan holatni aniqlaydi:
    "menga qo'ng'iroq qiling", "qaytib telefon qila olasizmi" yoki
    shunchaki o'z telefon raqamini yuborgan bo'lsa (odatda shu kontekstda
    — operator unga qo'ng'iroq qilishi uchun).

    Bu MUHIM, chunki avval bunday holatda AI "siz BIZGA qo'ng'iroq qiling"
    deb TESKARI javob berib yuborgan edi (haqiqiy production xatosi) —
    mijoz allaqachon o'zi murojaat qilib, raqamini bergan, uni yana
    qayergadir qo'ng'iroq qilishga yuborish noto'g'ri va asabiylantiradi."""
    stripped = text.strip()
    if _PHONE_ONLY_RE.match(stripped) and sum(ch.isdigit() for ch in stripped) >= 7:
        return True
    normalized = _norm(text)
    # "ngiro" — "qo'ng'iroq"ning har xil yozilishidagi (rasmiy "qongiroq",
    # norasmiy kirillcha "kungirok" va h.k.) umumiy o'zagi.
    has_call_word = any(w in normalized for w in ("ngiro", "telefon", "chaqir"))
    has_request = any(w in normalized for w in ("menga", "manga", "qayt"))
    return has_call_word and has_request


def list_ig_accounts():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM ig_accounts ORDER BY id").fetchall()
    conn.close()
    return rows


def get_ig_account(account_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM ig_accounts WHERE id=?", (account_id,)).fetchone()
    conn.close()
    return row


def set_ig_account_ai_enabled(account_id: int, enabled: bool):
    conn = get_conn()
    conn.execute("UPDATE ig_accounts SET ai_enabled=? WHERE id=?", (1 if enabled else 0, account_id))
    conn.commit()
    conn.close()


def set_ig_account_replies(account_id: int, greeting: str, fallback: str, price_unknown: str = ""):
    conn = get_conn()
    conn.execute(
        "UPDATE ig_accounts SET greeting_reply=?, fallback_reply=?, price_unknown_reply=? WHERE id=?",
        (greeting, fallback, price_unknown, account_id),
    )
    conn.commit()
    conn.close()


def set_kb_extra_md(account_id: int, text: str):
    conn = get_conn()
    conn.execute("UPDATE ig_accounts SET kb_extra_md=? WHERE id=?", (text, account_id))
    conn.commit()
    conn.close()


# Narxi kiritilmagan xizmatlar uchun jadvalga shu belgi qo'yiladi. AI'ga
# "bu yerda narx YO'Q" degani aniq ko'rinishi kerak — bo'sh katak qoldirilsa,
# model uni e'tibordan chetda qoldirib, narxni o'zidan yozib yuborishi mumkin.
NO_PRICE_MARKER = "NARX KIRITILMAGAN"


def build_kb_markdown(ig_account_id: int) -> str:
    """Bilim bazasini AI o'qiydigan markdown matnga aylantiradi.

    Jadvallar (faktlar / xizmatlar / shifokorlar) admin uchun qulay — panelda
    tahrirlanadi, narx aniq bitta katakda turadi. AI uchun esa markdown qulay —
    hammasini bir qarashda ko'radi va mijozning jonli gapini (masalan "yuragim
    sanchiyapti") kerakli xizmatga o'zi bog'laydi. Shuning uchun saqlash
    jadvalda qoladi, AI'ga esa shu funksiya .md qilib uzatadi.
    """
    conn = get_conn()
    facts = conn.execute(
        "SELECT label, answer FROM kb_facts WHERE ig_account_id=? ORDER BY id", (ig_account_id,)
    ).fetchall()
    services = conn.execute(
        "SELECT name, price, description FROM kb_services WHERE ig_account_id=? ORDER BY name",
        (ig_account_id,),
    ).fetchall()
    doctors = conn.execute(
        "SELECT full_name, schedule FROM kb_doctors WHERE ig_account_id=? ORDER BY full_name",
        (ig_account_id,),
    ).fetchall()
    extra = conn.execute(
        "SELECT kb_extra_md FROM ig_accounts WHERE id=?", (ig_account_id,)
    ).fetchone()
    conn.close()

    parts = ["# Klinika ma'lumotlari"]

    if facts:
        parts.append("\n## Umumiy\n")
        for f in facts:
            parts.append(f"- **{f['label']}:** {f['answer']}")

    if services:
        parts.append("\n## Xizmatlar va narxlar\n")
        parts.append("| Xizmat | Narx | Izoh |")
        parts.append("|---|---|---|")
        for s in services:
            price = (s["price"] or "").strip() or NO_PRICE_MARKER
            parts.append(f"| {s['name']} | {price} | {(s['description'] or '').strip() or '—'} |")

    if doctors:
        parts.append("\n## Shifokorlar\n")
        parts.append("| Shifokor | Ish vaqti |")
        parts.append("|---|---|")
        for d in doctors:
            parts.append(f"| {d['full_name']} | {(d['schedule'] or '').strip() or '—'} |")

    extra_md = ((extra["kb_extra_md"] if extra else "") or "").strip()
    if extra_md:
        parts.append("\n## Qo'shimcha ma'lumot\n")
        parts.append(extra_md)

    return "\n".join(parts)


def get_ig_account_by_business_id(ig_business_id: str):
    conn = get_conn()
    row = conn.execute("SELECT * FROM ig_accounts WHERE ig_business_id=?", (ig_business_id,)).fetchone()
    conn.close()
    return row


def get_ig_account_by_whatsapp_phone_id(phone_number_id: str):
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM ig_accounts WHERE whatsapp_phone_number_id=?", (phone_number_id,)
    ).fetchone()
    conn.close()
    return row


def set_whatsapp_credentials(account_id: int, phone_number_id: str, access_token: str):
    conn = get_conn()
    conn.execute(
        "UPDATE ig_accounts SET whatsapp_phone_number_id=?, whatsapp_access_token=? WHERE id=?",
        (phone_number_id, access_token, account_id),
    )
    conn.commit()
    conn.close()


def upsert_ig_account(label: str, ig_business_id: str, access_token: str) -> int:
    conn = get_conn()
    conn.execute(
        "INSERT INTO ig_accounts (label, ig_business_id, access_token) VALUES (?, ?, ?) "
        "ON CONFLICT(ig_business_id) DO UPDATE SET label=excluded.label, access_token=excluded.access_token",
        (label, ig_business_id, access_token),
    )
    conn.commit()
    row = conn.execute("SELECT id FROM ig_accounts WHERE ig_business_id=?", (ig_business_id,)).fetchone()
    conn.close()
    return row["id"]


def seed_ig_account(label: str, ig_business_id: str, access_token: str) -> int:
    """upsert_ig_account'dan farqi: agar akkaunt allaqachon bazada bo'lsa, faqat
    tokenini yangilaydi (muddati o'tgani uchun kerak bo'lishi mumkin) — lekin admin
    keyinchalik o'zgartirgan 'label'ni har safar ilova qayta ishga tushganda
    standart nomga qaytarib qo'ymaydi."""
    conn = get_conn()
    existing = conn.execute("SELECT id FROM ig_accounts WHERE ig_business_id=?", (ig_business_id,)).fetchone()
    if existing:
        conn.execute("UPDATE ig_accounts SET access_token=? WHERE id=?", (access_token, existing["id"]))
        conn.commit()
        account_id = existing["id"]
    else:
        cur = conn.execute(
            "INSERT INTO ig_accounts (label, ig_business_id, access_token) VALUES (?, ?, ?)",
            (label, ig_business_id, access_token),
        )
        conn.commit()
        account_id = cur.lastrowid
    conn.close()
    return account_id


def find_open_conversation(channel: str, customer_ig_id: str, ig_account_id: int, post_ref: str | None = None):
    conn = get_conn()
    if channel in ("comment", "story"):
        # Har bir post/story bo'yicha alohida suhbat — xuddi shu mijoz boshqasiga yozsa, yangi thread ochiladi.
        row = conn.execute(
            "SELECT * FROM conversations WHERE channel=? AND customer_ig_id=? AND post_ref IS ? "
            "AND ig_account_id=? AND status!='closed' ORDER BY id DESC LIMIT 1",
            (channel, customer_ig_id, post_ref, ig_account_id),
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT * FROM conversations WHERE channel=? AND customer_ig_id=? AND ig_account_id=? "
            "AND status!='closed' ORDER BY id DESC LIMIT 1",
            (channel, customer_ig_id, ig_account_id),
        ).fetchone()
    conn.close()
    return row


def create_conversation(
    channel: str, customer_ig_id: str, ig_account_id: int, post_ref: str | None = None, created_at: str | None = None
) -> int:
    conn = get_conn()
    if created_at:
        # Tarixni sinxronlash orqali import qilinganda ishlatiladi — suhbat
        # "yaratilgan vaqti" sinxronlash tugmasini bosgan payt emas, balki
        # ichidagi birinchi xabarning HAQIQIY (Instagram'dagi) vaqti bo'lishi
        # kerak. Aks holda FRT/TTR hisobi manfiy chiqib qoladi.
        cur = conn.execute(
            "INSERT INTO conversations (channel, customer_ig_id, post_ref, ig_account_id, created_at) VALUES (?, ?, ?, ?, ?)",
            (channel, customer_ig_id, post_ref, ig_account_id, created_at),
        )
    else:
        cur = conn.execute(
            "INSERT INTO conversations (channel, customer_ig_id, post_ref, ig_account_id) VALUES (?, ?, ?, ?)",
            (channel, customer_ig_id, post_ref, ig_account_id),
        )
    conn.commit()
    conversation_id = cur.lastrowid
    conn.close()
    return conversation_id


def add_message(
    conversation_id: int,
    sender_type: str,
    text: str,
    raw_id: str | None = None,
    sent_at: str | None = None,
    touch_status: bool = True,
    operator_name: str | None = None,
):
    conn = get_conn()
    effective_sent_at = sent_at or now_str()
    cur = conn.execute(
        "INSERT INTO messages (conversation_id, sender_type, text, raw_id, sent_at, operator_name) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (conversation_id, sender_type, text, raw_id, effective_sent_at, operator_name),
    )
    message_id = cur.lastrowid
    if touch_status and sender_type == "customer":
        conn.execute("UPDATE conversations SET status='new' WHERE id=?", (conversation_id,))
    if sender_type == "operator":
        conn.execute(
            "UPDATE conversations SET first_response_at=COALESCE(first_response_at, ?) WHERE id=?",
            (effective_sent_at, conversation_id),
        )
    conn.commit()
    conn.close()
    return message_id


LIST_QUERY = """
    SELECT c.*,
           (SELECT text FROM messages m WHERE m.conversation_id=c.id ORDER BY m.id DESC LIMIT 1) AS last_text,
           (SELECT sender_type FROM messages m WHERE m.conversation_id=c.id ORDER BY m.id DESC LIMIT 1) AS last_sender,
           (SELECT sent_at FROM messages m WHERE m.conversation_id=c.id ORDER BY m.id DESC LIMIT 1) AS last_at,
           cu.username AS cu_username,
           cu.name AS cu_name,
           cu.profile_pic AS cu_profile_pic,
           p.thumbnail_url AS post_thumbnail,
           p.permalink AS post_permalink,
           p.caption AS post_caption,
           ia.label AS account_label
    FROM conversations c
    LEFT JOIN customers cu ON cu.ig_id = c.customer_ig_id
    LEFT JOIN posts p ON p.media_id = c.post_ref
    LEFT JOIN ig_accounts ia ON ia.id = c.ig_account_id
"""


def list_conversations(status: str | None = None, ig_account_id: int | None = None):
    conn = get_conn()
    clauses = []
    params = []
    if status:
        clauses.append("c.status=?")
        params.append(status)
    if ig_account_id:
        clauses.append("c.ig_account_id=?")
        params.append(ig_account_id)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    rows = conn.execute(LIST_QUERY + where + " ORDER BY last_at DESC", params).fetchall()
    conn.close()
    return rows


def list_open_comment_conversations(ig_account_id: int, post_ref: str):
    """Shu postga tegishli, hali YOPILMAGAN komment-suhbatlar. Sinxronlashda
    komment Instagramda yashirilgan/o'chirilgan bo'lsa, shu suhbatni
    avtomatik yopish uchun ishlatiladi."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM conversations WHERE ig_account_id=? AND channel='comment' "
        "AND post_ref=? AND status != 'closed'",
        (ig_account_id, post_ref),
    ).fetchall()
    conn.close()
    return rows


def get_root_comment_raw_id(conversation_id: int) -> str | None:
    """Suhbatning ASL (birinchi) mijoz kommentining Instagram'dagi ID'si —
    komment hali ham mavjudligini (yashirilmagan/o'chirilmaganini)
    tekshirish uchun ishlatiladi."""
    conn = get_conn()
    row = conn.execute(
        "SELECT raw_id FROM messages WHERE conversation_id=? AND sender_type='customer' ORDER BY id ASC LIMIT 1",
        (conversation_id,),
    ).fetchone()
    conn.close()
    return row["raw_id"] if row else None


def set_status(conversation_id: int, status: str, closed_by: str | None = None):
    conn = get_conn()
    if status == "closed":
        conn.execute(
            "UPDATE conversations SET status=?, closed_at=COALESCE(closed_at, ?), "
            "closed_by=COALESCE(closed_by, ?) WHERE id=?",
            (status, now_str(), closed_by, conversation_id),
        )
    else:
        conn.execute("UPDATE conversations SET status=? WHERE id=?", (status, conversation_id))
    conn.commit()
    conn.close()


def set_ai_escalated(conversation_id: int, flag: bool):
    """AI ishonchli javob bera olmay, mijozni qisqa raqamga yo'naltirganda
    True qilib belgilanadi — operator buni panelda darhol ko'rishi kerak.
    Operator javob yozganda yoki suhbatni yopganda False qilib tozalanadi."""
    conn = get_conn()
    conn.execute("UPDATE conversations SET ai_escalated=? WHERE id=?", (1 if flag else 0, conversation_id))
    conn.commit()
    conn.close()


def get_escalated_count(ig_account_id: int | None = None) -> int:
    conn = get_conn()
    acc_filter = " AND ig_account_id=?" if ig_account_id else ""
    params = [ig_account_id] if ig_account_id else []
    row = conn.execute(
        f"SELECT COUNT(*) AS n FROM conversations WHERE ai_escalated=1 AND status != 'closed'{acc_filter}",
        params,
    ).fetchone()
    conn.close()
    return row["n"]


def get_customer(ig_id: str):
    conn = get_conn()
    row = conn.execute("SELECT * FROM customers WHERE ig_id=?", (ig_id,)).fetchone()
    conn.close()
    return row


def upsert_customer(ig_id: str, username: str | None, name: str | None, profile_pic: str | None):
    conn = get_conn()
    conn.execute(
        "INSERT INTO customers (ig_id, username, name, profile_pic) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(ig_id) DO UPDATE SET username=excluded.username, name=excluded.name, "
        "profile_pic=excluded.profile_pic, fetched_at=datetime('now')",
        (ig_id, username, name, profile_pic),
    )
    conn.commit()
    conn.close()


def get_post(media_id: str):
    conn = get_conn()
    row = conn.execute("SELECT * FROM posts WHERE media_id=?", (media_id,)).fetchone()
    conn.close()
    return row


def upsert_post(media_id: str, caption: str | None, thumbnail_url: str | None, permalink: str | None):
    conn = get_conn()
    conn.execute(
        "INSERT INTO posts (media_id, caption, thumbnail_url, permalink) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(media_id) DO UPDATE SET caption=excluded.caption, thumbnail_url=excluded.thumbnail_url, "
        "permalink=excluded.permalink, fetched_at=datetime('now')",
        (media_id, caption, thumbnail_url, permalink),
    )
    conn.commit()
    conn.close()


def any_users_exist() -> bool:
    conn = get_conn()
    row = conn.execute("SELECT 1 FROM users LIMIT 1").fetchone()
    conn.close()
    return row is not None


def get_user_by_username(username: str):
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    conn.close()
    return row


def get_user_by_id(user_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    conn.close()
    return row


def create_user(username: str, password_hash: str, role: str) -> int:
    conn = get_conn()
    cur = conn.execute(
        "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
        (username, password_hash, role),
    )
    conn.commit()
    user_id = cur.lastrowid
    conn.close()
    return user_id


def list_users():
    conn = get_conn()
    rows = conn.execute("SELECT id, username, role, created_at FROM users ORDER BY id").fetchall()
    conn.close()
    return rows


def delete_user(user_id: int):
    conn = get_conn()
    conn.execute("DELETE FROM users WHERE id=?", (user_id,))
    conn.commit()
    conn.close()


def save_ai_score(message_id: int, tone: int, completeness: int, overall: int, flagged: bool, reasoning: str):
    conn = get_conn()
    conn.execute(
        "INSERT INTO ai_scores (message_id, tone_score, completeness_score, overall_score, flagged, reasoning) "
        "VALUES (?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(message_id) DO UPDATE SET tone_score=excluded.tone_score, "
        "completeness_score=excluded.completeness_score, overall_score=excluded.overall_score, "
        "flagged=excluded.flagged, reasoning=excluded.reasoning",
        (message_id, tone, completeness, overall, int(flagged), reasoning),
    )
    conn.commit()
    conn.close()


def save_customer_flag(message_id: int, is_complaint: bool, sentiment: str,
                       severity: int | None, category: str, reasoning: str):
    conn = get_conn()
    conn.execute(
        "INSERT INTO customer_flags (message_id, is_complaint, sentiment, severity, category, reasoning) "
        "VALUES (?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(message_id) DO UPDATE SET is_complaint=excluded.is_complaint, "
        "sentiment=excluded.sentiment, severity=excluded.severity, "
        "category=excluded.category, reasoning=excluded.reasoning",
        (message_id, int(is_complaint), sentiment, severity, category, reasoning),
    )
    conn.commit()
    conn.close()


def get_complaint_stats(ig_account_id: int | None = None):
    """Rahbar uchun: nechta norozi mijoz bor va ularning nechtasi hali javobsiz."""
    conn = get_conn()
    acc_filter = " AND c.ig_account_id=?" if ig_account_id else ""
    params = [ig_account_id] if ig_account_id else []
    row = conn.execute(
        "SELECT COUNT(*) AS total, "
        "SUM(CASE WHEN f.severity >= 4 THEN 1 ELSE 0 END) AS severe, "
        "SUM(CASE WHEN c.first_response_at IS NULL THEN 1 ELSE 0 END) AS unanswered "
        "FROM customer_flags f "
        "JOIN messages m ON m.id = f.message_id "
        "JOIN conversations c ON c.id = m.conversation_id "
        f"WHERE f.is_complaint=1{acc_filter}",
        params,
    ).fetchone()
    scored = conn.execute(
        "SELECT COUNT(*) AS n FROM customer_flags f "
        "JOIN messages m ON m.id = f.message_id "
        "JOIN conversations c ON c.id = m.conversation_id "
        f"WHERE 1=1{acc_filter}",
        params,
    ).fetchone()
    conn.close()
    return {
        "total": row["total"] or 0,
        "severe": row["severe"] or 0,
        "unanswered": row["unanswered"] or 0,
        "scored_messages": scored["n"] or 0,
    }


def get_recent_complaints(limit: int = 25, ig_account_id: int | None = None):
    """Oxirgi shikoyatlar: kim yozgan, qachon, nima degan, qanchalik jiddiy."""
    conn = get_conn()
    acc_filter = " AND c.ig_account_id=?" if ig_account_id else ""
    params = ([ig_account_id] if ig_account_id else []) + [limit]
    rows = conn.execute(
        "SELECT f.severity, f.category, f.reasoning, f.sentiment, "
        "m.id AS message_id, m.text, m.sent_at, "
        "c.id AS conversation_id, c.channel, c.status, c.first_response_at, "
        "cu.username AS cu_username, cu.name AS cu_name, c.customer_ig_id "
        "FROM customer_flags f "
        "JOIN messages m ON m.id = f.message_id "
        "JOIN conversations c ON c.id = m.conversation_id "
        "LEFT JOIN customers cu ON cu.ig_id = c.customer_ig_id "
        f"WHERE f.is_complaint=1{acc_filter} "
        "ORDER BY m.sent_at DESC LIMIT ?",
        params,
    ).fetchall()
    conn.close()
    return rows


def get_last_message_before(conversation_id: int, before_message_id: int, sender_type: str):
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM messages WHERE conversation_id=? AND sender_type=? AND id<? "
        "ORDER BY id DESC LIMIT 1",
        (conversation_id, sender_type, before_message_id),
    ).fetchone()
    conn.close()
    return row


def get_operator_quality_stats(ig_account_id: int | None = None):
    conn = get_conn()
    where = "WHERE m.operator_name IS NOT NULL"
    params = []
    if ig_account_id:
        where += " AND c.ig_account_id=?"
        params.append(ig_account_id)
    rows = conn.execute(
        "SELECT m.operator_name AS operator_name, "
        "AVG(s.overall_score) AS avg_quality, "
        "SUM(s.flagged) AS flagged_count, "
        "COUNT(*) AS scored_count "
        "FROM ai_scores s JOIN messages m ON m.id = s.message_id "
        "JOIN conversations c ON c.id = m.conversation_id "
        f"{where} "
        "GROUP BY m.operator_name",
        params,
    ).fetchall()
    conn.close()
    return {r["operator_name"]: dict(r) for r in rows}


def get_flagged_messages(limit: int = 20, ig_account_id: int | None = None):
    conn = get_conn()
    where = "WHERE s.flagged=1"
    params = []
    if ig_account_id:
        where += " AND c.ig_account_id=?"
        params.append(ig_account_id)
    params.append(limit)
    rows = conn.execute(
        "SELECT s.*, m.text AS message_text, m.operator_name, m.conversation_id, m.sent_at "
        "FROM ai_scores s JOIN messages m ON m.id = s.message_id "
        "JOIN conversations c ON c.id = m.conversation_id "
        f"{where} ORDER BY s.id DESC LIMIT ?",
        params,
    ).fetchall()
    conn.close()
    return rows


def get_team_stats(ig_account_id: int | None = None):
    conn = get_conn()
    sla_minutes = get_sla_minutes()
    acc_filter = " AND ig_account_id=?" if ig_account_id else ""
    acc_params = [ig_account_id] if ig_account_id else []

    totals = conn.execute(
        f"SELECT status, COUNT(*) AS n FROM conversations WHERE 1=1{acc_filter} GROUP BY status", acc_params
    ).fetchall()
    frt = conn.execute(
        "SELECT AVG((julianday(first_response_at) - julianday(created_at)) * 24 * 60) AS avg_frt, "
        f"COUNT(*) AS n FROM conversations WHERE first_response_at IS NOT NULL{acc_filter}",
        acc_params,
    ).fetchone()
    ttr = conn.execute(
        "SELECT AVG((julianday(closed_at) - julianday(created_at)) * 24 * 60) AS avg_ttr, "
        f"COUNT(*) AS n FROM conversations WHERE closed_at IS NOT NULL{acc_filter}",
        acc_params,
    ).fetchone()
    sla = conn.execute(
        "SELECT COUNT(*) AS total, "
        "SUM(CASE WHEN (julianday(first_response_at) - julianday(created_at)) * 24 * 60 <= ? THEN 1 ELSE 0 END) AS within "
        f"FROM conversations WHERE first_response_at IS NOT NULL{acc_filter}",
        [sla_minutes] + acc_params,
    ).fetchone()
    overdue_now = conn.execute(
        "SELECT COUNT(*) AS n FROM conversations "
        "WHERE first_response_at IS NULL AND status != 'closed' AND needs_response=1 "
        f"AND (julianday('now') - julianday(created_at)) * 24 * 60 > ?{acc_filter}",
        [sla_minutes] + acc_params,
    ).fetchone()
    ai_acc_filter = " AND c.ig_account_id=?" if ig_account_id else ""
    ai_quality = conn.execute(
        "SELECT AVG(s.overall_score) AS avg_q, COUNT(*) AS n FROM ai_scores s "
        f"JOIN messages m ON m.id=s.message_id JOIN conversations c ON c.id=m.conversation_id WHERE 1=1{ai_acc_filter}",
        acc_params,
    ).fetchone()
    flagged_total = conn.execute(
        "SELECT COUNT(*) AS n FROM ai_scores s "
        f"JOIN messages m ON m.id=s.message_id JOIN conversations c ON c.id=m.conversation_id WHERE s.flagged=1{ai_acc_filter}",
        acc_params,
    ).fetchone()
    unanswered = conn.execute(
        f"SELECT COUNT(*) AS n FROM conversations WHERE first_response_at IS NULL AND needs_response=1{acc_filter}",
        acc_params,
    ).fetchone()
    conn.close()
    sla_pct = round((sla["within"] / sla["total"]) * 100) if sla["total"] else None
    return {
        "by_status": {r["status"]: r["n"] for r in totals},
        "unanswered": unanswered["n"],
        "avg_frt_minutes": frt["avg_frt"],
        "frt_sample": frt["n"],
        "avg_ttr_minutes": ttr["avg_ttr"],
        "ttr_sample": ttr["n"],
        "sla_minutes": sla_minutes,
        "sla_compliance_pct": sla_pct,
        "sla_sample": sla["total"],
        "sla_overdue_now": overdue_now["n"],
        "avg_ai_quality": ai_quality["avg_q"],
        "ai_quality_sample": ai_quality["n"],
        "ai_flagged_total": flagged_total["n"],
    }


CHANNEL_ORDER = ["comment", "dm", "story"]


def get_channel_breakdown(ig_account_id: int | None = None):
    """Suhbatlar qaysi kanaldan kelgani. Tartib doimiy (CHANNEL_ORDER) —
    rang har doim BIR XIL kanalga tegishli bo'lishi uchun; filtr o'zgarganda
    ranglar o'rin almashib ketmasligi kerak."""
    conn = get_conn()
    acc_filter = " WHERE ig_account_id=?" if ig_account_id else ""
    params = [ig_account_id] if ig_account_id else []
    rows = conn.execute(
        f"SELECT channel, COUNT(*) AS n FROM conversations{acc_filter} GROUP BY channel", params
    ).fetchall()
    conn.close()
    counts = {r["channel"]: r["n"] for r in rows}
    return [{"channel": ch, "count": counts.get(ch, 0)} for ch in CHANNEL_ORDER]


def get_hourly_distribution(ig_account_id: int | None = None, tz_offset_hours: int = 5):
    """Mijozlar kun davomida qaysi soatlarda yozishi (mahalliy vaqt bo'yicha).
    Operatorlar smenasini rejalashtirish uchun eng foydali ko'rsatkich."""
    conn = get_conn()
    acc_filter = " AND c.ig_account_id=?" if ig_account_id else ""
    params = [f"+{tz_offset_hours} hours"] + ([ig_account_id] if ig_account_id else [])
    rows = conn.execute(
        "SELECT CAST(strftime('%H', m.sent_at, ?) AS INTEGER) AS hour, COUNT(*) AS n "
        "FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        f"WHERE m.sender_type='customer'{acc_filter} GROUP BY hour",
        params,
    ).fetchall()
    conn.close()
    counts = {r["hour"]: r["n"] for r in rows if r["hour"] is not None}
    return [{"hour": h, "count": counts.get(h, 0)} for h in range(24)]


def get_reply_source_split(ig_account_id: int | None = None, ai_name: str = "AI yordamchisi"):
    """Javoblarning qanchasini AI, qanchasini jonli operator yozgani."""
    conn = get_conn()
    acc_filter = " AND c.ig_account_id=?" if ig_account_id else ""
    params = [ai_name] + ([ig_account_id] if ig_account_id else [])
    row = conn.execute(
        "SELECT SUM(CASE WHEN m.operator_name=? THEN 1 ELSE 0 END) AS ai, COUNT(*) AS total "
        "FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        f"WHERE m.sender_type='operator'{acc_filter}",
        params,
    ).fetchone()
    conn.close()
    total = row["total"] or 0
    ai = row["ai"] or 0
    return {"ai": ai, "human": total - ai, "total": total}


def get_conversation(conversation_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM conversations WHERE id=?", (conversation_id,)).fetchone()
    conn.close()
    return row


def set_needs_response(conversation_id: int, flag: bool):
    conn = get_conn()
    conn.execute("UPDATE conversations SET needs_response=? WHERE id=?", (1 if flag else 0, conversation_id))
    conn.commit()
    conn.close()


def is_first_customer_message(conversation_id: int, message_id: int) -> bool:
    """Shu xabar — suhbatdagi mijozning ENG BIRINCHI xabarimi?

    Mijoz ketma-ket ikkita xabar yuborsa (masalan "Zo'r chiqibti" va
    "Rahmat"), ikkalasi ham DEYARLI BIR VAQTDA alohida oqimda qayta
    ishlanadi. Agar "bu birinchi javobmi?" tekshiruvi vaqtga (masalan
    conversations.first_response_at hali bo'shmi) tayansa, ikkala oqim
    ham bir-biridan oldin ulgurib, ikkalasi ham "ha, birinchi" deb xato
    xulosaga kelishi mumkin — natijada ikkita "Assalomu alaykum!" ketib
    qoladi. Xabar ID'lari esa SQLite tomonidan ATOMIK tartibda beriladi,
    shuning uchun shu taqqoslash hech qachon poyga holatiga tushmaydi."""
    conn = get_conn()
    row = conn.execute(
        "SELECT MIN(id) AS first_id FROM messages WHERE conversation_id=? AND sender_type='customer'",
        (conversation_id,),
    ).fetchone()
    conn.close()
    return row["first_id"] == message_id


def has_operator_replied_since(conversation_id: int, after_message_id: int, ai_name: str = "AI yordamchisi") -> bool:
    """Shu suhbatda, KO'RSATILGAN mijoz xabaridan KEYIN jonli operator (AI
    emas) javob yozganmi.

    Bu butun suhbat tarixiga emas, aynan BIR xabarga tegishli: operator
    ilgari boshqa xabarga javob yozgan bo'lishi mumkin, lekin bu yangi
    xabarga ham albatta u javob beradi degani emas. Shuning uchun AI har
    bir xabarni mustaqil baholaydi — operator shu aniq xabardan keyin
    ulgurmasa, AI javob beradi."""
    conn = get_conn()
    row = conn.execute(
        "SELECT 1 FROM messages WHERE conversation_id=? AND id>? AND sender_type='operator' "
        "AND operator_name IS NOT NULL AND operator_name != '' AND operator_name != ? LIMIT 1",
        (conversation_id, after_message_id, ai_name),
    ).fetchone()
    conn.close()
    return row is not None


def get_first_responder_split(ig_account_id: int | None = None, ai_name: str = "AI yordamchisi"):
    """Suhbatlarning nechtasiga BIRINCHI javobni operator berdi, nechtasiga AI.

    get_reply_source_split() xabarlarni sanaydi (bitta suhbatda 5 ta javob
    bo'lsa, 5 deb sanaydi). Bu esa SUHBAT darajasida ishlaydi va "kim
    birinchi ulgurdi" degan savolga javob beradi — rahbarga aynan shu kerak:
    AI qancha ishni o'z zimmasiga oldi, qanchasini operator oldi.
    """
    conn = get_conn()
    acc_filter = " AND c.ig_account_id=?" if ig_account_id else ""
    params = [ai_name] + ([ig_account_id] if ig_account_id else [])
    row = conn.execute(
        "WITH first_reply AS ("
        "  SELECT conversation_id, operator_name,"
        "         ROW_NUMBER() OVER (PARTITION BY conversation_id ORDER BY id) AS rn"
        "  FROM messages WHERE sender_type='operator'"
        ") "
        "SELECT "
        "  SUM(CASE WHEN f.operator_name = ? THEN 1 ELSE 0 END) AS ai, "
        "  COUNT(*) AS answered "
        "FROM first_reply f JOIN conversations c ON c.id = f.conversation_id "
        f"WHERE f.rn = 1{acc_filter}",
        params,
    ).fetchone()
    # "javobsiz" — faqat HAQIQATDA javob kutilayotgan suhbatlar (stiker/
    # emoji-faqat suhbatlar bu yerga kirmaydi, chunki ularga AI ataylab
    # javob bermaydi — bu "javobsiz qolib ketish" emas).
    unanswered_row = conn.execute(
        f"SELECT COUNT(*) AS n FROM conversations c WHERE c.first_response_at IS NULL AND c.needs_response=1{acc_filter}",
        [ig_account_id] if ig_account_id else [],
    ).fetchone()
    conn.close()
    answered = row["answered"] or 0
    ai = row["ai"] or 0
    unanswered = unanswered_row["n"] or 0
    return {
        "ai": ai,
        "operator": answered - ai,
        "answered": answered,
        "unanswered": unanswered,
        "total": answered + unanswered,
    }


def get_daily_volume(days: int = 14, ig_account_id: int | None = None):
    conn = get_conn()
    acc_filter = " AND ig_account_id=?" if ig_account_id else ""
    params = [f"-{days - 1} days"] + ([ig_account_id] if ig_account_id else [])
    rows = conn.execute(
        "SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS n "
        "FROM conversations "
        f"WHERE date(created_at) >= date('now', ?){acc_filter} "
        "GROUP BY day ORDER BY day",
        params,
    ).fetchall()
    conn.close()
    by_day = {r["day"]: r["n"] for r in rows}
    today = datetime.now(timezone.utc).date()
    result = []
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        result.append({"date": d, "count": by_day.get(d, 0)})
    return result


def get_operator_stats(ig_account_id: int | None = None):
    conn = get_conn()
    acc_filter = " AND c.ig_account_id=?" if ig_account_id else ""
    acc_params = [ig_account_id] if ig_account_id else []
    rows = conn.execute(
        "SELECT m.operator_name AS operator_name, COUNT(*) AS total_replies, "
        "COUNT(DISTINCT m.conversation_id) AS conversations_replied "
        "FROM messages m JOIN conversations c ON c.id = m.conversation_id "
        f"WHERE m.sender_type='operator' AND m.operator_name IS NOT NULL{acc_filter} "
        "GROUP BY m.operator_name",
        acc_params,
    ).fetchall()
    results = {r["operator_name"]: dict(r) for r in rows}

    frt_rows = conn.execute(
        "WITH first_op_msg AS ("
        "  SELECT conversation_id, operator_name, MIN(sent_at) AS frt_time"
        "  FROM messages WHERE sender_type='operator' AND operator_name IS NOT NULL"
        "  GROUP BY conversation_id"
        ") "
        "SELECT f.operator_name AS operator_name, "
        "AVG((julianday(f.frt_time) - julianday(c.created_at)) * 24 * 60) AS avg_frt_minutes, "
        "COUNT(*) AS first_responses "
        "FROM first_op_msg f JOIN conversations c ON c.id = f.conversation_id "
        f"WHERE 1=1{acc_filter} "
        "GROUP BY f.operator_name",
        acc_params,
    ).fetchall()
    for r in frt_rows:
        d = results.setdefault(
            r["operator_name"],
            {"operator_name": r["operator_name"], "total_replies": 0, "conversations_replied": 0},
        )
        d["avg_frt_minutes"] = r["avg_frt_minutes"]
        d["first_responses"] = r["first_responses"]

    conn.close()

    quality = get_operator_quality_stats(ig_account_id)
    for name, d in results.items():
        q = quality.get(name)
        d["avg_quality"] = q["avg_quality"] if q else None
        d["flagged_count"] = q["flagged_count"] if q else 0
        d["scored_count"] = q["scored_count"] if q else 0

    return sorted(results.values(), key=lambda r: r.get("total_replies", 0), reverse=True)


def message_exists(raw_id: str) -> bool:
    if not raw_id:
        return False
    conn = get_conn()
    row = conn.execute("SELECT 1 FROM messages WHERE raw_id=? LIMIT 1", (raw_id,)).fetchone()
    conn.close()
    return row is not None


def list_messages(conversation_id: int):
    conn = get_conn()
    rows = conn.execute(
        "SELECT m.*, s.overall_score AS ai_score, s.reasoning AS ai_reasoning, s.flagged AS ai_flagged "
        "FROM messages m LEFT JOIN ai_scores s ON s.message_id = m.id "
        "WHERE m.conversation_id=? ORDER BY m.id ASC",
        (conversation_id,),
    ).fetchall()
    conn.close()
    return rows
