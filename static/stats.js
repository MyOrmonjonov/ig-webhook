const STATUS_LABEL = { new: "Yangi", answered: "Javob berildi", closed: "Yopilgan" };

function fmtMinutes(min) {
  if (min === null || min === undefined || isNaN(min)) return "—";
  if (min < 60) return `${Math.round(min)} daq`;
  const h = Math.floor(min / 60);
  const m = Math.round(min % 60);
  return `${h} soat ${m} daq`;
}

let accountFilter = "";
try { accountFilter = localStorage.getItem("inbox_account") || ""; } catch (_) { /* yo'q */ }

let aiPanelAccountId = null;
let allAccounts = [];

function updateAiPanelAccount() {
  // AI panel (yoqish/o'chirish + jadvallar) HAMISHA bitta sidebardagi
  // akkaunt-tanlagichga ergashadi — ikkita mustaqil tanlagich bo'lishi
  // chalkashlikka olib kelgan edi (biri boshqasiga ta'sir qilmasdi).
  const fallback = allAccounts[0];
  const chosen = allAccounts.find((a) => String(a.id) === accountFilter) || fallback;
  aiPanelAccountId = chosen ? chosen.id : null;
  const badge = document.getElementById("aiPanelAccountBadge");
  if (badge) badge.textContent = chosen ? `· ${chosen.label}` : "";
  aiSettingsLoadedOnce = false;
  loadAiSettings();
}

async function loadAccounts() {
  try {
    const res = await fetch("/accounts");
    allAccounts = await res.json();

    const sel = document.getElementById("accountSelect");
    sel.innerHTML = `<option value="">Barcha akkauntlar</option>` +
      allAccounts.map((a) => `<option value="${a.id}">${a.label}</option>`).join("");
    if (accountFilter && allAccounts.some((a) => String(a.id) === accountFilter)) {
      sel.value = accountFilter;
    }
    if (allAccounts.length <= 1) {
      sel.closest(".account-switch").style.display = "none";
    }
    sel.addEventListener("change", (e) => {
      accountFilter = e.target.value;
      try { localStorage.setItem("inbox_account", accountFilter); } catch (_) { /* yo'q */ }
      load();
      updateAiPanelAccount();
    });

    updateAiPanelAccount();
  } catch (_) { /* akkauntlar kelmasa jim o'tiladi */ }
}

async function load() {
  const qs = accountFilter ? `?account=${accountFilter}` : "";
  const res = await fetch(`/stats/data${qs}`);
  const data = await res.json();
  renderKpis(data.team);
  renderStatusBars(data.team.by_status);
  renderOperators(data.operators);
  renderOverdueBanner(data.team);
  renderVolumeChart(data.daily_volume || []);
  if (!slaEditedByUser) {
    document.getElementById("slaInput").value = data.team.sla_minutes;
  }
}

let aiSettingsLoadedOnce = false;

async function loadAiSettings() {
  if (aiSettingsLoadedOnce || !aiPanelAccountId) return;
  const res = await fetch(`/settings/ai?account=${aiPanelAccountId}`);
  const data = await res.json();
  document.getElementById("aiEnabledToggle").checked = data.enabled;
  document.getElementById("aiEnabledLabel").textContent = data.enabled ? "Yoqilgan" : "O'chirilgan";
  aiSettingsLoadedOnce = true;
  loadKbFacts();
  loadKbServices();
  loadKbDoctors();
}

