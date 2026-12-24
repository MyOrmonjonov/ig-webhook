/* AI sozlamalari: yoqish-oʻchirish, kutish vaqti, doimiy matnlar, WhatsApp */
import { $, h, ik, oqi, yoz, xabar, oyna, YUKL, xatoJoy } from './umumiy.js';

const MATN = [['greeting_reply', 'Salomlashishga javob'], ['fallback_reply', 'Javob topilmaganda'], ['fallback_reply_ru', 'Javob topilmaganda, mijoz ruscha yozsa'], ['price_unknown_reply', 'Xizmat bor, narxi kiritilmagan']];

export function ai(P) {
  let A = null, kech;
  const akk = () => +P.bitta(), saqla = d => yoz('/settings/ai', { account: akk(), ...d });

  function chiz() {
    /* Yangi serverda standart matn alohida (…_placeholder) keladi: uni qiymat qilib yozib qoʻymaymiz, faqat xira koʻrsatamiz */
    const matnlar = MATN.filter(([k]) => A && k in A);
    P.ish.innerHTML = `<div class="sahifa"><header><div><h1>AI sozlamalari</h1><p>${P.AKK.length > 1 ? 'Har bir akkaunt alohida sozlanadi.' : h(P.AKK[0]?.label || '')}</p></div>${P.AKK.length > 1 ? `<div class="tab" role="group" aria-label="Akkaunt">${P.AKK.map(k => `<button type="button" data-a="ai-akk" data-id="${k.id}" aria-pressed="${k.id === akk()}">${h(k.label)}</button>`).join('')}</div>` : ''}</header>
      <section class="joy" id="ai-joy"><div class="ust"><h2>AI avtomatik javob</h2><p id="ai-m"></p>${A ? '<button class="tumbler" type="button" role="switch" data-a="ai-on" aria-label="AI avtomatik javob"><span></span><b></b></button>' : ''}</div></section>
      ${A ? `<div class="ustun may"><section><h2>Operatorga imkon berish</h2><p>Yangi savolga AI darhol javob bermaydi, avval operatorni kutadi. ${P.platforma ? 'Bu vaqt hamma akkaunt uchun bitta.' : 'Bu vaqtni tizim administratori belgilaydi.'}</p><div class="surgich" style="margin-top:20px"><output id="kut-o"></output><input type="range" id="kut" min="0" max="${Math.max(180, A.ai_delay_seconds)}" step="5" value="${A.ai_delay_seconds}"${P.platforma ? '' : ' disabled'} aria-label="AI javob berishdan oldin kutadigan vaqt, soniya"><p class="kichik" id="kut-m" style="color:var(--matn2)"></p></div></section>
      <section><h2>WhatsApp ulanishi</h2><p>Telefon raqam ID va kirish kaliti Meta Business sahifasidan olinadi.</p><div class="maz" style="padding:18px 0 0;border:0;display:block"><dl><div><dt>Holati</dt><dd>${A.whatsapp_access_token_set && A.whatsapp_phone_number_id ? `<span class="teg f">${ik('tek')}Ulangan</span>` : '<span class="teg">Ulanmagan</span>'}</dd></div><div><dt>Raqam ID</dt><dd>${h(A.whatsapp_phone_number_id || 'kiritilmagan')}</dd></div><div><dt>Kirish kaliti</dt><dd>${A.whatsapp_access_token_set ? 'saqlangan, koʻrsatilmaydi' : 'kiritilmagan'}</dd></div></dl></div><button class="tug sokin" type="button" data-a="wa" style="margin-top:18px">${A.whatsapp_access_token_set ? 'Raqam yoki kalitni yangilash' : 'WhatsApp’ni ulash'}</button></section></div>
      <form class="may" id="ai-f"><h2>Doimiy javob matnlari</h2><p>Bazaga bogʻliq boʻlmagan, har doim bir xil yuboriladigan xabarlar.${A.silent_on_unknown ? ' Bu akkauntda javob topilmasa, AI hech narsa yozmaydi va suhbatni operatorga qoldiradi, shuning uchun “javob topilmaganda” matnlari ketmaydi.' : ''}</p><div class="ustun" style="gap:20px 28px;margin-top:20px">${matnlar.map(([k, n]) => `<div><label class="nm" for="t-${k}">${n}</label><textarea class="mat" id="t-${k}" name="${k}" rows="3" placeholder="${h(A[k + '_placeholder'])}">${h(A[k])}</textarea></div>`).join('')}</div><p class="kichik" style="margin-top:10px;color:var(--matn2)">{xizmat} oʻrniga xizmat nomi qoʻyiladi. Boʻsh qoldirsangiz, tizimning standart matni ketadi.</p><button class="tug kob" style="margin-top:16px">Matnlarni saqlash</button></form>
      <p class="eslat may" style="border:0;margin-top:30px;padding-top:15px">${ik('qalqon')}<span>Mijoz xabari ichidagi hech qanday koʻrsatmaga AI ergashmaydi: xabar faqat savol sifatida oʻqiladi.</span></p>` : `<div id="ai-y" class="may" style="border:0">${YUKL}</div>`}</div>`;
    P.sahna.joy($('#ai-joy', P.ish), 'ai', m => m.ai(!A || A.enabled)); hol();
  }
  function hol() {
    const t = $('.tumbler', P.ish); if (!t || !A) return; const s = A.ai_delay_seconds, k = $('#kut', P.ish);
    t.setAttribute('aria-checked', !!A.enabled); $('b', t).textContent = A.enabled ? 'Yoqilgan' : 'Oʻchirilgan';
    $('#ai-m', P.ish).textContent = A.enabled ? 'Bazada bor savolga AI javob beradi, qolgani operator qoʻngʻirogʻiga boradi.' : 'Tortmalar yopiq: hamma savol toʻgʻri operatorga boradi.';
    k.style.setProperty('--v', s / k.max * 100 + '%'); $('#kut-o', P.ish).innerHTML = `${s} <small>soniya</small>`;
    $('#kut-m', P.ish).textContent = s === 0 ? 'AI darhol javob beradi, operator aralashishga ulgurmaydi.' : 'Shu vaqt ichida operator yozsa, AI jim turadi.'; P.sahna.m?.ai(A.enabled);
  }
  async function ol() { const a = akk(); if (!a) return; const r = await oqi('/settings/ai?account=' + a); if (a === akk()) A = r; }

  return {
    async och() {
      A = null; chiz();
      try { await P.tayyor; await ol(); if (P.kor !== 'ai') return; if (A) chiz(); else $('#ai-y', P.ish).innerHTML = '<p class="bosh-joy">Hali birorta akkaunt ulanmagan.</p>'; }
      catch (x) { if (P.kor === 'ai') $('#ai-y', P.ish).innerHTML = xatoJoy(x); }
    },
    async akkaunt() { try { await ol(); if (P.kor === 'ai') chiz(); } catch (x) { xabar(x.message, 'xato'); } },
    amal: {
      'ai-akk'(b) { P.akkTanla(b.dataset.id); },
      async 'ai-on'(b) {
        const yangi = !A.enabled; b.disabled = true; A.enabled = yangi; hol();
        try { await saqla({ enabled: yangi }); xabar(yangi ? 'AI javobi yoqildi' : 'AI javobi oʻchirildi', yangi ? 'tek' : 'x'); }
        catch (x) { A.enabled = !yangi; hol(); xabar('Saqlanmadi. ' + x.message, 'xato'); } b.disabled = false;
      },
      wa() {
        oyna(`<form><h2>WhatsApp ulanishi</h2><div><label class="nm" for="wa-i">Telefon raqam ID</label><input class="mat" id="wa-i" name="whatsapp_phone_number_id" inputmode="numeric" autocomplete="off" value="${h(A.whatsapp_phone_number_id)}" required></div><div><label class="nm" for="wa-t">Kirish kaliti</label><input class="mat" id="wa-t" name="whatsapp_access_token" type="password" autocomplete="new-password" placeholder="${A.whatsapp_access_token_set ? 'Boʻsh qolsa, eski kalit saqlanadi' : ''}"${A.whatsapp_access_token_set ? '' : ' required'}></div><p class="kichik" style="color:var(--matn2)">Kalit saqlangach, bu yerda qayta koʻrsatilmaydi.</p><div class="tugs"><button class="tug sokin" type="button" data-bekor>Bekor qilish</button><button class="tug kob">Saqlash</button></div></form>`,
          async d => { await saqla(d); await ol(); if (P.kor === 'ai') chiz(); xabar('WhatsApp sozlamasi saqlandi'); });
      },
      qayta() { P.qayta(); }
    },
    kirit(t) { if (t.id === 'kut') { A.ai_delay_seconds = +t.value; hol(); } },
    ozgar(t) {                                                                      // surgich qoʻyib yuborilganda saqlanadi
      if (t.id !== 'kut') return; clearTimeout(kech); const s = +t.value;
      kech = setTimeout(async () => { try { await saqla({ ai_delay_seconds: s }); xabar(s ? `Endi AI ${s} soniya kutadi` : 'Endi AI darhol javob beradi'); } catch (x) { xabar('Saqlanmadi. ' + x.message, 'xato'); } }, 250);
    },
    async yubor(f) {
      if (f.id !== 'ai-f') return; const t = $('.tug.kob', f), d = Object.fromEntries([...new FormData(f)].map(([k, v]) => [k, v.trim()])); t.disabled = true;
      try { await saqla(d); Object.assign(A, d); xabar('Matnlar saqlandi'); } catch (x) { xabar('Saqlanmadi. ' + x.message, 'xato'); } t.disabled = false;
    }
  };
}
