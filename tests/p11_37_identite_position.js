// P11-37 C : identification des lignes PAR POSITION. Sorties RÉELLES du lecteur Excel sur classeurs synthétiques (scénario de la
// capture : Fonds A/B/C répétés), modèle JavaScript réel exécuté sans navigateur. Deux parties :
//  - « DÉFAUT » : mode par libellé (seul mode de la V173) : la modification 140 -> 20 est refusée ; s'exécute aussi sur la V173 ;
//  - « CORRECTION » : mode par position (identity) ; échoue sur la V173 (aucun mode enregistré).
global.window = global; global.DeckMaker = {};
const base = process.argv[2];
require(base + '/static/js/atelier/contrats.js');
require(base + '/static/js/atelier/element-ops.js');
require(base + '/static/js/atelier/table-sort.js');
require(base + '/static/js/atelier/conditional-format.js');
require(base + '/static/js/atelier/excel-automation.js');
const fx = require(process.argv[3]);
const U = DeckMaker.utils, X = DeckMaker.excelAutomation, TS = DeckMaker.workspace.tableSort, SIZE = { widthPt: 960, heightPt: 540 };
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const proj = els => ({ schemaVersion: 'poc-2', projectId: 'prj-x', name: 'P', sourceKind: 'blank', reportingDate: null, slideSize: SIZE, slides: [{ slideId: 'sld-1', name: null, background: '#FFFFFF', elements: els }] });
const valid = (p, m) => { const v = U.validateProject(p); ok(v.ok, m + (v.ok ? '' : ' ' + v.errors.slice(0, 4).join(' | '))); };
const meta = (v, identity) => ({ name: 'TEST N°1', source: fx[v].source, sha256: fx[v].sha, identity });
const head = e => e.excelLink.keys.headerRow;
const body = e => e.content.rows.filter(r => r.rowKey !== head(e));
const col = (e, i) => e.content.columns[i].columnKey;
const vals = (e, i) => body(e).map(r => r.cells[col(e, i)].value);
const refresh = (e, v) => { const c = X.compare(e, e.excelLink, fx[v].obj); return { cmp: c, out: c.error || !c.changed ? null : X.apply(e, fx[v].obj, c, { sha256: fx[v].sha }, SIZE) }; };
const withStyles = e => {   // personnalisations TRAME ordinaires : fond d'une cellule (ligne 5, VL), gras (ligne 1), hauteur de la ligne 3
  const k = body(e).map(r => r.rowKey), o = U.clone(e);
  o.style.cellStyles = Object.assign({}, o.style.cellStyles, { [k[4]]: { [col(e, 1)]: { background: '#FFC000' } }, [k[0]]: { [col(e, 0)]: { bold: true } } });
  return { el: o, keys: k };
};

/* ================= DÉFAUT (V173 et correction) : mode par libellé, libellés identiques ================= */
let L = X.build(fx.P0.obj, meta('P0', 'label'), SIZE);
ok(X.duplicateLabels === undefined || X.duplicateLabels(fx.P0.obj).length === 3, 'le tableau de la capture est détecté comme ayant des libellés identiques (Fonds A ×3, B ×3, C ×3)');
let r = refresh(L, 'P1');
ok(!!r.cmp.error && /ambigu/.test(r.cmp.error), 'DÉFAUT reproduit : 140 -> 20 refusé en mode par libellé (' + (r.cmp.error || r.cmp.summary).slice(0, 90) + '…)');
r = refresh(L, 'P0');
ok(!r.cmp.error && !r.cmp.changed, 'sans modification : aucun changement (mode par libellé)');

if (!X.identityChangeProblem) { console.log('(V173 : aucun mode par position — partie CORRECTION non applicable)'); console.log(fails ? fails + ' ECHEC(S)' : 'TOUT OK'); process.exit(fails ? 1 : 0); }

