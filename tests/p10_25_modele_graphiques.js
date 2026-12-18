// P10-25 : modèle de période / fréquence d'une série de graphique (DM.dateSelection + DM.tableData), exécuté par Node, SANS navigateur.
// Attendus calculés ICI avec un code indépendant (dates UTC élémentaires), jamais par le moteur testé.
global.window = global; global.DeckMaker = {};
const base = process.argv[2];
for (const f of ['table-data.js', 'date-selection.js']) require(base + '/static/js/atelier/' + f);
const TD = DeckMaker.tableData, DS = DeckMaker.dateSelection;
let fails = 0; const ok = (c, m, extra) => { if (!c) { fails++; console.log('ECHEC', m, extra === undefined ? '' : JSON.stringify(extra)); } else console.log('ok  ', m); };
const iso = d => d.toISOString().slice(0, 10), D = s => new Date(s + 'T00:00:00Z');
const val = s => Math.round((100 + +s.slice(5, 7) + +s.slice(8, 10) / 100) * 100) / 100;
function jours(a, b, keep) { const out = []; for (let d = D(a); d <= D(b); d.setUTCDate(d.getUTCDate() + 1)) { const s = iso(d); if (keep(d)) out.push({ date: s, value: val(s) }); } return out; }
const ouvres = d => d.getUTCDay() !== 0 && d.getUTCDay() !== 6;
const PTS = jours('2023-01-02', '2026-08-31', ouvres);
const snapshot = JSON.stringify(PTS);
// attendus indépendants
const inRange = (a, b) => PTS.filter(p => p.date >= a && p.date <= b);
function lastPer(list, keyFn) { const m = new Map(); list.forEach(p => m.set(keyFn(p.date), p)); return [...m.values()]; }
const kMonth = s => s.slice(0, 7), kYear = s => s.slice(0, 4), kQuarter = s => s.slice(0, 4) + 'Q' + Math.floor((+s.slice(5, 7) - 1) / 3);
const kWeek = s => { const d = D(s), dow = (d.getUTCDay() + 6) % 7; d.setUTCDate(d.getUTCDate() - dow); return iso(d); };   // lundi de la semaine
function ev(spec, today, pts, extra) { window.TRAME_PARIS_TODAY = today; return DS.evaluateChart(Object.assign(DS.defaultChartSpec(), spec), pts || PTS, Object.assign({ frequency: 'daily' }, extra || {})); }

