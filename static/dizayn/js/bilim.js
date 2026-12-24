/* Bilim bazasi: faktlar, xizmatlar, shifokorlar. AI shu jadvallardan javob beradi. */
import { $, $$, h, ik, narx, tok, aylantir, nrm, oqi, yoz, kalitlar, xabar, oyna, tasdiq, YUKL, xatoJoy } from './umumiy.js';

/* maydon: [nomi (API dagi), yozuvi, namuna matn, majburiymi, koʻp qatorlimi] */
export const TUR = {
  fakt: { yol: '/settings/kb-facts', nom: 'Faktlar', yangi: 'Yangi fakt', bosh: 'label', maydon: [['label', 'Nomi', 'Masalan: Ish vaqti', 1], ['keywords', 'Kalit soʻzlar, vergul bilan', 'qachon ochiq, soat nechada', 1], ['answer', 'AI beradigan javob', '', 1, 1]] },
  xizmat: { yol: '/settings/kb-services', nom: 'Xizmatlar', yangi: 'Yangi xizmat', bosh: 'name', maydon: [['name', 'Xizmat nomi', 'Masalan: EKG', 1], ['keywords', 'Kalit soʻzlar, vergul bilan', 'ekg, yurak'], ['price', 'Narxi. Boʻsh qolsa, AI narx aytmaydi', '70 000 soʻm'], ['description', 'Izoh, javobga qoʻshiladi', 'Natija 10 daqiqada tayyor boʻladi.', 0, 1]] },
  shifokor: { yol: '/settings/kb-doctors', nom: 'Shifokorlar', yangi: 'Yangi shifokor', bosh: 'full_name', maydon: [['full_name', 'Ism-familiya va yoʻnalishi', 'Masalan: Karimov Dilshod — Kardiolog', 1], ['schedule', 'Qabul vaqti', 'Du–Ju 09:00–14:00', 1], ['keywords', 'Kalit soʻzlar, vergul bilan', 'yurak doktori, kardiolog']] }
};

/* Har bir akkauntning bazasi xotirada turadi, oʻzgarganda qayta olinadi */
const BAZA = new Map();
export function bazaOl(akk, yangidan) {
  if (yangidan || !BAZA.has(akk)) BAZA.set(akk, Promise.all(Object.entries(TUR).map(([t, x]) => oqi(`${x.yol}?account=${akk}`).then(l => [t, l]))).then(Object.fromEntries).catch(x => { BAZA.delete(akk); throw x; }));
  return BAZA.get(akk);
}

/* Qoʻshish va tahrirlash oynasi. Inbox va "Javobsiz savollar" ham shundan foydalanadi. */
export function forma(tur, o, { akk, sarl, keyin } = {}) {
  const T = TUR[tur];
  oyna(`<form><h2>${sarl || (o.id ? 'Tahrirlash' : T.yangi)}</h2>${T.maydon.map(([k, n, p, m, u]) => `<div><label class="nm" for="fm-${k}">${n}</label>${u ? `<textarea class="mat" id="fm-${k}" name="${k}" rows="3" placeholder="${h(p)}"${m ? ' required' : ''}>${h(o[k])}</textarea>` : `<input class="mat" id="fm-${k}" name="${k}" placeholder="${h(p)}" value="${h(o[k])}" autocomplete="off"${m ? ' required' : ''}>`}</div>`).join('')}<div class="tugs"><button class="tug sokin" type="button" data-bekor>Bekor qilish</button><button class="tug kob">Saqlash</button></div></form>`, async d => {
    for (const k in d) d[k] = d[k].trim();
    const r = await yoz(o.id ? `${T.yol}/${o.id}` : T.yol, o.id ? d : { ...d, account: +akk });
    await bazaOl(akk, true); xabar('Bilim bazasiga saqlandi'); await keyin?.(o.id || r.id);
  });
}

