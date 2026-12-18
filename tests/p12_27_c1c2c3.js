/* P12-27 C1/C2/C3 — discriminants (V278 : échec). Oracles écrits à la main. P12_27_STATIC : dossier JS testé. */
'use strict';
const assert = require('assert'), fs = require('fs'), path = require('path');
global.window = global;
const base = process.env.P12_27_STATIC || path.join(__dirname, '..', 'static', 'js', 'atelier');
require(path.join(base, 'contrats.js'));
require(path.join(base, 'element-ops.js'));
const DM = global.DeckMaker, O = DM.workspace.ops07, U = DM.utils;
let echecs = 0;
const cas = (nom, f) => { try { f(); console.log('PASS ' + nom); } catch (e) { echecs++; console.log('FAIL ' + nom + ' : ' + e.message.split('\n')[0]); } };
const nb = (kind, d, u, cur) => Object.assign({ kind, decimals: d, currency: cur || null }, u ? { displayUnit: u } : {});

function table() {   // c1 : colonne Nombre 2 déc. ; cellule r1c1 personnalisée M 4 déc. ; r2c1 héritée ; c2 : Texte
  const e = U.createElement('table');
  e.content.columns = [{ columnKey: 'c1', header: 'V' }, { columnKey: 'c2', header: 'T' }];
  e.content.rows = ['r1', 'r2'].map((k, i) => ({ rowKey: k, cells: { c1: { value: [16546914.03, 2000000][i], bindingId: null }, c2: { value: 'x', bindingId: null } } }));
  e.style.columnStyles = { c1: { align: 'right', widthRatio: null, format: nb('number', 2) }, c2: { align: 'left', widthRatio: null, format: nb('text', 0) } };
  e.style.cellStyles = { r1: { c1: { format: nb('number', 4, 'M') } } };
  e.bindings = [];
  return e;
}
const styleDe = r => r.value;
const fmt = (el, st, r, c) => O.cellFormat(Object.assign({}, el, { style: st }), r, c);

// C1 : unité demandée avec un format incompatible = refus atomique
const CIBLES = { cellule: [[], [{ row: 'r1', col: 'c1' }]], plage: [[], [{ row: 'r1', col: 'c1' }, { row: 'r2', col: 'c1' }]], colonne: [['c1'], []],
  colonnes: [['c1', 'c2'], []], mixte: [['c2'], [{ row: 'r1', col: 'c1' }]] };
for (const kind of ['percent', 'text', 'date', 'bps']) for (const unit of ['k', 'M', 'Md']) for (const [nom, [cols, cells]] of Object.entries(CIBLES)) {
  cas('C1 ' + kind + '+' + unit + ' ' + nom, () => {
    const el = table(), avant = JSON.stringify(el), r = O.setNumberFormat(el, cols, cells, { kind, displayUnit: unit });
    assert.strictEqual(r.ok, false, 'succès au lieu d’un refus');
    assert.strictEqual(JSON.stringify(el), avant);
  });
}
cas('C1 setColumnsFormat percent+M refusé', () => assert.strictEqual(O.setColumnsFormat(table(), ['c1'], { kind: 'percent', displayUnit: 'M' }).ok, false));
cas('C1 percent + x1 = simple passage en pourcentage', () => {
  const el = table(), r = O.setNumberFormat(el, [], [{ row: 'r1', col: 'c1' }], { kind: 'percent', displayUnit: 'x1' });
  assert.strictEqual(r.ok, true); assert.strictEqual(fmt(el, styleDe(r), 'r1', 'c1').kind, 'percent');
});
cas('C1 unité seule sur sélection mixte : seules les cellules compatibles', () => {
  const el = table(), r = O.setNumberFormat(el, [], [{ row: 'r2', col: 'c1' }, { row: 'r2', col: 'c2' }], { displayUnit: 'k' });
  assert.strictEqual(r.ok, true); assert.strictEqual(fmt(el, styleDe(r), 'r2', 'c1').displayUnit, 'k'); assert.strictEqual(fmt(el, styleDe(r), 'r2', 'c2').kind, 'text');
});

