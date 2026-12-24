const STATUS_LABEL = { new: "Yangi", answered: "Javob berildi", closed: "Yopilgan" };

function fmtMinutes(min) {
  if (min === null || min === undefined || isNaN(min)) return "—";
  if (min < 60) return `${Math.round(min)} daq`;
  const h = Math.floor(min / 60);
  // Kunlab cho'zilgan qiymatlar ("156 soat 36 daq") kartaga sig'may, ikki
  // qatorga bo'linib ketardi — bir sutkadan oshsa kun+soat ko'rsatiladi.
  if (h >= 24) {
    const d = Math.floor(h / 24);
    const rh = h % 24;
    return rh ? `${d} kun ${rh} soat` : `${d} kun`;
  }
  const m = Math.round(min % 60);
  return m ? `${h} soat ${m} daq` : `${h} soat`;
}

let accountFilter = "";
try { accountFilter = localStorage.getItem("inbox_account") || ""; } catch (_) { /* yo'q */ }

let allAccounts = [];

async function loadAccounts() {
  try {
    const res = await fetch("/accounts");
    allAccounts = await res.json();

    const sel = document.getElementById("accountSelect");
    sel.innerHTML = `<option value="">Barcha akkauntlar</option>` +
      allAccounts.map((a) => `<option value="${a.id}">${a.label}</option>`).join("");
    // Bitta akkauntli mijozga tanlash elementi ko'rsatilmaydi.
    if (allAccounts.length <= 1) {
      const sw = sel.closest(".account-switch");
      if (sw) sw.style.display = "none";
    }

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
    });
  } catch (_) { /* akkauntlar kelmasa jim o'tiladi */ }
}

async function load() {
  const qs = accountFilter ? `?account=${accountFilter}` : "";
  const res = await fetch(`/stats/data${qs}`);
  const data = await res.json();
  renderKpis(data.team, data.first_responder);
  renderStatusBars(data.team.by_status);
  renderOperators(data.operators);
  renderOverdueBanner(data.team);
  renderVolumeChart(data.daily_volume || []);
  renderChannelChart(data.channels || []);
  renderHourlyChart(data.hourly || []);
  renderResponderChart(data.first_responder, data.ai_delay_seconds);
  loadComplaints();
  if (!slaEditedByUser) {
    document.getElementById("slaInput").value = data.team.sla_minutes;
  }
}

const WEEKDAY_SHORT = ["Yak", "Dush", "Sesh", "Chor", "Pay", "Jum", "Shan"];

// --- Diagramma uchun umumiy hover-tooltip ---------------------------------
// Har bir diagramma o'z `title` atributiga tayanmaydi: brauzerning o'z
// tooltipi sekin chiqadi va uslublanmaydi. Shuning uchun bitta umumiy,
// uslublangan tooltip ishlatiladi.
let chartTip = null;

function showChartTip(target, html) {
  if (!chartTip) {
    chartTip = document.createElement("div");
    chartTip.className = "chart-tip";
    document.body.appendChild(chartTip);
  }
  chartTip.innerHTML = html;
  chartTip.hidden = false;
  const r = target.getBoundingClientRect();
  const t = chartTip.getBoundingClientRect();
  // Ekrandan chiqib ketmasligi uchun chap/o'ng chekkaga tiqilib qoladi.
  let left = r.left + r.width / 2 - t.width / 2;
  left = Math.max(8, Math.min(left, window.innerWidth - t.width - 8));
  chartTip.style.left = `${left}px`;
  chartTip.style.top = `${Math.max(8, r.top - t.height - 8)}px`;
}

function hideChartTip() {
  if (chartTip) chartTip.hidden = true;
}

function bindChartTips(root) {
  root.querySelectorAll("[data-tip]").forEach((node) => {
    node.addEventListener("mouseenter", () => showChartTip(node, node.dataset.tip));
    node.addEventListener("mouseleave", hideChartTip);
    // Sensorli ekranlarda hover yo'q — bosish bilan ham ko'rsatamiz.
    node.addEventListener("click", (e) => { e.stopPropagation(); showChartTip(node, node.dataset.tip); });
  });
}

document.addEventListener("click", hideChartTip);
window.addEventListener("scroll", hideChartTip, true);

const MONTH_SHORT = ["yan", "fev", "mar", "apr", "may", "iyn", "iyl", "avg", "sen", "okt", "noy", "dek"];

