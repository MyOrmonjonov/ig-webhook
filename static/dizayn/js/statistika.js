/* Statistika. Raqamlar serverdagi /stats/data dan keladi, har 15 soniyada yangilanadi, faqat oʻzgargan qismi qayta chiziladi. */
import { $, $$, h, ik, son, foiz, davom, vaqt, oldin, narx, oqiMatn, yoz, takror, xabar, OY, HAFTA, YUKL, xatoJoy } from './umumiy.js';
import { KANAL } from './inbox.js';

const JIDDIY = { 1: 'Yengil', 2: 'Yengil', 3: 'Oʻrta', 4: 'Jiddiy', 5: 'Juda jiddiy' };
const nima = (sarl, matn) => `<button class="nima" type="button" data-m="${h(sarl)}|${h(matn)}" aria-label="${h(sarl)}: izoh">?</button>`;
const bol = (a, j, n) => `<div class="bol" role="img" aria-label="${n}: ${a.map(x => x[0] + ' ' + x[1]).join(', ')}">${a.filter(x => x[1]).map(([m, v, c, q]) => `<i class="${q ? 'tq' : ''}" style="flex:${v} 0 0;background:${c}" data-m="${son(v)} ta|${m}, ${foiz(v, j)}%">${v / j > .09 ? foiz(v, j) + '%' : ''}</i>`).join('')}</div><ul class="afs">${a.map(([m, v, c]) => `<li><i style="background:${c}"></i>${m} <b>${son(v)}</b></li>`).join('')}</ul>`;
const ikki = n => String(n).padStart(2, '0');

