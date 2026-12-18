// P10-21 : moteur d'application des thèmes (DM.workspace.themeApply), exécuté par Node SANS navigateur, sur les vrais contrats (contrats.js).
// Attendus écrits ICI (zones, priorités, traces), jamais recalculés par le moteur testé. argv[3] (facultatif) : fichier JSON où écrire les
// éléments produits, relus par le test Python (parité du contrat poc2).
global.window = global; global.DeckMaker = {};
const base = process.argv[2];
for (const f of ['contrats.js', 'theme-apply.js']) require(base + '/static/js/atelier/' + f);
const U = DeckMaker.utils, C = DeckMaker.contracts, TA = DeckMaker.workspace.themeApply;
let fails = 0; const ok = (c, m, extra) => { if (!c) { fails++; console.log('ECHEC', m, extra === undefined ? '' : JSON.stringify(extra).slice(0, 600)); } else console.log('ok  ', m); };
const J = o => JSON.stringify(o), clone = o => JSON.parse(J(o));
const K = o => JSON.stringify(o, (k, v) => v && typeof v === 'object' && !Array.isArray(v) ? Object.fromEntries(Object.keys(v).sort().map(x => [x, v[x]])) : v);   // ordre des clés indifférent
const produits = [];

function table(R, Cn) {
  const t = U.createElement('table');
  t.content.columns = Array.from({ length: Cn }, (_, j) => ({ columnKey: 'c' + (j + 1), header: 'Colonne ' + (j + 1) }));
  t.content.rows = Array.from({ length: R }, (_, i) => ({ rowKey: 'r' + (i + 1), cells: Object.fromEntries(t.content.columns.map((c, j) => [c.columnKey, { value: 100 * i + j + 0.25, bindingId: null }])) }));
  t.style.columnStyles = Object.fromEntries(t.content.columns.map(c => [c.columnKey, { align: 'right', widthRatio: null, format: { kind: 'number', decimals: 2, currency: null } }]));
  return t;
}
function valide(el, quoi) {
  const p = U.createBlankProject('P10-21'); p.slides[0].elements = [el];
  const r = U.validateProject(p);
  ok(r.ok, quoi + ' : contrat du projet valide', r.errors);
  produits.push(clone(el));
}
function applique(el, op) { ok(op.ok, 'opération réussie', op.message); const n = clone(el); n.style = op.value; return n; }
const cs = (el, r, c) => ((el.style.cellStyles || {})['r' + r] || {})['c' + c] || {};

// 1. zones de la grille 5 × 6 (attendus écrits à la main)
ok(J([0, 1, 2, 3, 4].map(i => TA.zone(i, 5, 5))) === J([0, 1, 2, 3, 4]), 'zones : 5 lignes = aperçu exact');
ok(J([0, 1, 2, 3, 4, 5].map(i => TA.zone(i, 6, 6))) === J([0, 1, 2, 3, 4, 5]), 'zones : 6 colonnes = aperçu exact');
ok(J([0, 1].map(i => TA.zone(i, 2, 5))) === J([0, 1]), 'zones : 2 lignes = 1re ligne + corps (pas de dernière ligne)');
ok(J(Array.from({ length: 10 }, (_, i) => TA.zone(i, 10, 5))) === J([0, 1, 2, 1, 2, 1, 2, 1, 2, 4]), 'zones : 10 lignes = 1re, bandes alternées, dernière');
ok(J(Array.from({ length: 4 }, (_, i) => TA.zone(i, 4, 5))) === J([0, 1, 2, 4]), 'zones : 4 lignes = 1re, corps exact, dernière');
ok(J(Array.from({ length: 9 }, (_, j) => TA.zone(j, 9, 6))) === J([0, 1, 2, 1, 2, 1, 2, 1, 5]), 'zones : 9 colonnes = 1re, bandes, dernière');

