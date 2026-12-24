/* Inbox: suhbatlar roʻyxati, ochiq suhbat, javob yozish.
   Roʻyxat har 4 soniyada, ochiq suhbat har 3 soniyada soʻraladi, lekin ekranda faqat oʻzgargan joy yangilanadi. */
import { $, $$, h, ik, veb, narx, tok, aylantir, nrm, son, vaqt, daq, qancha, sana, oldin, oqi, oqiMatn, yoz, takror, eslab, eslat, xabar, oyna, kalitlar, kam, YUKL, xatoJoy, AI_NOMI } from './umumiy.js';
import { bazaOl, forma } from './bilim.js';

export const KANAL = { comment: ['izoh', 'Izoh'], dm: ['dm', 'Direct'], story: ['hikoya', 'Hikoya'], whatsapp: ['wa', 'WhatsApp'] };
const HOL = { new: 'yangi', answered: 'javob', closed: 'yopiq' };
const FILTR = [['', 'Hammasi'], ['new', 'Yangi'], ['answered', 'Javob berildi'], ['closed', 'Yopilgan']];
const QADAM = 60;                                                                  // roʻyxat 60 tadan ochiladi: suhbat minglab boʻlsa ham sekinlashmaydi
const KUN = 24 * 60;                                                               // Instagram va WhatsApp 24 soatdan keyin javob yozdirmaydi

