/* P12-08 — moteur natif Niveau/Performances. Oracle = division indépendante, pas un second appel du même calcul. */
'use strict';
const assert = require('assert');
const path = require('path');
global.window = global;
global.TRAME_PARIS_TODAY = '2026-08-31';
const base = path.join(__dirname, '..', 'static', 'js', 'atelier');
for (const f of ['table-data.js', 'date-selection.js', 'period-performance.js', 'perf-mode.js']) require(path.join(base, f));
const DM = global.DeckMaker;
const DS = DM.dateSelection, PM = DM.perfMode;

function ratio(fin, debut) { return fin / debut - 1; }
function dernier(points, jour) {
  let p = null;
  for (const x of points) if (x.date <= jour && (!p || x.date > p.date)) p = x;
  return p;
}

const FIXES = [{ date: '2026-06-30', value: 101.5 }, { date: '2026-08-31', value: 104.75 }];
const ATTENDU_FIXE = ratio(104.75, 101.5);
const info = { field: 'NAV', metadata: { observationFrequency: 'monthly', currency: 'EUR' } };

function specFixe() {
  const s = DS.defaultSpec();
  s.perf = true; s.kind = 'fixed'; s.preset = 'custom'; s.fixedStart = '2026-06-30'; s.fixedEnd = '2026-08-31'; s.threshold = 45;
  return s;
}
const ev = DS.evaluate(specFixe(), FIXES, { frequency: 'monthly', source: PM.sourceDe(info), reporting: '2026-08-31' });
assert.strictEqual(ev.value, ATTENDU_FIXE, 'performance relative = fin / début − 1');
assert.strictEqual(ev.performance.start.value, 101.5);
assert.strictEqual(ev.performance.end.value, 104.75);
assert.strictEqual(ev.performance.version, 'level-return-2');

const neg = [{ date: '2026-06-30', value: -20 }, { date: '2026-08-31', value: -10 }];
const evNeg = DS.evaluate(specFixe(), neg, { frequency: 'monthly', source: PM.sourceDe(info) });
assert.strictEqual(evNeg.value, ratio(-10, -20));

const zero = DS.evaluate(specFixe(), [{ date: '2026-06-30', value: 0 }, { date: '2026-08-31', value: 5 }], { frequency: 'monthly', source: PM.sourceDe(info) });
assert.strictEqual(zero.value, null);

const trou = [{ date: '2026-06-28', value: 50 }, { date: '2026-06-30', value: 80 }];
const jour = '2026-06-29';
const oracle = dernier(trou, jour);
assert.strictEqual(oracle.date, '2026-06-28');
const specNiveau = DS.fromRules({ kind: 'fixed', date: jour }, null, false, 45);
const evTrou = DS.evaluate(specNiveau, trou, { frequency: 'daily', source: PM.sourceDe({ field: 'PX', metadata: { observationFrequency: 'daily' } }) });
assert.strictEqual(evTrou.value, oracle.value);

assert.ok(PM.refuserConvention('performances', 'absolue'));
assert.ok(PM.refuserConvention('performances', 'points-de-base'));
assert.strictEqual(PM.refuserConvention('performances', 'relative'), null);
assert.ok(PM.specDe({ mode: 'performances', convention: 'relative' }).error);

function cellule(id, sid, regle) {
  return { row: 'r' + id, col: 'c1', name: 'r' + id + '/c1', present: true, excel: false, covered: false, formula: null, value: 1,
    binding: { bindingId: 'b' + id, role: 'cell', seriesId: sid, universeId: 'u', dateRule: regle } };
}
const cells = [];
for (let i = 1; i <= 30; i++) cells.push(cellule(i, i % 2 ? 'fixture_fonds|ZZF01 XX|NAV' : 'fixture_fonds|ZZF02 XX|NAV', { kind: 'latest' }));
cells.push({ row: 'rx', col: 'c1', name: 'rx/c1', present: true, excel: false, covered: false, formula: null, value: null, binding: null });
const points = { 'fixture_fonds|ZZF01 XX|NAV': FIXES, 'fixture_fonds|ZZF02 XX|NAV': [{ date: '2026-06-30', value: 11 }, { date: '2026-08-31', value: 15 }] };
const infos = {};
Object.keys(points).forEach(function (id) { infos[id] = info; });
const demande = { mode: 'performances', convention: 'relative', spec: specFixe() };
const bloque = PM.resoudre(cells, demande, { confirmer: false, points: points, infos: infos });
assert.strictEqual(bloque.attente, true);
assert.ok(!bloque.items);
const ok = PM.resoudre(cells, demande, { confirmer: true, points: points, infos: infos });
assert.strictEqual(ok.items.length, 30);
ok.items.forEach(function (it, i) {
  const sid = cells[i].binding.seriesId;
  const src = points[sid];
  const attendu = ratio(src[1].value, src[0].value);
  assert.strictEqual(it.value, attendu);
  assert.strictEqual(it.seriesId, sid);
  assert.strictEqual(it.performance.start.value, src[0].value);
  assert.strictEqual(it.performance.end.value, src[1].value);
});
assert.ok(ok.exclus.some(function (x) { return x.name === 'rx/c1'; }));

