/* P12-12 — moteur pur de liaison graphique → tableau. Oracles écrits à la main (aucun recalcul par la même fonction). */
'use strict';
const assert = require('assert');
const path = require('path');
global.window = global;
const base = process.env.P12_12_STATIC || path.join(__dirname, '..', 'static', 'js', 'atelier');
require(path.join(base, 'contrats.js'));
require(path.join(base, 'table-chart-link.js'));
const DM = global.DeckMaker, L = DM.tableChartLink;
let n = 0;
const t = (nom, fn) => { fn(); n += 1; console.log('ok', nom); };

function table(rows, opts) {
  const o = opts || {};
  return { elementId: 'tb1', kind: 'table', style: Object.assign({ showHeader: true }, o.style || {}),
    content: { columns: [{ columnKey: 'cA', header: 'Jour' }, { columnKey: 'cB', header: 'DATA 1' }, { columnKey: 'cC', header: 'DATA 2' }],
      rows: rows.map((r, i) => ({ rowKey: 'r' + (i + 1), cells: { cA: (r[0] && typeof r[0] === 'object') ? r[0] : { value: r[0] }, cB: r[1], cC: r[2] } })) } };
}
const v = (x) => ({ value: x });
const data = () => table([['Lundi', v(12), v(15)], ['Mardi', v(15), v(15)], ['Mercredi', v(17), v(19)], ['Jeudi', v(20), v(23)], ['Vendredi', v(26), v(21)]]);
const all = { '@header': ['cA', 'cB', 'cC'], r1: ['cA', 'cB', 'cC'], r2: ['cA', 'cB', 'cC'], r3: ['cA', 'cB', 'cC'], r4: ['cA', 'cB', 'cC'], r5: ['cA', 'cB', 'cC'] };
const link = (extra) => Object.assign(L.defaultLink('tb1', JSON.parse(JSON.stringify(all)), { axisKey: 'cA', headerKey: '@header' }), extra || {});
const chart = (lk, type, xKind) => ({ elementId: 'ch1', kind: 'chart', bindings: [], tableLink: lk,
  content: { chartType: type || 'line', xKind: xKind || 'category', series: [] }, style: { seriesStyles: {} } });
const ptsOf = (s) => s.cachedPoints.map((p) => [p.x, p.y]);

