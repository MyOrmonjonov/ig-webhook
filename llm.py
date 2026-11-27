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


def enabled() -> bool:
    """Kalit berilganmi. Berilmagan bo'lsa tizim LLM'siz ham to'liq ishlaydi."""
    return bool(api_key())


def _post(messages: list[dict], max_tokens: int, json_mode: bool) -> str:
    key = api_key()
    if not key:
        raise LLMError("LLM_API_KEY .env'da berilmagan")

    payload = {"model": model(), "messages": messages, "max_completion_tokens": max_tokens}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    try:
        resp = requests.post(
            f"{base_url()}/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json=payload,
            timeout=timeout(),
        )
    except requests.RequestException as e:
        raise LLMError(f"tarmoq xatosi: {e}") from e

    if resp.status_code != 200:
        # Balans tugashi (429 insufficient_quota) va noto'g'ri kalit (401) shu
        # yerga tushadi — chaqiruvchi tomon buni ushlab, operatorga qoldiradi.
        raise LLMError(f"HTTP {resp.status_code}: {resp.text[:300]}")

    try:
        return resp.json()["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, ValueError) as e:
        raise LLMError(f"kutilmagan javob shakli: {resp.text[:300]}") from e


def chat_text(system: str, user: str, max_tokens: int = 400) -> str:
    """Oddiy matnli javob."""
    return _post(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        max_tokens,
        json_mode=False,
    ).strip()


def chat_json(system: str, user: str, max_tokens: int = 400) -> dict:
    """JSON javob. Model baribir yaroqsiz JSON qaytarsa LLMError beradi."""
    raw = _post(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        max_tokens,
        json_mode=True,
    )
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        raise LLMError(f"JSON o'qib bo'lmadi: {raw[:300]}") from e
    if not isinstance(parsed, dict):
        raise LLMError(f"JSON obyekt kutilgandi, {type(parsed).__name__} keldi")
    return parsed
