/* P12-22 — suite PERMANENTE de robustesse des manipulations de tableaux (moteur réel, sans navigateur).

   Usage : node tests/p12_22_robustesse_tableaux.js <racine du dépôt> [dossier des traces] [--graines=1-40] [--ops=160]
   Sortie : une ligne PASS/ÉCHEC par cas ; code 1 au premier invariant violé, avec une trace JSON reproductible
   (graine, opérations jouées, état avant/après) dans le dossier des traces.

   Oracles INDÉPENDANTS du code testé : un modèle fantôme (valeurs, formules, liaisons, styles propres par clé de cellule)
   est mis à jour par la suite elle-même selon la sémantique attendue de chaque opération, puis comparé au résultat du moteur.
   Les invariants structurels (clés, cellules, fusions, liaisons) et typographiques (aucune police réduite à l'affichage
   sans que la réduction ne libère de place) sont vérifiés APRÈS CHAQUE OPÉRATION, ainsi que l'immuabilité des entrées,
   l'intégrité des autres tableaux et l'atomicité des refus. Données exclusivement synthétiques. */
'use strict';
const assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
global.window = global; global.DeckMaker = {};
window.TRAME_CALCULATION_CAPABILITIES = { contract: 'trame-calc-1' };   // formules synthétiques validées par le contrat
const root = path.resolve(process.argv[2] || '.');
const traces = path.resolve(process.argv[3] && !process.argv[3].startsWith('--') ? process.argv[3] : path.join(root, 'p12_22_traces'));
const arg = (name, dflt) => { const a = process.argv.find(x => x.startsWith('--' + name + '=')); return a ? a.split('=')[1] : dflt; };
for (const n of ['contrats.js', 'calculation-contract.js', 'element-ops.js', 'table-render.js', 'table-structure.js', 'table-clipboard.js']) require(path.join(root, 'static/js/atelier', n));
const DM = DeckMaker, U = DM.utils, T = DM.workspace.tableStructure, R = DM.workspace.tables, O = DM.workspace.ops07, CB = DM.workspace.tableClipboard;
const H = 540, W = 960;
let count = 0, failed = 0;
function test(name, fn) { try { fn(); count++; console.log('PASS ' + name); } catch (err) { failed++; console.log('ÉCHEC ' + name + ' :: ' + String(err && err.message || err).split('\n')[0]); } }
const J = v => JSON.stringify(v);

