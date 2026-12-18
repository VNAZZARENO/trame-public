// D1 : comparaison des vraies sequences de donnees d'un graphique (sans cles uniques par abscisse).
global.window = global; global.DeckMaker = {};
const base = process.argv[2];
require(base + '/static/js/atelier/contrats.js');
require(base + '/static/js/atelier/excel-automation.js');
const X = DeckMaker.excelAutomation, SIZE = { widthPt: 960, heightPt: 540 };
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const P = (x, y) => ({ x, y });
function chart(series, xKind) {
  return { type: 'chart', objectType: 'chart', name: 'G', sheet: 'S', chartType: 'line', xKind: xKind || 'number', signature: 'sig',
    series: series.map(s => ({ name: s[0], points: s[1], scale: 'plain', xscale: 'none' })),
    style: { seriesStyles: series.map((s, i) => ({ color: ['#112233', '#445566', '#778899'][i], axis: 'primary' })) } };
}
const meta = { name: 'G', source: { root: 'R', path: 'a.xlsx' }, sha256: 'x' };
function scenario(titre, avant, apres, attendu) {
  const el = X.build(chart(avant), meta, SIZE);
  const cmp = X.compare(el, el.excelLink, chart(apres));
  const res = cmp.error ? 'ERREUR ' + cmp.error : cmp.summary;
  console.log('   [' + titre + '] resume = ' + res + ' | changed=' + cmp.changed + ' | valeurs=' + JSON.stringify(cmp.values));
  ok(!!cmp.changed === attendu, titre + ' : changed=' + attendu);
  if (cmp.changed && !cmp.error) { // donnees appliquees et personnalisations par identite
    el.style.seriesStyles[el.excelLink.keys.series[0][1]].color = '#AA0000';
    const cmp2 = X.compare(el, el.excelLink, chart(apres));
    const out = X.apply(el, chart(apres), cmp2, { sha256: 'y' }, SIZE).element;
    const got = JSON.stringify(out.content.series.map(s => [s.label, s.cachedPoints]));
    ok(got === JSON.stringify(apres.map(s => [s[0], s[1]])), titre + ' : donnees reellement appliquees = Excel');
    const k = out.excelLink.keys.series.find(p => p[0] === avant[0][0])[1];
    ok(out.style.seriesStyles[k].color === '#AA0000', titre + ' : style conserve par identite de serie');
  }
}
scenario('1 abscisses identiques, une ordonnee modifiee', [['A', [P(1, 10), P(1, 20)]]], [['A', [P(1, 20), P(1, 20)]]], true);
scenario('2a ajout occurrence dupliquee', [['A', [P(1, 10), P(1, 10)]]], [['A', [P(1, 10), P(1, 10), P(1, 10)]]], true);
scenario('2b suppression occurrence dupliquee', [['A', [P(1, 10), P(1, 10), P(1, 10)]]], [['A', [P(1, 10), P(1, 10)]]], true);
scenario('3 inversion de l\'ordre des points', [['A', [P(1, 10), P(2, 20), P(3, 30)]]], [['A', [P(3, 30), P(2, 20), P(1, 10)]]], true);
scenario('4 inversion de l\'ordre des series', [['A', [P(1, 10)]], ['B', [P(1, 20)]]], [['B', [P(1, 20)]], ['A', [P(1, 10)]]], true);
scenario('5 inversion des categories de la serie secondaire', [['A', [P('a', 1), P('b', 2)]], ['B', [P('a', 3), P('b', 4)]]], [['A', [P('a', 1), P('b', 2)]], ['B', [P('b', 4), P('a', 3)]]], true);
scenario('6 donnees strictement identiques', [['A', [P(1, 10), P(1, 20)]], ['B', [P(2, null)]]], [['A', [P(1, 10), P(1, 20)]], ['B', [P(2, null)]]], false);
scenario('7a valeur manquante -> zero', [['A', [P(1, null), P(2, 5)]]], [['A', [P(1, 0), P(2, 5)]]], true);
scenario('7b zero -> valeur manquante', [['A', [P(1, 0), P(2, 5)]]], [['A', [P(1, null), P(2, 5)]]], true);
console.log(fails ? 'FAIL ' + fails : 'PASS'); process.exit(fails ? 1 : 0);
