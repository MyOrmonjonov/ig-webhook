# Ijtimoiy Javob Markazi

Instagram komment, DM va story-javoblarini bitta operator panelida yig'adi,
AI yordamida tez-tez so'raladigan savollarga avtomatik javob beradi (faqat
tasdiqlangan ma'lumotlardan, hech qachon o'ylab topmaydi), va operatorlar
samaradorligini (FRT/TTR/SLA, AI sifat bali) kuzatib boradi.

## Xususiyatlar

- **Yagona inbox** — komment, DM, story-javoblar bitta ro'yxatda
- **Ko'p akkaunt** — bir nechta Instagram Business akkauntini bitta panelda
  parallel boshqarish (har birining o'z bilim bazasi, o'z AI holati)
- **Tuzilgan bilim bazasi** — Faktlar / Xizmatlar / Shifokorlar jadvallari,
  admin panelidan to'ldiriladi. Mos kelmasa, AI operatorga qoldiradi (hech
  qachon o'zidan javob o'ylab topmaydi)
- **AI avtojavob** — kalit so'z/nom mos kelsa (kichik imlo xatolarini ham
  kechiradi), Ollama'ga umuman murojaat qilmasdan zudlik bilan javob beradi
- **AI sifat nazorati** — har bir operator (va AI) javobi alohida Ollama
  chaqiruvi orqali baholanadi (ohang, to'liqlik), shubhali javoblar bayroq
  bilan belgilanadi
- **Statistika** — FRT, TTR, SLA, suhbatlar dinamikasi, operatorlar reytingi

## 1. O'rnatish

```bash
git clone https://github.com/MyOrmonjonov/ig-webhook.git
cd ig-webhook
pip install -r requirements.txt
cp .env.example .env
```

`.env` faylni ochib to'ldiring (hech qayerga, hech kimga yubormang,
`.gitignore`da allaqachon chetlab o'tilgan):

| O'zgaruvchi | Qayerdan olinadi |
|---|---|
| `APP_SECRET` | Meta Developer → App settings → Basic → "Show" |
| `ACCESS_TOKEN` | Instagram Business akkaunt uchun Page/System User tokeni |
| `VERIFY_TOKEN` | O'zingiz o'ylab topgan matn (Meta webhook sozlamasida xuddi shu qiymat kiritiladi) |
| `IG_BUSINESS_ID` | Instagram Business Account ID |
| `SECRET_KEY` | Tasodifiy matn: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `PORT` | Lokal ishga tushirish porti (ixtiyoriy, standart 5000) |
| `OLLAMA_HOST` | Ollama manzili (ixtiyoriy, standart `http://localhost:11434`) |

## 2. Lokal ishga tushirish

```bash
python app.py
```

`http://localhost:5000` ga kiring — birinchi marta ochganda admin
akkaunt yaratish so'raladi (login/parol o'zingiz tanlaysiz).

**Muhim:** mijozga yuboriladigan javoblar uchun LLM ISHLATILMAYDI — javob
har doim admin to'ldirgan jadvallardan yoki qat'iy yozilgan matndan olinadi.
Shuning uchun model qanchalik zaif bo'lsa ham, mijozga o'ylab topilgan
("hallyutsinatsiya") javob ketmaydi.

Ollama faqat **ichki sifat bahosi** uchun kerak (operator javoblarini
baholash). Usiz ham tizim to'liq ishlaydi — faqat "AI sifat bali"
ko'rsatkichi bo'sh qoladi:

```bash
ollama pull qwen2.5:3b
```

## 3. Meta webhook ulash

Tashqaridan (Instagram'dan) xabar qabul qilish uchun serverni internetga
ochish kerak — lokal sinovda [ngrok](https://ngrok.com) orqali:

```bash
ngrok http 5000
```

Meta Developer panelida (Instagram mahsuloti → Webhooks):

- **Callback URL**: `https://<tunnel-manzili>/webhook`
- **Verify token**: `.env` dagi `VERIFY_TOKEN` bilan bir xil
- `comments` va `messages` fieldlariga obuna bo'linadi (object-level —
  `POST /{ig-business-id}/subscribed_apps?subscribed_fields=comments,messages`)

## 4. Docker orqali serverga joylash

```bash
docker build -t ig-webhook .
docker run -d --name ig-webhook --restart unless-stopped \
  --network host \
  -v $(pwd)/inbox.db:/app/inbox.db \
  --env-file .env \
  ig-webhook
```

`--network host` Ollama lokal portga (`127.0.0.1:11434`) ulanish uchun
kerak. Agar Ollama boshqa kompyuterda ishlasa, `OLLAMA_HOST`ni o'sha
kompyuterga ochilgan manzilga (masalan ngrok tunnel) o'rnating.

## 5. Ko'p akkaunt qo'shish

Birinchi akkaunt `.env`dagi `ACCESS_TOKEN`/`IG_BUSINESS_ID`dan avtomatik
ro'yxatga olinadi. Qo'shimcha akkauntlarni bazaga to'g'ridan-to'g'ri
qo'shish mumkin:

```python
import db
db.seed_ig_account("Akkaunt nomi", "<ig_business_id>", "<access_token>")
```

## Eslatmalar

- DM'ga javob berish mijoz xabar yozgandan keyingi **24 soat** ichida
  bo'lishi kerak — bu Meta'ning o'z cheklovi.
- `inbox.db` (suhbatlar tarixi) va `.env` repoga qo'shilmagan — ular
  haqiqiy mijoz ma'lumotlari va maxfiy kalitlarni o'z ichiga oladi.
