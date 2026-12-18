/* P12-33 : Cadre fixe, moteur RÉEL sous Node (table-structure.js, table-render.js, excel-automation.js, contrats.js) : contrat
   fixedFrame, invariant du cadre, proportions, absence de dérive, refus sous 5 pt, mode normal. Écrit les projets de contrat (stdout). */
'use strict';
const assert = require('node:assert'), path = require('node:path');
global.window = global; global.DeckMaker = {};
for (const n of ['contrats.js', 'element-ops.js', 'table-render.js', 'table-structure.js', 'excel-automation.js']) require(path.join(__dirname, '../static/js/atelier', n));
const X = DeckMaker.excelAutomation, S = DeckMaker.workspace.tableStructure, T = DeckMaker.workspace.tables, U = DeckMaker.utils, SIZE = { widthPt: 960, heightPt: 540 };
let n = 0;
const objet = (nl, nc, d = 0) => ({ type: 'table', objectType: 'table', name: 'T', sheet: 'F', scope: null, signature: 's' + (++n), warnings: [],
  columns: [...Array(nc)].map((_, c) => ({ scale: 'none', id: String(c + 1), header: c ? 'Col ' + c : 'Fonds', widthPt: 75 })),
  headerCells: [...Array(nc)].map((_, c) => ({ k: 's', v: c ? 'Col ' + c : 'Fonds' })), headerHeightPt: 18,
  rows: [...Array(nl)].map((_, r) => ({ label: 'Fonds ' + (r + 1), heightPt: 18, cells: [...Array(nc)].map((_, c) => c ? { k: 'n', v: 10 * r + c + d, st: {} } : { k: 's', v: 'Fonds ' + (r + 1) }) })) });
const neuf = () => { const e = X.build(objet(5, 5), { name: 'T', source: { root: 'R', path: 'a.xlsx' }, sha256: '0'.repeat(64) }, SIZE); return e; };
const hauteurs = e => e.content.rows.map(r => e.style.rowStyles[r.rowKey].heightPt);
const maj = (e, o) => { const c = X.compare(e, e.excelLink, o, { size: SIZE }); if (c.error) return { refus: c.error }; return X.apply(e, o, c, { sha256: '1'.repeat(64) }, SIZE).element; };
const remplit = e => { const s = hauteurs(e).reduce((a, b) => a + b, 0), cadre = e.layout.height * 540 - T.frameBorderInsetPt(e); assert(s <= cadre + 1e-6 && s > cadre - .1, s + ' / ' + cadre); };

// --- 200 actualisations de structure variable : cadre strict, données complètes, retour sans dérive
let e = S.setRowHeights(neuf(), ['r2'], 40, 540).element; e.fixedFrame = true;
const cadre = JSON.stringify(e.layout), depart = hauteurs(e);
for (let i = 0; i < 200; i += 1) {
  const nl = [10, 3, 7, 5][i % 4], nc = [5, 8, 3, 5][i % 4];
  const o = objet(nl, nc, i); e = maj(e, o);
  assert(!e.refus, e.refus); assert.strictEqual(JSON.stringify(e.layout), cadre);
  assert.strictEqual(e.content.rows.length, nl + 1); assert.strictEqual(e.content.columns.length, nc);
  assert.strictEqual(Number(e.content.rows[nl].cells[e.content.columns[nc - 1].columnKey].value), 10 * (nl - 1) + nc - 1 + i);
  remplit(e);
}
hauteurs(e).forEach((h, i) => assert(Math.abs(h - depart[i]) < .05, 'dérive ' + hauteurs(e) + ' / ' + depart));
Object.values(e.style.columnStyles).forEach(c => assert(Math.abs(c.widthRatio - .2) < .002, JSON.stringify(e.style.columnStyles)));

