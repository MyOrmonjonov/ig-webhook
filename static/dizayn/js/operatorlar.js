/* Operatorlar: hisob ochish, oʻchirish, kim qancha javob bergani */
import { $, h, ik, vaqt, kunOy, davom, son, nrm, oqi, yoz, xabar, oyna, tasdiq, YUKL, xatoJoy } from './umumiy.js';

/* Oson adashtiriladigan harflarsiz (l, I, O, 0, 1) tasodifiy parol */
const HARF = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789';
const parol = () => [...crypto.getRandomValues(new Uint32Array(14))].map((x, i) => i % 5 === 4 ? '-' : HARF[x % HARF.length]).join('');

/* owner: klinika egasi, faqat oʻz akkauntini koʻradi va operator ocha oladi */
const ROL = { admin: 'Admin', owner: 'Klinika egasi', operator: 'Operator' };

export function operatorlar(P) {
  let L = null, q = '';
  async function ol() { const [u, s] = await Promise.all([oqi('/users/data'), oqi('/stats/data')]), ish = Object.fromEntries((s.operators || []).map(o => [o.operator_name, o])); L = u.map(x => ({ ...x, ish: ish[x.username] })); }
  function chiz() {
    P.ish.innerHTML = `<div class="sahifa"><header><div><h1>Operatorlar</h1><p>Kim tizimga kira oladi va kim qancha javob bergan.</p></div></header>
      <form class="qosh${P.platforma ? '' : ' rolsiz'}" id="op-f"><div><label class="nm" for="op-n">Foydalanuvchi nomi</label><input class="mat" id="op-n" name="username" required autocomplete="off" autocapitalize="none" spellcheck="false"></div><div><label class="nm" for="op-p">Boshlangʻich parol, oʻzgartirsangiz ham boʻladi</label><input class="mat" id="op-p" name="password" required minlength="6" autocomplete="off" autocapitalize="none" spellcheck="false" value="${parol()}"></div>${P.platforma ? '<div><label class="nm" for="op-r">Rol</label><select class="mat" id="op-r" name="role"><option value="operator">Operator</option><option value="admin">Admin</option></select></div>' : ''}<button class="tug kob">${ik('plus')}Hisob ochish</button></form>
      <div class="may" style="border:0;margin-top:20px">${L && L.length > 7 ? `<label class="qid op-q">${ik('qidir')}<input class="mat" id="op-q" type="search" placeholder="Hisobni qidirish" aria-label="Hisobni qidirish" value="${h(q)}"></label>` : ''}<div id="op-r-j">${YUKL}</div></div></div>`;
    if (L) jadval();
  }
  function jadval() {
    const l = L.filter(o => !q || nrm(o.username).includes(nrm(q)));
    $('#op-r-j', P.ish).innerHTML = !l.length ? '<p class="bosh-joy">Bunday hisob topilmadi.</p>' : `<table class="stack"><thead><tr><th>Hisob</th><th>Rol</th><th class="r">Suhbatlar</th><th class="r">Javoblar</th><th class="r">Oʻrtacha birinchi javob</th><th class="r">Ochilgan</th><th></th></tr></thead><tbody>${l.map(o => `<tr><td data-l="Hisob"><span class="kim"><span class="av">${h(o.username.slice(0, 2).toUpperCase())}</span>${h(o.username)}</span></td><td data-l="Rol"><span class="teg ${o.role === 'operator' ? '' : 'z'}">${ROL[o.role] || h(o.role)}</span></td><td class="r" data-l="Suhbatlar">${o.ish?.conversations_replied ? son(o.ish.conversations_replied) : '–'}</td><td class="r" data-l="Javoblar">${o.ish?.total_replies ? son(o.ish.total_replies) : '–'}</td><td class="r" data-l="Oʻrtacha birinchi javob">${davom(o.ish?.avg_frt_minutes)}</td><td class="r" data-l="Ochilgan">${o.created_at ? kunOy(vaqt(o.created_at)) : '–'}</td><td data-l="">${o.username === P.ism ? '<div class="ama"><span class="teg">Siz</span></div>' : `<div class="ama"><button class="dum" type="button" data-a="op-ochir" data-id="${o.id}" aria-label="${h(o.username)} hisobini oʻchirish">${ik('ochir')}</button></div>`}</td></tr>`).join('')}</tbody></table>`;
  }
  return {
    async och() { L = null; q = ''; chiz(); try { await ol(); if (P.kor === 'operatorlar') chiz(); } catch (x) { if (P.kor === 'operatorlar') $('#op-r-j', P.ish).innerHTML = xatoJoy(x); } },
    amal: {
      'op-ochir'(b) { const o = L.find(x => x.id === +b.dataset.id); tasdiq(`${o.username} hisobi oʻchirilsinmi?`, 'U tizimga kira olmaydi. Bergan javoblari saqlanib qoladi.', 'Hisobni oʻchirish', async () => { await yoz(`/users/${o.id}/delete`); await ol(); chiz(); xabar('Hisob oʻchirildi', 'x'); }); },
      async nusxa(b) { try { await navigator.clipboard.writeText(b.dataset.t); $('span', b).textContent = 'Nusxalandi'; } catch { getSelection().selectAllChildren($('#op-malumot')); } },
      qayta() { P.qayta(); }
    },
    kirit(t) { if (t.id === 'op-q') { q = t.value; jadval(); } },
    async yubor(f) {
      if (f.id !== 'op-f') return; const t = $('.tug', f), d = Object.fromEntries(new FormData(f)); d.username = d.username.trim(); t.disabled = true;
      try {
        await yoz('/users/data', d); await ol(); if (P.kor === 'operatorlar') chiz();
        /* parol bazada shifrlanadi, keyin koʻrib boʻlmaydi: shuning uchun shu yerda bir marta koʻrsatiladi */
        oyna(`<h2>Hisob ochildi</h2><p>Operatorga shu ikkitasini bering. Oyna yopilgach, parolni qayta koʻrib boʻlmaydi.</p><dl class="malumot" id="op-malumot"><div><dt>Nomi</dt><dd>${h(d.username)}</dd></div><div><dt>Parol</dt><dd>${h(d.password)}</dd></div></dl><div class="tugs"><button class="tug sokin" type="button" data-a="nusxa" data-t="${h(`${location.origin}\nNomi: ${d.username}\nParol: ${d.password}`)}">${ik('nusxa')}<span>Nusxa olish</span></button><button class="tug kob" type="button" data-bekor>Tayyor</button></div>`);
      } catch (x) { t.disabled = false; xabar(x.message, 'xato'); }
    }
  };
}
