// P10-18 correctifs D3 / D4 / D5 (tableaux reliés à Excel). Sorties RÉELLES du lecteur Excel sur classeurs synthétiques,
// modèle JavaScript réel (contrats, element-ops, table-sort, excel-automation) exécuté sans navigateur.
global.window = global; global.DeckMaker = {};
const base = process.argv[2];
require(base + '/static/js/atelier/contrats.js');
require(base + '/static/js/atelier/element-ops.js');
require(base + '/static/js/atelier/table-sort.js');
require(base + '/static/js/atelier/excel-automation.js');
const fx = require(process.argv[3]);
const U = DeckMaker.utils, X = DeckMaker.excelAutomation, TS = DeckMaker.workspace.tableSort, SIZE = { widthPt: 960, heightPt: 540 };
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const proj = els => ({ schemaVersion: 'poc-2', projectId: 'prj-x', name: 'P', sourceKind: 'blank', reportingDate: null, slideSize: SIZE, slides: [{ slideId: 'sld-1', name: null, background: '#FFFFFF', elements: els }] });
const valid = (p, m) => { const v = U.validateProject(p); ok(v.ok, m + (v.ok ? '' : ' ' + v.errors.slice(0, 4).join(' | '))); };
const meta = v => ({ name: 'Indices', source: fx[v].source, sha256: fx[v].sha });
const head = e => e.excelLink.keys.headerRow;
const body = e => e.content.rows.filter(r => r.rowKey !== head(e));
const lab = e => body(e).map(r => r.cells[e.content.columns[0].columnKey].value);
const val = e => body(e).map(r => r.cells.c2.value);
const keyOf = (e, lb) => e.excelLink.keys.rows.find(p => p[0] === lb)[1];
const excelOrder = e => e.excelLink.keys.rows.map(p => p[0]);
const refresh = (e, v) => { const c = X.compare(e, e.excelLink, fx[v].obj); return { cmp: c, out: c.error || !c.changed ? null : X.apply(e, fx[v].obj, c, { sha256: fx[v].sha }, SIZE) }; };
const v = (k, lb) => fx[k].obj.rows.find(r => r.label === lb).cells[1].v;

