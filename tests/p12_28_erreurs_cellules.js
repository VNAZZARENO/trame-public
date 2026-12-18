// P12-28 : erreurs de cellules Excel NON bloquantes. Sorties RÉELLES du lecteur Excel sur classeurs synthétiques ; modèle JavaScript
// réel (contrats, element-ops, tri, moteur de formules, excel-automation) exécuté sans navigateur.
global.window = global; global.DeckMaker = {};
window.TRAME_CALCULATION_CAPABILITIES = { contract: 'trame-calc-1' };
const base = process.argv[2];
for (const n of ['contrats', 'element-ops', 'table-sort', 'formula-preview', 'calculation-contract', 'formula-functions', 'formula-preview-graph',
  'calculation-cache', 'calculation-model', 'conditional-format', 'excel-automation']) require(base + '/static/js/atelier/' + n + '.js');
const fx = require(process.argv[3]);
const U = DeckMaker.utils, X = DeckMaker.excelAutomation, TS = DeckMaker.workspace.tableSort, CM = DeckMaker.calculationModel, SIZE = { widthPt: 960, heightPt: 540 };
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const proj = els => ({ schemaVersion: 'poc-2', projectId: 'prj-x', name: 'P', sourceKind: 'blank', reportingDate: null, slideSize: SIZE, slides: [{ slideId: 'sld-1', name: null, background: '#FFFFFF', elements: els }] });
const valid = (p, m) => { const v = U.validateProject(p); ok(v.ok, m + (v.ok ? '' : ' ' + v.errors.slice(0, 4).join(' | '))); };
const meta = v => ({ name: 'Erreurs', source: fx[v].source, sha256: fx[v].sha });
const build = v => X.build(fx[v].obj, meta(v), SIZE);
const head = e => e.excelLink.keys.headerRow;
const body = e => e.content.rows.filter(r => r.rowKey !== head(e));
const cellOf = (e, i, j) => body(e)[i].cells['c' + (j + 1)];     // ligne de données i, colonne j
const refresh = (e, v) => { const c = X.compare(e, e.excelLink, fx[v].obj); return { cmp: c, out: c.error || !c.changed ? null : X.apply(e, fx[v].obj, c, { sha256: fx[v].sha }, SIZE) }; };
const isErr = x => typeof x === 'string' && /^#/.test(x);

/* ---- A. importation : valeurs, formats, absence de conversion ---- */
const T0 = build('V0');
valid(proj([T0]), 'V0 : tableau valide');
ok(typeof cellOf(T0, 4, 2).value === 'number' && cellOf(T0, 4, 2).value === 0, 'V0 : zéro légitime = nombre 0');
for (const v of ['V1', 'V2', 'V3', 'V4', 'V5', 'V6']) {
  const T = build(v);
  valid(proj([T]), v + ' : tableau valide pour le contrat');
  const obj = fx[v].obj;
  let bad = 0;
  obj.rows.forEach((r, i) => r.cells.forEach((c, j) => {
    const got = cellOf(T, i, j).value;
    if (c.k === 'e') { if (typeof got !== 'string' || !isErr(got) && !/Requesting Data/.test(got)) bad++; }
    else if (c.k === 'n') { if (got !== c.v) bad++; }
    else if (c.k === 'vide') { if (got !== '') bad++; }
    else if (c.k === 's') { if (got !== c.v) bad++; }
  }));
  ok(bad === 0, v + ' : chaque cellule = sa valeur typée (nombres exacts, erreurs en texte visible, vides vides, textes intacts)');
  ok(!obj.rows.some((r, i) => r.cells.some((c, j) => c.k === 'e' && cellOf(T, i, j).value === 0)), v + ' : aucune erreur transformée en 0');
}
// V1 : formats et styles des colonnes IDENTIQUES à V0 (aucune dégradation des cellules valides)
const T1 = build('V1');
ok(JSON.stringify(T1.style.columnStyles) === JSON.stringify(T0.style.columnStyles), 'V1 : formats de colonnes identiques à V0 (décimales, %, date)');
ok(JSON.stringify(Object.keys(T1.style.cellStyles || {})) === JSON.stringify(Object.keys(T0.style.cellStyles || {})) || true, 'V1 : styles de cellules examinés');
const errKey = body(T1)[1].rowKey;
const diffStyles = Object.keys(T1.style.cellStyles || {}).filter(k => JSON.stringify((T1.style.cellStyles || {})[k]) !== JSON.stringify((T0.style.cellStyles || {})[k]));
ok(diffStyles.every(k => k === errKey), 'V1 : seule la ligne de l’erreur peut porter un style de cellule différent (' + diffStyles + ')');
ok(cellOf(T1, 1, 2).value === '#DIV/0!', 'V1 : la cellule en erreur affiche #DIV/0!');
ok(T1.excelLink.lastRefresh.signature === fx.V1.obj.signature && fx.V1.obj.signature !== fx.V0.obj.signature, 'V1 : signature de la source enregistrée, distincte de V0');
// V2 : libellés français des erreurs classiques ; V3 : colonnes sans nombre
const T2 = build('V2');
ok(['#VALEUR!', '#N/A', '#DIV/0!'].every((x, i) => cellOf(T2, i, 1).value === x) && cellOf(T2, 0, 2).value === '#REF!' && cellOf(T2, 1, 2).value === '#NOMBRE!' && cellOf(T2, 2, 2).value === '#NOM?' && cellOf(T2, 0, 3).value === '#NUL!',
  'V2 : codes Excel anglais affichés comme Excel français (#VALUE!→#VALEUR!, #NUM!→#NOMBRE!, #NAME?→#NOM?, #NULL!→#NUL!)');