// 2. thème de tableau complet : en-tête, 1re colonne, bandes, dernière ligne, bordures (cells 5 × 6)
const cells = Array.from({ length: 30 }, () => ({}));
for (let j = 0; j < 6; j++) Object.assign(cells[j], { background: '#1D4274', color: '#FFFFFF', bold: true });
for (let i = 1; i < 5; i++) cells[i * 6].background = '#F2F4F7';
for (let j = 1; j < 6; j++) cells[2 * 6 + j].background = '#EAF2FB';
for (let j = 0; j < 6; j++) Object.assign(cells[24 + j], { bold: true, borders: { top: { widthPt: 1.5, dash: 'solid', color: '#344054' } } });
cells[13].fontFamily = 'Arial'; cells[13].align = 'center'; cells[13].fontSizePt = 12;
const A = { id: 'theme-a', name: 'Thème A', zebra: false, headerBackground: '#FFFFFF', headerColor: '#000000', bodyBackground: '#FFFFFF', bodyBandBackground: '#FFFFFF', bodyColor: '#101828', cells: cells };
const t0 = table(8, 5), c0 = clone(t0.content), b0 = clone(t0.bindings);
let t1 = applique(t0, TA.table(t0, A));
ok(J(t1.content) === J(c0) && J(t1.bindings) === J(b0) && t1.elementId === t0.elementId, 'tableau : contenu, valeurs, liaisons, identifiants intacts');
ok(J(t1.style.columnStyles) === J(t0.style.columnStyles), 'tableau : formats et alignements des colonnes intacts');
ok(cs(t1, 1, 1).background === '#1D4274' && cs(t1, 1, 5).color === '#FFFFFF' && cs(t1, 1, 3).bold === true, '1re ligne du tableau = ligne d’en-tête du thème');
ok(cs(t1, 2, 1).background === '#F2F4F7' && cs(t1, 7, 1).background === '#F2F4F7', '1re colonne du thème sur toutes les lignes du corps');
ok(cs(t1, 3, 2).background === '#EAF2FB' && cs(t1, 5, 4).background === '#EAF2FB' && cs(t1, 7, 3).background === '#EAF2FB' && cs(t1, 2, 2).background === undefined && cs(t1, 4, 2).background === undefined, 'bandes : 2e ligne du corps alternée (période 2)');
ok(cs(t1, 8, 3).bold === true && J(cs(t1, 8, 3).borders) === J({ top: { widthPt: 1.5, dash: 'solid', color: '#344054' } }) && cs(t1, 7, 3).borders === undefined, 'dernière ligne du thème = dernière ligne du tableau (bordure, gras)');
ok(cs(t1, 3, 2).fontFamily === 'Arial' && cs(t1, 3, 2).align === 'center' && cs(t1, 3, 2).fontSizePt === 12 && cs(t1, 2, 2).fontFamily === undefined, 'police, alignement et taille d’une cellule du thème (aperçu ligne 2 = 2e ligne du corps)');
ok(cs(t1, 2, 5).fontFamily === undefined, 'dernière colonne : zone 5 du thème (vide) → rien ajouté');
ok(t1.style.bodyColor === '#101828' && t1.style.bodyBackground === '#FFFFFF', 'fond / texte de base du thème');
ok(t1.style.appliedTheme && t1.style.appliedTheme.id === 'theme-a' && t1.style.appliedTheme.kind === 'table', 'trace du thème appliqué');
valide(t1, 'tableau thème A');

// 3. aperçu exact pour un tableau 5 × 6
const t56 = table(5, 6), r56 = applique(t56, TA.table(t56, A));
ok([...Array(30).keys()].every(k => K(cs(r56, Math.floor(k / 6) + 1, k % 6 + 1)) === K(cells[k])), 'tableau 5 × 6 : chaque cellule reçoit exactement la cellule du thème');

// 4. priorité des personnalisations manuelles (cellule, ligne) ; nombre conservé
const tm = table(8, 5);
tm.style.cellStyles = { r1: { c2: { background: '#FF0000', italic: true } } };
tm.style.rowStyles = { r3: { background: '#00FF00' } };
const om = TA.table(tm, A), m1 = applique(tm, om);
ok(cs(m1, 1, 2).background === '#FF0000' && cs(m1, 1, 2).italic === true && cs(m1, 1, 2).color === '#FFFFFF', 'cellule : fond manuel gardé, propriété absente (texte) du thème posée');
ok(cs(m1, 3, 2).background === undefined && cs(m1, 3, 1).background === undefined && m1.style.rowStyles.r3.background === '#00FF00', 'ligne : fond manuel prioritaire (aucun fond de thème dans la ligne)');
ok(om.kept === 1 + 5, 'réglages manuels conservés comptés (1 cellule + 5 cellules de la ligne)', om.kept);
valide(m1, 'tableau manuel + thème');

