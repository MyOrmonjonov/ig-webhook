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
let nextCursor = null;
let allReviews = [];

function formatDate(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("uz-UZ", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

function starsHtml(rating) {
  const r = Math.round(Number(rating) || 0);
  return "★".repeat(r) + "☆".repeat(Math.max(0, 5 - r));
}

function reviewCardHtml(item) {
  const author = item.author || {};
  const hasReply = !!item.reply;
  return `
    <div class="unanswered-card" data-review-id="${escapeHtml(item.id)}">
      <div class="unanswered-card-main">
        <div class="unanswered-meta">
          <span class="count-badge">${starsHtml(item.rating)}</span>
          <span>${escapeHtml(author.name || "Noma'lum")}</span>
          <span>${formatDate(item.created_at)}</span>
        </div>
        <div class="unanswered-text">${escapeHtml(item.text || "(matnsiz sharh)")}</div>
        ${hasReply ? `
          <div class="review-reply-box review-reply-sent">
            <strong>Sizning javobingiz${item.reply.state === "PENDING" ? " (tasdiqlanmoqda)" : ""}:</strong>
            <div>${escapeHtml(item.reply.text)}</div>
          </div>
        ` : `
          <div class="review-reply-box">
            <textarea class="review-reply-input" placeholder="Javob yozing..." rows="2"></textarea>
            <button class="unanswered-resolve-btn review-reply-send">Javob yuborish</button>
          </div>
        `}
      </div>
    </div>
  `;
}

function wireReplyButtons() {
  document.querySelectorAll(".review-reply-send").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const card = btn.closest(".unanswered-card");
      const reviewId = card.dataset.reviewId;
      const textarea = card.querySelector(".review-reply-input");
      const text = textarea.value.trim();
      if (!text) return;
      btn.disabled = true;
      textarea.disabled = true;
      try {
        await api("/settings/google-reviews/reply", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ account: currentAccount, review_id: reviewId, text }),
        });
        await loadReviews();
      } catch (err) {
        btn.disabled = false;
        textarea.disabled = false;
        alert("Xatolik: " + err.message);
      }
    });
  });
}

async function loadReviews() {
  const list = document.getElementById("reviewsList");
  const empty = document.getElementById("reviewsEmpty");
  const disabled = document.getElementById("reviewsDisabled");
  const loadMoreBtn = document.getElementById("reviewsLoadMoreBtn");
  empty.hidden = true;
  disabled.hidden = true;
  loadMoreBtn.hidden = true;
  if (!currentAccount) { list.innerHTML = ""; return; }

  let result;
  try {
    result = await api(`/settings/google-reviews?account=${currentAccount}`);
  } catch (err) {
    list.innerHTML = `<div class="unanswered-empty">Yuklab bo'lmadi: ${escapeHtml(err.message)}</div>`;
    return;
  }

  if (!result.enabled) {
    list.innerHTML = "";
    disabled.hidden = false;
    return;
  }

  allReviews = result.data || [];
  nextCursor = (result.pagination || {}).next_cursor || null;

  if (!allReviews.length) {
    list.innerHTML = "";
    empty.hidden = false;
    return;
  }

  list.innerHTML = allReviews.map(reviewCardHtml).join("");
  wireReplyButtons();
  loadMoreBtn.hidden = !nextCursor;
}

async function loadMore() {
  if (!nextCursor) return;
  const btn = document.getElementById("reviewsLoadMoreBtn");
  btn.disabled = true;
  try {
    const result = await api(`/settings/google-reviews?account=${currentAccount}&cursor=${encodeURIComponent(nextCursor)}`);
    allReviews = allReviews.concat(result.data || []);
    nextCursor = (result.pagination || {}).next_cursor || null;
    document.getElementById("reviewsList").innerHTML = allReviews.map(reviewCardHtml).join("");
    wireReplyButtons();
    btn.hidden = !nextCursor;
  } catch (err) {
    alert("Xatolik: " + err.message);
  } finally {
    btn.disabled = false;
  }
}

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
    await loadReviews();
  });
}

(async function init() {
  document.getElementById("reviewsLoadMoreBtn").addEventListener("click", loadMore);
  await wireAccountSelect();
  await loadReviews();
})();
