/* Kirish sahifasi, 3D sahnani joylash va sahifalar orasida yurish */
import { $, $$, kam } from './umumiy.js';

const tan = document.body, sayt = $('#sayt'), osmon = $('#osmon'), parda = $('#parda'), pEl = $('#panel'), yuk = $('#yuk');
const canvas = $('#sahna') || Object.assign(document.createElement('canvas'), { id: 'sahna' }); canvas.setAttribute('aria-hidden', 'true');
const tor = matchMedia('(max-width:980px)'), barmoq = matchMedia('(pointer:coarse)');
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), ss = (a, b, x) => { x = clamp((x - a) / (b - a)); return x * x * (3 - 2 * x); };

/* ---------- 3D sahna: bitta canvas, kerakli joyga koʻchiriladi. Panelda faqat AI va Statistika ochilganda yuklanadi ---------- */
let yuklanish;
const yuklash = () => yuklanish ||= (async () => {
  const { minora } = await import('./minora.js');
  const m = await minora({ canvas, base: new URL('../assets/', import.meta.url).href, sifat: barmoq.matches || innerWidth < 700 ? 'yengil' : 'yuqori', onProgress: x => { if (yuk) { yuk.style.setProperty('--y', x); yuk.firstChild.textContent = `3D sahna yuklanmoqda, ${Math.round(x * 100)}%`; } } });
  canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); m.stop(); tan.classList.remove('tayyor'); }); canvas.addEventListener('webglcontextrestored', () => { tan.classList.add('tayyor'); if (sahna.el) m.start(); });
  sahna.m = window.minora = m; return m;
})();
const sahna = {
  m: null, el: null, tur: 'sahna',
  /* `sozla(m)` sahna tayyor boʻlganda chaqiriladi: soat ustunlari, AI yoqilgani shu yerda beriladi */
  async joy(el, tur, sozla) {
    this.el = el; this.tur = tur; if (!el) return; if (canvas.parentNode !== el) el.prepend(canvas); oqish.observe(el);
    let m = this.m; if (!m) { try { m = await yuklash(); } catch (e) { console.warn('3D sahna ochilmadi:', e); return; } } if (this.el !== el) return;
    m.st.set = tur; m.st.dive = 0; m.st.mxT = m.st.myT = 0; if (tur !== 'sahna') m.st.p = m.st.pT = 0; sozla?.(m);
    olcha(); kam.matches ? m.draw(41, true) : m.start(); tan.classList.add('tayyor');
  },
  qayt() { this.el = null; this.m?.stop(); }
};
const olcha = () => { const m = sahna.m; if (m && canvas.clientWidth) { m.resize(canvas.clientWidth, canvas.clientHeight); if (kam.matches || !m.running) m.draw(m.clock, true); } };
const oqish = new ResizeObserver(() => { olcha(); tartib(); });

/* ---------- aylantirish -> kamera ---------- */
const bolim = $$('.q'); let tep = [];
function tartib() { if (!sayt || sayt.hidden) return; bolim.forEach(q => q.style.setProperty('--b', ($('.matn', q)?.offsetHeight || 260) + 'px')); tep = bolim.map(q => q.offsetTop); yur(); }
function yur() {
  const y = scrollY; let i = 0; while (i < tep.length - 2 && y >= tep[i + 1]) i++; const f = clamp((y - tep[i]) / (tep[i + 1] - tep[i] || 1)), q = i + f, m = sahna.m; if (!m || sahna.tur !== 'sahna') return;
  if (kam.matches) { const r = Math.round(q); if (m.st.pT !== r) { m.st.pT = r; m.draw(41, true); } } else m.st.pT = q;
}
addEventListener('pointermove', e => { const m = sahna.m; if (!m || e.pointerType === 'touch' || kam.matches) return; m.st.mxT = (e.clientX / innerWidth - .5) * 2; m.st.myT = (e.clientY / innerHeight - .5) * 2; }, { passive: true });