// --- proportionnel : plus de lignes = hauteurs réduites, moins de lignes = augmentées
let f = neuf(); f.fixedFrame = true; const h0 = hauteurs(f)[0];
assert(hauteurs(maj(f, objet(10, 5)))[0] < h0 && hauteurs(maj(f, objet(2, 5)))[0] > h0);
// --- refus sous 5 pt : rien n'est modifié, message explicite ; police déjà choisie plus petite : admise
const avant = JSON.stringify(f), r = maj(f, objet(40, 5));
assert(/Cadre fixe/.test(r.refus) && /5 pt/.test(r.refus) && /NON appliquées/.test(r.refus)); assert.strictEqual(JSON.stringify(f), avant);
const petit = neuf(); petit.fixedFrame = true; petit.style.fontSizePt = 4; assert(!maj(petit, objet(6, 5, 1)).refus);
// --- insertion / suppression manuelles, hauteur choisie, entrées jamais mutées
const ins = S.insert(f, 'row', 2, { slideWidthPt: 960, slideHeightPt: 540 }).element, sup = S.remove(ins, 'row', 2, true, 540).element;
[ins, sup, S.insert(f, 'column', 1, { slideWidthPt: 960, slideHeightPt: 540 }).element, S.setRowHeights(f, ['r3'], 40, 540).element].forEach(x => { assert.deepStrictEqual(x.layout, f.layout); remplit(x); });
assert.strictEqual(S.setRowHeights(f, ['r3'], 40, 540).element.style.rowStyles.r3.heightPt, 40);
assert.strictEqual(S.setRowHeights(f, ['r3'], 300, 540).ok, false); assert.strictEqual(JSON.stringify(f), avant);
// --- hauteur choisie qui compresse les autres lignes : jamais défaite par une actualisation de valeurs ni par l'enregistrement
const choisi = S.setRowHeights(f, ['r3'], 40, 540).element;
assert.strictEqual(S.fitContentChange(f, choisi, 540), choisi); assert.strictEqual(S.growthRefusal(), null);
assert.deepStrictEqual(hauteurs(maj(maj(choisi, objet(5, 5, 3)), objet(5, 5, 4))), hauteurs(choisi));
// --- une seule hauteur imposée, autres lignes automatiques : réduite par les ajouts, retrouvée après les suppressions (aucune dérive)
let m = neuf(); m = S.resizeFrame(m, Object.assign({}, m.layout, { height: 160 / 540 })); m.fixedFrame = true; Object.keys(m.style.rowStyles).forEach(k => { if (k !== 'r1') delete m.style.rowStyles[k].heightPt; });
m = S.setRowHeights(m, ['r1'], 30, 540).element; let q = m;
for (let i = 0; i < 5; i += 1) { const x = S.insert(q, 'row', 3, { slideWidthPt: 960, slideHeightPt: 540 }); assert(x.ok, x.message); q = x.element; assert.deepStrictEqual(q.layout, m.layout); }
assert(q.style.rowStyles.r1.heightPt < 30);
for (let i = 0; i < 5; i += 1) q = S.remove(q, 'row', 3, true, 540).element;
assert.strictEqual(q.style.rowStyles.r1.heightPt, 30); assert.strictEqual(q.style.rowStyles.r1.heightRefPt, undefined);
// --- lignes inégales toutes imposées : 5 insertions puis 5 suppressions, mêmes hauteurs
let z = S.setRowHeights(S.resizeFrame(f, Object.assign({}, f.layout, { height: 160 / 540 })), ['r2'], 50, 540).element; const z0 = hauteurs(z);
for (let i = 0; i < 5; i += 1) z = S.insert(z, 'row', 4, { slideWidthPt: 960, slideHeightPt: 540 }).element;
for (let i = 0; i < 5; i += 1) z = S.remove(z, 'row', 4, true, 540).element;
hauteurs(z).forEach((h, i) => assert(Math.abs(h - z0[i]) < .02, hauteurs(z) + ' / ' + z0));
// --- idempotent : rien à ajuster = même objet
const un = S.fitFixedFrame(f, ins, 540).element; assert.strictEqual(S.fitFixedFrame(f, un, 540).element, un);
// --- mode normal : structure suivie ; valeurs seules : cadre gardé
const g = neuf(), g10 = maj(g, objet(10, 5)); assert(g10.layout.height > g.layout.height && g10.fixedFrame === undefined);
const bas = S.resizeFrame(g, Object.assign({}, g.layout, { height: .111 })); assert.deepStrictEqual(maj(bas, objet(5, 5, 1)).layout, bas.layout);

// --- contrat : mêmes verdicts côté JavaScript (ici) et Python (test_p12_33_moteur.py)
const base = JSON.parse(require('node:fs').readFileSync(0, 'utf8')), cas = {};
for (const [nom, kind, v] of [['absent', 'table'], ['vrai', 'table', true], ['faux', 'table', false], ['nul', 'table', null], ['texte', 'table', 'oui'], ['nombre', 'table', 1], ['graphique', 'chart', true], ['texte_faux', 'text', false]]) {
  const p = JSON.parse(JSON.stringify(base)), el = p.slides.flatMap(s => s.elements).find(x => x.kind === kind);
  if (v !== undefined) el.fixedFrame = v;
  cas[nom] = { projet: p, erreurs: (U.validateProject(p).errors || []).filter(x => /fixedFrame/.test(x.message || x)).length };
}
// --- suppression sur une slide de 960 pt : les lignes remplissent le cadre seulement si la hauteur de slide est transmise (commande agent)
{ const H = 960; let t = S.setRowHeights(neuf(), ['r1', 'r2', 'r3', 'r4', 'r5'], 30, H).element; t.fixedFrame = true;
  const somme = x => x.content.rows.reduce((a, r) => a + ((x.style.rowStyles[r.rowKey] || {}).heightPt || 0), 0), cadre = t.layout.height * H;
  t = S.setRowHeights(t, t.content.rows.map(r => r.rowKey), 30, H).element;
  assert(somme(S.remove(t, 'row', 2, true, H).element) > cadre - 2);
  const src = require('node:fs').readFileSync(path.join(__dirname, '../static/js/atelier/workspace.js'), 'utf8');
  assert(!src.includes('T.remove(e, axis, index, !!confirmed);'), 'commande agent : hauteur de slide non transmise');
}
process.stdout.write(JSON.stringify(cas));
