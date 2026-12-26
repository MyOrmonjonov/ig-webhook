/* Lidlar: mijoz suhbat ichida telefon raqamini qoldirgan holatlar.
   Operator qoʻngʻiroq qiladi, izoh yozadi va holatini belgilaydi; rahbar esa
   har lidni qaysi operator olganini va nima deb yozganini koʻradi.
   Boʻlim qoidasi panel.js dagidek: och() ochadi, amal{} tugmalar, yubor() forma. */
import { $, h, ik, nrm, oqi, yoz, xabar, oldin, vaqt, sana, YUKL, xatoJoy } from './umumiy.js';

const HOLAT = { yangi: 'Yangi', boglandi: 'Bogʻlanildi', yozildi: 'Qabulga kelmoqchi', rad: 'Rad etdi' };
const TEG = { yangi: 'z', boglandi: '', yozildi: 'f', rad: 'm' };
const QADAM = [['boglandi', 'Bogʻlandim'], ['yozildi', 'Qabulga kelmoqchi'], ['rad', 'Rad etdi']];
/* Sana suzgichi: [kalit, nomi, necha kun] — 0 = cheklovsiz */
const MUDDAT = [['', 'Hammasi', 0], ['kun', 'Bugun', 1], ['hafta', '7 kun', 7], ['oy', '30 kun', 30]];

