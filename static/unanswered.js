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

function formatDate(s) {
  if (!s) return "";
  // Baza vaqti UTC, "YYYY-MM-DD HH:MM:SS" ko'rinishida saqlanadi.
  const d = new Date(s.replace(" ", "T") + "Z");
  if (Number.isNaN(d.getTime())) return s;
  return d.toLocaleString("uz-UZ", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

async function loadUnanswered() {
  const list = document.getElementById("unansweredList");
  const empty = document.getElementById("unansweredEmpty");
  if (!currentAccount) { list.innerHTML = ""; empty.hidden = false; return; }
  const includeResolved = document.getElementById("showResolvedToggle").checked;
  let items;
  try {
    items = await api(`/settings/unanswered?account=${currentAccount}&include_resolved=${includeResolved ? "1" : "0"}`);
  } catch (err) {
    list.innerHTML = `<div class="unanswered-empty">Yuklab bo'lmadi: ${escapeHtml(err.message)}</div>`;
    empty.hidden = true;
    return;
  }

  const unresolvedCount = items.filter((i) => !i.resolved).length;
  const badge = document.getElementById("unansweredBadge");
  if (badge) {
    if (unresolvedCount > 0) { badge.hidden = false; badge.textContent = unresolvedCount; }
    else badge.hidden = true;
  }

  if (!items.length) {
    list.innerHTML = "";
    empty.hidden = false;
    return;
  }
  empty.hidden = true;

  list.innerHTML = items.map((item) => `
    <div class="unanswered-card ${item.resolved ? "resolved" : ""}" data-norm="${escapeHtml(item.norm_text)}">
      <div class="unanswered-card-main">
        <div class="unanswered-text">${escapeHtml(item.sample_text)}</div>
        <div class="unanswered-meta">
          <span class="count-badge">${item.occurrences}× so'ralgan</span>
          <span>birinchi: ${formatDate(item.first_seen)}</span>
          <span>oxirgi: ${formatDate(item.last_seen)}</span>
        </div>
      </div>
      <div class="unanswered-card-actions">
        <button class="unanswered-resolve-btn" data-resolved="${item.resolved ? "1" : "0"}">
          ${item.resolved ? "✓ Hal qilingan" : "Hal qilindi deb belgilash"}
        </button>
      </div>
    </div>
  `).join("");

  list.querySelectorAll(".unanswered-resolve-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const card = btn.closest(".unanswered-card");
      const normText = card.dataset.norm;
      const currentlyResolved = btn.dataset.resolved === "1";
      btn.disabled = true;
      try {
        await api("/settings/unanswered/resolve", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ account: currentAccount, norm_text: normText, resolved: !currentlyResolved }),
        });
        await loadUnanswered();
      } catch (err) {
        btn.disabled = false;
        alert("Xatolik: " + err.message);
      }
    });
  });
}

// Akkaunt tanlagich sidebar'da UMUMIY — Inbox, Statistika, Bilim bazasi bilan
// bitta xil elementga ("accountSelect") va localStorage kalitiga tayanadi.
async function wireAccountSelect() {
  const select = document.getElementById("accountSelect");
  const accounts = await api("/accounts");
  // Mijoz tarafidagi foydalanuvchiga bitta akkaunt tegishli — unda akkaunt
  // tanlash elementi umuman ko'rinmasligi kerak (tanlaydigan narsa yo'q).
  if (accounts.length <= 1) {
    const sw = select.closest(".account-switch");
    if (sw) sw.style.display = "none";
  }

  select.innerHTML = accounts.map((a) => `<option value="${a.id}">${escapeHtml(a.label)}</option>`).join("");

  let saved = "";
  try { saved = localStorage.getItem("inbox_account") || ""; } catch (_) { /* yo'q */ }
  currentAccount = (saved && accounts.some((a) => String(a.id) === saved)) ? saved : String(accounts[0]?.id || "");
  select.value = currentAccount;

  select.addEventListener("change", async () => {
    currentAccount = select.value;
    try { localStorage.setItem("inbox_account", currentAccount); } catch (_) { /* yo'q */ }
    await loadUnanswered();
  });
}

(async function init() {
  document.getElementById("showResolvedToggle").addEventListener("change", loadUnanswered);
  await wireAccountSelect();
  await loadUnanswered();
})();
