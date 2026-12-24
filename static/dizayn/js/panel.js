/* Operator paneli qobigʻi: menyu, akkaunt tanlash, boʻlimlarni ochish va umumiy hodisalar.
   Har bir boʻlim oʻz faylida: och() ochadi, yop() toʻxtatadi, amal{} tugmalar, yubor() formalar. */
import { $, $$, h, ik, oqi, takror, eslab, eslat, xabar, oyna } from './umumiy.js';
import { inbox } from './inbox.js';
import { bilim } from './bilim.js';
import { ai } from './ai.js';
import { javobsiz } from './javobsiz.js';
import { sharhlar } from './sharhlar.js';
import { operatorlar } from './operatorlar.js';
import { statistika } from './statistika.js';

const BOLIM = { inbox, bilim, ai, javobsiz, sharhlar, operatorlar, statistika };
/* [boʻlim, manzil, nomi, belgisi, telefonda "Yana" ichidami] */
const NAV = [['inbox', '/', 'Inbox', 'inbox'], ['bilim', '/kb', 'Bilim bazasi', 'baza'], ['ai', '/ai', 'AI sozlamalari', 'ai'], ['javobsiz', '/unanswered', 'Javobsiz savollar', 'savol', 1], ['sharhlar', '/reviews', 'Google sharhlar', 'sharh', 1], ['operatorlar', '/users', 'Operatorlar', 'oper', 1], ['statistika', '/stats', 'Statistika', 'stat']];
export const YOLLAR = Object.fromEntries(NAV.map(n => [n[1], n[0]]));
const BITTA = ['bilim', 'ai', 'javobsiz', 'sharhlar'];                              // bularda "barcha akkauntlar" boʻlmaydi: har akkauntniki alohida

