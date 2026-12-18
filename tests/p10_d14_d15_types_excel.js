// P10-18 D14 / D15 : transitions de type Excel (date / texte / nombre / vide), détection à valeur affichée identique, cohérence de
// l'aperçu (expectedOrder), formats résiduels. Sorties RÉELLES du lecteur Excel, modèle JavaScript réel, sans navigateur.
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
const sort = (e, d) => { const p = TS.plan(e, d, 'c2'); return p.ok ? lab(p.element) : 'REFUS ' + p.message; };
const cmp = (e, v) => X.compare(e, e.excelLink, fx[v].obj);
const go = (e, v) => { const c = cmp(e, v); return c.error ? { error: c.error } : { cmp: c, out: X.apply(e, fx[v].obj, c, { sha256: fx[v].sha }, SIZE) }; };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const valid = (e, m) => { const r = U.validateProject(proj([e])); ok(r.ok, m + (r.ok ? '' : ' ' + r.errors.slice(0, 3).join(' | ')));  };

/* ---- D14 : date → nombre → date ---- */
let T = X.build(fx.DATES.obj, meta('DATES'), SIZE);
const kB = key(T, 'B');
T.style.cellStyles = Object.assign({}, T.style.cellStyles, { [kB]: Object.assign({}, (T.style.cellStyles || {})[kB], { c2: { color: '#7030A0', bold: true } }) });   // style manuel
ok(kind(T, 'B') === 'date', 'import : date');
let s1 = go(T, 'NOMBRE'); ok(!s1.error && kind(s1.out.element, 'B') === 'number', 'date → nombre : format number (' + (s1.error || '') + ')');
ok(s1.out.element.style.cellStyles[kB].c2.color === '#7030A0' && s1.out.element.style.cellStyles[kB].c2.bold === true, 'date → nombre : couleur et gras conservés');
let s2 = go(s1.out.element, 'DATES'); ok(!s2.error, 'nombre → date : actualisation acceptée (' + (s2.error || '') + ')');
const D2 = s2.out.element;
ok(kind(D2, 'B') === 'date', 'D14 : retour à la date : format effectif date (' + kind(D2, 'B') + ')');
ok(D2.style.cellStyles[kB].c2.color === '#7030A0' && D2.style.cellStyles[kB].c2.bold === true && !D2.style.cellStyles[kB].c2.format, 'D14 : style manuel conservé, aucun format résiduel');
ok(same(sort(D2, 'asc'), ['A', 'B', 'C']) && !/REFUS/.test(sort(D2, 'desc')), 'D14 : tri chronologique de nouveau accepté : ' + sort(D2, 'asc'));
valid(D2, 'D14 : tableau valide');
// formats résiduels percent / currency / bps (posés sur la cellule) retirés quand la cellule redevient une date
for (const f of [{ kind: 'percent', decimals: 1, currency: null }, { kind: 'currency', decimals: 2, currency: 'EUR' }, { kind: 'bps', decimals: 0, currency: null }, { kind: 'text', decimals: 0, currency: null }]) {
  const R = U.clone(T); R.style.cellStyles[kB].c2.format = f;
  const r = go(R, 'DATES');
  ok(!r.error && kind(r.out.element, 'B') === 'date' && r.out.element.style.cellStyles[kB].c2.color === '#7030A0', 'format résiduel ' + f.kind + ' retiré, style conservé (' + (r.error || '') + ')');
}
// nombre → nombre : format numérique compatible conservé
const N = X.build(fx.NOMBRES.obj, meta('NOMBRES'), SIZE); const kN = key(N, 'B');
N.style.cellStyles = Object.assign({}, N.style.cellStyles, { [kN]: { c2: { format: { kind: 'number', decimals: 3, currency: null } } } });
const nn = go(N, 'NOMBRES'); ok(!nn.error && !nn.cmp.changed, 'nombre inchangé avec format personnalisé : aucune modification (' + (nn.error || nn.cmp.summary) + ')');
// autres transitions : date → vide → date, texte → date → texte, nombre → date → nombre
let v1 = go(T, 'VIDE'); ok(!v1.error && /REFUS|vide|^[A-C]/.test(sort(v1.out.element, 'asc')), 'date → vide : actualisation acceptée');
let v2 = go(v1.out.element, 'DATES'); ok(!v2.error && kind(v2.out.element, 'B') === 'date' && same(sort(v2.out.element, 'asc'), ['A', 'B', 'C']), 'vide → date : chronologique');
let t1 = X.build(fx.CODES.obj, meta('CODES'), SIZE);
ok(kind(t1, 'B') === 'text' && same(sort(t1, 'asc'), ['B', 'C', 'A']), 'texte : alphabétique d\'origine (01/02, 01/03, 31/01)');
let t2 = go(t1, 'DATES'); ok(!t2.error && kind(t2.out.element, 'B') === 'date', 'texte → date : type date');
let t3 = go(t2.out.element, 'CODES'); ok(!t3.error && kind(t3.out.element, 'B') === 'text', 'date → texte : retour au texte (' + (t3.error || '') + ')');
let n1 = go(N, 'DATES'); ok(!n1.error, 'nombre → date accepté (' + (n1.error || '') + ')');
let n2 = n1.error ? {} : go(n1.out.element, 'NOMBRES'); ok(!n2.error && kind(n2.out.element, 'B') === 'number', 'date → nombre : nombre');

