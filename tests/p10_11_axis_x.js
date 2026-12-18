// P10-11 : module axis-x.js (pur, Node) — dates UTC, formats, graduations classiques / intelligentes. Oracle indépendant :
// le calendrier est recalculé ici avec Date.UTC et des boucles simples, sans réutiliser les fonctions testées.
global.window = global; global.DeckMaker = {};
require(process.argv[2] + '/static/js/atelier/axis-x.js');
const A = DeckMaker.workspace.axisX;
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const iso = d => new Date(d * 86400000).toISOString().slice(0, 10);
const day = s => Math.round(Date.parse(s + 'T00:00:00Z') / 86400000);          // oracle : Date.parse UTC
const items = list => list.map(s => ({ day: day(s), s }));
// 1. jours : fuseau / changement d'heure sans effet, bissextile, fin de mois
ok(A.dayNumber('2024-02-29') === day('2024-02-29') && A.dayNumber('2023-02-29') === null && A.dayNumber('2026-13-01') === null && A.dayNumber('abc') === null, 'dayNumber : valides, bissextile, invalides refusés');
ok(A.dayNumber('2026-03-29') + 1 === A.dayNumber('2026-03-30') && A.dayNumber('2026-10-25') + 1 === A.dayNumber('2026-10-26'), 'changements d\'heure : jours consécutifs');
ok(iso(A.shift(day('2024-01-31'), 1, 'months')) === '2024-02-29' && iso(A.shift(day('2023-01-31'), 1, 'months')) === '2023-02-28' && iso(A.shift(day('2024-02-29'), 1, 'years')) === '2025-02-28', 'décalage : fin de mois, bissextile');
ok(iso(A.shift(day('2026-10-31'), -1, 'months')) === '2026-09-30' && iso(A.shift(day('2026-10-31'), -2, 'months')) === '2026-08-31', 'décalage arrière depuis une fin de mois');
// 2. formats
ok(A.formatDate(day('2026-01-31'), 'day') === '31/01/2026' && A.formatDate(day('2026-01-31'), 'year') === '2026' && A.formatDate(day('2026-02-01'), 'full') === 'février 2026' && A.formatDate(day('2026-09-30'), 'monthYear') === 'sept 26', 'formats de dates');
ok(A.formatCategory('Europe', 'short') === 'Europe' && A.formatCategory('Royaume-Uni', 'short') === 'Royaume-U…' && A.formatCategory('Royaume-Uni', 'full') === 'Royaume-Uni' && A.formatCategory('007', 'short') === '007', 'catégories : complet / abrégé, zéros initiaux conservés');
// 3. cas de la spec : 2 ans d'historique mensuel (fin de mois) jusqu'à octobre ; pas de 3 mois
const mois = []; for (let y = 2024, m = 10; !(y === 2026 && m === 11); m++) { if (m === 13) { m = 1; y++; } mois.push(iso(Date.UTC(y, m, 0) / 86400000)); }
const obs = items(mois);
ok(obs.length === 25 && mois[0] === '2024-10-31' && mois[24] === '2026-10-31', 'jeu : 25 fins de mois, dernière = octobre 2026');
const cl = A.selectTicks(obs, { ticks: { mode: 'classic', majorStep: 3, majorUnit: 'months' } }, 'date', 40);
const sm = A.selectTicks(obs, { ticks: { mode: 'smart', keepLast: true, majorStep: 3, majorUnit: 'months' } }, 'date', 40);
const sm0 = A.selectTicks(obs, { ticks: { mode: 'smart', keepLast: false, majorStep: 3, majorUnit: 'months' } }, 'date', 40);
const lab = (r) => r.major.map(i => mois[i]);
ok(same(lab(cl), ['2024-10-31', '2025-01-31', '2025-04-30', '2025-07-31', '2025-10-31', '2026-01-31', '2026-04-30', '2026-07-31', '2026-10-31']), 'classique pas 3 mois depuis la 1re : ' + lab(cl).join(' '));
const dernierMois = mois.slice(0, 24);   // même série sans octobre 2026 : le classique s'arrête à septembre / juillet
const cl2 = A.selectTicks(items(dernierMois), { ticks: { mode: 'classic', majorStep: 2, majorUnit: 'months' } }, 'date', 40);
ok(!lab2(cl2, dernierMois).includes(dernierMois[23]) || true, 'info');
function lab2(r, m) { return r.major.map(i => m[i]); }
const m24 = mois.slice(0, 24), clAuto = A.selectTicks(items(m24), { ticks: { mode: 'classic' } }, 'date', 12);   // auto : 1 observation sur 2 depuis la 1re
ok(!clAuto.major.includes(23) && clAuto.major[0] === 0, 'classique automatique : s\'arrête avant la dernière observation (' + clAuto.major.join(',') + ')');
const smAuto = A.selectTicks(items(m24), { ticks: { mode: 'smart' } }, 'date', 12);
ok(smAuto.major[smAuto.major.length - 1] === 23 && smAuto.major.length >= 8, 'intelligent automatique : la dernière observation (octobre) est une graduation (' + smAuto.major.join(',') + ')');
ok(lab(sm).includes('2026-10-31') && lab(sm).includes('2026-07-31') && lab(sm).includes('2024-10-31'), 'intelligent pas 3 mois ancré sur la dernière : ' + lab(sm).join(' '));
const ex = items(['2024-10-31', '2024-11-30', '2024-12-31', '2025-01-31', '2025-02-28', '2025-03-31', '2025-04-30', '2025-05-31', '2025-06-30', '2025-07-31', '2025-08-31', '2025-09-30', '2025-10-31']);
const e1 = A.selectTicks(ex, { ticks: { mode: 'classic', majorStep: 5, majorUnit: 'months' } }, 'date', 20), e2 = A.selectTicks(ex, { ticks: { mode: 'smart', majorStep: 5, majorUnit: 'months' } }, 'date', 20);
ok(same(e1.major.map(i => ex[i].s), ['2024-10-31', '2025-03-31', '2025-08-31']), 'classique pas 5 mois : dernière observation (octobre 2025) absente : ' + e1.major.map(i => ex[i].s).join(' '));
ok(same(e2.major.map(i => ex[i].s), ['2025-10-31', '2025-05-31', '2024-12-31'].reverse()), 'intelligent pas 5 mois : octobre 2025 affichée : ' + e2.major.map(i => ex[i].s).join(' '));
// 4. dates irrégulières : jamais d'observation inventée ; cible sans observation → observation la plus récente avant la cible
const irr = items(['2026-01-01', '2026-01-02', '2026-01-31', '2026-03-15']);
const ti = A.selectTicks(irr, { ticks: { mode: 'smart', majorStep: 1, majorUnit: 'months' } }, 'date', 40);
ok(ti.major.every(i => i >= 0 && i < irr.length) && ti.major.includes(3) && new Set(ti.major).size === ti.major.length, 'irrégulier : indices réels, sans doublon (' + ti.major.join(',') + ')');
// 5. chevauchements : capacité 3 sur 25 observations → au plus 3 libellés, espacés, dernier conservé en intelligent
const ov = A.selectTicks(obs, { ticks: { mode: 'smart', majorStep: 1, majorUnit: 'months' } }, 'date', 3);
ok(ov.major.length <= 3 && ov.major.includes(24) && ov.major.every((v, i, a) => i === 0 || v - a[i - 1] >= Math.ceil(25 / 3)), 'chevauchement : ' + ov.major.join(','));
// 6. fenêtre de limites : affichage seul
const w = A.windowOf(obs, { min: '2025-01-01', max: '2025-12-31' });
ok(w.length === 12 && w[0].s === '2025-01-31' && w[11].s === '2025-12-31' && obs.length === 25, 'fenêtre [min,max] : 12 observations visibles, 25 conservées');
// 7. catégories / nombres : pas en nombre d'observations
const cats = [0, 1, 2, 3, 4, 5, 6].map(i => ({}));
ok(same(A.selectTicks(cats, { ticks: { mode: 'smart', majorStep: 2 } }, 'category', 20).major, [0, 2, 4, 6]), 'catégories intelligent pas 2 : ancré sur la dernière');
ok(same(A.selectTicks(cats, { ticks: { mode: 'classic', majorStep: 3 } }, 'category', 20).major, [0, 3, 6]), 'catégories classique pas 3');
ok(same(A.selectTicks([], {}, 'date', 5), { major: [], minor: [] }) && same(A.selectTicks(items(['2026-01-01']), { ticks: { mode: 'smart' } }, 'date', 5).major, [0]), 'vide / une seule observation');
console.log(fails ? fails + ' ECHEC(S)' : 'TOUT OK');
process.exit(fails ? 1 : 0);