function renderVolumeChart(days) {
  const el = document.getElementById("volumeChart");
  if (!days.length) {
    el.innerHTML = `<div class="empty-hint">Ma'lumot yo'q</div>`;
    return;
  }
  const counts = days.map((d) => d.count);
  const max = Math.max(...counts, 1);
  const total = counts.reduce((a, b) => a + b, 0);
  const peak = Math.max(...counts);
  const today = new Date().toISOString().slice(0, 10);

  el.innerHTML = `
    <div class="chart-summary">Jami <b>${total}</b> ta suhbat · eng yuqori kunda <b>${peak}</b> ta</div>
    <div class="vchart">
      <div class="vchart-grid"><span></span><span></span><span></span></div>
      <div class="vchart-bars">${days.map((d) => {
        const h = d.count ? Math.max((d.count / max) * 100, 3) : 1.5;
        const dt = new Date(d.date + "T00:00:00Z");
        const wd = WEEKDAY_SHORT[dt.getUTCDay()];
        const label = `${dt.getUTCDate()} ${MONTH_SHORT[dt.getUTCMonth()]}`;
        const isToday = d.date === today;
        // Yorliq FAQAT eng yuqori kun va bugun ustida — har bir ustunga raqam
        // yozish diagrammani o'qib bo'lmas holga keltiradi.
        const showVal = d.count === peak || isToday;
        return `
          <div class="vbar-slot${isToday ? " today" : ""}" data-tip="<b>${label}</b> (${wd})<br>${d.count} ta suhbat">
            <span class="vbar-val${showVal && d.count ? "" : " ghost"}">${d.count}</span>
            <div class="vbar" style="height:${h}%"></div>
            <span class="vbar-label">${wd}</span>
          </div>`;
      }).join("")}</div>
    </div>`;
  bindChartTips(el);
}

const CHANNEL_META = {
  comment: { label: "Komentariya", cls: "c1" },
  dm: { label: "Direct xabar", cls: "c2" },
  story: { label: "Hikoyaga javob", cls: "c3" },
};

function renderChannelChart(channels) {
  const el = document.getElementById("channelChart");
  if (!el) return;
  const total = channels.reduce((a, c) => a + c.count, 0);
  if (!total) {
    el.innerHTML = `<div class="empty-hint">Ma'lumot yo'q</div>`;
    return;
  }
  el.innerHTML = `<div class="cat-rows">${channels.map((c) => {
    const meta = CHANNEL_META[c.channel] || { label: c.channel, cls: "c1" };
    const pct = Math.round((c.count / total) * 100);
    return `
      <div class="cat-row" data-tip="<b>${meta.label}</b><br>${c.count} ta · ${pct}%">
        <span class="cat-swatch ${meta.cls}"></span>
        <span class="cat-name">${meta.label}</span>
        <span class="cat-track"><span class="cat-fill ${meta.cls}" style="width:${c.count ? Math.max(pct, 1.5) : 0}%"></span></span>
        <span class="cat-val"><b>${c.count}</b> · ${pct}%</span>
      </div>`;
  }).join("")}</div>`;
  bindChartTips(el);
}

function renderResponderChart(fr, delaySeconds) {
  const el = document.getElementById("responderChart");
  if (!el || !fr) return;
  const total = fr.total || 0;
  if (!total) {
    el.innerHTML = `<div class="empty-hint">Ma'lumot yo'q</div>`;
    return;
  }
  const sub = document.getElementById("responderSub");
  if (sub) {
    sub.textContent = delaySeconds > 0
      ? `AI javob berishdan oldin operatorga ${delaySeconds} soniya imkon beradi — shu vaqtda operator ulgursa, AI aralashmaydi`
      : "AI darhol javob beradi — operatorga kutish vaqti berilmagan";
  }
  const rows = [
    { label: "Operator javob berdi", count: fr.operator || 0, cls: "c1" },
    { label: "AI javob berdi", count: fr.ai || 0, cls: "c3" },
    { label: "Hali javobsiz", count: fr.unanswered || 0, cls: "c2" },
  ];
  el.innerHTML = `<div class="cat-rows">${rows.map((r) => {
    const pct = Math.round((r.count / total) * 100);
    return `
      <div class="cat-row" data-tip="<b>${r.label}</b><br>${r.count} ta suhbat · ${pct}%">
        <span class="cat-swatch ${r.cls}"></span>
        <span class="cat-name">${r.label}</span>
        <span class="cat-track"><span class="cat-fill ${r.cls}" style="width:${r.count ? Math.max(pct, 1.5) : 0}%"></span></span>
        <span class="cat-val"><b>${r.count}</b> · ${pct}%</span>
      </div>`;
  }).join("")}</div>`;
  bindChartTips(el);
}

