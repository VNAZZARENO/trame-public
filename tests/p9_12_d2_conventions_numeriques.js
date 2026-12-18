// D2 : aucune erreur d'echelle x100 silencieuse a l'actualisation (tableaux et graphiques).
global.window = global; global.DeckMaker = {};
const base = process.argv[2];
require(base + '/static/js/atelier/contrats.js');
require(base + '/static/js/atelier/excel-automation.js');
const U = DeckMaker.utils, X = DeckMaker.excelAutomation, SIZE = { widthPt: 960, heightPt: 540 };
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const meta = { name: 'T', source: { root: 'R', path: 'a.xlsx' }, sha256: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' };
const pct = (raw, dec = 1) => ({ k: 'n', v: Math.round(raw * 100 * 1e9) / 1e9, fmt: { kind: 'percent', decimals: dec } });   // lecture : x100
const num = (raw, dec = 1) => ({ k: 'n', v: raw, fmt: { kind: 'number', decimals: dec } });
const txt = v => ({ k: 's', v });
function sc(cells) { const n = cells.filter(c => c.k === 'n'); if (!n.length) return 'none'; return n.every(c => c.fmt.kind === 'percent') ? 'percent' : n.every(c => c.fmt.kind !== 'percent') ? 'plain' : 'mixed:00000000'; }
function table(cols) {
  const rows = cols[0][1].map((_, i) => ({ label: 'L' + (i + 1), heightPt: 15, cells: cols.map((c, j) => j === 0 ? txt('L' + (i + 1)) : c[1][i]) }));
  return { type: 'table', objectType: 'table', name: 'T', sheet: 'S', scope: null, signature: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', font: { fontFamily: 'Calibri' }, headerCells: null,
    columns: cols.map((c, j) => ({ id: c[0], header: c[0], widthPt: 60, scale: j === 0 ? 'none' : sc(c[1]) })), rows };
}
const L = [txt('L1'), txt('L2')];
function tryRefresh(titre, avant, apres, attendu, opts) {
  const el = X.build(avant, meta, SIZE);
  const cmp = X.compare(el, el.excelLink, apres, opts);
  const refuse = !!cmp.error;
  console.log('   [' + titre + '] ' + (refuse ? 'REFUS : ' + cmp.error : 'accepte : ' + cmp.summary));
  ok(refuse === (attendu === 'refus'), titre + ' -> ' + attendu);
  return { el, cmp };
}
const T = (a, b) => table([['Nom', L], ['Perf', a], ['Vol', b]]);
tryRefresh('1 pourcentage -> nombre', T([pct(0.02), pct(0.03)], [num(5), num(6)]), T([num(0.02), num(0.03)], [num(5), num(6)]), 'refus');
tryRefresh('2 nombre -> pourcentage', T([num(2), num(3)], [num(5), num(6)]), T([pct(2), pct(3)], [num(5), num(6)]), 'refus');
let r = tryRefresh('3 pourcentage inchange, nouvelle valeur', T([pct(0.02), pct(0.03)], [num(5), num(6)]), T([pct(0.025), pct(0.03)], [num(5), num(6)]), 'ok');
let out = X.apply(r.el, T([pct(0.025), pct(0.03)], [num(5), num(6)]), r.cmp, { sha256: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' }, SIZE).element;
ok(out.content.rows[0].cells.c2.value === 2.5 && out.style.columnStyles.c2.format.kind === 'percent', '3 : valeur TRAME 2,5 (x100 une fois), format % conserve');
ok(out.excelLink.scales && out.excelLink.scales.c2 === 'percent' && out.excelLink.scales.c3 === 'plain', '3 : conventions enregistrees');
{ const v = U.validateProject({ schemaVersion: 'poc-2', projectId: 'p', name: 'P', sourceKind: 'blank', reportingDate: null, slideSize: SIZE, slides: [{ slideId: 's1', name: null, background: '#FFFFFF', elements: [out] }] }); ok(v.ok, '3 : contrat valide avec scales ' + (v.ok ? '' : v.errors.slice(0, 3).join(' | '))); }
r = tryRefresh('4 nombre inchange', T([num(2), num(3)], [num(5), num(6)]), T([num(2.5), num(3)], [num(5), num(6)]), 'ok');
out = X.apply(r.el, T([num(2.5), num(3)], [num(5), num(6)]), r.cmp, { sha256: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' }, SIZE).element;
ok(out.content.rows[0].cells.c2.value === 2.5 && out.style.columnStyles.c2.format.kind === 'number', '4 : valeur brute 2,5, format nombre');
r = tryRefresh('5 decimales seules', T([pct(0.02, 1), pct(0.03, 1)], [num(5), num(6)]), T([pct(0.02, 3), pct(0.03, 3)], [num(5), num(6)]), 'ok');
ok(!r.cmp.changed, '5 : aucune donnee modifiee (decimales = presentation)');
{ const el = X.build(T([pct(0.02), pct(0.03)], [num(5), num(6)]), meta, SIZE); el.style.columnStyles.c2.format = { kind: 'number', decimals: 2, currency: null };
  const c = X.compare(el, el.excelLink, T([pct(0.025), pct(0.03)], [num(5), num(6)])); ok(!c.error && c.changed, '6 : personnalisation TRAME du format (nombre) + Excel en % : accepte (convention de la source inchangee)');
  const o = X.apply(el, T([pct(0.025), pct(0.03)], [num(5), num(6)]), c, { sha256: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' }, SIZE).element;
  ok(o.content.rows[0].cells.c2.value === 2.5 && o.style.columnStyles.c2.format.kind === 'number' && o.excelLink.scales && o.excelLink.scales.c2 === 'percent', '6 : format TRAME personnalise conserve, convention source = percent'); }
r = tryRefresh('7 colonne Vol nombre -> pourcentage', T([pct(0.02), pct(0.03)], [num(5), num(6)]), T([pct(0.02), pct(0.03)], [pct(5), pct(6)]), 'refus');
ok(/Vol/.test(r.cmp.error) && !/« Perf »/.test(r.cmp.error), '7 : message nomme la colonne Vol');
r = tryRefresh('8 zero et negatif en pourcentage inchange', T([pct(0), pct(-0.015)], [num(0), num(-6)]), T([pct(-0.01), pct(0)], [num(0), num(-7)]), 'ok');
out = X.apply(r.el, T([pct(-0.01), pct(0)], [num(0), num(-7)]), r.cmp, { sha256: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' }, SIZE).element;
ok(out.content.rows[0].cells.c2.value === -1 && out.content.rows[1].cells.c2.value === 0 && out.content.rows[1].cells.c3.value === -7, '8 : -1 % / 0 % / -7 exacts');
tryRefresh('8b zero pourcentage -> zero nombre', T([pct(0), pct(0)], [num(0), num(0)]), T([num(0), num(0)], [num(0), num(0)]), 'refus');
tryRefresh('9 changement de source, pourcentage -> nombre', T([pct(0.02), pct(0.03)], [num(5), num(6)]), T([num(0.02), num(0.03)], [num(5), num(6)]), 'refus', { byHeader: true });
tryRefresh('9b changement de source, convention identique', T([pct(0.02), pct(0.03)], [num(5), num(6)]), T([pct(0.04), pct(0.03)], [num(5), num(6)]), 'ok', { byHeader: true });
{ const el = X.build(T([pct(0.02), pct(0.03)], [num(5), num(6)]), meta, SIZE); delete el.excelLink.scales;
  ok(!!X.compare(el, el.excelLink, T([num(0.02), num(0.03)], [num(5), num(6)])).error, 'legacy sans scales : pourcentage -> nombre refuse');
  ok(!!X.compare(el, el.excelLink, T([pct(0.05), pct(0.03)], [num(5), num(6)])).error, 'legacy sans scales : refus conservateur (convention initiale inconnue)'); }
function chart(series) { return { type: 'chart', objectType: 'chart', name: 'G', sheet: 'S', chartType: 'line', xKind: 'category', signature: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',
  series: series.map(s => ({ name: s[0], scale: s[2], xscale: 'none', points: s[1] })), style: { axisY: { format: { kind: 'number' } }, seriesStyles: series.map((s, i) => ({ color: ['#112233', '#445566'][i], axis: 'primary' })) } }; }
const pts = (...ys) => ys.map((y, i) => ({ x: 'c' + (i + 1), y }));
function chartTry(titre, a, b, attendu) { const el = X.build(chart(a), meta, SIZE); const c = X.compare(el, el.excelLink, chart(b)); console.log('   [' + titre + '] ' + (c.error ? 'REFUS : ' + c.error : 'accepte : ' + c.summary)); ok(!!c.error === (attendu === 'refus'), titre + ' -> ' + attendu); return { el, c }; }
chartTry('G1 serie pourcentage -> nombre', [['A', pts(2, 3), 'percent']], [['A', pts(0.02, 0.03), 'plain']], 'refus');
chartTry('G2 serie nombre -> pourcentage', [['A', pts(2, 3), 'plain']], [['A', pts(2, 3), 'percent']], 'refus');
chartTry('G3 series de conventions differentes, seule B change', [['A', pts(2), 'percent'], ['B', pts(5), 'plain']], [['A', pts(2), 'percent'], ['B', pts(500), 'percent']], 'refus');
const g = chartTry('G4 conventions inchangees, valeurs nulles/negatives', [['A', pts(0, -1), 'percent'], ['B', pts(5, null), 'plain']], [['A', pts(-2, 0), 'percent'], ['B', pts(5, -1), 'plain']], 'ok');
ok(X.apply(g.el, chart([['A', pts(-2, 0), 'percent'], ['B', pts(5, -1), 'plain']]), g.c, { sha256: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa' }, SIZE).element.excelLink.scales[g.el.excelLink.keys.series[1][1]] === 'plain', 'G4 : conventions de series conservees');
function pie(v, scale) { return { type: 'chart', objectType: 'chart', name: 'P', sheet: 'S', chartType: 'pie', xKind: 'category', signature: 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', scale, xscale: 'none', slices: v.map((x, i) => ({ label: 'p' + i, value: x, color: ['#112233', '#445566'][i] })), series: [], style: { seriesStyles: [] } }; }
{ const el = X.build(pie([60, 40], 'percent'), meta, SIZE); ok(!!X.compare(el, el.excelLink, pie([0.6, 0.4], 'plain')).error, 'camembert pourcentage -> nombre refuse'); ok(!X.compare(el, el.excelLink, pie([55, 45], 'percent')).error, 'camembert convention identique acceptee'); }
console.log(fails ? 'FAIL ' + fails : 'PASS'); process.exit(fails ? 1 : 0);


