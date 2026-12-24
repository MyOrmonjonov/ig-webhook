/* Hamma boʻlim ishlatadigan yordamchilar: matn, vaqt, server bilan aloqa, oyna va bildirish */

export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const kam = matchMedia('(prefers-reduced-motion:reduce)');

/* app.py dagi AI_BOT_NAME bilan bir xil boʻlishi shart: AI javobi operatornikidan shunga qarab ajraladi */
export const AI_NOMI = 'AI yordamchisi';

/* ---------- matn ---------- */
const BELGI = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const h = s => String(s ?? '').replace(/[&<>"']/g, c => BELGI[c]);
export const ik = n => `<svg class="ik" aria-hidden="true"><use href="#i-${n}"/></svg>`;
export const veb = u => /^https?:\/\//i.test(u || '') ? h(u) : '';               // faqat oddiy veb havola
export const son = n => String(n ?? 0).replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0');
export const foiz = (a, b) => b ? Math.round(a / b * 100) : 0;
export const narx = t => h(t).replace(/(\d) (?=\d{3}(?!\d))/g, '$1\u00a0');       // 300 000 qatorda boʻlinmasin
export const kalitlar = s => String(s || '').split(/[,;\n]/).map(x => x.trim()).filter(Boolean);

/* Xabar belgisi: 3D sahnadagi token bilan bir xil. data-h oʻzgarsa, savol aylanib javobga aylanadi */
export const tok = hol => `<span class="tok" data-h="${hol}"><i><svg viewBox="0 0 24 21"><use href="#puf"/><circle cx="7.3" cy="9.7" r="1.7"/><circle cx="12" cy="9.7" r="1.7"/><circle cx="16.7" cy="9.7" r="1.7"/></svg></i><i><svg viewBox="0 0 24 21"><use href="#puf"/><path class="ch" d="m7.8 9.9 3.1 3.2 5.6-6.2"/></svg></i></span>`;
export function aylantir(t, hol) {
  t.getBoundingClientRect();                                                       // avvalgi holat chizilib olsin
  requestAnimationFrame(() => { t.dataset.h = hol; });
}

/* Qidiruv uchun: apostrof va kirill-lotin farqi hisobga olinmaydi */
const KL = { а: 'a', б: 'b', в: 'v', г: 'g', д: 'd', е: 'e', ё: 'yo', ж: 'j', з: 'z', и: 'i', й: 'y', к: 'k', л: 'l', м: 'm', н: 'n', о: 'o', п: 'p', р: 'r', с: 's', т: 't', у: 'u', ф: 'f', х: 'x', ц: 's', ч: 'ch', ш: 'sh', щ: 'sh', ъ: '', ы: 'i', ь: '', э: 'e', ю: 'yu', я: 'ya', ў: 'o', қ: 'q', ғ: 'g', ҳ: 'h' };
export const nrm = s => String(s ?? '').toLowerCase().replace(/[ʻʼ'`‘’]/g, '').replace(/[а-яёўқғҳ]/g, c => KL[c] ?? c).replace(/[^a-z0-9 ]+/g, ' ').replace(/\s+/g, ' ').trim();

/* ---------- vaqt ---------- */
export const OY = ['yanvar', 'fevral', 'mart', 'aprel', 'may', 'iyun', 'iyul', 'avgust', 'sentabr', 'oktabr', 'noyabr', 'dekabr'];
export const HAFTA = ['Yak', 'Du', 'Se', 'Cho', 'Pa', 'Ju', 'Sha'];
const ikki = n => String(n).padStart(2, '0');

/* Baza: "2026-12-24 10:30:00" (UTC). Instagram: "2026-12-24T10:30:00+0000" */
export function vaqt(s) {
  if (!s) return null;
  const zona = /T.*([zZ]|[+-]\d{2}:?\d{2})$/.test(s);
  const d = new Date(zona ? s.replace(/([+-]\d{2})(\d{2})$/, '$1:$2') : s.replace(' ', 'T') + 'Z');
  return isNaN(d) ? null : d;
}
export const daq = d => d ? Math.max(0, (Date.now() - d) / 60000) : 0;             // necha daqiqa oʻtgan
export const qancha = m => m < 1 ? 'hozir' : m < 60 ? Math.floor(m) + ' daq' : m < 1440 ? Math.floor(m / 60) + ' soat' : Math.floor(m / 1440) + ' kun';
export const kunOy = d => `${d.getFullYear() === new Date().getFullYear() ? '' : d.getFullYear() + '-yil '}${d.getDate()}-${OY[d.getMonth()]}`;
export const sana = d => d ? `${kunOy(d)}, ${ikki(d.getHours())}:${ikki(d.getMinutes())}` : '';
export const oldin = d => { const m = daq(d); return !d ? '' : m < 1 ? 'hozir' : m < 1440 ? qancha(m) + ' oldin' : sana(d); };
/* Davomiylik, daqiqada: "4 daq 10 son", "3 soat 20 daq", "2 kun 4 soat" */
export function davom(m) {
  if (m === null || m === undefined || isNaN(m)) return '–';
  const s = Math.max(0, Math.round(m * 60)), bir = (a, b, x, y) => `${a} ${x}${b ? ` ${b} ${y}` : ''}`;
  if (s < 60) return s + ' son';
  if (s < 600) return bir(Math.floor(s / 60), s % 60, 'daq', 'son');
  const d = Math.round(s / 60); if (d < 60) return d + ' daq';
  if (d < 1440) return bir(Math.floor(d / 60), d % 60, 'soat', 'daq');
  const so = Math.round(d / 60); return bir(Math.floor(so / 24), so % 24, 'kun', 'soat');
}

/* ---------- server ---------- */
async function sorov(yol, sozlama = {}) {
  let r;
  try { r = await fetch(yol, sozlama); } catch { throw new Error('Server bilan aloqa yoʻq. Internetni tekshiring.'); }
  if (r.status === 401 || (r.redirected && new URL(r.url).pathname === '/login')) { location.href = '/login'; throw new Error('Qaytadan kirish kerak.'); }
  const matn = await r.text();
  if (r.ok) return matn;
  let x; try { x = JSON.parse(matn).error; } catch { /* javob JSON emas */ }
  throw new Error(x || `Server xatosi (${r.status})`);
}
export const oqiMatn = yol => sorov(yol);
export const oqi = async yol => JSON.parse(await sorov(yol));
export const yoz = async (yol, tana = {}) => JSON.parse(await sorov(yol, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(tana) }));

/* Bir ishni har `ms` da takrorlaydi. Oldingisi tugamaguncha yangisi boshlanmaydi, sahifa koʻrinmay turganda toʻxtaydi. */
export function takror(ish, ms, doim = false) {
  let t, toxta = false, band = false;
  const yur = async () => {
    if (toxta || band) return;
    band = true; clearTimeout(t);
    if (doim || !document.hidden) { try { await ish(); } catch { /* keyingi safar yana urinadi */ } }
    band = false; if (!toxta) t = setTimeout(yur, ms);
  };
  const qaytdi = () => { if (!document.hidden && !doim) yur(); };
  document.addEventListener('visibilitychange', qaytdi); t = setTimeout(yur, ms);
  return () => { toxta = true; clearTimeout(t); document.removeEventListener('visibilitychange', qaytdi); };
}

/* ---------- brauzer xotirasi ---------- */
export const eslab = k => { try { return localStorage.getItem(k) || ''; } catch { return ''; } };
export const eslat = (k, v) => { try { v ? localStorage.setItem(k, v) : localStorage.removeItem(k); } catch { /* yopiq rejim */ } };

/* ---------- pastdagi bildirish: tek = bajarildi, x = oddiy, xato = bajarilmadi ---------- */
let xt;
export function xabar(matn, tur = 'tek') {
  const x = $('#xabar'); x.innerHTML = tok(tur === 'tek' ? 'javob' : tur === 'xato' ? 'kech' : 'yangi'); x.append(matn);
  x.classList.add('kor'); clearTimeout(xt); xt = setTimeout(() => x.classList.remove('kor'), tur === 'xato' ? 6500 : 3200);
}

/* ---------- oyna: `yubor` xato bersa, matni oynaning oʻzida chiqadi va oyna yopilmaydi ---------- */
export function oyna(html, yubor) {
  const d = $('#oyna'); d.innerHTML = html; if (!d.open) d.showModal();
  d.onclick = e => { if (e.target === d || e.target.closest('[data-bekor]')) d.close(); };
  const f = $('form', d);
  if (f) f.onsubmit = async e => {
    e.preventDefault(); const t = $('.tugs .tug:last-child', f); if (t.disabled) return;
    t.disabled = true; $('.xato-q', f)?.remove();
    try { if (await yubor?.(Object.fromEntries(new FormData(f))) !== false) d.close(); }
    catch (x) { $('.tugs', f).insertAdjacentHTML('beforebegin', `<p class="xato-q" role="alert">${h(x.message)}</p>`); }
    t.disabled = false;
  };
  return d;
}
export const tasdiq = (sarl, matn, tug, ish) => oyna(`<form><h2>${h(sarl)}</h2><p>${h(matn)}</p><div class="tugs"><button class="tug sokin" type="button" data-bekor>Bekor qilish</button><button class="tug xavf">${h(tug)}</button></div></form>`, ish);

/* ---------- yuklanish va xato holati ---------- */
export const YUKL = '<p class="bosh-joy yukl">Yuklanmoqda</p>';
export const xatoJoy = x => `<div class="ogoh" role="alert">${ik('bell')}<span>${h(x.message)}</span><button class="tug sokin" type="button" data-a="qayta">Qayta urinish</button></div>`;