t('POC : 2 séries en colonnes, abscisses = colonne A, noms = en-têtes', () => {
  const ch = chart(link()); const r = L.apply(ch, data());
  assert.strictEqual(r.model.error, '');
  assert.deepStrictEqual(ch.content.series.map((s) => [s.seriesKey, s.label]), [['s1', 'DATA 1'], ['s2', 'DATA 2']]);
  assert.deepStrictEqual(ptsOf(ch.content.series[0]), [['Lundi', 12], ['Mardi', 15], ['Mercredi', 17], ['Jeudi', 20], ['Vendredi', 26]]);
  assert.deepStrictEqual(ptsOf(ch.content.series[1]).map((p) => p[1]), [15, 15, 19, 23, 21]);
  assert.deepStrictEqual(Object.keys(ch.style.seriesStyles), ['s1', 's2']);
  assert.strictEqual(ch.bindings.length, 2);
});
t('idempotence : second passage sans changement, mêmes identités de liaison', () => {
  const ch = chart(link()); L.apply(ch, data());
  const snap = JSON.stringify(ch); const r = L.apply(ch, data());
  assert.strictEqual(r.changed, false); assert.strictEqual(JSON.stringify(ch), snap);
});
t('valeur modifiée dans le tableau → point mis à jour, styles et identités conservés', () => {
  const ch = chart(link()); L.apply(ch, data());
  ch.style.seriesStyles.s1.color = '#112233';
  const tb = data(); tb.content.rows[2].cells.cB = v(99);
  const r = L.apply(ch, tb);
  assert.strictEqual(r.changed, true);
  assert.strictEqual(ch.content.series[0].cachedPoints[2].y, 99);
  assert.strictEqual(ch.style.seriesStyles.s1.color, '#112233');
});
t('tri : l\'ordre des points suit l\'ordre du tableau, les clés restent', () => {
  const ch = chart(link()); L.apply(ch, data());
  const tb = data(); tb.content.rows.reverse();
  L.apply(ch, tb);
  assert.deepStrictEqual(ch.content.series[0].cachedPoints.map((p) => p.x), ['Vendredi', 'Jeudi', 'Mercredi', 'Mardi', 'Lundi']);
  assert.strictEqual(ch.content.series[0].seriesKey, 's1');
});
t('cellule vide, texte, booléen, formule en erreur → null, jamais 0', () => {
  const tb = data();
  tb.content.rows[0].cells.cB = { value: null };
  tb.content.rows[1].cells.cB = { value: 'n/a' };
  tb.content.rows[2].cells.cB = { value: true };
  tb.content.rows[3].cells.cB = { value: 20, formula: { expr: '=1/0', state: 'error' } };
  tb.content.rows[4].cells.cB = { value: 26, formula: { expr: '=A1', state: 'stale' } };
  const ch = chart(link()); const r = L.apply(ch, tb);
  assert.deepStrictEqual(ch.content.series[0].cachedPoints.map((p) => p.y), [null, null, null, null, null].map(() => null));
  assert.strictEqual(r.model.error, '', 'DATA 2 reste exploitable');
  assert.ok(r.model.warnings.some((w) => /erreur de formule/.test(w)));
  assert.ok(r.model.warnings.some((w) => /vide/.test(w)));
  assert.strictEqual(ch.tableLink.status.state, 'warning');
});
t('formule valide : le nombre calculé est lu, pas le texte', () => {
  const tb = data(); tb.content.rows[0].cells.cB = { value: 16546914.03, formula: { expr: '=A1', state: 'valid' } };
  tb.style.cellStyles = { r1: { cB: { format: { kind: 'number', decimals: 2, currency: null, displayUnit: 'M' } } } };
  const ch = chart(link()); L.apply(ch, tb);
  assert.strictEqual(ch.content.series[0].cachedPoints[0].y, 16546914.03);
});
t('série décochée : absente du graphique, style retiré', () => {
  const ch = chart(link({ seriesOff: ['cC'] })); L.apply(ch, data());
  assert.deepStrictEqual(ch.content.series.map((s) => s.seriesKey), ['s1']);
  assert.deepStrictEqual(Object.keys(ch.style.seriesStyles), ['s1']);
});
t('nom personnalisé et numéros automatiques', () => {
  const lk = link({ names: { cB: 'Taux 10 ans' }, axisKey: null });
  Object.keys(lk.cells).forEach((k) => { lk.cells[k] = ['cB', 'cC']; });
  const ch = chart(lk); L.apply(ch, data());
  assert.strictEqual(ch.content.series[0].label, 'Taux 10 ans');
  assert.deepStrictEqual(ch.content.series[0].cachedPoints.map((p) => p.x), ['1', '2', '3', '4', '5']);
});
t('colonne source supprimée : série rompue et vidée, jamais repointée', () => {
  const ch = chart(link()); L.apply(ch, data());
  const tb = data(); tb.content.columns = tb.content.columns.filter((c) => c.columnKey !== 'cC'); tb.content.rows.forEach((r) => delete r.cells.cC);
  const r = L.apply(ch, tb);
  assert.deepStrictEqual(ch.content.series[1].cachedPoints, []); assert.strictEqual(ch.content.series[1].seriesKey, 's2');
  assert.ok(r.model.issues.some((i) => i.code === 'source-deleted' && i.keys.indexOf('cC') !== -1));
  assert.strictEqual(ch.tableLink.status.state, 'broken');
  assert.strictEqual(ch.content.series.length, 2);
});
t('ligne supprimée : point retiré, autres points inchangés', () => {
  const ch = chart(link()); L.apply(ch, data());
  const tb = data(); tb.content.rows = tb.content.rows.filter((r) => r.rowKey !== 'r2');
  L.apply(ch, tb);
  assert.deepStrictEqual(ch.content.series[0].cachedPoints.map((p) => p.x), ['Lundi', 'Mercredi', 'Jeudi', 'Vendredi']);
});
t('ligne insérée : non incluse (sélection explicite)', () => {
  const ch = chart(link()); L.apply(ch, data());
  const tb = data(); tb.content.rows.push({ rowKey: 'r9', cells: { cA: v('Samedi'), cB: v(1), cC: v(2) } });
  L.apply(ch, tb);
  assert.strictEqual(ch.content.series[0].cachedPoints.length, 5);
});
t('abscisses invalides : indisponible, aucune donnée inventée ni conservée', () => {
  const tb = data(); tb.content.rows[1].cells.cA = v('');
  const ch = chart(link()); L.apply(ch, data());
  const r = L.apply(ch, tb);
  assert.ok(/abscisses/.test(r.model.error)); assert.deepStrictEqual(ch.content.series.map((s) => s.cachedPoints), [[], []]);
  assert.strictEqual(ch.tableLink.status.state, 'error');
});
t('unités différentes : avertissement, aucune conversion', () => {
  const tb = data(); tb.style.columnStyles = { cB: { format: { kind: 'percent', decimals: 1, currency: null, percentBasis: 'fraction' } }, cC: { format: { kind: 'currency', decimals: 2, currency: 'EUR' } } };
  const ch = chart(link()); const r = L.apply(ch, tb);
  assert.ok(r.model.warnings.some((w) => /Unités différentes/.test(w)));
  assert.strictEqual(ch.content.series[0].cachedPoints[0].y, 12);
});
t('orientation en lignes : séries = lignes, noms = colonne d\'en-têtes', () => {
  const tb = data();
  const lk = L.defaultLink('tb1', { r1: ['cA', 'cB', 'cC'], r2: ['cA', 'cB', 'cC'] }, { orientation: 'rows', headerKey: 'cA', axisKey: null });
  lk.headers = true;
  const ch = chart(lk); const r = L.apply(ch, tb);
  assert.deepStrictEqual(ch.content.series.map((s) => s.label), ['Lundi', 'Mardi']);
  assert.deepStrictEqual(ptsOf(ch.content.series[0]), [['1', 12], ['2', 15]]);
});
t('nuage XY : abscisses numériques, points sans valeur retirés', () => {
  const tb = table([[v(0.25), v(3.1), v(1)], [v(2), v(3.4), v(2)], [v(5), { value: null }, v(3)], [v(10), v(4.0), v(4)]]);
  const lk = L.defaultLink('tb1', { r1: ['cA', 'cB'], r2: ['cA', 'cB'], r3: ['cA', 'cB'], r4: ['cA', 'cB'], '@header': ['cA', 'cB'] }, { headerKey: '@header', axisKey: 'cA' });
  const ch = chart(lk, 'scatter', 'number'); const r = L.apply(ch, tb);
  assert.strictEqual(r.model.error, '');
  assert.deepStrictEqual(ptsOf(ch.content.series[0]), [[0.25, 3.1], [2, 3.4], [10, 4]]);
  assert.ok(ch.content.series[0].xSource && ch.content.series[0].xSource.bindingId);
});
t('secteurs : une série ≥ 0, sinon refus', () => {
  const lk = link({ seriesOff: ['cC'] });
  const ch = chart(lk, 'pie', 'category'); ch.style.sliceStyles = {}; const r = L.apply(ch, data());
  assert.strictEqual(r.model.error, '');
  assert.deepStrictEqual(ch.content.slices.map((s) => [s.sliceKey, s.label, s.value]), [['p1', 'Lundi', 12], ['p2', 'Mardi', 15], ['p3', 'Mercredi', 17], ['p4', 'Jeudi', 20], ['p5', 'Vendredi', 26]]);
  const tb = data(); tb.content.rows[0].cells.cB = v(-1);
  const ch2 = chart(link({ seriesOff: ['cC'] }), 'pie'); const r2 = L.apply(ch2, tb);
  assert.ok(/positives/.test(r2.model.error));
});
t('plusieurs graphiques sur un même tableau : indépendants', () => {
  const a = chart(link()), b = chart(link({ seriesOff: ['cB'] })); b.elementId = 'ch2';
  L.apply(a, data()); L.apply(b, data());
  assert.strictEqual(a.content.series.length, 2); assert.strictEqual(b.content.series.length, 1);
  assert.strictEqual(b.content.series[0].label, 'DATA 2');
});
t('tableau sur une slide MASQUÉE : le graphique d\'une autre slide suit ; déplacement du graphique conserve la liaison', () => {
  const tb = data(), ch = chart(link());
  const proj = { slides: [{ slideId: 's1', elements: [ch] }, { slideId: 's2', hidden: true, elements: [tb] }] };
  assert.strictEqual(L.normalizeProject(null, proj) > 0, true);
  assert.deepStrictEqual(ch.content.series[0].cachedPoints.map((p) => p.y), [12, 15, 17, 20, 26]);
  tb.content.rows[0].cells.cB = v(99);
  L.normalizeProject(null, proj);
  assert.strictEqual(ch.content.series[0].cachedPoints[0].y, 99);
  // Ctrl+X / Ctrl+V : le graphique change de slide, sa liaison (identité du tableau) n'est pas touchée
  proj.slides[0].elements = []; proj.slides[1].elements.push(ch);
  tb.content.rows[0].cells.cB = v(7);
  L.normalizeProject(null, proj);
  assert.strictEqual(ch.content.series[0].cachedPoints[0].y, 7);
  assert.deepStrictEqual(L.dependents(proj, 'tb1').map((d) => d.elementId), ['ch1']);
});
t('tableau supprimé : aucune valeur, état rompu, jamais repointé vers un autre tableau', () => {
  const tb = data(), other = data(); other.elementId = 'tb2'; other.content.rows[0].cells.cB = v(555);
  const ch = chart(link()); const proj = { slides: [{ slideId: 's1', elements: [tb, ch] }] };
  L.normalizeProject(null, proj);
  proj.slides[0].elements = [other, ch];
  L.normalizeProject(null, proj);
  assert.deepStrictEqual(ch.content.series.map((s) => s.cachedPoints), [[], []], 'ni 12, ni 555');
  assert.strictEqual(ch.tableLink.status.issues[0].code, 'table-deleted');
});
t('en-têtes choisis disparus : pas de première ligne prise en silence, noms automatiques + avertissement', () => {
  const lk = link({ headerKey: 'r9' });
  const ch = chart(lk); const r = L.apply(ch, data());
  assert.ok(r.model.warnings.some((w) => /en-têtes choisie n'existe plus/.test(w)));
  assert.deepStrictEqual(ch.content.series.map((s) => s.label), ['Série 1', 'Série 2']);
});
t('validateLink : clés inconnues et plages invalides refusées', () => {
  const errs = []; const push = (m) => errs.push(m);
  assert.strictEqual(L.validateLink(link(), push), true);
  assert.strictEqual(L.validateLink(Object.assign(link(), { extra: 1 }), push), false);
  assert.strictEqual(L.validateLink(Object.assign(link(), { orientation: 'diag' }), push), false);
  assert.strictEqual(L.validateLink(Object.assign(link(), { cells: {} }), push), false);
  assert.ok(errs.length >= 3);
});
/* --- contre-audit f387ce8 : C1 à C5 -------------------------------------------------------------------------------- */
const err = () => ({ value: 5, formula: { expr: '=1/0', state: 'error' } });
const ys = (ch) => ch.content.series.map((s) => s.cachedPoints.map((p) => p.y));
t('C1 : toutes les valeurs invalides → aucune ancienne valeur, styles et identités gardés, retour automatique', () => {
  const ch = chart(link()); L.apply(ch, data()); ch.style.seriesStyles.s1.color = '#112233';
  const ids = ch.content.series.map((s) => [s.seriesKey, s.bindingId]);
  const tb = data(); tb.content.rows.forEach((r) => { r.cells.cB = err(); r.cells.cC = err(); });
  L.apply(ch, tb);
  assert.deepStrictEqual(ys(ch), [[], []]);
  assert.ok(L.unavailable(ch)); assert.strictEqual(ch.tableLink.status.state, 'error');
  assert.strictEqual(ch.style.seriesStyles.s1.color, '#112233');
  L.apply(ch, data());
  assert.deepStrictEqual(ys(ch)[0], [12, 15, 17, 20, 26]); assert.strictEqual(L.unavailable(ch), null);
  assert.deepStrictEqual(ch.content.series.map((s) => [s.seriesKey, s.bindingId]), ids);
});
t('C1 : secteurs, toutes les valeurs invalides → parts sans valeur', () => {
  const ch = chart(link({ seriesOff: ['cC'] }), 'pie'); ch.style.sliceStyles = {}; L.apply(ch, data());
  const tb = data(); tb.content.rows.forEach((r) => { r.cells.cB = err(); });
  L.apply(ch, tb);
  assert.deepStrictEqual(ch.content.slices.map((s) => s.value), [null, null, null, null, null]); assert.ok(L.unavailable(ch));
});
t('C2 : abscisse à formule périmée ou en erreur (catégorie, date, nombre) → indisponible', () => {
  [['category', 'line', 'Lundi'], ['date', 'line', '2026-01-0'], ['number', 'scatter', 1]].forEach(([kind, type, base]) => {
    ['stale', 'error'].forEach((state) => {
      const x = (i) => kind === 'date' ? base + (i + 1) : kind === 'number' ? i + 1 : base + i;
      const tb = table([0, 1, 2, 3, 4].map((i) => [v(x(i)), v(i + 1), v(i + 2)]));
      const ch = chart(link(), type, kind); L.apply(ch, tb);
      if (kind === 'date') {
        const linked = L.buildChart(chart(link(), type), link(), tb, kind).chart;
        assert.strictEqual(linked.style.axisX.timeScale, 'index');
        const prior = JSON.stringify(linked.content);
        linked.style.axisX.timeScale = 'time';
        L.apply(linked, tb);
        assert.strictEqual(linked.style.axisX.timeScale, 'time');
        assert.strictEqual(JSON.stringify(linked.content), prior);
      }
      assert.strictEqual(L.unavailable(ch), null, kind);
      tb.content.rows[1].cells.cA = { value: x(1), formula: { expr: '=A1', state } };
      const r = L.apply(ch, tb);
      assert.ok(/abscisse/.test(r.model.error), kind + state);
      assert.deepStrictEqual(ys(ch), [[], []]);
    });
  });
});
t('C3 : format automatique réévalué (0,10 en % puis 100 en Nombre : jamais 10 000 %)', () => {
  const pct = { kind: 'percent', decimals: 1, currency: null, percentBasis: 'fraction' };
  const tb = data(); tb.style.columnStyles = { cB: { format: pct }, cC: { format: pct } };
  const base = chart(link(), 'line'); base.style.axisY = { show: true, format: { kind: 'number', decimals: 1, currency: null } };
  base.content.series = []; const built = L.buildChart(base, link(), tb, 'category').chart;
  assert.strictEqual(built.style.axisY.format.kind, 'percent');
  L.apply(built, data());
  assert.strictEqual(built.style.axisY.format.kind, 'number'); assert.strictEqual(built.style.axisY.format.percentBasis, undefined);
  built.style.axisY.format = { kind: 'currency', decimals: 0, currency: 'EUR' };   // réglage manuel
  L.apply(built, tb);
  assert.strictEqual(built.style.axisY.format.kind, 'currency', 'jamais écrasé');
  assert.ok(built.tableLink.status.warnings.some((w) => /format de l'axe/.test(w)));
});
t('C4 : nom, couleur et type modifiés sur le graphique survivent aux actualisations', () => {
  const ch = chart(link(), 'combo'); L.apply(ch, data());
  ch.content.series[0].label = 'Mon taux'; ch.style.seriesStyles.s2.chartType = 'area'; ch.style.seriesStyles.s1.lineWidthPt = 4;
  const tb = data(); tb.content.rows[0].cells.cB = v(99); tb.content.columns[1].header = 'Renommé';
  L.apply(ch, tb); L.apply(ch, data());
  assert.strictEqual(ch.content.series[0].label, 'Mon taux'); assert.strictEqual(ch.tableLink.names.cB, 'Mon taux');
  assert.strictEqual(ch.style.seriesStyles.s2.chartType, 'area'); assert.strictEqual(ch.style.seriesStyles.s1.lineWidthPt, 4);
});
t('C5 : aucune coercition (colonne numérique, version booléenne, identités en double)', () => {
  const no = (extra) => assert.strictEqual(L.validateLink(Object.assign(link(), extra), () => {}), false, JSON.stringify(extra));
  no({ cells: { r1: [5] } }); no({ version: true }); no({ keys: { cB: 's1', cC: 's1' } }); no({ keys: { cB: ['s1'] } });
  no({ seriesOff: ['cB', 'cB'] }); no({ axisKey: 5 });
});
console.log(n + ' tests Node P12-12 : OK');
