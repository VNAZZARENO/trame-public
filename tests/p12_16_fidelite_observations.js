// P12-16 : fidélité des observations d'une série de graphique (DM.dateSelection + DM.tableData), exécuté par Node, SANS navigateur.
// Données 100 % synthétiques ; attendus calculés ICI avec un code indépendant (dates UTC élémentaires, filtres explicites), jamais par le moteur testé.
// Usage : node tests/p12_16_fidelite_observations.js <racine du dépôt> [--mesures]
global.window = global; global.DeckMaker = {};
const base = process.argv[2], MESURES = process.argv.includes('--mesures');
for (const f of ['table-data.js', 'date-selection.js']) require(base + '/static/js/atelier/' + f);
const TD = DeckMaker.tableData, DS = DeckMaker.dateSelection;
let fails = 0;
const ok = (c, m, extra) => { if (!c) { fails++; console.log('ECHEC', m, extra === undefined ? '' : JSON.stringify(extra)); } else console.log('ok  ', m); };
const iso = d => d.toISOString().slice(0, 10), D = s => new Date(s + 'T00:00:00Z');

// ---- série synthétique : jours ouvrés, 3 jours fériés fixes retirés, 1 trou de saisie ; valeur entière déterministe ; un PIC et un CREUX entre deux fins de mois
const FERIES = ['-01-01', '-05-01', '-12-25'];
const TROU = ['2026-04-14', '2026-04-15', '2026-04-16'];
const PIC = { date: '2026-03-12', value: 5000 }, CREUX = { date: '2026-03-19', value: 10 };
function valeur(s, grain) {   // dérive de la date seule (jours depuis 2010-01-01), jamais du moteur
  const n = Math.round((D(s) - D('2010-01-01')) / 86400000);
  let v = 1000 + (n * grain) % 97 + Math.floor(n / 11);
  if (s === PIC.date) v = PIC.value; if (s === CREUX.date) v = CREUX.value;
  return v;
}
function serie(a, b, grain, pasJours) {
  const out = [];
  for (let d = D(a); d <= D(b); d.setUTCDate(d.getUTCDate() + 1)) {
    const s = iso(d), w = d.getUTCDay();
    if (w === 0 || w === 6 || FERIES.some(f => s.endsWith(f)) || TROU.includes(s)) continue;
    out.push({ date: s, value: valeur(s, grain) });
  }
  return pasJours ? out.filter((p, i) => i % pasJours === 0) : out;
}
const PTS = serie('2015-01-01', '2026-12-31', 7), snapshot = JSON.stringify(PTS);
const inRange = (a, b, l) => (l || PTS).filter(p => p.date >= a && p.date <= b);
function lastPer(list, keyFn) { const m = new Map(); list.forEach(p => m.set(keyFn(p.date), p)); return [...m.values()]; }
const kMonth = s => s.slice(0, 7);
const kWeek = s => { const d = D(s), dow = (d.getUTCDay() + 6) % 7; d.setUTCDate(d.getUTCDate() - dow); return iso(d); };
function ev(spec, today, pts, extra) { window.TRAME_PARIS_TODAY = today; return DS.evaluateChart(Object.assign(DS.defaultChartSpec(), spec), pts || PTS, Object.assign({ frequency: 'daily' }, extra || {})); }
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const TODAY = '2026-12-31';

// A. Réglage PAR DÉFAUT (aucune fréquence choisie) : toutes les observations, à leurs dates et valeurs exactes
let exp = inRange('2026-01-01', TODAY);
let r = ev({ preset: 'ytd', startN: 0, startU: 'ytd' }, TODAY);
ok(exp.length >= 250 && exp.length <= 262, 'YTD quotidien : ~250 observations attendues (calendrier indépendant)', exp.length);
ok(r.value === exp.length && same(r.points, exp), 'YTD par défaut : ' + exp.length + ' observations conservées, dates et valeurs exactes', [r.value, exp.length]);
ok(r.points[0].date === exp[0].date && r.points[r.points.length - 1].date === exp[exp.length - 1].date, 'YTD : premier et dernier point conservés');
exp = inRange('2023-12-31', TODAY);
r = ev({ preset: '3y', startN: 3, startU: 'y' }, TODAY);
ok(exp.length >= 740 && exp.length <= 790, '3 ans quotidiens : ~750 observations attendues', exp.length);
ok(r.value === exp.length && same(r.points, exp), '3A par défaut : ' + exp.length + ' observations conservées', [r.value, exp.length]);
exp = inRange('2016-12-31', TODAY);
r = ev({ preset: '10y', startN: 10, startU: 'y' }, TODAY);
ok(exp.length >= 2500 && exp.length <= 2650, '10 ans quotidiens : ~2 500 observations attendues', exp.length);
ok(r.value === exp.length && same(r.points, exp), '10A par défaut : ' + exp.length + ' observations conservées', [r.value, exp.length]);

// B. Pic et creux entre deux fins de mois : visibles par défaut, absents d'un échantillonnage mensuel (le moteur mensuel reste disponible si choisi)
r = ev({ preset: '1y', startN: 1, startU: 'y' }, TODAY);
ok(r.points.some(p => p.date === PIC.date && p.value === PIC.value) && r.points.some(p => p.date === CREUX.date && p.value === CREUX.value), 'pic (5000) et creux (10) du 12 et du 19 mars conservés par défaut');
r = ev({ preset: '1y', startN: 1, startU: 'y', freq: 'monthly' }, TODAY);
ok(!r.points.some(p => p.value === PIC.value || p.value === CREUX.value) && same(r.points, lastPer(inRange('2025-12-31', TODAY), kMonth)), 'mensuelle choisie : reste mensuelle (' + lastPer(inRange('2025-12-31', TODAY), kMonth).length + ' fins de mois), pic et creux hors échantillon (comportement voulu)', r.value);