/* ---- D15 cas A : date → texte, affichage identique, tri automatique actif ---- */
const A0 = TS.planAuto(T, { columnKey: 'c2', direction: 'asc' }).element;
const cA = cmp(A0, 'TXT');
ok(!cA.error && cA.changed && cA.typeChanges.length === 1, 'A : compare détecte le changement de type à valeur identique (' + (cA.error || cA.summary) + ')');
ok(/type/.test(cA.summary) && cA.sortIssue && /mélange/.test(cA.sortIssue), 'A : aperçu annonce un tri inexécutable : ' + cA.sortIssue);
const rA = go(A0, 'TXT'); const AA = rA.out.element;
ok(kind(AA, 'B') === 'text' && kind(AA, 'A') === 'date', 'A : appliqué : B texte, A date');
ok(same(lab(AA), ['A', 'B', 'C']) && TS.autoRule(AA), 'A : ordre Excel, règle de tri conservée');
ok(rA.out.notes.some(n => /Tri automatique non appliqué/.test(n)), 'A : avertissement explicite (' + rA.out.notes.join(' | ') + ')');
ok(!cmp(AA, 'TXT').changed, 'A : relecture identique : aucun changement');

/* ---- D15 cas B : texte → date, affichage identique ---- */
const cB = cmp(t1, 'DATES');
ok(cB.changed && cB.typeChanges.length === 3 && !cB.values.length, 'B : changement détecté sans différence de valeur (' + cB.summary + ')');
const B1 = TS.planAuto(t1, { columnKey: 'c2', direction: 'desc' }).element;
ok(same(lab(B1), ['A', 'C', 'B']), 'B : tri automatique textuel initial (décroissant alphabétique)');
const BB = go(B1, 'DATES').out.element;
ok(kind(BB, 'A') === 'date' && same(lab(BB), ['C', 'B', 'A']) && !cmp(BB, 'DATES').changed, 'B : dates, chronologique décroissant, relecture sans changement');

/* ---- D15 cas C : date → mixte → refus → date ---- */
const C1 = go(A0, 'NOMBRE').out.element;
ok(/REFUS/.test(sort(C1, 'asc')), 'C : mixte : tri manuel refusé');
const cC = cmp(C1, 'DATES');
ok(cC.changed && !cC.sortIssue && /type/.test(cC.summary), 'C : retour aux dates : aperçu annonce un tri applicable (' + cC.summary + ' / ' + cC.sortIssue + ')');
const C2 = go(C1, 'DATES').out.element;
ok(same(lab(C2), ['A', 'B', 'C']) && kind(C2, 'B') === 'date' && !cmp(C2, 'DATES').changed, 'C : chronologique rétabli');

/* ---- D15 cas D : source identique après chaque correction : aucun faux changement ---- */
for (const [e, v, m] of [[D2, 'DATES', 'D14'], [AA, 'TXT', 'A'], [BB, 'DATES', 'B'], [C2, 'DATES', 'C'], [T, 'DATES', 'import']]) {
  const c = cmp(e, v); ok(!c.error && !c.changed && (c.typeChanges || []).length === 0 && (m === 'A' ? !!c.sortIssue : !c.sortIssue), 'D : ' + m + ' : relecture identique, aucun faux changement (' + (c.summary || c.error) + ')');
}
const idem = go(T, 'DATES'); ok(!idem.cmp || !idem.cmp.changed, 'D : import non modifié : aucune modification');
/* ---- E : ancien import (avant D10/D13 : colonne texte, aucun format de cellule), en-tête fixe conservé ---- */
const old = U.clone(T); old.style.columnStyles.c2.format = { kind: 'text', decimals: 0, currency: null }; delete old.style.cellStyles;
const co = cmp(old, 'DATES'); ok(co.changed && co.typeChanges.length === 3, 'E : ancien import détecté (' + co.summary + ')');
const OO = go(old, 'DATES').out.element;
ok(kind(OO, 'A') === 'date' && OO.content.rows[0].rowKey === head(OO) && same(sort(OO, 'asc'), ['A', 'B', 'C']), 'E : dates typées, en-tête Excel fixe, chronologique');
ok(same(OO.excelLink.keys.rows.map(p => p[1]), T.excelLink.keys.rows.map(p => p[1])), 'E : identités Excel conservées');
console.log(fails ? fails + ' ECHEC(S)' : 'TOUT OK');
process.exit(fails ? 1 : 0);
