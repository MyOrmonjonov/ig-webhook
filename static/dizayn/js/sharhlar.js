/* Google sharhlar: oʻqish va javob berish */
import { $, h, ik, vaqt, kunOy, oqi, yoz, xabar, YUKL, xatoJoy } from './umumiy.js';

const yulduz = n => `<span class="yul" role="img" aria-label="${n} yulduz">${'★'.repeat(n)}<i>${'★'.repeat(5 - n)}</i></span>`;
const baho = s => Math.max(0, Math.min(5, Math.round(+s.rating || 0)));

export function sharhlar(P) {
  const S = { f: 'hammasi' }; let L = null, keyingi = null, yoqilgan = true;
  const akk = () => +P.bitta();
  async function ol(davomi) {
    const a = akk(); if (!a) { L = []; return; }
    const r = await oqi(`/settings/google-reviews?account=${a}${davomi ? `&cursor=${encodeURIComponent(keyingi)}` : ''}`); if (a !== akk()) return;
    yoqilgan = r.enabled !== false; L = (davomi ? L : []).concat(r.data || []); keyingi = r.pagination?.next_cursor || null;
  }
  function sharh(s) {
    const n = baho(s), ism = s.author?.name || 'Ismsiz mijoz', d = vaqt(s.created_at);
    return `<article class="sharh"><div class="qat">${yulduz(n)}<b>${h(ism)}</b><time>${d ? kunOy(d) : ''}</time></div>${s.text ? `<blockquote>${h(s.text)}</blockquote>` : '<p style="color:var(--matn3)">Matn yozilmagan</p>'}${s.reply ? `<p class="jav"><b>Javobingiz${s.reply.state === 'PENDING' ? ', Google tekshiryapti' : ''}.</b> ${h(s.reply.text)}</p>` : `<form data-sh="${h(s.id)}"><textarea class="mat" name="j" rows="1" placeholder="${n > 3 ? 'Minnatdorchilik yozing' : 'Vaziyatga izoh bering, yechim taklif qiling'}" aria-label="${h(ism)}: javob" required></textarea><button class="tug kob">Javob berish</button></form>`}</article>`;
  }
  function chiz() {
    const l = L || [], son = [5, 4, 3, 2, 1].map(y => l.filter(s => baho(s) === y).length), jami = son.reduce((a, b) => a + b, 0), ort = jami ? son.reduce((a, n, i) => a + n * (5 - i), 0) / jami : 0;
    const a = l.filter(s => S.f === 'hammasi' || (S.f === 'yoq' ? !s.reply : baho(s) <= 3)), eng = Math.max(1, ...son);
    P.ish.innerHTML = `<div class="sahifa"><header><div><h1>Google sharhlar</h1><p>Google Business Profile’dagi sharhlar. Yozgan javobingiz oʻsha yerda chiqadi.</p></div></header>${!L ? `<div id="sh-r">${YUKL}</div>` : !yoqilgan ? '<p class="bosh-joy">Bu akkauntga Google Business Profile hali ulanmagan.</p>' : !jami ? '<p class="bosh-joy">Hali sharh yoʻq.</p>' : `<div class="shr"><aside class="bah"><div><div class="raqam">${ort.toFixed(1).replace('.', ',')}</div>${yulduz(Math.round(ort))}<p style="margin-top:9px;color:var(--matn2)">${keyingi ? `Oxirgi ${jami} ta sharh boʻyicha` : `${jami} ta sharh`}</p></div><ul>${son.map((n, i) => `<li><span>${5 - i}</span><span class="tasma"><i style="width:${n / eng * 100}%"></i></span><span>${n}</span></li>`).join('')}</ul></aside>
      <div><div class="tab" role="group" aria-label="Saralash">${[['hammasi', 'Hammasi'], ['yoq', 'Javobsiz ' + l.filter(s => !s.reply).length], ['past', '1–3 yulduz']].map(([k, n]) => `<button type="button" data-a="sf" data-k="${k}" aria-pressed="${S.f === k}">${n}</button>`).join('')}</div>
      ${a.map(sharh).join('') || '<p class="bosh-joy">Bu saralashda sharh yoʻq.</p>'}${keyingi ? '<button class="tug sokin" type="button" data-a="sh-yana" style="margin-top:22px">Yana yuklash</button>' : ''}</div></div>`}</div>`;
  }
  return {
    async och() { L = null; keyingi = null; chiz(); try { await P.tayyor; await ol(); if (P.kor === 'sharhlar') chiz(); } catch (x) { if (P.kor === 'sharhlar') $('#sh-r', P.ish).innerHTML = xatoJoy(x); } },
    akkaunt() { return this.och(); },
    amal: {
      sf(b) { S.f = b.dataset.k; chiz(); },
      async 'sh-yana'(b) { b.disabled = true; const j = P.ish.scrollTop; try { await ol(true); chiz(); P.ish.scrollTop = j; } catch (x) { b.disabled = false; xabar(x.message, 'xato'); } },
      qayta() { P.qayta(); }
    },
    async yubor(f) {
      const id = f.dataset.sh; if (!id) return; const t = $('.tug', f), m = $('textarea', f), v = m.value.trim(); if (!v) return m.focus(); t.disabled = m.disabled = true;
      try { await yoz('/settings/google-reviews/reply', { account: akk(), review_id: id, text: v }); const s = L.find(x => String(x.id) === id); s.reply = { text: v, state: 'PENDING' }; const j = P.ish.scrollTop; chiz(); P.ish.scrollTop = j; xabar('Javob Google’ga yuborildi'); }
      catch (x) { t.disabled = m.disabled = false; xabar('Yuborilmadi. ' + x.message, 'xato'); }
    }
  };
}