function renderHourlyChart(hours) {
  const el = document.getElementById("hourlyChart");
  if (!el) return;
  const counts = hours.map((h) => h.count);
  const total = counts.reduce((a, b) => a + b, 0);
  if (!total) {
    el.innerHTML = `<div class="empty-hint">Ma'lumot yo'q</div>`;
    return;
  }
  const max = Math.max(...counts, 1);
  const peakHour = hours.find((h) => h.count === max);
  el.innerHTML = `
    <div class="chart-summary">Eng band vaqt: <b>${String(peakHour.hour).padStart(2, "0")}:00</b> (${max} ta xabar)</div>
    <div class="hchart">${hours.map((h) => {
      const height = h.count ? Math.max((h.count / max) * 100, 3) : 1.5;
      const isPeak = h.count === max;
      return `
        <div class="hbar-slot${isPeak ? " peak" : ""}" data-tip="<b>${String(h.hour).padStart(2, "0")}:00</b><br>${h.count} ta xabar">
          <div class="hbar" style="height:${height}%"></div>
          <span class="hbar-label">${h.hour % 3 === 0 ? String(h.hour).padStart(2, "0") : ""}</span>
        </div>`;
    }).join("")}</div>`;
  bindChartTips(el);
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

function renderKpis(team, firstResponder) {
  const total = Object.values(team.by_status || {}).reduce((a, b) => a + b, 0);
  const closed = team.by_status?.closed || 0;
  const closedPct = total ? Math.round((closed / total) * 100) : 0;
  const slaPct = team.sla_compliance_pct;
  const slaCls = tierClass(slaPct, 80, 50);
  const slaIconColor = slaCls === "crit" ? "red" : slaCls === "warn" ? "" : "green";
  const unanswered = team.unanswered ?? 0;
  const unansweredPct = total ? Math.round((unanswered / total) * 100) : 0;
  // Kam javobsiz = yaxshi, shuning uchun shkala teskari (tierClass teskarisi).
  const unansweredCls = unansweredPct >= 50 ? "crit" : unansweredPct >= 20 ? "warn" : "good";

  // Rahbar birinchi navbatda shu to'rt savolga javob izlaydi: nechtasiga javob
  // berildi, nechtasi javobsiz, nechtasi kechikdi, javoblarning ohangi qanday.
  // Shuning uchun kartalar aynan shu tartibda.
  const answered = total - unanswered;
  const answeredPct = total ? Math.round((answered / total) * 100) : 0;
  const overdueNow = team.sla_overdue_now || 0;
  const overdueCls = overdueNow > 0 ? (overdueNow >= 5 ? "crit" : "warn") : "good";
  const complaints = team.complaints || {};
  const complaintTotal = complaints.total || 0;
  const complaintCls = complaintTotal === 0 ? "good" : (complaints.severe > 0 ? "crit" : "warn");

  const cards = [
    {
      label: "Jami suhbatlar",
      tip: "Tizimga tushgan barcha suhbatlar soni: Instagram kommentariyalari, Direct xabarlar va hikoyaga javoblar birgalikda. Bir mijozning ketma-ket yozgan xabarlari BITTA suhbat deb sanaladi.",
      val: total, sub: "barcha kanallar bo'yicha", icon: "chat", color: "blue",
      href: "/?view=all",
    },
    {
      label: "Javob berilgan",
      tip: "Kamida bitta javob ketgan suhbatlar soni — javobni operator yozganmi yoki AI yozganmi, farqi yo'q. Hisob: jami suhbatlar minus javobsizlar.",
      val: answered,
      sub: total ? `jamining ${answeredPct}%` : "suhbat yo'q",
      cls: answeredPct >= 80 ? "good" : answeredPct >= 50 ? "warn" : "crit",
      icon: "check",
      color: answeredPct >= 80 ? "green" : answeredPct >= 50 ? "amber" : "red",
      href: "/?view=answered",
    },
    {
      // Javobsiz suhbatlar — eng harakatga chorlovchi ko'rsatkich: bu raqam
      // o'sib borsa, demak jamoa murojaatlarga ulgurmayapti.
      label: "Javobsiz",
      tip: "Mijoz yozgan, lekin hali BIRORTA ham javob ketmagan suhbatlar. Yopilgan suhbatlar ham shu yerga kiradi, agar ularga javob yozilmagan bo'lsa. Bu raqam o'sib borsa — murojaatlar e'tibordan chetda qolayapti.",
      val: unanswered,
      sub: total ? `jamining ${unansweredPct}%` : "suhbat yo'q",
      cls: unansweredCls,
      icon: "alert",
      color: unansweredCls === "crit" ? "red" : unansweredCls === "warn" ? "amber" : "green",
      href: "/?view=unanswered",
    },
    {
      label: "Kech qolgan",
      tip: `HOZIR kutib turgan suhbatlar: javob berilmagan, yopilmagan va mijoz yozganiga ${team.sla_minutes} daqiqadan oshgan. Bu "jonli" raqam — javob yozilsa darhol kamayadi. Hoziroq javob berish kerak bo'lganlar shular.`,
      val: overdueNow,
      sub: overdueNow ? `SLA chegarasi ${team.sla_minutes} daq` : "kechikkan suhbat yo'q",
      cls: overdueCls,
      icon: "clock",
      color: overdueCls === "crit" ? "red" : overdueCls === "warn" ? "amber" : "green",
      href: "/?view=overdue",
    },
    {
      label: "Shikoyatlar",
      tip: "AI har bir kelgan mijoz xabarini o'qib, norozilik bildirganini belgilaydi (oddiy savol — narx, yozilish, ish vaqti — shikoyat sanalmaydi). Har biriga 1-5 ball qo'yiladi; 4-5 ball \"jiddiy\" deb alohida sanaladi. Ro'yxati pastda.",
      val: complaintTotal,
      sub: complaintTotal
        ? `${complaints.severe || 0} ta jiddiy · ${complaints.unanswered || 0} ta javobsiz`
        : (complaints.scored_messages ? "norozi mijoz yo'q" : "hali tahlil qilinmagan"),
      cls: complaintCls,
      icon: "alert",
      color: complaintCls === "crit" ? "red" : complaintCls === "warn" ? "amber" : "green",
      scrollTo: "#complaintsPanel",
    },
    {
      label: "O'rtacha FRT",
      tip: "Mijoz yozgandan BIRINCHI javob ketgunga qadar o'tgan o'rtacha vaqt. Faqat javob berilgan suhbatlar hisobga olinadi — javobsizlar bu o'rtachaga kirmaydi. (FRT — First Response Time)",
      val: fmtMinutes(team.avg_frt_minutes), sub: `${team.frt_sample || 0} ta suhbat bo'yicha`, icon: "clock", color: "blue",
      href: "/?view=answered",
    },
    {
      label: "O'rtacha TTR",
      tip: "Suhbat boshlangandan to operator uni \"Yopish\" tugmasi bilan yakunlagunga qadar o'tgan o'rtacha vaqt. Faqat YOPILGAN suhbatlar hisobga olinadi. (TTR — Time to Resolution)",
      val: fmtMinutes(team.avg_ttr_minutes), sub: `${team.ttr_sample || 0} ta yopilgan suhbat`, icon: "history", color: "blue",
      href: "/?view=closed",
    },
    {
      label: "Yopilgan",
      tip: "Operator \"Yopish\" tugmasini bosib yakunlagan suhbatlar ulushi. Hisob: yopilgan suhbatlar / jami suhbatlar. Suhbat avtomatik yopilmaydi — faqat operator yopadi.",
      val: closedPct + "%", sub: `${closed} ta suhbat`, icon: "check", color: "green",
      href: "/?view=closed",
    },
    {
      label: "SLA bajarilishi",
      tip: `Javob berilgan suhbatlarning qanchasiga belgilangan ${team.sla_minutes} daqiqa ichida ulgurilgan. Hisob: vaqtida javob berilganlar / jami javob berilganlar. Chegarani pastdagi "SLA sozlamasi" bo'limidan o'zgartirasiz.`,
      val: slaPct === null ? "—" : slaPct + "%",
      sub: `${team.sla_sample || 0} ta suhbat · chegara ${team.sla_minutes} daq`,
      cls: slaCls,
      icon: "alert",
      color: slaIconColor || "blue",
      href: "/?view=answered",
    },
  ];

  // Javoblarning OHANGI: AI har bir javobni o'qib, muloyimlik va to'liqlik
  // bo'yicha baholaydi. Rahbar uchun "yaxshi/o'rtacha/yomon" deb yoziladi —
  // quruq raqamdan ko'ra tushunarliroq.
  const aiCls = tierClass(team.avg_ai_quality, 75, 50);
  const q = team.avg_ai_quality;
  const qLabel = (q === null || q === undefined) ? "—"
    : q >= 75 ? `Yaxshi · ${Math.round(q)}`
    : q >= 50 ? `O'rtacha · ${Math.round(q)}`
    : `Yomon · ${Math.round(q)}`;
  cards.push({
    label: "Javoblar ohangi",
    tip: "Mijozga ketgan HAR BIR javobni (operator yozganini ham, AI yozganini ham) alohida AI o'qib chiqadi va ikki narsani baholaydi: muloyimlik va savolga to'liq javob berilganmi. Shundan 100 ballik o'rtacha chiqadi: 75+ yaxshi, 50-75 o'rtacha, 50 dan past yomon. Shubhali javoblar bayroq bilan belgilanadi.",
    val: qLabel,
    sub: team.ai_quality_sample
      ? `${team.ai_quality_sample} ta javob · ${team.ai_flagged_total || 0} ta ogohlantirish`
      : "hali javob baholanmagan",
    cls: aiCls,
    icon: "sparkles",
    color: aiCls === "crit" ? "red" : aiCls === "warn" ? "amber" : "blue",
  });

  // Operator va AI qanchasiga BIRINCHI bo'lib javob bergani — "Kim birinchi
  // javob berdi" panelidagi bir xil ma'lumot, lekin yuqoridagi asosiy
  // raqamlar qatorida ham ko'rinib tursin deb alohida karta qilib chiqarildi.
  const fr = firstResponder || {};
  const frTotal = fr.total || 0;
  const operatorPct = frTotal ? Math.round(((fr.operator || 0) / frTotal) * 100) : 0;
  const aiPct = frTotal ? Math.round(((fr.ai || 0) / frTotal) * 100) : 0;
  cards.push({
    label: "Operator javob berdi",
    tip: "Nechta suhbatga BIRINCHI bo'lib jonli operator (AI emas) javob bergan. Hisob jamidan: operator birinchi javob bergan suhbatlar / jami suhbatlar.",
    val: fr.operator || 0,
    sub: frTotal ? `jamining ${operatorPct}%` : "suhbat yo'q",
    icon: "check",
    color: "blue",
  });
  cards.push({
    label: "AI javob berdi",
    tip: "Nechta suhbatga BIRINCHI bo'lib AI (bot) javob bergan — operator ulgurmagan yoki umuman kerak bo'lmagan. Hisob jamidan: AI birinchi javob bergan suhbatlar / jami suhbatlar.",
    val: fr.ai || 0,
    sub: frTotal ? `jamining ${aiPct}%` : "suhbat yo'q",
    icon: "sparkles",
    color: "blue",
  });

  document.getElementById("kpiRow").innerHTML = cards.map((c) => `
    <div class="kpi-card${(c.href || c.scrollTo) ? " clickable" : ""}">
      <div class="kpi-icon ${c.color}">${ICONS[c.icon]}</div>
      <div class="kpi-body">
        <div class="klabel"><span class="klabel-text">${c.label}</span>${c.tip ? `<span class="klabel-info" data-tip="${c.tip.replace(/"/g, "&quot;")}">?</span>` : ""}</div>
        <div class="kval ${c.cls || ""}">${c.val}</div>
        <div class="ksub">${c.sub}</div>
      </div>
    </div>
  `).join("");

  // Kartaning o'zini bossa — tegishli ro'yxatga o'tadi (Inbox'da filtrlangan
  // holda) yoki shu sahifadagi tegishli jadvalga pastga tushadi. "?" tugmasi
  // bosilganda esa FAQAT izoh ochiladi, navigatsiya bo'lmasligi kerak.
  [...document.getElementById("kpiRow").children].forEach((node, i) => {
    const c = cards[i];
    if (!c.href && !c.scrollTo) return;
    node.addEventListener("click", (e) => {
      if (e.target.closest(".klabel-info")) return;
      if (c.href) {
        location.href = c.href;
      } else if (c.scrollTo) {
        document.querySelector(c.scrollTo)?.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });
  });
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
    // Rahbar uchun quruq raqam ("68") emas, so'z bilan ham yoziladi.
    const qWord = !hasQ ? "" : o.avg_quality >= 75 ? "Yaxshi" : o.avg_quality >= 50 ? "O'rtacha" : "Yomon";
    return `
    <tr>
      <td>${escapeHtml(o.operator_name)}</td>
      <td>${o.total_replies ?? 0}</td>
      <td>${o.conversations_replied ?? 0}</td>
      <td>${o.first_responses ?? 0}</td>
      <td>${fmtMinutes(o.avg_frt_minutes)}</td>
      <td>
        ${hasQ ? `<span class="ai-score ${qCls}">${qWord} · ${Math.round(o.avg_quality)}</span>` : "—"}
        ${o.flagged_count ? `<span class="ai-flag-badge" title="${o.flagged_count} ta ogohlantirish">⚑ ${o.flagged_count}</span>` : ""}
      </td>
    </tr>
  `;
  }).join("");
}

function escapeHtml(s) {
  return (s || "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function fmtWhen(iso) {
  if (!iso) return "—";
  // SQLite yozuvlari timezone'siz keladi (UTC deb olinadi), Graph API esa
  // o'z offseti bilan — ikkalasini ham to'g'ri o'qiymiz.
  const hasOffset = /T.*([zZ]|[+-]\d{2}:?\d{2})$/.test(iso);
  const d = hasOffset ? new Date(iso) : new Date(iso.replace(" ", "T") + "Z");
  if (isNaN(d.getTime())) return "—";
  const mins = Math.floor((Date.now() - d.getTime()) / 60000);
  const rel = mins < 1 ? "hozir" : mins < 60 ? `${mins} daq oldin`
    : mins < 1440 ? `${Math.floor(mins / 60)} soat oldin`
    : `${Math.floor(mins / 1440)} kun oldin`;
  const exact = d.toLocaleString("uz-UZ", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  return `${rel}<br><span class="ksub">${exact}</span>`;
}

const SEVERITY_LABEL = { 1: "Yengil", 2: "Yengil", 3: "O'rta", 4: "Jiddiy", 5: "Juda jiddiy" };

async function loadComplaints() {
  const panel = document.getElementById("complaintsPanel");
  try {
    const qs = accountFilter ? `?account=${accountFilter}` : "";
    const rows = await (await fetch(`/stats/complaints${qs}`)).json();
    if (!rows.length) { panel.hidden = true; return; }
    panel.hidden = false;
    document.getElementById("complaintsCount").textContent = `${rows.length} ta`;
    document.getElementById("complaintRows").innerHTML = rows.map((r) => {
      const who = r.cu_name || (r.cu_username ? "@" + r.cu_username : r.customer_ig_id);
      const sev = r.severity || 1;
      const sevCls = sev >= 4 ? "crit" : sev === 3 ? "warn" : "";
      const answered = !!r.first_response_at;
      return `
      <tr>
        <td><a href="/?conv=${r.conversation_id}" class="complaint-who">${escapeHtml(who)}</a></td>
        <td class="complaint-text">${escapeHtml(r.text || "")}</td>
        <td>${escapeHtml(r.category || "—")}</td>
        <td><span class="ai-score ${sevCls}">${SEVERITY_LABEL[sev] || sev}</span></td>
        <td><span class="pill ${answered ? "answered" : "new"}">${answered ? "Javob berilgan" : "Javobsiz"}</span></td>
        <td>${fmtWhen(r.sent_at)}</td>
      </tr>`;
    }).join("");
  } catch (_) {
    panel.hidden = true;
  }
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
    // Jadvalning o'ng chekkasidagi ustunlarda izoh oynasi ekrandan chiqib
    // ketardi — shuning uchun joylashtirgandan keyin o'lchab, kerak bo'lsa
    // o'ng tomonga tekislanadi.
    const r = pop.getBoundingClientRect();
    if (r.right > window.innerWidth - 8) {
      pop.style.left = "auto";
      pop.style.right = "0";
    }
    e.stopPropagation();
  }
});

loadAccounts().then(load);
setInterval(load, 15000);