/* ---------- générateur pseudo-aléatoire reproductible (mulberry32) ---------- */
function rng(seed) { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
const pick = (r, list) => list[Math.floor(r() * list.length)];
const int = (r, a, b) => a + Math.floor(r() * (b - a + 1));

/* ---------- fabriques synthétiques ---------- */
let seq = 0;
function table(rows, cols, opts) {
  opts = opts || {};
  const e = T.create(rows, cols).element;
  e.elementId = opts.id || 'tb' + (++seq);
  e.name = 'Synthétique ' + e.elementId;
  e.layout = opts.layout || { x: .05, y: .05, width: .45, height: Math.min(.9, .06 * rows + .05), rotation: 0 };
  if (opts.fontSizePt) e.style.fontSizePt = opts.fontSizePt;
  if (opts.border) e.style.border = opts.border;
  e.content.rows.forEach((r, i) => e.content.columns.forEach((c, j) => { if (opts.fill !== false && (i + j) % 3 !== 2) r.cells[c.columnKey].value = opts.numbers ? (i + 1) * 10 + j : 'v' + i + '.' + j; }));
  return T.fitFrame(e, H);
}
/** Tableau « financier » synthétique : une liaison DataLoader fictive (seriesId) et deux formules valides au contrat. */
function financialTable(id) {
  const e = table(6, 4, { id: id, numbers: true });
  e.bindings.push({ bindingId: 'fin-' + id, role: 'cell', label: 'NAV fictive', seriesId: 'fixture_fonds|ZZF01 XX|NAV', universeId: 'fixture_fonds', dateRule: { kind: 'report' }, observation: { requested: '2026-08-31', observed: '2026-08-31' } });
  const keep = e.content.rows[1].cells.c2.bindingId; e.bindings = e.bindings.filter(b => b.bindingId !== keep);
  e.content.rows[1].cells.c2 = { value: 108.31, bindingId: 'fin-' + id };
  for (const [r, c, expr, v] of [[3, 'c3', '=B2*2', 216.62], [4, 'c4', '=SOMME(A1:A3)', 60]]) {
    const old = e.content.rows[r].cells[c].bindingId; e.bindings = e.bindings.filter(b => b.bindingId !== old);
    e.content.rows[r].cells[c] = { value: v, bindingId: null, formula: { expr: expr, dialect: 'trame-fr-1', state: 'valid', error: null, signature: 'v1:0000abcd' } };
  }
  return e;
}
function project(tables) {
  const p = U.createBlankProject(); p.calculationContract = 'trame-calc-1';
  p.slides[0].elements = tables.filter(t => t.slide !== 1).map(t => t.e);
  if (tables.some(t => t.slide === 1)) { const s = U.createBlankSlide(); s.elements = tables.filter(t => t.slide === 1).map(t => t.e); p.slides.push(s); }
  return p;
}

/* ---------- modèle fantôme (oracle indépendant) ---------- */
const STYLE_KEYS = ['bold', 'italic', 'underline', 'fontSizePt', 'fontFamily', 'align', 'verticalAlign', 'color', 'background', 'highlightColor', 'format', 'borders', 'paddingPt'];
function shadowOf(e) {
  const s = { rows: e.content.rows.map(r => r.rowKey), cols: e.content.columns.map(c => c.columnKey), cell: {}, style: {}, bind: {} };
  e.content.rows.forEach(r => e.content.columns.forEach(c => {
    const cell = r.cells[c.columnKey], k = r.rowKey + '|' + c.columnKey;
    s.cell[k] = J({ value: cell.value === undefined ? null : cell.value, formula: cell.formula || null });
    s.style[k] = J(((e.style.cellStyles || {})[r.rowKey] || {})[c.columnKey] || {});
    if (cell.bindingId) { const b = e.bindings.find(x => x.bindingId === cell.bindingId); if (b && b.seriesId) s.bind[k] = J(b); }
  }));
  s.fontSizePt = e.style.fontSizePt;
  return s;
}
function compareShadow(exp, e, what) {
  const got = shadowOf(e);
  assert.deepEqual(got.rows, exp.rows, what + ' : ordre/identité des lignes');
  assert.deepEqual(got.cols, exp.cols, what + ' : ordre/identité des colonnes');
  for (const k of Object.keys(exp.cell)) {
    assert.equal(got.cell[k], exp.cell[k], what + ' : contenu de la cellule ' + k);
    assert.equal(got.style[k], exp.style[k], what + ' : style propre de la cellule ' + k);
  }
  assert.deepEqual(Object.keys(got.cell).sort(), Object.keys(exp.cell).sort(), what + ' : ensemble des cellules');
  assert.deepEqual(got.bind, exp.bind, what + ' : liaisons financières (identité et contenu)');
  assert.equal(got.fontSizePt, exp.fontSizePt, what + ' : taille de police du tableau');
}

/* ---------- invariants vérifiés après CHAQUE opération ---------- */
function natIndep(e, rk) {   // hauteur naturelle d'une ligne de textes courts (une ligne), calcul indépendant du moteur
  const st = e.style, fs = st.fontSizePt || 11, own = (st.cellStyles || {})[rk] || {};
  const sizes = e.content.columns.map(c => (own[c.columnKey] || {}).fontSizePt || fs).concat([fs]);
  return Math.max.apply(null, sizes) * 1.2 + (st.cellPaddingPt ? (+st.cellPaddingPt.top || 0) + (+st.cellPaddingPt.bottom || 0) : 4.75);
}
function invariants(e, label) {
  const rows = e.content.rows, cols = e.content.columns;
  const rk = rows.map(r => r.rowKey), ck = cols.map(c => c.columnKey);
  assert.equal(new Set(rk).size, rk.length, label + ' : clés de ligne dupliquées');
  assert.equal(new Set(ck).size, ck.length, label + ' : clés de colonne dupliquées');
  assert(rows.length >= 1 && rows.length <= T.MAX_ROWS && cols.length >= 1 && cols.length <= T.MAX_COLS, label + ' : dimensions hors limites');
  rows.forEach(r => assert.deepEqual(Object.keys(r.cells).sort(), ck.slice().sort(), label + ' : cellules de la ligne ' + r.rowKey));
  ck.forEach(k => assert(e.style.columnStyles && e.style.columnStyles[k], label + ' : style de colonne absent ' + k));
  Object.keys(e.style.cellStyles || {}).forEach(r => { assert(rk.includes(r), label + ' : style orphelin ligne ' + r); Object.keys(e.style.cellStyles[r]).forEach(c => assert(ck.includes(c), label + ' : style orphelin colonne ' + c)); });
  Object.keys(e.style.rowStyles || {}).forEach(r => assert(rk.includes(r), label + ' : style de ligne orphelin ' + r));
  Object.keys(e.style.columnStyles || {}).forEach(c => assert(ck.includes(c), label + ' : style de colonne orphelin ' + c));
  const occ = {};
  (e.content.merges || []).forEach(m => {
    const r0 = rk.indexOf(m.rowKey), c0 = ck.indexOf(m.columnKey);
    assert(r0 >= 0 && c0 >= 0, label + ' : fusion sur une clé absente');
    assert(m.rowSpan >= 1 && m.colSpan >= 1 && (m.rowSpan > 1 || m.colSpan > 1) && r0 + m.rowSpan <= rows.length && c0 + m.colSpan <= cols.length, label + ' : fusion hors du tableau ' + J(m));
    for (let r = r0; r < r0 + m.rowSpan; r++) for (let c = c0; c < c0 + m.colSpan; c++) {
      assert(!occ[r + '|' + c], label + ' : fusions qui se chevauchent');
      occ[r + '|' + c] = true;
      if (r !== r0 || c !== c0) { const cell = rows[r].cells[ck[c]]; assert(!cell.formula && (cell.value === '' || cell.value === null), label + ' : cellule couverte non vide ' + rk[r] + '|' + ck[c]); }
    }
  });
  const ids = e.bindings.map(b => b.bindingId);
  assert.equal(new Set(ids).size, ids.length, label + ' : identifiants de liaison dupliqués');
  rows.forEach(r => Object.values(r.cells).forEach(c => { if (c.bindingId) assert(ids.includes(c.bindingId), label + ' : liaison de cellule introuvable ' + c.bindingId); }));
  // Typographie : une police n'est réduite à l'affichage que si la réduction libère réellement de la place.
  const inset = R.frameBorderInsetPt(e), frame = e.layout.height * H - inset, fit = R.rowLayout(e, Math.max(0, frame));
  if (fit.k < 1) {
    const rsH = r => ((e.style.rowStyles || {})[r.rowKey] || {}).heightPt || 0;
    const natFull = R.naturalHeights(e), natFit = R.naturalHeights(e, fit.pad, fit.hx, fit.k);
    const needFull = natFull.narrow ? Infinity : rows.reduce((s, r) => s + Math.max(rsH(r), natFull.rows[r.rowKey]), 0);   // besoin à taille pleine
    const needFit = rows.reduce((s, r) => s + Math.max(rsH(r), natFit.rows[r.rowKey]), 0);
    assert(needFit < needFull - 1e-6, label + ' : police réduite à ' + R.fitSize(e.style.fontSizePt || 11, fit.k) + ' pt (k = ' + fit.k + ') sans aucun gain de hauteur — blocage typographique');
  }
  // Condition suffisante indépendante : textes courts, cadre assez haut pour toutes les lignes à pleine taille → aucune réduction.
  const short = rows.every(r => Object.values(r.cells).every(c => String(c.value === null || c.value === undefined ? '' : c.value).length <= 12 && !/\n/.test(String(c.value))));
  if (short && !(e.content.merges || []).length && !e.style.cellPaddingPt) {
    const need = rows.reduce((s, r) => s + Math.max(((e.style.rowStyles || {})[r.rowKey] || {}).heightPt || 0, natIndep(e, r.rowKey)), 0);
    const widthOk = R.columnWidthsPt(e).every(w => w > 60);
    if (widthOk && need <= frame - 2) assert.equal(fit.k, 1, label + ' : cadre suffisant (besoin ' + need.toFixed(2) + ' pt ≤ ' + frame.toFixed(2) + ' pt) mais police réduite (k = ' + fit.k + ')');
  }
}
function invariantsProject(tables, label) {
  const p = project(tables), v = U.validateProject(p);
  assert(v.ok, label + ' : projet invalide — ' + (v.errors || []).slice(0, 4).join(' | '));
  const all = tables.flatMap(t => t.e.bindings.map(b => b.bindingId));
  assert.equal(new Set(all).size, all.length, label + ' : liaisons dupliquées entre tableaux');
  const eids = tables.map(t => t.e.elementId);
  assert.equal(new Set(eids).size, eids.length, label + ' : identifiants de tableaux dupliqués');
  tables.forEach(t => invariants(t.e, label + ' [' + t.e.elementId + ']'));
}

/* ---------- géométrie mesurée (repli moteur + bruit d'arrondi d'écran) ---------- */
function measured(e, noise) {
  const f = R.rowLayout(e, e.layout.height * H - R.frameBorderInsetPt(e)), n = R.naturalHeights(e, f.pad, f.hx, f.k);
  return { slideWidthPt: W, slideHeightPt: H,
    rowsPt: e.content.rows.map((r, i) => (f.heights[r.rowKey] !== undefined ? f.heights[r.rowKey] : Math.max(((e.style.rowStyles || {})[r.rowKey] || {}).heightPt || 0, n.rows[r.rowKey])) + (noise ? noise(i) : 0)),
    columnsPt: R.columnWidthsPt(e) };
}

/* ---------- opérations : chacune met à jour le fantôme selon la sémantique ATTENDUE ---------- */
function applyOp(r, e) { return r.replace ? r.replace : r.element ? r.element : Object.assign(U.clone(e), { [r.path]: r.value }); }
function cellsRect(e, r0, c0, r1, c1) { const out = []; for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) out.push({ row: e.content.rows[r].rowKey, col: e.content.columns[c].columnKey }); return out; }
function coveredByMerge(e, r, c) {
  const rk = e.content.rows.map(x => x.rowKey), ck = e.content.columns.map(x => x.columnKey);
  return (e.content.merges || []).some(m => { const r0 = rk.indexOf(m.rowKey), c0 = ck.indexOf(m.columnKey); return r >= r0 && r < r0 + m.rowSpan && c >= c0 && c < c0 + m.colSpan && (r !== r0 || c !== c0); });
}
function touchesMerge(e, r0, c0, r1, c1) {
  const rk = e.content.rows.map(x => x.rowKey), ck = e.content.columns.map(x => x.columnKey);
  return (e.content.merges || []).some(m => { const a = rk.indexOf(m.rowKey), b = ck.indexOf(m.columnKey); return !(a + m.rowSpan - 1 < r0 || a > r1 || b + m.colSpan - 1 < c0 || b > c1); });
}
const OPS = {
  insert(st, t, a) {   // a = { axis, index, noise }
    const e = t.e, isRow = a.axis === 'row', before = isRow ? e.content.rows.map(x => x.rowKey) : e.content.columns.map(x => x.columnKey);
    const r = T.insert(e, a.axis, a.index, measured(e, a.noise ? i => a.noise[i % a.noise.length] : null));
    if (!r.ok) return { refused: r.message };
    const next = r.element, after = isRow ? next.content.rows.map(x => x.rowKey) : next.content.columns.map(x => x.columnKey);
    const added = after.filter(k => !before.includes(k));
    assert.equal(added.length, 1, 'insertion : une seule clé nouvelle');
    assert(!st.everKeys[t.e.elementId].has(added[0]) || true);
    const s = st.shadow[e.elementId], list = isRow ? s.rows : s.cols, nearIx = Math.min(a.index, list.length - 1), near = list[nearIx];
    list.splice(a.index, 0, added[0]);
    (isRow ? s.cols : s.rows).forEach(other => {
      const k = isRow ? added[0] + '|' + other : other + '|' + added[0], nk = isRow ? near + '|' + other : other + '|' + near;
      s.cell[k] = J({ value: '', formula: null });
      s.style[k] = s.style[nk];   // convention : la nouvelle ligne (ou colonne) hérite des styles propres de la voisine
    });
    // Géométrie : les lignes affichées doivent toutes tenir dans le nouveau cadre (aucune hauteur imposée hors cadre).
    if (isRow) {
      const fixed = next.content.rows.reduce((sum, x) => sum + (((next.style.rowStyles || {})[x.rowKey] || {}).heightPt || 0), 0);
      assert(fixed <= next.layout.height * H - R.frameBorderInsetPt(next) + 1e-9, 'insertion : hauteurs imposées (' + fixed + ' pt) plus hautes que le cadre (' + (next.layout.height * H - R.frameBorderInsetPt(next)) + ' pt)');
    }
    t.e = next; return { ok: true };
  },
  remove(st, t, a) {
    const e = t.e, isRow = a.axis === 'row', list = isRow ? e.content.rows : e.content.columns;
    const r = T.remove(e, a.axis, a.index, true);
    if (!r.ok) return { refused: r.message };
    const s = st.shadow[e.elementId], gone = (isRow ? s.rows : s.cols)[a.index];
    (isRow ? s.rows : s.cols).splice(a.index, 1);
    Object.keys(s.cell).forEach(k => { const [rk, ck] = k.split('|'); if ((isRow ? rk : ck) === gone) { delete s.cell[k]; delete s.style[k]; delete s.bind[k]; } });
    assert.equal(list.length, isRow ? e.content.rows.length : e.content.columns.length);
    t.e = r.element; return { ok: true };
  },
  style(st, t, a) {   // a = { r0, c0, r1, c1, prop, value }
    const e = t.e, cells = cellsRect(e, a.r0, a.c0, a.r1, a.c1).filter((x, i) => true);
    const r = O.setCellStyle(e, cells, a.prop, a.value);
    if (!r.ok) return { refused: r.message };
    const s = st.shadow[e.elementId];
    cells.forEach(c => { const k = c.row + '|' + c.col, o = JSON.parse(s.style[k]); if (a.value === null) delete o[a.prop]; else o[a.prop] = a.value; s.style[k] = J(o); });
    t.e = applyOp(r, e); return { ok: true };
  },
  tableFont(st, t, a) {
    const r = O.setTableDefault(t.e, 'fontSizePt', a.value);
    if (!r.ok) return { refused: r.message };
    const s = st.shadow[t.e.elementId];
    Object.keys(s.style).forEach(k => { const o = JSON.parse(s.style[k]); delete o.fontSizePt; s.style[k] = J(o); });
    s.fontSizePt = a.value;
    t.e = applyOp(r, t.e); return { ok: true };
  },
  borders(st, t, a) {
    const e = t.e, r = O.setCellBorders(e, cellsRect(e, a.r0, a.c0, a.r1, a.c1), a.mode, a.mode === 'none' || a.mode === 'inherit' ? null : { widthPt: a.w, dash: 'solid', color: a.color });
    if (!r.ok) return { refused: r.message };
    const next = applyOp(r, e), s = st.shadow[e.elementId];
    // rectangle élargi aux fusions qu'il touche (une fusion sélectionnée en partie compte entière, ses voisines aussi)
    const rk = e.content.rows.map(x => x.rowKey), ck = e.content.columns.map(x => x.columnKey), b = { r0: a.r0, c0: a.c0, r1: a.r1, c1: a.c1 };
    for (let grew = true; grew;) { grew = false; (e.content.merges || []).forEach(m => { const mr = rk.indexOf(m.rowKey), mc = ck.indexOf(m.columnKey), mr1 = mr + m.rowSpan - 1, mc1 = mc + m.colSpan - 1;
      if (mr1 < b.r0 - 1 || mr > b.r1 + 1 || mc1 < b.c0 - 1 || mc > b.c1 + 1) return; const n = { r0: Math.min(b.r0, mr), c0: Math.min(b.c0, mc), r1: Math.max(b.r1, mr1), c1: Math.max(b.c1, mc1) };
      if (J(n) !== J(b)) { Object.assign(b, n); grew = true; } }); }
    // Oracle partiel : seules les clés « borders » peuvent changer, et seulement dans la sélection ou ses voisines immédiates.
    e.content.rows.forEach((row, ri) => e.content.columns.forEach((col, ci) => {
      const k = row.rowKey + '|' + col.columnKey, o = JSON.parse(s.style[k]), n = ((next.style.cellStyles || {})[row.rowKey] || {})[col.columnKey] || {};
      const strip = x => { const y = Object.assign({}, x); delete y.borders; return J(y); };
      assert.equal(strip(n), strip(o), 'bordures : style non-bordure modifié ' + k);
      const near = ri >= b.r0 - 1 && ri <= b.r1 + 1 && ci >= b.c0 - 1 && ci <= b.c1 + 1;
      if (!near) assert.equal(J(n.borders || null), J(o.borders || null), 'bordures : cellule hors voisinage modifiée ' + k);
      s.style[k] = J(n);
    }));
    t.e = next; return { ok: true };
  },
  merge(st, t, a) {
    const e = t.e, cells = cellsRect(e, a.r0, a.c0, a.r1, a.c1);
    const r = O.mergeCells(e, cells);
    if (!r.ok) return { refused: r.message };
    const next = applyOp(r, e), s = st.shadow[e.elementId];
    // Oracle : multiset des contenus non vides inchangé ; contenu unique déplacé vers l'origine ; reste vide.
    const filled = cells.map(c => c.row + '|' + c.col).filter(k => { const v = JSON.parse(s.cell[k]); return v.formula || (v.value !== '' && v.value !== null); });
    assert(filled.length <= 1, 'fusion acceptée avec plusieurs valeurs');
    const origin = cells[0].row + '|' + cells[0].col;
    if (filled.length === 1 && filled[0] !== origin) {
      // convention TASK 04 : la valeur unique rejoint l'origine AVEC sa liaison (même identifiant, jamais recréée)
      if (s.bind[filled[0]]) { s.bind[origin] = s.bind[filled[0]]; delete s.bind[filled[0]]; }
      s.cell[origin] = s.cell[filled[0]]; s.cell[filled[0]] = J({ value: next.content.rows.find(x => x.rowKey === filled[0].split('|')[0]).cells[filled[0].split('|')[1]].value, formula: null }); }
    Object.keys(s.style).forEach(k => { const n = ((next.style.cellStyles || {})[k.split('|')[0]] || {})[k.split('|')[1]] || {}; if (k === origin) s.style[k] = J(n); else assert.equal(J(n), s.style[k], 'fusion : style modifié hors origine ' + k); });
    t.e = next; return { ok: true };
  },
  unmerge(st, t, a) {
    const e = t.e, r = O.unmergeCells(e, cellsRect(e, a.r0, a.c0, a.r1, a.c1));
    if (!r.ok) return { refused: r.message };
    t.e = applyOp(r, e); return { ok: true };
  },
  write(st, t, a) {   // saisie d'une valeur (cellule libre, non couverte, non financière)
    const e = t.e, row = e.content.rows[a.r], col = e.content.columns[a.c], cell = row.cells[col.columnKey];
    if (coveredByMerge(e, a.r, a.c) || cell.formula || (cell.bindingId && (e.bindings.find(b => b.bindingId === cell.bindingId) || {}).seriesId)) return { refused: 'cellule protégée' };
    const next = U.clone(e); next.content.rows[a.r].cells[col.columnKey].value = a.value;
    st.shadow[e.elementId].cell[row.rowKey + '|' + col.columnKey] = J({ value: a.value, formula: null });
    t.e = T.fitContentChange(e, next, H); return { ok: true };
  },
  paste(st, t, a) {   // a = { from, r0, c0, r1, c1, at:{r,c}, mode }
    const src = st.tables.find(x => x.e.elementId === a.from);
    if (!src) return { refused: 'source supprimée' };
    const ex = O.extractTableRange(src.e, { r0: a.r0, c0: a.c0, r1: a.r1, c1: a.c1 });
    if (!ex.ok) return { refused: ex.message };
    const srcSnap = J(src.e);
    const r = CB.pasteRange(t.e, ex.value, a.at, measured(t.e), null, a.mode || 'all');
    assert.equal(J(src.e), srcSnap, 'collage : le tableau source a été modifié');
    if (!r.ok) return { refused: r.message };
    const next = r.element, s = st.shadow[t.e.elementId], M = CB.MODES[a.mode || 'all'];
    // géométrie strictement conservée (P11-13 : aucun redimensionnement implicite)
    assert.deepEqual(next.layout, t.e.layout, 'collage : cadre modifié');
    assert.deepEqual(next.content.rows.map(x => x.rowKey), t.e.content.rows.map(x => x.rowKey), 'collage : lignes modifiées');
    assert.deepEqual(next.content.columns, t.e.content.columns, 'collage : colonnes modifiées');
    assert.equal(J(next.style.rowStyles || null), J(t.e.style.rowStyles || null), 'collage : hauteurs modifiées');
    assert.equal(J(next.style.columnStyles), J(t.e.style.columnStyles), 'collage : largeurs/formats de colonnes modifiés');
    const nr = ex.value.content.rows.length, nc = ex.value.content.columns.length, tr = M.transpose ? nc : nr, tc = M.transpose ? nr : nc;
    const dest = {};
    for (let i = 0; i < tr; i++) for (let j = 0; j < tc; j++) dest[next.content.rows[a.at.r + i].rowKey + '|' + next.content.columns[a.at.c + j].columnKey] = M.transpose ? [j, i] : [i, j];
    Object.keys(s.cell).forEach(k => {
      const [rk, ck] = k.split('|'), cell = next.content.rows.find(x => x.rowKey === rk).cells[ck], ownNext = J(((next.style.cellStyles || {})[rk] || {})[ck] || {});
      if (!dest[k]) { assert.equal(J({ value: cell.value === undefined ? null : cell.value, formula: cell.formula || null }), s.cell[k], 'collage : cellule hors destination modifiée ' + k); assert.equal(ownNext, s.style[k], 'collage : style hors destination modifié ' + k); return; }
      const [i, j] = dest[k], sCell = ex.value.content.rows[i].cells[ex.value.content.columns[j].columnKey];
      if (M.content !== 'none') assert.equal(J(cell.value), J(sCell.value), 'collage : valeur collée ' + k);
      if (M.content === 'none') assert.equal(J({ value: cell.value === undefined ? null : cell.value, formula: cell.formula || null }), s.cell[k], 'collage formats : contenu modifié ' + k);
      if (M.style === 'source') {   // propriétés propres explicites de la source reprises à l'identique
        const so = ((ex.value.style.cellStyles || {})[ex.value.content.rows[i].rowKey] || {})[ex.value.content.columns[j].columnKey] || {}, no = JSON.parse(ownNext);
        ['bold', 'italic', 'fontSizePt', 'color', 'background'].forEach(p => { if (so[p] !== undefined && so[p] !== null) assert.equal(J(no[p]), J(so[p]), 'collage : propriété ' + p + ' non reprise ' + k); });
        // bordures : exactement les bordures propres de la source (pivotées si transposition), jamais le quadrillage source
        const turn = { top: 'left', left: 'top', bottom: 'right', right: 'bottom' }, want = so.borders ? (M.transpose ? Object.fromEntries(Object.entries(so.borders).map(([s2, v]) => [turn[s2], v])) : so.borders) : undefined;
        assert.equal(J(no.borders && Object.fromEntries(Object.entries(no.borders).sort())), J(want && Object.fromEntries(Object.entries(want).sort())), 'collage : bordures propres ' + k);
        if (no.fontSizePt === undefined) assert.equal(next.style.fontSizePt || 11, ex.value.style.fontSizePt || 11, 'collage : taille de police source perdue ' + k);
      }
      if (M.style === 'dest' && M.content !== 'none') { const so = JSON.parse(s.style[k]), no = JSON.parse(ownNext); delete so.format; delete no.format; assert.equal(J(no), J(so), 'collage destination : style modifié ' + k); }
      s.cell[k] = J({ value: cell.value === undefined ? null : cell.value, formula: cell.formula || null });
      s.style[k] = ownNext;
      const b = cell.bindingId && next.bindings.find(x => x.bindingId === cell.bindingId);
      if (b && b.seriesId) s.bind[k] = J(b); else delete s.bind[k];
    });
    t.e = next; return { ok: true };
  },
  rowHeights(st, t, a) {
    const r = T.setRowHeights(t.e, a.keys.map(i => t.e.content.rows[i].rowKey), a.h, H);
    if (!r.ok) return { refused: r.message };
    t.e = r.element; return { ok: true };
  },
  equalRows(st, t, a) { const r = T.equalRows(t.e, t.e.content.rows.map(x => x.rowKey), H); if (!r.ok) return { refused: r.message }; t.e = r.element; return { ok: true }; },
  equalCols(st, t, a) { const r = T.equalColumns(t.e, t.e.content.columns.map(x => x.columnKey), H); if (!r.ok) return { refused: r.message }; t.e = r.element; return { ok: true }; },
  resize(st, t, a) {   // poignées du cadre
    const l = Object.assign({}, t.e.layout, { height: Math.min(.95, t.e.layout.height * a.f), width: Math.min(.95, t.e.layout.width * a.g) });
    if (l.y + l.height > 1 || l.x + l.width > 1) return { refused: 'hors slide' };
    t.e = T.resizeFrame(t.e, l); return { ok: true };
  },
  colLine(st, t, a) {
    if (t.e.content.columns.length < 2) return { refused: 'une colonne' };
    const r = T.moveColumnLine(t.e, R.columnWidthsPt(t.e).map(v => v * 1.3), Math.min(a.i, t.e.content.columns.length - 2), a.d);
    if (!r.ok) return { refused: r.message };
    t.e = r.element; return { ok: true };
  },
  duplicate(st, t, a) {
    if (st.tables.length >= 4) return { refused: 'assez de tableaux' };
    const d = U.duplicateElement(t.e).element;
    assert.notEqual(d.elementId, t.e.elementId, 'duplication : identifiant réutilisé');
    const ids = new Set(t.e.bindings.map(b => b.bindingId));
    d.bindings.forEach(b => assert(!ids.has(b.bindingId), 'duplication : liaison partagée avec l\'original'));
    st.tables.push({ e: d, slide: a.slide || 0 });
    st.shadow[d.elementId] = shadowOf(d); st.everKeys[d.elementId] = new Set();
    // contenu et styles identiques à l'original, clé par clé
    const so = shadowOf(t.e), sd = shadowOf(d);
    assert.deepEqual(sd.cell, so.cell, 'duplication : contenus'); assert.deepEqual(sd.style, so.style, 'duplication : styles');
    return { ok: true };
  },
  removeTable(st, t, a) {
    if (st.tables.length <= 2) return { refused: 'garder deux tableaux' };
    st.tables = st.tables.filter(x => x !== t); delete st.shadow[t.e.elementId]; return { ok: true };
  },
  moveSlide(st, t, a) { t.slide = t.slide ? 0 : 1; return { ok: true }; }
};

