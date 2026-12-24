import difflib
import json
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

-- Ba'zi operatorlar FAQAT belgilangan IG akkaunt(lar)ni ko'rishi/ishlatishi
-- kerak bo'lishi mumkin (masalan bitta shifokorning shaxsiy sahifasi).
-- Bu jadvalda hech qanday qatori yo'q user — odatdagidek, yashirin
-- (hidden_from_operators) BO'LMAGAN barcha akkauntlarni ko'radi. Bu yerda
-- kamida bitta qatori bo'lgan user esa FAQAT shu yerda ko'rsatilgan
-- akkauntlarni ko'radi (boshqa hammasi, hatto yashirin bo'lmaganlari ham,
-- undan yashiriladi).
CREATE TABLE IF NOT EXISTS user_ig_accounts (
    user_id INTEGER NOT NULL REFERENCES users(id),
    ig_account_id INTEGER NOT NULL REFERENCES ig_accounts(id),
    PRIMARY KEY (user_id, ig_account_id)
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

-- AI bilim bazasidan ishonchli javob topa olmagan HAQIQIY mijoz savollari
-- shu yerga yoziladi (reaksiya/salom/aloqasiz xabarlar emas — faqat
-- "operatorga" yoki "bo'sh javob" holatlari). Maqsad: akkaunt egasi/admin
-- bu ro'yxatni vaqti-vaqti bilan ko'rib, klinikaga yuborib, javoblarni
-- bilim bazasiga qo'shib borishi. norm_text orqali bir xil savolning
-- takroriy nusxalari guruhlanadi (_norm() bilan bir xil normalizatsiya).
CREATE TABLE IF NOT EXISTS unanswered_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ig_account_id INTEGER NOT NULL REFERENCES ig_accounts(id),
    conversation_id INTEGER REFERENCES conversations(id),
    customer_message_id INTEGER,
    customer_text TEXT NOT NULL,
    norm_text TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    -- Operator shu savolga keyinroq qo'lda javob yozsa, shu javobdan
    -- AVTOMATIK yangi kb_fact yaratiladi (quyida auto_learn_fact_from_reply)
    -- — bu ustun o'sha faktning ID'sini saqlaydi, shu savol IKKINCHI
    -- marta o'rganilib (dublikat fakt yaratib) ketmasligi uchun.
    learned_fact_id INTEGER REFERENCES kb_facts(id)
);
CREATE INDEX IF NOT EXISTS idx_unanswered_account ON unanswered_questions(ig_account_id, norm_text);

-- Har bir noyob savol-guruh (ig_account_id + norm_text) uchun "ko'rib
-- chiqildi/hal qilindi" bayrog'i — xuddi shu savol keyinroq yana kelsa,
-- ro'yxatda qayta "yangi" bo'lib chiqishi uchun, resolve qilinganda ham
-- raw loglar o'chirilmaydi (tarix saqlanadi), faqat bu jadvaldagi bayroq
-- o'zgaradi.
CREATE TABLE IF NOT EXISTS unanswered_question_groups (
    ig_account_id INTEGER NOT NULL REFERENCES ig_accounts(id),
    norm_text TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0,
    resolved_at TEXT,
    PRIMARY KEY (ig_account_id, norm_text)
);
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


def get_ai_delay_seconds(ig_account_id: int | None = None) -> int:
    """AI javob berishdan oldin operatorga necha soniya imkon berishi.

    0 = darhol javob beradi. Bu kutish faqat operator AYNI PAYTDA javob
    yozayotgan holatni ushlash uchun — operator allaqachon javob yozgan
    suhbatlarda AI umuman qatnashmaydi (buni kutish emas, alohida qoida
    hal qiladi). `ig_account_id` berilsa va shu akkauntda o'zining
    qiymati (override) sozlangan bo'lsa — umumiy sozlama o'rniga o'sha
    ishlatiladi (masalan operatorsiz, faqat AI bilan ishlaydigan akkaunt)."""
    if ig_account_id is not None:
        acc = get_ig_account(ig_account_id)
        if acc is not None and acc["ai_delay_seconds_override"] is not None:
            return int(acc["ai_delay_seconds_override"])
    return int(get_setting("ai_delay_seconds", str(DEFAULT_AI_DELAY_SECONDS)))


def set_ai_delay_seconds(seconds: int):
    set_setting("ai_delay_seconds", str(max(0, int(seconds))))


def set_account_ai_delay_override(ig_account_id: int, seconds: int | None):
    """None — umumiy sozlamadan foydalanadi (standart)."""
    conn = get_conn()
    conn.execute(
        "UPDATE ig_accounts SET ai_delay_seconds_override=? WHERE id=?",
        (None if seconds is None else max(0, int(seconds)), ig_account_id),
    )
    conn.commit()
    conn.close()


