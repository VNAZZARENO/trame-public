// Base 100 (style.rebase) : copies rebasées de chart-render.js (fonction pure rebased), validation du contrat (contrats.js).
// Aucun navigateur ; oracle recalculé ici. Lancé par tests/atelier/test_base100_module.py.
global.window = global; global.DeckMaker = {};
const base = process.argv[2];
require(base + '/static/js/atelier/contrats.js');
require(base + '/static/js/atelier/axis-x.js');
require(base + '/static/js/atelier/chart-render.js');
const CH = DeckMaker.workspace.charts, U = DeckMaker.utils;
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const ys = s => s.cachedPoints.map(p => p.y);
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const pts = (xs, vs) => xs.map((x, i) => ({ x, y: vs[i] }));
const D = ['2025-01-31', '2025-02-28', '2025-03-31', '2025-04-30'];
const contenu = (type, series) => ({ chartType: type, xKind: 'date', series });
const vl = { seriesKey: 's1', label: 'VL', bindingId: null, cachedPoints: pts(D, [250, 275, 225, 300]) };
const idx = { seriesKey: 's2', label: 'Indice', bindingId: null, cachedPoints: pts(D, [4000, 4400, null, 5000]) };
const fmtPct = { kind: 'percent', decimals: 2, currency: null };

// 1. sans option : objets d'origine
let c = contenu('line', [vl, idx]), st = { axisY: { format: fmtPct } };
let r = CH.rebased(c, st);
ok(!r.active && r.content === c && r.style === st, 'option absente : contenu et style d\'origine');
ok(!CH.rebased(c, { rebase: false }).active, 'rebase false : sans effet');

// 2. courbes : 100 au premier point, null conservé, modèle intact, format nombre
st = { rebase: true, axisY: { format: fmtPct }, dataLabels: { show: true, format: { kind: 'currency', decimals: 0, currency: 'EUR' } } };
r = CH.rebased(c, st);
ok(r.active && same(ys(r.content.series[0]), [100, 110, 90, 120]) && same(ys(r.content.series[1]), [100, 110, null, 125]), 'courbes rebasées : ' + JSON.stringify(r.content.series.map(ys)));
ok(same(ys(vl), [250, 275, 225, 300]) && st.axisY.format.kind === 'percent', 'modèle intact (valeurs et style)');
ok(r.style.axisY.format.kind === 'number' && r.style.axisY.format.decimals === 2, 'axe Y : format nombre, décimales gardées');
ok(r.style.seriesStyles.s1.dataLabels.format.kind === 'number' && r.style.seriesStyles.s2.dataLabels.format.decimals === 0, 'étiquettes : format nombre par série');

// 3. fenêtre de dates : base = premier point visible ; zéro et null ignorés
const v0 = { seriesKey: 's1', label: 'A', bindingId: null, cachedPoints: pts(D, [0, 50, 0, 80]) };
r = CH.rebased(contenu('line', [v0]), { rebase: true, axisX: { min: '2025-02-01' } });
ok(same(ys(r.content.series[0]), [0, 100, 0, 160]), 'fenêtre axisX.min : base = 28/02 (' + ys(r.content.series[0]) + ')');
r = CH.rebased(contenu('line', [v0]), { rebase: true });
ok(same(ys(r.content.series[0]), [0, 100, 0, 160]), 'premier point nul ignoré');
const desordre = { seriesKey: 's1', label: 'A', bindingId: null, cachedPoints: pts([D[2], D[0], D[1]], [30, 20, 10]) };
r = CH.rebased(contenu('line', [desordre]), { rebase: true });
ok(same(ys(r.content.series[0]), [150, 100, 50]), 'axe de dates : base = date la plus ancienne');
r = CH.rebased({ chartType: 'line', xKind: 'category', series: [desordre] }, { rebase: true });
ok(same(ys(r.content.series[0]), [100, 66.666666667, 33.333333333]), 'catégories : premier point enregistré (' + ys(r.content.series[0]) + ')');
r = CH.rebased(contenu('line', [{ seriesKey: 's1', label: 'A', bindingId: null, cachedPoints: pts(D, [0, null, 0, 0]) }]), { rebase: true });
ok(same(ys(r.content.series[0]), [null, null, null, null]), 'aucun point non nul : série vide');

// 4. combiné : seules les courbes / aires ; empilé, barres, nuage : sans effet
const col = { seriesKey: 's2', label: 'Flux', bindingId: null, cachedPoints: pts(D, [5, 6, 7, 8]) };
r = CH.rebased(contenu('column', [col, vl]), { rebase: true, seriesStyles: { s1: { chartType: 'line', axis: 'secondary' } }, axisY: { format: fmtPct }, axisY2: { show: true, format: fmtPct } });
ok(r.active && same(ys(r.content.series[0]), [5, 6, 7, 8]) && same(ys(r.content.series[1]), [100, 110, 90, 120]), 'combiné : colonnes intactes, courbe rebasée');
ok(r.style.axisY.format.kind === 'percent' && r.style.axisY2.format.kind === 'number', 'combiné : seul l\'axe de la courbe passe en nombre');
ok(!CH.rebased(contenu('column', [col]), { rebase: true }).active && !CH.rebaseApplicable(contenu('column', [col]), {}), 'histogramme seul : sans effet');
ok(!CH.rebased(contenu('area', [vl, idx]), { rebase: true, stacking: 'stacked' }).active, 'aires empilées : sans effet');
ok(CH.rebased(contenu('area', [vl, idx]), { rebase: true }).active, 'aires non empilées : rebasées');
ok(!CH.rebased(contenu('bar', [vl]), { rebase: true }).active, 'barres : sans effet');

// 5. contrat : booléen facultatif (parité trame/poc2.py)
const el = U.createElement('chart', { name: 'G' });
el.content.chartType = 'line';
const proj = e => ({ schemaVersion: 'poc-2', projectId: 'p', name: 'P', sourceKind: 'blank', reportingDate: null, slideSize: { widthPt: 960, heightPt: 540 },
  slides: [{ slideId: 's1', name: null, background: '#FFFFFF', elements: [e] }] });
const msgs = e => { const v = U.validateProject(proj(e)); return v.ok ? [] : (v.errors || []).map(String); };
const avec = v => { const e = JSON.parse(JSON.stringify(el)); e.style.rebase = v; return e; };
ok(msgs(el).length === 0, 'graphique de base valide');
ok(msgs(avec(true)).length === 0 && msgs(avec(false)).length === 0 && msgs(avec(null)).length === 0, 'rebase true / false / null acceptés');
ok(msgs(avec('oui')).some(m => /rebase/.test(m)) && msgs(avec(1)).some(m => /rebase/.test(m)), 'rebase non booléen refusé : ' + msgs(avec('oui')).join(' | '));

console.log(fails ? fails + ' ECHEC(S)' : 'TOUT PASSE');
process.exit(fails ? 1 : 0);
