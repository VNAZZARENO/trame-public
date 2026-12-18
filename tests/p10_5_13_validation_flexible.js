/* P10.5-13 — sélections synthétiques. Aucune source réelle. Le drapeau flexible n'est pas le chemin par défaut. */
const fs = require('fs');
const vm = require('vm');
const path = require('path');
const root = path.resolve(__dirname, '..');
const sandbox = { console: console };
sandbox.window = sandbox;
vm.createContext(sandbox);
['static/js/atelier/table-data.js', 'static/js/atelier/date-selection.js', 'static/js/atelier/table-dates-step.js'].forEach(function (rel) {
  vm.runInContext(fs.readFileSync(path.join(root, rel), 'utf8'), sandbox, { filename: rel });
});
const TD = sandbox.DeckMaker.tableData;
const DS = sandbox.DeckMaker.dateSelection;
const UI = sandbox.DeckMaker.tableDatesStep;
const TODAY = '2026-11-30';
sandbox.TRAME_PARIS_TODAY = TODAY;
let failed = 0;
function check(name, ok, detail) {
  if (!ok) failed += 1;
  console.log((ok ? 'PASS' : 'FAIL') + '  ' + name + (detail ? '  ' + detail : ''));
}
function level(spec, points, flexible) {
  return DS.evaluate(Object.assign(DS.defaultSpec(), spec), points, { frequency: 'daily', flexible: !!flexible });
}
function chart(spec, points, flexible) {
  return DS.evaluateChart(Object.assign(DS.defaultChartSpec(), spec), points, { frequency: 'daily', flexible: !!flexible });
}
const full = [];
for (let d = 1; d <= 30; d++) full.push({ date: '2026-11-' + String(d).padStart(2, '0'), value: 100 + d });
const ytd = { kind: 'rolling', preset: 'ytd', startN: 0, startU: 'ytd', endN: 0, endU: 'd', freq: 'daily', perf: true };

const okChart = chart(ytd, full, true);
check('1 graphique complet sans confirmation', okChart.value > 0 && !(okChart.confirmations || []).length && !okChart.errors.length);
const okLevel = level({ perf: false, kind: 'fixed', preset: 'custom', fixedStart: '2026-11-30', fixedEnd: '2026-11-30', threshold: 7 }, full, true);
check('1 niveau exact sans confirmation', okLevel.value === 130 && !(okLevel.confirmations || []).length && okLevel.observation.observed === '2026-11-30');

const within = full.filter(function (p) { return p.date <= '2026-11-27'; });
const ytdWithin = chart(ytd, within, true);
check('2 écart de 3 j dans le seuil quotidien : validation normale', ytdWithin.value > 0 && !(ytdWithin.confirmations || []).length && ytdWithin.points[ytdWithin.points.length - 1].date === '2026-11-27');
const stale = full.filter(function (p) { return p.date <= '2026-11-20'; });
const ytdLate = chart(ytd, stale, true);
const ytdStrict = chart(ytd, stale, false);
check('2 YTD au-delà du seuil : strict refuse, flexible confirme', ytdStrict.value === null && ytdLate.value > 0 && ytdLate.confirmations.length === 1);
check('2 dernière observation réelle, pas de point au 30/11', ytdLate.points[ytdLate.points.length - 1].date === '2026-11-20' && ytdLate.points.every(function (p) { return p.date <= '2026-11-20' && p.value === 100 + Number(p.date.slice(8)); }));
check('2 dates demandée et effective distinctes', ytdLate.b === TODAY && ytdLate.confirmations[0].requested === TODAY && ytdLate.confirmations[0].observed === '2026-11-20' && ytdLate.confirmations[0].gapDays === 10);

const holes = [{ date: '2026-11-01', value: 10 }, { date: '2026-11-10', value: 12 }, { date: '2026-11-27', value: 14 }];
const holed = chart({ kind: 'fixed', preset: 'custom', fixedStart: '2026-11-01', fixedEnd: TODAY, freq: 'daily' }, holes, true);
const holeDates = holed.points.map(function (p) { return p.date; });
check('3 aucune date inventée', holed.errors.length === 0 && holeDates.join() === '2026-11-01,2026-11-10,2026-11-27' && holeDates.indexOf('2026-11-05') < 0 && holeDates.indexOf(TODAY) < 0);

const oldEnd = chart(ytd, [{ date: '2026-01-02', value: 50 }, { date: '2026-11-01', value: 80 }], true);
check('4 fin trop ancienne distinguée', oldEnd.confirmations && oldEnd.confirmations[0].requested === TODAY && oldEnd.confirmations[0].observed === '2026-11-01' && oldEnd.confirmations[0].gapDays === 29 && oldEnd.points.every(function (p) { return p.date !== TODAY; }));

const perfPts = [{ date: '2025-12-01', value: 100 }, { date: '2026-11-20', value: 110 }];
const perfSpec = { perf: true, kind: 'fixed', preset: 'custom', fixedStart: '2026-01-01', fixedEnd: TODAY, threshold: 7 };
const perfFlex = level(perfSpec, perfPts, true);
const perfStrict = level(perfSpec, perfPts, false);
check('5 performance partielle calculée sur les bornes réelles', perfStrict.value === null && Math.abs(perfFlex.value - 0.1) < 1e-12);
check('5 dates demandées conservées', perfFlex.performance.start.requested === '2026-01-01' && perfFlex.performance.start.observed === '2025-12-01' && perfFlex.performance.end.requested === TODAY && perfFlex.performance.end.observed === '2026-11-20' && perfFlex.performance.maxAgeDays === 7);
check('5 même observation aux deux bornes : blocage', level({ perf: true, kind: 'fixed', preset: 'custom', fixedStart: '2026-11-25', fixedEnd: TODAY, threshold: 7 }, [{ date: '2026-11-20', value: 110 }], true).value === null);
check('5 début postérieur au demandé : pas d’observation future', level({ perf: true, kind: 'fixed', preset: 'custom', fixedStart: '2026-01-01', fixedEnd: TODAY, threshold: 7 }, [{ date: '2026-02-01', value: 100 }, { date: '2026-11-20', value: 110 }], true).value === null);

