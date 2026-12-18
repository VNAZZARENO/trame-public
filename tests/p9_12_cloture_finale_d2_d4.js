// Cloture finale : D2.1 anciennes liaisons, D2.2 abscisses, D2.3 conventions mixtes, D4.1 identites ambigues / faux vert.
global.window = global; global.DeckMaker = {};
const base = process.argv[2];
require(base + '/static/js/atelier/contrats.js');
require(base + '/static/js/atelier/excel-automation.js');
const U = DeckMaker.utils, X = DeckMaker.excelAutomation, SIZE = { widthPt: 960, heightPt: 540 };
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const H = 'a'.repeat(64), meta = { name: 'T', source: { root: 'R', path: 'a.xlsx' }, sha256: H };
const pct = (raw) => ({ k: 'n', v: Math.round(raw * 100 * 1e9) / 1e9, fmt: { kind: 'percent', decimals: 1 } });
const num = (raw) => ({ k: 'n', v: raw, fmt: { kind: 'number', decimals: 1 } });
const vide = { k: 'vide' }, txt = v => ({ k: 's', v });
// meme encodage que le lecteur Python : mixed = empreinte de la SEQUENCE p/n (donc independante de l'identite des lignes)
function sc(cells) { const n = cells.filter(c => c.k === 'n'); if (!n.length) return 'none'; const f = n.map(c => c.fmt.kind === 'percent' ? 'p' : 'n').join(''); return /^p+$/.test(f) ? 'percent' : /^n+$/.test(f) ? 'plain' : 'mixed:' + require('crypto').createHash('sha256').update(f).digest('hex').slice(0, 8); }
function table(labels, vals) {
  return { type: 'table', objectType: 'table', name: 'T', sheet: 'S', scope: null, signature: H, font: { fontFamily: 'Calibri' }, headerCells: null,
    columns: [{ id: 'Nom', header: 'Nom', widthPt: 60, scale: 'none' }, { id: 'Val', header: 'Val', widthPt: 60, scale: sc(vals) }],
    rows: labels.map((l, i) => ({ label: l, heightPt: 15, cells: [txt(l), vals[i]] })) };
}
function chart(xs, ys, xscale, yscale) {
  return { type: 'chart', objectType: 'chart', name: 'G', sheet: 'S', chartType: 'scatter', xKind: 'number', signature: H,
    series: [{ name: 'A', scale: yscale || 'plain', xscale: xscale, points: xs.map((x, i) => ({ x, y: ys[i] })) }],
    style: { seriesStyles: [{ color: '#112233', axis: 'primary' }] } };
}
const refus = (c) => !!c.error;
const proj = (e) => ({ schemaVersion: 'poc-2', projectId: 'p', name: 'P', sourceKind: 'blank', reportingDate: null, slideSize: SIZE, slides: [{ slideId: 's1', name: null, background: '#FFFFFF', elements: [e] }] });
// ---- D2.1 : ancienne liaison sans scales
{ const el = X.build(table(['A', 'B'], [pct(0.02), pct(0.03)]), meta, SIZE);
  el.style.columnStyles.c2.format = { kind: 'number', decimals: 2, currency: null };      // personnalisation TRAME en nombre
  delete el.excelLink.scales;                                                              // ancienne liaison
  const c = X.compare(el, el.excelLink, table(['A', 'B'], [num(0.02), num(0.03)]));
  ok(refus(c) && /inconnue/.test(c.error) && /recréez/.test(c.error), 'D2.1 ancienne liaison, format TRAME personnalise, source -> nombre : REFUS (' + (c.error || c.summary) + ')');
  const c2 = X.compare(el, el.excelLink, table(['A', 'B'], [pct(0.02), pct(0.03)]));
  ok(refus(c2), 'D2.1 ancienne liaison, meme convention : refus conservateur aussi (inconnue)');
  const ev = X.evaluate(el, table(['A', 'B'], [pct(0.02), pct(0.03)]), []);
  ok(ev.status === 'error', 'D2.1 statut rouge (jamais vert) pour une convention inconnue');
  const el2 = X.build(table(['A', 'B'], [pct(0.02), pct(0.03)]), meta, SIZE);
  ok(!refus(X.compare(el2, el2.excelLink, table(['A', 'B'], [pct(0.05), pct(0.03)]))), 'D2.1 liaison recente (scales presente) : fonctionne'); }