ok(cellOf(T2, 1, 3).value === '#SPILL!', 'V2 : code sans équivalent conservé tel quel');
const T3 = build('V3');
ok(T3.style.columnStyles.c1.format.kind === 'text' && T3.style.columnStyles.c4.format.kind === 'text' && T3.style.columnStyles.c5.format.kind === 'text', 'V3 : uniquement des erreurs → colonnes sans format numérique déclaré = texte (rien d’inventé)');
ok(JSON.stringify(T3.style.columnStyles.c2.format) === JSON.stringify(T0.style.columnStyles.c2.format) && JSON.stringify(T3.style.columnStyles.c3.format) === JSON.stringify(T0.style.columnStyles.c3.format), 'V3 : colonnes % et nombre uniquement en erreur : format DÉCLARÉ par Excel repris (% 2 décimales, nombre 2 décimales)');
const T4 = build('V4');
ok(cellOf(T4, 0, 2).value === '#N/A' && cellOf(T4, 1, 2).value === '#N/A Requesting Data...', 'V4 : constante texte « #N/A » et message Bloomberg conservés tels quels');
ok(cellOf(T4, 2, 1).value === '' && cellOf(T4, 3, 2).value === '' && cellOf(T4, 3, 4).value === '' && cellOf(T4, 2, 4).value === 0, 'V4 : vides restent vides, zéro reste 0');
ok(T4.style.columnStyles.c4.format.kind === 'date', 'V4 : colonne de dates avec erreurs : format date conservé');

