/* P12-25 — indicateur « Couverture : X/Y ». Oracles = comptages écrits à la main (aucun second appel du même calcul).
   Horloge Paris = 31/08/2026. Sans calendrier de cotation, une série quotidienne est « indisponible » : jamais d'estimation. */
'use strict';
const assert = require('assert');
const path = require('path');
global.window = global;
global.TRAME_PARIS_TODAY = '2026-08-31';
const base = path.join(__dirname, '..', 'static', 'js', 'atelier');
for (const f of ['table-data.js', 'date-selection.js']) require(path.join(base, f));
const DS = global.DeckMaker.dateSelection;
const pts = (...jours) => jours.map((d, i) => ({ date: d, value: 100 + i }));
const ok = (r, have, expected, basis) => { assert.strictEqual(r.state, 'ok', JSON.stringify(r)); assert.deepStrictEqual([r.have, r.expected, r.basis], [have, expected, basis], JSON.stringify(r)); };
const indispo = (r, motif) => { assert.strictEqual(r.state, 'unavailable', JSON.stringify(r)); assert.ok(motif.test(r.reason), r.reason); assert.strictEqual(r.have, undefined); };

const MENSUEL = pts('2026-01-31', '2026-02-28', '2026-03-31', '2026-04-30', '2026-05-31', '2026-06-30', '2026-07-31', '2026-08-31');
// mensuel : février → août = 7 mois entiers, tous présents ; janvier est partiel (fenêtre au 15/01)
ok(DS.coverage(MENSUEL, '2026-02-01', '2026-08-31', { frequency: 'monthly' }), 7, 7, 'periods');
ok(DS.coverage(MENSUEL, '2026-01-15', '2026-08-31', { frequency: 'monthly' }), 7, 7, 'periods');
// début avant l'historique : la première observation valide est le début de référence
ok(DS.coverage(MENSUEL, '2025-01-01', '2026-08-31', { frequency: 'monthly' }), 8, 8, 'periods');
// un mois réellement absent (juin) = manquant
ok(DS.coverage(MENSUEL.filter(p => p.date !== '2026-06-30'), '2026-02-01', '2026-08-31', { frequency: 'monthly' }), 6, 7, 'periods');
// fin dans le futur : plafonnée à aujourd'hui (aucun mois futur « manquant »)
ok(DS.coverage(MENSUEL, '2026-02-01', '2026-12-31', { frequency: 'monthly' }), 7, 7, 'periods');
// fin au 15/08 : août partiel exclu
ok(DS.coverage(MENSUEL, '2026-02-01', '2026-08-15', { frequency: 'monthly' }), 6, 6, 'periods');
// X ne dépasse jamais Y : deux observations dans le même mois comptent une seule période
ok(DS.coverage(pts('2026-02-10', '2026-02-27', '2026-03-31'), '2026-02-01', '2026-03-31', { frequency: 'monthly' }), 2, 2, 'periods');

// hebdomadaire : semaines lundi-dimanche entières ; vendredis du 03/07 au 28/08 (9)
const VEND = pts('2026-07-03', '2026-07-10', '2026-07-17', '2026-07-24', '2026-07-31', '2026-08-07', '2026-08-14', '2026-08-21', '2026-08-28');
ok(DS.coverage(VEND, '2026-07-06', '2026-08-30', { frequency: 'weekly' }), 8, 8, 'periods');
ok(DS.coverage(VEND.filter(p => p.date !== '2026-07-24'), '2026-07-06', '2026-08-30', { frequency: 'weekly' }), 7, 8, 'periods');
ok(DS.coverage(VEND, '2026-07-08', '2026-08-30', { frequency: 'weekly' }), 7, 7, 'periods');   // semaine du 06/07 partielle