def log_unanswered_question(ig_account_id: int, conversation_id: int | None, customer_message_id: int | None, text: str):
    conn = get_conn()
    conn.execute(
        "INSERT INTO unanswered_questions (ig_account_id, conversation_id, customer_message_id, customer_text, norm_text) "
        "VALUES (?, ?, ?, ?, ?)",
        (ig_account_id, conversation_id, customer_message_id, text, _norm(text)),
    )
    conn.commit()
    conn.close()


def list_unanswered_questions(ig_account_id: int, include_resolved: bool = False):
    """Savollarni norm_text bo'yicha guruhlab qaytaradi: har bir noyob savol uchun
    eng so'nggi aslicha matn, necha marta takrorlangani, birinchi/oxirgi sana va
    hal qilingan-qilinmaganligi."""
    conn = get_conn()
    rows = conn.execute(
        """
        SELECT uq.norm_text,
               COUNT(*) AS occurrences,
               MIN(uq.created_at) AS first_seen,
               MAX(uq.created_at) AS last_seen,
               COALESCE(g.resolved, 0) AS resolved
        FROM unanswered_questions uq
        LEFT JOIN unanswered_question_groups g
          ON g.ig_account_id = uq.ig_account_id AND g.norm_text = uq.norm_text
        WHERE uq.ig_account_id = ?
        GROUP BY uq.norm_text
        ORDER BY last_seen DESC
        """,
        (ig_account_id,),
    ).fetchall()
    # Har bir guruh uchun vakil matnni (ENG SO'NGGI aslicha yozuv) alohida,
    # yengil so'rov bilan olamiz — yuqoridagi GROUP BY ichida arbitrary
    # column tanlash barcha SQLite versiyalarida ishonchli emas.
    result = []
    for r in rows:
        if not include_resolved and r["resolved"]:
            continue
        rep = conn.execute(
            "SELECT customer_text FROM unanswered_questions WHERE ig_account_id=? AND norm_text=? "
            "ORDER BY id DESC LIMIT 1",
            (ig_account_id, r["norm_text"]),
        ).fetchone()
        result.append({
            "norm_text": r["norm_text"],
            "sample_text": rep["customer_text"] if rep else r["norm_text"],
            "occurrences": r["occurrences"],
            "first_seen": r["first_seen"],
            "last_seen": r["last_seen"],
            "resolved": bool(r["resolved"]),
        })
    conn.close()
    return result


def set_unanswered_group_resolved(ig_account_id: int, norm_text: str, resolved: bool):
    conn = get_conn()
    if resolved:
        conn.execute(
            "INSERT INTO unanswered_question_groups (ig_account_id, norm_text, resolved, resolved_at) "
            "VALUES (?, ?, 1, datetime('now')) "
            "ON CONFLICT(ig_account_id, norm_text) DO UPDATE SET resolved=1, resolved_at=datetime('now')",
            (ig_account_id, norm_text),
        )
    else:
        conn.execute(
            "INSERT INTO unanswered_question_groups (ig_account_id, norm_text, resolved, resolved_at) "
            "VALUES (?, ?, 0, NULL) "
            "ON CONFLICT(ig_account_id, norm_text) DO UPDATE SET resolved=0, resolved_at=NULL",
            (ig_account_id, norm_text),
        )
    conn.commit()
    conn.close()


def get_pending_unanswered_for_conversation(conversation_id: int):
    """Shu suhbatda AI javob berolmagan, lekin hali hech narsaga
    o'rganilmagan (learned_fact_id yo'q) ENG SO'NGGI savol."""
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM unanswered_questions WHERE conversation_id=? AND learned_fact_id IS NULL "
        "ORDER BY id DESC LIMIT 1",
        (conversation_id,),
    ).fetchone()
    conn.close()
    return row


