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

// Har bir bo'lim (fakt/xizmat/shifokor) shu konfiguratsiya bo'yicha ishlaydi —
// CRUD mantiqi bitta joyda, uchtasini alohida-alohida takrorlamaslik uchun.
const ENTITIES = {
  facts: {
    listUrl: "/settings/kb-facts",
    createUrl: "/settings/kb-facts",
    updateUrl: (id) => `/settings/kb-facts/${id}`,
    deleteUrl: (id) => `/settings/kb-facts/${id}/delete`,
    rowsEl: "factRows",
    searchEl: "factSearch",
    formEl: "factForm",
    formErrorEl: "factFormError",
    formFields: [
      { el: "factLabel", key: "label" },
      { el: "factKeywords", key: "keywords" },
      { el: "factAnswer", key: "answer" },
    ],
    columns: [
      { key: "label", type: "text" },
      { key: "keywords", type: "text" },
      { key: "answer", type: "textarea" },
    ],
    searchKeys: ["label", "keywords", "answer"],
  },
  services: {
    listUrl: "/settings/kb-services",
    createUrl: "/settings/kb-services",
    updateUrl: (id) => `/settings/kb-services/${id}`,
    deleteUrl: (id) => `/settings/kb-services/${id}/delete`,
    rowsEl: "serviceRows",
    searchEl: "serviceSearch",
    formEl: "serviceForm",
    formErrorEl: "serviceFormError",
    formFields: [
      { el: "serviceName", key: "name" },
      { el: "servicePrice", key: "price" },
      { el: "serviceDescription", key: "description" },
      { el: "serviceKeywords", key: "keywords" },
    ],
    columns: [
      { key: "name", type: "text" },
      { key: "price", type: "text" },
      { key: "description", type: "text", extra: "keywords" },
    ],
    searchKeys: ["name", "price", "description", "keywords"],
  },
  doctors: {
    listUrl: "/settings/kb-doctors",
    createUrl: "/settings/kb-doctors",
    updateUrl: (id) => `/settings/kb-doctors/${id}`,
    deleteUrl: (id) => `/settings/kb-doctors/${id}/delete`,
    rowsEl: "doctorRows",
    searchEl: "doctorSearch",
    formEl: "doctorForm",
    formErrorEl: "doctorFormError",
    formFields: [
      { el: "doctorName", key: "full_name" },
      { el: "doctorSchedule", key: "schedule" },
      { el: "doctorKeywords", key: "keywords" },
    ],
    columns: [
      { key: "full_name", type: "text" },
      { key: "schedule", type: "text" },
    ],
    searchKeys: ["full_name", "schedule", "keywords"],
  },
};

const state = {}; // { facts: {rows: [...]}, services: {...}, doctors: {...} }
let editingKey = null; // "facts:12" kabi — bir vaqtda faqat bitta qator tahrirlanadi

function colValue(row, col) {
  const v = row[col.key] || "";
  if (col.extra && row[col.extra]) return `${v}\n(${row[col.extra]})`;
  return v;
}

