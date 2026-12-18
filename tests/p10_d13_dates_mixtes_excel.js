// P10-18 correctif D13 : colonnes Excel mixtes. Sorties RÉELLES du lecteur Excel, modèle JavaScript réel sans navigateur.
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
const meta = v => ({ name: 'M', source: fx[v].source, sha256: fx[v].sha });
const head = e => e.excelLink.keys.headerRow;
const lab = e => e.content.rows.filter(r => r.rowKey !== head(e)).map(r => r.cells.c1.value);
const key = (e, lb) => e.excelLink.keys.rows.find(p => p[0] === lb)[1];
const kind = (e, lb) => O.cellFormat(e, key(e, lb), 'c2').kind;
const sort = (e, d) => { const p = TS.plan(e, d, 'c2'); return p.ok ? lab(p.element) : 'REFUS ' + p.code + ' : ' + p.message; };
const refresh = (e, v) => { const c = X.compare(e, e.excelLink, fx[v].obj); return c.error ? { error: c.error } : X.apply(e, fx[v].obj, c, { sha256: fx[v].sha }, SIZE); };
const built = {};
for (const v of ['AUDIT', 'VIDE', 'NOMBRE', 'CODES', 'NOMBRES', 'T1']) {
  built[v] = X.build(fx[v].obj, meta(v), SIZE);
  const r = U.validateProject(proj([built[v]])); ok(r.ok, v + ' : tableau importé valide ' + (r.ok ? '' : r.errors.slice(0, 3).join(' | ')));
}
// 1. cas exact du contre-audit : deux dates + « N/A »
let T = built.AUDIT;
ok(kind(T, 'A') === 'date' && kind(T, 'B') === 'date' && kind(T, 'C') === 'text', 'AUDIT : vraies dates typées date au niveau de la cellule, N/A en texte');
ok(T.content.rows.find(r => r.rowKey === key(T, 'A')).cells.c2.value === '31/01/2026', 'AUDIT : valeur brute inchangée (31/01/2026)');
let s = sort(T, 'asc');
ok(/^REFUS type/.test(s) && /mélange/.test(s), 'AUDIT : tri refusé explicitement (' + s + ')');
// 2. dates + vide : chronologique
ok(JSON.stringify(sort(built.VIDE, 'asc')) === JSON.stringify(['C', 'D', 'A', 'B']), 'VIDE : chronologique, dates égales stables, vide en fin : ' + sort(built.VIDE, 'asc'));
ok(JSON.stringify(sort(built.VIDE, 'desc')) === JSON.stringify(['A', 'C', 'D', 'B']), 'VIDE : décroissant : ' + sort(built.VIDE, 'desc'));
// 3. dates + nombre : refus
s = sort(built.NOMBRE, 'asc'); ok(/^REFUS type/.test(s), 'NOMBRE : dates + nombre refusé (' + s + ')');
// 4. codes texte ressemblant à des dates : alphabétique, jamais convertis ; 5. nombres ordinaires : numérique
ok(kind(built.CODES, 'A') === 'text' && JSON.stringify(sort(built.CODES, 'asc')) === JSON.stringify(['B', 'C', 'A']), 'CODES : texte, tri alphabétique : ' + sort(built.CODES, 'asc'));
ok(JSON.stringify(sort(built.NOMBRES, 'asc')) === JSON.stringify(['B', 'C', 'A']), 'NOMBRES : tri numérique : ' + sort(built.NOMBRES, 'asc'));
// 6. actualisations changeant les types : dates (tri auto croissant) → mixte → dates
let D = TS.planAuto(built.T1, { columnKey: 'c2', direction: 'asc' }).element;
ok(JSON.stringify(lab(D)) === JSON.stringify(['B', 'A', 'C']), 'T1 : tri automatique chronologique : ' + lab(D));
const kB = key(D, 'B');
D.style.cellStyles = D.style.cellStyles || {}; D.style.cellStyles[kB] = Object.assign({}, D.style.cellStyles[kB], { c1: { background: '#7030A0' } });   // style manuel
let r2 = refresh(D, 'T2');
ok(!r2.error, 'T2 : actualisation acceptée (' + (r2.error || '') + ')');
let M = r2.element;
ok(kind(M, 'B') === 'text' && kind(M, 'A') === 'date' && kind(M, 'C') === 'date', 'T2 : N/A en texte, dates toujours datées');
ok(r2.notes.some(n => /Tri automatique non appliqué/.test(n) && /non comparable|mélange/.test(n)), 'T2 : tri automatique non appliqué, avertissement explicite (' + r2.notes.join(' | ') + ')');
ok(JSON.stringify(lab(M)) === JSON.stringify(['A', 'B', 'C']) && TS.autoRule(M), 'T2 : ordre de la source, règle conservée');
s = sort(M, 'asc'); ok(/^REFUS/.test(s), 'T2 : tri manuel refusé (' + s + ')');
ok(M.style.cellStyles[kB].c1.background === '#7030A0', 'T2 : style manuel conservé sur sa ligne');
ok(JSON.stringify(M.excelLink.keys.rows.map(p => p[1])) === JSON.stringify(D.excelLink.keys.rows.map(p => p[1])), 'T2 : identités Excel conservées');
ok(U.validateProject(proj([M])).ok, 'T2 : tableau valide');
let r3 = refresh(M, 'T3');
const F = r3.element;
ok(!r3.error && kind(F, 'B') === 'date' && JSON.stringify(lab(F)) === JSON.stringify(['A', 'C', 'B']), 'T3 : redevenue entièrement datée, tri automatique chronologique : ' + (r3.error || lab(F)));
ok(F.style.cellStyles[kB].c1.background === '#7030A0' && U.validateProject(proj([F])).ok, 'T3 : style manuel conservé, tableau valide');
// 7. ancienne présentation (dates importées avant D10 : colonne texte, aucun format de cellule) puis actualisation mixte
const old = U.clone(built.T1); old.style.columnStyles.c2.format = { kind: 'text', decimals: 0, currency: null }; delete old.style.cellStyles;
const o2 = refresh(old, 'T2').element;
ok(kind(o2, 'A') === 'date' && kind(o2, 'B') === 'text' && /^REFUS/.test(sort(o2, 'asc')), 'ancien import + actualisation mixte : dates typées par cellule, tri refusé');
console.log(fails ? fails + ' ECHEC(S)' : 'TOUT OK');
process.exit(fails ? 1 : 0);