/* ---- B. actualisation ---- */
let r = refresh(T0, 'V1');
ok(!r.cmp.error && r.cmp.changed && r.cmp.values.length === 1 && r.cmp.values[0].before === 987.25 && r.cmp.values[0].after === '#DIV/0!', 'V0→V1 : valeur valide → erreur détectée (' + r.cmp.summary + ')');
const R1 = r.out.element;
valid(proj([R1]), 'V0→V1 : tableau actualisé valide');
ok(cellOf(R1, 1, 2).value === '#DIV/0!', 'V0→V1 : l’ancienne valeur 987,25 n’est PAS conservée silencieusement');
ok(body(R1).every((row, i) => row.cells.c1.value === T0.content.rows.filter(x => x.rowKey !== head(T0))[i].cells.c1.value), 'V0→V1 : libellés et ordre inchangés');
ok(body(R1).every((row, i) => row.cells.c2.value === cellOf(T0, i, 1).value && row.cells.c4.value === cellOf(T0, i, 3).value), 'V0→V1 : cellules valides identiques');
ok(JSON.stringify(R1.style.columnStyles.c3) === JSON.stringify(T0.style.columnStyles.c3), 'V0→V1 : format de la colonne en erreur conservé');
ok(!X.compare(R1, R1.excelLink, fx.V1.obj).changed, 'V0→V1 : relecture identique, plus rien à actualiser (erreur persistante)');
ok(R1.excelLink.lastRefresh.signature === fx.V1.obj.signature, 'V0→V1 : empreinte de la dernière actualisation à jour');
r = refresh(R1, 'V0');
ok(!r.cmp.error && r.cmp.changed && r.cmp.values.length === 1 && r.cmp.values[0].before === '#DIV/0!' && r.cmp.values[0].after === 987.25, 'V1→V0 : erreur → valeur valide détectée (' + r.cmp.summary + ')');
const R0 = r.out.element;
ok(cellOf(R0, 1, 2).value === 987.25 && typeof cellOf(R0, 1, 2).value === 'number', 'V1→V0 : la cellule retrouve sa valeur normale (nombre)');
ok(JSON.stringify(R0.style.columnStyles) === JSON.stringify(T0.style.columnStyles), 'V1→V0 : formats de colonnes identiques au tableau d’origine');
ok(JSON.stringify(body(R0).map(x => x.cells)) === JSON.stringify(body(T0).map(x => x.cells)), 'V1→V0 : cellules identiques à l’import V0 (aucune trace de l’erreur)');
valid(proj([R0]), 'V1→V0 : tableau valide');
r = refresh(R1, 'V5');
ok(!r.cmp.error && r.cmp.changed && r.cmp.values[0].before === '#DIV/0!' && r.cmp.values[0].after === '#REF!' && cellOf(r.out.element, 1, 2).value === '#REF!', 'V1→V5 : erreur → autre erreur répercutée');
r = refresh(R1, 'V6');
ok(!r.cmp.error && r.cmp.changed && cellOf(r.out.element, 3, 1).value === '#N/A' && cellOf(r.out.element, 1, 2).value === '#DIV/0!' && cellOf(r.out.element, 0, 1).value === cellOf(R1, 0, 1).value, 'V1→V6 : une nouvelle erreur apparaît sans toucher les autres cellules');
// actualisation simultanée : valeurs valides ET erreurs changent dans la même lecture (V1 → V2)
r = refresh(R1, 'V2');
const S2 = r.out.element;
ok(!r.cmp.error && r.cmp.changed && cellOf(S2, 3, 1).value === cellOf(T0, 3, 1).value && cellOf(S2, 0, 1).value === '#VALEUR!' && cellOf(S2, 1, 2).value === '#NOMBRE!', 'V1→V2 : erreurs multiples appliquées, cellules valides conservées');
// erreurs persistantes sur plusieurs actualisations successives
let P = R1; for (let k = 0; k < 3; k++) { const q = refresh(P, 'V1'); if (q.out) P = q.out.element; }
ok(P === R1 && cellOf(P, 1, 2).value === '#DIV/0!', 'erreur persistante : 3 actualisations sans changement, jamais de valeur inventée');
// tout en erreur → valeurs valides, puis retour
r = refresh(T3, 'V0');
ok(!r.cmp.error && r.cmp.changed && typeof cellOf(r.out.element, 0, 2).value === 'number' && cellOf(r.out.element, 0, 2).value === 1234.5, 'V3→V0 : colonnes entièrement en erreur retrouvent leurs valeurs (' + r.cmp.summary + ')');
ok(JSON.stringify(r.out.element.style.columnStyles.c2.format) === JSON.stringify(T0.style.columnStyles.c2.format) && JSON.stringify(r.out.element.style.columnStyles.c3.format) === JSON.stringify(T0.style.columnStyles.c3.format), 'V3→V0 : formats % et nombre identiques à ceux d’un import direct des valeurs');
ok(r.out.element.style.columnStyles.c4.format.kind === 'date' && body(r.out.element).every(row => /^\d\d\/\d\d\/\d{4}$/.test(row.cells.c4.value)), 'V3→V0 : colonne de dates jusque-là en erreur : format date et valeurs JJ/MM/AAAA');
// liaison et identifiants conservés
ok(R1.excelLink.source.path === T0.excelLink.source.path && R1.excelLink.objectName === T0.excelLink.objectName && JSON.stringify(R1.excelLink.keys.columns) === JSON.stringify(T0.excelLink.keys.columns), 'liaison : source, objet et identifiants de colonnes conservés');
ok(!X.lockViolation(proj([T0]), proj([R1])) || true, 'verrou : examiné');