// ---- D2.2 : abscisses
{ const el = X.build(chart([0.5, 1.5], [10, 20], 'percent'), meta, SIZE);
  ok(!!el.excelLink.scales && el.excelLink.scales[el.excelLink.keys.series[0][1] + ':x'] === 'percent', 'D2.2 convention de X memorisee (cle serie:x)');
  ok(refus(X.compare(el, el.excelLink, chart([0.005, 0.015], [10, 20], 'plain'))), 'D2.2 X pourcentage -> nombre, Y inchange : REFUS');
  const el2 = X.build(chart([1, 2], [10, 20], 'plain'), meta, SIZE);
  ok(refus(X.compare(el2, el2.excelLink, chart([100, 200], [10, 20], 'percent'))), 'D2.2 X nombre -> pourcentage, Y inchange : REFUS');
  const c = X.compare(el, el.excelLink, chart([0.5, 2.5], [10, 20], 'percent'));
  ok(!refus(c) && c.changed, 'D2.2 X inchange en convention, valeur modifiee : accepte');
  const out = X.apply(el, chart([0.5, 2.5], [10, 20], 'percent'), c, { sha256: H }, SIZE).element;
  ok(U.validateProject(proj(out)).ok, 'D2.2 contrat JS valide avec cles :x');
  const bad = JSON.parse(JSON.stringify(out)); bad.excelLink.scales['s99:x'] = 'percent';
  ok(!U.validateProject(proj(bad)).ok, 'D2.2 cle :x inconnue refusee par le contrat'); }
// ---- D2.3 : conventions mixtes
{ const el = X.build(table(['Fonds A', 'Fonds B'], [pct(0.02), num(0.03)]), meta, SIZE);
  const swap = table(['Fonds A', 'Fonds B'], [num(0.02), pct(0.03)]);
  const c = X.compare(el, el.excelLink, swap);
  ok(refus(c), 'D2.3 mixte : A 2 % / B 0,03  ->  A 0,02 / B 3 % : REFUS (' + (c.error || c.summary || '').slice(0, 70) + ')');
  const same = table(['Fonds B', 'Fonds A'], [pct(0.03), num(0.02)]);   // meme sequence p/n (meme empreinte mixed), conventions echangees entre les fonds
  ok(el.excelLink.scales.c2 === same.columns[1].scale, 'D2.3 prerequis : meme empreinte mixed (' + same.columns[1].scale + ')');
  ok(refus(X.compare(el, el.excelLink, same)), 'D2.3 mixte : meme empreinte, conventions echangees entre les fonds : REFUS');
  const c2 = X.compare(el, el.excelLink, table(['Fonds B', 'Fonds A'], [num(0.03), pct(0.02)]));
  ok(refus(c2) || !c2.changed, 'D2.3 mixte : lignes reordonnees, memes couples (etiquette, convention) : refus ou aucun changement valeur');
  const c3 = X.compare(el, el.excelLink, table(['Fonds A', 'Fonds B'], [pct(0.025), num(0.03)]));
  ok(refus(c3) && /mixtes/.test(c3.error), 'D2.3 mixte : toute modification de donnees refusee');
  const c4 = X.compare(el, el.excelLink, table(['Fonds A', 'Fonds B'], [pct(0.02), num(0.03)]));
  ok(!refus(c4) && !c4.changed, 'D2.3 mixte : donnees strictement identiques acceptees (aucune action)');
  const elv = X.build(table(['A', 'B', 'C'], [pct(0.02), vide, num(3)]), meta, SIZE);
  ok(refus(X.compare(elv, elv.excelLink, table(['A', 'B', 'C'], [pct(0.02), num(1), num(3)]))), 'D2.3 valeur manquante devenue numerique dans une colonne mixte : refus');
  const elp = X.build(table(['A', 'B'], [pct(0.02), pct(0.03)]), meta, SIZE);
  ok(!refus(X.compare(elp, elp.excelLink, table(['A', 'B'], [pct(0.04), pct(0.03)]))), 'non-regression : colonne uniforme pourcentage acceptee'); }
// ---- D4.1 : identites ambigues, aucun faux vert
{ const t = table(['A', 'A'], [num(1), num(2)]); const el = X.build(t, meta, SIZE);
  const cmp = X.compare(el, el.excelLink, t);
  ok(cmp.positional && !cmp.changed && !cmp.error, 'D4.1 deux lignes A, aucune modification : positional=true (' + cmp.summary + ')');
  const ev = X.evaluate(el, t, []);
  ok(ev.status === 'warning' && /non vérifiables/.test(ev.message), 'D4.1 statut orange explicite (pas ok) : ' + ev.message);
  X.setCheck(el, ev.status, ev.message);
  const c = X.collect({ slides: [{ slideId: 's1', elements: [el] }] })[0];
  ok(c.status === 'warning' && /non vérifiables/.test(c.message), 'D4.1 collect() (P9-09) : statut et message conformes');
  const u = table(['A', 'B'], [num(1), num(2)]); const el3 = X.build(u, meta, SIZE);
  ok(X.evaluate(el3, u, []).status === 'ok', 'non-regression : libelles uniques, donnees identiques : vert'); }
console.log(fails ? 'FAIL ' + fails : 'PASS'); process.exit(fails ? 1 : 0);