export function lidlar(P) {
  const S = { hammasi: false, och: null, muddat: '', qidir: '' };
  let L = null;
  const akk = () => +P.bitta();

  async function ol() {
    const a = akk(); if (!a) { L = []; return; }
    const l = await oqi(`/settings/leads?account=${a}&include_closed=${S.hammasi ? 1 : 0}`);
    if (a === akk()) L = l;                               // akkaunt almashgan boʻlsa, eskisining javobi tashlanadi
  }
  const saqla = (id, d) => yoz('/settings/leads/update', { id, ...d });

  /* Sana boʻyicha suzgich — lid KELGAN kuni boʻyicha */
  function suzilgan() {
    const kun = MUDDAT.find(m => m[0] === S.muddat)?.[2] || 0;
    const chegara = kun ? Date.now() - kun * 864e5 : 0;
    // Qidiruv: ism, username, izoh — nrm() orqali (kirill/lotin farqi yoʻqoladi,
    // "Хулькар" deb yozilgan ismni "xulkar" deb ham topadi); telefon esa faqat
    // raqamlar boʻyicha ("90 635" ham, "906359030" ham topsin).
    const q = nrm(S.qidir), raqam = S.qidir.replace(/\D/g, '');
    return (L || []).filter(d => {
      if (chegara) { const v = vaqt(d.created_at); if (!v || v.getTime() < chegara) return false; }
      if (!q && !raqam) return true;
      if (raqam && (d.phone || '').replace(/\D/g, '').includes(raqam)) return true;
      return !!q && nrm(`${d.name} ${d.username} ${d.note} ${d.operator_name}`).includes(q);
    });
  }

  /* Tahrirlash formasi — karta ichida ham, jadval qatori ostida ham shu ishlatiladi */
  const forma = d => `<form data-lid="${d.id}">
      <div><label class="nm" for="lid-n">Ism-familiya</label><input class="mat" id="lid-n" name="name" value="${h(d.name)}" placeholder="Boʻsh boʻlsa, qoʻngʻiroqda soʻrab toʻldiring"></div>
      <div><label class="nm" for="lid-i">Izoh — nima boʻldi (qabulga kelmoqchimi, koʻtarmadimi)</label><textarea class="mat" id="lid-i" name="note" rows="3" placeholder="Masalan: qoʻngʻiroq qilindi, 28-dekabrga kardiologga keladi">${h(d.note)}</textarea></div>
      <div class="tugs"><button class="tug kob">Saqlash</button>${QADAM.filter(([k]) => k !== d.status).map(([k, n]) => `<button class="tug sokin" type="button" data-a="lid-hol" data-id="${d.id}" data-h="${k}">${n}</button>`).join('')}</div>
    </form>`;

  function karta(d) {
    const och = S.och === d.id, tel = h(d.phone || '');
    return `<article class="lid">
      <div class="lid-bosh"><span class="teg ${TEG[d.status] || ''}">${HOLAT[d.status] || h(d.status)}</span><h3>${h(d.name || 'Ism koʻrsatilmagan')}</h3>
        <span class="lid-amal"><a class="tug sokin" href="/?conv=${d.conversation_id}">${ik('inbox')}Suhbat</a>
        <button class="tug ${och ? 'sokin' : 'kob'}" type="button" data-a="lid-och" data-id="${d.id}" aria-expanded="${och}">${och ? 'Yigʻish' : (d.note ? 'Izohni tahrirlash' : 'Izoh yozish')}</button></span></div>
      <p class="lid-meta">${tel ? `<a href="tel:${tel}">${tel}</a>` : 'Raqam yoʻq'}${d.username ? `<span>@${h(d.username)}</span>` : ''}<span>${h(d.channel || 'dm')}</span><span>${sana(vaqt(d.created_at))}</span></p>
      ${d.note && !och ? `<p class="lid-izoh">${h(d.note)}</p>` : ''}
      ${d.operator_name ? `<p class="lid-kim">Oxirgi marta: <b>${h(d.operator_name)}</b>${d.updated_at ? ` — ${oldin(vaqt(d.updated_at))}` : ''}</p>` : ''}
      ${och ? forma(d) : ''}</article>`;
  }

  /* Rahbar koʻrinishi: ustunli jadval — bir ekranda hammasini solishtirish uchun */
  function jadval(l) {
    return `<table class="stack" style="margin-top:10px"><thead><tr><th>Ism-familiya</th><th>Telefon</th><th>Holat</th><th>Kim oldi</th><th>Suhbatga javob bergan</th><th>Kelgan</th><th>Izoh</th><th></th></tr></thead><tbody>${l.map(d => {
      const och = S.och === d.id;
      return `<tr><td data-l="Ism-familiya"><a href="/?conv=${d.conversation_id}"><b>${h(d.name || '—')}</b></a>${d.username ? ` <span class="kichik">@${h(d.username)}</span>` : ''}</td>
        <td data-l="Telefon">${d.phone ? `<a href="tel:${h(d.phone)}">${h(d.phone)}</a>` : '—'}</td>
        <td data-l="Holat"><span class="teg ${TEG[d.status] || ''}">${HOLAT[d.status] || h(d.status)}</span></td>
        <td data-l="Kim oldi">${d.operator_name ? h(d.operator_name) : '<span class="teg z">hali hech kim</span>'}</td>
        <td data-l="Suhbatga javob bergan">${d.javob_bergan ? h(d.javob_bergan) : '—'}</td>
        <td data-l="Kelgan">${sana(vaqt(d.created_at))}</td>
        <td data-l="Izoh"><div class="sozi" title="${h(d.note)}">${h(d.note) || '—'}</div></td>
        <td><button class="tug sokin" type="button" data-a="lid-och" data-id="${d.id}" aria-expanded="${och}">${och ? 'Yigʻish' : 'Ochish'}</button></td></tr>
        ${och ? `<tr><td colspan="8">${forma(d)}</td></tr>` : ''}`;
    }).join('')}</tbody></table>`;
  }

  /* Guruhlar ARALASHMAYDI: bogʻlanilmagan / bogʻlanilgan / yopilgan alohida */
  const guruh = (nom, l) => !l.length ? '' : `<section class="may"><h2>${nom} (${l.length})</h2>${P.admin ? jadval(l) : l.map(karta).join('')}</section>`;

  /* Faqat roʻyxat qismi — qidiruvda butun sahifa qayta chizilmaydi, aks holda
     har harfda qidiruv maydoni fokusni yoʻqotardi. */
  function natija() {
    const l = suzilgan();
    const yangi = l.filter(d => d.status === 'yangi'), ishda = l.filter(d => d.status === 'boglandi'), yopiq = l.filter(d => d.status === 'yozildi' || d.status === 'rad');
    const bosh = L && L.length ? 'Shu shart boʻyicha lid topilmadi.' : 'Hozircha lid yoʻq. Mijoz telefon raqamini yozishi bilan shu yerda paydo boʻladi.';
    if (!L) return YUKL;
    if (!l.length) return `<p class="bosh-joy">${bosh}</p>`;
    return guruh('Hali bogʻlanilmagan', yangi) + guruh('Bogʻlanilgan', ishda) + guruh('Yopilganlar', yopiq);
  }

  function chiz() {
    const tan = (a, k, n, joriy) => `<button type="button" data-a="${a}" data-k="${k}" aria-pressed="${joriy}">${n}</button>`;
    const bosh = L && L.length ? 'Shu shart boʻyicha lid topilmadi.' : 'Hozircha lid yoʻq. Mijoz telefon raqamini yozishi bilan shu yerda paydo boʻladi.';
    P.ish.innerHTML = `<div class="sahifa"><header><div><h1>Lidlar</h1><p>Mijoz telefon raqamini qoldirgan suhbatlar. Qoʻngʻiroq qiling va natijani izohga yozing — izoh saqlanganda lid oʻzi Bogʻlanildi guruhiga oʻtadi.</p></div>
      <div class="tab" role="group" aria-label="Koʻrsatish">${[['', 'Ochiq'], ['1', 'Hammasi']].map(([k, n]) => tan('lid-ham', k, n, !!k === S.hammasi)).join('')}</div></header>
      <div class="lid-qator"><div class="tab lid-suzgi" role="group" aria-label="Sana boʻyicha">${MUDDAT.map(([k, n]) => tan('lid-mud', k, n, S.muddat === k)).join('')}</div>
        <input class="mat lid-qidir" id="lid-q" type="search" value="${h(S.qidir)}" placeholder="Qidirish: ism, telefon, izoh yoki operator" aria-label="Lidlar ichidan qidirish"></div>
      <div id="lid-r">${natija()}</div></div>`;
    if (S.och) $('#lid-i', P.ish)?.focus();
    else if (S.qidir) { const q = $('#lid-q', P.ish); if (q) { q.focus(); q.setSelectionRange(q.value.length, q.value.length); } }
  }

  async function yangila() { await ol(); if (P.kor === 'lidlar') chiz(); }
  const xatoli = ish => async b => { b.disabled = true; try { await ish(b); } catch (x) { b.disabled = false; xabar('Bajarilmadi. ' + x.message, 'xato'); } };

  return {
    async och() { L = null; S.och = null; chiz(); try { await P.tayyor; await yangila(); } catch (x) { if (P.kor === 'lidlar') $('#lid-r', P.ish).innerHTML = xatoJoy(x); } },
    akkaunt() { return this.och(); },
    kirit(el) {
      if (el.id !== 'lid-q') return;
      S.qidir = el.value;
      const r = $('#lid-r', P.ish); if (r) r.innerHTML = natija();   // faqat roʻyxat — fokus saqlanadi
    },
    amal: {
      'lid-och'(b) { const id = +b.dataset.id; S.och = S.och === id ? null : id; chiz(); },
      'lid-ham'(b) { S.hammasi = !!b.dataset.k; yangila().catch(x => xabar(x.message, 'xato')); },
      'lid-mud'(b) { S.muddat = b.dataset.k; chiz(); },
      'lid-hol': xatoli(async b => {
        const id = +b.dataset.id, f = $(`form[data-lid="${id}"]`, P.ish);
        await saqla(id, f ? { status: b.dataset.h, note: $('#lid-i', f).value.trim(), name: $('#lid-n', f).value.trim() } : { status: b.dataset.h });
        S.och = null; await yangila(); xabar('Holat saqlandi');
      }),
      qayta() { P.qayta(); }
    },
    async yubor(f) {
      const id = +f.dataset.lid; if (!id) return;
      const d = (L || []).find(x => x.id === id), izoh = $('#lid-i', f).value.trim(), t = $('.tug.kob', f);
      t.disabled = true;
      try {
        // Izoh yozilgan boʻlsa lid "yangi" boʻlib turavermaydi: operator u bilan
        // ishlagan, demak oʻzi Bogʻlanildi guruhiga oʻtadi va bogʻlanilmaganlar
        // bilan bir joyda aralashib turmaydi.
        const yangiHolat = (izoh && d && d.status === 'yangi') ? { status: 'boglandi' } : {};
        await saqla(id, { note: izoh, name: $('#lid-n', f).value.trim(), ...yangiHolat });
        S.och = null; await yangila();
        xabar(yangiHolat.status ? 'Saqlandi, lid Bogʻlanildi guruhiga oʻtdi' : 'Saqlandi');
      } catch (x) { t.disabled = false; xabar('Saqlanmadi. ' + x.message, 'xato'); }
    }
  };
}