// C. Fréquences explicitement choisies : jamais modifiées
const an = inRange('2025-12-31', TODAY);
for (const [f, e] of [['source', an], ['daily', an], ['weekly', lastPer(an, kWeek)], ['monthly', lastPer(an, kMonth)]]) {
  r = ev({ preset: '1y', startN: 1, startU: 'y', freq: f }, TODAY);
  ok(same(r.points, e) && r.frequency === f, 'fréquence choisie ' + f + ' respectée : ' + e.length + ' points', [r.value, e.length, r.frequency]);
}

// D. Source mensuelle : aucune observation quotidienne inventée, quelle que soit la fréquence demandée
const MENS = lastPer(PTS, kMonth);
r = ev({ preset: '3y', startN: 3, startU: 'y' }, TODAY, MENS, { frequency: 'monthly' });
ok(same(r.points, inRange('2023-12-31', TODAY, MENS)) && r.points.every(p => MENS.some(q => q.date === p.date && q.value === p.value)), 'source mensuelle + réglage par défaut : points mensuels de la source, rien d’inventé', r.value);
r = ev({ preset: '3y', startN: 3, startU: 'y', freq: 'daily' }, TODAY, MENS, { frequency: 'monthly' });
ok(r.value === inRange('2023-12-31', TODAY, MENS).length, 'fréquence quotidienne demandée sur source mensuelle : aucun point créé', r.value);

// E. Plusieurs séries aux dates différentes (calendriers distincts) : chacune garde SES dates
const S2 = serie('2015-01-01', '2026-12-31', 5).filter((p, i) => i % 3 !== 1);    // calendrier troué, valeurs autres
const a1 = ev({ preset: '3y', startN: 3, startU: 'y' }, TODAY, PTS), a2 = ev({ preset: '3y', startN: 3, startU: 'y' }, TODAY, S2);
ok(same(a1.points, inRange('2023-12-31', TODAY)) && same(a2.points, inRange('2023-12-31', TODAY, S2)) && a1.value !== a2.value, 'deux séries : dates propres conservées (' + a1.value + ' et ' + a2.value + ')');

// F. Dates manquantes, week-ends, fériés : aucune date inventée
r = ev({ preset: '3m', startN: 3, startU: 'm' }, '2026-04-30');   // décalage de 3 mois depuis le 30/04 : début 31/01 (fin de mois conservée)
ok(!r.points.some(p => TROU.includes(p.date)) && r.points.every(p => D(p.date).getUTCDay() % 6 !== 0) && same(r.points, inRange('2026-01-31', '2026-04-30').filter(p => !TROU.includes(p.date))), 'trou 14-16/04 et week-ends : absents des points, aucune date inventée', r.value);
ok(!ev({ preset: '1y', startN: 1, startU: 'y' }, TODAY).points.some(p => FERIES.some(f => p.date.endsWith(f))), 'jours fériés : aucun point');

// G. Réglage ENREGISTRÉ sans fréquence (présentations existantes) : réduction mensuelle historique conservée, jamais modifiée silencieusement
r = ev({}, TODAY, null, { keep: { rule: { kind: 'offset', n: 1, unit: 'years' } } });
ok(r.value === 13 && r.frequency === null, 'liaison existante sans fréquence : mensuelle conservée (P9-07)', [r.value, r.frequency]);
ok(DS.chartSpec({ kind: 'offset', n: 1, unit: 'years' }, undefined).freq === 'monthly', 'panneau d’une liaison existante sans fréquence : affiche « mensuelle » (état réel)');
ok(DS.chartSpec({ kind: 'offset', n: 1, unit: 'years' }, 'weekly').freq === 'weekly' && DS.chartSpec({ kind: 'offset', n: 1, unit: 'years' }, 'source').freq === 'source', 'fréquences enregistrées relues à l’identique');
ok(DS.defaultChartSpec().freq === 'source' && DS.chartRule(DS.defaultChartSpec()).frequency === 'source', 'réglage par défaut d’une série NEUVE : fréquence source');
ok(DS.chartRule(Object.assign(DS.defaultChartSpec(), { freq: 'monthly' })).frequency === 'monthly', 'mensuelle choisie : enregistrée « monthly »');

// H. Intégrité : observations sources jamais modifiées ; aller-retour contrat
ok(JSON.stringify(PTS) === snapshot, 'observations sources jamais modifiées');
for (const f of ['source', 'daily', 'weekly', 'monthly', 'quarterly', 'yearly']) {
  const cr = DS.chartRule(Object.assign(DS.defaultChartSpec(), { freq: f }));
  ok(same(DS.chartRule(DS.chartSpec(cr.rule, cr.frequency)), cr), 'aller-retour contrat ' + f);
}

// I. Mesures (journal des temps, comparables avant/après : mêmes données, mêmes appels)
if (MESURES) {
  for (const [n, s] of [[250, 1], [750, 3], [2500, 10], [5000, 20]]) {
    const pts = serie('2000-01-01', '2026-12-31', 3).slice(-n);
    const t0 = process.hrtime.bigint(); let rr; for (let i = 0; i < 20; i++) rr = ev({ preset: 'custom', kind: 'fixed', fixedStart: pts[0].date, fixedEnd: pts[pts.length - 1].date }, TODAY, pts);
    console.log('MESURE evaluateChart', n, 'pts : ' + (Number(process.hrtime.bigint() - t0) / 20e6).toFixed(2) + ' ms/appel, retenus ' + rr.value);
  }
}
console.log(fails ? fails + ' ÉCHEC(S)' : 'TOUT PASSE');
process.exit(fails ? 1 : 0);