/* ================= CORRECTION : mode par position ================= */
const mk = (v = 'P0') => { const b = X.build(fx[v].obj, meta(v, 'position'), SIZE); return withStyles(b); };
let { el: P, keys: K } = mk();
ok(P.excelLink.identity === 'position' && L.excelLink.identity === 'label', 'le mode est enregistré avec la liaison (position / label)');
valid(proj([P]), 'liaison par position : projet valide');
const bad = U.clone(P); bad.excelLink.identity = 'au-hasard';
ok(!U.validateProject(proj([bad])).ok, 'identity inconnu : projet refusé par le contrat');
const old = U.clone(P); delete old.excelLink.identity;
valid(proj([old]), 'ancienne liaison (sans identity) : toujours valide');

// 1. la modification de la capture : 140 -> 20, actualisation normale
r = refresh(P, 'P1');
ok(!r.cmp.error && r.cmp.changed && !r.cmp.needsConfirm && !r.cmp.positional, '140 -> 20 : actualisation possible, aucune confirmation de dimensions (' + r.cmp.summary + ')');
ok(r.cmp.values.length === 1 && r.cmp.values[0].before === 140 && r.cmp.values[0].after === 20, 'une seule valeur modifiée : 140 -> 20');
let A1 = r.out.element;
ok(vals(A1, 1)[4] === 20 && vals(A1, 1).filter((x, i) => i !== 4).join() === '100,110,120,130,150,160,170,180', 'valeurs : 20 en position 5, les autres intactes (' + vals(A1, 1) + ')');
ok(A1.style.cellStyles[K[4]][col(A1, 1)].background === '#FFC000' && A1.style.cellStyles[K[0]][col(A1, 0)].bold === true, 'personnalisations conservées sur leurs positions');
ok(JSON.stringify(body(A1).map(x => x.rowKey)) === JSON.stringify(K), 'clés de lignes inchangées');
ok(A1.excelLink.identity === 'position' && A1.excelLink.lastRefresh.signature === fx.P1.obj.signature, 'mode conservé, dernière actualisation mise à jour');
valid(proj([A1]), 'après actualisation : projet valide');
// 2. actualisations successives
r = refresh(A1, 'P1');
ok(!r.cmp.error && !r.cmp.changed, 'actualisation répétée sur la même source : aucun changement');
r = refresh(A1, 'P1B');
ok(!r.cmp.error && r.cmp.changed && r.cmp.values.length === 1, 'deuxième modification (100 -> 101) : actualisation normale');
let A2 = r.out.element;
r = refresh(A2, 'P0');
ok(!r.cmp.error && r.cmp.changed && r.cmp.values.length === 2, 'retour au classeur initial : 2 valeurs rétablies (20 -> 140, 101 -> 100)');
ok(vals(r.out.element, 1).join() === VLBASE(), 'valeurs initiales rétablies');
function VLBASE() { return fx.P0.obj.rows.map(x => x.cells[1].v).join(); }

// 3. modification locale (A7) puis actualisation : Excel reprend la main, styles conservés
const loc = U.clone(P); body(loc)[0].cells[col(loc, 1)].value = 999;
ok(X.lockViolation(proj([P]), proj([loc])) === null, 'modification locale d’une valeur : permise');
r = refresh(loc, 'P0');
ok(!r.cmp.error && r.cmp.changed && r.cmp.sourceUnchanged, 'valeur locale remplacée par Excel (classeur inchangé)');
ok(r.out.element.style.cellStyles[K[4]][col(P, 1)].background === '#FFC000', 'styles conservés');

