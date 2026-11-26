# IG Webhook — Unified Inbox (MVP, 1-bosqich)

Instagram komment va DM'larini qabul qiladi, bazaga (`inbox.db`, SQLite) yozadi
va operator javobini orqaga Instagram'ga yuboradi.

## 1. O'rnatish

```
pip install -r requirements.txt
cp .env.example .env
```

`.env` faylni ochib quyidagilarni to'ldiring (hech kimga, hech qayerga yubormang):

- `APP_SECRET` — Meta Developer → App settings → Basic → "Show"
- `ACCESS_TOKEN` — Page/Instagram access token
- `VERIFY_TOKEN` — o'zingiz o'ylab topgan matn, masalan `yusuf_webhook_2026`
- `IG_BUSINESS_ID` — Instagram Business Account ID

## 2. Serverni ishga tushirish

```
python app.py
```

Boshqa terminalda tunnel oching:

```
ngrok http 5000
```

Chiqqan `https://xxxx.ngrok-free.app` manzilini saqlab qo'ying.

## 3. Meta panelda webhook ulash

Meta Developer panelida (Instagram mahsuloti → Webhooks):

- **Callback URL**: `https://xxxx.ngrok-free.app/webhook`
- **Verify token**: `.env` dagi `VERIFY_TOKEN` bilan bir xil
- "Verify and save" bosiladi (server shu payt ishlab turishi kerak)
- `comments` va `messages` fieldlariga obuna bo'linadi

## 4. Sinov

- O'zingizning Instagram postingizga komment yozing, yoki akkauntga DM yuboring.
- Terminalda `[IN] comment | conv=1 | ...` yoki `[IN] dm | conv=2 | ...` ko'rinishi kerak.
- Suhbatlar ro'yxati: `GET http://localhost:5000/conversations`
- Suhbat xabarlari: `GET http://localhost:5000/conversations/1/messages`
- Javob yuborish (operator): 
  ```
  POST http://localhost:5000/conversations/1/reply
  Content-Type: application/json

  { "text": "Salom, savolingizga javob..." }
  ```

## Eslatma

- DM'ga javob berish uchun mijoz xabar yozgandan keyingi **24 soat** ichida bo'lishi kerak — Meta cheklovi.
- Bu MVP operator panelisiz (frontend'siz) ishlaydi — hozircha `curl`/Postman orqali javob yuboriladi. Keyingi bosqichda shu API ustiga veb panel qo'shiladi.