def auto_learn_fact_from_reply(ig_account_id: int, conversation_id: int, operator_text: str):
    """Operator (odam) AI javob berolmagan savolga qo'lda javob yozganda,
    shu savol-javob juftligini AVTOMATIK yangi kb_fact sifatida saqlaydi —
    admin hech narsa tasdiqlashi SHART emas (foydalanuvchi aniq shunday
    so'radi: "avtomat bo'lishi kerak, operator aralashishi kerak emas").

    Xavfsizlik uchun ikkita yengil filtr bor (hech narsani BLOKLAMAYDI,
    faqat ANIQ yaroqsiz holatlarni o'tkazib yuboradi):
    1. Javob juda qisqa bo'lsa ("ha", "mayli" kabi) — bu umumiy fakt
       sifatida qayta ishlatish uchun juda kontekstga bog'liq.
    2. Javobning o'zi savol bilan tugasa — bu hali YAKUNIY javob emas,
       operator aniqlashtirmoqchi (keyingi xabarda haqiqiy javob keladi,
       o'sha safar o'rganiladi).

    Qaytaradi: yangi fakt ID'si, yoki hech narsa o'rganilmagan bo'lsa None.
    """
    operator_text = (operator_text or "").strip()
    if len(operator_text) < 15 or operator_text.endswith("?"):
        return None

    pending = get_pending_unanswered_for_conversation(conversation_id)
    if not pending:
        return None

    content_words = [
        w for w in _words(pending["customer_text"])
        if _is_identifying(w, 4) and not _is_question_filler(w)
    ]
    if not content_words:
        # Savolning o'zida hech qanday mazmunli (o'ziga xos) so'z yo'q —
        # bunday faktni kelajakda ishonchli moslashtirib bo'lmaydi.
        return None

    label = pending["customer_text"].strip()[:80]
    # MUHIM: so'zlar BITTA ("va") birlashgan iboraga EMAS, balki VERGUL
    # bilan ajratilgan ALOHIDA kalit so'zlar sifatida saqlanadi (har biri
    # mustaqil "YOKI" variant). REGRESSIYA: bitta AND'langan iborada barcha
    # so'z talab qilinganda, real mijoz savoli ko'pincha IKKI sinonim
    # fe'ldan iborat bo'ladi ("qaytarib berasizlarmi" — "qaytar-" va "ber-"
    # boshqa-boshqa o'zak), va kelajakda BOSHQA so'z bilan so'ralgan savol
    # ("qaytariladimi?") bu ikkalasining ikkalasiga ham mos kelmay, fakt
    # UMUMAN qayta ishlatilmay qolardi. Alohida kalit so'zlar har biri
    # mustaqil signalning o'zi YETARLI bo'lishini ta'minlaydi.
    keywords = ",".join(dict.fromkeys(content_words))
    fact_id = add_kb_fact(label, keywords, operator_text, ig_account_id)

    conn = get_conn()
    conn.execute(
        "UPDATE unanswered_questions SET learned_fact_id=? WHERE id=?",
        (fact_id, pending["id"]),
    )
    conn.commit()
    conn.close()
    set_unanswered_group_resolved(ig_account_id, pending["norm_text"], True)
    return fact_id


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
    # "Javob topa olmadim, ism-familiya/raqam qoldiring" matni ilgari har doim
    # o'zbekcha ketardi, mijoz ruscha yozgan bo'lsa ham (real xato). Endi
    # mijoz tili aniqlanib, mos matn tanlanadi.
    "ALTER TABLE ig_accounts ADD COLUMN fallback_reply_ru TEXT",
    # Ba'zi akkauntlar (masalan bitta shifokorning shaxsiy Instagram'i) boshqa
    # operatorlarga umuman ko'rinmasligi kerak bo'lishi mumkin — faqat admin
    # ko'radi. Oddiy operatorlarga chiqadigan akkaunt ro'yxatida (/accounts)
    # shu bayrog'i 1 bo'lgan akkauntlar chiqarib tashlanadi.
    "ALTER TABLE ig_accounts ADD COLUMN hidden_from_operators INTEGER NOT NULL DEFAULT 0",
    # Ba'zi akkauntlar (masalan boshqa shifokorning shaxsiy sahifasi) o'zining
    # ALOHIDA OpenAI hisobidan (alohida to'lov) foydalanishi kerak bo'lishi
    # mumkin — umumiy .env'dagi LLM_API_KEY'dan emas. Bo'sh bo'lsa, umumiy
    # kalit ishlatilaveradi (orqaga mos — eski akkauntlar o'zgarmaydi).
    "ALTER TABLE ig_accounts ADD COLUMN llm_api_key TEXT",
    # AI kutish vaqti (operatorga ulgurish imkoni) ilgari BARCHA akkauntlar
    # uchun umumiy edi — lekin ba'zi akkauntda operator umuman kuzatib
    # turmaydi (masalan bitta shifokorning shaxsiy sahifasi), shunda kutish
    # faqat mijozni asossiz kutib qo'yadi. NULL — umumiy sozlamadan foydalanadi.
    "ALTER TABLE ig_accounts ADD COLUMN ai_delay_seconds_override INTEGER",
    # Ba'zi akkauntlar narx/sifat nisbati uchun BOSHQA modeldan foydalanishi
    # kerak bo'lishi mumkin (masalan arzonroq model sinovi) — umumiy
    # .env'dagi LLM_MODEL'dan mustaqil. Bo'sh bo'lsa, umumiy model ishlataveradi.
    "ALTER TABLE ig_accounts ADD COLUMN llm_model TEXT",
    # Ba'zi akkauntlar AI bilim bazasidan ishonchli javob topa olmasa,
    # qotib qolgan "operatorlarimiz bog'lanadi" matnini HAM yubormasdan,
    # butunlay jim turishni xohlashi mumkin (operator qo'lda ko'rib chiqadi).
    # 0 (standart) — eski xatti-harakat, fallback matn yuboriladi.
    "ALTER TABLE ig_accounts ADD COLUMN silent_on_unknown INTEGER NOT NULL DEFAULT 0",
    # Mijoz qo'ng'iroq so'raganda (yoki telefon raqamini yuborganda) beriladigan
    # javob. Ilgari u kodga qotib yozilgan edi ("Operatorlarimiz qo'ng'iroq
    # qilishadi") — operatori YO'Q akkauntlar uchun bu bajarilmaydigan va'da
    # bo'lib qolardi. Endi har bir akkaunt o'zi belgilaydi; bo'sh bo'lsa
    # avvalgi standart matn ishlatiladi.
    "ALTER TABLE ig_accounts ADD COLUMN callback_reply TEXT",
    # Kalit so'z qidiruvi hech narsa topmaganda ishlatiladigan yo'lni tanlaydi.
    # 0 (standart) — eski yo'l: model bilim bazasini o'qib, javob MATNINI
    # o'zi yozadi. Bu yo'l real production'da o'ylab topilgan javoblarga olib
    # kelgan (bazada yo'q ish vaqtini yozib qo'yish, shaxsiy tibbiy holat
    # haqida xulosa chiqarish, ichki qoidani oshkor qilish).
    # 1 — yangi yo'l (kb_selector.py): model faqat "qaysi fakt" degan RAQAMNI
    # tanlaydi, matn esa bazadan aynan olinadi + ishonchlilik darvozasi va
    # akkaunt lug'ati tekshiruvi ishlaydi. Har bir akkaunt uchun alohida
    # yoqiladi, shuning uchun eski akkauntlarning xatti-harakati o'zgarmaydi.
    "ALTER TABLE ig_accounts ADD COLUMN use_selector_engine INTEGER NOT NULL DEFAULT 0",
    # Akkaunt butunlay BOSHQA LLM provideridan foydalanishi mumkin (masalan
    # arzon/bepul vositachi). Ilgari manzil faqat global .env'dan olinardi,
    # shuning uchun bitta akkauntni boshqa providerga o'tkazish imkonsiz edi.
    # Bo'sh bo'lsa — umumiy .env'dagi LLM_BASE_URL ishlatiladi.
    "ALTER TABLE ig_accounts ADD COLUMN llm_base_url TEXT",
    # Asosiy model ishlamasa (provider band — bepul tarifda "provider capacity
    # is exhausted", bo'sh javob yoki yaroqsiz JSON) shu model sinab ko'riladi.
    # Token sarfini oshirmaydi: FAQAT birinchisi ishlamaganda chaqiriladi.
    "ALTER TABLE ig_accounts ADD COLUMN llm_fallback_model TEXT",
    # To'liq provider zanjiri (JSON ro'yxat): har biri O'Z manzili, kaliti,
    # modeli bilan BUTUNLAY BOSHQA provider bo'lishi mumkin (masalan OpenAI
    # -> Numes (bepul) -> mahalliy Ollama). Bo'sh bo'lsa, yuqoridagi yagona
    # llm_model/llm_fallback_model ishlatiladi (orqaga mos).
    "ALTER TABLE ig_accounts ADD COLUMN llm_chain TEXT",
    # Akkauntga xos ko'p bosqichli savol-javob oqimi (JSON ro'yxat):
    # har bir element {"trigger": [...], "steps": [...]} — mijoz trigger
    # iboralaridan birini yozsa, savollar birin-ketin so'raladi, oxirgi
    # savolga javob kelganda ism/telefon so'raladi (qabulga yozilish
    # oqimi bilan bir xil yakun). Bo'sh bo'lsa, bu funksiya o'chiq.
    "ALTER TABLE ig_accounts ADD COLUMN intake_flows TEXT",
    # AI izoh (comment)larga ham, DMlarga ham javob berardi — ba'zi
    # akkauntlar uchun bu noto'g'ri: izoh ostidagi SHARH (masalan rahmat
    # yoki tajriba ulashish, savol emas) ham savol deb tutilib, ALOQASIZ
    # tayyor javob (masalan "og'riqsiz" matni) yuborilib ketgan real holat
    # bor edi. Standart — YOQILGAN (eski xatti-harakat saqlanadi), faqat
    # kerak bo'lgan akkauntda o'chiriladi.
    "ALTER TABLE ig_accounts ADD COLUMN reply_to_comments INTEGER NOT NULL DEFAULT 1",
    # Operator qo'lda javob yozganda, o'sha savol-javob AVTOMATIK yangi
    # kb_fact sifatida o'rganiladi (auto_learn_fact_from_reply) — bu
    # ustun qaysi savol allaqachon shu tarzda o'rganilganini belgilaydi.
    "ALTER TABLE unanswered_questions ADD COLUMN learned_fact_id INTEGER REFERENCES kb_facts(id)",
    # Google Business Profile sharhlarini ko'rish/javob yozish uchun
    # uchinchi-tomon (SocialAPI.ai) orqali — Google'ning o'z API'si uchun
    # tasdiqlash talab qilinmaydi. FAQAT kerakli akkauntlarda to'ldiriladi
    # (hammasi uchun emas) — bo'sh bo'lsa, bu funksiya shunchaki o'chiq.
    "ALTER TABLE ig_accounts ADD COLUMN google_reviews_api_key TEXT",
    "ALTER TABLE ig_accounts ADD COLUMN google_reviews_account_id TEXT",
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


