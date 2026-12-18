global.window = global; global.DeckMaker = {};
const base = process.argv[2];
require(base + '/static/js/atelier/contrats.js');
require(base + '/static/js/atelier/excel-automation.js');
const fx = require(process.argv[3]);
const U = DeckMaker.utils, X = DeckMaker.excelAutomation, SIZE = { widthPt: 960, heightPt: 540 };
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
function proj(els) { return { schemaVersion: 'poc-2', projectId: 'prj-x', name: 'P', sourceKind: 'blank', reportingDate: null, slideSize: SIZE, slides: [{ slideId: 'sld-1', name: null, background: '#FFFFFF', elements: els }] }; }
const valid = (p, m) => { const v = U.validateProject(p); ok(v.ok, m + (v.ok ? '' : ' ' + v.errors.slice(0, 4).join(' | '))); };
const meta = v => ({ name: 'Perf', source: fx[v].source, sha256: fx[v].sha });
const [t1, n1, g1, p1] = fx[1].objs, [t2, n2, g2, p2] = fx[2].objs, [t3, , g3] = fx[3].objs;
// ---- tableau : creation
let T = X.build(t1, meta(1), SIZE);
valid(proj([T]), 'tableau importe valide (contrat JS)');
ok(T.content.rows.length === 5 && T.content.columns.length === 4, 'tableau 5 lignes (en-tete + 4) x 4 colonnes');
ok(T.content.rows[1].cells.c2.value === 1.25 && T.style.columnStyles.c2.format.kind === 'percent', 'valeurs % x100, format pourcentage');
ok(T.style.cellStyles[T.excelLink.keys.headerRow].c1.background === '#1F4E79', 'mise en forme initiale reprise (fond en-tete)');
ok(T.excelLink.keys.rows.map(r => r[0]).join() === 'Fonds A,Fonds B,Fonds C,Fonds D', 'identites de lignes = libelles');
const rB = T.excelLink.keys.rows.find(r => r[0] === 'Fonds B')[1];
T.style.cellStyles[rB] = Object.assign(T.style.cellStyles[rB] || {}, { c3: { background: '#7030A0', bold: true, fontSizePt: 14 } });
T.style.fontSizePt = 9; T.style.columnStyles.c4.align = 'center';
// ---- v2
let cmp = X.compare(T, T.excelLink, t2);
ok(!cmp.error && cmp.changed, 'comparaison v2 : ' + (cmp.summary || cmp.error));
ok(cmp.rowsAdded.length === 3 && cmp.colsAdded.length === 2 && cmp.values.length === 2, 'v2 : 3 lignes, 2 colonnes ajoutees, 2 valeurs modifiees (' + cmp.values.map(v => v.where).join(';') + ')');
let A = X.apply(T, t2, cmp, { sha256: fx[2].sha }, SIZE).element;
valid(proj([A]), 'tableau actualise valide');
ok(A.content.rows.length === 8 && A.content.columns.length === 6, 'tableau reellement 8 lignes x 6 colonnes');
ok(A.layout.width > T.layout.width && A.layout.height > T.layout.height, 'cadre agrandi (' + T.layout.width + '->' + A.layout.width + ', ' + T.layout.height + '->' + A.layout.height + ')');
ok(A.style.fontSizePt === 9, 'taille de police TRAME conservee');
ok(A.style.cellStyles[rB].c3.background === '#7030A0' && A.style.cellStyles[rB].c3.fontSizePt === 14, 'style de cellule personnalise conserve (Fonds B / 3M)');
ok(A.style.columnStyles.c4.align === 'center', 'alignement de colonne personnalise conserve');
const rowA = A.content.rows.find(r => r.rowKey === T.excelLink.keys.rows[0][1]);
ok(rowA.cells.c2.value === 1.31, 'nouvelle valeur Excel appliquee (Fonds A 1M = ' + rowA.cells.c2.value + ')');
const absOld = T.style.columnStyles.c1.widthRatio * T.layout.width, absNew = A.style.columnStyles.c1.widthRatio * A.layout.width;
ok(Math.abs(absOld - absNew) < 0.002, 'largeur absolue des colonnes existantes conservee');
// ---- v3
cmp = X.compare(A, A.excelLink, t3);
ok(!cmp.error && cmp.reordered && cmp.rowsRemoved.includes('Fonds B'), 'v3 : reordonnancement et suppression detectes : ' + (cmp.summary || cmp.error));
let B = X.apply(A, t3, cmp, { sha256: fx[3].sha }, SIZE).element;
valid(proj([B]), 'tableau v3 valide');
const keyC = A.excelLink.keys.rows.find(r => r[0] === 'Fonds C')[1];
ok(B.content.rows[1].rowKey === keyC, 'Fonds C (1re ligne Excel) garde sa cle TRAME');
ok(!B.style.cellStyles || !B.style.cellStyles[rB], 'styles de la ligne supprimee retires, jamais transferes');
ok(B.layout.height < A.layout.height, 'cadre reduit de la hauteur des lignes supprimees');
const amb = JSON.parse(JSON.stringify(t3)); amb.rows[0].label = 'Fonds A'; amb.rows.forEach(r => { r.cells[0].v = r.label; });
const cAmb = X.compare(B, B.excelLink, amb);
ok(!!cAmb.error && /ambigu/.test(cAmb.error), 'libelles en double et structure modifiee : refus explicite');
// ---- nom defini
let N = X.build(n1, meta(1), SIZE); valid(proj([N]), 'plage nommee importee valide');
ok(N.excelLink.keys.columns[1][0] === '1M' && N.excelLink.source.objectType === 'name', 'plage nommee : identite de colonne = en-tete');
// ---- graphique
let G = X.build(g1, meta(1), SIZE);
valid(proj([G]), 'graphique importe valide');
ok(G.content.xKind === 'date' && G.content.series.length === 2, 'graphique : axe de dates, 2 series');
const s1 = G.excelLink.keys.series[0][1];
G.style.seriesStyles[s1].color = '#7030A0'; G.style.title = 'Titre TRAME'; G.style.legendPosition = 'right';
cmp = X.compare(G, G.excelLink, g2);
ok(!cmp.error && cmp.seriesAdded.join() === 'Indice', 'v2 : serie Indice ajoutee detectee : ' + (cmp.summary || cmp.error));
let G2 = X.apply(G, g2, cmp, { sha256: fx[2].sha }, SIZE).element;
valid(proj([G2]), 'graphique actualise valide');
ok(G2.style.seriesStyles[s1].color === '#7030A0', 'couleur violette TRAME conservee');
ok(G2.style.title === 'Titre TRAME' && G2.style.legendPosition === 'right', 'titre et legende personnalises conserves');
ok(G2.content.series[0].cachedPoints[1].y === 103, 'nouvelles valeurs Excel appliquees');
const s3 = G2.excelLink.keys.series[2][1];
ok(G2.style.seriesStyles[s3].color.toUpperCase() !== '#7030A0' && G2.style.seriesStyles[s3].color.toUpperCase() !== G2.style.seriesStyles[G2.excelLink.keys.series[1][1]].color.toUpperCase(), 'nouvelle serie : prochaine couleur libre (' + G2.style.seriesStyles[s3].color + ')');
cmp = X.compare(G2, G2.excelLink, g1); ok(cmp.seriesRemoved.join() === 'Indice', 'serie supprimee detectee');
let P = X.build(p1, meta(1), SIZE); valid(proj([P]), 'camembert importe valide');
const pk = P.excelLink.keys.slices[0][1]; P.style.sliceStyles[pk].color = '#000000';
cmp = X.compare(P, P.excelLink, p2); const P2 = X.apply(P, p2, cmp, { sha256: fx[2].sha }, SIZE).element;
ok(P2.style.sliceStyles[pk].color === '#000000' && P2.content.slices[0].value === 50, 'camembert : valeur actualisee, couleur TRAME conservee');
// ---- A7
const before7 = proj([JSON.parse(JSON.stringify(A))]);
const edit = JSON.parse(JSON.stringify(before7)); edit.slides[0].elements[0].content.rows[1].cells.c2.value = 99;
// P10-18 (arbitrage 2C, Phase 10) : valeur d'une cellule de DONNEES modifiable localement (remplacee par Excel a la
// prochaine actualisation reussie) ; libelles (1re colonne), ligne d'en-tete Excel, formules, lignes restent verrouilles.
ok(!X.lockViolation(before7, edit), 'A7 (P10) : valeur de donnee modifiable localement');
const lab = JSON.parse(JSON.stringify(before7)); lab.slides[0].elements[0].content.rows[1].cells.c1.value = 'Autre';
ok(!!X.lockViolation(before7, lab), 'A7 (P10) : libelle de ligne (identifiant source) refuse');
const hd = JSON.parse(JSON.stringify(before7)), hk = hd.slides[0].elements[0].excelLink.keys.headerRow;
hd.slides[0].elements[0].content.rows.find(r => r.rowKey === hk).cells.c2.value = 'Autre';
ok(!!X.lockViolation(before7, hd), 'A7 (P10) : en-tete Excel refuse');
const fo = JSON.parse(JSON.stringify(before7)); fo.slides[0].elements[0].content.rows[1].cells.c2.formula = { expr: '=1+1', dialect: 'trame-fr-1', state: 'valid', error: null, signature: 'v1:00000000' };
ok(!!X.lockViolation(before7, fo), 'A7 (P10) : creation de formule refusee');
const so = JSON.parse(JSON.stringify(before7)), rs = so.slides[0].elements[0].content.rows; rs.push(rs.splice(1, 1)[0]);
ok(!X.lockViolation(before7, so), 'A7 (P10) : tri (ordre des lignes) libre');
const sty = JSON.parse(JSON.stringify(before7)); sty.slides[0].elements[0].style.fontSizePt = 20; sty.slides[0].elements[0].layout.x = 0.01;
ok(!X.lockViolation(before7, sty), 'A7 : mise en forme, deplacement libres');
const ins = JSON.parse(JSON.stringify(before7)); ins.slides[0].elements[0].content.rows.push({ rowKey: 'rz', cells: {} });
ok(!!X.lockViolation(before7, ins), 'A7 : insertion de ligne refusee');
const del = JSON.parse(JSON.stringify(before7)); del.slides[0].elements = [];
ok(!X.lockViolation(before7, del), 'suppression de l objet permise');
const unl = JSON.parse(JSON.stringify(before7)); delete unl.slides[0].elements[0].excelLink;
ok(!!X.lockViolation(before7, unl), 'retrait de la liaison hors Automatisation speciale refuse');
const g7 = proj([JSON.parse(JSON.stringify(G2))]), gt = JSON.parse(JSON.stringify(g7)); gt.slides[0].elements[0].content.chartType = 'column';
ok(!X.lockViolation(g7, gt), 'A7 : courbes -> histogramme libre');
const gp = JSON.parse(JSON.stringify(g7)); gp.slides[0].elements[0].content.series.pop();
ok(!!X.lockViolation(g7, gp), 'A7 : suppression de serie refusee');
const col = X.collect(proj([A, G2]));
ok(col.length === 2 && col[0].source === 'excel' && col[0].status === 'neutral' && col[0].slideId === 'sld-1', 'collecte P9-09 : source excel, statut non verifie par defaut');
ok(JSON.stringify(X.counters(X.links(proj([A, G2, P])))) === JSON.stringify({ files: 1, tables: 1, charts: 2 }), 'compteurs : un fichier compte une seule fois');
const dupe = U.duplicateElement(A).element; ok(dupe.excelLink.automationId !== A.excelLink.automationId, 'copie : nouvel identifiant d automatisation');
// ---- libelles identiques (vigilance recette finale) : jamais presentes comme une identite fiable
const dupObj = JSON.parse(JSON.stringify(t1)); dupObj.rows[1].label = 'Total'; dupObj.rows[2].label = 'Total';
dupObj.rows.forEach(r => { r.cells[0] = Object.assign({}, r.cells[0], { v: r.label }); });
let D = X.build(dupObj, meta(1), SIZE); valid(proj([D]), 'tableau a libelles en double importe');
const rTot = D.excelLink.keys.rows.filter(r => r[0] === 'Total').map(r => r[1]);
D.style.cellStyles = D.style.cellStyles || {}; D.style.cellStyles[rTot[0]] = { c2: { background: '#7030A0' } };
// P10-18 D5 : donnees modifiees DANS EXCEL = empreinte des donnees differente (invariant du lecteur : signature = sha256 des
// donnees) ; la copie modifiee en porte donc une autre. Assertion de refus inchangee.
const dupSame = JSON.parse(JSON.stringify(dupObj)); dupSame.rows[1].cells[1].v = 9.99; dupSame.signature = 'f'.repeat(64);
let cs = X.compare(D, D.excelLink, dupSame);
ok(!!cs.error && /ambigu/.test(cs.error) && /pas garantie/.test(cs.error), 'libelles en double + donnees modifiees : REFUS (10.2) : ' + (cs.error || cs.summary));
// P10-18 D5 : meme ecart mais cree DANS TRAME (classeur inchange, meme empreinte) : correspondance demontree, Excel retablit
const Dloc = JSON.parse(JSON.stringify(D)); Dloc.content.rows.find(r => r.rowKey === rTot[0]).cells.c2.value = 9.99;
const csLoc = X.compare(Dloc, Dloc.excelLink, JSON.parse(JSON.stringify(dupObj)));
ok(!csLoc.error && csLoc.changed && csLoc.sourceUnchanged && !csLoc.positional, 'libelles en double + modification locale (Excel inchange) : actualisation autorisee : ' + (csLoc.error || csLoc.summary));
const csSame = X.compare(D, D.excelLink, JSON.parse(JSON.stringify(dupObj)));
ok(!csSame.error && !csSame.changed, 'libelles en double, donnees identiques : aucun refus ni transfert');
const dupSwap = JSON.parse(JSON.stringify(dupObj)); dupSwap.rows = [dupSwap.rows[0], dupSwap.rows[3], dupSwap.rows[1], dupSwap.rows[2]];
ok(!!X.compare(D, D.excelLink, dupSwap).error, 'libelles en double reordonnes : refus (aucun style transfere)');
const dupAdd = JSON.parse(JSON.stringify(dupObj)); dupAdd.rows.push(JSON.parse(JSON.stringify(dupAdd.rows[1])));
ok(!!X.compare(D, D.excelLink, dupAdd).error, 'libelles en double + ligne ajoutee : refus');
const gDup = JSON.parse(JSON.stringify(g1)); gDup.series[1].name = gDup.series[0].name;
const GD = X.build(gDup, meta(1), SIZE);
const gDupRev = JSON.parse(JSON.stringify(gDup)); gDupRev.series.reverse(); gDupRev.series[0].points[0].y = 1;
const cg = X.compare(GD, GD.excelLink, gDupRev);
ok(!!cg.error && /ambigu/.test(cg.error), 'series de meme nom + donnees modifiees : refus (10.2)');
console.log(fails ? fails + ' ECHEC(S)' : 'TOUT OK');
process.exitCode = fails ? 1 : 0;