// C2 : Nombre <-> Devise sur colonne entière : unité et décimales propres conservées, valeurs intactes
cas('C2 Nombre -> Devise -> Nombre garde M et 4 décimales', () => {
  const el = table(), valeurs = JSON.stringify(el.content);
  let st = styleDe(O.setNumberFormat(el, ['c1'], [], { kind: 'currency' }));
  assert.deepStrictEqual(fmt(el, st, 'r1', 'c1'), nb('currency', 4, 'M', 'EUR'));
  assert.deepStrictEqual(fmt(el, st, 'r2', 'c1'), nb('currency', 2, null, 'EUR'));
  el.style = st; st = styleDe(O.setNumberFormat(el, ['c1'], [], { kind: 'number' }));
  const f = fmt(el, st, 'r1', 'c1');
  assert.strictEqual(f.kind, 'number'); assert.strictEqual(f.displayUnit, 'M'); assert.strictEqual(f.decimals, 4);
  assert.strictEqual(JSON.stringify(el.content), valeurs);
});
cas('C2 modification explicite appliquée aux cellules personnalisées', () => {
  const el = table(), st = styleDe(O.setNumberFormat(el, ['c1'], [], { kind: 'currency', decimals: 0, displayUnit: 'k' }));
  assert.deepStrictEqual(fmt(el, st, 'r1', 'c1'), nb('currency', 0, 'k', 'EUR'));
});
cas('C2 passage à un format incompatible : la cellule suit la colonne (historique)', () => {
  for (const kind of ['percent', 'text']) {
    const el = table(), st = styleDe(O.setNumberFormat(el, ['c1'], [], { kind }));
    assert.strictEqual(fmt(el, st, 'r1', 'c1').kind, kind); assert.ok(!fmt(el, st, 'r1', 'c1').displayUnit);
  }
});
cas('C2 percentRestore effacé au passage en Devise', () => {
  const el = table(); el.style.cellStyles.r1.c1.percentRestore = { format: nb('number', 2), source: 'column' };
  const st = styleDe(O.setNumberFormat(el, ['c1'], [], { kind: 'currency' }));
  assert.ok(!st.cellStyles.r1.c1.percentRestore); assert.strictEqual(st.cellStyles.r1.c1.format.displayUnit, 'M');
});

// C3 : texte d'édition relu exactement par le VRAI parseur de saisie (extrait de workspace.js)
const ws = fs.readFileSync(path.join(base, 'workspace.js'), 'utf8');
const bloc = nom => { const i = ws.indexOf('    function ' + nom + '('); return ws.slice(i, ws.indexOf('\n    }', i) + 6); };
const P = new Function(ws.match(/var NUMBER_INPUT = .*;/)[0] + bloc('parseNumberInput') + bloc('ambiguousNumber') + 'return { lire: parseNumberInput, ambigu: ambiguousNumber };')();
for (const v of [1e-21, -1e-21, 1.2345678901234567e-12, 5e-324, 1.7976931348623157e308, 1e21, -123456789012345680000, 0.1 + 0.2, 16546914.03, -16546914.03, 0, 1.234, -12.345, 100, 5e-7]) {
  cas('C3 aller-retour ' + v, () => {
    const t = U.rawNumberText(v);
    assert.ok(!/e/i.test(t), 'notation scientifique : ' + t);
    assert.strictEqual(P.ambigu(t), false, 'ambigu pour le parseur : ' + t);
    assert.strictEqual(P.lire(t), v, 'relu ' + P.lire(t) + ' depuis ' + t);
  });
}
// intégrité : la somme porte sur les valeurs brutes, pas sur les textes en M
cas('somme brute 18 546 914,03 affichée 18,55', () => {
  const s = Math.round((16546914.03 + 2000000) * 100) / 100;
  assert.strictEqual(s, 18546914.03); assert.strictEqual(U.formatNumber(s, nb('number', 2, 'M')), '18,55');
});
console.log(echecs + ' échec(s)'); process.exit(echecs ? 1 : 0);
