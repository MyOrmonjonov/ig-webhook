async function api(path, options) {
  const res = await fetch(path, options);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error || `${path} -> ${res.status}`);
  return body;
}

let accountFilter = "";
try { accountFilter = localStorage.getItem("inbox_account") || ""; } catch (_) { /* yo'q */ }

let currentAccountId = null;
let allAccounts = [];

function showAiMessage(message) {
  const box = document.getElementById("aiFormError");
  box.textContent = message;
  box.hidden = false;
  setTimeout(() => { box.hidden = true; }, 4000);
}

async function wireAccountSelect() {
  // Akkaunt tanlagich sidebar'da UMUMIY — Inbox, Bilim bazasi va shu sahifada
  // bitta xil elementga ("accountSelect") va bitta xil localStorage kalitiga
  // ("inbox_account") tayanadi, shuning uchun qayerda tanlasangiz ham hammasi
  // o'sha akkauntga qarab ishlaydi.
  const select = document.getElementById("accountSelect");
  allAccounts = await api("/accounts");
  // Mijoz tarafidagi foydalanuvchiga bitta akkaunt tegishli — unda akkaunt
  // tanlash elementi umuman ko'rinmasligi kerak (tanlaydigan narsa yo'q).
  if (allAccounts.length <= 1) {
    const sw = select.closest(".account-switch");
    if (sw) sw.style.display = "none";
  }

  // AI sozlamalari har doim ANIQ bitta akkauntga tegishli — "Barcha
  // akkauntlar" degan umumiy variant bu yerda ma'nosiz.
  select.innerHTML = allAccounts.map((a) => `<option value="${a.id}">${a.label}</option>`).join("");

  const chosen = allAccounts.find((a) => String(a.id) === accountFilter) || allAccounts[0];
  currentAccountId = chosen ? chosen.id : null;
  if (chosen) select.value = String(chosen.id);
  updateAccountBadge(chosen);

  select.addEventListener("change", async () => {
    accountFilter = select.value;
    try { localStorage.setItem("inbox_account", accountFilter); } catch (_) { /* yo'q */ }
    const next = allAccounts.find((a) => String(a.id) === accountFilter);
    currentAccountId = next ? next.id : null;
    updateAccountBadge(next);
    await loadAiSettings();
  });
}

function updateAccountBadge(account) {
  const badge = document.getElementById("aiPanelAccountBadge");
  if (badge) badge.textContent = account ? `· ${account.label}` : "";
}

async function loadAiSettings() {
  if (!currentAccountId) return;
  try {
    const data = await api(`/settings/ai?account=${currentAccountId}`);
    document.getElementById("aiEnabledToggle").checked = data.enabled;
    document.getElementById("aiEnabledLabel").textContent = data.enabled ? "Yoqilgan" : "O'chirilgan";
    // MUHIM: bo'sh maydonga standart matnni VALUE sifatida TO'LDIRMAYMIZ —
    // shunday qilinganda, admin hech narsa o'zgartirmasdan "Saqlash"ni bossa,
    // o'sha standart matn bazaga haqiqiy qiymat sifatida yozilib qolgan edi
    // (haqiqiy xato). Standart matn faqat kulrang placeholder sifatida
    // ko'rsatiladi — maydon haqiqatda bo'sh qoladi.
    document.getElementById("greetingReply").value = data.greeting_reply || "";
    document.getElementById("greetingReply").placeholder = data.greeting_reply_placeholder || "";
    document.getElementById("fallbackReply").value = data.fallback_reply || "";
    document.getElementById("fallbackReply").placeholder = data.fallback_reply_placeholder || "";
    document.getElementById("fallbackReplyRu").value = data.fallback_reply_ru || "";
    document.getElementById("fallbackReplyRu").placeholder = data.fallback_reply_ru_placeholder || "";
    document.getElementById("priceUnknownReply").value = data.price_unknown_reply || "";
    document.getElementById("priceUnknownReply").placeholder = data.price_unknown_reply_placeholder || "";
    document.getElementById("whatsappPhoneId").value = data.whatsapp_phone_number_id || "";
    document.getElementById("whatsappToken").value = "";
    document.getElementById("whatsappTokenStatus").textContent = data.whatsapp_access_token_set
      ? "(sozlangan — yashirin)" : "(hali sozlanmagan)";
    // Kutish vaqti barcha akkauntlar uchun umumiy, lekin shu so'rov bilan
    // birga keladi — foydalanuvchi tahrirlayotgan bo'lsa ustiga yozmaymiz.
    const delayInput = document.getElementById("aiDelayInput");
    if (delayInput && !delayEditedByUser) delayInput.value = data.ai_delay_seconds ?? 60;
  } catch (err) {
    showAiMessage("AI sozlamalarini yuklab bo'lmadi: " + err.message);
  }
}