export function bilim(P) {
  const S = { tab: 'fakt', q: '', yangi: 0 }; let B = null;
  const akk = () => +P.bitta();
  const royxat = async yangidan => { const a = akk(), b = await bazaOl(a, yangidan); if (a === akk()) B = b; };

  function chiz() {
    P.ish.innerHTML = `<div class="sahifa"><header><div><h1>Bilim bazasi</h1><p>AI faqat shu yerdagi maʼlumot bilan javob beradi. Oʻzgartirsangiz, keyingi javobdan boshlab kuchga kiradi.</p></div><button class="tug kob" type="button" data-a="f-yangi">${ik('plus')}Qoʻshish</button></header>
      <div class="baza"><div><div class="tab" role="group" aria-label="Turi">${Object.entries(TUR).map(([k, x]) => `<button type="button" data-a="btab" data-t="${k}" aria-pressed="${S.tab === k}">${x.nom}${B ? ' ' + B[k].length : ''}</button>`).join('')}</div><label class="qid" style="margin-top:12px">${ik('qidir')}<input class="mat" id="bq" type="search" placeholder="Bazadan qidirish" aria-label="Bazadan qidirish" value="${h(S.q)}"></label><div id="brx">${B ? '' : YUKL}</div></div>
      <form class="sinov" id="sinov"><h2>Savolni sinab koʻring</h2><p>Mijoz shunday yozsa, AI nima deydi? Kirillcha ham boʻlaveradi.</p><input class="mat" id="sin-q" name="q" autocomplete="off" maxlength="1000" placeholder="Masalan: yakshanba ochiqmisiz?" aria-label="Sinov savoli"><button class="tug oq">Sinash</button><div class="tez">${['Манзилингиз қаерда?', 'Ish vaqtingiz qanday?', 'MRT nechi pul?', 'Uyga shifokor chaqirsa boʻladimi?'].map(t => `<button type="button" data-a="sin">${t}</button>`).join('')}</div><div id="sin-n" aria-live="polite"></div></form></div></div>`;
    if (B) chizB();
  }
  function chizB() {
    const q = nrm(S.q), T = TUR[S.tab], l = B[S.tab].filter(o => !q || nrm(T.maydon.map(m => o[m[0]]).join(' ')).includes(q)), el = $('#brx', P.ish);
    const am = id => `<div class="ama"><button class="dum" type="button" data-a="f-tahrir" data-id="${id}" aria-label="Tahrirlash">${ik('tahrir')}</button><button class="dum" type="button" data-a="f-ochir" data-id="${id}" aria-label="Oʻchirish">${ik('ochir')}</button></div>`;
    const kal = s => { const k = kalitlar(s); return k.length ? `<div class="kal">${k.map(x => `<span class="teg">${h(x)}</span>`).join('')}</div>` : ''; };
    const ajr = o => o.id === S.yangi ? 'top' : '';
    if (!l.length) el.innerHTML = `<p class="bosh-joy">${q ? 'Hech narsa topilmadi.' : `Hali hech narsa yoʻq. “Qoʻshish” tugmasi bilan birinchisini kiriting.`}</p>`;
    else if (S.tab === 'fakt') el.innerHTML = l.map(f => `<article class="fakt ${ajr(f)}"><h3>${h(f.label)}</h3><div><p>${narx(f.answer)}</p>${kal(f.keywords)}</div>${am(f.id)}</article>`).join('');
    else if (S.tab === 'xizmat') el.innerHTML = `<table class="stack"><thead><tr><th>Xizmat</th><th class="r">Narxi</th><th></th></tr></thead><tbody>${l.map(x => `<tr class="${ajr(x)}"><td data-l="Xizmat"><div><b>${h(x.name)}</b>${x.description ? `<small>${narx(x.description)}</small>` : ''}${kal(x.keywords)}</div></td><td class="r" data-l="Narxi">${pul(x.price) || '<span class="teg z">Narxi kiritilmagan</span>'}</td><td data-l="">${am(x.id)}</td></tr>`).join('')}</tbody></table>`;
    else el.innerHTML = `<table class="stack"><thead><tr><th>Shifokor</th><th>Qabul vaqti</th><th></th></tr></thead><tbody>${l.map(x => `<tr class="${ajr(x)}"><td data-l="Shifokor"><div><b>${h(x.full_name)}</b>${kal(x.keywords)}</div></td><td data-l="Qabul vaqti">${h(x.schedule)}</td><td data-l="">${am(x.id)}</td></tr>`).join('')}</tbody></table>`;
  }
  /* narx bazada matn: "300 000 soʻm" yoki shunchaki "300000" boʻlishi mumkin */
  const pul = p => { p = (p || '').trim(); return /^\d[\d ]*$/.test(p) ? narx(p.replace(/ /g, '').replace(/\B(?=(\d{3})+$)/g, ' ')) + '\u00a0soʻm' : narx(p); };

  /* Haqiqiy qidiruvning oʻzi: server mijoz xabariga qanday javob tanlasa, shuni qaytaradi */
  let navbat = 0;
  async function sina(q) {
    q = q.trim(); const el = $('#sin-n', P.ish), n = ++navbat, t = $('#sinov .tug', P.ish); if (!q) return el.replaceChildren();
    el.innerHTML = `<div class="nat">${tok('yangi')}<div><p>AI javob izlayapti</p></div></div>`; t.disabled = true;
    try {
      const r = await yoz('/settings/kb-test', { account: akk(), text: q }); if (n !== navbat || !el.isConnected) return;
      const ops = r.to_operator ? `${h(r.source)}. Suhbat operatorga ham oʻtadi.` : r.answer ? `Manba: ${h(r.source)}` : h(r.source);
      $('.nat>div', el).innerHTML = `<p>${r.answer ? narx(r.answer) : 'Javob yuborilmaydi.'}</p><small>${ops}</small>${r.to_operator ? `<small><button class="saq" type="button" data-a="f-yangi" data-q="${h(q)}">Javobini bazaga qoʻshish</button></small>` : ''}`;
      if (r.answer && !r.to_operator) aylantir($('.tok', el), 'javob');
    } catch (x) { if (n === navbat && el.isConnected) $('.nat>div', el).innerHTML = `<p>${h(x.message)}</p>`; }
    t.disabled = false;
  }

  const topB = b => B[S.tab].find(x => x.id === +b.dataset.id);
  const qoshildi = tur => id => { if (P.kor !== 'bilim') return; S.tab = tur; S.q = ''; S.yangi = id; return royxat().then(chiz); };
  return {
    async och() { B = null; chiz(); try { await P.tayyor; await royxat(true); if (P.kor === 'bilim') { $$('.tab [data-t]', P.ish).forEach(b => { b.textContent = `${TUR[b.dataset.t].nom} ${B[b.dataset.t].length}`; }); chizB(); } } catch (x) { if (P.kor === 'bilim') $('#brx', P.ish).innerHTML = xatoJoy(x); } },
    akkaunt() { S.q = ''; S.yangi = 0; return this.och(); },
    amal: {
      btab(b) { S.tab = b.dataset.t; $$('.tab [data-t]', P.ish).forEach(x => x.setAttribute('aria-pressed', x === b)); if (B) chizB(); },
      sin(b) { const i = $('#sin-q', P.ish); i.value = b.textContent; sina(i.value); },
      'f-yangi'(b) { const tur = b.dataset.q ? 'fakt' : S.tab; forma(tur, b.dataset.q ? { label: b.dataset.q.slice(0, 70) } : {}, { akk: akk(), keyin: qoshildi(tur) }); },
      'f-tahrir'(b) { forma(S.tab, topB(b), { akk: akk(), keyin: () => royxat().then(chizB) }); },
      'f-ochir'(b) { const o = topB(b), T = TUR[S.tab]; tasdiq(`“${o[T.bosh]}” oʻchirilsinmi?`, 'AI bu maʼlumot bilan boshqa javob bermaydi.', 'Oʻchirish', async () => { await yoz(`${T.yol}/${o.id}/delete`); await royxat(true); chiz(); xabar('Oʻchirildi', 'x'); }); },
      qayta() { P.qayta(); }
    },
    kirit(t) { if (t.id === 'bq') { S.q = t.value; if (B) chizB(); } },
    yubor(f) { if (f.id === 'sinov') sina($('#sin-q', P.ish).value); }
  };
}
