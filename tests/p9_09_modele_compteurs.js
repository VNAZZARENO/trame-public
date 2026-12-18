// P9-09 : compteurs du contrôle global sur le VRAI moteur de statuts (automation-status.js) et le VRAI module de contrôle.
// Une pastille par liaison ; sommes strictement cohérentes (projet = slides = objets = liaisons) ; Excel : statut réel, jamais vert d'office.
global.window = global; global.DeckMaker = {}; global.TRAME_PARIS_TODAY = '2026-08-31';   // P10-26 (D3) : ancre PIT Paris déterministe = date de la fixture
const base = process.argv[2];
for (const f of ['contrats.js', 'table-data.js', 'automation-status.js', 'automation-control.js']) require(base + '/static/js/atelier/' + f);
const S = DeckMaker.automationStatus, AC = DeckMaker.automationControl;
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const REP = '2026-08-31', DAYS = { OK: [['2026-08-31', 1]], WARN: [['2026-08-28', 1]] };
const BIND = (id, sid) => ({ bindingId: id, role: 'cell', label: id, seriesId: sid, dateRule: { kind: 'report' } });
function table(id, cells) {   // cells : [bindingId, seriesId]
  return { elementId: id, kind: 'table', name: 'Tab ' + id, bindings: cells.map(c => BIND(c[0], c[1])),
    content: { columns: cells.map((c, i) => ({ columnKey: 'c' + i, header: 'h' })), rows: [{ rowKey: 'r1', cells: Object.fromEntries(cells.map((c, i) => ['c' + i, { value: 1, bindingId: c[0] }])) }] } };
}
function chart(id, series) {   // parts d'anneau reliées (valeur = donnée du DataLoader)
  return { elementId: id, kind: 'chart', name: 'Graph ' + id, bindings: series.map((s, i) => ({ bindingId: id + 'b' + i, role: 'slice', label: s, seriesId: s, dateRule: { kind: 'report' } })),
    content: { series: [], slices: series.map((s, i) => ({ sliceKey: 'p' + i, label: s, bindingId: id + 'b' + i, value: 1 })) } };
}
const excel = id => ({ elementId: id, kind: 'table', name: 'Excel ' + id, excelLink: { automationId: 'a' + id, kind: 'table', source: {} }, bindings: [], content: { columns: [], rows: [] } });
const project = { reportingDate: REP, slides: [
  { slideId: 'S1', elements: [table('t1', [...Array(10)].map((_, i) => ['k' + i, 'OK' + i]).concat([['p1', 'PANNE'], ['p2', 'PANNE']]))] },
  { slideId: 'S2', elements: [chart('g1', ['OKA', 'OKB', 'WARN'])] },
  { slideId: 'S3', elements: [table('t3', [['z', 'OKZ']]), excel('x1'), excel('x2'), { elementId: 'm1', kind: 'shape', name: 'Forme', bindings: [], content: {} }] },
  { slideId: 'S4', elements: [] }] };