// trimestriel / semestriel / annuel
const TRIM = pts('2025-12-31', '2026-03-31', '2026-06-30');
ok(DS.coverage(TRIM, '2026-01-01', '2026-08-31', { frequency: 'quarterly' }), 2, 2, 'periods');       // T3 partiel exclu
ok(DS.coverage(TRIM, '2025-10-01', '2026-08-31', { frequency: 'quarterly' }), 3, 3, 'periods');
ok(DS.coverage(pts('2025-06-30', '2026-06-30'), '2025-01-01', '2026-06-30', { frequency: 'semiannual' }), 2, 3, 'periods');   // S2 2025 manquant
ok(DS.coverage(pts('2024-12-31', '2025-12-31'), '2024-01-01', '2025-12-31', { frequency: 'annual' }), 2, 2, 'periods');

// quotidien SANS calendrier : indisponible (aucune estimation, week-ends et jours fériés non distinguables)
const QUOT = pts('2026-08-03', '2026-08-04', '2026-08-05', '2026-08-06', '2026-08-07');
indispo(DS.coverage(QUOT, '2026-08-03', '2026-08-07', { frequency: 'daily' }), /Calendrier de cotation indisponible/);
indispo(DS.coverage(QUOT, '2026-08-03', '2026-08-07', { frequency: 'daily', calendarDates: [] }), /Calendrier de cotation indisponible/);
// quotidien AVEC calendrier fourni (jour férié 05/08 absent du calendrier) : comptage exact des dates attendues
const CAL = ['2026-08-03', '2026-08-04', '2026-08-06', '2026-08-07'];
ok(DS.coverage(QUOT, '2026-08-03', '2026-08-07', { frequency: 'daily', calendarDates: CAL }), 4, 4, 'calendar');          // 05/08 observé mais hors calendrier : ni manquant ni compté
ok(DS.coverage(QUOT.filter(p => p.date !== '2026-08-06'), '2026-08-03', '2026-08-07', { frequency: 'daily', calendarDates: CAL }), 3, 4, 'calendar');
ok(DS.coverage(QUOT, '2026-08-03', '2026-08-07', { frequency: 'daily', calendarDates: CAL.concat(['2026-08-08']) }), 4, 4, 'calendar');   // hors période ignoré
// calendrier : dates avant la première observation valide non attendues
ok(DS.coverage(pts('2026-08-05', '2026-08-06', '2026-08-07'), '2026-08-03', '2026-08-07', { frequency: 'daily', calendarDates: CAL }), 2, 2, 'calendar');

// fréquences non définies, historique tronqué, aucune donnée, période invalide ou hors historique
indispo(DS.coverage(MENSUEL, '2026-02-01', '2026-08-31', { frequency: 'irregular' }), /irrégulière ou inconnue/);
indispo(DS.coverage(MENSUEL, '2026-02-01', '2026-08-31', { frequency: 'unknown' }), /irrégulière ou inconnue/);
indispo(DS.coverage(MENSUEL, '2026-02-01', '2026-08-31', {}), /irrégulière ou inconnue/);
indispo(DS.coverage(MENSUEL, '2025-01-01', '2026-08-31', { frequency: 'monthly', truncated: true }), /tronqué/);
ok(DS.coverage(MENSUEL, '2026-02-01', '2026-08-31', { frequency: 'monthly', truncated: true }), 7, 7, 'periods');          // tronqué mais début chargé : calcul normal
indispo(DS.coverage([], '2026-02-01', '2026-08-31', { frequency: 'monthly' }), /Aucune observation/);
indispo(DS.coverage(MENSUEL, '2026-08-31', '2026-02-01', { frequency: 'monthly' }), /invalide/);
indispo(DS.coverage(MENSUEL, '', '2026-08-31', { frequency: 'monthly' }), /invalide/);
indispo(DS.coverage(MENSUEL, '2020-01-01', '2020-12-31', { frequency: 'monthly' }), /hors de l’historique/);
indispo(DS.coverage(MENSUEL, '2026-02-10', '2026-02-20', { frequency: 'monthly' }), /aucune période/);                   // fenêtre sans mois entier
// les points ne sont jamais modifiés par le calcul
const copie = JSON.stringify(MENSUEL); DS.coverage(MENSUEL, '2026-02-01', '2026-08-31', { frequency: 'monthly' }); assert.strictEqual(JSON.stringify(MENSUEL), copie);
console.log('TOUT OK');