const formule = Object.assign({}, cells[0], { formula: { expr: '=1+1' }, name: 'formule' });
assert.strictEqual(PM.classe(formule).ok, false);

assert.ok(PM.entierSaisi('').error && PM.entierSaisi('').n === undefined);
assert.ok(PM.entierSaisi('1.5').error);
assert.ok(PM.entierSaisi('36501').error);
assert.strictEqual(PM.entierSaisi('0').n, 0);
assert.strictEqual(PM.entierSaisi('5').n, 5);
assert.ok(PM.dateSaisie('').error);
assert.ok(PM.dateSaisie('2026-02-31').error);
assert.strictEqual(PM.dateSaisie('2026-06-30').date, '2026-06-30');

const zeroSerie = 'fixture_fonds|ZZF00 XX|NAV';
const melange = [cellule(1, 'fixture_fonds|ZZF01 XX|NAV', { kind: 'latest' }), cellule(2, zeroSerie, { kind: 'latest' })];
const pointsZ = Object.assign({}, points, { [zeroSerie]: [{ date: '2026-06-30', value: 0 }, { date: '2026-08-31', value: 5 }] });
const infosZ = Object.assign({}, infos, { [zeroSerie]: info });
const partiel = PM.resoudre(melange, demande, { confirmer: true, points: pointsZ, infos: infosZ });
assert.strictEqual(partiel.attente, true);
assert.ok(!partiel.items);
const borne = PM.resoudre(melange, demande, { confirmer: true, perimetre: partiel.perimetre, points: pointsZ, infos: infosZ });
assert.strictEqual(borne.items.length, 1);
assert.strictEqual(borne.items[0].seriesId, 'fixture_fonds|ZZF01 XX|NAV');
assert.strictEqual(borne.items[0].value, ATTENDU_FIXE);
const autre = PM.resoudre(melange, demande, { confirmer: true, perimetre: 'perime', points: pointsZ, infos: infosZ });
assert.strictEqual(autre.attente, true);
assert.ok(!autre.items);

const sceauBase = { slideId: 's', projetId: 'p', reportingDate: '1999-01-01', element: { elementId: 'e' }, refs: [{ ligne: 'r1', colonne: 'c1' }], cells: [cellule(1, 'fixture_fonds|ZZF01 XX|NAV', { kind: 'latest' })] };
const s0 = PM.sceau(sceauBase);
const lie = JSON.parse(JSON.stringify(sceauBase));
lie.cells[0].binding.seriesId = 'autre';
assert.notStrictEqual(PM.sceau(lie), s0);
const regle = JSON.parse(JSON.stringify(sceauBase));
regle.cells[0].binding.dateRule = { kind: 'fixed', date: '2026-06-30' };
assert.notStrictEqual(PM.sceau(regle), s0);
const proj = JSON.parse(JSON.stringify(sceauBase));
proj.projetId = 'q';
assert.notStrictEqual(PM.sceau(proj), s0);

const redevenu = Object.assign({}, pointsZ, {});
redevenu[zeroSerie] = FIXES;
const elargi = PM.resoudre(melange, demande, { confirmer: true, perimetre: partiel.perimetre, points: redevenu, infos: infosZ });
assert.strictEqual(elargi.attente, true);
assert.ok(!elargi.items);
const confirme = PM.resoudre(melange, demande, { confirmer: true, perimetre: elargi.perimetre, points: redevenu, infos: infosZ });
assert.strictEqual(confirme.items.length, 2);

const couv = JSON.parse(JSON.stringify(sceauBase));
couv.cells[0].covered = true;
assert.notStrictEqual(PM.sceau(couv), s0);
const xl = JSON.parse(JSON.stringify(sceauBase));
xl.cells[0].excel = true;
assert.notStrictEqual(PM.sceau(xl), s0);
const srcA = JSON.parse(JSON.stringify(sceauBase));
srcA.sources = [cellule(9, 'fixture_fonds|ZZF02 XX|NAV', { kind: 'latest' })];
const srcB = JSON.parse(JSON.stringify(srcA));
srcB.sources[0].binding.dateRule = { kind: 'ytd' };
assert.notStrictEqual(PM.sceau(srcA), PM.sceau(srcB));

console.log('p12_08_perf_mode', ATTENDU_FIXE);