// 5. deux thèmes successifs : B remplace A (valeurs de A encore intactes retirées) ; modification manuelle après A conservée
const B = { id: 'theme-b', name: 'Thème B', zebra: false, headerBackground: '#FFFFFF', headerColor: '#000000', bodyBackground: '#FAFAFA', bodyBandBackground: '#FAFAFA', bodyColor: '#344054', fontSizePt: 10 };
const t2 = applique(t1, TA.table(t1, B));
ok(t2.style.cellStyles === undefined || J(t2.style.cellStyles) === J(t0.style.cellStyles || {}) || !Object.keys(t2.style.cellStyles).length, 'B (sans styles de cellule) : styles de A retirés', t2.style.cellStyles);
ok(t2.style.bodyBackground === '#FAFAFA' && t2.style.bodyColor === '#344054' && t2.style.fontSizePt === 10 && t2.style.appliedTheme === undefined, 'B : base de B (sans styles de cellule : aucune trace)');
const t1m = clone(t1); t1m.style.cellStyles.r1.c1.background = '#C00000';   // modification manuelle après A
const t3 = applique(t1m, TA.table(t1m, B));
ok(cs(t3, 1, 1).background === '#C00000' && cs(t3, 1, 1).color === undefined, 'valeur de A modifiée à la main après A : devenue manuelle, conservée ; autres valeurs de A retirées');
const back = applique(t2, TA.table(t2, A));
ok(J(back.style.cellStyles) === J(t1.style.cellStyles) && back.style.fontSizePt === 10, 'A puis B puis A : styles de cellule de A seul ; taille de B gardée (A sans taille : convention P5-04)');
const baseOnly = applique(t0, TA.table(t0, B));
ok(baseOnly.style.appliedTheme === undefined && J(Object.assign({}, baseOnly.style, { bodyBackground: t0.style.bodyBackground, bodyColor: t0.style.bodyColor, fontSizePt: t0.style.fontSizePt })) === J(t0.style), 'thème sans styles de cellule : seuls fond / texte / taille changent, aucune trace (P5-04)');
valide(t3, 'tableau A puis B');

// 6. fusions : cellules couvertes jamais stylées
const tf = table(5, 6); tf.content.merges = [{ rowKey: 'r2', columnKey: 'c2', rowSpan: 2, colSpan: 2 }];
['r2|c3', 'r3|c2', 'r3|c3'].forEach(k => { const [r, c] = k.split('|'); tf.content.rows.find(x => x.rowKey === r).cells[c] = { value: null, bindingId: null }; });
const ff = applique(tf, TA.table(tf, A));
ok(K(cs(ff, 2, 2)) === K(cells[7]) && cs(ff, 3, 3).background === undefined && cs(ff, 2, 3).background === undefined, 'fusion : origine stylée, cellules couvertes intactes');
valide(ff, 'tableau fusionné');

// 7. refus atomiques
const avant = J(t0);
ok(!TA.table(t0, { id: 'x', bodyBackground: 'rouge', bodyColor: '#000000' }).ok && J(t0) === avant, 'thème invalide : refus, élément intact');
ok(!TA.table(t0, Object.assign({}, A, { cells: [{}] })).ok, 'styles individuels invalides : refus');
ok(!TA.table(U.createElement('chart'), A).ok && !TA.chart(t0, { id: 'x', style: {} }).ok, 'type incompatible : refus');

