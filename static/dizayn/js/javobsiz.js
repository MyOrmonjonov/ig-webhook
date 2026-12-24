/* Javobsiz savollar: AI bazadan topolmagan savollar. Javob yozilsa, bazaga fakt boʻlib tushadi va savol yopiladi. */
import { $, h, ik, tok, nrm, vaqt, oldin, oqi, yoz, xabar, YUKL, xatoJoy } from './umumiy.js';
import { bazaOl } from './bilim.js';

/* Faqat maqtov yoki emojidan iborat xabar savol emas. Roʻyxat ataylab tor: bitta notanish soʻz boʻlsa ham savollar orasida qoladi.
   YON soʻzlar maqtov ichida uchrasa xalaqit bermaydi, lekin oʻzi yolgʻiz kelsa maqtov sanalmaydi ("klinika" savol boʻlishi mumkin). */
const MAQTOV = new Set('rahmat raxmat rahmad raxmad zor zur super omad omadlar barakalla ajoyib ajoip molodes malades molodsi klass klas krasivo spasibo otlichno bravo mashaalloh mashaallah mashallah moshaolloh alhamdulillah omin rozi salomat davom wow'.split(' '));
const YON = new Set('katta kotta kattakon sizga sizlarga hammaga eng juda yaxshi yahshi xorosho bolshoe balshoy ogromnoe doim shunday eting etinglar gap yoq olloh alloh bosin bolsin sog boling bolinglar klinika shifoxona shifokor shifokorlar doktor doktorlar video post ish ishlar'.split(' '));
function savolEmas(t) {
  if (t.includes('?')) return false;
  const soz = nrm(t).split(' ').filter(Boolean), bormi = (r, w) => [w, w.replace(/(.)\1{2,}/g, '$1'), w.replace(/(.)\1/g, '$1')].some(x => r.has(x));   // "zoooʻr" ham "zoʻr"
  return !soz.length || (soz.some(w => bormi(MAQTOV, w)) && soz.every(w => bormi(MAQTOV, w) || bormi(YON, w)));
}