export function panel({ root, sahna, ism, rol, bor, ot }) {
  const nav = NAV.filter(n => bor.includes(n[0])), ochilgan = {}; let joriy = null;
  const P = {
    ish: null, kor: '', sahna, ism, admin: rol === 'admin', akk: eslab('inbox_account'), AKK: [], sla: 0, tayyor: null,
    bitta: () => P.akk || String(P.AKK[0]?.id || ''), akkTanla, chaqiruv, aloqa,
    qayta() { boshla(); const k = P.kor; P.kor = ''; api.och(k); }
  };
  function boshla() {
    P.tayyor = Promise.all([oqi('/accounts'), oqi('/settings/sla')]).then(([a, s]) => { P.AKK = a; P.sla = s.sla_minutes; if (P.akk && !a.some(x => String(x.id) === P.akk)) P.akk = ''; chizAkk(); });
    P.tayyor.catch(() => { });                                                      // xatoni ochiq boʻlim oʻzi koʻrsatadi
  }

  /* ---------- qobiq ---------- */
  const tamga = '<svg class="tamga" viewBox="0 0 24 21" aria-hidden="true"><use href="#puf"/><text x="12" y="12.6">IJ</text></svg>';
  function qobiq() {
    const tan = id => `<span class="tan" hidden><select id="${id}" data-akk aria-label="Akkaunt"></select>${ik('past')}</span>`;
    root.innerHTML = `<div class="tuy">${tamga}${tan('akk-t')}<b class="tuy-n">Ijtimoiy Javob Markazi</b></div>
    <aside class="yon"><a class="nom" href="/">${tamga}<span>Ijtimoiy Javob Markazi</span></a>${tan('akk-y')}
      <nav aria-label="Boʻlimlar"${nav.length < 2 ? ' class="oz"' : ''}>${nav.map(([id, y, n, i, kop]) => `<a href="${y}" data-b="${id}"${kop ? ' class="kop"' : ''} title="${n}">${ik(i)}<span>${n}</span>${id === 'inbox' ? '<b class="son-b" hidden></b>' : ''}</a>`).join('')}<button class="faqat-tor" type="button" data-a="yana">${ik('yana')}<span>Yana</span></button></nav>
      <div class="men"><p class="kichik" id="aloqa">Ulanmoqda</p><div class="qat"><span class="kim"><span class="av">${h(ism.slice(0, 2).toUpperCase())}</span><b>${h(ism)}</b></span><button class="dum" type="button" data-a="mavzu" aria-label="Mavzuni almashtirish">${ik('oy')}</button><button class="dum" type="button" data-a="chiq" aria-label="Chiqish">${ik('chiq')}</button></div></div></aside>
    <main class="ish" id="ish"></main>`;
    P.ish = $('#ish', root); chizAkk();
  }
  function chizAkk() {
    const bitta = BITTA.includes(P.kor), v = bitta ? P.bitta() : P.akk, kop = P.AKK.length > 1;
    $$('[data-akk]', root).forEach(s => { s.innerHTML = (bitta ? '' : '<option value="">Barcha akkauntlar</option>') + P.AKK.map(a => `<option value="${a.id}">${h(a.label)}</option>`).join(''); s.value = v; s.parentNode.hidden = !kop; });
    const n = $('.tuy-n', root); if (n) n.hidden = kop;
  }
  function akkTanla(v) { P.akk = String(v || ''); eslat('inbox_account', P.akk); oldingi = null; chizAkk(); joriy?.akkaunt?.(); chaqiruv(); }
  function aloqa(bor) { const a = $('#aloqa', root); if (!a) return; a.dataset.h = bor ? 'bor' : 'yoq'; const t = bor ? 'Ulandi' : 'Server javob bermayapti'; if (a.textContent !== t) a.textContent = t; }

  /* ---------- AI operatorni chaqirganda: nishon, qoʻngʻiroq ovozi, brauzer bildirishnomasi ---------- */
  let oldingi = null, ovozT;
  addEventListener('pointerdown', () => { try { ovozT ||= new AudioContext(); } catch { /* ovoz boʻlmaydi */ } }, { once: true });   // brauzer ovozga birinchi bosishdan keyin ruxsat beradi
  function qongiroq() {
    if (!ovozT) return; ovozT.resume?.(); const t = ovozT.currentTime + .02;
    for (const [f, k, s] of [[987.8, .22, 1.5], [1975.5, .09, .9], [2963, .05, .5]]) { const o = ovozT.createOscillator(), g = ovozT.createGain(); o.frequency.value = f; g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(k, t + .006); g.gain.exponentialRampToValueAtTime(.0008, t + s); o.connect(g).connect(ovozT.destination); o.start(t); o.stop(t + s); }
  }
  async function chaqiruv() {
    let n; try { n = (await oqi('/conversations/escalated-count' + (P.akk ? `?account=${P.akk}` : ''))).count || 0; aloqa(true); } catch { return aloqa(false); }
    const b = $('.son-b', root); if (b) { b.textContent = n > 99 ? '99+' : n; b.hidden = !n; b.title = `${n} ta suhbatda AI yordam soʻramoqda`; }
    soni = n; sarlavha();
    if (oldingi !== null && n > oldingi) { qongiroq(); if ('Notification' in window && Notification.permission === 'granted') try { new Notification('AI yordam soʻramoqda', { body: `${n} ta suhbatga AI ishonchli javob topolmadi, operator koʻrishi kerak.`, tag: 'ai-escalated' }); } catch { /* telefon brauzeri */ } }
    oldingi = n;
  }
  let soni = 0; const sarlavha = () => { document.title = `${soni ? `(${soni}) ` : ''}${NAV.find(n => n[0] === P.kor)?.[2] || 'Panel'} — Ijtimoiy Javob Markazi`; };

  /* ---------- hodisalar ---------- */
  const UMUMIY = {
    chiq() { location.href = '/logout'; },
    mavzu() { const r = document.documentElement, qora = r.dataset.theme ? r.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme:dark)').matches; r.dataset.theme = qora ? 'light' : 'dark'; eslat('theme', r.dataset.theme); },
    yana() { oyna(`<h2>${nav.some(n => n[4]) ? 'Boshqa boʻlimlar' : h(ism)}</h2><div class="tanlov">${nav.filter(n => n[4]).map(([, y, n, i]) => `<a class="tug sokin" href="${y}" data-bekor>${ik(i)}${n}</a>`).join('')}<button class="tug sokin" type="button" data-a="mavzu">${ik('oy')}Mavzuni almashtirish</button><button class="tug sokin" type="button" data-a="chiq">${ik('chiq')}Chiqish</button></div>`); }
  };
  document.addEventListener('click', e => {
    if (e.target.closest('.son-b') && root.contains(e.target)) { e.preventDefault(); e.stopPropagation(); if ('Notification' in window && Notification.permission === 'default') Notification.requestPermission(); return ot('/?view=escalated'); }
    const b = e.target.closest('[data-a]'); if (b && !b.disabled && (root.contains(b) || b.closest('#oyna'))) (joriy?.amal[b.dataset.a] || UMUMIY[b.dataset.a])?.(b, e);
    const m = e.target.closest('[data-m]'); if (m && root.contains(m)) { const r = m.getBoundingClientRect(); kors(m, r.x + r.width / 2, r.y + Math.min(r.height * .3, 20)); } else ml.style.opacity = 0;   // telefonda bosib koʻriladi
  }, true);
  root.addEventListener('input', e => joriy?.kirit?.(e.target));
  root.addEventListener('change', e => { if (e.target.matches('[data-akk]')) akkTanla(e.target.value); else joriy?.ozgar?.(e.target); });
  root.addEventListener('keydown', e => joriy?.tugma?.(e));
  root.addEventListener('submit', e => { e.preventDefault(); joriy?.yubor?.(e.target); });
  root.addEventListener('error', e => { if (e.target.tagName === 'IMG') e.target.remove(); }, true);   // Instagram rasm havolasi eskirsa, oʻrnida ismning bosh harflari qoladi

  /* ---------- grafik maslahatlari ---------- */
  const ml = Object.assign(document.createElement('div'), { id: 'maslah' }); document.body.append(ml);
  function kors(el, x, y) {
    const i = el.dataset.m.indexOf('|'); ml.replaceChildren(Object.assign(document.createElement('b'), { textContent: el.dataset.m.slice(0, i) }), el.dataset.m.slice(i + 1));
    const r = ml.getBoundingClientRect(), t = y - r.height - 14; ml.style.transform = `translate(${Math.max(8, Math.min(innerWidth - r.width - 8, x - r.width / 2))}px,${t < 8 ? y + 30 : t}px)`; ml.style.opacity = 1; if (sahna.m) sahna.m.soat.hover = el.dataset.s ? +el.dataset.s : -1;
  }
  const yashir = () => { ml.style.opacity = 0; if (sahna.m) sahna.m.soat.hover = -1; };
  root.addEventListener('pointermove', e => { if (e.pointerType === 'touch') return; const m = e.target.closest('[data-m]'); m ? kors(m, e.clientX, e.clientY) : yashir(); });
  root.addEventListener('focusin', e => { const m = e.target.closest('[data-m]'); if (m && m.matches(':focus-visible')) { const r = m.getBoundingClientRect(); kors(m, r.x + r.width / 2, r.y + r.height * .3); } else yashir(); });
  root.addEventListener('pointerleave', yashir); root.addEventListener('scroll', yashir, { capture: true, passive: true });

  /* Yon-tomonga suriladigan qatorlar (kanal tugmalari, post kartochkalari).
     Ikki narsa: sichqoncha gʻildiragi ularni suradi (aks holda gʻildirak
     butun roʻyxatni suradi, qator esa joyida qoladi) va oxiriga yetganda
     oʻng chetdagi soʻnish olib tashlanadi. Hodisa hujjat darajasida
     ushlanadi, shuning uchun qator qayta chizilganda qayta ulash shart emas. */
  function surish() {
    const qator = e => e.target.closest?.('.kanal, .postlar');
    document.addEventListener('wheel', e => {
      const q = qator(e);
      if (!q || e.deltaX || !e.deltaY) return;
      if (q.scrollWidth <= q.clientWidth) return;
      q.scrollLeft += e.deltaY;
      e.preventDefault();
    }, { passive: false });
    const belgi = q => {
      const oxiri = q.scrollLeft + q.clientWidth >= q.scrollWidth - 2;
      oxiri ? q.setAttribute('data-oxiri', '') : q.removeAttribute('data-oxiri');
    };
    document.addEventListener('scroll', e => { const q = qator(e); if (q) belgi(q); }, true);
    new MutationObserver(() => $$('.kanal, .postlar', root).forEach(belgi))
      .observe(root, { childList: true, subtree: true });
  }

  const api = {
    och(k, yangi) {
      if (!P.ish) { qobiq(); surish(); boshla(); chaqiruv(); takror(chaqiruv, 8000, true); }
      if (P.kor === k && !yangi) return joriy.yana?.();
      joriy?.yop?.(); P.kor = k; if ($('#oyna').open) $('#oyna').close(); yashir(); sahna.qayt(); P.ish.scrollTop = 0; chizAkk(); sarlavha();
      $$('.yon nav a', root).forEach(a => a.dataset.b === k ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
      joriy = ochilgan[k] ||= BOLIM[k](P); joriy.och();
    }
  };
  return api;
}
