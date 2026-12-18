/* P12-25 arbitrage final : début = première observation valide ; actions quotidiennes sans calendrier = estimation 252/an. */
'use strict';
const assert = require('assert'), path = require('path');
global.window = global; global.TRAME_PARIS_TODAY = '2026-12-31';
const base = path.join(__dirname, '..', 'static', 'js', 'atelier');
for (const f of ['table-data.js', 'date-selection.js']) require(path.join(base, f));
const DS = global.DeckMaker.dateSelection;
let echecs = 0;
const cas = (nom, f) => { try { f(); console.log('PASS ' + nom); } catch (e) { echecs++; console.log('FAIL ' + nom + ' : ' + e.message.split('\n')[0]); } };
const pt = (date, value = 1) => ({ date, value });
const mois = ['05-31', '06-30', '07-31', '08-31', '09-30', '10-31', '11-30', '12-31'].map(d => pt('2025-' + d));
const jours = (n, depuis) => Array.from({ length: n }, (_, i) => pt(new Date(Date.UTC(2025, 0, depuis + i)).toISOString().slice(0, 10)));
const c = (points, a, b, o) => DS.coverage(points, a, b, o);
const x = (r, have, expected, basis) => assert.deepStrictEqual([r.state, r.have, r.expected, r.basis], ['ok', have, expected, basis], JSON.stringify(r));

cas('mensuel mai → décembre, demande janvier → décembre : 8/8', () => x(c(mois, '2025-01-01', '2025-12-31', { frequency: 'monthly' }), 8, 8, 'periods'));
cas('manque après la première observation : 7/8', () => x(c(mois.filter(p => p.date !== '2025-08-31'), '2025-01-01', '2025-12-31', { frequency: 'monthly' }), 7, 8, 'periods'));
cas('première observation de tout l’historique, pas de la période', () => x(c(mois.filter(p => p.date >= '2025-09' || p.date < '2025-06'), '2025-06-01', '2025-12-31', { frequency: 'monthly' }), 4, 7, 'periods'));
cas('valeur nulle en tête : début à la première valeur valide', () => x(c([pt('2025-04-30', null), ...mois], '2025-01-01', '2025-12-31', { frequency: 'monthly' }), 8, 8, 'periods'));
cas('annuel : années complètes', () => x(c([pt('2023-12-31'), pt('2025-12-31')], '2020-01-01', '2025-12-31', { frequency: 'annual' }), 2, 3, 'periods'));
cas('hebdomadaire : semaines complètes', () => x(c([pt('2025-01-10'), pt('2025-01-24')], '2025-01-06', '2025-01-26', { frequency: 'weekly' }), 2, 3, 'periods'));
cas('action sans calendrier : estimation sur un an = 252', () => x(c(jours(10, 1), '2025-01-01', '2025-12-31', { frequency: 'daily', equity: true }), 10, 252, 'estimate252'));
cas('action : estimation depuis la première observation', () => x(c([pt('2025-07-01')], '2025-01-01', '2025-12-31', { frequency: 'daily', equity: true }), 1, 127, 'estimate252'));
cas('action : plus d’observations que l’estimation, montré tel quel', () => x(c(jours(31, 1), '2025-01-01', '2025-01-31', { frequency: 'daily', equity: true }), 31, 21, 'estimate252'));
cas('action avec calendrier : le calendrier prime', () => x(c([pt('2025-01-02')], '2025-01-01', '2025-01-03', { frequency: 'daily', equity: true, calendarDates: ['2025-01-02', '2025-01-03'] }), 1, 2, 'calendar'));
cas('autre série quotidienne sans calendrier : n/d', () => { for (const o of [{ frequency: 'daily' }, { frequency: 'daily', equity: false }, { frequency: 'daily', equity: 'true' }]) assert.strictEqual(c(jours(5, 1), '2025-01-01', '2025-01-31', o).state, 'unavailable'); });
cas('252 jamais appliqué hors quotidien', () => x(c(mois, '2025-01-01', '2025-12-31', { frequency: 'monthly', equity: true }), 8, 8, 'periods'));
cas('nature action établie par l’étiquette seule', () => {
  assert.strictEqual(DS.isEquity({ universeLabels: ['actions'] }), true);
  for (const i of [null, {}, { universeLabels: [] }, { universeLabels: ['fonds', 'actions'] }, { universeLabels: ['indices'] }, { ticker: 'AAPL US', label: 'Action Apple' }]) assert.strictEqual(DS.isEquity(i), false, JSON.stringify(i));
});
console.log(echecs + ' échec(s)'); process.exit(echecs ? 1 : 0);