// Umumiy jadval-muharrir: kb_facts, kb_services, kb_doctors — barchasi bir xil
// "qatorlarni yukla / chiz / saqla / o'chir" naqshiga ega, shuning uchun bitta
// qayta ishlatiladigan funksiya orqali quriladi.
function makeKbTable(config) {
  let rows = [];

  async function load() {
    if (!aiPanelAccountId) return;
    const res = await fetch(`${config.endpoint}?account=${aiPanelAccountId}`);
    rows = await res.json();
    render();
  }

  function render() {
    const tbody = document.getElementById(config.tbodyId);
    tbody.innerHTML = rows.map((r, i) => `
      <tr data-idx="${i}">
        ${config.fields.map((f) => `<td><input type="text" data-key="${f.key}" value="${escapeAttr(r[f.key])}" placeholder="${f.placeholder}"></td>`).join("")}
        <td class="kbf-actions">
          <button type="button" class="kbf-save" title="Saqlash">✓</button>
          <button type="button" class="kbf-delete" title="O'chirish">✕</button>
        </td>
      </tr>
    `).join("");

    tbody.querySelectorAll(".kbf-save").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        const tr = e.target.closest("tr");
        const idx = Number(tr.dataset.idx);
        const data = {};
        let valid = true;
        config.fields.forEach((f) => {
          const v = tr.querySelector(`[data-key="${f.key}"]`).value.trim();
          if (f.required !== false && !v) valid = false;
          data[f.key] = v;
        });
        if (!valid) { showGlobalToast("Majburiy maydonlarni to'ldiring.", true); return; }
        const row = rows[idx];
        const path = row.id ? `${config.endpoint}/${row.id}` : config.endpoint;
        data.account = aiPanelAccountId;
        const res = await fetch(path, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        });
        if (res.ok) { showGlobalToast("Saqlandi ✓"); load(); } else { showGlobalToast("Saqlashda xatolik.", true); }
      });
    });

    tbody.querySelectorAll(".kbf-delete").forEach((btn) => {
      btn.addEventListener("click", async (e) => {
        const tr = e.target.closest("tr");
        const idx = Number(tr.dataset.idx);
        const row = rows[idx];
        if (!row.id) { rows.splice(idx, 1); render(); return; }
        await fetch(`${config.endpoint}/${row.id}/delete`, { method: "POST" });
        load();
      });
    });
  }

  function addRow() {
    const blank = {};
    config.fields.forEach((f) => { blank[f.key] = ""; });
    rows.push(blank);
    render();
  }

  document.getElementById(config.addBtnId).addEventListener("click", addRow);
  return { load };
}

const kbFactsTable = makeKbTable({
  endpoint: "/settings/kb-facts",
  tbodyId: "kbFactsRows",
  addBtnId: "addKbFactBtn",
  fields: [
    { key: "label", placeholder: "masalan: Ish vaqti" },
    { key: "keywords", placeholder: "ish vaqti, qachon ochiq" },
    { key: "answer", placeholder: "24/7 ishlaymiz" },
  ],
});
const kbServicesTable = makeKbTable({
  endpoint: "/settings/kb-services",
  tbodyId: "kbServicesRows",
  addBtnId: "addKbServiceBtn",
  fields: [
    { key: "name", placeholder: "masalan: Kardiolog konsultatsiyasi" },
    { key: "price", placeholder: "300 000 so'm" },
    { key: "keywords", placeholder: "yurak, yurak doktori, kardiolog", required: false },
    { key: "description", placeholder: "qo'shimcha izoh (ixtiyoriy)", required: false },
  ],
});
const kbDoctorsTable = makeKbTable({
  endpoint: "/settings/kb-doctors",
  tbodyId: "kbDoctorsRows",
  addBtnId: "addKbDoctorBtn",
  fields: [
    { key: "full_name", placeholder: "Ism Familiya" },
    { key: "schedule", placeholder: "Dush-Juma, 09:00-17:00" },
    { key: "keywords", placeholder: "nevrolog, asab shifokori", required: false },
  ],
});

function loadKbFacts() { kbFactsTable.load(); }
function loadKbServices() { kbServicesTable.load(); }
function loadKbDoctors() { kbDoctorsTable.load(); }

function showGlobalToast(message, isError) {
  let el = document.getElementById("kbToast");
  if (!el) {
    el = document.createElement("div");
    el.id = "kbToast";
    el.className = "toast toast-global";
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.className = "toast toast-global" + (isError ? " error" : "");
  el.hidden = false;
  clearTimeout(el._timer);
  el._timer = setTimeout(() => { el.hidden = true; }, 3000);
}

function escapeAttr(s) {
  return (s || "").replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
}

document.getElementById("aiEnabledToggle").addEventListener("change", async (e) => {
  const enabled = e.target.checked;
  document.getElementById("aiEnabledLabel").textContent = enabled ? "Yoqilgan" : "O'chirilgan";
  await fetch("/settings/ai", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled, account: aiPanelAccountId }),
  });
  showGlobalToast(enabled ? "AI avtojavob yoqildi" : "AI avtojavob o'chirildi");
});