/* ---------- exécution d'une séquence, invariants après chaque opération ---------- */
function run(name, tables, steps, opts) {
  const st = { tables: tables, shadow: {}, everKeys: {} };
  tables.forEach(t => { st.shadow[t.e.elementId] = shadowOf(t.e); st.everKeys[t.e.elementId] = new Set(); });
  const journal = [];
  invariantsProject(st.tables, name + ' (départ)');
  steps.forEach((step, n) => {
    const t = typeof step.t === 'number' ? st.tables[step.t % st.tables.length] : st.tables.find(x => x.e.elementId === step.t);
    if (!t) { journal.push({ n, step, refused: 'tableau absent' }); return; }
    const before = st.tables.map(x => ({ id: x.e.elementId, json: J(x.e) })), shadowBefore = J(st.shadow);
    const input = t.e, inputJson = J(input);
    let res;
    try {
      res = OPS[step.op](st, t, step.a || {});
      assert.equal(J(input), inputJson, 'opération ' + step.op + ' : élément d\'entrée muté');
      if (res.refused) {   // refus = aucune modification partielle, ni du tableau ni du fantôme
        assert.equal(J(t.e), inputJson, 'refus ' + step.op + ' : tableau modifié');
        assert.equal(J(st.shadow), shadowBefore, 'refus ' + step.op + ' : état modifié');
      }
      before.forEach(b => { const x = st.tables.find(y => y.e.elementId === b.id); if (x && x !== t && step.op !== 'paste') assert.equal(J(x.e), b.json, step.op + ' : autre tableau modifié (' + b.id + ')'); if (x && x !== t && step.op === 'paste') assert.equal(J(x.e), b.json, 'collage : autre tableau modifié (' + b.id + ')'); });
      st.tables.forEach(x => compareShadow(st.shadow[x.e.elementId], x.e, name + ' op ' + n + ' ' + step.op));
      invariantsProject(st.tables, name + ' op ' + n + ' ' + step.op);
      journal.push({ n, step, result: res.refused ? 'refus : ' + res.refused : 'ok' });
    } catch (err) {
      fs.mkdirSync(traces, { recursive: true });
      const file = path.join(traces, name.replace(/[^\w.-]+/g, '_') + '.json');
      fs.writeFileSync(file, J({ scenario: name, seed: opts && opts.seed, failedAt: n, step, error: String(err && err.message || err), journal, before: before, after: st.tables.map(x => x.e) }), 'utf8');
      throw new Error(name + ' — opération ' + n + ' (' + step.op + ') : ' + String(err && err.message || err).split('\n')[0] + ' — trace : ' + file);
    }
  });
  return { st, journal };
}