def get_kb_fact(fact_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM kb_facts WHERE id=?", (fact_id,)).fetchone()
    conn.close()
    return row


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
    """Faktni o'chiradi. Fakt operator javobidan avtomatik o'rganilgan bo'lsa
    (auto_learn_fact_from_reply), unga bog'langan savol ham bor.

    REGRESSIYA: bu bog'lanish (learned_fact_id) hisobga olinmagani uchun
    bunday faktni o'chirish FOREIGN KEY xatosi bilan 500 berardi, yopilmay
    qolgan ulanish esa bazani yozishga qulflab turardi — shu payt kelgan
    mijoz xabarlari saqlanmay qolishi mumkin edi.

    O'chirilgan fakt — noto'g'ri o'rganilgan fakt. Shuning uchun savol yana
    "Javobsiz savollar" ro'yxatiga qaytadi, lekin suhbatdan uziladi: aks holda
    operatorning shu suhbatdagi keyingi istalgan gapi yana shu savolning
    javobi sifatida o'rganilib ketardi."""
    conn = get_conn()
    conn.execute(
        "UPDATE unanswered_question_groups SET resolved=0, resolved_at=NULL WHERE EXISTS ("
        "  SELECT 1 FROM unanswered_questions uq WHERE uq.learned_fact_id=? "
        "  AND uq.ig_account_id=unanswered_question_groups.ig_account_id "
        "  AND uq.norm_text=unanswered_question_groups.norm_text)",
        (fact_id,),
    )
    conn.execute(
        "UPDATE unanswered_questions SET learned_fact_id=NULL, conversation_id=NULL WHERE learned_fact_id=?",
        (fact_id,),
    )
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


def get_kb_service(service_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM kb_services WHERE id=?", (service_id,)).fetchone()
    conn.close()
    return row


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


# Savol-qurilish so'zlari ("bilmoqchiman", "bor-yoqligini", "aytib
# yuboring" kabi) — bular savolning MAVZUSINI emas, shunchaki so'rash
# SHAKLINI bildiradi. auto_learn_fact_from_reply uchun MUHIM: agar bular
# ham "mazmunli so'z" deb hisoblansa, yangi o'rganilgan fakt deyarli
# HECH QACHON qayta mos kelmaydi — chunki kelajakda xuddi shu so'zlar
# bilan so'ralishi shart emas (masalan "3D rentgeningiz bormi?" o'rniga
# "3D rentgen bor-yoqligini bilmoqchiman" deb so'ralgan bo'lishi mumkin).
# Oddiy so'z-ro'yxati YETARLI EMAS (o'zbekcha qo'shimchalar juda ko'p
# xilma-xil), shuning uchun O'ZAK (prefiks) bo'yicha tekshiriladi.
_QUESTION_FILLER_ROOTS = [
    "bilmoqchi", "bilsa", "bilg", "ayt", "yubor", "sora", "degan",
    "bor-yoq", "boryoq", "yoqligini", "ekanmi", "qani", "qanaqa", "qalay",
]


def _is_question_filler(word: str) -> bool:
    return any(word.startswith(root) for root in _QUESTION_FILLER_ROOTS)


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


def _kb_service_candidates(text: str, ig_account_id: int):
    """Mijoz matniga mos kelishi mumkin bo'lgan BARCHA xizmatlarni, har
    biriga mos kelgan eng aniq kalit so'z/nom belgilari bilan qaytaradi:
    [(service, score, matched_words), ...]. `score` — mos kelgan kalit
    so'zdagi so'zlar soni (nom bo'yicha mos kelsa — 0, admin sinonimi
    bo'yicha mos kelsa — shu sinonimdagi so'zlar soni)."""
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

    candidates = []
    for service in services:
        score = None
        matched_words: set = set()
        for kw in (service["keywords"] or "").split(","):
            kw = _norm(kw.strip())
            if kw and _keyword_phrase_matches(kw, text_words):
                kw_words = set(kw.split())
                if score is None or len(kw_words) > score:
                    score = len(kw_words)
                    matched_words = kw_words
        if score is None:
            # Sinonim topilmasa, xizmat nomining AJRATUVCHI so'zlari bo'yicha
            # (imlo xatolarini kechirib) qidiriladi — bu admin kalit so'z
            # moslashuvidan doim PASTROQ ustunlikka ega (score 0).
            name_words = [
                w for w in _name_words(service["name"])
                if _is_identifying(w, 4) and word_counts.get(w, 0) == 1
            ]
            if name_words and _words_match(name_words, text_words, min_len=4):
                score = 0
                matched_words = set(name_words)
        if score is not None:
            candidates.append((service, score, matched_words))
    return candidates


def match_kb_service(text: str, ig_account_id: int):
    """ENG ANIQ bitta xizmatni qaytaradi (eski shartnoma — bir nechta
    joyda ishlatiladi). Bir nechta xizmat mos kelsa, `match_kb_services_all`
    orqali aniqlangan ro'yxatning birinchisi qaytariladi."""
    matches = match_kb_services_all(text, ig_account_id)
    return matches[0] if matches else None


def match_kb_services_all(text: str, ig_account_id: int):
    """Mijoz bir xabarda BIR NECHTA xizmat nomini aytishi mumkin (masalan
    "Implant S/t va sirkoniy qoplama qancha turadi?") — bular ALOHIDA,
    bir-biriga aloqasi yo'q xizmatlar bo'lsa, HAR IKKISI qaytarilishi
    kerak (aks holda mijoz savolining yarmiga javobsiz qoladi).

    REGRESSIYA (real production, dr_muhammadaliy): "Sirkoniy" va "Vinir
    sirkoniy" IKKI ALOHIDA xizmat, lekin ikkinchisining kalit so'zi
    birinchisining so'zini o'z ichiga oladi ("vinir sirkoniy" ⊃
    "sirkoniy"). Bunday holda ENG ANIQ (so'zlari KO'PROQ, ustki to'plam)
    moslik ustun bo'lishi, kamroq aniq (ustki to'plamga singib ketgan)
    moslik esa chiqarib tashlanishi kerak — aks holda bitta "vinir
    sirkoniy" degan xabar ikki xizmat (bir-biriga zid) sifatida
    qaytarilib ketardi."""
    candidates = _kb_service_candidates(text, ig_account_id)
    result = []
    for service, score, words in candidates:
        subsumed = any(
            other_words > words
            for other_service, other_score, other_words in candidates
            if other_service["id"] != service["id"]
        )
        if not subsumed:
            result.append(service)
    return result


def list_kb_doctors(ig_account_id: int):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM kb_doctors WHERE ig_account_id=? ORDER BY id", (ig_account_id,)).fetchall()
    conn.close()
    return rows


def get_kb_doctor(doctor_id: int):
    conn = get_conn()
    row = conn.execute("SELECT * FROM kb_doctors WHERE id=?", (doctor_id,)).fetchone()
    conn.close()
    return row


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

    # Admin kiritgan sinonimlar — bu ATAYLAB qo'yilgan, shuning uchun har doim
    # tekshiriladi (pastdagi "filial" himoyasi faqat avtomatik ism-moslashtirishga
    # tegishli).
    for doctor in doctors:
        for kw in (doctor["keywords"] or "").split(","):
            kw = _norm(kw.strip())
            if kw and _keyword_phrase_matches(kw, text_words):
                return doctor

    # Mijoz "filial" so'zini ishlatgan bo'lsa — bu deyarli har doim FILIAL/JOY
    # haqida savol (masalan "Oybek filialida KT bormi?"), biror shifokor haqida
    # emas — hatto filial nomi tasodifan biror shifokorning ismiga mos kelib
    # qolsa ham. Haqiqiy production xatosi: "Oybek filiali"dagi "Oybek" so'zi
    # "Yusubbayev Oybek ..." ismli shifokorga avtomatik bog'lanib, mijozga
    # noto'g'ri (shifokor jadvali) javob ketgan edi. Bilim bazasida filiallar
    # haqida alohida ma'lumot yo'q, shuning uchun bunday savolni operatorga
    # qoldirish (yoki AI bilim bazasidan javob izlashi) — noto'g'ri odamga
    # bog'lab qo'yishdan ANCHA xavfsizroq.
    if any(w.startswith("filial") for w in text_words):
        return None

    for doctor in doctors:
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


def set_ig_account_reply_to_comments(account_id: int, enabled: bool):
    """AI post ostidagi izohlarga (comment) javob yozsinmi. DMga bu
    tegmaydi — faqat 'comment' kanali uchun."""
    conn = get_conn()
    conn.execute("UPDATE ig_accounts SET reply_to_comments=? WHERE id=?", (1 if enabled else 0, account_id))
    conn.commit()
    conn.close()


def set_account_google_reviews(account_id: int, api_key: str, social_account_id: str):
    """SocialAPI.ai orqali Google Business Profile sharhlariga ulanish."""
    conn = get_conn()
    conn.execute(
        "UPDATE ig_accounts SET google_reviews_api_key=?, google_reviews_account_id=? WHERE id=?",
        (api_key.strip(), social_account_id.strip(), account_id),
    )
    conn.commit()
    conn.close()


def set_ig_account_replies(account_id: int, greeting: str, fallback: str, price_unknown: str = "", fallback_ru: str = ""):
    conn = get_conn()
    conn.execute(
        "UPDATE ig_accounts SET greeting_reply=?, fallback_reply=?, price_unknown_reply=?, fallback_reply_ru=? WHERE id=?",
        (greeting, fallback, price_unknown, fallback_ru, account_id),
    )
    conn.commit()
    conn.close()


# Uzbek kirill alifbosida YO'Q, faqat ruscha so'zlarda uchraydigan harf —
# shuning uchun uning borligi o'zi kuchli signal. Qolganlari — lotin/kirill
# ikkalasida ham uchraydigan, sof ruscha, o'zbekcha bilan tasodifan mos
# kelmaydigan so'zlar (_norm orqali ikkalasi ham bir xil lotin shaklga keladi).
_RUSSIAN_MARKERS = {
    "zdravstvuyte", "zdrastvuyte", "privet", "skolko", "pozhaluysta",
    "spasibo", "mozhno", "kogda", "vrach", "zapis", "zapisatsya",
    "rabotaete", "nuzhno", "stoit", "tsena", "kakoy", "kakaya", "kakie",
    "chto", "pochemu", "gde", "vy", "vas", "vam", "menya", "ochen",
}


def is_probably_russian(text: str) -> bool:
    """Mijoz xabari ruscha bo'lishi mumkinmi — qotib qolgan (fallback) javob
    matnini TO'G'RI tilda yuborish uchun ishlatiladi (aks holda ruscha
    yozgan mijozga o'zbekcha qotib qolgan matn ketib, real xatoga olib
    kelgan edi)."""
    if "ы" in text.lower():
        return True
    return bool(_words(text) & _RUSSIAN_MARKERS)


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


def set_account_hidden_from_operators(account_id: int, hidden: bool):
    conn = get_conn()
    conn.execute("UPDATE ig_accounts SET hidden_from_operators=? WHERE id=?", (1 if hidden else 0, account_id))
    conn.commit()
    conn.close()


def set_account_llm_key(account_id: int, llm_api_key: str):
    conn = get_conn()
    conn.execute("UPDATE ig_accounts SET llm_api_key=? WHERE id=?", (llm_api_key.strip() or None, account_id))
    conn.commit()
    conn.close()


def set_account_llm_model(account_id: int, llm_model: str):
    conn = get_conn()
    conn.execute("UPDATE ig_accounts SET llm_model=? WHERE id=?", (llm_model.strip() or None, account_id))
    conn.commit()
    conn.close()


def set_account_silent_on_unknown(account_id: int, silent: bool):
    conn = get_conn()
    conn.execute("UPDATE ig_accounts SET silent_on_unknown=? WHERE id=?", (1 if silent else 0, account_id))
    conn.commit()
    conn.close()


def set_account_llm_chain(account_id: int, chain: list):
    """To'liq provider zanjiri. `chain` — [{"base_url","api_key","model"}, ...]
    ro'yxati, birinchi ishlamasa ikkinchisi, u ishlamasa uchinchisi sinaladi."""
    conn = get_conn()
    conn.execute(
        "UPDATE ig_accounts SET llm_chain=? WHERE id=?",
        (json.dumps(chain, ensure_ascii=False) if chain else None, account_id),
    )
    conn.commit()
    conn.close()


def set_account_intake_flows(account_id: int, flows: list):
    """Akkauntga xos ko'p bosqichli oqim(lar). `flows` —
    [{"trigger": [...], "steps": [...]}, ...] ro'yxati."""
    conn = get_conn()
    conn.execute(
        "UPDATE ig_accounts SET intake_flows=? WHERE id=?",
        (json.dumps(flows, ensure_ascii=False) if flows else None, account_id),
    )
    conn.commit()
    conn.close()


def set_account_llm_provider(account_id: int, base_url: str, fallback_model: str = ""):
    """Akkauntning LLM provideri manzili va zahira modeli."""
    conn = get_conn()
    conn.execute(
        "UPDATE ig_accounts SET llm_base_url=?, llm_fallback_model=? WHERE id=?",
        (base_url.strip(), fallback_model.strip(), account_id),
    )
    conn.commit()
    conn.close()


def set_account_use_selector_engine(account_id: int, enabled: bool):
    conn = get_conn()
    conn.execute(
        "UPDATE ig_accounts SET use_selector_engine=? WHERE id=?",
        (1 if enabled else 0, account_id),
    )
    conn.commit()
    conn.close()


def grant_account_to_user(user_id: int, ig_account_id: int):
    conn = get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO user_ig_accounts (user_id, ig_account_id) VALUES (?, ?)",
        (user_id, ig_account_id),
    )
    conn.commit()
    conn.close()


def revoke_account_from_user(user_id: int, ig_account_id: int):
    conn = get_conn()
    conn.execute(
        "DELETE FROM user_ig_accounts WHERE user_id=? AND ig_account_id=?", (user_id, ig_account_id)
    )
    conn.commit()
    conn.close()


def get_allowed_account_ids(user_id: int):
    """None — cheklov yo'q (odatdagi, yashirin bo'lmagan barcha akkauntlarni
    ko'radi). Bo'sh bo'lmagan to'plam qaytsa — FAQAT shu akkauntlarni ko'radi,
    boshqa hech narsani (yashirin bo'lmaganlarini ham)."""
    conn = get_conn()
    rows = conn.execute("SELECT ig_account_id FROM user_ig_accounts WHERE user_id=?", (user_id,)).fetchall()
    conn.close()
    if not rows:
        return None
    return {r["ig_account_id"] for r in rows}


def get_user_account_id(user_id: int) -> int | None:
    """Foydalanuvchi mahkamlangan YAGONA akkaunt (ko'p mijozli rejim).

    None qaytsa — foydalanuvchi hech qaysi akkauntga mahkamlanmagan, ya'ni
    platforma admini: barcha akkauntlarni ko'radi. Mijoz tarafidagi har bir
    foydalanuvchi (owner ham, operator ham) ANIQ bitta akkauntga
    mahkamlanadi — shu bog'lama ajratishning yagona manbai."""
    allowed = get_allowed_account_ids(user_id)
    if not allowed:
        return None
    return min(allowed)


def bind_user_to_account(user_id: int, ig_account_id: int):
    """Foydalanuvchini bitta akkauntga mahkamlaydi (avvalgilari o'chiriladi)."""
    conn = get_conn()
    conn.execute("DELETE FROM user_ig_accounts WHERE user_id=?", (user_id,))
    conn.execute(
        "INSERT INTO user_ig_accounts (user_id, ig_account_id) VALUES (?, ?)",
        (user_id, ig_account_id),
    )
    conn.commit()
    conn.close()


def list_users_for_account(ig_account_id: int):
    """FAQAT shu akkauntga mahkamlangan foydalanuvchilar."""
    conn = get_conn()
    rows = conn.execute(
        "SELECT u.id, u.username, u.role, u.created_at FROM users u "
        "JOIN user_ig_accounts ua ON ua.user_id = u.id "
        "WHERE ua.ig_account_id = ? ORDER BY u.id",
        (ig_account_id,),
    ).fetchall()
    conn.close()
    return rows


def accessible_ig_accounts(user_id: int, role: str):
    """Foydalanuvchi ko'rishi mumkin bo'lgan IG akkauntlar ro'yxati.

    MUHIM: "hidden_from_operators" bilan belgilangan akkaunt ADMINDAN ham
    yashiriladi — faqat user_ig_accounts orqali ANIQ ruxsat berilgan
    foydalanuvchi (masalan shu akkauntning egasi) ko'radi. Bunday akkauntni
    boshqarish (bilim bazasi, AI javoblari) uchun admin panel orqali emas,
    to'g'ridan-to'g'ri server orqali ishlash kerak bo'ladi — bu ataylab
    shunday, chunki maqsad shu akkauntni HAMMA (admin ham) ko'rmasligi."""
    rows = list_ig_accounts()
    allowed = get_allowed_account_ids(user_id)
    if allowed is not None:
        # Ruxsat ro'yxati bor — FAQAT shu akkauntlarni ko'radi, boshqa
        # hech narsani (hatto yashirin bo'lmaganlarini ham).
        return [r for r in rows if r["id"] in allowed]
    return [r for r in rows if not r["hidden_from_operators"]]


def can_access_ig_account(user_id: int, role: str, ig_account_id: int) -> bool:
    allowed = get_allowed_account_ids(user_id)
    if allowed is not None:
        return ig_account_id in allowed
    acc = get_ig_account(ig_account_id)
    return bool(acc) and not acc["hidden_from_operators"]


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
    """REGRESSIYA: akkauntga mahkamlangan foydalanuvchini o'chirish
    user_ig_accounts'dagi bog'lama tufayli FOREIGN KEY xatosi bilan 500
    berardi — klinika egasi o'z operatorini umuman o'chira olmasdi."""
    conn = get_conn()
    conn.execute("DELETE FROM user_ig_accounts WHERE user_id=?", (user_id,))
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


def recent_own_message_matches(conversation_id: int, text: str, seconds: int = 30) -> bool:
    """Shu suhbatda, OXIRGI `seconds` soniya ichida, biz o'zimiz (AI yoki
    operator) AYNAN shu matnni yuborganmizmi?

    MUHIM: Instagram'ning sinxron yuborish javobidagi xabar ID'si
    ("new_ig_dm_itd:...") va keyinroq webhook orqali kelgan "echo"
    hodisasining ID'si ("ig_item:...") BUTUNLAY BOSHQA formatda — bir xil
    xabar uchun ikki xil ID tizimi (real production'da kuzatilgan, raw_id
    solishtirish orqali hech qachon mos kelmaydi). Shuning uchun dublikatni
    ID emas, matn+vaqt bo'yicha aniqlaymiz: agar biz aynan shu matnni
    yaqinda yuborgan bo'lsak, bu "echo" o'sha xabarning o'zi — operator
    Instagram ilovasidan boshqa narsa yozmagan."""
    conn = get_conn()
    row = conn.execute(
        "SELECT sent_at FROM messages WHERE conversation_id=? AND sender_type='operator' AND text=? "
        "ORDER BY id DESC LIMIT 1",
        (conversation_id, text),
    ).fetchone()
    conn.close()
    if not row:
        return False
    try:
        sent_at = datetime.strptime(row["sent_at"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return False
    return (datetime.now(timezone.utc) - sent_at).total_seconds() <= seconds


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