// 8. graphiques
const g0 = U.createElement('chart'); g0.content.series.push({ seriesKey: 's2', label: 'Série 2', bindingId: null, cachedPoints: clone(g0.content.series[0].cachedPoints) });
g0.style.seriesStyles.s2 = { color: C.CHART_PALETTE[1], lineWidthPt: 2, showMarkers: false }; g0.style.showLegend = true;
g0.style.axisY.min = 90; g0.style.axisY.max = 110;
const gc = clone(g0.content), gb = clone(g0.bindings), gax = clone([g0.style.axisX, g0.style.axisY]);
const G = { id: 'graphe-a', name: 'Graphique A', style: { palette: ['#111111', '#222222', '#333333'], lineWidthPt: 4, showMarkers: true, markerSizePt: 6, background: '#FAFAFA',
  titleStyle: { color: '#123456', bold: true }, legendStyle: { fontSizePt: 9 }, gridlines: { value: { color: '#ABCDEF', dash: 'dash' } }, axisY: { labelStyle: { color: '#333333' } }, fontFamily: 'Arial', gapWidthPct: 80 } };
const g1 = applique(g0, TA.chart(g0, G));
ok(J(g1.content) === J(gc) && J(g1.bindings) === J(gb), 'graphique : séries, points, liaisons, type intacts');
ok(g1.style.axisY.min === 90 && g1.style.axisY.max === 110 && J(g1.style.axisY.format) === J(gax[1].format) && J(g1.style.axisX.format) === J(gax[0].format) && g1.style.axisY.title === gax[1].title, 'axes : bornes, formats, titres intacts');
ok(g1.style.seriesStyles.s1.color === '#111111' && g1.style.seriesStyles.s2.color === '#222222', 'palette → couleurs des séries par indice');
ok(g1.style.seriesStyles.s1.lineWidthPt === 4 && g1.style.seriesStyles.s1.showMarkers === true && g1.style.seriesStyles.s1.markerSizePt === 6, 'épaisseur et marqueurs des courbes');
ok(g1.style.titleStyle.color === '#123456' && g1.style.titleStyle.bold === true && g1.style.legendStyle.fontSizePt === 9 && g1.style.gridlines.value.color === '#ABCDEF' && g1.style.gridlines.value.dash === 'dash', 'titre, légende, quadrillage');
ok(g1.style.axisY.labelStyle.color === '#333333' && g1.style.background === '#FAFAFA' && g1.style.fontFamily === 'Arial' && g1.style.gapWidthPct === 80, 'libellés d’axe, fond, police, espacement');
valide(g1, 'graphique thème A');
const gm = clone(g0); gm.style.seriesStyles.s2.color = '#ABCDEF'; gm.style.fontFamily = 'Georgia';   // personnalisations manuelles
const og = TA.chart(gm, G), gm1 = applique(gm, og);
ok(gm1.style.seriesStyles.s2.color === '#ABCDEF' && gm1.style.fontFamily === 'Georgia' && gm1.style.seriesStyles.s1.color === '#111111' && og.kept === 2, 'graphique : couleur de série et police manuelles conservées', og.kept);
const G2 = { id: 'graphe-b', name: 'Graphique B', style: { palette: ['#AA0000'] } };
const g2 = applique(g1, TA.chart(g1, G2));
ok(g2.style.seriesStyles.s1.color === '#AA0000' && g2.style.seriesStyles.s2.color === '#AA0000' && g2.style.titleStyle === undefined && g2.style.background === null && g2.style.fontFamily === 'Calibri'
   && g2.style.seriesStyles.s1.lineWidthPt === 2 && g2.style.gridlines === undefined && g2.style.appliedTheme.id === 'graphe-b', 'graphique : A puis B = B sur l’état d’origine', g2.style);
valide(g2, 'graphique A puis B');
const pie = U.createElement('chart'); pie.content.chartType = 'pie';
if (Array.isArray(pie.content.slices) && pie.content.slices.length) { const pp = applique(pie, TA.chart(pie, G)); ok(pp.style.sliceStyles[pie.content.slices[0].sliceKey].color === '#111111', 'secteurs : palette sur les parts'); }

// 9. contrat de la trace (JS) : trace corrompue refusée
const bad = clone(t1); bad.style.appliedTheme.owned[0] = { p: ['bodyColor'], v: 1 };
const pb = U.createBlankProject('X'); pb.slides[0].elements = [bad];
ok(!U.validateProject(pb).ok, 'trace corrompue : refusée par le contrat JS');
const bad2 = clone(g1); bad2.style.appliedTheme.kind = 'table'; const pb2 = U.createBlankProject('X'); pb2.slides[0].elements = [bad2];
ok(!U.validateProject(pb2).ok, 'trace d’un autre type d’objet : refusée');

