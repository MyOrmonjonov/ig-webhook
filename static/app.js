const state = {
  filter: "",
  channelFilter: "",
  accountFilter: "",
  selectedPostRef: null,
  slaMinutes: null,
  searchQuery: "",
  conversations: [],
  activeId: null,
  activeMessages: [],
  // Statistika sahifasidagi KPI kartasidan ("Javobsiz", "Kech qolgan" va h.k.)
  // kelganda ishlaydigan filtr — oddiy status-tab'lardan FARQLI, chunki u
  // aynan KPI'dagi RAQAM bilan bir xil ta'rifdan foydalanadi (first_response_at,
  // SLA), status ustuniga emas (ular ba'zan bir xil emas, masalan javobsiz
  // holda yopilgan suhbat).
  kpiView: null,
};

const KPI_VIEW_LABEL = {
  answered: "Javob berilgan suhbatlar",
  unanswered: "Javobsiz suhbatlar",
  overdue: "Kech qolgan suhbatlar (SLA muddati o'tgan)",
  escalated: "AI yordam so'ragan suhbatlar",
};

const el = {
  tabs: document.getElementById("tabs"),
  chanTabs: document.getElementById("chanTabs"),
  list: document.getElementById("list"),
  threadEmpty: document.getElementById("threadEmpty"),
  threadActive: document.getElementById("threadActive"),
  threadAvatar: document.getElementById("threadAvatar"),
  threadName: document.getElementById("threadName"),
  threadMeta: document.getElementById("threadMeta"),
  threadStatus: document.getElementById("threadStatus"),
  threadBody: document.getElementById("threadBody"),
  closeBtn: document.getElementById("closeBtn"),
  windowWarning: document.getElementById("windowWarning"),
  escalatedBanner: document.getElementById("escalatedBanner"),
  postStrip: document.getElementById("postStrip"),
  postStripThumb: document.getElementById("postStripThumb"),
  postStripCaption: document.getElementById("postStripCaption"),
  composer: document.getElementById("composer"),
  replyText: document.getElementById("replyText"),
  sendBtn: document.getElementById("sendBtn"),
  connDot: document.getElementById("connDot"),
  connLabel: document.getElementById("connLabel"),
  toast: document.getElementById("toast"),
  syncBtn: document.getElementById("syncBtn"),
  globalToast: document.getElementById("globalToast"),
  searchInput: document.getElementById("searchInput"),
  accountSelect: document.getElementById("accountSelect"),
  layout: document.getElementById("layout"),
  threadBackBtn: document.getElementById("threadBackBtn"),
};

let toastTimer = null;
function showToast(message) {
  el.toast.textContent = message;
  el.toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.toast.hidden = true; }, 4000);
}

const STATUS_LABEL = { new: "Yangi", answered: "Javob berildi", closed: "Yopilgan" };

const CHAN_ICON = {
  comment: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 11.5a8.5 8.5 0 0 1-12.3 7.6L4 20l1-4.5A8.5 8.5 0 1 1 21 11.5Z"/></svg>`,
  dm: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4Z"/></svg>`,
  story: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.2"/></svg>`,
  whatsapp: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 11.5a8.5 8.5 0 0 1-12.3 7.6L4 20l1-4.5A8.5 8.5 0 1 1 21 11.5Z"/><path d="M8.5 10.5c0 3 2.5 5.5 5.5 5.5"/></svg>`,
};

const CHAN_LABEL = { comment: "Komentariya", dm: "Direct xabar", story: "Hikoyaga javob", whatsapp: "WhatsApp" };

// Backenddagi app.py'dagi AI_BOT_NAME konstantasi bilan mos kelishi shart —
// operator-yozgan xabarlardan AI yozganlarini ajratib, "AI javob" belgisini ko'rsatish uchun.
const AI_BOT_NAME = "AI yordamchisi";
const AI_SPARK_ICON = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m12 3-1.9 4.9L5 9l4.9 1.9L12 16l1.9-5.1L19 9l-5.1-2.1Z"/></svg>`;

function initials(id) {
  return (id || "?").replace(/[^a-zA-Z0-9]/g, "").slice(0, 2).toUpperCase() || "?";
}