function renderRows(entityName) {
  const cfg = ENTITIES[entityName];
  const tbody = document.getElementById(cfg.rowsEl);
  const q = (document.getElementById(cfg.searchEl).value || "").trim().toLowerCase();
  let rows = state[entityName].rows;
  if (q) {
    rows = rows.filter((r) => cfg.searchKeys.some((k) => (r[k] || "").toLowerCase().includes(q)));
  }
  if (!rows.length) {
    tbody.innerHTML = `<tr class="empty-row"><td colspan="${cfg.columns.length + 1}">Hech narsa topilmadi</td></tr>`;
    return;
  }

  tbody.innerHTML = rows.map((row) => {
    const rowKey = `${entityName}:${row.id}`;
    const isEditing = editingKey === rowKey;

    const cells = cfg.columns.map((col) => {
      if (isEditing) {
        const tag = col.type === "textarea" ? "textarea" : "input";
        const typeAttr = col.type === "textarea" ? "" : ` type="text"`;
        return `<td><${tag}${typeAttr} class="kb-cell-edit" data-key="${col.key}" rows="2">${escapeHtml(row[col.key] || "")}</${tag}></td>`;
      }
      return `<td class="kb-text-cell">${escapeHtml(colValue(row, col))}</td>`;
    }).join("");

    const actions = isEditing
      ? `<td class="kb-row-actions">
          <button class="btn-ghost" data-act="save" data-id="${row.id}">Saqlash</button>
          <button class="btn-ghost" data-act="cancel">Bekor</button>
        </td>`
      : `<td class="kb-row-actions">
          <button class="btn-ghost" data-act="edit" data-id="${row.id}">Tahrirlash</button>
          <button class="btn-ghost danger" data-act="delete" data-id="${row.id}">O'chirish</button>
        </td>`;

    return `<tr data-id="${row.id}">${cells}${actions}</tr>`;
  }).join("");

  tbody.querySelectorAll("button").forEach((btn) => {
    const id = Number(btn.dataset.id);
    const tr = btn.closest("tr");

    if (btn.dataset.act === "edit") {
      btn.addEventListener("click", () => { editingKey = `${entityName}:${id}`; renderRows(entityName); });
    } else if (btn.dataset.act === "cancel") {
      btn.addEventListener("click", () => { editingKey = null; renderRows(entityName); });
    } else if (btn.dataset.act === "save") {
      btn.addEventListener("click", async () => {
        const payload = {};
        cfg.columns.forEach((col) => {
          const input = tr.querySelector(`[data-key="${col.key}"]`);
          if (input) payload[col.key] = input.value.trim();
        });
        try {
          await api(cfg.updateUrl(id), {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          editingKey = null;
          await loadEntity(entityName);
        } catch (err) {
          alert("Saqlanmadi: " + err.message);
        }
      });
    } else if (btn.dataset.act === "delete") {
      btn.addEventListener("click", async () => {
        if (btn.dataset.confirm !== "1") {
          btn.dataset.confirm = "1";
          btn.textContent = "Tasdiqlang?";
          setTimeout(() => { btn.dataset.confirm = "0"; renderRows(entityName); }, 3000);
          return;
        }
        await api(cfg.deleteUrl(id), { method: "POST" });
        await loadEntity(entityName);
      });
    }
  });
}

async function loadEntity(entityName) {
  const cfg = ENTITIES[entityName];
  if (!currentAccount) { state[entityName] = { rows: [] }; renderRows(entityName); return; }
  const rows = await api(`${cfg.listUrl}?account=${currentAccount}`);
  state[entityName] = { rows };
  renderRows(entityName);
}

async function loadAll() {
  for (const name of Object.keys(ENTITIES)) {
    await loadEntity(name);
  }
  await loadAiSettings();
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
    showAiError("AI sozlamalarini yuklab bo'lmadi: " + err.message);
  }
}

function showAiError(message) {
  const box = document.getElementById("aiFormError");
  box.textContent = message;
  box.hidden = false;
  setTimeout(() => { box.hidden = true; }, 4000);
}

function wireAiPanel() {
  document.getElementById("aiSaveBtn").addEventListener("click", async () => {
    if (!currentAccount) { showAiError("Avval akkaunt tanlang"); return; }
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
      showAiError("Saqlanmadi: " + err.message);
    } finally {
      btn.disabled = false;
    }
  });
}

function wireForm(entityName) {
  const cfg = ENTITIES[entityName];
  const form = document.getElementById(cfg.formEl);
  const errorBox = document.getElementById(cfg.formErrorEl);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errorBox.hidden = true;
    if (!currentAccount) {
      errorBox.textContent = "Avval akkaunt tanlang";
      errorBox.hidden = false;
      return;
    }
    const payload = { account: Number(currentAccount) };
    cfg.formFields.forEach((f) => { payload[f.key] = document.getElementById(f.el).value.trim(); });
    try {
      await api(cfg.createUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      form.reset();
      await loadEntity(entityName);
    } catch (err) {
      errorBox.textContent = err.message;
      errorBox.hidden = false;
    }
  });

  document.getElementById(cfg.searchEl).addEventListener("input", () => renderRows(entityName));
}

function wireTabs() {
  document.getElementById("kbTabs").addEventListener("click", (e) => {
    const btn = e.target.closest(".tab");
    if (!btn) return;
    document.querySelectorAll("#kbTabs .tab").forEach((t) => t.classList.toggle("active", t === btn));
    document.querySelectorAll(".kb-panel").forEach((p) => {
      p.hidden = p.id !== `panel-${btn.dataset.tab}`;
    });
  });
}

async function wireAccountSelect() {
  const select = document.getElementById("kbAccountSelect");
  const accounts = await api("/accounts");
  select.innerHTML = accounts.map((a) => `<option value="${a.id}">${escapeHtml(a.label)}</option>`).join("");

  let saved = "";
  try { saved = localStorage.getItem("kb_account") || ""; } catch (_) { /* yo'q */ }
  currentAccount = (saved && accounts.some((a) => String(a.id) === saved)) ? saved : String(accounts[0]?.id || "");
  select.value = currentAccount;

  select.addEventListener("change", async () => {
    currentAccount = select.value;
    try { localStorage.setItem("kb_account", currentAccount); } catch (_) { /* yo'q */ }
    editingKey = null;
    await loadAll();
  });
}

(async function init() {
  wireTabs();
  Object.keys(ENTITIES).forEach(wireForm);
  wireAiPanel();
  await wireAccountSelect();
  await loadAll();
})();
