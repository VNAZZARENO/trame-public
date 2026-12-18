// 10.1 : plus de 50 objets lies au meme classeur -> blocs de 50, empreintes coherentes.
global.window = global; global.DeckMaker = {};
const base = process.argv[2];
require(base + '/static/js/atelier/contrats.js');
require(base + '/static/js/atelier/excel-automation.js');
const X = DeckMaker.excelAutomation;
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const H = 'a'.repeat(64), H2 = 'b'.repeat(64);
const items = n => Array.from({ length: n }, (_, i) => ({ id: i }));
function adapter(shas, log) {
  let k = 0;
  return { lire: (src, reqs) => { if (reqs.length < 1 || reqs.length > 50) return Promise.reject(new Error('De 1 à 50 objets attendus.')); log.push(reqs.length);
    const h = shas[Math.min(k++, shas.length - 1)]; return Promise.resolve({ empreinte: { sha256: h }, avertissements: [], resultats: reqs.map(r => ({ ok: true, objet: { n: r.name } })) }); } };
}
(async () => {
  for (const n of [50, 51, 120]) {
    const log = [];
    const r = await X.readGroup(adapter([H], log), { root: 'R', path: 'a.xlsx' }, items(n), x => ({ name: 'o' + x.id }));
    ok(r.length === n && r.every(x => x.ok && x.sha256 === H) && log.every(l => l <= 50), n + ' objets : ' + log.length + ' lecture(s) de ' + log.join('+') + ', tous lus, meme empreinte');
    ok(r.every((x, i) => x.obj.n === 'o' + i), n + ' objets : ordre et correspondance conserves');
  }
  const log = [];
  const r = await X.readGroup(adapter([H, H2], log), { root: 'R', path: 'a.xlsx' }, items(51), x => ({ name: 'o' + x.id }));
  ok(r.length === 51 && r.every(x => !x.ok && /modifié pendant la lecture/.test(x.error)), '51 objets, classeur modifie entre les deux blocs : AUCUN objet utilisable (pas de melange de versions)');
  console.log(fails ? 'FAIL ' + fails : 'PASS'); process.exit(fails ? 1 : 0);
})();
