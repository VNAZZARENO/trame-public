// D3 : relecture finale de « Modifier » (verifyEdit, pure) ; D4 : statuts issus de l'evaluation reelle (evaluate, collect).
global.window = global; global.DeckMaker = {};
const base = process.argv[2];
require(base + '/static/js/atelier/contrats.js');
require(base + '/static/js/atelier/excel-automation.js');
const U = DeckMaker.utils, X = DeckMaker.excelAutomation, SIZE = { widthPt: 960, heightPt: 540 };
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const H1 = 'a'.repeat(64), H2 = 'b'.repeat(64), S1 = 'c'.repeat(64), S2 = 'd'.repeat(64);
const num = (v) => ({ k: 'n', v, fmt: { kind: 'number', decimals: 1 } });
const txt = (v) => ({ k: 's', v });
function table(vals, sig) {
  return { type: 'table', objectType: 'table', name: 'T', sheet: 'S', scope: null, signature: sig || S1, font: { fontFamily: 'Calibri' }, headerCells: null,
    columns: [{ id: 'Nom', header: 'Nom', widthPt: 60, scale: 'none' }, { id: 'Val', header: 'Val', widthPt: 60, scale: 'plain' }],
    rows: vals.map((v, i) => ({ label: 'L' + (i + 1), heightPt: 15, cells: [txt('L' + (i + 1)), num(v)] })) };
}
const src = (p) => ({ root: 'R', path: p });
function sourceRes(obj, sha, p, warnings) { return { resultats: [{ ok: true, objet: obj }], empreinte: { sha256: sha }, source: src(p || 'b.xlsx'), avertissements: warnings || [] }; }
// projet + objet lie a l'ancienne source a.xlsx
let el = X.build(table([1, 2]), { name: 'Perf', source: src('a.xlsx'), sha256: H1 }, SIZE);
let project = { slides: [{ slideId: 'sld-1', elements: [el] }] };
const find = () => { const sl = project.slides[0]; const e = sl.elements.find(x => x.elementId === el.elementId); return e ? { element: e, slide: sl } : null; };
const request = { type: 'table', name: 'T', sheet: 'S', scope: null };
const obj2 = table([1, 3], S2);
function pcNow() { return { obj: obj2, res: sourceRes(obj2, H2), sig: JSON.stringify(find().element), request }; }
function env(over) { return Object.assign({ lire: () => Promise.resolve(sourceRes(obj2, H2)), find, alive: () => true, size: () => SIZE }, over || {}); }
const V = { name: 'Perf' };
(async () => {
  let r = await X.verifyEdit(pcNow(), V, env());
  ok(r.ok && r.out.element.excelLink.source.path === 'b.xlsx' && r.out.element.content.rows[1].cells.c2.value === 3, '1 source inchangee : confirmation reussie, donnees de la nouvelle source');
  ok(r.out.element.excelLink.lastRefresh.sha256 === H2 && r.status.status === 'ok', '1 : empreinte appliquee = celle relue ; statut reel ok');
  r = await X.verifyEdit(pcNow(), V, env({ lire: () => Promise.resolve(sourceRes(table([1, 99], S1), H2)) }));
  ok(!r.ok && r.kind === 'moved', '2 source modifiee (signature) entre apercu et confirmation : refus -> ' + r.message);
  r = await X.verifyEdit(pcNow(), V, env({ lire: () => Promise.resolve(sourceRes(obj2, 'e'.repeat(64))) }));
  ok(!r.ok && r.kind === 'moved', '2b classeur reenregistre (empreinte differente) : refus, relecture demandee');
  r = await X.verifyEdit(pcNow(), V, env({ lire: () => Promise.reject(new Error('Fichier introuvable.')) }));
  ok(!r.ok && r.kind === 'invalid' && /introuvable/.test(r.message), '3 source supprimee : refus -> ' + r.message);
  r = await X.verifyEdit(pcNow(), V, env({ lire: () => Promise.resolve({ resultats: [{ ok: false, erreur: '3 cellule(s) en erreur (#N/A Requesting Data)' }], empreinte: { sha256: H2 }, source: src('b.xlsx') }) }));
  ok(!r.ok && r.kind === 'invalid' && /#N\/A/.test(r.message), '4 source devenue invalide (Bloomberg) : refus -> ' + r.message);
  let calls = 0;
  const pc = pcNow();
  r = await X.verifyEdit(pc, V, env({ find: () => { calls += 1; if (calls === 1) return find(); const f = find(); const e2 = JSON.parse(JSON.stringify(f.element)); e2.style.fontSizePt = 22; return { element: e2, slide: f.slide }; } }));
  ok(!r.ok && r.kind === 'stale', '5 objet TRAME modifie pendant la relecture finale : refus -> ' + r.message);
  r = await X.verifyEdit(pcNow(), V, env({ alive: () => false }));
  ok(!r.ok && r.kind === 'closed' && !r.out, '6 fenetre fermee pendant la relecture : aucune ecriture');
  let current = 1; const my = 1;   // reponse tardive : une relecture plus recente a pris la main
  const p1 = X.verifyEdit(pcNow(), V, env({ alive: () => my === current })); current = 2;
  r = await p1; ok(!r.ok && r.kind === 'closed', '7 reponse tardive d\'une ancienne source ignoree');
  r = await X.verifyEdit(pcNow(), { name: 'Renomme' }, env());
  ok(r.ok && r.out.element.excelLink.name === 'Renomme', '8 renommage conjoint a la source : nom applique');
  // 8b : un objet supprime pendant le controle
  const saved = project.slides[0].elements; project.slides[0].elements = [];
  r = await X.verifyEdit({ obj: obj2, res: sourceRes(obj2, H2), sig: 'x', request }, V, env());
  ok(!r.ok && r.kind === 'stale', '8b objet supprime : refus');
  project.slides[0].elements = saved;
  ok(JSON.stringify(find().element) === pc.sig, 'objet d\'origine intact apres tous les refus (aucune ecriture)');

  // ---- D4 : statuts
  const el0 = find().element;
  let ev = X.evaluate(el0, table([1, 2], S1), []);
  ok(ev.status === 'ok', 'D4-1 actualisation valide sans avertissement : vert');
  ev = X.evaluate(el0, table([1, 2], S1), ['Classeur à recalculer : recalcul complet demandé à l\'ouverture.']);
  ok(ev.status === 'warning' && /recalcul/.test(ev.message), 'D4-2 recalcul demande : avertissement conserve (' + ev.status + ')');
  ev = X.evaluate(el0, table([1, 2], S1), ['Calcul manuel : les valeurs enregistrées peuvent être périmées.']);
  ok(ev.status === 'warning' && /manuel/.test(ev.message), 'D4-3 calcul manuel : orange');
  const o3 = table([1, 2], S1); o3.warnings = ['Correspondance ambiguë acceptée'];
  ev = X.evaluate(el0, o3, []);
  ok(ev.status === 'warning' && /ambigu/.test(ev.message), 'D4-3b avertissement de l\'objet : orange');
  ev = X.evaluate(el0, table([1, 5], S2), ['Calcul manuel']);
  ok(ev.status === 'warning' && /Modifications/.test(ev.message) && /Calcul manuel/.test(ev.message), 'D4-3c modifications + avertissement : les deux visibles');
  const rr = await X.verifyEdit(pcNow(), V, env({ lire: () => Promise.resolve(sourceRes(obj2, H2, 'b.xlsx', ['Classeur en calcul manuel'])) }));
  ok(rr.ok && rr.status.status === 'warning' && /manuel/.test(rr.status.message), 'D4-3d changement de source avec avertissement : orange conserve (pas de vert force)');
  // collecte P9-09 : statut reel, message, invalidation
  const proj2 = { slides: [{ slideId: 'sld-1', elements: [el0] }] };
  let c = X.collect(proj2)[0];
  ok(c.status === 'neutral' && c.checkedAt === null, 'D4-8 collect : jamais controle -> neutre (pas de vert)');
  X.setCheck(el0, 'warning', 'Classeur en calcul manuel');
  c = X.collect(proj2)[0];
  ok(c.status === 'warning' && /manuel/.test(c.message) && c.checkedAt, 'D4-8 collect : statut orange et message reels (P9-09)');
  X.setCheck(el0, 'ok', 'Donnees identiques');
  ok(X.collect(proj2)[0].status === 'ok' && X.collect(proj2)[0].label, 'D4-1b collect : vert uniquement apres controle reel');
  const el1 = JSON.parse(JSON.stringify(el0)); el1.content.rows[0].cells.c2.value = 42;
  ok(X.statusOf(el1).status === 'neutral', 'D4-7 donnees differentes : aucun statut vert herite');
  const dup = JSON.parse(JSON.stringify(el0)); dup.excelLink.automationId = 'axl-autre';
  ok(X.statusOf(dup).status === 'neutral', 'D4 duplication : nouvelle identite -> statut neutre');
  console.log(fails ? 'FAIL ' + fails : 'PASS'); process.exit(fails ? 1 : 0);
})();