// 4. D5 : ligne ajoutée — confirmation obligatoire, aucun lieu affirmé
r = refresh(P, 'P2');
ok(!r.cmp.error && r.cmp.changed && r.cmp.needsConfirm && r.cmp.dims.rows[0] === 9 && r.cmp.dims.rows[1] === 10, 'ligne ajoutée : confirmation exigée (9 -> 10)');
ok(/ne peut pas savoir où/.test(r.cmp.confirmText), 'le message n’affirme pas où la ligne a été insérée');
let A3 = r.out.element;
ok(body(A3).length === 10 && JSON.stringify(body(A3).slice(0, 9).map(x => x.rowKey)) === JSON.stringify(K), '10 lignes ; les 9 premières gardent leurs clés');
ok(A3.style.cellStyles[K[4]][col(A3, 1)].background === '#FFC000', 'styles existants conservés');
ok(A3.excelLink.keys.rows.length === 10, 'ordre d’Excel mémorisé (10 lignes)');
valid(proj([A3]), 'après ajout : projet valide');
// 5. ligne supprimée au milieu : confirmation ; les styles restent attachés aux POSITIONS
r = refresh(P, 'P3');
ok(!r.cmp.error && r.cmp.needsConfirm && r.cmp.dims.rows[0] === 9 && r.cmp.dims.rows[1] === 8, 'ligne supprimée : confirmation exigée (9 -> 8)');
let A4 = r.out.element;
ok(body(A4).length === 8 && !body(A4).some(x => x.rowKey === K[8]), '8 lignes ; la dernière position disparaît (jamais la ligne « devinée »)');
ok(A4.style.cellStyles[K[4]][col(A4, 1)].background === '#FFC000', 'le style de la position 5 reste sur la position 5 (assumé en mode par position)');
valid(proj([A4]), 'après suppression : projet valide');
// 6. lignes échangées dans Excel : indétectable, valeurs remplacées par position, styles sur les positions, aucune confirmation inventée
r = refresh(P, 'P4');
ok(!r.cmp.error && r.cmp.changed && !r.cmp.needsConfirm, 'lignes échangées : traité comme des valeurs modifiées, mêmes dimensions (' + r.cmp.summary + ')');
ok(JSON.stringify(body(r.out.element).map(x => x.rowKey)) === JSON.stringify(K) && r.out.element.style.cellStyles[K[0]][col(P, 0)].bold === true, 'clés et styles restent sur les positions');
// 7. colonne ajoutée (identifiants de colonnes uniques) : suivie par identifiant ; V211 (D5) : tout changement du nombre de colonnes en mode position exige désormais une confirmation explicite
r = refresh(P, 'P6');
ok(!r.cmp.error && r.cmp.changed && r.cmp.colsAdded.length === 1 && r.cmp.needsConfirm === true, 'colonne ajoutée : détectée par identifiant, confirmation exigée (V211 D5) (' + r.cmp.summary + ')');
valid(proj([r.out.element]), 'après ajout de colonne : projet valide');
// 8. libellés vides
let E0 = withStyles(X.build(fx.P5.obj, meta('P5', 'position'), SIZE)).el;
r = refresh(E0, 'P5B');
ok(!r.cmp.error && r.cmp.changed && !r.cmp.needsConfirm && r.cmp.values.length === 1, 'libellés vides : modification numérique actualisée (' + r.cmp.summary + ')');
valid(proj([r.out.element]), 'libellés vides : projet valide');

// 9. tris locaux : l'ordre d'Excel (keys.rows), pas l'ordre visuel, sert à l'association
const tri = TS.plan(P, 'desc', col(P, 1));
ok(tri.ok, 'tri local décroissant sur la VL');
r = refresh(tri.element, 'P1');
ok(!r.cmp.error && r.cmp.changed && r.cmp.values.length === 1 && r.cmp.values[0].before === 140 && r.cmp.values[0].after === 20, 'après tri local : la modification est attribuée à la bonne ligne (140 -> 20)');
ok(body(r.out.element).find(x => x.rowKey === K[4]).cells[col(P, 1)].value === 20, 'la valeur 20 est sur la ligne de position 5 d’Excel, pas sur la ligne affichée en 5e');

// 10. changement de mode : gardes explicites
ok(X.identityChangeProblem(P, 'label') !== null, 'position -> libellé refusé tant que des libellés sont identiques');
ok(X.identityChangeProblem(P, 'position') === null, 'libellé -> position permis (aucune règle liée à une identité dans cette branche)');
ok(Array.isArray(X.identityBoundRules(P)) && X.identityBoundRules(P).length === 0, 'garde D9 branché sur P11-10 : aucune règle liée à une identité sur ce tableau (liste vide légitime)');
const U0 = X.build(fx.U0.obj, meta('U0', 'label'), SIZE);
ok(X.identityChangeProblem(U0, 'label') === null, 'libellés uniques : le mode par libellé reste permis');

