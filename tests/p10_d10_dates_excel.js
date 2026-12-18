// P10-18 correctif D10 : vraies dates Excel (k = 'd' du lecteur) triées chronologiquement, à l'import et après
// actualisation ; codes texte ressemblant à des dates jamais convertis. Modèle JavaScript réel, sans navigateur.
global.window = global; global.DeckMaker = {};
const base = process.argv[2];
require(base + '/static/js/atelier/contrats.js');
require(base + '/static/js/atelier/element-ops.js');
require(base + '/static/js/atelier/table-sort.js');
require(base + '/static/js/atelier/excel-automation.js');
const fx = require(process.argv[3]);
const U = DeckMaker.utils, X = DeckMaker.excelAutomation, TS = DeckMaker.workspace.tableSort, O = DeckMaker.workspace.ops07, SIZE = { widthPt: 960, heightPt: 540 };
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const proj = els => ({ schemaVersion: 'poc-2', projectId: 'prj-x', name: 'P', sourceKind: 'blank', reportingDate: null, slideSize: SIZE, slides: [{ slideId: 'sld-1', name: null, background: '#FFFFFF', elements: els }] });
const meta = v => ({ name: 'Dates', source: fx[v].source, sha256: fx[v].sha });
const head = e => e.excelLink.keys.headerRow;
const lab = e => e.content.rows.filter(r => r.rowKey !== head(e)).map(r => r.cells.c1.value);
const ord = (e, c, d) => { const p = TS.plan(e, d, c); return p.ok ? lab(p.element) : p.message; };

const T = X.build(fx.D1.obj, meta('D1'), SIZE);
const v = U.validateProject(proj([T])); ok(v.ok, 'tableau importé valide ' + (v.ok ? '' : v.errors.slice(0, 3).join(' | ')));
ok(O.cellFormat(T, T.content.rows[1].rowKey, 'c2').kind === 'date', 'colonne de vraies dates : format date (' + JSON.stringify(T.style.columnStyles.c2.format) + ')');
ok(T.content.rows.find(r => r.cells.c1.value === 'B').cells.c2.value === '31/01/2026', 'représentation inchangée (JJ/MM/AAAA)');
ok(T.style.columnStyles.c3.format.kind === 'text' && T.content.rows.find(r => r.cells.c1.value === 'A').cells.c3.value === '01/02/2026', 'codes texte ressemblant à des dates : restent du texte');
ok(JSON.stringify(ord(T, 'c2', 'asc')) === JSON.stringify(['C', 'B', 'E', 'D', 'A', 'F']), 'croissant : 31/12/2025, 31/01/2026 (B puis E, égales, stable), 01/02/2026, 15/03/2026, vide en fin : ' + ord(T, 'c2', 'asc'));
ok(JSON.stringify(ord(T, 'c2', 'desc')) === JSON.stringify(['A', 'D', 'B', 'E', 'C', 'F']), 'décroissant : ordre inverse, égales stables, vide en fin : ' + ord(T, 'c2', 'desc'));
ok(JSON.stringify(ord(T, 'c3', 'asc')) === JSON.stringify(['A', 'B', 'D', 'C', 'E', 'F']), 'codes : ordre du texte, aucune conversion : ' + ord(T, 'c3', 'asc'));
// tri automatique croissant puis actualisation qui change les dates ET l'ordre d'Excel
const auto = TS.planAuto(T, { columnKey: 'c2', direction: 'asc' });
const cmp = X.compare(auto.element, auto.element.excelLink, fx.D2.obj);
ok(!cmp.error && cmp.changed, 'actualisation : dates et ordre modifiés détectés (' + (cmp.summary || cmp.error) + ')');
const A = X.apply(auto.element, fx.D2.obj, cmp, { sha256: fx.D2.sha }, SIZE).element;
ok(JSON.stringify(lab(A)) === JSON.stringify(['F', 'C', 'B', 'E', 'D', 'A']), 'après actualisation : tri automatique chronologique (30/06/2024 … 01/01/2027) : ' + lab(A));
ok(O.cellFormat(A, A.content.rows[1].rowKey, 'c2').kind === 'date' && U.validateProject(proj([A])).ok, 'format date conservé, tableau valide');
// tableau importé AVANT le correctif (colonne de dates en texte) : la 1re actualisation réussie rétablit le type date
const vieux = U.clone(T); vieux.style.columnStyles.c2.format = { kind: 'text', decimals: 0, currency: null };
const c2 = X.compare(vieux, vieux.excelLink, fx.D2.obj);
const B = X.apply(vieux, fx.D2.obj, c2, { sha256: fx.D2.sha }, SIZE).element;
ok(B.style.columnStyles.c2.format.kind === 'date' && B.style.columnStyles.c3.format.kind === 'text', 'ancien import : type date rétabli depuis Excel, codes texte inchangés');
console.log(fails ? fails + ' ECHEC(S)' : 'TOUT OK');
process.exit(fails ? 1 : 0);
