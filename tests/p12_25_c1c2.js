/* P12-25 C1/C2 — discriminants (V274 : échec). Oracles écrits à la main. Horloge Paris = 31/08/2026. */
'use strict';
const assert = require('assert'), path = require('path');
global.window = global; global.TRAME_PARIS_TODAY = '2026-08-31';
const base = path.join(__dirname, '..', 'static', 'js', 'atelier');
for (const f of ['table-data.js', 'date-selection.js']) require(path.join(base, f));
const DS = global.DeckMaker.dateSelection;
let echecs = 0;
const cas = (nom, f) => { try { f(); console.log('PASS ' + nom); } catch (e) { echecs++; console.log('FAIL ' + nom + ' : ' + e.message.split('\n')[0]); } };
const pt = (date, value = 100) => ({ date, value });
const CAL = ['2026-08-03', '2026-08-04', '2026-08-05', '2026-08-06', '2026-08-07'];
const cov = (points, o = {}, a = '2026-08-03', b = '2026-08-07') => DS.coverage(points, a, b, Object.assign({ frequency: 'daily', calendarDates: CAL }, o));
const x = (r, have, expected) => assert.deepStrictEqual([r.state, r.have, r.expected], ['ok', have, expected], JSON.stringify(r));
const nd = r => assert.strictEqual(r.state, 'unavailable', JSON.stringify(r));

cas('C1 valeur null non comptée', () => x(cov([pt(CAL[0]), pt(CAL[1], null), pt(CAL[2])], { calendarDates: CAL.slice(0, 3) }, CAL[0], CAL[2]), 2, 3));
cas('C1 valeurs non numériques non comptées', () => x(cov([pt(CAL[0]), pt(CAL[1], NaN), pt(CAL[2], '12'), pt(CAL[3], Infinity), { date: CAL[4] }]), 1, 5));
cas('C1 zéro compté', () => x(cov(CAL.map(d => pt(d, 0))), 5, 5));
cas('début = première observation valide : 2/2', () => x(cov([pt(CAL[3]), pt(CAL[4])]), 2, 2));
cas('C1 manquants au milieu et à la fin', () => { x(cov([pt(CAL[0]), pt(CAL[2]), pt(CAL[3]), pt(CAL[4])]), 4, 5); x(cov([pt(CAL[0]), pt(CAL[1])]), 2, 5); });
cas('C1 calendrier en doublon : 2/2', () => x(cov([pt(CAL[0]), pt(CAL[1])], { calendarDates: [CAL[0], CAL[0], CAL[1]] }, CAL[0], CAL[1]), 2, 2));
cas('mensuel : mois antérieurs au premier point non attendus', () => x(DS.coverage([pt('2026-07-31'), pt('2026-08-31')], '2026-04-01', '2026-08-31', { frequency: 'monthly' }), 2, 2));
cas('C1 mensuel : valeur null = mois manquant', () => x(DS.coverage([pt('2026-06-30'), pt('2026-07-31', null), pt('2026-08-31')], '2026-06-01', '2026-08-31', { frequency: 'monthly' }), 2, 3));
cas('C1 aucune valeur exploitable', () => nd(cov([pt(CAL[0], null)])));
cas('calendrier indisponible', () => nd(cov([pt(CAL[0])], { calendarDates: undefined })));
for (const [a, b] of [['2026-13-01', '2026-12-31'], ['2026-02-30', '2026-08-31'], ['abc', 'abd'], ['2026-01-01', 'zzzz'], ['0000-01-01', '2026-08-31'], [20260101, 20260831], [null, null]]) {
  for (const frequency of ['monthly', 'weekly', 'daily']) cas('C2 ' + a + ' → ' + b + ' ' + frequency, () => nd(DS.coverage([pt('2026-08-31')], a, b, { frequency, calendarDates: frequency === 'daily' ? CAL : undefined })));
}
cas('C2 calendrier illisible', () => nd(cov([pt(CAL[0])], { calendarDates: [CAL[0], '2026-08-99'] })));
console.log(echecs + ' échec(s)'); process.exit(echecs ? 1 : 0);