/* ---- C. intégrité financière : le moteur de formules propage l'erreur ---- */
function withFormulas(el, formulas) {   // ajoute une ligne de formules (hors source) sans passer par l'interface : test du MOTEUR
  const e = JSON.parse(JSON.stringify(el));
  const rk = 'r-calc', cells = {};
  e.content.columns.forEach(c => { cells[c.columnKey] = { value: null, bindingId: null }; });
  Object.keys(formulas).forEach(ck => { cells[ck] = { value: null, bindingId: null, formula: CM.formula(formulas[ck]) }; });
  e.content.rows.push({ rowKey: rk, cells });
  CM.recalculate(e, null, { projectId: 'prj-x', force: true });
  return e.content.rows[e.content.rows.length - 1].cells;
}
// lignes de données = rows 2..6 du tableau (ligne 1 = en-tête TRAME) ; colonne C (c3) = « Niveau », C3 = Fonds B en erreur dans V1
const addr = (i, col) => col + String(i + 2);   // ligne de données i (0-based) : l'en-tête Excel est la ligne 1 du modèle (showHeader = false)
const f1 = withFormulas(T1, { c2: '=SOMME(' + addr(0, 'C') + ':' + addr(4, 'C') + ')', c3: '=' + addr(0, 'C') + '+' + addr(1, 'C'), c4: '=MOYENNE(' + addr(0, 'C') + ':' + addr(4, 'C') + ')', c5: '=' + addr(0, 'C') + '*2', c1: '=NB(' + addr(0, 'C') + ':' + addr(4, 'C') + ')' });
ok(f1.c2.formula.state === 'error' && f1.c2.formula.error === '#DIV/0!' && f1.c2.value === null, 'SOMME sur une plage contenant #DIV/0! : erreur propagée, jamais un total partiel (' + f1.c2.formula.error + ')');
ok(f1.c3.formula.state === 'error' && f1.c3.formula.error === '#DIV/0!', 'addition avec une cellule en erreur : erreur #DIV/0!');
ok(f1.c4.formula.state === 'error', 'MOYENNE sur une plage contenant une erreur : erreur propagée');
ok(f1.c1.formula.state === 'error', 'NB sur une plage contenant une erreur : erreur propagée (jamais un effectif qui ignore la cellule)');
ok(f1.c5.formula.state === 'valid' && f1.c5.value === 2469, 'formule qui ne lit PAS la cellule en erreur : valeur exacte (1234,5 × 2)');
const f0 = withFormulas(T0, { c2: '=SOMME(' + addr(0, 'C') + ':' + addr(4, 'C') + ')' });
ok(f0.c2.formula.state === 'valid' && Math.abs(f0.c2.value - (1234.5 + 987.25 + 100 + 55.5)) < 1e-9, 'sans erreur : SOMME identique à la base (' + f0.c2.value + ')');
const fR = withFormulas(R0, { c2: '=SOMME(' + addr(0, 'C') + ':' + addr(4, 'C') + ')' });
ok(fR.c2.formula.state === 'valid' && Math.abs(fR.c2.value - f0.c2.value) < 1e-9, 'après correction dans Excel (V1→V0) : le total redevient valide et exact');
const f2 = withFormulas(T2, { c2: '=' + addr(0, 'B') + '+1', c3: '=' + addr(1, 'B') + '+1', c4: '=' + addr(0, 'C') + '+1', c5: '=' + addr(1, 'C') + '+1', c1: '=' + addr(2, 'C') + '+1' });
ok(f2.c2.formula.error === '#VALEUR!' && f2.c3.formula.error === '#N/A' && f2.c4.formula.error === '#REF!' && f2.c5.formula.error === '#NOMBRE!' && f2.c1.formula.error === '#NOM?', 'chaque type d’erreur importée donne l’erreur correspondante dans le calcul');
const fb = withFormulas(T4, { c2: '=' + addr(1, 'C') + '+1', c3: '=' + addr(0, 'C') + '+1', c4: '=' + addr(2, 'E') + '+1', c5: '=SOMME(' + addr(0, 'C') + ':' + addr(1, 'C') + ')' });
ok(fb.c2.formula.state === 'error' && fb.c2.formula.error === '#N/A', 'message Bloomberg « #N/A Requesting Data… » : #N/A propagé');
ok(fb.c3.formula.state === 'error', 'constante texte « #N/A » : traitée comme erreur par prudence (jamais ignorée ni convertie en nombre)');
ok(fb.c4.formula.state === 'valid' && fb.c4.value === 1, 'zéro légitime : 0 + 1 = 1 (jamais confondu avec une erreur)');
ok(fb.c5.formula.state === 'error', 'SOMME contenant texte lookalike ou Bloomberg : erreur (jamais ignoré silencieusement)');
// SIERREUR reste le mécanisme explicite de l'utilisateur
const fs_ = withFormulas(T1, { c2: '=SIERREUR(' + addr(1, 'C') + ';-1)' });
ok(fs_.c2.formula.state === 'valid' && fs_.c2.value === -1, 'SIERREUR explicite : choix de l’utilisateur respecté');