// 11. mode par libellé inchangé (libellés uniques) : valeur, ordre
let ur = refresh(U0, 'U1');
ok(!ur.cmp.error && ur.cmp.changed && ur.cmp.values.length === 1, 'mode par libellé, libellés uniques : modification actualisée comme avant');
ur = refresh(U0, 'U2');
ok(!ur.cmp.error && ur.cmp.sourceReordered, 'mode par libellé : ordre modifié détecté comme avant');
const Uold = U.clone(U0); delete Uold.excelLink.identity;
ok(!refresh(Uold, 'U1').cmp.error, 'ancienne liaison sans identity : fonctionne comme avant (mode par libellé)');
const Pold = U.clone(P); delete Pold.excelLink.identity;
ok(!!refresh(Pold, 'P1').cmp.error, 'ancienne liaison à doublons : refus conservé (aucun basculement silencieux)');

// 12. la confirmation de dimensions s'applique aussi à une liaison par position dont les doublons ont disparu
const UP = X.build(fx.U0.obj, meta('U0', 'position'), SIZE);
r = refresh(UP, 'U2');
ok(!r.cmp.error && r.cmp.changed && !r.cmp.needsConfirm, 'libellés uniques en mode position, lignes déplacées : valeurs par position, mêmes dimensions');


// 13. RÉUNIFICATION V210 — garde D9 branché sur le moteur P11-10 (conditional-format.js › identityBound)
const CF = DeckMaker.conditionalFormat;
ok(typeof CF.identityBound === 'function' && X.identityBoundRules(U0).length === 0, 'D9 : moteur P11-10 chargé, aucune règle sur U0');
const withRules = (el, rules) => { const o = U.clone(el); o.style.conditionalRules = rules; return o; };
const rk = body(U0).map(r => r.rowKey), ck = col(U0, 1);
const style = { fill: '#FFC000', color: null, bold: false };
const R = {
  row: { id: 'r-row', type: 'permanent', enabled: true, match: 'row', rowKey: rk[1], scope: 'row', columnKey: null, style },
  rowNull: { id: 'r-row0', type: 'permanent', enabled: true, match: 'row', rowKey: null, scope: 'row', columnKey: null, style },
  series: { id: 'r-ser', type: 'permanent', enabled: true, match: 'series', seriesId: 'serie|X', refColumnKey: null, scope: 'cell', columnKey: ck, style },
  text: { id: 'r-txt', type: 'permanent', enabled: true, match: 'text', text: 'Fonds A', refColumnKey: col(U0, 0), scope: 'row', columnKey: null, style },
  thr: { id: 'r-thr', type: 'threshold', enabled: true, columnKey: ck, op: 'gt', a: 1, b: null, unit: 'plain', scope: 'cell', style },
  sign: { id: 'r-sign', type: 'sign', enabled: true, columnKey: ck, positive: '#00AA00', negative: '#CC0000', bold: false },
  bars: { id: 'r-bar', type: 'bars', enabled: true, columnKey: ck, positive: '#00AA00', negative: '#CC0000' },
  rank: { id: 'r-rnk', type: 'rank', enabled: true, columnKey: ck, dir: 'top', n: 1, ties: true, scope: 'cell', style },
  heat: { id: 'r-heat', type: 'heat', enabled: true, columnKey: ck, three: false, low: '#FFFFFF', mid: '#FFFF00', high: '#FF0000' }
};
valid(proj([withRules(U0, Object.values(R))]), 'D9 : tableau avec toutes les sortes de règles valide');
const ordinary = withRules(U0, [R.rowNull, R.text, R.thr, R.sign, R.bars, R.rank, R.heat]);
ok(X.identityBoundRules(ordinary).length === 0 && X.identityChangeProblem(ordinary, 'position') === null, 'D9 : règles ordinaires (valeur, texte, ligne non attachée) : passage en mode par position permis');
const boundRow = withRules(U0, [R.thr, R.row]);
ok(X.identityBoundRules(boundRow).length === 1 && X.identityBoundRules(boundRow)[0].id === 'r-row', 'D9 : règle de ligne (rowKey) détectée comme liée à une identité');
const why = X.identityChangeProblem(boundRow, 'position');
ok(typeof why === 'string' && /identité/.test(why) && /Supprimez/.test(why), 'D9 : passage par libellé -> par position REFUSÉ avec raison explicite (' + String(why).slice(0, 60) + '…)');
ok(X.identityChangeProblem(withRules(U0, [R.series]), 'position') !== null, 'D9 : règle de série (identité financière) bloque aussi le passage en mode par position');
const backup = JSON.stringify(boundRow.style.conditionalRules);
X.identityChangeProblem(boundRow, 'position');
ok(JSON.stringify(boundRow.style.conditionalRules) === backup && boundRow.excelLink.identity === 'label', 'D9 : le refus ne modifie ni les règles ni le mode');
ok(X.identityChangeProblem(withRules(U0, [R.thr]), 'position') === null, 'D9 : une fois la règle liée supprimée, le passage est permis');
// actualisation d'un tableau à règles : règles et styles intacts (mode libellé unique, puis position avec doublons)
r = refresh(withRules(U0, [R.thr, R.row]), 'U1');
ok(!r.cmp.error && r.out && JSON.stringify(r.out.element.style.conditionalRules.map(x => x.id)) === JSON.stringify(['r-thr', 'r-row']), 'D9 : actualisation (libellés uniques) : règles conservées dans l\'ordre');
const dupPos = withRules(P, [R.thr].map(x => Object.assign({}, x, { columnKey: col(P, 1) })));
r = refresh(dupPos, 'P1');
ok(!r.cmp.error && r.out && r.out.element.style.conditionalRules.length === 1 && r.out.element.style.cellStyles[K[4]][col(P, 1)].background === '#FFC000', 'D9 : actualisation avec doublons (mode position) : règle par valeur et style positionnel conservés');
r = refresh(withRules(L, [R.thr].map(x => Object.assign({}, x, { columnKey: col(L, 1) }))), 'P1');
ok(!!r.cmp.error && /ambigu/.test(r.cmp.error), 'D9 : doublons en mode par libellé : actualisation toujours refusée (rien d\'appliqué)');
ok(X.identityChangeProblem(dupPos, 'label') !== null, 'D9 : position -> libellé toujours refusé tant que des libellés sont identiques');