/* ---- D3 : exemple obligatoire (CAC 40 2 / Nasdaq 8 / MSCI World 4) ---- */
let T = X.build(fx.J1.obj, meta('J1'), SIZE);
ok(JSON.stringify(lab(T)) === JSON.stringify(['CAC 40', 'Nasdaq', 'MSCI World']), 'J1 : ordre Excel à l’import');
const kCac = keyOf(T, 'CAC 40');
T.style.cellStyles = Object.assign({}, T.style.cellStyles, { [kCac]: Object.assign({}, (T.style.cellStyles || {})[kCac], { c2: { background: '#7030A0' } }) });
// D2 + D3.1 : activation sans changement de source = tri immédiat ; plus rien à actualiser ensuite
const act = TS.planAuto(T, { columnKey: 'c2', direction: 'desc' });
ok(act.ok && JSON.stringify(lab(act.element)) === JSON.stringify(['Nasdaq', 'MSCI World', 'CAC 40']), 'activation décroissante : tri immédiat sans actualisation (' + lab(act.element) + ')');
ok(X.lockViolation(proj([T]), proj([act.element])) === null, 'activation acceptée par A7');
let r = refresh(act.element, 'J1');
ok(!r.cmp.error && !r.cmp.changed && r.cmp.sourceUnchanged, 'J1 relu après activation : aucun changement (' + r.cmp.summary + ')');
// D3.2 : Excel change SEULEMENT l'ordre, tri automatique actif → changement détecté, affichage décroissant, ordre source mémorisé
r = refresh(act.element, 'J2');
ok(!r.cmp.error && r.cmp.changed && r.cmp.sourceReordered && /ordre modifié/.test(r.cmp.summary), 'J2 : ordre source modifié détecté malgré le tri automatique (' + r.cmp.summary + ')');
const A2 = r.out.element;
ok(JSON.stringify(lab(A2)) === JSON.stringify(['Nasdaq', 'MSCI World', 'CAC 40']), 'J2 actualisé : affichage toujours décroissant (' + lab(A2) + ')');
ok(JSON.stringify(excelOrder(A2)) === JSON.stringify(['MSCI World', 'CAC 40', 'Nasdaq']), 'J2 : ordre de la source mémorisé dans excelLink.keys.rows (' + excelOrder(A2) + ')');
ok(A2.style.cellStyles[kCac].c2.background === '#7030A0' && body(A2).find(x => x.rowKey === kCac).cells.c2.value === v('J2', 'CAC 40'), 'J2 : style et valeur restent sur CAC 40');
valid(proj([A2]), 'J2 : tableau valide');
ok(!refresh(A2, 'J2').cmp.changed, 'J2 relu : plus aucun changement');
// Annuler le tri : ordre de la dernière actualisation Excel, et règle automatique désactivée
const und = TS.plan(A2, 'restore', null);
ok(und.ok && JSON.stringify(lab(und.element)) === JSON.stringify(['MSCI World', 'CAC 40', 'Nasdaq']) && !TS.autoRule(und.element), 'Annuler le tri : ordre Excel J2 et tri automatique désactivé');
// désactivation (Aucun) : aucune ligne déplacée ; actualisation suivante (source inchangée) → ordre d'Excel retrouvé
const off = TS.planAuto(A2, null);
ok(off.ok && JSON.stringify(lab(off.element)) === JSON.stringify(lab(A2)) && !TS.autoRule(off.element), 'Aucun : règle retirée, ordre inchangé');
r = refresh(off.element, 'J2');
ok(r.cmp.changed && r.cmp.localReordered && !r.cmp.sourceReordered && r.cmp.sourceUnchanged, 'Aucun puis J2 : ordre local à rétablir détecté (' + r.cmp.summary + ')');
ok(JSON.stringify(lab(r.out.element)) === JSON.stringify(['MSCI World', 'CAC 40', 'Nasdaq']), 'Aucun puis actualisation : ordre Excel retrouvé');
// J3 (valeurs changées) avec tri automatique : association par identité, styles, recalcul du tri une fois, résultat validé
r = refresh(A2, 'J3');
const A3 = r.out.element;
ok(JSON.stringify(lab(A3)) === JSON.stringify(['CAC 40', 'Nasdaq', 'MSCI World']), 'J3 : CAC 40 (10), Nasdaq (6), MSCI World (3)');
ok(body(A3).every(x => x.cells.c2.value === v('J3', x.cells.c1.value)), 'J3 : chaque valeur sur la ligne de son libellé');
ok(A3.style.cellStyles[kCac].c2.background === '#7030A0', 'J3 : style suit CAC 40');
ok(A3.excelLink.lastRefresh.signature === fx.J3.obj.signature, 'J3 : informations de source à jour');
valid(proj([A3]), 'J3 : résultat final validé par le contrat');
// insertion et suppression (libellés uniques)
r = refresh(A3, 'J4');
ok(!r.cmp.error && r.cmp.rowsAdded.join() === 'DAX' && r.cmp.rowsRemoved.join() === 'MSCI World', 'J4 : insertion et suppression détectées');
ok(JSON.stringify(lab(r.out.element)) === JSON.stringify(['Nasdaq', 'DAX', 'CAC 40']) && val(r.out.element).every(x => typeof x === 'number'), 'J4 : tri automatique réappliqué avec la nouvelle ligne');