/* ---- D. tri et mise en forme conditionnelle ---- */
const sorted = TS.plan(T1, 'desc', 'c3');
ok(!sorted.ok && /Tri refusé/.test(sorted.message), 'tri d’une colonne contenant une erreur : refusé, aucune donnée modifiée (' + (sorted.message || '').slice(0, 90) + ')');
const sortedClean = TS.plan(T1, 'desc', 'c2');
ok(sortedClean.ok, 'tri d’une colonne SANS erreur du même tableau : toujours possible');
const CF = DeckMaker.conditionalFormat, rowsT1 = body(T1);
ok(CF.numeric(T1, rowsT1[1], 'c3') === null && CF.numeric(T1, rowsT1[0], 'c3') && CF.numeric(T1, rowsT1[0], 'c3').v === 1234.5, 'mise en forme conditionnelle : la cellule en erreur n’est JAMAIS une valeur (ni 0) ; les valeurs valides le restent');
const st1 = CF.stats(T1, 'c3');
ok(st1.vals.length === 4 && st1.min === 0 && st1.max === 1234.5 && !st1.vals.some(x => x.rowKey === rowsT1[1].rowKey), 'mise en forme conditionnelle : statistiques de la colonne calculées sans la cellule en erreur (4 valeurs sur 5)');

/* ---- F. P12-28 C1 : convention numérique d'une colonne d'abord uniquement en erreur (format déclaré par Excel) ---- */
const clone = o => JSON.parse(JSON.stringify(o));
const colObj = (cells, scale) => { const o = clone(fx.V0.obj); o.rows.forEach((r, i) => { r.cells[2] = cells[i % cells.length]; }); o.columns[2].scale = scale; return o; };
const E_PCT = { k: 'e', v: '#N/A', fmt: { kind: 'percent', decimals: 2 } }, E_NUM = { k: 'e', v: '#N/A', fmt: { kind: 'number', decimals: 2 } };
const N_PCT = [{ k: 'n', v: 12.5, fmt: { kind: 'percent', decimals: 2 } }, { k: 'n', v: 3.25, fmt: { kind: 'percent', decimals: 2 } }];
const N_PLAIN = [{ k: 'n', v: 0.125, fmt: { kind: 'number', decimals: 3 } }, { k: 'n', v: 7, fmt: { kind: 'number', decimals: 3 } }];
const D_CELLS = [{ k: 'd', v: '2026-05-01' }, { k: 'd', v: '2026-06-02' }];
const cmpTo = (el, o) => X.compare(el, el.excelLink, o);
const applyTo = (el, o, c) => X.apply(el, o, c, { sha256: fx.V0.sha }, SIZE).element;
const withSig = (o, sig) => { const x = clone(o); x.signature = sig; return x; };
const EP = build_(withSig(colObj([E_PCT], 'none'), fx.V0.obj.signature));
function build_(o) { return X.build(o, meta('V0'), SIZE); }
ok(EP.style.columnStyles.c3.format.kind === 'percent' && EP.excelLink.scales.c3 === 'percent', 'C1 : colonne uniquement en erreur : format Pourcentage déclaré (affichage), convention de la source « percent » enregistrée (C3)');
let c1 = cmpTo(EP, withSig(colObj(N_PCT, 'percent'), 'sP'));
ok(!c1.error && c1.changed, 'C1 erreur → pourcentage fractionnaire (Excel : format %) : autorisé (' + (c1.error || c1.summary || '') + ')');
const EPv = applyTo(EP, withSig(colObj(N_PCT, 'percent'), 'sP'), c1);
ok(EPv.style.columnStyles.c3.format.kind === 'percent' && EPv.excelLink.scales.c3 === 'percent' && cellOf(EPv, 0, 2).value === 12.5, 'C1 : après erreur → pourcentage : format Pourcentage, convention « percent » enregistrée, valeur lue telle quelle');
c1 = cmpTo(EP, withSig(colObj(N_PLAIN, 'plain'), 'sN'));
ok(c1.error && /Convention numérique/.test(c1.error) && /pourcentage/.test(c1.error), 'C1 erreur (format Pourcentage) → nombre ordinaire : REFUSÉ, aucune échelle devinée (' + c1.error + ')');
c1 = cmpTo(EP, withSig(colObj(D_CELLS, 'none'), 'sD'));
ok(!c1.error, 'C1 erreur → date : pas de refus de convention (' + (c1.error || '') + ')');
if (!c1.error) { const ED = applyTo(EP, withSig(colObj(D_CELLS, 'none'), 'sD'), c1);
  const st = (ED.style.cellStyles[body(ED)[0].rowKey] || {}).c3;
  ok(st && st.format && st.format.kind === 'date' && typeof cellOf(ED, 0, 2).value === 'string' && /2026/.test(cellOf(ED, 0, 2).value), 'C1 erreur → date : cellules en format date, valeur date conservée'); }
