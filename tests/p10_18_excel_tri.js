// P10-18 (arbitrage 2C) : tableau relié à Excel — valeur modifiée localement, actualisation qui la remplace, styles
// conservés, tri automatique réappliqué (croissant, décroissant, aucun), règle inexécutable signalée. Sorties RÉELLES du
// lecteur Excel (classeurs synthétiques v1, v2, v3), exécution sans navigateur.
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
const meta = v => ({ name: 'Perf', source: fx[v].source, sha256: fx[v].sha });
const [t1] = fx[1].objs, [t2] = fx[2].objs, [t3] = fx[3].objs;
const body = e => e.content.rows.filter(r => r.rowKey !== e.excelLink.keys.headerRow);
const label = (e, r) => r.cells[e.content.columns[0].columnKey].value;
const keyOf = (e, lb) => e.excelLink.keys.rows.find(p => p[0] === lb)[1];
const monotone = (vals, dir) => vals.every((v, i) => i === 0 || (dir === 'desc' ? vals[i - 1] >= v : vals[i - 1] <= v));

let T = X.build(t1, meta(1), SIZE);
const kA = keyOf(T, 'Fonds A');
// 1. modification locale (jour 1) + couleur personnalisée : permises par A7 (P10), contrat valide
const edited = U.clone(T), rowA = edited.content.rows.find(r => r.rowKey === kA);
const before = rowA.cells.c2.value; rowA.cells.c2.value = 5;
edited.style.cellStyles = edited.style.cellStyles || {}; edited.style.cellStyles[kA] = Object.assign({}, edited.style.cellStyles[kA], { c2: { background: '#7030A0' } });
ok(X.lockViolation(proj([T]), proj([edited])) === null, 'valeur modifiee localement et couleur : acceptees (A7 cible)');
valid(proj([edited]), 'tableau modifie valide');
// 2. tri manuel croissant sur c2 : ligne d'en-tete Excel fixe, lignes completes, liaison et cles intactes
const sorted = TS.plan(edited, 'asc', 'c2');
ok(sorted.ok && sorted.changed, 'tri manuel accepte ' + (sorted.message || ''));
const S = sorted.element;
ok(S.content.rows[0].rowKey === S.excelLink.keys.headerRow, 'en-tete Excel reste en premiere ligne');
ok(monotone(body(S).map(r => r.cells.c2.value).filter(v => typeof v === 'number'), 'asc'), 'colonne c2 croissante');
ok(JSON.stringify(S.excelLink) === JSON.stringify(edited.excelLink), 'excelLink (cles, echelles, signature) inchange par le tri');
ok(X.lockViolation(proj([edited]), proj([S])) === null, 'tri accepte par A7');
valid(proj([S]), 'tableau trie valide (content.sort)');
// 3. sans tri automatique : actualisation v2 = valeurs Excel ET ordre Excel ; style conserve ; base de l'annulation remise
let cmp = X.compare(S, S.excelLink, t2);
ok(!cmp.error, 'comparaison v2 : ' + (cmp.summary || cmp.error));
let A = X.apply(S, t2, cmp, { sha256: fx[2].sha }, SIZE).element;
const rA = A.content.rows.find(r => r.rowKey === kA);
ok(rA.cells.c2.value !== 5 && rA.cells.c2.value === t2.rows.find(r => r.label === 'Fonds A').cells[1].v, 'valeur locale remplacee par la valeur Excel (' + before + ' -> 5 -> ' + rA.cells.c2.value + ')');
ok(A.style.cellStyles[kA].c2.background === '#7030A0', 'couleur personnalisee conservee apres actualisation');
ok(body(A).map(r => label(A, r)).join() === t2.rows.map(r => r.label).join(), 'aucun tri automatique : ordre fourni par Excel');
ok(!A.content.sort, 'ordre Excel = nouvelle base (metadonnee de tri retiree)');
valid(proj([A]), 'tableau actualise valide');
// 4. tri automatique decroissant (persistant) : reapplique apres actualisation v3 (ordre et valeurs changes dans Excel)
const auto = TS.setAuto(A, { columnKey: 'c2', direction: 'desc' });
ok(auto.ok && TS.autoRule(auto.element).direction === 'desc', 'regle de tri automatique enregistree');
valid(proj([auto.element]), 'regle de tri automatique valide (contrat)');
cmp = X.compare(auto.element, auto.element.excelLink, t3);
ok(!cmp.error, 'comparaison v3 : ' + (cmp.summary || cmp.error));
let B = X.apply(auto.element, t3, cmp, { sha256: fx[3].sha }, SIZE).element;
const vals = body(B).map(r => r.cells.c2.value);
ok(monotone(vals.filter(v => typeof v === 'number'), 'desc'), 'v3 : lignes triees par c2 decroissant apres actualisation (' + vals.join(', ') + ')');
ok(B.content.rows[0].rowKey === B.excelLink.keys.headerRow, 'v3 : en-tete Excel en tete');
ok(body(B).every(r => t3.rows.find(x => x.label === label(B, r)).cells[1].v === r.cells.c2.value), 'v3 : chaque valeur sur la ligne de son libelle (aucun transfert entre lignes)');
ok(B.excelLink.keys.rows.every(p => B.content.rows.some(r => r.rowKey === p[1] && label(B, r) === p[0])), 'v3 : identites Excel (libelle -> rowKey) coherentes');
ok(TS.autoRule(B) && Array.isArray(B.content.sort.originalOrder), 'v3 : regle conservee, ordre Excel memorise pour Annuler le tri');
const restored = TS.plan(B, 'restore', null);
ok(restored.ok && body(restored.element).map(r => label(B, r)).join() === t3.rows.map(r => r.label).join(), 'Annuler le tri apres actualisation : ordre Excel');
valid(proj([B]), 'tableau v3 trie valide');
const again = X.compare(B, B.excelLink, t3);
ok(!again.error && !again.changed, 'tri automatique actif : aucune actualisation necessaire de nouveau (' + (again.summary || again.error) + ')');
// 5. tri automatique croissant
const asc = X.apply(TS.setAuto(A, { columnKey: 'c2', direction: 'asc' }).element, t3, X.compare(A, A.excelLink, t3), { sha256: fx[3].sha }, SIZE).element;
ok(monotone(body(asc).map(r => r.cells.c2.value).filter(v => typeof v === 'number'), 'asc'), 'tri automatique croissant reapplique');
// 6. regle inexecutable (colonne absente apres actualisation) : donnees appliquees, ordre Excel, tri signale
const bad = TS.setAuto(A, { columnKey: 'c2', direction: 'desc' }).element; bad.content.sort.auto.columnKey = 'zz';
const rbad = X.apply(bad, t3, X.compare(bad, bad.excelLink, t3), { sha256: fx[3].sha }, SIZE);
ok(rbad.notes.some(n => /tri automatique non appliqu/i.test(n)) && body(rbad.element).map(r => label(rbad.element, r)).join() === t3.rows.map(r => r.label).join(), 'regle inexecutable : actualisation conservee, tri non applique et signale');
console.log(fails ? fails + ' ECHEC(S)' : 'TOUT OK');
process.exit(fails ? 1 : 0);