// 14. MICRO-PATCH V211 — D9 : règles d\'identité interdites (création / modification) sur tableau en mode position ; D5 : confirmation de toute dimension
const Rx = Object.assign({}, R);
const positional = X.build(fx.U0.obj, meta('U0', 'position'), SIZE);
ok(positional.excelLink.identity === 'position', 'V211 : tableau de test lié par position');
const addRules = (el, rules) => { const o = U.clone(el); o.style.conditionalRules = rules; return o; };
ok(X.identityRulesProblem(positional, addRules(positional, [Rx.thr, Rx.sign, Rx.bars, Rx.rank, Rx.heat, Rx.text, Rx.rowNull])) === null, 'V211 D9 : règles ordinaires (seuil, signe, barres, rang, chaleur, texte, ligne non attachée) PERMISES en mode position');
const why1 = X.identityRulesProblem(positional, addRules(positional, [Rx.thr, Rx.row]));
ok(typeof why1 === 'string' && /identité/.test(why1) && /position/.test(why1), 'V211 D9 : CRÉATION d\'une règle de ligne en mode position REFUSÉE (' + String(why1).slice(0, 60) + '…)');
ok(X.identityRulesProblem(positional, addRules(positional, [Rx.series])) !== null, 'V211 D9 : CRÉATION d\'une règle de série en mode position REFUSÉE');
const legacy = addRules(positional, [Rx.thr, Rx.row]);   // règle d'identité déjà présente (ancienne) : jamais supprimée ni modifiée en silence
ok(X.identityRulesProblem(legacy, addRules(legacy, [Rx.thr, Rx.row, Rx.sign])) === null, 'V211 D9 : règle d\'identité existante INCHANGÉE + nouvelle règle ordinaire : permis');
ok(X.identityRulesProblem(legacy, addRules(legacy, [Rx.thr])) === null, 'V211 D9 : suppression explicite d\'une règle existante : permise');
ok(X.identityRulesProblem(legacy, addRules(legacy, [Rx.thr, Object.assign({}, Rx.row, { rowKey: rk[2] })])) !== null, 'V211 D9 : MODIFICATION d\'une règle d\'identité (autre ligne) en mode position REFUSÉE');
ok(X.identityRulesProblem(legacy, addRules(legacy, [Rx.thr, Object.assign({}, Rx.row, { style: Object.assign({}, style, { fill: '#112233' }) })])) !== null, 'V211 D9 : MODIFICATION du style d\'une règle d\'identité en mode position REFUSÉE');
const labelEl = X.build(fx.U0.obj, meta('U0', 'label'), SIZE);
ok(X.identityRulesProblem(labelEl, addRules(labelEl, [Rx.row, Rx.series])) === null, 'V211 D9 : mode par libellé : règles d\'identité toujours permises');
const bk = JSON.stringify(legacy.style.conditionalRules);
X.identityRulesProblem(legacy, addRules(legacy, [Rx.row, Rx.series]));
ok(JSON.stringify(legacy.style.conditionalRules) === bk, 'V211 D9 : le contrôle ne modifie aucune règle');