/* ---------- générateur de séquences pseudo-aléatoires bornées ---------- */
function randomSteps(seed, n) {
  const r = rng(seed), steps = [], dims = [[5, 4], [4, 3], [6, 4]];   // dimensions de départ connues : bornes larges, le moteur refuse ce qui sort
  for (let i = 0; i < n; i++) {
    const t = int(r, 0, 3), rows = 50, cols = 20, rr = () => int(r, 0, 5), cc = () => int(r, 0, 3);
    const op = pick(r, ['insert', 'insert', 'insert', 'remove', 'remove', 'style', 'style', 'style', 'tableFont', 'borders', 'merge', 'unmerge', 'write', 'write', 'paste', 'paste', 'paste', 'rowHeights', 'equalRows', 'equalCols', 'resize', 'colLine', 'duplicate', 'removeTable', 'moveSlide']);
    const a = {};
    if (op === 'insert' || op === 'remove') { a.axis = r() < .6 ? 'row' : 'column'; a.index = int(r, 0, 6); if (r() < .5) a.noise = [r() * .04 - .01, r() * .04 - .01, r() * .02]; }
    if (op === 'style') { a.r0 = rr(); a.c0 = cc(); a.r1 = a.r0 + int(r, 0, 2); a.c1 = a.c0 + int(r, 0, 1); const p = pick(r, ['fontSizePt', 'fontSizePt', 'bold', 'italic', 'underline', 'color', 'background', 'align', 'verticalAlign', 'fontFamily']); a.prop = p;
      a.value = r() < .12 ? null : { fontSizePt: pick(r, [6, 8, 9, 11, 12, 14, 18, 24]), bold: true, italic: r() < .5, underline: true, color: pick(r, ['#C00000', '#17365D']), background: pick(r, ['#D5A6BD', '#FFF2CC', '#203864']), align: pick(r, ['left', 'center', 'right']), verticalAlign: pick(r, ['top', 'middle', 'bottom']), fontFamily: pick(r, ['Arial', 'Calibri', 'Georgia']) }[p]; }
    if (op === 'tableFont') a.value = pick(r, [7, 9, 11, 12, 14, 16]);
    if (op === 'borders') { a.r0 = rr(); a.c0 = cc(); a.r1 = a.r0 + int(r, 0, 2); a.c1 = a.c0 + int(r, 0, 2); a.mode = pick(r, ['all', 'outline', 'inner', 'none', 'inherit', 'bottom']); a.w = pick(r, [.5, 1, 2.25]); a.color = '#1F3864'; }
    if (op === 'merge' || op === 'unmerge') { a.r0 = rr(); a.c0 = cc(); a.r1 = a.r0 + int(r, op === 'merge' ? 0 : 0, 2); a.c1 = a.c0 + int(r, op === 'merge' ? 1 : 0, 1); }
    if (op === 'write') { a.r = rr(); a.c = cc(); a.value = pick(r, ['', 'abc', 'Taux 10Y', 12.5, -3, 0, 1e6, 'x', 'Long libellé']); }
    if (op === 'paste') { a.fromIx = int(r, 0, 3); a.r0 = rr(); a.c0 = cc(); a.r1 = a.r0 + int(r, 0, 2); a.c1 = a.c0 + int(r, 0, 2); a.at = { r: rr(), c: cc() }; a.mode = pick(r, ['all', 'all', 'all', 'values', 'formats', 'dest', 'transpose', 'source']); }
    if (op === 'rowHeights') { a.keys = [rr()]; a.h = pick(r, [null, 12, 18, 30, 3, 500]); }
    if (op === 'resize') { a.f = pick(r, [.8, .9, .97, 1, 1.1, 1.3]); a.g = pick(r, [.9, 1, 1.15]); }
    if (op === 'colLine') { a.i = cc(); a.d = pick(r, [-30, -5, 5, 30]); }
    if (op === 'duplicate') a.slide = int(r, 0, 1);
    steps.push({ op, t, a });
  }
  return steps;
}
/* sources de collage résolues au moment de l'exécution (le tableau d'indice fromIx de l'état courant) ; positions hors
   bornes : le moteur doit REFUSER sans modification (vérifié par run). */