document.getElementById("saveRepliesBtn").addEventListener("click", async () => {
  if (!currentAccountId) { showAiMessage("Avval akkaunt tanlang"); return; }
  const greeting_reply = document.getElementById("greetingReply").value.trim();
  const fallback_reply = document.getElementById("fallbackReply").value.trim();
  const fallback_reply_ru = document.getElementById("fallbackReplyRu").value.trim();
  const price_unknown_reply = document.getElementById("priceUnknownReply").value.trim();
  // Bo'sh qoldirish ATAYLAB ruxsat etiladi — ba'zi akkauntlar ("javob
  // topa olmasam jim turaman" sozlamasi yoqilganlar) bu matnlardan
  // umuman foydalanmaydi, shuning uchun majburiy to'ldirish talab
  // qilinmaydi. Bo'sh qoldirilsa, kerak bo'lganda standart matn ishlatiladi.
  try {
    await api("/settings/ai", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ account: currentAccountId, greeting_reply, fallback_reply, fallback_reply_ru, price_unknown_reply }),
    });
    const saved = document.getElementById("repliesSaved");
    saved.hidden = false;
    setTimeout(() => { saved.hidden = true; }, 2500);
  } catch (err) {
    showAiMessage("Saqlanmadi: " + err.message);
  }
});

document.getElementById("saveWhatsappBtn").addEventListener("click", async () => {
  if (!currentAccountId) { showAiMessage("Avval akkaunt tanlang"); return; }
  const whatsapp_phone_number_id = document.getElementById("whatsappPhoneId").value.trim();
  const whatsapp_access_token = document.getElementById("whatsappToken").value.trim();
  try {
    await api("/settings/ai", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ account: currentAccountId, whatsapp_phone_number_id, whatsapp_access_token }),
    });
    const saved = document.getElementById("whatsappSaved");
    saved.hidden = false;
    setTimeout(() => { saved.hidden = true; }, 2500);
    await loadAiSettings();
  } catch (err) {
    showAiMessage("Saqlanmadi: " + err.message);
  }
});

document.getElementById("aiEnabledToggle").addEventListener("change", async (e) => {
  const enabled = e.target.checked;
  document.getElementById("aiEnabledLabel").textContent = enabled ? "Yoqilgan" : "O'chirilgan";
  if (!currentAccountId) return;
  try {
    await api("/settings/ai", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled, account: currentAccountId }),
    });
  } catch (err) {
    showAiMessage("Saqlanmadi: " + err.message);
  }
});

let delayEditedByUser = false;

function wireDelayForm() {
  const input = document.getElementById("aiDelayInput");
  const form = document.getElementById("aiDelayForm");
  if (!input || !form) return;
  input.addEventListener("input", () => { delayEditedByUser = true; });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const seconds = Number(input.value);
    if (!Number.isFinite(seconds) || seconds < 0) { showAiMessage("Noto'g'ri qiymat kiritildi"); return; }
    if (!currentAccountId) { showAiMessage("Avval akkaunt tanlang"); return; }
    try {
      await api("/settings/ai", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ account: Number(currentAccountId), ai_delay_seconds: seconds }),
      });
      delayEditedByUser = false;
      const saved = document.getElementById("aiDelaySaved");
      saved.hidden = false;
      setTimeout(() => { saved.hidden = true; }, 2500);
    } catch (err) {
      showAiMessage("Saqlanmadi: " + err.message);
    }
  });
}

(async function init() {
  wireDelayForm();
  await wireAccountSelect();
  await loadAiSettings();
})();