const WEEKDAY_SHORT = ["Yak", "Dush", "Sesh", "Chor", "Pay", "Jum", "Shan"];

function renderVolumeChart(days) {
  const el = document.getElementById("volumeChart");
  if (!days.length) {
    el.innerHTML = `<div class="empty-hint">Ma'lumot yo'q</div>`;
    return;
  }
  const max = Math.max(...days.map((d) => d.count), 1);
  const today = new Date().toISOString().slice(0, 10);
  el.innerHTML = `<div class="volume-chart">${days.map((d) => {
    const h = d.count ? Math.max((d.count / max) * 100, 4) : 2;
    const wd = WEEKDAY_SHORT[new Date(d.date + "T00:00:00Z").getUTCDay()];
    return `
      <div class="volume-bar-wrap ${d.date === today ? "today" : ""}" title="${d.date}: ${d.count} ta">
        <span class="volume-bar-val">${d.count}</span>
        <div class="volume-bar" style="height:${h}%"></div>
        <span class="volume-bar-label">${wd}</span>
      </div>
    `;
  }).join("")}</div>`;
}

let slaEditedByUser = false;

function renderOverdueBanner(team) {
  const banner = document.getElementById("overdueBanner");
  if (team.sla_overdue_now > 0) {
    banner.hidden = false;
    banner.innerHTML = `<span class="alert-ic">${ICONS.alert}</span>` +
      `<span>Hozir <b>${team.sla_overdue_now} ta</b> suhbat SLA muddatidan (${team.sla_minutes} daq) o'tib ketgan, lekin hali javobsiz.</span>`;
  } else {
    banner.hidden = true;
  }
}

function tierClass(pct, goodMin, warnMin) {
  if (pct === null || pct === undefined) return "";
  if (pct >= goodMin) return "good";
  if (pct >= warnMin) return "warn";
  return "crit";
}

const ICONS = {
  chat: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 11.5a8.5 8.5 0 0 1-12.3 7.6L4 20l1-4.5A8.5 8.5 0 1 1 21 11.5Z"/></svg>',
  clock: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/></svg>',
  history: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v4h4"/><path d="M12 7v5l3 2"/></svg>',
  check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M8.5 12.5l2.3 2.3L16 10"/></svg>',
  alert: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><path d="M12 8v5"/><circle cx="12" cy="16.3" r="0.6" fill="currentColor" stroke="none"/></svg>',
  sparkles: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m12 3-1.9 4.9L5 9l4.9 1.9L12 16l1.9-5.1L19 9l-5.1-2.1Z"/><path d="M5 17.5 4.2 19 2.5 19.8 4.2 20.6 5 22.5l.8-1.9 1.7-.8-1.7-.8Z"/></svg>',
};