function toDate(iso) {
  if (!iso) return null;
  // Instagram Graph API: "2024-01-15T10:30:00+0000" (allaqachon timezone bilan).
  // SQLite (lokal yozuvlar): "2024-01-15 10:30:00" (timezone'siz, UTC deb olinadi).
  const hasOffset = /T.*([zZ]|[+-]\d{2}:?\d{2})$/.test(iso);
  const d = hasOffset ? new Date(iso) : new Date(iso.replace(" ", "T") + "Z");
  return isNaN(d.getTime()) ? null : d;
}

function timeAgo(iso) {
  const d = toDate(iso);
  if (!d) return "";
  const diffMs = Date.now() - d.getTime();
  const m = Math.floor(diffMs / 60000);
  if (m < 1) return "hozir";
  if (m < 60) return `${m} daq`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h} soat`;
  return `${Math.floor(h / 24)} kun`;
}

function clockTime(iso) {
  const d = toDate(iso);
  if (!d) return "";
  return d.toLocaleTimeString("uz-UZ", { hour: "2-digit", minute: "2-digit" });
}

async function api(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) {
    let message = `${path} -> ${res.status}`;
    try {
      const body = await res.json();
      if (body.error) message = body.error;
    } catch (_) { /* javob JSON emas */ }
    throw new Error(message);
  }
  return res.json();
}

async function refreshList() {
  try {
    const params = new URLSearchParams();
    // kpiView aktiv bo'lsa, status bo'yicha SERVERDA filtrlanmaydi — chunki
    // kpiView bir nechta status qiymatini qamrab olishi mumkin (masalan
    // "javobsiz" javob berilmay yopilgan suhbatni ham o'z ichiga oladi).
    // Filtrlash renderList() ichida, mijoz tomonida bo'ladi.
    if (state.filter && !state.kpiView) params.set("status", state.filter);
    if (state.accountFilter) params.set("account", state.accountFilter);
    const qs = params.toString() ? `?${params.toString()}` : "";
    const rows = await api(`/conversations${qs}`);
    state.conversations = rows;
    renderList();
    setConn(true);
  } catch (e) {
    setConn(false);
  }
}

function setConn(online) {
  el.connDot.className = "conn-dot " + (online ? "online" : "offline");
  el.connLabel.textContent = online ? "Ulandi" : "Server javob bermayapti";
}

function shortRef(ref) {
  if (!ref) return "";
  return ref.length > 14 ? `${ref.slice(0, 6)}…${ref.slice(-4)}` : ref;
}

function isOverdue(c) {
  if (!state.slaMinutes || c.first_response_at || c.status === "closed" || !c.needs_response) return false;
  const created = toDate(c.created_at);
  if (!created) return false;
  return (Date.now() - created.getTime()) / 60000 > state.slaMinutes;
}

function displayName(c) {
  return c.cu_name || (c.cu_username ? "@" + c.cu_username : c.customer_ig_id);
}

function avatarHtml(c, size, extraAttrs) {
  extraAttrs = extraAttrs || "";
  if (c.cu_profile_pic) {
    return `<img class="avatar" style="width:${size}px;height:${size}px" src="${escapeHtml(c.cu_profile_pic)}" alt="" referrerpolicy="no-referrer"${extraAttrs}>`;
  }
  return `<span class="avatar" style="width:${size}px;height:${size}px"${extraAttrs}>${initials(c.cu_username || c.customer_ig_id)}</span>`;
}

function matchesSearch(c, q) {
  if (!q) return true;
  const hay = `${c.cu_name || ""} ${c.cu_username || ""} ${c.customer_ig_id} ${c.last_text || ""}`.toLowerCase();
  return hay.includes(q);
}

function matchesKpiView(c) {
  if (!state.kpiView) return true;
  if (state.kpiView === "answered") return !!c.first_response_at;
  if (state.kpiView === "unanswered") return !c.first_response_at && !!c.needs_response;
  if (state.kpiView === "overdue") return isOverdue(c);
  if (state.kpiView === "escalated") return !!c.ai_escalated;
  return true;
}

function renderList() {
  const q = state.searchQuery.trim().toLowerCase();

  if (state.channelFilter === "comment" && !state.selectedPostRef && !q && !state.kpiView) {
    renderPostGrid();
    return;
  }

  let rows = state.channelFilter
    ? state.conversations.filter((c) => c.channel === state.channelFilter)
    : state.conversations;

  if (state.kpiView) rows = rows.filter(matchesKpiView);
  if (q) rows = rows.filter((c) => matchesSearch(c, q));

  let backHtml = "";
  if (state.channelFilter === "comment" && state.selectedPostRef) {
    rows = rows.filter((c) => c.post_ref === state.selectedPostRef);
    backHtml = `<div class="post-back" id="postBack">← Barcha postlar</div>`;
  }
  if (state.kpiView) {
    backHtml += `<div class="kpi-view-banner">Statistikadan: <b>${KPI_VIEW_LABEL[state.kpiView] || state.kpiView}</b>` +
      `<button type="button" id="kpiViewClear">✕ Filtrni tozalash</button></div>`;
  }

  if (!rows.length) {
    el.list.innerHTML = backHtml + `<div class="empty-hint">Bu bo'limda suhbat yo'q</div>`;
    attachBackHandler();
    attachKpiViewClearHandler();
    return;
  }
  el.list.innerHTML = backHtml + rows.map((c) => `
    <div class="conv-item ${c.id === state.activeId ? "selected" : ""}" data-id="${c.id}">
      ${avatarHtml(c, 34)}
      <div class="conv-main">
        <div class="conv-top">
          <span class="conv-id">${escapeHtml(displayName(c))}</span>
          <span class="conv-time">${timeAgo(c.last_at)}</span>
        </div>
        <div class="conv-preview">${c.last_sender === "operator" ? "Siz: " : ""}${escapeHtml(c.last_text || "")}</div>
        <div class="conv-bottom">
          <span class="chan-icon">${CHAN_ICON[c.channel] || ""}</span>
          <span class="pill ${c.status}">${STATUS_LABEL[c.status] || c.status}</span>
          ${c.ai_escalated ? `<span class="pill escalated">AI yordam so'ramoqda</span>` : ""}
          ${isOverdue(c) ? `<span class="pill overdue">SLA o'tdi</span>` : ""}
          ${!state.accountFilter && c.account_label ? `<span class="pill account-pill">${escapeHtml(c.account_label)}</span>` : ""}
        </div>
      </div>
    </div>
  `).join("");

  el.list.querySelectorAll(".conv-item").forEach((node) => {
    node.addEventListener("click", () => openConversation(Number(node.dataset.id)));
  });
  attachBackHandler();
  attachKpiViewClearHandler();
}

function attachKpiViewClearHandler() {
  const btn = document.getElementById("kpiViewClear");
  if (btn) btn.addEventListener("click", () => { state.kpiView = null; refreshList(); });
}

function applyKpiViewFromUrl() {
  const view = new URLSearchParams(location.search).get("view");
  if (!view) return;
  if (view === "all") {
    state.filter = "";
    state.kpiView = null;
  } else if (view === "closed") {
    state.filter = "closed";
    state.kpiView = null;
  } else if (view === "answered" || view === "unanswered" || view === "overdue" || view === "escalated") {
    state.kpiView = view;
  } else {
    return;
  }
  [...el.tabs.children].forEach((t) => t.classList.toggle("active", !state.kpiView && t.dataset.filter === state.filter));
}

function attachBackHandler() {
  const back = document.getElementById("postBack");
  if (back) back.addEventListener("click", () => { state.selectedPostRef = null; saveFilters(); renderList(); });
}

function renderPostGrid() {
  const byPost = new Map();
  for (const c of state.conversations) {
    if (c.channel !== "comment" || !c.post_ref) continue;
    if (!byPost.has(c.post_ref)) {
      byPost.set(c.post_ref, { post_ref: c.post_ref, thumb: c.post_thumbnail, count: 0, newCount: 0, latest: c.last_at || "" });
    }
    const g = byPost.get(c.post_ref);
    g.count += 1;
    if (c.status === "new") g.newCount += 1;
    if (!g.thumb && c.post_thumbnail) g.thumb = c.post_thumbnail;
    if ((c.last_at || "") > g.latest) g.latest = c.last_at;
  }
  const posts = [...byPost.values()].sort((a, b) => b.latest.localeCompare(a.latest));

  if (!posts.length) {
    el.list.innerHTML = `<div class="empty-hint">Bu bo'limda kommentariya yo'q</div>`;
    return;
  }

  el.list.innerHTML = `<div class="post-grid">${posts.map((p) => `
    <div class="post-card" data-post="${escapeHtml(p.post_ref)}">
      ${p.thumb
        ? `<img src="${escapeHtml(p.thumb)}" alt="" referrerpolicy="no-referrer">`
        : `<div class="post-card-noimg">Post</div>`}
      ${p.newCount ? `<span class="post-card-badge">${p.newCount}</span>` : ""}
      <div class="post-card-count">${p.count} ta kommentariya</div>
    </div>
  `).join("")}</div>`;

  el.list.querySelectorAll(".post-card").forEach((node) => {
    node.addEventListener("click", () => {
      state.selectedPostRef = node.dataset.post;
      saveFilters();
      renderList();
    });
  });
}

function escapeHtml(s) {
  return (s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function openConversation(id) {
  state.activeId = id;
  saveActiveId();
  renderList();
  el.threadEmpty.hidden = true;
  el.threadActive.hidden = false;
  // Telefonda ro'yxat va chat bitta-bittadan ko'rsatiladi (style.css'dagi
  // 880px media query) — suhbat ochilganda chatga o'tamiz, "orqaga"
  // tugmasi shu klassni olib tashlab ro'yxatga qaytaradi. Katta ekranda bu
  // klassning CSS'ga ta'siri yo'q, ikkalasi doim yonma-yon ko'rinaveradi.
  if (el.layout) el.layout.classList.add("thread-open");
  await refreshThread(true);
}

async function refreshThread(forceBottom = false) {
  if (!state.activeId) return;
  const conv = state.conversations.find((c) => c.id === state.activeId);
  if (!conv) return;

  // Bu funksiya har 3 soniyada avtomatik qayta chaqiriladi (pastga qarang).
  // Operator eski xabarlarni o'qish uchun yuqoriga scroll qilgan bo'lsa,
  // har yangilanishda pastga qaytarib yuborish noqulay edi (haqiqiy
  // shikoyat). Shuning uchun faqat ALLAQACHON pastda (oxirgi xabarda)
  // bo'lsa, yangilanishdan keyin ham pastda qoldiramiz. forceBottom —
  // boshqa suhbatga o'tilganda (eskisining scroll holati bu yerga
  // aloqasi yo'q) yoki operator javob yuborganda ishlatiladi.
  const SCROLL_BOTTOM_THRESHOLD = 60;
  const wasNearBottom = forceBottom || el.threadBody.scrollHeight - el.threadBody.scrollTop - el.threadBody.clientHeight
    <= SCROLL_BOTTOM_THRESHOLD;
  const prevScrollTop = el.threadBody.scrollTop;

  el.threadAvatar.outerHTML = avatarHtml(conv, 36, ' id="threadAvatar"');
  el.threadAvatar = document.getElementById("threadAvatar");
  el.threadName.textContent = displayName(conv);
  const chanLabel = CHAN_LABEL[conv.channel] || conv.channel;
  const postPrefix = conv.channel === "story" ? "Story" : "Post";
  const postPart = conv.post_ref ? ` · ${postPrefix} ${shortRef(conv.post_ref)}` : "";
  el.threadMeta.textContent = `${chanLabel}${postPart} · #${conv.id}`;
  if (conv.post_permalink || conv.post_thumbnail) {
    el.postStrip.hidden = false;
    el.postStrip.href = conv.post_permalink || "#";
    el.postStripThumb.src = conv.post_thumbnail || "";
    el.postStripThumb.style.visibility = conv.post_thumbnail ? "visible" : "hidden";
    el.postStripCaption.textContent = conv.post_caption ? conv.post_caption.slice(0, 80) : (conv.channel === "story" ? "Hikoya" : "Post");
  } else {
    el.postStrip.hidden = true;
  }

  el.threadStatus.textContent = STATUS_LABEL[conv.status] || conv.status;
  el.threadStatus.className = "pill " + conv.status;
  el.closeBtn.disabled = conv.status === "closed";
  el.closeBtn.textContent = conv.status === "closed" ? "Yopilgan" : "Yopish";

  const messages = await api(`/conversations/${state.activeId}/messages`);
  state.activeMessages = messages;
  el.threadBody.innerHTML = messages.map((m) => {
    const isAi = m.operator_name === AI_BOT_NAME;
    const hasScore = m.ai_score !== null && m.ai_score !== undefined;
    const scoreCls = !hasScore ? "" : m.ai_flagged ? "crit" : m.ai_score >= 75 ? "good" : m.ai_score >= 50 ? "warn" : "crit";
    const scoreBadge = hasScore
      ? `<span class="msg-score ${scoreCls}" data-tip="${escapeHtml(m.ai_reasoning || "")}">${m.ai_flagged ? "⚑ " : ""}${Math.round(m.ai_score)}%</span>`
      : "";
    return `
    <div class="msg ${m.sender_type}${isAi ? " ai-msg" : ""}">
      ${isAi ? `<span class="ai-tag">${AI_SPARK_ICON} AI javob</span>` : ""}
      ${escapeHtml(m.text)}
      <span class="msg-time">${clockTime(m.sent_at)}${m.operator_name && !isAi ? " · " + escapeHtml(m.operator_name) : ""}${scoreBadge}</span>
    </div>
  `;
  }).join("");
  el.threadBody.scrollTop = wasNearBottom ? el.threadBody.scrollHeight : prevScrollTop;

  // Komentariyaga javob 24-soatlik oyna bilan cheklanmaydi — faqat DM/story uchun tekshiramiz.
  if (conv.channel === "comment") {
    el.windowWarning.hidden = true;
    el.sendBtn.disabled = false;
  } else {
    const lastCustomerMsg = [...messages].reverse().find((m) => m.sender_type === "customer");
    const lastDate = lastCustomerMsg ? toDate(lastCustomerMsg.sent_at) : null;
    const hoursSince = lastDate ? (Date.now() - lastDate.getTime()) / 3600000 : Infinity;
    const windowClosed = hoursSince > 24;
    el.windowWarning.hidden = !windowClosed;
    el.sendBtn.disabled = windowClosed;
  }

  el.escalatedBanner.hidden = !conv.ai_escalated;
}