export function javobsiz(P) {
  const S = { och: null, hammasi: false }; let L = null;
  const akk = () => +P.bitta();
  async function ol() { const a = akk(); if (!a) { L = []; return; } const l = await oqi(`/settings/unanswered?account=${a}&include_resolved=${S.hammasi ? 1 : 0}`); if (a === akk()) L = l; }
  const hal = (n, v = true) => yoz('/settings/unanswered/resolve', { account: akk(), norm_text: n, resolved: v });

  function karta(s) {
    const och = S.och === s.norm_text, id = h(s.norm_text);
    return `<article class="jsz"><div class="qat">${tok(s.resolved ? 'yopiq' : 'yangi')}<h3>${h(s.sample_text)}</h3><p>${s.occurrences} marta soʻralgan, oxirgisi ${oldin(vaqt(s.last_seen))}</p>${s.resolved ? `<button class="tug sokin" type="button" data-a="jz-qayt" data-id="${id}">Qayta ochish</button>` : `<button class="tug ${och ? 'sokin' : 'kob'}" type="button" data-a="jz-och" data-id="${id}" aria-expanded="${och}">${och ? 'Yigʻish' : 'Javob yozish'}</button>`}</div>${och && !s.resolved ? `<form data-jz="${id}"><div><label class="nm" for="jz-j">AI beradigan javob</label><textarea class="mat" id="jz-j" name="answer" rows="3" required></textarea></div><div><label class="nm" for="jz-k">Kalit soʻzlar, vergul bilan</label><textarea class="mat" id="jz-k" name="keywords" rows="3" placeholder="Shu soʻzlar uchrasa, AI yuqoridagi javobni beradi" required></textarea></div><div class="tugs"><button class="tug kob">Bazaga qoʻshish va yopish</button><button class="tug sokin" type="button" data-a="jz-yoq" data-id="${id}">Javob kerak emas</button></div></form>` : ''}</article>`;
  }
  function chiz() {
    const ochiq = (L || []).filter(s => !s.resolved), savol = ochiq.filter(s => !savolEmas(s.sample_text)), emas = ochiq.filter(s => savolEmas(s.sample_text)), hal = (L || []).filter(s => s.resolved);
    P.ish.innerHTML = `<div class="sahifa"><header><div><h1>Javobsiz savollar</h1><p>AI bazadan javob topolmagan savollar. Bir marta javob yozsangiz, keyingi safar AI oʻzi javob beradi.</p></div><div class="tab" role="group" aria-label="Koʻrsatish">${[['', 'Ochiq'], ['1', 'Yopilganlari bilan']].map(([k, n]) => `<button type="button" data-a="jz-ham" data-k="${k}" aria-pressed="${!!k === S.hammasi}">${n}</button>`).join('')}</div></header>
      <div id="jz-r">${!L ? YUKL : savol.map(karta).join('') || '<p class="bosh-joy">Javobsiz savol qolmadi.</p>'}</div>
      ${emas.length ? `<section class="may" style="border:0"><h2>Savol emas</h2><p>Maqtov va emojilar alohida turadi, haqiqiy savollarni toʻsmaydi.</p><div class="maqt">${emas.map(s => `<span class="teg">${h(s.sample_text)}${s.occurrences > 1 ? ` ×${s.occurrences}` : ''}</span>`).join('')}</div><button class="tug sokin" type="button" data-a="maqt">Hammasini yopish</button></section>` : ''}
      ${hal.length ? `<section class="may"><h2>Yopilganlar</h2>${hal.map(karta).join('')}</section>` : ''}</div>`;
    if (S.och) $('#jz-j', P.ish)?.focus();
  }
  const top = id => L.find(s => s.norm_text === id);
  async function yangila() { await ol(); if (P.kor === 'javobsiz') chiz(); }
  const xatoli = ish => async b => { b.disabled = true; try { await ish(b); } catch (x) { b.disabled = false; xabar('Bajarilmadi. ' + x.message, 'xato'); } };

  return {
    async och() { L = null; S.och = null; chiz(); try { await P.tayyor; await yangila(); } catch (x) { if (P.kor === 'javobsiz') $('#jz-r', P.ish).innerHTML = xatoJoy(x); } },
    akkaunt() { return this.och(); },
    amal: {
      'jz-och'(b) { S.och = S.och === b.dataset.id ? null : b.dataset.id; chiz(); },
      'jz-ham'(b) { S.hammasi = !!b.dataset.k; yangila().catch(x => xabar(x.message, 'xato')); },
      'jz-yoq': xatoli(async b => { await hal(b.dataset.id); S.och = null; await yangila(); xabar('Savol yopildi', 'x'); }),
      'jz-qayt': xatoli(async b => { await hal(b.dataset.id, false); await yangila(); xabar('Savol qayta ochildi', 'x'); }),
      maqt: xatoli(async () => { for (const s of L.filter(s => !s.resolved && savolEmas(s.sample_text))) await hal(s.norm_text); await yangila(); xabar('Maqtovlar yopildi'); }),
      qayta() { P.qayta(); }
    },
    async yubor(f) {
      const id = f.dataset.jz; if (!id) return; const s = top(id), a = akk(), d = Object.fromEntries(new FormData(f)), t = $('.tug.kob', f); t.disabled = true;
      try {
        await yoz('/settings/kb-facts', { label: s.sample_text.slice(0, 80), keywords: d.keywords.trim(), answer: d.answer.trim(), account: a }); await hal(id); bazaOl(a, true).catch(() => { });
        $('.tok', f.parentNode).dataset.h = 'javob'; S.och = null; xabar('Bazaga qoʻshildi, endi AI oʻzi javob beradi'); setTimeout(() => yangila().catch(() => { }), 720);
      } catch (x) { t.disabled = false; xabar('Saqlanmadi. ' + x.message, 'xato'); }
    }
  };
}
