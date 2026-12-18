/* P12-35 C1 / C2 : origine financière commune et ordre chronologique. Oracles écrits à la main (croissances relatives), indépendants du code. */
const assert = require('node:assert/strict');
global.window = global;
for (const name of ['contrats', 'table-data', 'element-ops', 'axis-x', 'chart-render', 'synthetic-benchmarks']) require('../static/js/atelier/' + name);
const { syntheticBenchmarks: B, utils: U, workspace } = DeckMaker;
const CH = workspace.charts, add = workspace.ops07.addSeries;
const near = (a, e, m) => assert(a !== null && Math.abs(a - e) < 1e-8, `${m || ''} obtenu ${a}, attendu ${e}`);
const failures = [];
const test = (name, fn) => { try { fn(); console.log('PASS ' + name); } catch (e) { failures.push(name); console.log('FAIL ' + name + ' : ' + e.message.split('\n')[0]); } };

const PERCENT = { kind: 'percent', percentBasis: 'fraction', decimals: 2, currency: null };
const POINTS = { kind: 'percent', decimals: 2, currency: null };
const NUMBER = { kind: 'number', decimals: 1, currency: null };
const FUND = [['2023-03-31', 0], ['2024-03-29', .05], ['2025-03-31', .07], ['2026-03-31', .15]];
const INDEX = [['2023-06-30', 0], ['2024-03-29', .02], ['2025-03-31', .06], ['2026-03-31', .09]];
const CFG = { type: 'annual-target', id: 'm1', name: 'Objectif', rate: 4, method: 'linear', frequency: 'source',
  rule: { kind: 'fixed', date: '2023-03-31', reference: '2026-03-31' } };
function chart(format, ...lists) {
  let e = U.createElement('chart');
  while (e.content.series.length < lists.length) e = add(e).replace;
  e.content.series.forEach((s, i) => { s.label = 'S' + (i + 1); s.cachedPoints = lists[i].map(([x, y]) => ({ x, y })); });
  e.style.axisY.format = format;
  return e;
}
const keys = e => e.content.series.filter(s => !s.synthetic).map(s => s.seriesKey);
const both = (e, v) => ({ natures: Object.fromEntries(keys(e).map(k => [k, v])) });
const shown = e => CH.rebased(e.content, e.style).content.series.map(s => s.cachedPoints);
const at = (points, x) => points.find(p => p.x === x).y;