// 10. CONTRE-AUDIT V108 : chemins de la trace en LISTE BLANCHE (contrat JS + Python) ; retrait sans traversée de prototype ; refus propre
const BAD = 'Trace du thème précédent invalide : aucune modification.';
const avecTrace = (el, entree) => { const e = clone(el); e.style.appliedTheme.owned.push(entree); return e; };
const refuseContrat = el => { const p = U.createBlankProject('X'); p.slides[0].elements = [el]; return !U.validateProject(p).ok; };
const attaques = [];
// 10.1 reproduction du contre-audit : trace qui « possède » axisY.min (90 → 55)
const gmin = avecTrace(g1, { p: ['axisY', 'min'], h: true, o: 55, v: 90 }), gminAvant = J(gmin);
ok(gmin.style.axisY.min === 90 && refuseContrat(gmin), 'trace visant axisY.min : refusée par le contrat JS');
let rmin; try { rmin = TA.chart(gmin, G2); } catch (e) { rmin = { exception: String(e) }; }
ok(rmin && rmin.ok === false && rmin.message === BAD && !rmin.exception, 'trace visant axisY.min : application refusée proprement (aucune modification)', rmin);
ok(J(gmin) === gminAvant && gmin.style.axisY.min === 90, 'trace visant axisY.min : borne inchangée (90), objet source intact');
const stMin = clone(gmin.style); TA.unapply(stMin, 'chart');
ok(stMin.axisY.min === 90, 'unapply direct : axisY.min jamais restauré hors liste blanche');
attaques.push(gmin);
// 10.2 trace __proto__ : refusée, aucune exception, aucune pollution du prototype
const gproto = JSON.parse(J(avecTrace(g1, { p: ['__proto__', '__proto__'], h: true, o: { pollue: 1 }, v: null })));
ok(refuseContrat(gproto), 'trace __proto__ : refusée par le contrat JS');
let rproto, exc = null;
try { rproto = TA.chart(gproto, G2); TA.unapply(clone(gproto.style), 'chart'); TA.unapply(JSON.parse(J(gproto.style))); } catch (e) { exc = String(e); }
ok(exc === null && rproto.ok === false && rproto.message === BAD, 'trace __proto__ : aucune exception, refus explicite', exc || rproto);
ok(({}).pollue === undefined && Object.prototype.pollue === undefined, 'trace __proto__ : prototype non pollué');
attaques.push(gproto);
// 10.3 autres chemins interdits (métier / financier / prototype), graphiques et tableaux
const interditsG = [['axisY', 'max'], ['axisX', 'min'], ['axisY', 'format'], ['axisX', 'format', 'decimals'], ['axisY', 'title'], ['axisY', 'logScale'], ['title'], ['showTitle'],
  ['seriesStyles', 's1', 'chartType'], ['seriesStyles', 's1', 'axis'], ['seriesStyles', 's1', 'label'], ['dataLabels', 'format'], ['gridlines', 'category', 'every'], ['gridlines', 'value', 'minor'],
  ['description', 'text'], ['dateRule'], ['seriesStyles', '__proto__', 'color'], ['constructor', 'prototype'], ['titleStyle', 'constructor'], ['sliceStyles', 'p1', 'label'], ['cellStyles', 'r1', 'c1', 'color']];
interditsG.forEach(p => {
  const e = avecTrace(g1, { p: p, h: true, o: 1, v: 2 }), avant = J(e), r = TA.chart(e, G2);
  ok(refuseContrat(e) && r.ok === false && r.message === BAD && J(e) === avant, 'graphique : chemin interdit refusé ' + p.join('.'));
  attaques.push(e);
});
const interditsT = [['columnStyles', 'c1', 'format'], ['cellStyles', 'r1', 'c1', 'format'], ['rowStyles', 'r1', 'heightPt'], ['cellStyles', 'r1', 'c1', 'background', 'x'], ['bodyColor'],
  ['cellStyles', 'constructor', 'c1', 'color'], ['cellStyles', 'r1', '__proto__', 'color'], ['cellStyles', 'r 1', 'c1', 'color'], ['seriesStyles', 's1', 'color'], ['content', 'rows']];