function saveFilters() {
  try {
    localStorage.setItem("inbox_filter", state.filter);
    localStorage.setItem("inbox_chan", state.channelFilter);
    localStorage.setItem("inbox_post", state.selectedPostRef || "");
    localStorage.setItem("inbox_account", state.accountFilter || "");
  } catch (_) { /* localStorage yo'q bo'lsa e'tiborsiz qoldiriladi */ }
}

async function loadAccounts() {
  try {
    const accounts = await api("/accounts");
    let saved = "";
    try { saved = localStorage.getItem("inbox_account") || ""; } catch (_) { /* yo'q */ }
    el.accountSelect.innerHTML = `<option value="">Barcha akkauntlar</option>` +
      accounts.map((a) => `<option value="${a.id}">${escapeHtml(a.label)}</option>`).join("");
    if (saved && accounts.some((a) => String(a.id) === saved)) {
      state.accountFilter = saved;
      el.accountSelect.value = saved;
    }
    if (accounts.length <= 1) {
      el.accountSelect.closest(".account-switch").style.display = "none";
    }
  } catch (_) { /* akkauntlar ro'yxati kelmasa jim o'tiladi, filtr "barchasi" bo'lib qoladi */ }
}

el.accountSelect.addEventListener("change", (e) => {
  state.accountFilter = e.target.value;
  saveFilters();
  refreshList();
});