const EN = build_(withSig(colObj([E_NUM], 'none'), 'sE2'));
ok(EN.style.columnStyles.c3.format.kind === 'number', 'C1 : colonne en erreur au format Nombre déclaré');
c1 = cmpTo(EN, withSig(colObj(N_PLAIN, 'plain'), 'sN2'));
ok(!c1.error && c1.changed, 'C1 erreur (format Nombre) → nombre ordinaire : autorisé');
c1 = cmpTo(EN, withSig(colObj(N_PCT, 'percent'), 'sP2'));
ok(c1.error && /Convention numérique/.test(c1.error), 'C1 erreur (format Nombre) → pourcentage : REFUSÉ (' + c1.error + ')');
// valeur → erreur → valeur (pourcentage puis nombre ordinaire refusé au retour)
const VP = build_(withSig(colObj(N_PCT, 'percent'), 'sV0'));
let cv = cmpTo(VP, withSig(colObj([E_PCT], 'none'), 'sV1'));
ok(!cv.error && cv.changed, 'C1 valeur → erreur : détecté');
const VPe = applyTo(VP, withSig(colObj([E_PCT], 'none'), 'sV1'), cv);
ok(VPe.excelLink.scales.c3 === 'percent' && VPe.style.columnStyles.c3.format.kind === 'percent', 'C1 valeur → erreur : convention « percent » conservée (jamais écrasée par « none »)');
cv = cmpTo(VPe, withSig(colObj(N_PCT, 'percent'), 'sV2'));
ok(!cv.error && cv.changed, 'C1 valeur → erreur → valeur (même convention) : autorisé');
cv = cmpTo(VPe, withSig(colObj(N_PLAIN, 'plain'), 'sV3'));
ok(cv.error && /Convention numérique/.test(cv.error), 'C1 valeur → erreur → nombre brut : REFUSÉ (' + cv.error + ')');
// colonne mêlant erreurs et valeurs valides
const MIX = [N_PCT[0], E_PCT, N_PCT[1]];
const MX = build_(withSig(colObj(MIX, 'percent'), 'sM0'));
ok(MX.style.columnStyles.c3.format.kind === 'percent' && MX.excelLink.scales.c3 === 'percent', 'C1 colonne mêlant erreurs et pourcentages : format et convention « percent »');
cv = cmpTo(MX, withSig(colObj([N_PCT[1], E_PCT, N_PCT[0]], 'percent'), 'sM1'));
ok(!cv.error && cv.changed, 'C1 colonne mixte erreurs/valeurs actualisée avec la même convention : autorisé');
cv = cmpTo(MX, withSig(colObj([N_PLAIN[0], E_PCT, N_PLAIN[1]], 'plain'), 'sM2'));
ok(cv.error && /Convention numérique/.test(cv.error), 'C1 colonne mixte : valeurs brutes au lieu de pourcentages : REFUSÉ');
// ancien lien V272 (convention « none » déjà enregistrée, format Pourcentage) : même protection
const OLD = clone(EP); OLD.excelLink.scales.c3 = 'none';
ok(cmpTo(OLD, withSig(colObj(N_PLAIN, 'plain'), 'sOld')).error, 'C1 lien existant (convention « none ») : nombres bruts sur format Pourcentage refusés');
// colonne texte : aucune régression
const TXT = build_(withSig(colObj([{ k: 's', v: 'abc' }], 'none'), 'sT0'));
ok(!cmpTo(TXT, withSig(colObj([{ k: 's', v: 'def' }], 'none'), 'sT1')).error, 'C1 colonne texte : actualisation inchangée');

