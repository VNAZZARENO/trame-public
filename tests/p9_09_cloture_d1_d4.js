// Batch 5 — clôture D1 à D4 : tests directs sur le VRAI moteur de statuts (automation-status.js) et le VRAI module de contrôle.
// D1 vérification après invalidation de la source ; D2 signature complète ; D3 mutualisation et limite de lectures au niveau du moteur ;
// D4 compteur gris pendant les lectures. Aucune lecture Excel, aucune écriture dans le projet.
global.window = global; global.DeckMaker = {}; global.TRAME_PARIS_TODAY = '2026-08-31';   // P10-26 (D3) : ancre PIT Paris déterministe = date de la fixture
const base = process.argv[2];
for (const f of ['contrats.js', 'table-data.js', 'automation-status.js', 'automation-control.js']) require(base + '/static/js/atelier/' + f);
const S = DeckMaker.automationStatus, AC = DeckMaker.automationControl;
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const wait = ms => new Promise(r => setTimeout(r, ms));
const REP = '2026-08-31';

// --- source DataLoader synthétique, observable : journal des lectures, pic de lectures simultanées, réponses différables
function loader(data) {
  const L = { data: data || {}, log: [], held: [], defer: false, running: 0, peak: 0 };
  L.points = sid => {
    L.log.push(sid); L.running += 1; L.peak = Math.max(L.peak, L.running);
    return new Promise((res, rej) => {
      const fin = () => { L.running -= 1; const d = L.data[sid]; if (d === null || d === undefined) rej(new Error('source inaccessible')); else res(d.map(p => ({ date: p[0], value: p[1] }))); };
      if (L.defer) L.held.push(fin); else setTimeout(fin, 0);
    });
  };
  L.release = () => L.held.splice(0).forEach(f => f());
  L.count = sid => L.log.filter(x => x === sid).length;
  return L;
}
const engine = L => S.create({ points: L.points, series: () => ({ metadata: { observationFrequency: 'daily' } }) });
const BIND = (id, sid) => ({ bindingId: id, role: 'cell', label: id, seriesId: sid, dateRule: { kind: 'report' } });
function table(id, cells, value) {
  return { elementId: id, kind: 'table', name: 'Tab ' + id, bindings: cells.map(c => BIND(c[0], c[1])),
    content: { columns: cells.map((c, i) => ({ columnKey: 'c' + i, header: 'h' })), rows: [{ rowKey: 'r1', cells: Object.fromEntries(cells.map((c, i) => ['c' + i, { value: value === undefined ? 1 : value, bindingId: c[0] }])) }] } };
}
function chart(id, sid, pts, xKind) {
  return { elementId: id, kind: 'chart', name: 'Graph ' + id, bindings: [{ bindingId: id + 'b', role: 'series', label: 'S', seriesId: sid }],
    content: { xKind: xKind || 'date', series: [{ seriesKey: 's0', label: 'S', bindingId: id + 'b', cachedPoints: pts.map(p => ({ x: p[0], y: p[1] })) }], slices: [] } };
}
const proj = (...slides) => ({ reportingDate: REP, slides: slides.map((els, i) => ({ slideId: 'S' + (i + 1), elements: els })) });
const total = (e, p) => e.overview(p, []).total;
const status = (e, p) => e.overview(p, []).slides.flatMap(s => s.objects).flatMap(o => o.items).map(i => i.status);
const D = (...l) => l.map(d => [d, 1]);