function saveActiveId() {
  try {
    if (state.activeId) localStorage.setItem("inbox_active", String(state.activeId));
    else localStorage.removeItem("inbox_active");
  } catch (_) { /* localStorage yo'q bo'lsa e'tiborsiz qoldiriladi */ }
}

function restoreFilters() {
  try {
    const f = localStorage.getItem("inbox_filter");
    const c = localStorage.getItem("inbox_chan");
    const p = localStorage.getItem("inbox_post");
    if (f !== null) {
      state.filter = f;
      [...el.tabs.children].forEach((t) => t.classList.toggle("active", t.dataset.filter === f));
    }
    if (c !== null) {
      state.channelFilter = c;
      [...el.chanTabs.children].forEach((t) => t.classList.toggle("active", t.dataset.chan === c));
    }
    if (p) {
      state.selectedPostRef = p;
    }
  } catch (_) { /* localStorage yo'q bo'lsa standart holat qoladi */ }
}

async function restoreActiveConversation() {
  // Statistikadagi shikoyat ro'yxatidan "/?conv=123" ko'rinishida kelinadi —
  // bu holda localStorage'dagi oxirgi suhbat emas, aynan so'ralgani ochiladi.
  const wanted = new URLSearchParams(location.search).get("conv");
  if (wanted) {
    if (!state.conversations.some((c) => String(c.id) === wanted)) {
      // Suhbat boshqa akkauntga tegishli bo'lsa, joriy filtr uni yashirib
      // turgan bo'ladi — filtrni olib tashlab, ro'yxatni qayta yuklaymiz.
      state.accountFilter = "";
      el.accountSelect.value = "";
      saveFilters();
      await refreshList();
    }
    if (state.conversations.some((c) => String(c.id) === wanted)) {
      openConversation(Number(wanted));
      history.replaceState(null, "", location.pathname);
      return;
    }
  }
  try {
    const saved = localStorage.getItem("inbox_active");
    if (saved && state.conversations.some((c) => String(c.id) === saved)) {
      openConversation(Number(saved));
    }
  } catch (_) { /* localStorage yo'q bo'lsa e'tiborsiz qoldiriladi */ }
}

