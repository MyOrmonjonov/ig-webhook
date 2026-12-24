"""LLM provider — bitta joyda.

Avval Ollama (qwen2.5:3b) ishlatilardi: u serverda 1.9GB model yuklab turardi,
o'zbek tilida ishonchsiz edi va javob berish uchun kompyuterdagi ngrok tunneliga
bog'liq edi. Hammasi shu modulga ko'chirildi.

Nima uchun SDK emas, oddiy HTTP: `/chat/completions` shakli amalda standart —
OpenAI, OpenRouter, vositachi servislar va hatto Ollama ham uni tushunadi.
Shu sababli provider almashtirish uchun KODGA TEGILMAYDI, faqat .env'dagi
uch qator o'zgartiriladi:

    LLM_BASE_URL=https://api.openai.com/v1
    LLM_API_KEY=sk-...
    LLM_MODEL=gpt-6.2-sol-healthcare

Loyihada `requests` allaqachon ishlatiladi (Graph API uchun), shuning uchun
yangi kutubxona qo'shilmadi.
"""
import json
import logging
import os
import time

import requests

log = logging.getLogger("ijm")

# Model tanlovi real sinovdan keyin: `gpt-5.4-mini` ruscha javobga arman
# alifbosini aralashtirib yubordi, `gpt-6.2-sol-healthcare` esa to'rtta
# sinovdan ham toza o'tdi (narx o'ylab topmaslik, dori tavsiya qilmaslik,
# toza ruscha, tibbiy xavfni o'zi ogohlantirish).
DEFAULT_MODEL = "gpt-6.2-sol-healthcare"
DEFAULT_BASE_URL = "https://api.openai.com/v1"

# MUHIM: sozlamalar modul yuklanganda emas, CHAQIRILGANDA o'qiladi. app.py
# `import llm`ni `load_dotenv()`dan oldin bajaradi — modul darajasida o'qilsa,
# .env hali yuklanmagan bo'lib, kalit har doim bo'sh ko'rinadi.


def base_url() -> str:
    return os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")


def api_key() -> str:
    return os.environ.get("LLM_API_KEY", "").strip()


def model() -> str:
    return os.environ.get("LLM_MODEL", "").strip() or DEFAULT_MODEL


def timeout() -> int:
    return int(os.environ.get("LLM_TIMEOUT", "45"))


class LLMError(Exception):
    """LLM chaqiruvi muvaffaqiyatsiz tugadi (tarmoq, limit, balans, xato javob)."""


def enabled(api_key_override: str | None = None) -> bool:
    """Kalit berilganmi. Berilmagan bo'lsa tizim LLM'siz ham to'liq ishlaydi."""
    return bool(api_key_override or api_key())


# Vaqtinchalik xatolar — qayta urinsa o'tib ketadi. Bepul/umumiy tarifdagi
# providerlar ("provider capacity is exhausted") aynan 429 qaytaradi, va
# real sinovda 14 chaqiruvdan 5 tasi shu holatga tushgan — qayta urinish
# bo'lmasa, mijoz javobsiz qolardi.
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}

# Balans tugashi (402) yoki kalit xatosi (401) — qayta urinishdan foyda yo'q.
_PERMANENT_STATUS = {400, 401, 402, 403, 404}