/* ---------- 3D nuqtalarga bogʻlangan yozuvlar ---------- */
const belgilar = $('#belgilar'), KN = [['izoh', 'Izohlar'], ['dm', 'Direct'], ['hikoya', 'Hikoyalar'], ['wa', 'WhatsApp']], SO = [0, 12, 18];
let bk = [], bs = [];
function yozuvlar(m) {
  const yangi = (c, h) => { const d = document.createElement('div'); d.className = c; d.innerHTML = h; belgilar.append(d); return d; };
  bk = KN.map(([i, n]) => yangi('belgi', `<svg class="ik"><use href="#i-${i}"/></svg>${n}`)); bs = SO.map(s => yangi('belgi son', String(s).padStart(2, '0') + ':00')); bs.push(yangi('belgi son eng', '21:00, eng band'));
  const qoy = (d, x, y, o) => { if (o < .01) { if (d.o !== 0) { d.style.opacity = 0; d.o = 0; } return; } const w = d.w ||= d.offsetWidth, W = innerWidth; d.style.transform = `translate3d(${clamp(x - w / 2, 10, W - w - 10).toFixed(1)}px,${(y - 18).toFixed(1)}px,0)`; d.style.opacity = o.toFixed(2); d.o = o; };
  m.onFrame = () => {
    if (sahna.tur !== 'sahna') return; const a = m.st.dive ? 0 : 1 - ss(.26, .46, Math.abs(m.st.p - 1)), b = m.st.dive ? 0 : 1 - ss(.24, .42, Math.abs(m.st.p - 4));
    bk.forEach((d, i) => { const [x, y, z] = m.karnay(i), [dx, dy] = [[0, -1.55], [.1, 1.3], [-1.75, .25], [-.2, 1.35]][i], [X, Y] = a > .01 ? m.project(x + dx, y + dy, z) : [0, 0]; qoy(d, X, Y, a); });
    bs.forEach((d, i) => { const s = SO[i] ?? m.soat.peak, [X, Y] = b > .01 ? m.project(...m.soatJoy(s, i < SO.length ? .42 : .7)) : [0, 0]; qoy(d, X, Y, i === 0 && innerWidth < 700 ? 0 : b); });
  };
}

/* ---------- kirish sahifasi: avval matn va rasm, keyin sahna ---------- */
const NAMUNA_SOAT = [22, 12, 7, 5, 6, 14, 31, 58, 84, 102, 110, 98, 86, 92, 101, 97, 94, 99, 112, 128, 146, 158, 121, 77];   // sahifaning oʻzida "sonlar namuna" deb yozilgan
if (sayt) {
  oqish.observe(osmon); addEventListener('scroll', yur, { passive: true }); addEventListener('load', tartib); document.fonts?.ready.then(tartib); tartib();
  yuklash().then(m => {
    m.soat.v = NAMUNA_SOAT.map(x => x / 158); m.soat.peak = 21; yozuvlar(m); if (sayt.hidden) return;
    sahna.joy(osmon, 'sahna'); tartib(); m.st.p = m.st.pT; m.draw(m.clock, true);
  }).catch(e => console.warn('3D sahna ochilmadi, rasm qoladi:', e)).finally(() => yuk?.remove());
}