/* ---- D3.3 + D4 : règle inexécutable alors que les valeurs Excel sont inchangées ; avertissements réels ---- */
const stale = U.clone(A2); stale.content.sort.auto.columnKey = 'zz';
r = refresh(stale, 'J2');
const ev = X.evaluate(stale, fx.J2.obj, []);
ok(ev.status === 'warning' && /Tri automatique non applicable/.test(ev.message) && /n’existe plus/.test(ev.message), 'règle inexécutable, valeurs inchangées : statut d’avertissement explicite (' + ev.message + ')');
// deux avertissements simultanés : fusion devenue incompatible (retirée) ET colonne de tri disparue
const two = U.clone(off.element); two.content.sort = Object.assign({}, two.content.sort, { auto: { columnKey: 'zz', direction: 'asc' } });
two.content.merges = [{ rowKey: keyOf(two, 'CAC 40'), columnKey: 'c1', rowSpan: 1, colSpan: 2 }];
r = refresh(two, 'J3');
ok(!!r.out, 'J3 : actualisation possible (' + (r.cmp.summary || r.cmp.error) + ')');
const notes = r.out ? X.refreshNotes(r.out.notes) : [];
ok(notes.some(n => /^1 fusion de cellules retirée/.test(n)) && notes.some(n => /^Tri automatique non appliqué/.test(n) && /n’existe plus/.test(n)), 'avertissements réels et distincts transmis (' + notes.join(' | ') + ')');
ok(notes.length === 2, 'aucun message substitué ni fusionné');
ok(r.out && JSON.stringify(lab(r.out.element)) === JSON.stringify(['MSCI World', 'CAC 40', 'Nasdaq']) && body(r.out.element).every(x => x.cells.c2.value === v('J3', x.cells.c1.value)), 'tri inexécutable : données d’Excel associées par identité, ordre d’Excel, aucune permutation');
ok(JSON.stringify(X.refreshNotes(['fusion retirée', 'fusion retirée', 'Tri automatique non appliqué (…) : x'])) === JSON.stringify(['2 fusions de cellules retirées : leur zone a changé.', 'Tri automatique non appliqué (…) : x']), 'avertissements simultanés : chacun conservé');

/* ---- D5 : libellés en double ---- */
const D = X.build(fx.D1.obj, meta('D1'), SIZE);
const kd = D.excelLink.keys.rows.map(p => p[1]);
D.style.cellStyles = { [kd[1]]: { c2: { background: '#00B050' } } };
r = refresh(D, 'D1');
ok(!r.cmp.error && !r.cmp.changed, 'D1 relu sans modification : aucune actualisation');
const loc = U.clone(D); body(loc).find(x => x.rowKey === kd[0]).cells.c2.value = 9;
ok(X.lockViolation(proj([D]), proj([loc])) === null, 'modification locale permise (A7 ciblé)');
r = refresh(loc, 'D1');
ok(!r.cmp.error && r.cmp.changed && r.cmp.sourceUnchanged && !r.cmp.positional, 'doublons + modification locale + source inchangée : actualisation autorisée (' + (r.cmp.summary || r.cmp.error) + ')');
ok(r.out && body(r.out.element).find(x => x.rowKey === kd[0]).cells.c2.value === fx.D1.obj.rows[0].cells[1].v && body(r.out.element).find(x => x.rowKey === kd[1]).cells.c2.value === fx.D1.obj.rows[1].cells[1].v, 'valeur Excel rétablie sur la bonne ligne');
ok(r.out && r.out.element.style.cellStyles[kd[1]].c2.background === '#00B050', 'style conservé sur sa ligne');
const srt = TS.plan(D, 'desc', 'c2').element;   // doublons après tri (ordre visuel ≠ ordre Excel)
r = refresh(srt, 'D1');
ok(!r.cmp.error && r.cmp.sourceUnchanged && !r.cmp.positional, 'doublons après tri, source inchangée : correspondance démontrée par l’ordre Excel mémorisé');
ok(!r.out || body(r.out.element).every(x => x.cells.c2.value === fx.D1.obj.rows[kd.indexOf(x.rowKey)].cells[1].v), 'après tri : chaque valeur reste sur sa ligne Excel');
for (const [k, m] of [['D2', 'doublons échangés dans Excel'], ['D3', 'valeur source modifiée'], ['D4', 'ligne insérée']]) {
  r = refresh(loc, k);
  ok(!!r.cmp.error && /ambigu/.test(r.cmp.error), m + ' : refus explicite maintenu (' + (r.cmp.error || r.cmp.summary) + ')');
}
console.log(fails ? fails + ' ECHEC(S)' : 'TOUT OK');
process.exit(fails ? 1 : 0);
