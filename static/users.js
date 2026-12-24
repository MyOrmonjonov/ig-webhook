function fmtMinutes(min) {
  if (min === null || min === undefined || isNaN(min)) return "—";
  if (min < 60) return `${Math.round(min)} daq`;
  const h = Math.floor(min / 60);
  const m = Math.round(min % 60);
  return `${h} soat ${m} daq`;
}

function initials(name) {
  return (name || "?").slice(0, 2).toUpperCase();
}

let allRows = [];

async function load() {
  const [usersRes, statsRes] = await Promise.all([
    fetch("/users/data"),
    fetch("/stats/data"),
  ]);
  const users = await usersRes.json();
  const stats = await statsRes.json();
  const perfByName = {};
  (stats.operators || []).forEach((o) => { perfByName[o.operator_name] = o; });

  allRows = users.map((u) => ({ ...u, perf: perfByName[u.username] || null }));
  renderRows(allRows);
}

function renderRows(rows) {
  const tbody = document.getElementById("userRows");
  if (!rows.length) {
    tbody.innerHTML = `<tr class="empty-row"><td colspan="7">Hech narsa topilmadi</td></tr>`;
    return;
  }
  tbody.innerHTML = rows.map((u) => {
    const p = u.perf;
    return `
    <tr>
      <td>
        <div class="user-cell">
          <span class="avatar">${initials(u.username)}</span>
          <span>${u.username}</span>
        </div>
      </td>
      <td><span class="role-pill ${u.role}">${u.role === "admin" ? "Admin" : "Operator"}</span></td>
      <td>${p ? p.conversations_replied ?? 0 : "—"}</td>
      <td>${p ? p.total_replies ?? 0 : "—"}</td>
      <td>${p ? fmtMinutes(p.avg_frt_minutes) : "—"}</td>
      <td>${u.created_at}</td>
      <td>
        <button class="btn-ghost danger" data-id="${u.id}">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" width="13" height="13"><path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
          O'chirish
        </button>
      </td>
    </tr>
  `;
  }).join("");

  document.querySelectorAll("#userRows button").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (btn.dataset.confirm !== "1") {
        btn.dataset.confirm = "1";
        btn.textContent = "Tasdiqlang?";
        setTimeout(() => { btn.dataset.confirm = "0"; load(); }, 3000);
        return;
      }
      await fetch(`/users/${btn.dataset.id}/delete`, { method: "POST" });
      load();
    });
  });
}

document.getElementById("userSearch").addEventListener("input", (e) => {
  const q = e.target.value.trim().toLowerCase();
  renderRows(q ? allRows.filter((u) => u.username.toLowerCase().includes(q)) : allRows);
});

document.getElementById("userForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const username = document.getElementById("newUsername").value.trim();
  const password = document.getElementById("newPassword").value;
  const role = document.getElementById("newRole").value;
  const errorBox = document.getElementById("userFormError");
  errorBox.hidden = true;

  const res = await fetch("/users/data", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password, role }),
  });
  const data = await res.json();
  if (!res.ok) {
    errorBox.textContent = data.error || "Xatolik yuz berdi";
    errorBox.hidden = false;
    return;
  }
  document.getElementById("userForm").reset();
  load();
});

// Akkaunt tanlagich sidebar'da UMUMIY (Inbox/Bilim bazasi/AI bilan bitta xil
// #accountSelect va "inbox_account" kaliti) — Operatorlar ro'yxati akkauntga
// bog'liq emas, shuning uchun bu yerda faqat tanlov saqlanib ko'rsatiladi.
async function wireAccountSelect() {
  try {
    const sel = document.getElementById("accountSelect");
    const accounts = await (await fetch("/accounts")).json();
    sel.innerHTML = `<option value="">Barcha akkauntlar</option>` +
      accounts.map((a) => `<option value="${a.id}">${a.label}</option>`).join("");
    // Bitta akkauntli mijozga tanlash elementi ko'rsatilmaydi.
    if (accounts.length <= 1) {
      const sw = sel.closest(".account-switch");
      if (sw) sw.style.display = "none";
    }

    let saved = "";
    try { saved = localStorage.getItem("inbox_account") || ""; } catch (_) { /* yo'q */ }
    if (saved && accounts.some((a) => String(a.id) === saved)) sel.value = saved;
    sel.addEventListener("change", () => {
      try { localStorage.setItem("inbox_account", sel.value); } catch (_) { /* yo'q */ }
    });
  } catch (_) { /* akkauntlar kelmasa jim o'tiladi */ }
}

wireAccountSelect();
load();