/* ---------- kirish ---------- */
const forma = $('#kir'), kirXato = $('#kir-xato');
const kirOyna = v => { tan.classList.toggle('kir-ochiq', v); if (v && !barmoq.matches) setTimeout(() => $('#login').focus({ preventScroll: true }), 60); };
let otmoqda = false;
/* Kamera minora ichiga kiradi, oq parda yopiladi, ortidan panel ochiladi */
function ichkariga() {
  if (otmoqda) return; otmoqda = true; kirOyna(false); document.activeElement?.blur(); sayt.classList.add('sho'); const m = sahna.m, t0 = performance.now(), uz = m && !kam.matches ? 1550 : 260;
  const qad = t => { const u = clamp((t - t0) / uz); if (m && !kam.matches) m.st.dive = u; parda.style.opacity = uz > 300 ? ss(.7, .98, u) : u; if (u < 1) return requestAnimationFrame(qad); history.replaceState(null, '', '/'); yol(); };
  requestAnimationFrame(qad);
}
if (sayt) {
  $$('[data-kir],[data-och]').forEach(b => b.addEventListener('click', () => tor.matches ? kirOyna(true) : (scrollTo({ top: 0, behavior: kam.matches ? 'auto' : 'smooth' }), $('#login').focus({ preventScroll: true }))));
  $('[data-yop]').addEventListener('click', () => kirOyna(false)); osmon.addEventListener('click', () => kirOyna(false));
  addEventListener('keydown', e => { if (e.key === 'Escape') kirOyna(false); });
  /* Parolni server tekshiradi. Toʻgʻri boʻlsa u "/" ga oʻtkazadi, notoʻgʻri boʻlsa shu sahifani xato matni bilan qaytaradi. */
  forma.addEventListener('submit', async e => {
    e.preventDefault(); const t = $('.tug', forma); if (t.disabled) return; const nom = t.textContent; t.disabled = true; t.textContent = 'Tekshirilmoqda'; kirXato.hidden = true;
    try {
      let r; try { r = await fetch('/login', { method: 'POST', body: new URLSearchParams(new FormData(forma)) }); } catch { throw new Error('Server bilan aloqa yoʻq. Internetni tekshirib, qayta urinib koʻring.'); }
      const d = new DOMParser().parseFromString(await r.text(), 'text/html'), b = d.body.dataset;
      if (!b.bolim) throw new Error($('#kir-xato', d)?.textContent.trim() || `Kirib boʻlmadi (${r.status}). Qayta urinib koʻring.`);
      Object.assign(tan.dataset, { bolim: b.bolim, rol: b.rol, ism: b.ism, bor: b.bor, huquq: b.huquq }); forma.reset(); import('./panel.js'); ichkariga();
    } catch (x) { kirXato.textContent = x.message; kirXato.hidden = false; $('#belgi').select(); }
    t.disabled = false; t.textContent = nom;
  });
}

/* ---------- sahifalar orasida yurish: /, /kb, /ai, /stats … manzillar eskisidek, sahifa qayta yuklanmaydi ---------- */
let p, birinchi = !!sayt;
async function yol() {
  if (!tan.dataset.rol) return;                                                     // hali kirmagan
  const { panel, YOLLAR } = await import('./panel.js'), k = YOLLAR[location.pathname];
  if (!k || !tan.dataset.bor.split(' ').includes(k)) return location.replace('/');
  p ||= panel({ root: pEl, sahna, ism: tan.dataset.ism, bor: tan.dataset.bor.split(' '), huquq: tan.dataset.huquq.split(' '), ot });
  if (birinchi) { birinchi = false; sayt.hidden = true; pEl.hidden = false; scrollTo(0, 0); pEl.classList.add('kirdi'); setTimeout(() => pEl.classList.remove('kirdi'), 900); parda.style.transition = 'opacity .5s'; requestAnimationFrame(() => { parda.style.opacity = 0; }); setTimeout(() => { parda.style.transition = ''; }, 600); }
  p.och(k, !!location.search);
}
function ot(manzil) { history.pushState(null, '', manzil); yol(); }
addEventListener('popstate', yol);
document.addEventListener('click', e => {
  const a = e.target.closest('a[href]'); if (!a || !tan.dataset.rol || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || a.target) return;
  const u = new URL(a.href); if (u.origin !== location.origin || u.hash || u.pathname === '/logout') return; e.preventDefault(); ot(u.pathname + u.search);
});
addEventListener('pageshow', e => { if (e.persisted) location.reload(); });         // chiqib ketgandan keyin "orqaga" bosilsa, suhbatlar koʻrinib qolmasin
yol();
/* AI yoki Statistika ochilganda sahna kuttirmasin: shu boʻlimlari bor odamda boʻsh vaqtda fayllari keshga olinadi */
if (!sayt && / (ai|statistika)\b/.test(tan.dataset.bor || '') && !navigator.connection?.saveData) setTimeout(() => (window.requestIdleCallback || setTimeout)(() => ['../vendor/three.min.js', '../assets/minora.png', './minora.js'].forEach(f => fetch(new URL(f, import.meta.url), { priority: 'low' }).catch(() => { }))), 4000);