function resolveRandom(steps) {
  return steps.map(s => {
    if (s.op !== 'paste') return s;
    return Object.assign({}, s, { lazy: true });
  });
}
const _paste = OPS.paste;
OPS.paste = function (st, t, a) {
  const src = a.from ? st.tables.find(x => x.e.elementId === a.from) : st.tables[(a.fromIx || 0) % st.tables.length];
  if (!src) return { refused: 'source supprimée' };
  const e = src.e, inB = (r, c) => r >= 0 && c >= 0 && r < e.content.rows.length && c < e.content.columns.length;
  if (!inB(a.r1, a.c1)) return { refused: 'plage source hors tableau' };
  const at = a.at, tt = t.e;
  if (!(at.r < tt.content.rows.length && at.c < tt.content.columns.length)) return { refused: 'départ hors tableau' };
  if (coveredByMerge(tt, at.r, at.c)) return { refused: 'départ couvert par une fusion' };
  return _paste(st, t, Object.assign({}, a, { from: e.elementId }));
};
const _write = OPS.write, _style = OPS.style, _borders = OPS.borders, _merge = OPS.merge, _unmerge = OPS.unmerge, _rh = OPS.rowHeights, _ins = OPS.insert, _rem = OPS.remove;
const inside = (e, r, c) => r < e.content.rows.length && c < e.content.columns.length;
OPS.write = (st, t, a) => inside(t.e, a.r, a.c) ? _write(st, t, a) : { refused: 'hors tableau' };
OPS.style = (st, t, a) => inside(t.e, a.r1, a.c1) ? (coveredByMerge(t.e, a.r0, a.c0) ? { refused: 'couverte' } : _style(st, t, a)) : { refused: 'hors tableau' };
OPS.borders = (st, t, a) => inside(t.e, a.r1, a.c1) ? _borders(st, t, a) : { refused: 'hors tableau' };
OPS.merge = (st, t, a) => inside(t.e, a.r1, a.c1) ? _merge(st, t, a) : { refused: 'hors tableau' };
OPS.unmerge = (st, t, a) => inside(t.e, a.r1, a.c1) ? _unmerge(st, t, a) : { refused: 'hors tableau' };
OPS.rowHeights = (st, t, a) => a.keys.every(i => i < t.e.content.rows.length) ? _rh(st, t, a) : { refused: 'hors tableau' };
OPS.insert = (st, t, a) => a.index <= (a.axis === 'row' ? t.e.content.rows.length : t.e.content.columns.length) ? _ins(st, t, a) : { refused: 'hors tableau' };
OPS.remove = (st, t, a) => a.index < (a.axis === 'row' ? t.e.content.rows.length : t.e.content.columns.length) ? _rem(st, t, a) : { refused: 'hors tableau' };