check('6 aucune observation : blocage', level({ perf: false, kind: 'fixed', preset: 'custom', fixedStart: TODAY, threshold: 7 }, [], true).value === null);
check('7 valeur initiale nulle : blocage', level({ perf: true, kind: 'fixed', preset: 'custom', fixedStart: '2026-11-01', fixedEnd: '2026-11-20', threshold: 7 }, [{ date: '2026-11-01', value: 0 }, { date: '2026-11-20', value: 5 }], true).value === null);
check('8 valeur invalide : blocage même en flexible', TD.observe([{ date: TODAY, value: null }], TODAY, { frequency: 'daily', flexible: true }).error && !TD.observe([], TODAY, { frequency: 'daily', flexible: true }).value);
check('8 défaut strict inchangé', TD.resolve({ kind: 'report' }, stale, { frequency: 'daily' }).code === 'stale' && !TD.resolve({ kind: 'report' }, stale, { frequency: 'daily', flexible: true }).error);

const summary = DS.partialSummary([
  { key: 'a', name: 'Série A', seriesId: 'synth|A|px', spec: ytd, ev: ytdLate },
  { key: 'b', name: 'Série B', seriesId: 'synth|B|px', spec: perfSpec, ev: perfFlex }
]);
check('9 un seul récapitulatif', summary.lines.length === 3 && summary.explanation && summary.contractBlock === true);

const saved = { dateRule: perfFlex.rules.end, observation: { requested: perfFlex.observation.requested, observed: perfFlex.observation.observed }, value: perfFlex.last.value, performance: perfFlex.performance };
check('13 provenance et dates conservées', saved.dateRule.kind === 'fixed' && saved.observation.requested === TODAY && saved.observation.observed === '2026-11-20' && saved.observation.observed <= saved.observation.requested && saved.value === 110 && saved.performance.start.requested !== saved.performance.start.observed);

const before = TD.resolve({ kind: 'report' }, stale, { frequency: 'daily' });
const after = TD.resolve({ kind: 'report' }, stale.concat([{ date: TODAY, value: 140 }]), { frequency: 'daily' });
check('14 actualisation stricte : ancienne refusée, nouvelle observation retenue', !!before.error && after.observed === TODAY && after.value === 140 && !after.confirmable);

function mockDocument() {
  const buttons = {
    no: { focus() {}, fn: {}, addEventListener(t, fn) { this.fn[t] = fn; } },
    yes: { focus() {}, fn: {}, addEventListener(t, fn) { this.fn[t] = fn; } }
  };
  const nodes = [];
  sandbox.document = {
    addEventListener() {},
    removeEventListener() {},
    body: { appendChild() {} },
    createElement() {
      const node = {
        className: '', listeners: {}, setAttribute() {}, appendChild() {},
        addEventListener(t, fn) { this.listeners[t] = fn; },
        querySelector(sel) { return buttons[sel.indexOf('no') >= 0 ? 'no' : 'yes']; }
      };
      nodes.push(node);
      return node;
    }
  };
  return { buttons: buttons, box: function () { return nodes[nodes.length - 1]; } };
}

const dom = mockDocument();
const opCancel = {};
const rowsCancel = function () { return [{ key: 'a', seriesId: 'synth|A|px', ev: ytdLate }]; };
const cancel = UI.confirmPartial(opCancel, rowsCancel);
dom.buttons.no.fn.click();
cancel.then(function (state) {
  check('10 annulation : aucune confirmation mémorisée', state === 'cancel' && opCancel.partialStamp == null);
  const opYes = {};
  const yes = UI.confirmPartial(opYes, rowsCancel);
  dom.buttons.yes.fn.click();
  return yes.then(function (state2) {
    check('11 confirmation liée aux observations réelles', state2 === 'go' && opYes.partialStamp === DS.partialStamp(rowsCancel()));
    check('11 seconde confirmation inutile pour les mêmes observations', UI.confirmPartial(opYes, rowsCancel) === null);
    const opStale = {};
    let current = ytdLate;
    const read = function () { return [{ key: 'a', seriesId: 'synth|A|px', ev: current }]; };
    const stale = UI.confirmPartial(opStale, read);
    current = okChart;
    dom.buttons.yes.fn.click();
    return stale.then(function (state3) {
      check('12 confirmation invalidée si les observations changent', state3 === 'stale' && opStale.partialStamp == null && /changé/.test(opStale.error || ''));
      const stampA = DS.partialStamp([{ key: 'a', seriesId: 'synth|A|px', ev: ytdLate }]);
      const stampB = DS.partialStamp([{ key: 'a', seriesId: 'synth|B|px', ev: ytdLate }]);
      check('12 une autre source change l’empreinte', stampA !== stampB);
      console.log(failed ? ('ECHEC ' + failed) : 'OK');
      process.exit(failed ? 1 : 0);
    });
  });
}).catch(function (err) {
  console.log('FAIL  exception  ' + err.stack);
  process.exit(1);
});