// 1. 5A variable, mensuelle (réglage par défaut du POC) : historique partiel signalé, dernier point de chaque mois
let r = ev({ freq: 'monthly' }, '2026-08-31');   // P12-16 : le défaut d'une série neuve est désormais « source » ; la mensuelle de ce cas du POC n°20 est CHOISIE explicitement
let exp = lastPer(inRange('2021-08-31', '2026-08-31'), kMonth);
ok(r.a === '2021-08-31' && r.b === '2026-08-31', '5A : bornes depuis aujourd’hui (Paris)', [r.a, r.b]);
ok(JSON.stringify(r.points) === JSON.stringify(exp) && r.value === 44, '5A mensuelle : 44 points = dernière observation réelle de chaque mois', r.value);
ok(r.notes.some(n => /historique partiel/.test(n)), '5A : historique partiel signalé', r.notes);
ok(r.rule.kind === 'offset' && r.rule.n === 5 && r.rule.unit === 'years' && !r.rule.end && r.frequency === 'monthly', '5A : règle enregistrée', r.rule);
// 2. 5A -> 1A (deux bornes relatives indépendantes)
r = ev({ preset: 'custom', startN: 5, startU: 'y', endN: 1, endU: 'y', freq: 'monthly' }, '2026-08-31');
exp = lastPer(inRange('2021-08-31', '2025-08-31'), kMonth);
ok(r.a === '2021-08-31' && r.b === '2025-08-31' && JSON.stringify(r.points) === JSON.stringify(exp), '5A -> 1A : fin relative', [r.a, r.b, r.value]);
ok(r.last.observed === '2025-08-29' && r.rule.end.n === 1 && r.rule.end.unit === 'years', '5A -> 1A : dernière donnée réelle (vendredi 29/08/2025), end enregistrée', r.last);
// 3. Fréquences sur 1 an
const A = '2025-08-31', B = '2026-08-31', raw1 = inRange(A, B);
for (const [f, key] of [['source', null], ['daily', null], ['weekly', kWeek], ['monthly', kMonth], ['quarterly', kQuarter], ['yearly', kYear]]) {
  r = ev({ preset: '1y', startN: 1, startU: 'y', freq: f }, B);
  const e = key ? lastPer(raw1, key) : raw1;
  ok(JSON.stringify(r.points) === JSON.stringify(e), 'fréquence ' + f + ' : ' + e.length + ' points', [r.value, e.length]);
}
// fréquence plus fine que la source : aucun point créé (série mensuelle)
const MENS = lastPer(PTS, kMonth);
r = ev({ preset: '1y', startN: 1, startU: 'y', freq: 'weekly' }, B, MENS, { frequency: 'monthly' });
ok(r.value === lastPer(MENS.filter(p => p.date >= A && p.date <= B), kWeek).length && r.points.every(p => MENS.some(q => q.date === p.date && q.value === p.value)), 'hebdomadaire sur série mensuelle : aucun point inventé', r.value);
// semaine ISO à cheval sur deux années : 29/12/2025 (lundi) -> 04/01/2026
r = ev({ kind: 'fixed', preset: 'custom', fixedStart: '2025-12-22', fixedEnd: '2026-01-11', freq: 'weekly' }, B);
ok(JSON.stringify(r.points.map(p => p.date)) === JSON.stringify(['2025-12-26', '2026-01-02', '2026-01-09']), 'semaine ISO lundi -> dimanche à cheval sur l’année', r.points.map(p => p.date));
// 4. YTD : nouveau (1er janvier) / ancien enregistré (31/12 N-1 conservé)
r = ev({ preset: 'ytd', startN: 0, startU: 'ytd', freq: 'monthly' }, B);
ok(r.a === '2026-01-01' && r.points[0].date === '2026-01-30', 'YTD P10-25 : depuis le 1er janvier', [r.a, r.points[0]]);
r = ev({}, B, null, { keep: { rule: { kind: 'ytd' } } });
ok(r.a === '2025-12-31' && r.points[0].date === '2025-12-31' && r.value === 9, 'YTD historique enregistré (sans fréquence) : 31/12 N-1 et réduction mensuelle conservés', [r.a, r.value]);
// 5. Dates fixes : identiques à deux dates de Paris ; variable : suit Paris
const fixe = { kind: 'fixed', preset: 'custom', fixedStart: '2024-03-01', fixedEnd: '2024-06-30', freq: 'monthly' };
const f1 = ev(fixe, '2026-08-31'), f2 = ev(fixe, '2026-08-15');
ok(f1.a === f2.a && f1.b === f2.b && f1.value === f2.value && f1.value === 4 && f1.rule.reference === '2024-06-30', 'dates fixes conservées', [f1.a, f1.b, f1.value]);
const v1 = ev({ preset: '1m', startN: 1, startU: 'm', freq: 'source' }, '2026-08-31'), v2 = ev({ preset: '1m', startN: 1, startU: 'm', freq: 'source' }, '2026-07-31');
ok(v1.a === '2026-07-31' && v2.a === '2026-06-30' && v2.b === '2026-07-31', 'variable : suit la date de Paris (fin de mois)', [v1.a, v2.a, v2.b]);
// 6. Invalides et données manquantes
ok(ev({ preset: 'custom', startN: 1, startU: 'm', endN: 3, endU: 'm' }, B).errors.length > 0, 'début après la fin : refus');
ok(ev({ preset: 'custom', startN: 0, startU: 'd' }, B).errors.length > 0, 'début à 0 jour : refus (période d’un graphique)');
ok(ev({ kind: 'fixed', preset: 'custom', fixedStart: '2026-08-01', fixedEnd: '2026-09-30' }, B).errors.length > 0, 'fin fixe future : refus');
ok(ev({ kind: 'fixed', preset: 'custom', fixedStart: '2010-01-01', fixedEnd: '2012-12-31' }, B).errors.some(e => /Aucune observation/.test(e)), 'aucune observation dans la période : erreur, rien d’inventé');
const TROU = PTS.filter(p => p.date < '2026-03-02' || p.date > '2026-03-31');
r = ev({ preset: '6m', startN: 6, startU: 'm', freq: 'source' }, B, TROU);
ok(r.notes.some(n => /données manquantes/.test(n)) && !r.points.some(p => p.date.startsWith('2026-03')), 'trou de mars : signalé, aucun point de mars', r.notes);
// 7. Changement d'heure / passage d'année (dates calendaires pures) ; rétrocompatibilité ancienne règle offset sans fréquence
r = ev({ kind: 'fixed', preset: 'custom', fixedStart: '2025-10-24', fixedEnd: '2025-10-28', freq: 'source' }, B);
ok(JSON.stringify(r.points.map(p => p.date)) === JSON.stringify(['2025-10-24', '2025-10-27', '2025-10-28']), 'changement d’heure (26/10) : dates calendaires exactes', r.points.map(p => p.date));
const ancien = TD.periodPoints(PTS, TD.chartPeriod({ kind: 'offset', n: 1, unit: 'years' }, null), { frequency: 'daily' });
r = ev({}, B, null, { keep: { rule: { kind: 'offset', n: 1, unit: 'years' } } });
ok(JSON.stringify(r.points) === JSON.stringify(ancien.points) && r.frequency === null, 'ancienne règle offset sans fréquence : points identiques au moteur P9-07', r.value);
// 8. Aller-retour réglage <-> contrat ; source jamais modifiée
for (const s of [{ preset: '3y', startN: 3, startU: 'y' }, { preset: 'custom', startN: 2, startU: 'w', endN: 1, endU: 'w', freq: 'weekly' }, { preset: 'ytd', startN: 0, startU: 'ytd', freq: 'quarterly' }, fixe]) {
  const spec = Object.assign(DS.defaultChartSpec(), s), cr = DS.chartRule(spec), back = DS.chartSpec(cr.rule, cr.frequency), cr2 = DS.chartRule(back);
  ok(JSON.stringify(cr2) === JSON.stringify(cr), 'aller-retour contrat ' + JSON.stringify(cr.rule), [cr, cr2]);
}
ok(JSON.stringify(PTS) === snapshot, 'observations sources jamais modifiées');
console.log(fails ? fails + ' ÉCHEC(S)' : 'TOUT PASSE');
process.exit(fails ? 1 : 0);