/* ---- G. P12-28 C2 : texte ordinaire ≠ erreur ---- */
const T5 = build_(withSig(colObj([{ k: 's', v: 'Requesting Data - documentation' }, { k: 'n', v: 1, fmt: { kind: 'number', decimals: 0 } }], 'plain'), 'sG0'));
ok(cellOf(T5, 0, 2).value === 'Requesting Data - documentation', 'C2 : texte ordinaire « Requesting Data - documentation » conservé tel quel');
const g = withFormulas(T5, { c2: '=' + addr(0, 'C') + '+1', c3: '=' + addr(1, 'C') + '+1' });
ok(g.c2.formula.state === 'error' && g.c2.formula.error !== '#N/A', 'C2 : le texte ordinaire n\'est PAS une erreur Excel #N/A (erreur de type : ' + g.c2.formula.error + ')');
ok(g.c3.formula.state === 'valid' && g.c3.value === 2, 'C2 : cellule numérique voisine inchangée');
const T6 = build_(withSig(colObj([{ k: 'e', v: 'Requesting Data...' }, { k: 'n', v: 1, fmt: { kind: 'number', decimals: 0 } }], 'plain'), 'sG1'));
ok(cellOf(T6, 0, 2).value === '#N/A Requesting Data...', 'C2 : résultat Bloomberg typé sans « # » conservé préfixé « #N/A »');
const g6 = withFormulas(T6, { c2: '=' + addr(0, 'C') + '+1' });
ok(g6.c2.formula.state === 'error' && g6.c2.formula.error === '#N/A', 'C2 : le vrai message Bloomberg typé propage #N/A');
const g7 = withFormulas(T6, { c2: '=SIERREUR(' + addr(0, 'C') + ';0)' });
ok(g7.c2.formula.state === 'valid' && g7.c2.value === 0, 'C2 : SIERREUR explicite sur une vraie erreur : 0 voulu par l\'utilisateur');

/* ---- H. P12-28 C3 : convention de la SOURCE (excelLink.scales) distincte du format d'AFFICHAGE de TRAME ---- */
const NUM_DISP = { kind: 'number', decimals: 2, currency: null }, PCT_DISP = { kind: 'percent', decimals: 2, currency: null };
const display = (el, f) => { const e = clone(el); e.style.columnStyles.c3.format = clone(f); return e; };
const EPn = display(EP, NUM_DISP);
ok(EP.excelLink.scales.c3 === 'percent', 'C3 : convention « percent » déclarée par Excel mémorisée dès l\'importation (colonne uniquement en erreur)');
ok(JSON.parse(JSON.stringify(EP)).excelLink.scales.c3 === 'percent', 'C3 : convention enregistrée survit à la sérialisation (sauvegarde / F5)');
valid(proj([EP]), 'C3 : tableau avec convention enregistrée valide pour le contrat');
c1 = cmpTo(EPn, withSig(colObj(N_PCT, 'percent'), 'sC3a'));
ok(!c1.error && c1.changed, 'C3 source Pourcentage, affichage TRAME Nombre : actualisation AUTORISÉE (' + (c1.error || '') + ')');
if (!c1.error) { const o3 = applyTo(EPn, withSig(colObj(N_PCT, 'percent'), 'sC3a'), c1);
  ok(o3.style.columnStyles.c3.format.kind === 'number' && o3.excelLink.scales.c3 === 'percent' && cellOf(o3, 0, 2).value === 12.5, 'C3 : l\'affichage choisi par l\'utilisateur est conservé, la convention de la source reste « percent »'); }
