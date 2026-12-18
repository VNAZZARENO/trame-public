global.window = global; global.DeckMaker = {};
const assert = require('node:assert/strict');
const root = process.argv[2];
window.TRAME_PARIS_TODAY = '2026-11-18';
require(root + '/static/js/atelier/table-data.js');
require(root + '/static/js/atelier/contrats.js');
const TD = DeckMaker.tableData, U = DeckMaker.utils;
const anchor = '2026-11-18';
let passed = 0;
function test(name, fn) { fn(); passed++; console.log('ok', name); }
function cal(direction, n, unit) {
  const rule = { kind: 'calendar', direction: direction };
  if (direction !== 'present') { rule.n = n; rule.unit = unit; }
  return TD.requestedDate(rule, anchor).date;
}
test('Aujourd’hui, passé 1 semaine, futur 1 mois', () => {
  assert.equal(cal('present'), '2026-11-18');
  assert.equal(cal('past', 7, 'days'), '2026-11-11');
  assert.equal(cal('past', 1, 'weeks'), '2026-11-11');
  assert.equal(cal('future', 1, 'months'), '2026-12-18');
});
test('Fins de mois et années bissextiles', () => {
  window.TRAME_PARIS_TODAY = '2024-02-29';
  assert.equal(TD.requestedDate({ kind: 'calendar', direction: 'future', n: 1, unit: 'years' }).date, '2025-02-28');
  assert.equal(TD.requestedDate({ kind: 'calendar', direction: 'past', n: 1, unit: 'years' }).date, '2023-02-28');
  window.TRAME_PARIS_TODAY = '2024-01-31';
  assert.equal(TD.requestedDate({ kind: 'calendar', direction: 'future', n: 1, unit: 'months' }).date, '2024-02-29');
  window.TRAME_PARIS_TODAY = '2026-03-31';
  assert.equal(TD.requestedDate({ kind: 'calendar', direction: 'past', n: 1, unit: 'months' }).date, '2026-02-28');
  window.TRAME_PARIS_TODAY = anchor;
});
test('Date fixe conservée, future financière refusée', () => {
  assert.equal(TD.requestedDate({ kind: 'fixed', date: '2020-01-15' }).date, '2020-01-15');
  assert.equal(TD.cleanRule({ kind: 'fixed', date: '2020-01-15' }).kind, 'fixed');
  const future = [{ date: '2026-12-01', value: 10 }, { date: '2026-11-18', value: 9 }];
  const blocked = TD.resolve({ kind: 'calendar', direction: 'future', n: 1, unit: 'months' }, future);
  assert.match(blocked.error, /interne/);
  assert.equal(blocked.value, undefined);
});
test('Formats d’affichage sans changer la date', () => {
  const day = '2026-11-18';
  const samples = {
    'dd/mm/yyyy': '18/11/2026', 'dd/mm/yy': '18/11/26', 'yyyy-mm-dd': '2026-11-18',
    'd mmm yyyy': '18 nov. 2026', 'd mmmm yyyy': '18 novembre 2026',
    'dddd d mmmm yyyy': 'mercredi 18 novembre 2026', 'mmmm yyyy': 'Novembre 2026',
    'mmm yyyy': 'nov. 2026', 'yyyy': '2026'
  };
  Object.keys(samples).forEach((pattern) => {
    assert.equal(U.formatTextField({ value: day, format: { kind: 'date', decimals: 0, currency: null, pattern } }), samples[pattern]);
  });
  assert.equal(cal('present'), day);
});
test('Recalcul : dates seules certifiées, échec ou graphique non couvert non certifié', () => {
  const project = { slides: [{ elements: [{ kind: 'text', content: { paragraphs: [{ runs: [
    { field: { format: { kind: 'date' }, dateRule: { kind: 'calendar', direction: 'present' } } },
    { field: { format: { kind: 'date' }, dateRule: { kind: 'fixed', date: '2020-01-15' } } }
  ] }] } }] }] };
  assert.equal(TD.countRelativeTextDates(project), 1);
  assert.equal(TD.textDateErrors(project), 0);
  assert.deepEqual(TD.refreshCertification(true, 0, 0, 1, 0), { complete: true });
  assert.equal(TD.refreshCertification(true, 0, 0, 0, 0), null);
  assert.deepEqual(TD.refreshCertification(true, 0, 0, 1, 1), { complete: false });
  assert.deepEqual(TD.refreshCertification(true, 2, 1, 1, 0), { complete: false });
  assert.equal(TD.refreshCertification(false, 2, 0, 1, 0), null);
});
test('Décalages extrêmes refusés sans date de remplacement', () => {
  window.TRAME_PARIS_TODAY = anchor;
  for (const direction of ['future', 'past']) {
    const far = TD.requestedDate({ kind: 'calendar', direction, n: 10000, unit: 'years' });
    assert.equal(far.date, undefined);
    assert.match(far.error, /1900-2199/);
  }
  assert.equal(TD.requestedDate({ kind: 'calendar', direction: 'future', n: 1, unit: 'months' }).date, '2026-12-18');
  assert.equal(TD.requestedDate({ kind: 'fixed', date: '2020-01-15' }).date, '2020-01-15');
  const broken = { slides: [{ elements: [{ kind: 'text', content: { paragraphs: [{ runs: [
    { field: { format: { kind: 'date' }, dateRule: { kind: 'calendar', direction: 'future', n: 10000, unit: 'years' } } },
    { field: { format: { kind: 'date' }, dateRule: { kind: 'fixed', date: '2020-01-15' } } }
  ] }] } }] }] };
  assert.equal(TD.textDateErrors(broken), 1);
  assert.deepEqual(TD.refreshCertification(true, 0, 0, 1, 1), { complete: false });
});
test('setCalendar marque la règle comme modifiée avant le recalcul ; le format ne le fait pas', () => {
  const src = require('node:fs').readFileSync(root + '/static/js/atelier/table-data-panel.js', 'utf8');
  const set = src.slice(src.indexOf('function setCalendar'), src.indexOf('function calendarDatesHtml'));
  assert.match(set, /op\.edited\[k\] = true/);
  assert.ok(set.indexOf('op.edited[k] = true') < set.indexOf('recompute()'));
  const fmt = src.slice(src.indexOf('function changeFormat'), src.indexOf('function cellFormatKind'));
  assert.doesNotMatch(fmt, /edited/);
});
console.log(passed + ' cas P11-21B réussis');