const series = { WARN: DAYS.WARN };
const wait = ms => new Promise(r => setTimeout(r, ms));
const mkEngine = () => S.create({ points: sid => sid === 'PANNE' ? Promise.reject(new Error('panne')) : Promise.resolve((series[sid] || DAYS.OK).map(p => ({ date: p[0], value: p[1] }))), series: () => ({ metadata: { observationFrequency: 'daily' } }) });
const X = [{ elementId: 'x1', name: 'Excel x1', status: 'ok', message: 'ok' }, { elementId: 'x2', name: 'Excel x2', status: 'neutral', message: 'non vérifié' }];
const sum = c => c.ok + c.warning + c.error + c.neutral + c.pending;
(async () => {
  const eng = mkEngine();
  eng.verifyAll(project);
  let ov = eng.overview(project, X);
  ok(ov.busy && ov.total.pending > 0 && ov.total.ok === 1 && ov.total.neutral === 1, 'pendant la lecture : aucune liaison TRAME n\'est verte (seul l\'objet Excel validé l\'est), Excel non vérifié = gris');
  await wait(60);
  ov = eng.overview(project, X);
  console.log(JSON.stringify(ov.total));
  ok(!ov.busy && ov.total.pending === 0, 'lectures terminées : plus rien en cours');
  ok(ov.total.error === 2 && ov.total.warning === 1, '2 liaisons en panne = 2 rouges ; retard = 1 orange');
  ok(sum(ov.total) === 12 + 3 + 1 + 2, 'total = 12 (tableau) + 3 (graphique) + 1 (cellule) + 2 objets Excel = 18 liaisons, une pastille chacune');
  const bySlides = ov.slides.reduce((a, s) => { Object.keys(s.counts).forEach(k => a[k] = (a[k] || 0) + s.counts[k]); return a; }, {});
  const byObjects = ov.slides.flatMap(s => s.objects).reduce((a, o) => { Object.keys(o.counts).forEach(k => a[k] = (a[k] || 0) + o.counts[k]); return a; }, {});
  const byItems = ov.slides.flatMap(s => s.objects).flatMap(o => o.items).reduce((a, i) => { a[i.status] = (a[i.status] || 0) + 1; return a; }, {});
  ok(JSON.stringify(bySlides) === JSON.stringify(ov.total) && ['ok', 'warning', 'error', 'neutral', 'pending'].every(k => byObjects[k] === ov.total[k] && (byItems[k] || 0) === ov.total[k]), 'projet = somme des slides = somme des objets = somme des liaisons');
  ok(ov.slides[0].counts.ok === 10 && ov.slides[0].counts.error === 2, 'slide 1 : 10 verts, 2 rouges');
  ok(ov.slides[1].counts.ok === 2 && ov.slides[1].counts.warning === 1, 'slide 2 : 2 verts, 1 orange');
  ok(ov.slides[2].counts.ok === 2 && ov.slides[2].counts.neutral === 1 && ov.slides[2].objects.length === 3, 'slide 3 : cellule verte + Excel vert + Excel gris ; la forme sans automatisation n\'a pas de ligne');
  ok(ov.slides[3].objects.length === 0 && sum(ov.slides[3].counts) === 0, 'slide sans automatisation : aucun compteur');
  ok(ov.total.ok === 14 && ov.total.warning === 1 && ov.total.error === 2 && ov.total.neutral === 1, 'totaux : 10 + 2 + 1 + 1 Excel = 14 verts, 1 orange, 2 rouges, 1 gris Excel non vérifié');
  // pas de double comptage : un objet Excel portant aussi des liaisons TRAME n'est compté que par Excel
  const dbl = JSON.parse(JSON.stringify(project)); dbl.slides[2].elements[1].bindings = [BIND('dbl', 'OKQ')]; dbl.slides[2].elements[1].content = table('q', [['dbl', 'OKQ']]).content;
  eng.verifyAll(dbl); await wait(60);
  ok(sum(eng.overview(dbl, X).total) === 18, 'aucun double comptage (objet Excel = une seule ligne)');
  // lectures mutualisées : une lecture par source, jamais doublée tant qu'elle est en vol
  let lectures = 0; const eng2 = S.create({ points: sid => { lectures++; return Promise.resolve(DAYS.OK.map(p => ({ date: p[0], value: p[1] }))); }, series: () => null });
  eng2.verifyAll(project); eng2.verifyAll(project); await wait(60);
  const sources = new Set(['PANNE', 'WARN', 'OKA', 'OKB', 'OKZ'].concat([...Array(10)].map((_, i) => 'OK' + i)));
  ok(lectures === sources.size, 'lectures mutualisées : ' + lectures + ' lecture(s) pour ' + sources.size + ' sources distinctes (deux vérifications consécutives = pas de doublon en vol)');
  // limite de lectures simultanées
  let enCours = 0, pic = 0; const eng3 = S.create({ points: () => { enCours++; pic = Math.max(pic, enCours); return wait(5).then(() => { enCours--; return DAYS.OK.map(p => ({ date: p[0], value: p[1] })); }); }, series: () => null });
  eng3.verifyAll(project, 3); await wait(200);
  ok(pic <= 3 && pic > 0, 'au plus 3 lectures simultanées (pic observé ' + pic + ')');
  // une identité non vérifiable ne devient jamais verte : le statut Excel est repris tel quel
  const ov2 = eng.overview(project, [{ elementId: 'x1', name: 'x', status: 'warning', message: 'm' }]);
  ok(ov2.slides[2].objects.filter(o => o.source === 'excel')[0].counts.ok === 0, 'Excel orange (identité ambiguë) : jamais compté vert');
  // gris affiché seulement s'il est supérieur à zéro
  ok(!AC.countersHtml({ ok: 1, warning: 0, error: 0, neutral: 0, pending: 0 }).includes('data-count="neutral"') && AC.countersHtml({ ok: 1, warning: 0, error: 0, neutral: 2, pending: 0 }).includes('data-count="neutral"'), 'compteur gris seulement s\'il est > 0');
  ok(AC.countersHtml({ ok: 1, warning: 0, error: 0, neutral: 2, pending: 0 }).includes('Non vérifié ou non vérifiable'), 'infobulle du gris');
  // lecture seule : le projet n'est pas modifié
  const snap = JSON.stringify(project); eng.verifyAll(project); eng.overview(project, X);
  ok(JSON.stringify(project) === snap, 'le projet n\'est jamais modifié');
  console.log(fails ? 'ECHECS ' + fails : 'TOUT PASSE'); process.exit(fails ? 1 : 0);
})();