export function statistika(P) {
  let D = null, SH = [], matn = '', toxta;
  async function ol() {
    const a = P.akk, q = a ? `?account=${a}` : '', [t, s] = await Promise.all([oqiMatn('/stats/data' + q), oqiMatn('/stats/complaints' + q)]);
    if (a !== P.akk || t + s === matn) return false; matn = t + s; D = JSON.parse(t); SH = JSON.parse(s); P.sla = D.team.sla_minutes; return true;
  }
  /* hammasi bir joyda hisoblanadi, boʻlimlar shundan oladi */
  function jamla() {
    const t = D.team, hol = { yangi: t.by_status?.new || 0, javob: t.by_status?.answered || 0, yopiq: t.by_status?.closed || 0 }, jami = Object.values(t.by_status || {}).reduce((a, b) => a + b, 0), yoq = t.unanswered || 0;
    const kan = (D.channels || []).map(c => [KANAL[c.channel]?.[1] || c.channel, c.count, c.channel]), bor = kan.reduce((a, k) => a + k[1], 0);
    /* server kanallar roʻyxatida WhatsApp boʻlmasa, qolgan suhbatlar oʻshaniki: boshqa kanal yoʻq */
    if (jami > bor && !kan.some(k => k[2] === 'whatsapp')) kan.push(['WhatsApp', jami - bor]);
    const soat = (D.hourly || []).map(x => x.count), ms = Math.max(0, ...soat);
    return { t, hol, jami, yoq, jav: jami - yoq, kan: kan.sort((a, b) => b[1] - a[1]), soat, ms, eng: soat.indexOf(ms), fr: D.first_responder || {}, shik: t.complaints || D.complaints || {}, kun: D.daily_volume || [] };
  }
  /* "?" oxirgi soʻzdan ajralib, yolgʻiz yangi qatorga tushib qolmasin */
  const kpi = (v, izoh, sarl, tush, hav) => { const i = izoh.lastIndexOf(' ') + 1; return `<div>${hav ? `<a href="${hav}">` : ''}<b${String(v).length > 12 ? ' class="uzun"' : ''}>${v}</b>${hav ? '</a>' : ''}<span>${izoh.slice(0, i)}<span class="birga">${izoh.slice(i)}${nima(sarl, tush)}</span></span></div>`; };
  const YOQ = '<p class="bosh-joy">Hali maʼlumot yoʻq.</p>';
  const QISM = {
    ogoh: r => r.t.sla_overdue_now ? `<p class="ogoh">${ik('soat')}<span>Hozir <b>${son(r.t.sla_overdue_now)} ta suhbat</b> ${r.t.sla_minutes} daqiqadan koʻp javob kutmoqda.</span><a href="/?view=overdue">Koʻrish</a></p>` : '',
    kpi: r => `<div class="kpi">${kpi(foiz(r.jav, r.jami) + '%', `${son(r.jami)} ta suhbatdan ${son(r.jav)} tasi javob oldi`, 'Javob olgan suhbatlar', 'Kamida bitta javob ketgan suhbatlar ulushi. Javobni operator yozganmi yoki AI, farqi yoʻq.', '/?view=answered')}${kpi(r.t.sla_compliance_pct === null || r.t.sla_compliance_pct === undefined ? '–' : r.t.sla_compliance_pct + '%', `javob ${r.t.sla_minutes} daqiqa ichida berilgan`, 'Muddatida berilgan javob (SLA)', `Javob olgan suhbatlarning nechtasiga ${r.t.sla_minutes} daqiqa ichida ulgurilgan. Muddatni shu sahifaning oxirida oʻzgartirasiz.`)}${kpi(davom(r.t.avg_frt_minutes), 'oʻrtacha birinchi javob', 'Birinchi javob tezligi (FRT)', `Mijoz yozganidan birinchi javobgacha oʻtgan oʻrtacha vaqt. ${son(r.t.frt_sample)} ta suhbat boʻyicha, javobsizlar kirmaydi.`)}${kpi(foiz(r.fr.ai, r.fr.total) + '%', 'birinchi javobni AI bergan', 'AI ulushi', 'Nechta suhbatga birinchi boʻlib operator emas, AI javob bergan.')}${kpi(son(r.yoq), 'suhbat hali javobsiz', 'Javobsiz suhbatlar', 'Mijoz yozgan, lekin birorta javob ketmagan suhbatlar. Javob berilmay yopilganlari ham kiradi, faqat emoji yoki stiker yuborilganlari kirmaydi.', '/?view=unanswered')}</div>`,
    ust: r => `<h2>${r.ms ? `Eng band soat ${ikki(r.eng)}:00` : 'Hali xabar yoʻq'}</h2><p>${r.ms ? `Shu soatda ${son(r.ms)} ta xabar kelgan. Minora atrofidagi 24 ustun kunning soatlari, Toshkent vaqti bilan.` : 'Xabar kela boshlasa, eng band soat shu yerda koʻrinadi.'}</p>`,
    s24: r => r.soat.map((v, i) => `<button type="button" class="${r.ms && i === r.eng ? 'eng' : ''}" data-s="${i}" data-m="${son(v)} ta xabar|${ikki(i)}:00–${ikki(i + 1)}:00" aria-label="${i}:00, ${v} ta xabar"><i style="height:${r.ms ? v / r.ms * 82 : 0}%"></i></button>`).join(''),
    kpi2: r => `<div class="kpi ikki">${kpi(davom(r.t.avg_ttr_minutes), 'oʻrtacha yopilish vaqti', 'Yopilish vaqti (TTR)', `Suhbat boshlanganidan operator uni yopgunigacha. ${son(r.t.ttr_sample)} ta yopilgan suhbat boʻyicha.`, '/?view=closed')}${kpi(foiz(r.hol.yopiq, r.jami) + '%', `suhbat yopilgan, ${son(r.hol.yopiq)} ta`, 'Yopilgan suhbatlar', 'Suhbat oʻzi yopilmaydi, faqat operator yopadi.', '/?view=closed')}${kpi(son(r.shik.total), r.shik.total ? `shikoyat, ${son(r.shik.severe)} tasi jiddiy, ${son(r.shik.unanswered)} tasi javobsiz` : 'shikoyat', 'Shikoyatlar', 'AI har bir mijoz xabarini oʻqib, norozilik bildirganini ajratadi. Oddiy savol shikoyat sanalmaydi.', '#norozi')}${kpi(r.t.avg_ai_quality === null || r.t.avg_ai_quality === undefined ? '–' : Math.round(r.t.avg_ai_quality), `javoblar ohangi, 100 dan${r.t.ai_flagged_total ? `. ${son(r.t.ai_flagged_total)} ta javobda ogohlantirish` : ''}`, 'Javoblar ohangi', `Har bir javobni alohida AI muloyimlik va toʻliqlik boʻyicha baholaydi. 75 dan yuqori yaxshi, 50 dan past yomon. ${son(r.t.ai_quality_sample)} ta javob baholangan.`)}</div>`,
    kun: r => { const m = Math.max(1, ...r.kun.map(k => k.count)), K = r.kun.map(k => new Date(k.date + 'T00:00:00Z')); return `<h2>Suhbatlar kunma-kun</h2><p>Oxirgi ${r.kun.length} kun.</p>${r.kun.length ? `<div class="dim">${r.kun.map(({ count: v }, i) => `<button type="button" data-m="${son(v)} ta suhbat|${K[i].getUTCDate()}-${OY[K[i].getUTCMonth()]}, ${HAFTA[K[i].getUTCDay()].toLowerCase()}" aria-label="${K[i].getUTCDate()}-${OY[K[i].getUTCMonth()]}: ${v}">${v && (v === m || i === r.kun.length - 1) ? v : ''}<i style="height:${v / m * 84}%"></i></button>`).join('')}</div><div class="odim" aria-hidden="true">${K.map(d => `<span>${HAFTA[d.getUTCDay()]}</span>`).join('')}</div>` : YOQ}`; },
    kan: r => `<h2>Mijozlar qayerdan yozadi</h2>${r.jami ? `<ul class="qtr">${r.kan.map(([n, v]) => `<li data-m="${son(v)} ta suhbat|${h(n)}, ${foiz(v, r.jami)}%"><span>${h(n)}</span><span class="tas"><i style="width:${v / Math.max(1, r.kan[0][1]) * 100}%"></i></span><b>${son(v)}</b></li>`).join('')}</ul>` : YOQ}`,
    bir: r => `<h2>Birinchi boʻlib kim javob berdi</h2>${r.fr.total ? bol([['AI', r.fr.ai || 0, 'var(--firuza)'], ['Operator', r.fr.operator || 0, 'var(--kobalt)'], ['Hali javobsiz', r.fr.unanswered || 0, 'var(--zafar)', 1]], r.fr.total, 'Birinchi javob') : YOQ}`,
    hol: r => `<h2>Suhbatlar holati</h2>${r.jami ? bol([['Javob berilgan', r.hol.javob, 'var(--firuza)'], ['Yopilgan', r.hol.yopiq, 'var(--kobalt)'], ['Yangi', r.hol.yangi, 'var(--zafar)', 1]], r.jami, 'Holat') : YOQ}`,
    norozi: () => `<h2>Norozi mijozlar</h2><p>AI xabarlarni oʻqib, shikoyatlarni ajratadi.</p>${SH.length ? `<table class="stack" style="margin-top:10px"><thead><tr><th>Mijoz</th><th>Nima degan</th><th>Turkum</th><th>Jiddiyligi</th><th>Javob</th><th>Qachon</th></tr></thead><tbody>${SH.map(n => `<tr><td data-l="Mijoz"><a href="/?conv=${n.conversation_id}"><b>${h(n.cu_name || (n.cu_username ? '@' + n.cu_username : n.customer_ig_id))}</b></a></td><td data-l="Nima degan"><div class="sozi" title="${h(n.reasoning)}">${narx(n.text)}</div></td><td data-l="Turkum">${h(n.category || '–')}</td><td data-l="Jiddiyligi"><span class="teg ${n.severity >= 4 ? 'm' : n.severity === 3 ? 'z' : ''}">${JIDDIY[n.severity] || 'Yengil'}</span></td><td data-l="Javob"><span class="teg ${n.first_response_at ? 'f' : 'z'}">${n.first_response_at ? 'Berilgan' : 'Javobsiz'}</span></td><td data-l="Qachon">${oldin(vaqt(n.sent_at))}</td></tr>`).join('')}</tbody></table>` : '<p class="bosh-joy">Shikoyat yoʻq.</p>'}`,
    lidlar: () => { const L = D.leads || [], j = L.reduce((a, x) => ({ jami: a.jami + x.jami, yangi: a.yangi + x.yangi, boglandi: a.boglandi + x.boglandi, yozildi: a.yozildi + x.yozildi, rad: a.rad + x.rad }), { jami: 0, yangi: 0, boglandi: 0, yozildi: 0, rad: 0 });
      return `<h2>Lidlar boʻyicha operatorlar</h2><p>Mijoz telefon raqamini qoldirgan murojaatlar. Qabulga kelmoqchi boʻlgani — asosiy natija.</p>${L.length ? `<table class="stack" style="margin-top:10px"><thead><tr><th>Kim oldi</th><th class="r">Jami lid</th><th class="r">Hali tegilmagan</th><th class="r">Bogʻlanildi</th><th class="r">Qabulga kelmoqchi</th><th class="r">Rad etdi</th><th class="r">Kelish ulushi</th></tr></thead><tbody>${L.map(o => `<tr><td data-l="Kim oldi"><b>${o.operator_name ? h(o.operator_name) : 'Hali hech kim olmagan'}</b></td><td class="r" data-l="Jami lid">${son(o.jami)}</td><td class="r" data-l="Hali tegilmagan">${o.yangi ? `<span class="teg z">${son(o.yangi)}</span>` : '0'}</td><td class="r" data-l="Bogʻlanildi">${son(o.boglandi)}</td><td class="r" data-l="Qabulga kelmoqchi"><b>${son(o.yozildi)}</b></td><td class="r" data-l="Rad etdi">${son(o.rad)}</td><td class="r" data-l="Kelish ulushi">${o.jami ? foiz(o.yozildi, o.jami) + '%' : '–'}</td></tr>`).join('')}</tbody><tfoot><tr><td><b>Jami</b></td><td class="r">${son(j.jami)}</td><td class="r">${son(j.yangi)}</td><td class="r">${son(j.boglandi)}</td><td class="r"><b>${son(j.yozildi)}</b></td><td class="r">${son(j.rad)}</td><td class="r">${j.jami ? foiz(j.yozildi, j.jami) + '%' : '–'}</td></tr></tfoot></table>` : '<p class="bosh-joy">Hali lid yoʻq. Mijoz telefon raqamini yozishi bilan shu yerda koʻrinadi.</p>'}`; },
    oper: () => `<h2>Operatorlar samaradorligi</h2><p>${P.akk ? 'Tanlangan akkaunt' : 'Barcha akkauntlar'} boʻyicha.</p>${D.operators?.length ? `<table class="stack" style="margin-top:10px"><thead><tr><th>Kim</th><th class="r">Javoblar</th><th class="r">Suhbatlar</th><th class="r">Birinchi boʻlib</th><th class="r">Oʻrtacha tezlik</th><th class="r">Javob ohangi, 100 dan</th></tr></thead><tbody>${D.operators.map(o => `<tr><td data-l="Kim"><b>${h(o.operator_name)}</b></td><td class="r" data-l="Javoblar">${son(o.total_replies)}</td><td class="r" data-l="Suhbatlar">${son(o.conversations_replied)}</td><td class="r" data-l="Birinchi boʻlib">${son(o.first_responses)}</td><td class="r" data-l="Oʻrtacha tezlik">${davom(o.avg_frt_minutes)}</td><td class="r" data-l="Javob ohangi, 100 dan"><span>${o.avg_quality === null || o.avg_quality === undefined ? '–' : Math.round(o.avg_quality)}${o.flagged_count ? ` <span class="teg m">${o.flagged_count} ta ogohlantirish</span>` : ''}</span></td></tr>`).join('')}</tbody></table>` : '<p class="bosh-joy">Hali hech kim javob yozmagan.</p>'}`
  };
  const joy = (k, teg = 'div', x = '') => `<${teg} data-q="${k}"${x}></${teg}>`;
  function chiz() {
    const akkN = P.akk ? P.AKK.find(a => String(a.id) === P.akk)?.label : 'barcha akkauntlar';
    P.ish.innerHTML = `<div class="sahifa"><header><div><h1>Statistika</h1><p>Barcha vaqt boʻyicha, ${h(akkN || 'barcha akkauntlar')}.</p></div></header>${D ? '' : `<div id="st-y">${YUKL}</div>`}
      <div${D ? '' : ' hidden'}>${joy('ogoh')}${joy('kpi')}
      <section class="joy soatlar"><div class="kan" id="st-joy">${joy('ust', 'div', ' class="ust"')}</div>${joy('s24', 'div', ' class="s24"')}<div class="o24" aria-hidden="true">${Array.from({ length: 24 }, (_, i) => `<span>${i % 3 ? '' : ikki(i)}</span>`).join('')}</div></section>
      ${joy('kpi2')}<div class="ustun may" style="border:0">${['kun', 'kan', 'bir', 'hol'].map(k => joy(k, 'section')).join('')}</div>
      ${joy('lidlar', 'section', ' class="may" id="lidlar"')}${joy('norozi', 'section', ' class="may" id="norozi"')}${joy('oper', 'section', ' class="may"')}
      <form class="may" id="sla-f" style="display:flex;flex-wrap:wrap;gap:14px 18px;align-items:end"><div style="flex:1 1 320px"><h2>Javob muddati (SLA)</h2><p>Birinchi javob shu vaqt ichida berilishi kerak. Oʻtib ketgan suhbat qizil boʻladi.</p></div><div><label class="nm" for="sla-n">Daqiqa</label><input class="mat" id="sla-n" name="n" type="number" min="1" required value="${P.sla || ''}" style="width:110px"></div><button class="tug kob">Saqlash</button></form></div></div>`;
    if (D) { yangila(); P.sahna.joy($('#st-joy', P.ish), 'soat', sahnaga); }
  }
  function sahnaga(m) { const r = jamla(); m.soat.v = Array.from({ length: 24 }, (_, i) => r.ms ? (r.soat[i] || 0) / r.ms : 0); m.soat.peak = r.ms ? r.eng : -1; m.soat.hover = -1; }
  function yangila() {
    const r = jamla(); for (const k in QISM) { const el = $(`[data-q="${k}"]`, P.ish), y = QISM[k](r); if (el && el.eski !== y) el.innerHTML = el.eski = y; }
    if (P.sahna.m) sahnaga(P.sahna.m);
  }
  return {
    async och() {
      const bor = !!D; chiz(); toxta?.(); let yangi;
      try { await P.tayyor; yangi = await ol(); } catch (x) { if (P.kor === 'statistika' && $('#st-y', P.ish)) $('#st-y', P.ish).innerHTML = xatoJoy(x); return; }
      if (P.kor !== 'statistika') return; if (!bor) chiz(); else if (yangi) yangila(); toxta?.(); toxta = takror(async () => { if (await ol() && P.kor === 'statistika') yangila(); }, 15000);
    },
    yop() { toxta?.(); toxta = null; },
    async akkaunt() { matn = ''; try { await ol(); if (P.kor === 'statistika') chiz(); } catch (x) { xabar(x.message, 'xato'); } },
    amal: { qayta() { P.qayta(); } },
    async yubor(f) {
      if (f.id !== 'sla-f') return; const n = Math.round(+$('#sla-n', f).value), t = $('.tug', f); if (!(n >= 1)) return; t.disabled = true;
      try { await yoz('/settings/sla', { minutes: n }); P.sla = n; if (await ol()) yangila(); xabar('Javob muddati saqlandi'); } catch (x) { xabar('Saqlanmadi. ' + x.message, 'xato'); } t.disabled = false;
    }
  };
}