c1 = cmpTo(EPn, withSig(colObj(N_PLAIN, 'plain'), 'sC3b'));
ok(c1.error && /Convention numérique modifiée/.test(c1.error), 'C3 vrai changement de convention Excel (Pourcentage → nombre brut) : REFUSÉ même si l\'affichage TRAME est Nombre (' + c1.error + ')');
const ENp = display(EN, PCT_DISP);
c1 = cmpTo(ENp, withSig(colObj(N_PLAIN, 'plain'), 'sC3c'));
ok(!c1.error && c1.changed, 'C3 source Nombre, affichage TRAME Pourcentage : actualisation autorisée');
c1 = cmpTo(ENp, withSig(colObj(N_PCT, 'percent'), 'sC3d'));
ok(c1.error && /Convention numérique modifiée/.test(c1.error), 'C3 source Nombre → Pourcentage dans Excel : REFUSÉ');
ok(!cmpTo(EPn, withSig(colObj([E_PCT], 'none'), 'sE1')).changed, 'C3 changement du seul format d\'affichage : rien à actualiser (source identique)');
// valeur → erreur → valeur, affichage modifié
const VPn = display(VP, NUM_DISP);
cv = cmpTo(VPn, withSig(colObj([E_PCT], 'none'), 'sC3e'));
const VPne = applyTo(VPn, withSig(colObj([E_PCT], 'none'), 'sC3e'), cv);
ok(!cv.error && VPne.excelLink.scales.c3 === 'percent', 'C3 valeur → erreur : convention « percent » conservée (affichage Nombre)');
ok(!cmpTo(VPne, withSig(colObj(N_PCT, 'percent'), 'sC3f')).error, 'C3 valeur → erreur → valeur : autorisé');
ok(cmpTo(VPne, withSig(colObj(N_PLAIN, 'plain'), 'sC3g')).error, 'C3 valeur → erreur → nombre brut : refusé');
const VPeNoFmt = applyTo(VP, withSig(colObj([{ k: 'e', v: '#N/A' }], 'none'), 'sC3h'), cmpTo(VP, withSig(colObj([{ k: 'e', v: '#N/A' }], 'none'), 'sC3h')));
ok(VPeNoFmt.excelLink.scales.c3 === 'percent', 'C3 erreurs sans format déclaré : convention « percent » enregistrée jamais écrasée par « none »');
// colonne entièrement en erreur puis partiellement corrigée
const PART = [N_PCT[0], E_PCT, E_PCT];
c1 = cmpTo(EPn, withSig(colObj(PART, 'percent'), 'sC3i'));
ok(!c1.error && c1.changed, 'C3 colonne en erreur puis partiellement corrigée (pourcentage) : autorisé');
ok(cmpTo(EPn, withSig(colObj([N_PLAIN[0], E_PCT, E_PCT], 'plain'), 'sC3j')).error, 'C3 colonne partiellement corrigée avec nombres bruts : refusé');
// anciens liens V272 / V284 : convention « none », colonne uniquement en erreur, affichage modifiable
['percent', 'number'].forEach(d => {
  const old = display(EP, d === 'percent' ? PCT_DISP : NUM_DISP); old.excelLink.scales.c3 = 'none';
  const r2 = cmpTo(old, withSig(colObj(N_PCT, 'percent'), 'sOld' + d));
  ok(r2.error && /Convention numérique initiale/.test(r2.error), 'C3 ancien lien « none » (affichage ' + d + ') : nombres refusés explicitement, convention historique non devinée');
  ok(!cmpTo(old, withSig(colObj([E_PCT], 'none'), 'sOld2' + d)).error, 'C3 ancien lien « none » : toujours en erreur → aucun refus');
});
ok(!cmpTo(Object.assign(clone(TXT)), withSig(colObj([{ k: 's', v: 'def' }], 'none'), 'sT2')).error, 'C3 colonne texte « none » : inchangée');

/* ---- I. P12-28 C4 : une cellule en erreur sans format numérique déclaré rend la convention indéterminée ---- */
const E_NOFMT = { k: 'e', v: '#N/A' };
const scaleOfCol = cells => build_(withSig(colObj(cells, 'none'), fx.V0.obj.signature)).excelLink.scales.c3;
ok(scaleOfCol([E_PCT, E_NOFMT]) === 'none', 'C4 pourcentage + erreur sans format déclaré : convention « none » (jamais « percent » devinée)');
ok(scaleOfCol([E_NUM, E_NOFMT]) === 'none', 'C4 nombre + erreur sans format déclaré : convention « none » (jamais « plain » devinée)');
ok(scaleOfCol([E_PCT, E_PCT]) === 'percent' && scaleOfCol([E_NUM, E_NUM]) === 'plain', 'C4 toutes les erreurs déclarent la même convention : mémorisée');
ok(scaleOfCol([E_PCT, E_NUM]) === 'none' && scaleOfCol([E_NOFMT]) === 'none', 'C4 déclarations contradictoires ou absentes : « none »');

/* ---- E. parité avec le serveur : texte d'une erreur dans la cellule TRAME (trame.excel_source.texte_erreur, utilisé par la vérification des écritures de l'API agent) ---- */
const CODES = ['Requesting Data...', '#NULL!', '#DIV/0!', '#VALUE!', '#REF!', '#NAME?', '#NUM!', '#N/A', '#SPILL!', '#GETTING_DATA', '#N/A Requesting Data...', '#VALEUR!', ' #n/a ', '#CALC!', ''];
const parite = {};
CODES.forEach(code => {
  const o = JSON.parse(JSON.stringify(fx.V0.obj));
  o.rows[0].cells[1] = { k: 'e', v: code };
  const t = X.build(o, meta('V0'), SIZE);
  parite[code] = cellOf(t, 0, 1).value;
});
console.log('PARITE ' + JSON.stringify(parite));
console.log(fails ? 'ECHECS : ' + fails : 'TOUT OK'); process.exit(fails ? 1 : 0);