interditsT.forEach(p => {
  const e = avecTrace(t1, { p: p, h: false, v: 1 }), avant = J(e), r = TA.table(e, A);
  ok(refuseContrat(e) && r.ok === false && r.message === BAD && J(e) === avant, 'tableau : chemin interdit refusé ' + p.join('.'));
  attaques.push(e);
});
// 10.4 traces légitimes V108 : toujours acceptées ; application et retrait inchangés ; objet sans trace : accepté
[t1, g1, gm1].map(clone).forEach((e, i) => { ok(!refuseContrat(e) && U.appliedThemeErrors(e.style.appliedTheme, e.kind).length === 0, 'trace légitime V108 acceptée (' + e.kind + ' ' + i + ')'); });
const tB = applique(t1, TA.table(t1, A));
ok(J(tB.style.cellStyles) === J(t1.style.cellStyles) && J(tB.style.appliedTheme) === J(t1.style.appliedTheme), 'tableau : réappliquer A sur A = même résultat (retrait puis pose)');
const gBack = applique(g1, TA.chart(g1, { id: 'vide', name: 'Vide', style: {} }));
ok(J(gBack.style.seriesStyles) === J(g0.style.seriesStyles) && gBack.style.titleStyle === undefined && gBack.style.appliedTheme === undefined && gBack.style.axisY.min === 90 && gBack.style.axisY.max === 110,
  'graphique : retrait complet du thème légitime, bornes intactes', gBack.style.seriesStyles);
const sansTrace = clone(t0);
ok(!refuseContrat(sansTrace) && TA.table(sansTrace, A).ok, 'objet historique sans appliedTheme : accepté et thème applicable');
// 10.5 matrice de chemins pour la parité Python (verdict JS exporté, recomparé par trame/poc2.py › chemin_theme_autorise)
const chemins = [];
const okT = [['cellStyles', 'r1', 'c1', 'background'], ['cellStyles', 'r_2', 'c-3', 'borders'], ['cellStyles', 'r1', 'c1', 'fontFamily']];
const okG = [['background'], ['frameBorder'], ['showGridlines'], ['titleStyle', 'bold'], ['legendStyle', 'highlightColor'], ['axisX', 'labelStyle', 'color'], ['plotArea', 'opacity'], ['gridlines', 'value', 'dash'],
  ['gridlines', 'category', 'show'], ['dataLabels', 'show'], ['dataLabels', 'hideAll'], ['description', 'position'], ['description', 'style', 'italic'], ['seriesStyles', 's1', 'markerSizePt'], ['sliceStyles', 'p1', 'color']];
okT.forEach(p => { chemins.push({ k: 'table', p: p, js: U.appliedThemePathOk('table', p) }); ok(U.appliedThemePathOk('table', p), 'chemin autorisé (tableau) ' + p.join('.')); });
okG.forEach(p => { chemins.push({ k: 'chart', p: p, js: U.appliedThemePathOk('chart', p) }); ok(U.appliedThemePathOk('chart', p), 'chemin autorisé (graphique) ' + p.join('.')); });
interditsG.forEach(p => chemins.push({ k: 'chart', p: p, js: U.appliedThemePathOk('chart', p) }));
interditsT.forEach(p => chemins.push({ k: 'table', p: p, js: U.appliedThemePathOk('table', p) }));
[[], ['background', ''], ['cellStyles', 'r1', 'c1'], [1], null, 'background'].forEach(p => chemins.push({ k: 'chart', p: p, js: U.appliedThemePathOk('chart', p) }));
['shape', 'toString', 'constructor'].forEach(k => chemins.push({ k: k, p: ['background'], js: U.appliedThemePathOk(k, ['background']) }));

if (process.argv[3]) require('fs').writeFileSync(process.argv[3], J({ valides: produits, invalides: [bad, bad2], attaques: attaques, chemins: chemins }));
console.log(fails ? fails + ' ECHEC(S)' : 'TOUT PASSE');
process.exit(fails ? 1 : 0);
