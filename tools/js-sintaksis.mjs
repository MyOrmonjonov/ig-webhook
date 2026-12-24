// Dizayn JS fayllarini ES MODUL sifatida parse qiladi (ishga tushirmasdan).
//
//   node --experimental-vm-modules tools/js-sintaksis.mjs [papka]
//
// Nega kerak: `node --check` faylni SKRIPT deb qaraydi va modulga xos
// sintaksis xatolarini o'tkazib yuboradi. Bir marta shunday bo'ldi —
// qator o'rtasiga qo'yilgan // izoh qatorning qolganini yeb qo'ygan edi,
// `node --check` OK dedi, panel esa brauzerda butunlay ochilmay qoldi.
// Har bir faylni ES MODUL sifatida parse qiladi (ishga tushirmasdan).
// `node --check` buni ushlamaydi: u faylni skript deb qaraydi va mening
// qator o'rtasiga qo'yilgan izohim yaratgan xatoni sezmay o'tib ketgan edi.
import vm from 'node:vm';
import fs from 'node:fs';
import path from 'node:path';

const dir = process.argv[2] || "static/dizayn/js";
let xato = 0;
for (const f of fs.readdirSync(dir).filter(n => n.endsWith('.js')).sort()) {
  const src = fs.readFileSync(path.join(dir, f), 'utf8');
  try {
    new vm.SourceTextModule(src, { identifier: f });
    console.log(`  OK    ${f}`);
  } catch (e) {
    xato++;
    console.log(`  XATO  ${f}: ${e.message}`);
  }
}
console.log(xato ? `\n${xato} ta faylda sintaksis xatosi` : '\nhammasi toza');
process.exit(xato ? 1 : 0);