// D5 : toute modification du nombre de lignes ou de colonnes en mode position exige une confirmation explicite
const dropCol = (obj) => { const o = U.clone(obj); o.columns.pop(); if (o.headerCells) o.headerCells.pop(); o.rows.forEach(r => r.cells.pop()); return o; };
const dropRow = (obj) => { const o = U.clone(obj); o.rows.pop(); return o; };
const cmpOf = (el, obj) => X.compare(el, el.excelLink, obj);
let c5 = cmpOf(positional, fx.U0.obj);
ok(!c5.error && !c5.changed && !c5.needsConfirm, 'V211 D5 : mêmes dimensions, aucune modification : aucune confirmation');
c5 = cmpOf(positional, dropCol(fx.U0.obj));
ok(!c5.error && c5.needsConfirm === true && /colonnes/.test(c5.confirmText), 'V211 D5 : COLONNE supprimée en mode position (colonnes identifiées par id unique) : confirmation exigée (' + String(c5.error || c5.confirmText).slice(0, 50) + '…)');
c5 = cmpOf(positional, dropRow(fx.U0.obj));
ok(!c5.error && c5.needsConfirm === true && /lignes/.test(c5.confirmText), 'V211 D5 : LIGNE supprimée en mode position : confirmation exigée');
c5 = cmpOf(positional, dropRow(dropCol(fx.U0.obj)));
ok(!c5.error && c5.needsConfirm === true && /lignes/.test(c5.confirmText) && /colonnes/.test(c5.confirmText), 'V211 D5 : lignes ET colonnes modifiées : les deux sont annoncées');
ok(c5.dims && c5.dims.rows[0] !== c5.dims.rows[1] && c5.dims.cols[0] !== c5.dims.cols[1], 'V211 D5 : dimensions avant / après exposées');
c5 = cmpOf(labelEl, dropCol(fx.U0.obj));
ok(!c5.error && !c5.needsConfirm, 'V211 D5 : mode par libellé : aucune confirmation de dimensions (comportement inchangé)');

console.log(fails ? fails + ' ECHEC(S)' : 'TOUT OK');
process.exit(fails ? 1 : 0);