function renderKpis(team) {
  const total = Object.values(team.by_status || {}).reduce((a, b) => a + b, 0);
  const closed = team.by_status?.closed || 0;
  const closedPct = total ? Math.round((closed / total) * 100) : 0;
  const slaPct = team.sla_compliance_pct;
  const slaCls = tierClass(slaPct, 80, 50);
  const slaIconColor = slaCls === "crit" ? "red" : slaCls === "warn" ? "" : "green";

  const cards = [
    { label: "Jami suhbatlar", val: total, sub: "barcha kanallar bo'yicha", icon: "chat", color: "blue" },
    { label: "O'rtacha FRT", tip: "FRT — First Response Time: mijoz yozgandan birinchi operator/AI javobigacha o'tgan o'rtacha vaqt.", val: fmtMinutes(team.avg_frt_minutes), sub: `${team.frt_sample || 0} ta suhbat bo'yicha`, icon: "clock", color: "blue" },
    { label: "O'rtacha TTR", tip: "TTR — Time to Resolution: suhbat ochilgandan to butunlay yopilgunga qadar o'tgan o'rtacha vaqt.", val: fmtMinutes(team.avg_ttr_minutes), sub: `${team.ttr_sample || 0} ta yopilgan suhbat`, icon: "history", color: "blue" },
    { label: "Yopilgan", val: closedPct + "%", sub: `${closed} ta suhbat`, icon: "check", color: "green" },
    {
      label: "SLA bajarilishi",
      val: slaPct === null ? "—" : slaPct + "%",
      sub: `${team.sla_sample || 0} ta suhbat · chegara ${team.sla_minutes} daq`,
      cls: slaCls,
      icon: "alert",
      color: slaIconColor || "blue",
    },
  ];

  const aiCls = tierClass(team.avg_ai_quality, 75, 50);
  cards.push({
    label: "AI sifat bali",
    val: team.avg_ai_quality === null || team.avg_ai_quality === undefined ? "—" : Math.round(team.avg_ai_quality),
    sub: team.ai_quality_sample
      ? `${team.ai_quality_sample} ta javob · ${team.ai_flagged_total || 0} ta ogohlantirish`
      : "hali javob baholanmagan",
    cls: aiCls,
    icon: "sparkles",
    color: aiCls === "crit" ? "red" : aiCls === "warn" ? "amber" : "blue",
  });

  document.getElementById("kpiRow").innerHTML = cards.map((c) => `
    <div class="kpi-card">
      <div class="kpi-icon ${c.color}">${ICONS[c.icon]}</div>
      <div class="kpi-body">
        <div class="klabel">${c.label}${c.tip ? `<span class="klabel-info" data-tip="${c.tip.replace(/"/g, "&quot;")}">?</span>` : ""}</div>
        <div class="kval ${c.cls || ""}">${c.val}</div>
        <div class="ksub">${c.sub}</div>
      </div>
    </div>
  `).join("");
}

function renderStatusBars(byStatus) {
  const total = Object.values(byStatus || {}).reduce((a, b) => a + b, 0) || 1;
  const order = ["new", "answered", "closed"];
  document.getElementById("statusBars").innerHTML = order.map((key) => {
    const n = byStatus?.[key] || 0;
    const pct = Math.round((n / total) * 100);
    return `
      <div class="status-bar-row ${key}">
        <span class="status-bar-label">${STATUS_LABEL[key]}</span>
        <span class="status-bar-track"><span class="status-bar-fill ${key}" style="width:${n ? Math.max(pct, 1.5) : 0}%"></span></span>
        <span class="status-bar-count"><b>${n}</b> · ${pct}%</span>
      </div>
    `;
  }).join("");
}

function renderOperators(operators) {
  const tbody = document.getElementById("operatorRows");
  if (!operators.length) {
    tbody.innerHTML = `<tr class="empty-row"><td colspan="6">Hali hech kim javob yozmagan</td></tr>`;
    return;
  }
  tbody.innerHTML = operators.map((o) => {
    const hasQ = o.avg_quality !== null && o.avg_quality !== undefined;
    const qCls = tierClass(o.avg_quality, 75, 50);
    return `
    <tr>
      <td>${o.operator_name}</td>
      <td>${o.total_replies ?? 0}</td>
      <td>${o.conversations_replied ?? 0}</td>
      <td>${o.first_responses ?? 0}</td>
      <td>${fmtMinutes(o.avg_frt_minutes)}</td>
      <td>
        ${hasQ ? `<span class="ai-score ${qCls}">${Math.round(o.avg_quality)}</span>` : "—"}
        ${o.flagged_count ? `<span class="ai-flag-badge" title="${o.flagged_count} ta ogohlantirish">⚑ ${o.flagged_count}</span>` : ""}
      </td>
    </tr>
  `;
  }).join("");
}

document.getElementById("slaInput").addEventListener("input", () => { slaEditedByUser = true; });

document.getElementById("slaForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const minutes = Number(document.getElementById("slaInput").value);
  if (!minutes || minutes < 1) return;
  await fetch("/settings/sla", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ minutes }),
  });
  slaEditedByUser = false;
  const saved = document.getElementById("slaSaved");
  saved.hidden = false;
  setTimeout(() => { saved.hidden = true; }, 2500);
  load();
});

document.addEventListener("click", (e) => {
  const openPopover = document.querySelector(".klabel-popover");
  const info = e.target.closest(".klabel-info");
  if (openPopover) openPopover.remove();
  if (info && (!openPopover || openPopover.dataset.owner !== info.dataset.tip)) {
    const pop = document.createElement("div");
    pop.className = "klabel-popover";
    pop.textContent = info.dataset.tip;
    pop.dataset.owner = info.dataset.tip;
    info.appendChild(pop);
    e.stopPropagation();
  }
});

loadAccounts().then(load);
setInterval(load, 15000);
