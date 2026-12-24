# Yangi dizayn

Kirish sahifasi (3D minora) va operator panelining yangi ko'rinishi. Eski
sahifalarning API'si va bazasi bilan ishlaydi.

## Qanday ulangan

- `app.py` dagi "Yangi dizayn" bloki `render_template()` ga shablonni avval
  `templates/dizayn/` dan qidirishni aytadi. `kb.html`, `ai.html` va
  boshqalar o'sha yerdan topiladi, eski `templates/*.html` joyida turibdi.
- Hamma sahifa bitta shablon: `templates/dizayn/_sayt.html`. Qaysi bo'lim
  ochilishini `bolim` aytadi.
- Menyu va tugmalar foydalanuvchining roliga qarab chiqadi: `app.py` dagi
  `dizayn_menyusi()`. Platforma admini hammasini, klinika egasi (`owner`)
  "Operatorlar"dan tashqari hammasini, oddiy operator faqat Inbox'ni ko'radi.
  Bu faqat ko'rinish, haqiqiy tekshiruv route'larda.
- Fayllar `/dizayn/<deploy belgisi>/...` manzilidan olinadi (`dizayn_fayli()`).
  Belgi har deploy'da yangi, shuning uchun brauzer keshida eskisi qolib ketmaydi.
- Yangi API bitta: `POST /settings/kb-test` ("Savolni sinab ko'ring" oynasi).
  Hech kimga xabar yubormaydi, bazaga yozmaydi.

**Eski ko'rinishga qaytish:** `.env` ga `DIZAYN=eski` deb yozib, qayta ishga
tushirish kifoya.

## Fayllar

| Fayl | Nima |
|---|---|
| `css/sayt.css` | Butun ko'rinish: ranglar, shrift, joylashuv, qorong'i mavzu, telefon |
| `css/ulash.css` | Haqiqiy tizimga ulanganda qo'shilgan mayda qismlar |
| `js/sayt.js` | Kirish sahifasi, login, 3D sahnani joylash, manzillar |
| `js/minora.js` | 3D sahnaning o'zi |
| `js/panel.js` | Menyu, akkaunt tanlash, chaqiruv ovozi |
| `js/inbox.js` … `js/statistika.js` | Har bir bo'lim o'z faylida |
| `js/umumiy.js` | Vaqt, matn, server bilan aloqa, oynalar |
| `assets/minora.png` | 3D model. Rasm emas: PNG ichiga siqilgan `.glb`, uni rasm sifatida qayta saqlamang |
| `vendor/three.min.js` | three.js (faqat kerakli qismi) |

`sayt.css`, `minora.js`, `vendor/`, `fonts/`, `assets/` tasdiqlangan dizaynning
o'zi. Ularni qayta chizmang va soddalashtirmang.

## Qoidalar

- Mijozdan kelgan har qanday matn sahifaga `h()` orqali chiqadi (`umumiy.js`).
  `innerHTML` ga to'g'ridan-to'g'ri qo'yilsa, mijoz xabaridagi kod panelda
  ishlab ketadi.
- `AI_BOT_NAME` (`app.py`) o'zgarsa, `umumiy.js` dagi `AI_NOMI` ham o'zgaradi.
- `try_ai_auto_reply()` dagi tekshirish tartibi o'zgarsa, `api_kb_test()` ham
  o'zgaradi. Farq qilsa, `tests/test_dizayn.py` xato beradi:
  `python -m unittest discover -s tests`
- Operator javobidan AI o'zi fakt o'rgansa (`auto_learn_fact_from_reply()`),
  Inbox buni javob ostida ko'rsatadi: "Ko'rib chiqish" va "O'rganmasin".
- Yangi sahifa qo'shilsa: `templates/dizayn/` ga bir qatorlik shablon,
  `app.py` dagi `DIZAYN_BOLIMLARI` ga manzili (faqat platforma admini ko'rsa,
  `DIZAYN_FAQAT_ADMIN` ga ham), `panel.js` dagi `NAV` va `BOLIM` ga nomi.