el.tabs.addEventListener("click", (e) => {
  const btn = e.target.closest(".tab");
  if (!btn) return;
  state.filter = btn.dataset.filter;
  state.kpiView = null;
  [...el.tabs.children].forEach((t) => t.classList.toggle("active", t === btn));
  saveFilters();
  refreshList();
});

el.chanTabs.addEventListener("click", (e) => {
  const btn = e.target.closest(".chip");
  if (!btn) return;
  state.channelFilter = btn.dataset.chan;
  state.selectedPostRef = null;
  [...el.chanTabs.children].forEach((t) => t.classList.toggle("active", t === btn));
  saveFilters();
  renderList();
});

el.closeBtn.addEventListener("click", async () => {
  if (!state.activeId) return;
  await api(`/conversations/${state.activeId}/close`, { method: "POST" });
  await refreshList();
  await refreshThread(true);
});

if (el.threadBackBtn) {
  el.threadBackBtn.addEventListener("click", () => {
    // Faqat telefon uchun: chatni yopib, suhbatlar ro'yxatiga qaytaradi.
    // state.activeId'ga tegmaymiz — fon yangilanishi davom etadi, qaytib
    // kirganda suhbat qayta yuklanishini kutib o'tirmaydi.
    if (el.layout) el.layout.classList.remove("thread-open");
  });
}