test('C1 fractions : (1+R)/(1+R0)-1 pour les deux séries, 0 au départ commun', () => {
  const e = chart(PERCENT, FUND, INDEX), raw = JSON.stringify(e.content.series.map(s => s.cachedPoints));
  const out = B.configure(e, null, CFG, false, add, '2026-07-01', both(e, 'cumulative'));
  const [f, i, b] = shown(out);
  for (const s of [f, i, b]) { assert.equal(s[0].x, '2024-03-29'); assert.equal(s[0].y, 0); }
  near(at(f, '2026-03-31'), 1.15 / 1.05 - 1); near(at(i, '2026-03-31'), 1.09 / 1.02 - 1); near(at(b, '2026-03-31'), .04 * (2 + 2 / 365));
  assert(Math.abs(at(f, '2026-03-31') - .10) > .004, 'une soustraction donnerait 10 %');
  assert.equal(JSON.stringify(out.content.series.slice(0, 2).map(s => s.cachedPoints)), raw, 'données sources intactes');
});
test('C1 points de pourcentage et performances négatives', () => {
  const e = chart(POINTS, [['2023-03-31', 0], ['2024-03-29', -20], ['2026-03-31', 4]], [['2024-03-29', -5], ['2026-03-31', -24]]);
  const [a, c] = shown(B.configure(e, null, CFG, false, add, '2026-07-01', both(e, 'cumulative')));
  near(at(a, '2026-03-31'), 30); near(at(c, '2026-03-31'), -20); assert.equal(a[0].y, 0);
});
test('C1 base 100 sur des niveaux : toutes à 100 au départ commun', () => {
  const e = chart(NUMBER, [['2023-03-31', 80], ['2024-03-29', 160], ['2026-03-31', 200]], [['2024-03-29', 50], ['2026-03-31', 45]]);
  const s = shown(B.configure(e, null, CFG, false, add, '2026-07-01', { natures: {}, base100: true }));
  s.forEach(p => { assert.equal(p[0].x, '2024-03-29'); assert.equal(p[0].y, 100); });
  near(at(s[0], '2026-03-31'), 125); near(at(s[1], '2026-03-31'), 90); near(at(s[2], '2026-03-31'), 100 + 4 * (2 + 2 / 365));
});
test('C1 base 100 sur des performances cumulées confirmées', () => {
  const e = chart(PERCENT, FUND, INDEX);
  const [f] = shown(B.configure(e, null, CFG, false, add, '2026-07-01', Object.assign(both(e, 'cumulative'), { base100: true })));
  assert.equal(f[0].y, 100); near(at(f, '2026-03-31'), 100 * 1.15 / 1.05);
});
test('C1 nature non confirmée refusée ; autre pourcentage jamais recalé', () => {
  const e = chart(PERCENT, FUND);
  assert.throws(() => B.configure(e, null, CFG, false, add, '2026-07-01'), /performance cumulée/);
  const [f] = shown(B.configure(e, null, Object.assign({}, CFG, { rule: { kind: 'fixed', date: '2024-01-01', reference: '2026-03-31' } }), false, add, '2026-07-01', both(e, 'other')));
  assert.deepEqual(f.map(p => p.y), [0, .05, .07, .15]);
});
test('C1 niveaux sur leur axe : jamais traités comme une performance', () => {
  const e = chart(NUMBER, [['2023-03-31', 80], ['2024-03-29', 160], ['2026-03-31', 200]]);
  assert.deepEqual(shown(B.configure(e, null, CFG, false, add, '2026-07-01'))[0].map(p => p.y), [80, 160, 200]);
});
test('C1 plusieurs benchmarks : un seul départ, le linéaire repart de 0', () => {
  const e = chart(PERCENT, FUND), one = B.configure(e, null, CFG, false, add, '2026-07-01', both(e, 'cumulative'));
  const two = B.configure(one, null, Object.assign({}, CFG, { id: 'm2', name: 'Autre', rule: { kind: 'fixed', date: '2025-01-01', reference: '2026-03-31' } }), false, add, '2026-07-01');
  const s = shown(two);
  s.forEach(p => { assert.equal(p[0].x, '2025-03-31'); assert.equal(p[0].y, 0); });
  near(s[1].at(-1).y, .04); near(s[0].at(-1).y, 1.15 / 1.07 - 1);
});
test('C1 base à -100 % refusée', () => {
  const e = chart(POINTS, [['2024-03-29', -100], ['2026-03-31', 0]]);
  assert.throws(() => B.configure(e, null, CFG, false, add, '2026-07-01', both(e, 'cumulative')), /inexploitable/);
});
test('C1 période variable : départ déplacé à chaque actualisation, sans dérive ni modification des sources', () => {
  const days = Array.from({ length: 40 }, (_, k) => new Date(Date.UTC(2023, k, 15)).toISOString().slice(0, 10)), lv = k => 100 * 1.01 ** k;
  const e = chart(NUMBER, days.map((d, k) => [d, lv(k)]));
  const out = B.configure(e, null, Object.assign({}, CFG, { rule: { kind: 'offset', n: 1, unit: 'years' } }), false, add, '2025-01-15', { natures: {}, base100: true });
  const raw = JSON.stringify(out.content.series[0]);
  for (const [anchor, first] of [['2025-01-15', 12], ['2025-06-15', 17], ['2025-06-15', 17], ['2026-04-15', 27]]) {
    B.materialize(out, anchor);
    const [f, b] = shown(out);
    assert.equal(f[0].x, days[first]); assert.equal(f[0].y, 100); assert.equal(b[0].y, 100); near(f.at(-1).y, 100 * 1.01 ** (f.length - 1));
  }
  assert.equal(JSON.stringify(out.content.series[0]), raw);
});
test('C2 axe par observation : ordre chronologique, valeurs associées à leur date', () => {
  for (const scale of [undefined, 'index', 'time']) {
    const e = chart(PERCENT, FUND, INDEX);
    if (scale) e.style.axisX.timeScale = scale;
    const M = CH.xyModel(e.content, e.content.series, e.style);
    assert.deepEqual(M.cats, ['2023-03-31', '2023-06-30', '2024-03-29', '2025-03-31', '2026-03-31'], 'échelle ' + scale);
  }
});
test('C2 catégories textuelles : ordre volontaire conservé', () => {
  const e = chart(NUMBER, [['Zeta', 1], ['Alpha', 2]], [['Beta', 3], ['Zeta', 4]]);
  e.content.xKind = 'category';
  assert.deepEqual(CH.xyModel(e.content, e.content.series, e.style).cats, ['Zeta', 'Alpha', 'Beta']);
});
test('C3 libellé : taux et convention', () => {
  assert.equal(B.rateText({ rate: 4, method: 'linear' }), '4 % par an · Linéaire simple');
  assert.equal(B.rateText({ rate: -2.5, method: 'compound' }), '-2,5 % par an · Capitalisée');
});
console.log(failures.length ? failures.length + ' échec(s)' : 'P12-35 C1/C2 : tout est conforme');
process.exit(failures.length ? 1 : 0);