(async () => {
  // ================= D1 : réutilisation du cache valide et vérification après invalidation =================
  {
    const L = loader({ A: [[REP, 1]] }), e = engine(L), p = proj([table('t1', [['k1', 'A']])]);
    e.verifyAll(p); await wait(20);
    ok(total(e, p).ok === 1 && L.count('A') === 1, 'D1 : première vérification = vert, 1 lecture');
    e.verifyAll(p); await wait(20);
    ok(L.count('A') === 1 && total(e, p).ok === 1, 'D1 : réouverture sans changement, résultat partagé');
    L.data.A = [[REP, 2]];
    e.invalidateSource('A');
    e.verifyAll(p);
    ok(total(e, p).ok === 0 && total(e, p).pending === 1, 'D1 : pendant le nouveau contrôle, l\'ancien vert n\'est jamais affiché (en cours)');
    await wait(20);
    ok(L.count('A') === 2 && total(e, p).error === 1, 'D1 : source invalidée = nouvelle lecture, la valeur périmée devient rouge');
    L.data.A = null;                                                  // source devenue inaccessible
    e.invalidateSource('A');
    e.verifyAll(p); await wait(20);
    ok(total(e, p).error === 1 && /Échec de lecture/.test(e.overview(p, []).slides[0].objects[0].items[0].message), 'D1 : source inaccessible = rouge « Échec de lecture », jamais le vert précédent');
  }
  {
    const L = loader({ A: [[REP, 1]] }), e = engine(L), p = proj([table('t1', [['k1', 'A']])]);
    e.verifyAll(p); await wait(20);
    p.slides[0].elements[0].content.rows[0].cells.c0.value = 2;       // modification
    ok(total(e, p).ok === 0, 'D1 : après modification (signature changée), l\'ancien vert n\'est plus affiché');
    e.verifyAll(p); await wait(20);
    ok(total(e, p).error === 1, 'D1 : valeur modifiée vérifiée = rouge');
    p.slides[0].elements[0].content.rows[0].cells.c0.value = 1;       // Undo
    ok(total(e, p).ok === 0, 'D1 : Undo sans nouvelle vérification : pas de vert hérité');
    e.verifyAll(p); await wait(20);
    ok(total(e, p).ok === 1, 'D1 : Undo puis vérification fraîche = vert');
    p.slides[0].elements[0].content.rows[0].cells.c0.value = 2;       // Redo
    ok(total(e, p).ok === 0, 'D1 : Redo sans vérification : pas de vert hérité');
  }
  {
    const L = loader({ A: [[REP, 1]] }), e = engine(L), p = proj([table('t1', [['k1', 'A']])]);
    e.verifyAll(p); await wait(20);
    const el = p.slides[0].elements.pop();                            // suppression
    e.verifyAll(p); await wait(20);
    ok(total(e, p).ok === 0 && status(e, p).length === 0, 'D1 : suppression : plus aucune liaison');
    L.data.A = [[REP, 2]]; p.slides[0].elements.push(el);             // restauration pendant que la source a changé
    ok(total(e, p).ok === 0, 'D1 : restauration : l\'ancien vert n\'est pas ressuscité');
    e.verifyAll(p); await wait(20);
    ok(total(e, p).error === 1, 'D1 : restauration puis vérification fraîche = valeur périmée rouge');
  }
  {
    const L = loader({ A: [[REP, 1]] }), e = engine(L), p = proj([table('t1', [['k1', 'A']])]);
    L.defer = true; e.verifyAll(p);                                   // réponse tardive d'un ancien contexte (génération révoquée)
    e.reset(); L.defer = false; L.release(); await wait(20);
    ok(total(e, p).ok === 0, 'D1 : réponse tardive d\'une génération périmée ignorée (aucun vert)');
    e.verifyAll(p); await wait(20);
    ok(total(e, p).ok === 1, 'D1 : Nouvelle génération puis ouverture du contrôle : vérification fraîche, vert');
  }
  {
    const L = loader({}), e = engine(L);                              // texte daté : règle seule, jamais de lecture
    const p = proj([{ elementId: 'x1', kind: 'text', name: 'Texte', bindings: [], content: { paragraphs: [{ runs: [{ text: '31/08/2026', field: { format: { kind: 'date' }, dateRule: { kind: 'report' }, value: REP } }] }] } }]);
    e.verifyAll(p); e.verifyAll(p); await wait(20);
    ok(L.log.length === 0 && total(e, p).ok === 1, 'D1 : champ date (règle seule) vérifié sans aucune lecture DataLoader');
  }

  // ================= D2 : signature complète des séries =================
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  {
    const pts = [['2026-07-31', 0.7], ['2026-08-31', 1]], L = loader({ S: [['2026-07-31', 0.7], [REP, 1]] });
    const e = engine(L), p = proj([chart('g1', 'S', pts)]);
    e.verifyAll(p); await wait(20);
    ok(status(e, p)[0] === 'ok', 'D2 : série datée valide = vert (préalable)');
    p.slides[0].elements[0].content.xKind = 'category';
    ok(status(e, p)[0] !== 'ok', 'D2 : axe date → category : l\'ancien vert n\'est pas conservé');
    e.verifyAll(p); await wait(20);
    const f = engine(L); f.verifyAll(p); await wait(20);
    ok(same(status(e, p), status(f, p)) && status(f, p)[0] === 'neutral', 'D2 : résultat mis en cache = moteur neuf (neutral)');
  }
  {
    const L = loader({ S: [['2026-07-31', 0.7], [REP, 1]] }), e = engine(L);
    const p = proj([chart('g1', 'S', [['2026-06-30', 0.5], ['2026-07-31', 0.7], [REP, 1]])]);
    e.verifyAll(p); await wait(20);
    p.slides[0].elements[0].content.series[0].cachedPoints[1].x = '2026-09-30';   // point futur au milieu : même longueur, même dernier point
    ok(status(e, p)[0] !== 'ok', 'D2 : point futur inséré avant le dernier point : l\'ancien vert n\'est pas conservé');
    e.verifyAll(p); await wait(20);
    const f = engine(L); f.verifyAll(p); await wait(20);
    ok(same(status(e, p), status(f, p)) && status(f, p)[0] === 'error', 'D2 : résultat mis en cache = moteur neuf (error)');
  }

  // ================= D3 : mutualisation et limite au niveau du moteur =================
  {
    const L = loader({ S: [[REP, 1]] }), e = engine(L);
    const p = proj([table('t1', [['k1', 'S']])], [table('t2', [['k2', 'S']])]);
    L.defer = true;
    e.sync(p, p.slides[0]);                                           // la slide affichée lance la lecture de S
    e.verifyAll(p);                                                   // le contrôle global découvre une 2e cible sur S
    await wait(1);                                                    // le premier appel au DataLoader part au prochain micro-cycle
    ok(L.count('S') === 1, 'D3 : sync + verifyAll sur la même source = UNE lecture (' + L.count('S') + ')');
    L.defer = false; L.release(); await wait(20);
    ok(total(e, p).ok === 2 && total(e, p).pending === 0, 'D3 : la lecture partagée alimente les deux cibles');
  }
  {
    const L = loader({}), e = engine(L), ids = n => [...Array(n)].map((_, i) => 'Q' + n + '_' + i);
    const mk = (pref, n) => proj(...[...Array(n)].map((_, i) => [table('t' + pref + i, [['k' + pref + i, pref + i]])]));
    for (let i = 0; i < 6; i++) { L.data['A' + i] = [[REP, 1]]; L.data['B' + i] = [[REP, 1]]; }
    const p1 = mk('A', 6), p2 = mk('B', 6);
    L.defer = true;
    e.verifyAll(p1);
    e.reset();                                                        // changement de contexte pendant les lectures
    e.verifyAll(p2);
    for (let k = 0; k < 6; k++) { L.release(); await wait(5); }
    await wait(20);
    ok(L.peak <= 4, 'D3 : au plus 4 lectures simultanées, y compris après changement de contexte (pic ' + L.peak + ')');
    ok(total(e, p2).ok === 6, 'D3 : les 6 sources du nouveau contexte sont vérifiées (vert)');
    ok(L.log.filter(x => x[0] === 'A').length <= 4, 'D3 : les lectures de l\'ancien contexte restées en file ne sont jamais lancées (' + L.log.filter(x => x[0] === 'A').length + ' lancées)');
  }
  {
    const L = loader({ A: [[REP, 1]] }), e = engine(L), p = proj([table('t1', [['k1', 'A']])]);
    L.defer = true; e.verifyAll(p);                                   // lecture 1 en vol
    p.slides[0].elements[0].content.rows[0].cells.c0.value = 2;       // la cible change (nouvelle signature)
    L.data.A = [[REP, 2]]; e.verifyAll(p);                            // lecture 2
    L.defer = false; L.release(); await wait(20);
    ok(total(e, p).ok === 1 && total(e, p).error === 0, 'D3 : l\'ancienne réponse n\'écrase pas le nouveau statut (jetons conservés)');
  }
  {
    const L = loader({ A: [[REP, 1]], B: null }), e = engine(L), p = proj([table('t1', [['k1', 'A'], ['k2', 'B']])]);
    e.verifyAll(p); e.verifyAll(p); await wait(30);
    ok(L.count('A') <= 2 && L.count('B') <= 2 && total(e, p).ok === 1 && total(e, p).error === 1, 'D3 : succès + erreur, ouvertures répétées : une seule lecture en vol par source');
  }

  // ================= D4 : compteur gris pendant les lectures =================
  {
    const c = { ok: 0, warning: 0, error: 0, neutral: 0, pending: 3 }, h = AC.countersHtml(c);
    ok(h.includes('data-count="neutral"') && />3<\/b>/.test(h) && /en cours/.test(h), 'D4 : 3 liaisons en cours visibles dans le compteur gris, infobulle explicite');
    const m = AC.countersHtml({ ok: 1, warning: 0, error: 0, neutral: 2, pending: 3 });
    ok(/data-count="neutral"[^>]*>.*?<b>5<\/b>/.test(m), 'D4 : gris = non vérifiables (2) + en cours (3) = 5');
    ok(!AC.countersHtml({ ok: 1, warning: 0, error: 0, neutral: 0, pending: 0 }).includes('data-count="neutral"'), 'D4 : gris masqué à zéro');
    const L = loader({ A: [[REP, 1]], B: [[REP, 1]], C: [[REP, 1]] }), e = engine(L);
    const p = proj([table('t1', [['k1', 'A'], ['k2', 'B']])], [table('t2', [['k3', 'C']])]);
    L.defer = true; e.verifyAll(p);
    const ov = e.overview(p, [{ elementId: 'none', name: 'x', status: 'ok' }]);
    const vis = c2 => c2.ok + c2.warning + c2.error + c2.neutral + c2.pending;
    const sl = ov.slides.reduce((a, s) => a + vis(s.counts), 0), ob = ov.slides.flatMap(s => s.objects).reduce((a, o) => a + vis(o.counts), 0), it = ov.slides.flatMap(s => s.objects).reduce((a, o) => a + o.items.length, 0);
    ok(ov.total.pending === 3 && vis(ov.total) === 3 && sl === 3 && ob === 3 && it === 3, 'D4 : total = slides = objets = liaisons (3) pendant les lectures');
    ok(ov.busy, 'D4 : compteur global « vérification en cours » conservé');
    L.defer = false; L.release(); await wait(20);
  }
  console.log(fails ? 'ECHECS ' + fails : 'TOUT PASSE'); process.exit(fails ? 1 : 0);
})();