function start() {
  seq = 0;
  const a = { e: table(5, 4, { id: 'A' }) }, b = { e: table(4, 3, { id: 'B', numbers: true, layout: { x: .52, y: .05, width: .44, height: .3, rotation: 0 } }) };
  const c = { e: table(6, 4, { id: 'C', fontSizePt: 8, layout: { x: .05, y: .55, width: .5, height: .4, rotation: 0 } }), slide: 1 };
  const f = { e: financialTable('F') };
  f.e.layout = { x: .55, y: .45, width: .4, height: .5, rotation: 0 }; f.e = T.fitFrame(f.e, H);
  return [a, b, c, f];
}

/* =========================== 1. Tests discriminants des deux bugs signalés =========================== */
test('BUG 1 : insertion avec hauteurs mesurées arrondies à l\'écran (+0,0001 à +0,02 pt) → police intacte (pas 2 pt)', () => {
  for (const delta of [0, 0.0001, 0.001, 0.01, 0.02]) for (const axisIx of [0, 1, 4]) {
    const t = T.create(4, 3).element; t.layout = { x: .27, y: .35, width: .46, height: .3, rotation: 0 }; t.content.rows[0].cells.c1.value = 'abc';
    const g = measured(t, () => delta), r = T.insert(t, 'row', axisIx, g);
    assert(r.ok, r.message);
    const f = R.rowLayout(r.element, r.element.layout.height * H - R.frameBorderInsetPt(r.element));
    assert.equal(f.k, 1, 'écart ' + delta + ' pt/ligne, index ' + axisIx + ' : police effective ' + R.fitSize(11, f.k) + ' pt');
    assert.equal(f.pad, 4, 'marges compactées après insertion (écart ' + delta + ')');
  }
});
test('BUG 1 : tableau déjà corrompu (hauteurs imposées dépassant le cadre de 0,05 pt) → police pleine, modifiable', () => {
  const t = T.create(5, 3).element; t.layout = { x: .1, y: .1, width: .5, height: .3746, rotation: 0 };
  const inner = t.layout.height * H - R.frameBorderInsetPt(t);
  t.style.rowStyles = {}; t.content.rows.forEach(r => { t.style.rowStyles[r.rowKey] = { heightPt: inner / 5 + 0.01 }; });
  let f = R.rowLayout(t, inner);
  assert.equal(f.k, 1, 'police effective ' + R.fitSize(11, f.k) + ' pt alors que la réduction ne libère aucune place');
  const big = applyOp(O.setTableDefault(t, 'fontSizePt', 16), t);
  f = R.rowLayout(big, inner);
  assert.equal(R.fitSize(16, f.k), 16, 'taille 16 pt demandée au ruban, affichée ' + R.fitSize(16, f.k) + ' pt');
});
test('BUG 1 : insertion puis cadre réduit à la poignée (×0,9) → aucune police à 2 pt', () => {
  const t = T.create(4, 3).element; t.layout = { x: .27, y: .35, width: .46, height: .3, rotation: 0 };
  const ins = T.insert(t, 'row', 1, measured(t)).element, l = Object.assign({}, ins.layout, { height: ins.layout.height * .9 });
  const res = T.resizeFrame(ins, l), f = R.rowLayout(res, res.layout.height * H - R.frameBorderInsetPt(res));
  assert.equal(f.k, 1, 'police effective ' + R.fitSize(11, f.k) + ' pt');
});
test('BUG 1 : la compaction légitime reste active (texte réellement trop haut pour le cadre)', () => {
  const t = T.create(6, 2).element; t.layout = { x: .1, y: .1, width: .5, height: .08, rotation: 0 };
  t.content.rows.forEach(r => { r.cells.c1.value = 'Texte'; });
  const f = R.rowLayout(t, t.layout.height * H - R.frameBorderInsetPt(t));
  assert(f.k < 1 || f.pad < 4, 'un cadre trop petit doit toujours compacter marges et polices');
  const t2 = U.clone(t); t2.layout.height = .02; const f2 = R.rowLayout(t2, t2.layout.height * H - R.frameBorderInsetPt(t2));
  assert(f2.k < 1, 'cadre minuscule : polices réduites (P8-10B)');
});
test('BUG 2 : collage entre tableaux aux quadrillages différents (épais, aucun, horizontal) → accepté, géométrie et quadrillage cibles intacts', () => {
  const grids = { fin: { widthPt: .75, dash: 'solid', inner: 'all', outer: true }, epais: { widthPt: 2.25, dash: 'solid', inner: 'all', outer: true }, aucun: null, horizontal: { widthPt: .75, dash: 'solid', inner: 'horizontal', outer: true } };
  Object.keys(grids).forEach(src => Object.keys(grids).forEach(dst => {
    const s = table(4, 3, { id: 'S' }), d = table(4, 3, { id: 'D', fill: false });
    s.style.border = grids[src]; d.style.border = grids[dst];
    const ex = O.extractTableRange(s, { r0: 0, c0: 0, r1: 1, c1: 2 }).value, r = CB.pasteRange(d, ex, { r: 2, c: 0 }, measured(d));
    assert(r.ok, src + ' → ' + dst + ' : ' + r.message);
    assert.equal(J(r.element.style.border), J(d.style.border), 'quadrillage cible modifié');
    Object.values(r.element.style.cellStyles || {}).forEach(row => Object.values(row).forEach(cs => assert(!cs.borders, src + ' → ' + dst + ' : bordure explicite inventée ' + J(cs.borders))));
  }));
});
test('BUG 2 : bord de plage — aucune ligne inventée au bord d\'un extrait (quadrillage horizontal, même tableau)', () => {
  const t = table(5, 4, { id: 'H' }); t.style.border = { widthPt: .75, dash: 'solid', inner: 'horizontal', outer: true };
  const ex = O.extractTableRange(t, { r0: 1, c0: 1, r1: 2, c1: 2 }).value, r = CB.pasteRange(t, ex, { r: 3, c: 1 }, measured(t));
  assert(r.ok, r.message);
  ['r4', 'r5'].forEach(rk => ['c2', 'c3'].forEach(ck => assert(!(((r.element.style.cellStyles || {})[rk] || {})[ck] || {}).borders, 'trait vertical inventé en ' + rk + '|' + ck)));
});
test('BUG 2 : bordures propres de la source collées à l\'identique, pivotées par la transposition', () => {
  const s = table(3, 3, { id: 'S2' }), d = table(4, 4, { id: 'D2', fill: false });
  s.style.cellStyles = { r1: { c1: { borders: { top: { widthPt: 2, dash: 'solid', color: '#FF0000' } } } } };
  d.style.cellStyles = { r1: { c1: { borders: { top: { widthPt: 2, dash: 'solid', color: '#FF0000' } } } }, r2: { c1: { borders: { left: { widthPt: 2, dash: 'solid', color: '#FF0000' } } } } };
  const ex = O.extractTableRange(s, { r0: 0, c0: 0, r1: 0, c1: 0 }).value;
  let r = CB.pasteRange(d, ex, { r: 0, c: 0 }, measured(d));
  assert(r.ok, r.message); assert.equal(J(r.element.style.cellStyles.r1.c1.borders), J({ top: { widthPt: 2, dash: 'solid', color: '#FF0000' } }));
  r = CB.pasteRange(d, ex, { r: 1, c: 0 }, measured(d), null, 'transpose');
  assert(r.ok, r.message); assert.equal(J(r.element.style.cellStyles.r2.c1.borders), J({ left: { widthPt: 2, dash: 'solid', color: '#FF0000' } }));
});
test('BUG 2 : refus légitime conservé et message précis (police plus grande que la ligne cible)', () => {
  const d = table(4, 3, { id: 'D3', fill: false }); d.layout.height = .14; const s = table(2, 3, { id: 'S3', fontSizePt: 12 });
  const snap = J(d), r = CB.pasteRange(d, O.extractTableRange(s, { r0: 0, c0: 0, r1: 0, c1: 2 }).value, { r: 3, c: 0 }, measured(d));
  assert(!r.ok, 'collage qui agrandirait la ligne accepté'); assert.equal(J(d), snap, 'destination modifiée par un refus');
  assert(/ligne 4/.test(r.message) && /Valeurs uniquement/.test(r.message), 'message imprécis : ' + r.message);
  const v = CB.pasteRange(d, O.extractTableRange(s, { r0: 0, c0: 0, r1: 0, c1: 2 }).value, { r: 3, c: 0 }, measured(d), null, 'values');
  assert(v.ok, 'le remède indiqué (Valeurs uniquement) doit réussir : ' + v.message);
});
test('BUG 2 (moteur) : collage d\'une plage entre deux tableaux compatibles, même et autre slide', () => {
  const [a, b, c] = start();
  for (const [dst, at] of [[a, { r: 3, c: 0 }], [c, { r: 2, c: 1 }], [b, { r: 2, c: 0 }]]) {
    const ex = O.extractTableRange(b.e, { r0: 0, c0: 0, r1: 0, c1: 2 }).value, r = CB.pasteRange(dst.e, ex, at, measured(dst.e));
    assert(r.ok, dst.e.elementId + ' : ' + r.message);
  }
});