el.replyText.addEventListener("input", () => {
  el.replyText.style.height = "auto";
  el.replyText.style.height = Math.min(el.replyText.scrollHeight, 140) + "px";
});

el.replyText.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) {
    e.preventDefault();
    el.composer.requestSubmit();
  }
});

el.composer.addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = el.replyText.value.trim();
  if (!text || !state.activeId) return;
  el.sendBtn.disabled = true;
  try {
    await api(`/conversations/${state.activeId}/reply`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    el.replyText.value = "";
    el.replyText.style.height = "auto";
    await refreshList();
    await refreshThread(true);
  } catch (err) {
    showToast("Yuborilmadi: " + err.message);
  } finally {
    el.sendBtn.disabled = false;
  }
});

function showGlobalToast(message, isError) {
  el.globalToast.textContent = message;
  el.globalToast.className = "toast toast-global" + (isError ? " error" : "");
  el.globalToast.hidden = false;
  setTimeout(() => { el.globalToast.hidden = true; }, 5000);
}

if (el.syncBtn) {
  el.syncBtn.addEventListener("click", async () => {
    el.syncBtn.disabled = true;
    el.syncBtn.textContent = "Sinxronlanmoqda…";
    try {
      const result = await api("/sync", { method: "POST" });
      showGlobalToast(`Yuklandi: ${result.imported_comments} komment, ${result.imported_dms} DM xabari.`);
      await refreshList();
    } catch (err) {
      showGlobalToast("Sinxronlashda xatolik yuz berdi.", true);
    } finally {
      el.syncBtn.disabled = false;
      el.syncBtn.textContent = "Tarixni sinxronlash";
    }
  });
}

document.addEventListener("click", (e) => {
  const openPopover = document.querySelector(".msg-score-popover");
  const badge = e.target.closest(".msg-score");
  if (openPopover) openPopover.remove();
  if (badge && badge.dataset.tip && (!openPopover || openPopover.dataset.owner !== badge.dataset.tip)) {
    const pop = document.createElement("div");
    pop.className = "msg-score-popover";
    pop.textContent = badge.dataset.tip;
    pop.dataset.owner = badge.dataset.tip;
    badge.appendChild(pop);
    e.stopPropagation();
  }
});

el.searchInput.addEventListener("input", (e) => {
  state.searchQuery = e.target.value;
  renderList();
});

restoreFilters();
applyKpiViewFromUrl();
fetch("/settings/sla").then((r) => r.json()).then((d) => { state.slaMinutes = d.sla_minutes; renderList(); }).catch(() => {});
loadAccounts().then(() => refreshList().then(restoreActiveConversation));
setInterval(refreshList, 4000);
setInterval(() => { if (state.activeId) refreshThread(); }, 3000);