def _post(
    messages: list[dict],
    max_tokens: int,
    json_mode: bool,
    api_key_override: str | None = None,
    model_override: str | None = None,
    base_url_override: str | None = None,
    retries: int = 3,
) -> str:
    # api_key_override — ba'zi akkauntlar (masalan boshqa shifokorning shaxsiy
    # sahifasi) o'zining ALOHIDA OpenAI hisobidan (alohida to'lov/balans)
    # foydalanishi kerak bo'lishi mumkin — umumiy .env kalitidan emas.
    #
    # base_url_override — akkaunt butunlay BOSHQA provider ishlatishi mumkin
    # (masalan arzon/bepul vositachi). Avval manzil faqat global .env'dan
    # olinardi, shuning uchun bitta akkauntni boshqa providerga o'tkazish
    # imkonsiz edi.
    key = (api_key_override or "").strip() or api_key()
    if not key:
        raise LLMError("LLM_API_KEY .env'da berilmagan")

    url = (base_url_override or "").strip().rstrip("/") or base_url()
    used_model = (model_override or "").strip() or model()
    payload = {"model": used_model, "messages": messages, "max_completion_tokens": max_tokens}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    resp = None
    for attempt in range(retries + 1):
        try:
            resp = requests.post(
                f"{url}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=payload,
                timeout=timeout(),
            )
        except requests.RequestException as e:
            if attempt >= retries:
                raise LLMError(f"tarmoq xatosi: {e}") from e
            time.sleep(1.5 * (attempt + 1))
            continue

        if resp.status_code in _RETRYABLE_STATUS and attempt < retries:
            log.info(
                "[LLM] %s HTTP %s — qayta urinish (%s/%s)",
                used_model, resp.status_code, attempt + 1, retries,
            )
            time.sleep(1.5 * (attempt + 1))
            continue
        break

    if resp is None:
        raise LLMError("javob olinmadi")

    if resp.status_code != 200:
        # Balans tugashi (402/429 insufficient_quota) va noto'g'ri kalit (401)
        # shu yerga tushadi — chaqiruvchi tomon buni ushlab, operatorga qoldiradi.
        raise LLMError(f"HTTP {resp.status_code}: {resp.text[:300]}")

    try:
        content = resp.json()["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, ValueError) as e:
        raise LLMError(f"kutilmagan javob shakli: {resp.text[:300]}") from e

    if not content.strip():
        # "O'ylovchi" (reasoning) modellar butun token chegarasini ichki
        # fikrlashga sarflab, content'ni BO'SH qoldirishi mumkin (real xato:
        # max_tokens=60 bilan "JSON o'qib bo'lmadi:"). Aniq xato beramiz —
        # shunda zanjirdagi zahira model ishga tushadi.
        raise LLMError(f"{used_model}: bo'sh javob (token chegarasi kichik bo'lishi mumkin)")
    return content


def chat_text(
    system: str, user: str, max_tokens: int = 400,
    api_key_override: str | None = None, model_override: str | None = None,
    base_url_override: str | None = None,
) -> str:
    """Oddiy matnli javob."""
    return _post(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        max_tokens,
        json_mode=False,
        api_key_override=api_key_override,
        model_override=model_override,
        base_url_override=base_url_override,
    ).strip()


def chat_json(
    system: str, user: str, max_tokens: int = 400,
    api_key_override: str | None = None, model_override: str | None = None,
    base_url_override: str | None = None, fallback_model: str | None = None,
    candidates: list[dict] | None = None,
) -> dict:
    """JSON javob. Model baribir yaroqsiz JSON qaytarsa LLMError beradi.

    Ikki xil zanjir ishlatish mumkin:

    1) `fallback_model` — ESKI, oddiy holat: bitta provider (bir xil
       manzil/kalit), ikkinchi model nomi bilan qayta urinadi.

    2) `candidates` — TO'LIQ zanjir: har biri O'Z manzili, kaliti va
       modeli bilan BUTUNLAY BOSHQA provider bo'lishi mumkin (masalan
       OpenAI -> Numes (bepul) -> mahalliy Ollama). Har biri
       {"base_url": ..., "api_key": ..., "model": ...} ko'rinishida;
       `base_url`/`api_key` bo'sh qoldirilsa, shu BOSQICH uchun global
       .env sozlamasi ishlatiladi — bu holatda `api_key_override`/
       `base_url_override` parametrlari E'TIBORGA OLINMAYDI (aks holda
       akkauntning boshqa provider kaliti noto'g'ri bosqichga sirpanib
       kirib ketishi mumkin edi).

    Ikkisi ham token sarfini oshirmaydi: keyingisi FAQAT oldingisi
    ishlamaganda (provider band, bo'sh javob, yaroqsiz JSON, tarmoq
    xatosi) chaqiriladi.
    """
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]

    if candidates:
        # MUHIM: har bir bosqich MUSTAQIL — bo'sh base_url/api_key shu
        # BOSQICH uchun "global .env" degani, tashqi api_key_override/
        # base_url_override'ga QARAMAYDI. Aks holda (masalan) birinchi
        # bosqich "OpenAI, bo'sh=global" deb mo'ljallangan bo'lsa-yu,
        # tashqaridan akkauntning BOSHQA provider kaliti (masalan Numes)
        # berilgan bo'lsa, u sirpanib kirib, OpenAI manziliga Numes
        # kaliti bilan murojaat qilinib, 401 bilan yiqilardi.
        chain = [
            {
                "base_url": (c.get("base_url") or "").strip(),
                "api_key": (c.get("api_key") or "").strip(),
                "model": (c.get("model") or "").strip(),
            }
            for c in candidates
        ]
    else:
        chain = [{"base_url": base_url_override or "", "api_key": api_key_override or "", "model": model_override or ""}]
        if (fallback_model or "").strip():
            chain.append({"base_url": base_url_override or "", "api_key": api_key_override or "", "model": fallback_model})

    last_error: Exception | None = None
    for index, step in enumerate(chain):
        label = step["model"] or model()
        try:
            raw = _post(
                messages, max_tokens, json_mode=True,
                api_key_override=step["api_key"] or None,
                model_override=step["model"] or None,
                base_url_override=step["base_url"] or None,
            )
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise LLMError(f"JSON obyekt kutilgandi, {type(parsed).__name__} keldi")
            if index > 0:
                log.info("[LLM] zanjirdagi %d-provider ishlatildi: %s", index + 1, label)
            return parsed
        except json.JSONDecodeError as e:
            last_error = LLMError(f"JSON o'qib bo'lmadi: {raw[:300]}")
            log.warning("[LLM] %s yaroqsiz JSON qaytardi: %s", label, e)
        except LLMError as e:
            last_error = e
            log.warning("[LLM] %s ishlamadi: %s", label, e)
        if index < len(chain) - 1:
            log.info("[LLM] zanjirdagi keyingi providerga o'tilyapti: %s", chain[index + 1]["model"] or model())

    raise last_error if last_error else LLMError("LLM chaqiruvi muvaffaqiyatsiz")