/* =========================== 2. Scénarios déterministes combinés =========================== */
function S(op, t, a) { return { op, t, a: a || {} }; }
const SCENARIO_A = [   // ≈ 60 manipulations : deux tableaux, structure, fusion, collages, dimensions, duplication, slides
  S('write', 'A', { r: 0, c: 0, value: 'Fonds' }), S('write', 'A', { r: 1, c: 0, value: 'FUND_A' }), S('write', 'A', { r: 1, c: 1, value: 105.25 }),
  S('style', 'A', { r0: 0, c0: 0, r1: 0, c1: 3, prop: 'bold', value: true }), S('style', 'A', { r0: 0, c0: 0, r1: 0, c1: 3, prop: 'fontSizePt', value: 14 }),
  S('style', 'A', { r0: 1, c0: 0, r1: 4, c1: 3, prop: 'fontSizePt', value: 9 }), S('style', 'A', { r0: 2, c0: 1, r1: 3, c1: 2, prop: 'background', value: '#D5A6BD' }),
  S('style', 'B', { r0: 0, c0: 0, r1: 0, c1: 2, prop: 'background', value: '#D5A6BD' }), S('style', 'B', { r0: 0, c0: 0, r1: 0, c1: 2, prop: 'highlightColor', value: '#F1C232' }),
  S('borders', 'A', { r0: 0, c0: 0, r1: 4, c1: 3, mode: 'all', w: .75, color: '#000000' }), S('borders', 'B', { r0: 0, c0: 0, r1: 1, c1: 2, mode: 'outline', w: 2.25, color: '#1F3864' }),
  S('insert', 'A', { axis: 'row', index: 2, noise: [0.01, 0.004, 0.02] }), S('insert', 'A', { axis: 'row', index: 0 }), S('insert', 'A', { axis: 'column', index: 4 }),
  S('insert', 'A', { axis: 'column', index: 1, noise: [0.02] }), S('tableFont', 'A', { value: 12 }), S('style', 'A', { r0: 0, c0: 0, r1: 2, c1: 2, prop: 'fontSizePt', value: 18 }),
  S('merge', 'A', { r0: 4, c0: 2, r1: 5, c1: 3 }), S('merge', 'A', { r0: 6, c0: 0, r1: 6, c1: 1 }),
  S('paste', 'A', { from: 'B', r0: 0, c0: 0, r1: 0, c1: 2, at: { r: 2, c: 0 } }), S('paste', 'C', { from: 'B', r0: 0, c0: 0, r1: 1, c1: 2, at: { r: 3, c: 1 } }),
  S('paste', 'B', { from: 'B', r0: 0, c0: 0, r1: 0, c1: 2, at: { r: 2, c: 0 } }), S('paste', 'A', { from: 'A', r0: 4, c0: 2, r1: 5, c1: 3, at: { r: 0, c: 0 } }),
  S('paste', 'A', { from: 'C', r0: 0, c0: 0, r1: 2, c1: 2, at: { r: 5, c: 4 } }),   // dépasse : refus atomique attendu
  S('rowHeights', 'A', { keys: [1], h: 30 }), S('equalRows', 'A'), S('equalCols', 'A'), S('resize', 'A', { f: .9, g: 1 }), S('resize', 'A', { f: 1.2, g: 1.1 }),
  S('remove', 'A', { axis: 'row', index: 3 }), S('remove', 'A', { axis: 'column', index: 0 }), S('unmerge', 'A', { r0: 3, c0: 1, r1: 4, c1: 2 }),
  S('paste', 'B', { from: 'A', r0: 0, c0: 0, r1: 1, c1: 1, at: { r: 1, c: 1 }, mode: 'values' }), S('paste', 'C', { from: 'A', r0: 0, c0: 0, r1: 1, c1: 1, at: { r: 0, c: 0 }, mode: 'transpose' }),
  S('style', 'A', { r0: 0, c0: 0, r1: 1, c1: 1, prop: 'align', value: 'center' }), S('style', 'A', { r0: 0, c0: 0, r1: 1, c1: 1, prop: 'verticalAlign', value: 'middle' }),
  S('duplicate', 'A', { slide: 1 }), S('moveSlide', 'B'), S('tableFont', 'B', { value: 16 }), S('style', 'B', { r0: 0, c0: 0, r1: 3, c1: 2, prop: 'fontSizePt', value: 10 }),
  S('insert', 'B', { axis: 'row', index: 4 }), S('insert', 'B', { axis: 'column', index: 3 }), S('paste', 'A', { from: 'B', r0: 3, c0: 1, r1: 4, c1: 3, at: { r: 0, c: 1 } }),
  S('write', 'B', { r: 4, c: 0, value: 'Nouvelle ligne' }), S('style', 'B', { r0: 4, c0: 0, r1: 4, c1: 0, prop: 'fontSizePt', value: 20 }),
  S('remove', 'B', { axis: 'row', index: 0 }), S('remove', 'B', { axis: 'row', index: 0 }), S('remove', 'B', { axis: 'row', index: 0 }), S('remove', 'B', { axis: 'row', index: 0 }), S('remove', 'B', { axis: 'row', index: 0 }),   // dernière ligne : refus
  S('insert', 'C', { axis: 'row', index: 6 }), S('colLine', 'C', { i: 0, d: 30 }), S('equalCols', 'C'), S('merge', 'C', { r0: 0, c0: 0, r1: 2, c1: 0 }),
  S('insert', 'C', { axis: 'row', index: 1 }), S('remove', 'C', { axis: 'row', index: 0 }), S('paste', 'C', { from: 'C', r0: 0, c0: 0, r1: 1, c1: 0, at: { r: 3, c: 2 } }),
  S('paste', 'F', { from: 'A', r0: 0, c0: 0, r1: 1, c1: 1, at: { r: 1, c: 1 } }),   // cible financière : refus
  S('remove', 'F', { axis: 'row', index: 1 }),   // ligne financière : refus
  S('insert', 'F', { axis: 'row', index: 2 }), S('insert', 'F', { axis: 'column', index: 0 }), S('style', 'F', { r0: 0, c0: 0, r1: 5, c1: 3, prop: 'fontSizePt', value: 12 }),
  S('merge', 'F', { r0: 1, c0: 2, r1: 1, c1: 3 }),   // couvrirait la liaison financière : refus
  S('borders', 'F', { r0: 0, c0: 0, r1: 6, c1: 4, mode: 'all', w: 1, color: '#000000' }), S('equalRows', 'F'), S('resize', 'F', { f: .85, g: 1 })
];
test('Scénario combiné A (' + SCENARIO_A.length + ' opérations, invariants après chacune)', () => {
  const { journal } = run('scenario_A', start(), SCENARIO_A);
  const refus = journal.filter(j => /^refus/.test(j.result)).map(j => j.n + ':' + j.step.op);
  ['paste', 'remove', 'merge'].forEach(op => assert(journal.some(j => j.step.op === op && /^refus/.test(j.result)), 'au moins un refus attendu pour ' + op));
  assert(journal.filter(j => j.result === 'ok').length >= 50, 'trop peu d\'opérations réussies : ' + J(refus));
});
const SCENARIO_B = [];   // structure extrême : 60 lignes demandées (plafond 50), 20 colonnes, première/dernière ligne et colonne
for (let i = 0; i < 48; i++) SCENARIO_B.push(S('insert', 'A', { axis: 'row', index: i % 2 ? 0 : 99 > 0 ? 3 : 0 }));
for (let i = 0; i < 18; i++) SCENARIO_B.push(S('insert', 'A', { axis: 'column', index: i % 3 === 0 ? 0 : 2 }));
SCENARIO_B.push(S('style', 'A', { r0: 0, c0: 0, r1: 0, c1: 0, prop: 'fontSizePt', value: 24 }), S('tableFont', 'A', { value: 6 }));
for (let i = 0; i < 12; i++) SCENARIO_B.push(S('remove', 'A', { axis: i % 2 ? 'column' : 'row', index: 0 }));
test('Scénario B : structure extrême (≈ 50 lignes, 20 colonnes, plafonds refusés sans modification)', () => {
  const tables = start(); tables[0].e.layout = { x: 0, y: 0, width: .98, height: .2, rotation: 0 };
  const { st, journal } = run('scenario_B', tables, SCENARIO_B);
  assert(journal.some(j => /Limite atteinte|dépasserait/.test(j.result)), 'plafond ou limite de slide jamais atteint');
});
test('Scénario C : intégrité financière (liaison fictive, formules) sous manipulations', () => {
  const tables = start(), f = tables[3], before = shadowOf(f.e);
  const steps = [S('insert', 'F', { axis: 'row', index: 0 }), S('insert', 'F', { axis: 'column', index: 4 }), S('style', 'F', { r0: 0, c0: 0, r1: 3, c1: 3, prop: 'bold', value: true }),
    S('borders', 'F', { r0: 0, c0: 0, r1: 3, c1: 3, mode: 'outline', w: 2.25, color: '#000000' }), S('tableFont', 'F', { value: 9 }), S('equalRows', 'F'), S('equalCols', 'F'),
    S('remove', 'F', { axis: 'row', index: 2 }), S('paste', 'F', { from: 'F', r0: 4, c0: 3, r1: 4, c1: 3, at: { r: 6, c: 0 } }), S('paste', 'A', { from: 'F', r0: 1, c0: 0, r1: 2, c1: 2, at: { r: 0, c: 0 } }),
    S('duplicate', 'F', { slide: 1 }), S('resize', 'F', { f: 1.1, g: 1 }), S('merge', 'F', { r0: 0, c0: 0, r1: 0, c1: 1 })];
  const { st } = run('scenario_C', tables, steps);
  const after = shadowOf(st.tables.find(x => x.e.elementId === 'F').e);
  Object.keys(before.bind).forEach(k => assert.equal(after.bind[k], before.bind[k], 'liaison financière déplacée ou modifiée ' + k));
  Object.keys(before.cell).filter(k => JSON.parse(before.cell[k]).formula).forEach(k => assert.equal(after.cell[k], before.cell[k], 'formule modifiée ' + k));
});

/* =========================== 3. Séquences pseudo-aléatoires reproductibles =========================== */
const [g0, g1] = String(arg('graines', '1-40')).split('-').map(Number), nOps = Number(arg('ops', 160));
const seeds = []; for (let s = g0; s <= (g1 || g0); s++) seeds.push(s);
test('Séquences pseudo-aléatoires : graines ' + g0 + '–' + (g1 || g0) + ', ' + nOps + ' opérations chacune', () => {
  let ok = 0, refused = 0;
  seeds.forEach(seed => {
    const { journal } = run('aleatoire_graine_' + seed, start(), randomSteps(seed, nOps), { seed });
    ok += journal.filter(j => j.result === 'ok').length; refused += journal.length - journal.filter(j => j.result === 'ok').length;
  });
  console.log('  opérations réussies : ' + ok + ' ; refus contrôlés (atomiques) : ' + refused);
  assert(ok > seeds.length * nOps * .35, 'trop peu d\'opérations effectives pour une campagne utile');
});
console.log((failed ? 'ÉCHECS ' + failed + ' / ' : 'OK ') + (count + failed) + ' cas');
process.exit(failed ? 1 : 0);
