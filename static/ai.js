function escapeHtml(s) {
  return (s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function api(path, options) {
  const res = await fetch(path, options);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error || `${path} -> ${res.status}`);
  return body;
}

let currentAccount = "";

function showAiMessage(message) {
  const box = document.getElementById("aiFormError");
  box.textContent = message;
  box.hidden = false;
  setTimeout(() => { box.hidden = true; }, 4000);
}

async function loadAiSettings() {
  if (!currentAccount) return;
  try {
    const d = await api(`/settings/ai?account=${currentAccount}`);
    document.getElementById("aiEnabledToggle").checked = !!d.enabled;
    document.getElementById("aiGreeting").value = d.greeting_reply || "";
    document.getElementById("aiFallback").value = d.fallback_reply || "";
    document.getElementById("aiPriceUnknown").value = d.price_unknown_reply || "";
  } catch (err) {
    showAiMessage("AI sozlamalarini yuklab bo'lmadi: " + err.message);
  }
}

function wireAiForm() {
  document.getElementById("aiSaveBtn").addEventListener("click", async () => {
    if (!currentAccount) { showAiMessage("Avval akkaunt tanlang"); return; }
    const btn = document.getElementById("aiSaveBtn");
    btn.disabled = true;
    try {
      await api("/settings/ai", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          account: Number(currentAccount),
          enabled: document.getElementById("aiEnabledToggle").checked,
          greeting_reply: document.getElementById("aiGreeting").value,
          fallback_reply: document.getElementById("aiFallback").value,
          price_unknown_reply: document.getElementById("aiPriceUnknown").value,
        }),
      });
      const original = btn.textContent;
      btn.textContent = "Saqlandi ✓";
      setTimeout(() => { btn.textContent = original; }, 2000);
    } catch (err) {
      showAiMessage("Saqlanmadi: " + err.message);
    } finally {
      btn.disabled = false;
    }
  });
}

// Akkaunt tanlagich sidebar'da UMUMIY — Inbox, Bilim bazasi va shu sahifada bitta
// xil elementga ("accountSelect") va bitta xil localStorage kalitiga ("inbox_account")
// tayanadi, shuning uchun qayerda tanlasangiz ham hammasi o'sha akkauntga qarab ishlaydi.
async function wireAccountSelect() {
  const select = document.getElementById("accountSelect");
  const accounts = await api("/accounts");
  // AI sozlamalari har doim ANIQ bitta akkauntga tegishli — "Barcha akkauntlar"
  // degan umumiy variant bu yerda ma'nosiz, shuning uchun qo'shilmaydi.
  select.innerHTML = accounts.map((a) => `<option value="${a.id}">${escapeHtml(a.label)}</option>`).join("");

  let saved = "";
  try { saved = localStorage.getItem("inbox_account") || ""; } catch (_) { /* yo'q */ }
  currentAccount = (saved && accounts.some((a) => String(a.id) === saved)) ? saved : String(accounts[0]?.id || "");
  select.value = currentAccount;

  select.addEventListener("change", async () => {
    currentAccount = select.value;
    try { localStorage.setItem("inbox_account", currentAccount); } catch (_) { /* yo'q */ }
    await loadAiSettings();
  });
}

(async function init() {
  wireAiForm();
  await wireAccountSelect();
  await loadAiSettings();
})();