export function inbox(P) {
  const S = { f: eslab('inbox_filter'), kan: eslab('inbox_chan'), post: '', q: '', kpi: '', sel: +eslab('inbox_active') || null, n: QADAM, qor: {}, saqla: null, organdi: null };
  if (!KANAL[S.kan]) S.kan = ''; if (!FILTR.some(f => f[0] === S.f)) S.f = '';
  let SUH = [], matnR = null, XAB = [], matnX = null, akkR = null, oxirgi = '', SHIK = new Map(), kechik, toxtat = [];
  const QATOR = new Map(), SARL = {};                                              // id -> roʻyxatdagi tugma
  const ish = () => P.ish, topS = id => SUH.find(s => s.id === id);

  /* ---------- server qatori -> suhbat ---------- */
  const telefon = t => /^998\d{9}$/.test(t) ? `+998 ${t.slice(3, 5)} ${t.slice(5, 8)} ${t.slice(8, 10)} ${t.slice(10)}` : /^\d{10,15}$/.test(t) ? '+' + t : t;
  const suhbat = c => ({
    id: c.id, ism: c.cu_name || (c.cu_username ? '@' + c.cu_username : c.channel === 'whatsapp' ? telefon(c.customer_ig_id) : c.customer_ig_id) || 'Mijoz',
    login: c.cu_username, rasm: c.cu_profile_pic, kan: c.channel, akk: c.ig_account_id, akkN: c.account_label,
    hol: HOL[c.status] || 'yangi', kerak: c.needs_response !== 0, ai: !!c.ai_escalated && c.status !== 'closed',
    boshi: vaqt(c.created_at), birinchi: vaqt(c.first_response_at), yopilgan: vaqt(c.closed_at), yopgan: c.closed_by,
    oxMatn: c.last_text, oxKim: c.last_sender, ox: vaqt(c.last_at),
    post: c.post_ref, postRasm: c.post_thumbnail, postHavola: c.post_permalink, postMatn: c.post_caption
  });
  const kutyapti = s => s.hol === 'yangi' && s.kerak;
  /* Navbat: eng koʻp kutgan birinchi. Bir sutkadan oshganlari (koʻpiga javob yozib ham boʻlmaydi) oxirida, yangisidan eskisiga. */
  const eski = s => daq(s.ox) > KUN, navbat = l => l.sort((a, b) => eski(a) - eski(b) || (eski(a) ? b.ox - a.ox : a.ox - b.ox)), birinchi = () => (navbat(SUH.filter(kutyapti))[0] || SUH[0])?.id || null;
  /* Statistikadagi "kech qolgan" bilan bir xil taʼrif: umuman javob olmagan va muddati oʻtgan */
  const kech = s => !!P.sla && !s.birinchi && s.hol !== 'yopiq' && s.kerak && daq(s.boshi) > P.sla;
  const holi = s => kech(s) ? 'kech' : s.hol === 'yangi' && !s.kerak ? 'yopiq' : s.hol;
  const KPI = {
    answered: ['Javob berilgan suhbatlar', s => s.birinchi], unanswered: ['Javobsiz suhbatlar', s => !s.birinchi && s.kerak],
    overdue: ['Muddati oʻtgan suhbatlar', kech], escalated: ['AI yordam soʻragan suhbatlar', s => s.ai]
  };
  const harf = s => { const m = s.ism.replace(/^[@+]/, ''); return s.kan === 'whatsapp' && /^\d/.test(m) ? m.slice(-2) : [...m].slice(0, 2).join(''); };
  const avatar = s => h(harf(s)) + (veb(s.rasm) ? `<img src="${veb(s.rasm)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : '');

  /* ---------- roʻyxat ---------- */
  const royxat = () => {
    const q = nrm(S.q), f = HOL[S.f];
    return SUH.filter(s => (S.kpi ? KPI[S.kpi][1](s) : !f || s.hol === f) && (!S.kan || s.kan === S.kan) && (!S.post || s.post === S.post)
      && (!q || (s.izla ??= nrm(`${s.ism} ${s.login || ''} ${s.oxMatn || ''}`)).includes(q)));
  };
  function qator(s) {
    let e = QATOR.get(s.id);
    if (!e) {
      e = document.createElement('button'); e.type = 'button'; e.className = 'sh'; e.dataset.a = 'tanla'; e.dataset.id = s.id; e.title = s.akkN || ''; e.eski = {};
      e.innerHTML = `<span class="av"></span><span class="n"></span><span class="t"></span><span class="g"></span>${tok(holi(s))}`; QATOR.set(s.id, e);
    }
    const k = kech(s), yangi = {
      av: avatar(s) + ik(KANAL[s.kan]?.[0] || 'dm'),
      n: `<b>${h(s.ism)}</b><span class="${k ? 'k' : ''}">${qancha(daq(k ? s.boshi : s.ox))}${k ? ' kutmoqda' : ''}</span>`,
      t: (s.oxKim === 'operator' ? 'Javob: ' : '') + h(s.oxMatn),
      g: s.ai ? '<span class="teg z">AI yordam soʻramoqda</span>' : ''
    };
    for (const j in yangi) if (e.eski[j] !== yangi[j]) $('.' + j, e).innerHTML = e.eski[j] = yangi[j];
    e.classList.toggle('tegli', !!yangi.g); const t = $('.tok', e), y = holi(s); if (t.dataset.h !== y) t.dataset.h = y;
    s.id === S.sel ? e.setAttribute('aria-current', 'true') : e.removeAttribute('aria-current');
    return e;
  }
  const sarlavha = n => SARL[n] ||= Object.assign(document.createElement('h3'), { textContent: n });
  function chizRo() {
    const r = $('.ruy', ish()); if (!r) return;
    const a = royxat(), gr = [['Javob kutmoqda', navbat(a.filter(kutyapti))], ['Javob berilgan', a.filter(s => s.hol === 'javob')], ['Yopilgan', a.filter(s => s.hol === 'yopiq')], ['Javob shart emas', a.filter(s => s.hol === 'yangi' && !s.kerak)]];
    const el = []; let qoldi = S.n;
    for (const [nom, l] of gr) { if (!l.length || !qoldi) continue; el.push(sarlavha(nom)); for (const s of l.slice(0, qoldi)) el.push(qator(s)); qoldi -= Math.min(qoldi, l.length); }
    if (!a.length) el.push(bosh(matnR === null ? 'Yuklanmoqda' : S.q ? 'Bunday suhbat topilmadi. Boshqa soʻz bilan qidirib koʻring.' : 'Bu yerda suhbat yoʻq.'));
    /* faqat oʻrni oʻzgargan qatorlar koʻchadi, shuning uchun aylantirish va belgilar sakramaydi */
    let p = r.firstChild; for (const x of el) x === p ? p = p.nextSibling : r.insertBefore(x, p);
    while (p) { const x = p; p = p.nextSibling; x.remove(); }
    S.jami = a.length;

    const n = SUH.filter(kutyapti).length;
    $('.ro .tep p', ish()).textContent = matnR === null ? '' : n ? `${son(n)} ta savol javob kutmoqda` : 'Hamma savolga javob berilgan';
    $$('[data-f]', ish()).forEach(b => b.setAttribute('aria-pressed', !S.kpi && b.dataset.f === S.f)); $$('[data-kan]', ish()).forEach(b => b.setAttribute('aria-pressed', b.dataset.kan === S.kan));
    const k = $('.kpi-f', ish()); k.hidden = !S.kpi; if (S.kpi) $('span', k).textContent = `${KPI[S.kpi][0]}: ${son(a.length)}`;
    postlar();
  }
  const bosh = m => { const p = SARL.bosh ||= Object.assign(document.createElement('p'), { className: 'bosh-joy' }); if (p.textContent !== m) p.textContent = m; return p; };
  /* "Izoh" tanlanganda: qaysi post ostida nechta savol kutyapti */
  function postlar() {
    const el = $('.postlar', ish()), m = new Map();
    if (S.kan === 'comment') for (const s of SUH) if (s.kan === 'comment' && s.post) {
      const g = m.get(s.post) || { y: 0, n: 0, ox: 0 }; g.n++; g.y += kutyapti(s); g.r ||= veb(s.postRasm); g.m ||= s.postMatn; g.ox = Math.max(g.ox, s.ox || 0); m.set(s.post, g);
    }
    const l = [...m].sort((a, b) => b[1].ox - a[1].ox).slice(0, 40), html = l.length < 2 ? '' : l.map(([id, g]) => `<button type="button" data-a="post" data-p="${h(id)}" aria-pressed="${S.post === id}" title="${h((g.m || 'Post').slice(0, 80))}" aria-label="Post: ${g.n} ta izoh, ${g.y} tasi kutmoqda">${g.r ? `<img src="${g.r}" alt="" referrerpolicy="no-referrer">` : 'Post'}${g.y ? `<b>${g.y}</b>` : ''}</button>`).join('');
    if (el.eski !== html) { el.eski = html; el.innerHTML = html; } el.hidden = !html;
  }
  async function royxatOl() {
    const akk = P.akk; let t;
    try { t = await oqiMatn('/conversations' + (akk ? `?account=${akk}` : '')); P.aloqa(true); }
    catch (x) { P.aloqa(false); if (matnR === null) throw x; return; }
    if (akk !== P.akk || (t === matnR && akk === akkR)) return;
    const ilk = matnR === null || akk !== akkR; matnR = t; akkR = akk; SUH = JSON.parse(t).map(suhbat);
    if (ilk) { for (const id of QATOR.keys()) if (!topS(id)) QATOR.delete(id); return chizRo(); }
    /* avval belgi aylanadi (savol javobga aylandi), keyin qator oʻz guruhiga koʻchadi */
    let aylandi = false;
    for (const s of SUH) { const e = QATOR.get(s.id); if (!e?.isConnected) continue; const b = $('.tok', e), y = holi(s); if (b.dataset.h !== y) { b.dataset.h = y; aylandi = true; } }
    clearTimeout(kechik); aylandi && !kam.matches ? kechik = setTimeout(chizRo, 760) : chizRo();
    /* ochiq suhbatga yangi xabar kelgan boʻlsa, navbatdagi soʻrovni kutmaymiz: belgi va xabar birga oʻzgaradi */
    const s = topS(S.sel); if (s && oxirgi !== s.oxMatn + s.ox) { oxirgi = s.oxMatn + s.ox; await xabOl(false).catch(() => { }); }
    chizBosh(); chizMaz();
  }

  /* ---------- ochiq suhbat ---------- */
  const kanalN = s => KANAL[s.kan]?.[1] || s.kan;
  function chizSuh() {
    const el = $('.suh', ish()), s = topS(S.sel); if (!el) return;
    if (!s) { el.innerHTML = `<p class="bosh-joy">${SUH.length ? 'Chapdan suhbat tanlang.' : ''}</p>`; return; }
    el.innerHTML = `<div class="oq-y"><header><button class="dum qayt" type="button" data-a="orqaga" aria-label="Roʻyxatga qaytish">${ik('orqa')}</button>${tok(holi(s))}<div><h2></h2><p></p></div><div class="ama"></div></header>
      <div class="xab" tabindex="0" aria-label="Xabarlar"></div>
      <form class="yoz" id="yoz"><div class="yoz-u"></div><div class="tez" role="group" aria-label="Bilim bazasidan qoʻyish" hidden></div><div class="qat"><textarea class="mat" id="javob-m" rows="1" placeholder="Javobingizni yozing" aria-label="Javob matni">${h(S.qor[s.id] || '')}</textarea><button class="tug kob" aria-label="Yuborish">${ik('dm')}<span>Yuborish</span></button></div></form></div>
      <aside class="maz"></aside>`;
    chizBosh(); chizMaz(); tezkor();
  }
  function chizBosh() {
    const s = topS(S.sel), el = $('.oq-y>header', ish()); if (!s || !el) return;
    const t = $('.tok', el); if (t.dataset.h !== holi(s)) aylantir(t, holi(s));
    const yangi = { h2: h(s.ism), p: `${h(kanalN(s))}, ${h(s.akkN || '')}`.replace(/, $/, ''),
      '.ama': `${SHIK.has(s.id) ? `<span class="teg m">Shikoyat: ${h(SHIK.get(s.id))}</span>` : ''}<button class="tug sokin" type="button" data-a="yop"${s.hol === 'yopiq' ? ' disabled' : ''}>${ik('tek')}<span>${s.hol === 'yopiq' ? 'Yopilgan' : 'Suhbatni yopish'}</span></button>` };
    for (const j in yangi) { const x = $(j, el); if (x.eski !== yangi[j]) x.innerHTML = x.eski = yangi[j]; }
  }
  /* AI javobi va operator javobining sifat bahosi */
  const baho = x => {
    if (x.ai_score === null || x.ai_score === undefined) return '';
    const b = Math.round(x.ai_score), c = x.ai_flagged || b < 50 ? 'y' : b < 75 ? 'o' : '';
    return ` <button class="baho ${c}" type="button" data-m="${h(`${x.ai_flagged ? 'Eʼtibor bering: ' : ''}ohang ${b}, 100 dan`)}|${h(x.ai_reasoning || 'AI bu javobni muloyimlik va toʻliqlik boʻyicha baholagan.')}">${x.ai_flagged ? ik('bell') : ''}ohang ${b}</button>`;
  };
  function pufak(x, yangi) {
    const biz = x.sender_type !== 'customer', ai = x.operator_name === AI_NOMI, v = vaqt(x.sent_at);
    const kim = !biz ? '' : ai ? 'AI. ' : x.operator_name ? (x.operator_name === P.ism ? 'Siz. ' : h(x.operator_name) + '. ') : '';
    return `<div class="x ${biz ? 'biz' : ''} ${ai ? 'ai' : ''} ${yangi ? 'yangi' : ''}"><p>${narx(x.text)}</p><small>${kim}<time data-v="${+v || ''}" title="${sana(v)}">${oldin(v)}</time>${baho(x)}</small>${S.saqla !== x.id ? '' : S.organdi ? '<div class="organdi"><span>AI bu javobni oʻrgandi</span><button class="saq" type="button" data-a="organdi">Koʻrib chiqish</button><button class="saq" type="button" data-a="organmasin">Oʻrganmasin</button></div>' : '<button class="saq" type="button" data-a="saqla">Shu javobni bilim bazasiga saqlash</button>'}</div>`;
  }
  const post = s => s.postHavola || s.postRasm ? `<a class="postk"${veb(s.postHavola) ? ` href="${veb(s.postHavola)}" target="_blank" rel="noopener"` : ''}>${veb(s.postRasm) ? `<img src="${veb(s.postRasm)}" alt="" referrerpolicy="no-referrer">` : ''}<span><b>${s.kan === 'story' ? 'Mijoz shu hikoyaga yozgan' : 'Izoh shu post ostida'}</b>${h((s.postMatn || '').slice(0, 90))}</span>${veb(s.postHavola) ? ik('tashqi') : ''}</a>` : '';
  function chizXab(eski, pastga) {
    const el = $('.xab', ish()), s = topS(S.sel); if (!el || !s) return;
    const past = pastga || el.scrollHeight - el.scrollTop - el.clientHeight <= 60, joy = el.scrollTop;   // yuqorida eski xabarni oʻqiyotgan boʻlsa, joyidan siljitilmaydi
    el.innerHTML = post(s) + XAB.map(x => pufak(x, eski && !eski.has(x.id))).join(''); el.scrollTop = past ? el.scrollHeight : joy;
    chizMaz(); chizYoz();
  }
  async function xabOl(pastga) {
    const id = S.sel; if (!id || !topS(id)) return;
    const t = await oqiMatn(`/conversations/${id}/messages`); if (id !== S.sel) return;
    if (t === matnX) return;
    const eski = matnX === null ? null : new Set(XAB.map(x => x.id)); matnX = t; XAB = JSON.parse(t); chizXab(eski, pastga);
  }

  /* ---------- javob yozish joyi ---------- */
  const oxMijoz = () => [...XAB].reverse().find(x => x.sender_type === 'customer');
  /* Izohga istalgan vaqtda javob yozsa boʻladi, qolgan kanallarda mijozning oxirgi xabaridan keyin 24 soat bor */
  const yopiqmi = s => s.kan !== 'comment' && XAB.length > 0 && !(daq(vaqt(oxMijoz()?.sent_at)) < KUN && oxMijoz());
  function chizYoz() {
    const s = topS(S.sel), el = $('.yoz-u', ish()); if (!s || !el) return; const y = yopiqmi(s);
    const html = y ? `<p class="ogoh">${ik('soat')}<span>Mijozning oxirgi xabaridan 24 soat oʻtgan. U qayta yozmaguncha bu yerdan javob yuborib boʻlmaydi, ${s.kan === 'whatsapp' ? 'WhatsApp' : 'Instagram'} qoidasi shunday.</span></p>`
      : s.ai ? `<p class="ogoh z">${ik('bell')}<span>AI bu suhbatni sizga qoldirdi: ishonchli javob topolmagan yoki mijoz qoʻngʻiroq soʻragan. Javobingizni AI oʻrganib, keyin boshqa mijozlarga ham yozishi mumkin.</span></p>` : '';
    if (el.eski !== html) el.innerHTML = el.eski = html;
    $('#javob-m', ish()).disabled = y; const t = $('#yoz .tug', ish()); if (!S.ketyapti) t.disabled = y; $('.tez', ish()).hidden = y || !$('.tez', ish()).firstChild;
  }
  /* Bilim bazasidagi tayyor javoblar. Baza ochilmagan operatorda bu qator chiqmaydi. */
  async function tezkor() {
    const s = topS(S.sel); if (!P.boshqaruv || !s) return;
    let b; try { b = await bazaOl(s.akk); } catch { return; } const el = $('.tez', ish()); if (!el || S.sel !== s.id) return;
    const m = nrm(oxMijoz()?.text || s.oxMatn), mos = f => kalitlar(f.keywords).concat(f.label).filter(k => { const n = nrm(k); return n.length > 2 && m.includes(n); }).length;
    el.innerHTML = b.fakt.map(f => [mos(f), f]).sort((x, y) => y[0] - x[0]).slice(0, 8).map(([, f]) => `<button type="button" data-a="qoy" data-id="${f.id}">${h(f.label)}</button>`).join(''); chizYoz();
  }
  async function yubor() {
    const s = topS(S.sel), t = $('#javob-m', ish()), tug = $('#yoz .tug', ish()), v = t.value.trim(); if (!s || S.ketyapti) return; if (!v) return t.focus();
    S.ketyapti = true; tug.disabled = true; $('span', tug).textContent = 'Yuborilmoqda';
    try {
      const soragan = s.ai && P.boshqaruv; await yoz(`/conversations/${s.id}/reply`, { text: v });
      S.qor[s.id] = ''; if (S.sel === s.id) t.value = ''; s.hol = 'javob'; s.ai = false; s.birinchi ||= new Date();
      if (S.sel === s.id) { chizBosh(); await xabOl(true); if (soragan) organdimi(s, v); }
      xabar(`Javob yuborildi: ${s.ism}`); royxatOl(); P.chaqiruv();
    } catch (x) { xabar('Yuborilmadi. ' + x.message, 'xato'); }
    S.ketyapti = false; if (tug.isConnected) { $('span', tug).textContent = 'Yuborish'; tug.disabled = false; chizYoz(); if (S.sel === s.id && innerWidth > 880) t.focus(); }
  }

  /* AI bilmagan savolga operator javob yozsa, server uni oʻzi bazaga fakt qilib qoʻshadi (auto_learn_fact_from_reply).
     Oʻrgangan boʻlsa koʻrsatamiz: bitta mijozga aytilgan gap hammaga ketmasin. Oʻrganmagan boʻlsa (javob qisqa), qoʻlda saqlash taklif qilinadi. */
  async function organdimi(s, v) {
    let b; try { b = await bazaOl(s.akk, true); } catch { return; } const o = XAB[XAB.length - 1]; if (S.sel !== s.id || o?.sender_type !== 'operator' || o.text !== v) return;
    const f = [...b.fakt].reverse().find(x => x.answer === v); S.organdi = f?.id || null; S.saqla = o.id; chizXab(null, true); tezkor();
  }

  /* ---------- oʻng ustun: muddat, savolning yoʻli, mijoz ---------- */
  function sla(s) {
    if (!kutyapti(s) || s.birinchi || !P.sla) return '';
    const c = 2 * Math.PI * 28, m = daq(s.boshi), q = Math.max(0, P.sla * 60 - m * 60), f = q / (P.sla * 60);
    return `<div class="sla" style="--s:${q ? f < .4 ? 'var(--zafar)' : 'var(--asos)' : 'var(--marjon)'}"><svg viewBox="0 0 66 66" aria-hidden="true"><circle cx="33" cy="33" r="28"/><circle cx="33" cy="33" r="28" stroke-dasharray="${c}" stroke-dashoffset="${q ? c * (1 - f) : 0}"/></svg><div><b>${q ? `${Math.floor(q / 60)}:${String(Math.floor(q % 60)).padStart(2, '0')}` : qancha(Math.max(1, m - P.sla)) + ' oshdi'}</b><span>${q ? 'javob berishga qoldi' : `${P.sla} daqiqalik muddat oʻtgan`}</span></div></div>`;
  }
  function yoli(s) {
    const ai = XAB.find(x => x.operator_name === AI_NOMI), op = [...XAB].reverse().find(x => x.sender_type === 'operator' && x.operator_name !== AI_NOMI), qa = d => d ? oldin(d) : '';
    const r = [`<li>${ik(KANAL[s.kan]?.[0] || 'dm')}Savol keldi<span>${h(kanalN(s))}, ${qa(s.boshi)}</span></li>`];
    if (ai) r.push(`<li class="j">${ik('tek')}AI javob yozdi<span>${qa(vaqt(ai.sent_at))}</span></li>`);
    if (s.ai) r.push(`<li class="b">${ik('bell')}AI operatorni chaqirdi<span>Ishonchli javob topmagan yoki mijoz qoʻngʻiroq soʻragan</span></li>`);
    if (op) r.push(`<li class="j">${ik('tek')}Operator javob berdi<span>${h(op.operator_name === P.ism ? 'Siz' : op.operator_name || 'Operator')}, ${qa(vaqt(op.sent_at))}</span></li>`);
    if (kutyapti(s) && !s.ai) r.push(`<li class="b">${ik('soat')}Javob kutmoqda<span>${s.ox ? qa(s.ox) + ' yozgan' : ''}</span></li>`.replace('hozir yozgan', 'hozir yozdi'));
    if (s.hol === 'yopiq') r.push(`<li>${ik('tek')}Suhbat yopilgan<span>${h([s.yopgan, qa(s.yopilgan)].filter(Boolean).join(', '))}</span></li>`);
    return r.join('');
  }
  function chizMaz() {
    const s = topS(S.sel), el = $('.maz', ish()); if (!s || !el) return;
    const html = `${sla(s)}<section><h3>Savol yoʻli</h3><ul class="yol">${yoli(s)}</ul></section><section><h3>Mijoz</h3><dl>${s.login ? `<div><dt>Instagram</dt><dd>@${h(s.login)}</dd></div>` : ''}<div><dt>Kanal</dt><dd>${h(kanalN(s))}</dd></div><div><dt>Akkaunt</dt><dd>${h(s.akkN || '–')}</dd></div><div><dt>Xabarlar</dt><dd>${XAB.length ? XAB.length + ' ta' : '–'}</dd></div><div><dt>Boshlangan</dt><dd>${sana(s.boshi)}</dd></div></dl></section>`;
    if (el.eski !== html) el.innerHTML = el.eski = html;
  }
  /* har soniyada: muddat halqasi, har 20 soniyada: "5 daq" yozuvlari */
  function soniya() {
    const s = topS(S.sel), q = $('.sla', ish()); if (q && s) { const t = document.createElement('div'); t.innerHTML = sla(s); const y = t.firstChild; if (!y) chizMaz(); else { q.style.cssText = y.style.cssText; $('b', q).textContent = $('b', y).textContent; $('span', q).textContent = $('span', y).textContent; $$('circle', q)[1].setAttribute('stroke-dashoffset', $$('circle', y)[1].getAttribute('stroke-dashoffset')); } }
    if (Math.floor(Date.now() / 1000) % 20 === 0) { chizRo(); $$('time[data-v]', ish()).forEach(t => { if (t.dataset.v) t.textContent = oldin(new Date(+t.dataset.v)); }); chizYoz(); }
  }

  async function ochSuh(id) {
    S.sel = id; S.saqla = S.organdi = null; matnX = null; XAB = []; eslat('inbox_active', id ? String(id) : '');
    $$('.sh', ish()).forEach(x => +x.dataset.id === id ? x.setAttribute('aria-current', 'true') : x.removeAttribute('aria-current'));
    chizSuh(); if (!id) return; const el = $('.xab', ish()); if (el) el.innerHTML = YUKL;
    try { await xabOl(true); tezkor(); } catch (x) { if (S.sel === id && $('.xab', ish())) $('.xab', ish()).innerHTML = xatoJoy(x); }
  }
  async function shikoyatlar() {                                                   // shikoyat belgisi faqat rahbarga: server shunday ruxsat bergan
    if (!P.rahbar) return; const l = await oqi('/stats/complaints' + (P.akk ? `?account=${P.akk}` : '')); SHIK = new Map(l.map(x => [x.conversation_id, x.category || 'bor'])); chizBosh();
  }
  /* Statistikadan "/?view=overdue" yoki "/?conv=123" bilan kelinadi */
  async function manzildan() {
    const u = new URLSearchParams(location.search), v = u.get('view'), c = +u.get('conv'); if (location.search) history.replaceState(null, '', '/');
    if (v) { S.kpi = KPI[v] ? v : ''; S.f = v === 'closed' ? 'closed' : v === 'all' ? '' : S.f; S.kan = S.post = S.q = ''; S.n = QADAM; }
    return c || 0;
  }

  return {
    async och() {
      const wanted = await manzildan();
      ish().innerHTML = `<div class="inbox"><section class="ro" aria-label="Suhbatlar"><div class="tep"><div class="tep-b"><h1>Inbox</h1><p></p>${P.rahbar ? `<button class="dum sinx" type="button" data-a="sinx" aria-label="Tarixni sinxronlash" title="Tarixni sinxronlash">${ik('sinx')}</button>` : ''}</div><label class="qid">${ik('qidir')}<input class="mat" id="ibx-q" type="search" placeholder="Ism yoki oxirgi xabar" aria-label="Suhbatlarni qidirish" value="${h(S.q)}"></label>
        <div class="tab" role="group" aria-label="Holat">${FILTR.map(([k, n]) => `<button type="button" data-a="filtr" data-f="${k}">${n}</button>`).join('')}</div>
        <div class="kanal" role="group" aria-label="Kanal">${Object.entries(KANAL).map(([k, [i, n]]) => `<button type="button" data-a="kanal" data-kan="${k}">${ik(i)}${n}</button>`).join('')}</div><div class="postlar" role="group" aria-label="Postlar" hidden></div><div class="kpi-f" hidden><span></span><button type="button" data-a="kpi-yoq">Filtrni olib tashlash</button></div></div><div class="ruy"></div></section><section class="suh" aria-label="Suhbat"></section></div>`;
      $('.ruy', ish()).addEventListener('scroll', e => { const r = e.target; if (r.scrollHeight - r.scrollTop - r.clientHeight < 900 && S.n < S.jami) { S.n += QADAM; chizRo(); } }, { passive: true });
      chizRo(); if (SUH.length) chizSuh();
      try { await Promise.all([P.tayyor, royxatOl()]); if (akkR !== P.akk) await royxatOl(); if (wanted && !topS(wanted) && P.akk) { P.akkTanla(''); await royxatOl(); } }
      catch (x) { if (P.kor === 'inbox') $('.ruy', ish()).innerHTML = xatoJoy(x); return; }
      if (P.kor !== 'inbox') return;
      if (wanted && topS(wanted)) S.sel = wanted; else if (!topS(S.sel)) S.sel = null;
      if (!S.sel && innerWidth > 880) S.sel = birinchi();
      chizRo(); if (wanted && S.sel === wanted) $('.inbox', ish()).classList.add('ochiq'); ochSuh(S.sel); shikoyatlar().catch(() => { });
      toxtat.forEach(f => f()); const t = setInterval(soniya, 1000);
      toxtat = [() => clearInterval(t), takror(royxatOl, 4000), takror(() => xabOl(false), 3000), takror(shikoyatlar, 60000)];
    },
    yana() { if (S.kpi) { S.kpi = ''; chizRo(); } },                                // menyudan qayta bosilsa, statistika filtri olib tashlanadi
    yop() { toxtat.forEach(f => f()); toxtat = []; clearTimeout(kechik); },
    async akkaunt() { matnR = null; SUH = []; S.post = ''; S.n = QADAM; QATOR.clear(); chizRo(); await royxatOl(); if (!topS(S.sel)) S.sel = innerWidth > 880 ? birinchi() : null; chizRo(); ochSuh(S.sel); shikoyatlar().catch(() => { }); },
    amal: {
      tanla(b) { ochSuh(+b.dataset.id); $('.inbox', ish()).classList.add('ochiq'); },
      orqaga() { $('.inbox', ish()).classList.remove('ochiq'); },
      filtr(b) { S.f = b.dataset.f; S.kpi = ''; S.n = QADAM; eslat('inbox_filter', S.f); $('.ruy', ish()).scrollTop = 0; chizRo(); },
      kanal(b) { S.kan = S.kan === b.dataset.kan ? '' : b.dataset.kan; S.post = ''; S.n = QADAM; eslat('inbox_chan', S.kan); $('.ruy', ish()).scrollTop = 0; chizRo(); },
      post(b) { S.post = S.post === b.dataset.p ? '' : b.dataset.p; S.n = QADAM; chizRo(); },
      'kpi-yoq'() { S.kpi = ''; chizRo(); },
      async qoy(b) { const f = (await bazaOl(topS(S.sel).akk)).fakt.find(x => x.id === +b.dataset.id), t = $('#javob-m', ish()); t.value = (t.value.trim() ? t.value.trim() + ' ' : '') + f.answer; S.qor[S.sel] = t.value; t.focus(); },
      async yop(b) { const s = topS(S.sel); b.disabled = true; try { await yoz(`/conversations/${s.id}/close`); s.hol = 'yopiq'; s.ai = false; s.yopgan = P.ism; s.yopilgan = new Date(); chizBosh(); chizMaz(); chizYoz(); xabar('Suhbat yopildi'); royxatOl(); P.chaqiruv(); } catch (x) { b.disabled = false; xabar('Yopilmadi. ' + x.message, 'xato'); } },
      saqla() {
        const s = topS(S.sel), i = XAB.findIndex(x => x.id === S.saqla), m = [...XAB.slice(0, i)].reverse().find(x => x.sender_type === 'customer');
        forma('fakt', { label: (m?.text || '').slice(0, 70), answer: XAB[i].text }, { akk: s.akk, sarl: 'Bilim bazasiga saqlash', keyin() { S.saqla = null; chizXab(null, false); tezkor(); } });
      },
      async organdi() { const s = topS(S.sel), f = (await bazaOl(s.akk)).fakt.find(x => x.id === S.organdi); if (f) forma('fakt', f, { akk: s.akk, sarl: 'AI shuni oʻrgandi' }); },
      async organmasin(b) { const s = topS(S.sel); b.disabled = true; try { await yoz(`/settings/kb-facts/${S.organdi}/delete`); await bazaOl(s.akk, true); S.saqla = S.organdi = null; chizXab(null, false); tezkor(); xabar('AI bu javobni ishlatmaydi', 'x'); } catch (x) { b.disabled = false; xabar('Bajarilmadi. ' + x.message, 'xato'); } },
      /* Instagram'dagi eski izoh va xabarlarni qayta yuklaydi. Bitta akkaunt uchun ishlaydi. */
      sinx(b) {
        const ishla = async akk => { b.disabled = true; xabar('Sinxronlanmoqda, biroz vaqt oladi', 'x'); try { const r = await yoz('/sync' + (akk ? `?account=${akk}` : '')); xabar(`Yuklandi: ${r.imported_comments} ta izoh, ${r.imported_dms} ta Direct xabari`); matnR === null || await royxatOl(); } catch (x) { xabar(x.message, 'xato'); } b.disabled = false; };
        if (P.akk || P.AKK.length < 2) return ishla(P.akk);
        oyna(`<h2>Qaysi akkaunt sinxronlansin?</h2><div class="tanlov">${P.AKK.map(a => `<button class="tug sokin" type="button" data-id="${a.id}">${h(a.label)}</button>`).join('')}</div>`).querySelector('.tanlov').onclick = e => { const t = e.target.closest('[data-id]'); if (t) { $('#oyna').close(); ishla(t.dataset.id); } };
      },
      qayta() { P.qayta(); }
    },
    kirit(t) { if (t.id === 'ibx-q') { S.q = t.value; S.n = QADAM; chizRo(); } else if (t.id === 'javob-m') S.qor[S.sel] = t.value; },
    tugma(e) { if (e.target.id === 'javob-m' && e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); yubor(); } },
    yubor(f) { if (f.id === 'yoz') yubor(); }
  };
}
