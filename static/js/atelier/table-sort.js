/* ==========================================================================
   Trame — P10-18 : TRI DES LIGNES D'UN TABLEAU (10 - PHASE 10.md, BUG FEATURES N°10 et N°12)
   Moteur UNIQUE (tri croissant / décroissant, « Annuler le tri », tri automatique) : fonctions pures, sans DOM.
   - Les lignes COMPLÈTES changent de place (rowKey stable : valeurs, formules, liaisons, styles par rowKey suivent).
   - En-tête exclu par construction (columns[].header, jamais dans content.rows).
   - Valeurs réelles : nombres (percent / bps ramenés en points selon percentBasis, devises comparées sur le montant,
     sans conversion), dates ISO ou JJ/MM/AAAA, textes (ordre fr, casse et accents ignorés). Tri stable dans les deux
     sens ; vides puis erreurs de formule toujours en fin. Types mélangés : refus explicite.
   - Formules (D8) : les références suivent les données. Chaque formule est analysée par le parseur du moteur
     (DM.formulaPreview, AST) et réécrite ICI vers les cellules logiques (rowKey) ; calculationModel.normalize reçoit
     une correspondance identité (aucune double réécriture) puis recalcule. Plage dont l'ordre interne change : seulement
     argument DIRECT d'une fonction au résultat exact indépendant de l'ordre (ORDER_FREE) ou d'une fonction appariée dont
     toutes les plages couvrent les mêmes lignes (PAIRWISE). Plage devenue discontinue : seulement argument direct de
     SOMME / MOYENNE / MIN / MAX / NB, réécrite en plages d'une ligne (B1:B1;B4:B4 : mêmes cellules, même filtrage des
     vides et textes qu'une plage) ; jamais élargie. Tout autre cas : refus, rien modifié.
   - Fusions : horizontales suivent leur ligne ; verticales refusées si une de leurs lignes bouge.
   - content.sort (facultatif) : { originalOrder: [rowKey], last: {columnKey, direction}|null, auto: {...}|null,
     headerRows: [rowKey] (D1 : lignes d'en-tête déclarées, jamais déplacées) }.
   ========================================================================== */
(function (DM) {
  'use strict';
  DM.workspace = DM.workspace || {};
  var U = DM.utils;
  var DIRECTIONS = ['asc', 'desc'];
  // D8 : résultat EXACT indépendant de l'ordre des cellules d'une plage passée directement (somme dyadique exacte, tri,
  // comptage). ECARTYPE.STANDARD (somme compensée, non exacte), CORRELATION, COVARIANCE : exclues (équivalence non démontrée).
  var ORDER_FREE = ['SOMME', 'MOYENNE', 'MIN', 'MAX', 'NB', 'MEDIANE', 'NB.SI'];
  // D8 : plage devenue discontinue → plusieurs plages (chemin générique d'arguments multiples, 128 au plus).
  var SPLITTABLE = ['SOMME', 'MOYENNE', 'MIN', 'MAX', 'NB'];
  // Appariement élément par élément, somme exacte : sûr si toutes les plages de l'appel couvrent les mêmes lignes.
  var PAIRWISE = ['SOMMEPROD', 'SOMME.SI'];
  var MAX_ARGS = 128;
  var TOKEN = /"(?:[^"]|"")*"|\$?[A-Za-z]{1,4}\$?[1-9]\d{0,6}(?:\s*:\s*\$?[A-Za-z]{1,4}\$?[1-9]\d{0,6})?/g;   // = calculationModel.rewrite

  function fail(message, code) { return { ok: false, message: message, code: code || 'refused' }; }
  function obj(x) { return !!x && typeof x === 'object' && !Array.isArray(x); }
  function fmtOf(el, rk, ck) { return DM.workspace.ops07 && DM.workspace.ops07.cellFormat ? DM.workspace.ops07.cellFormat(el, rk, ck) : { kind: 'text' }; }

  /* --- valeurs de comparaison ------------------------------------------------------------------------------ */
  function dateKey(v) {
    if (typeof v !== 'string') return null;
    var fr = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(v.trim());
    var s = fr ? fr[3] + '-' + fr[2].padStart(2, '0') + '-' + fr[1].padStart(2, '0') : v.trim();
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
    if (!m) return null;
    var d = Date.UTC(+m[1], +m[2] - 1, +m[3]), t = new Date(d);
    return t.getUTCFullYear() === +m[1] && t.getUTCMonth() === +m[2] - 1 && t.getUTCDate() === +m[3] ? d : null;
  }
  /** { cls: 'missing'|'error'|'num'|'date'|'text'|'invalid', v, scale } d'une cellule (jamais l'affichage). */
  function keyOf(el, row, ck) {
    var cell = row.cells[ck], f = fmtOf(el, row.rowKey, ck) || { kind: 'text' };
    if (!cell) return { cls: 'missing' };
    if (cell.formula && cell.formula.state === 'error') return { cls: 'error' };
    var v = cell.value;
    if (v === null || v === undefined || v === '') return { cls: 'missing' };   // jamais converti en zéro
    if (f.kind === 'date') { var d = dateKey(v); return d === null ? { cls: 'invalid', v: v } : { cls: 'date', v: d }; }
    if (typeof v === 'number') {
      if (!isFinite(v)) return { cls: 'invalid', v: v };
      // Pourcentages : points de % par défaut, fraction si percentBasis = 'fraction' ; bps = centièmes de point.
      if (f.kind === 'percent') return { cls: 'num', v: f.percentBasis === 'fraction' ? v * 100 : v, scale: 'pct' };
      if (f.kind === 'bps') return { cls: 'num', v: v / 100, scale: 'pct' };
      return { cls: 'num', v: v, scale: 'plain' };   // number, currency (montant, sans conversion), text numérique
    }
    if (typeof v === 'boolean') return { cls: 'invalid', v: v };
    return { cls: 'text', v: String(v) };
  }
  var collator = null;
  function compareText(a, b) {
    collator = collator || new Intl.Collator('fr', { sensitivity: 'base', numeric: true });
    return collator.compare(a, b);
  }

  /* --- fusions -------------------------------------------------------------------------------------------- */
  function mergeInfo(el) {
    var rows = el.content.rows.map(function (r) { return r.rowKey; }), cols = el.content.columns.map(function (c) { return c.columnKey; });
    var vertical = [], coveredKey = Object.create(null);
    (el.content.merges || []).forEach(function (m) {
      var r0 = rows.indexOf(m.rowKey), c0 = cols.indexOf(m.columnKey);
      if (r0 < 0 || c0 < 0) return;
      if (m.rowSpan > 1) vertical.push(rows.slice(r0, r0 + m.rowSpan));
      for (var dr = 0; dr < m.rowSpan; dr++) for (var dc = 0; dc < m.colSpan; dc++) if (dr || dc) coveredKey[rows[r0 + dr] + '|' + cols[c0 + dc]] = true;
    });
    return { vertical: vertical, covered: coveredKey };
  }

  /* --- ordre ---------------------------------------------------------------------------------------------- */
  /** Nouvel ordre (rowKeys) trié sur columnKey ; { ok, order, changed } ou refus explicite. */
  function sortedOrder(el, columnKey, direction) {
    if (!el || el.kind !== 'table') return fail('Sélectionnez un tableau.');
    if (DIRECTIONS.indexOf(direction) === -1) return fail('Sens de tri inconnu.');
    if (!el.content.columns.some(function (c) { return c.columnKey === columnKey; })) return fail('Colonne de tri inconnue : sélectionnez à nouveau une cellule.');
    var all = el.content.rows, fixed = fixedRows(el), rows = all.filter(function (r) { return fixed.indexOf(r.rowKey) === -1; });
    if (rows.length < 2) return fail('Rien à trier : le tableau n’a qu’une ligne de données.');
    var mi = mergeInfo(el);
    if (rows.some(function (r) { return mi.covered[r.rowKey + '|' + columnKey]; })) {
      return fail('Tri refusé : la colonne de tri traverse une cellule fusionnée (clé ambiguë). Aucune donnée modifiée.', 'merge');
    }
    var keys = rows.map(function (r, i) { var k = keyOf(el, r, columnKey); k.i = i; k.rowKey = r.rowKey; return k; });
    var present = keys.filter(function (k) { return k.cls !== 'missing' && k.cls !== 'error'; });
    var bad = present.filter(function (k) { return k.cls === 'invalid'; });
    if (bad.length) return fail('Tri refusé : valeur non comparable dans la colonne (ligne ' + (bad[0].i + 1) + ' : « ' + String(bad[0].v) + ' »). Aucune donnée modifiée.', 'type');
    var classes = present.map(function (k) { return k.cls; }).filter(function (c, i, a) { return a.indexOf(c) === i; });
    if (classes.length > 1) {
      // D1 : jamais de déduction ; simple indication si la 1re ligne triée est un texte suivi d'autres types
      var hint = keys[0].cls === 'text' && present.slice(1).every(function (k) { return k.cls !== 'text'; })
        ? ' Si la 1re ligne est un en-tête, cochez « Trier › 1re ligne = en-tête (fixe) ».' : '';
      return fail('Tri refusé : la colonne mélange ' + classes.map(function (c) { return { num: 'nombres', date: 'dates', text: 'textes' }[c]; }).join(' et ') + '. Aucune donnée modifiée.' + hint, 'type');
    }
    var scales = present.filter(function (k) { return k.cls === 'num'; }).map(function (k) { return k.scale; }).filter(function (c, i, a) { return a.indexOf(c) === i; });
    if (scales.length > 1) return fail('Tri refusé : la colonne mélange pourcentages et nombres (échelles différentes). Aucune donnée modifiée.', 'type');
    var sign = direction === 'desc' ? -1 : 1, rank = { missing: 1, error: 2 };
    var sorted = keys.slice().sort(function (a, b) {
      var ra = rank[a.cls] || 0, rb = rank[b.cls] || 0;
      if (ra || rb) return ra !== rb ? ra - rb : a.i - b.i;   // vides puis erreurs en fin, dans les deux sens
      var c = a.cls === 'text' ? compareText(a.v, b.v) : (a.v < b.v ? -1 : a.v > b.v ? 1 : 0);
      return c ? sign * c : a.i - b.i;                        // égalités : ordre relatif conservé (stable)
    });
    var queue = sorted.map(function (k) { return k.rowKey; });   // lignes fixes (en-tête Excel) : à leur place
    var order = all.map(function (r) { return fixed.indexOf(r.rowKey) !== -1 ? r.rowKey : queue.shift(); });
    return { ok: true, order: order, changed: order.join('\u0000') !== all.map(function (r) { return r.rowKey; }).join('\u0000') };
  }
  /** Lignes jamais déplacées : ligne d'en-tête d'un tableau relié à Excel (excelLink.keys.headerRow, modèle P9-12) et
      lignes d'en-tête déclarées (D1 : content.sort.headerRows), si elles existent encore. */
  function fixedRows(el) {
    var k = el.excelLink && el.excelLink.keys && el.excelLink.keys.headerRow, s = el.content.sort;
    var wanted = (typeof k === 'string' ? [k] : []).concat(obj(s) && Array.isArray(s.headerRows) ? s.headerRows : []);
    return el.content.rows.map(function (r) { return r.rowKey; }).filter(function (rk) { return wanted.indexOf(rk) !== -1; });
  }
  function headerRows(el) { var s = el && el.content && el.content.sort; return obj(s) && Array.isArray(s.headerRows) ? s.headerRows.slice() : []; }
  /** D1 : déclare (ou retire) une ligne d'en-tête fixe ; aucune ligne déplacée ici. */
  function setHeaderRow(el, rowKey, on) {
    if (!el || el.kind !== 'table' || !el.content.rows.some(function (r) { return r.rowKey === rowKey; })) return fail('Ligne inconnue.');
    var next = U.clone(el), s = obj(next.content.sort) ? next.content.sort : {};
    var keys = (Array.isArray(s.headerRows) ? s.headerRows : []).filter(function (k) { return k !== rowKey && next.content.rows.some(function (r) { return r.rowKey === k; }); });
    if (on) keys.push(rowKey);
    if (keys.length) s.headerRows = keys; else delete s.headerRows;
    cleanSort(next, s);
    return { ok: true, element: next };
  }
  /** Ordre initial mémorisé, adapté aux lignes actuelles : les lignes connues reprennent leur rang d'origine ; une ligne
      ajoutée depuis (insertion, duplication) suit la ligne qui la précède actuellement ; les lignes supprimées sont ignorées. */
  function restoredOrder(el) {
    var s = obj(el.content.sort) ? el.content.sort : null, orig = s && Array.isArray(s.originalOrder) ? s.originalOrder : null;
    if (!orig) return fail('Aucun tri à annuler : l’ordre de ce tableau n’a pas été modifié par un tri.', 'none');
    var current = el.content.rows.map(function (r) { return r.rowKey; }), rankOf = Object.create(null);
    orig.forEach(function (k, i) { if (!(k in rankOf)) rankOf[k] = i; });
    var known = current.filter(function (k) { return k in rankOf; }).sort(function (a, b) { return rankOf[a] - rankOf[b]; });
    var after = Object.create(null), lead = [];   // lignes nouvelles rattachées à leur précédente connue
    var prevKnown = null;
    current.forEach(function (k) {
      if (k in rankOf) { prevKnown = k; return; }
      if (prevKnown === null) lead.push(k); else (after[prevKnown] = after[prevKnown] || []).push(k);
    });
    var order = lead.slice();
    known.forEach(function (k) { order.push(k); (after[k] || []).forEach(function (n) { order.push(n); }); });
    // D11 (arbitrage du 17/11) : une ligne d'en-tête déclarée (ou l'en-tête Excel) reste à sa place, même déclarée APRÈS
    // le tri ; seules les autres lignes reprennent leur ordre initial (A, B, C trié B, C, A, B en-tête → B, A, C).
    var fixed = fixedRows(el), rest = order.filter(function (k) { return fixed.indexOf(k) === -1; });
    if (fixed.length) order = current.map(function (k) { return fixed.indexOf(k) !== -1 ? k : rest.shift(); });
    return { ok: true, order: order, changed: order.join('\u0000') !== current.join('\u0000') };
  }

  /* --- formules (D8) --------------------------------------------------------------------------------------- */
  function calcRows(el) { return (el.style.showHeader !== false ? ['@header'] : []).concat(el.content.rows.map(function (r) { return r.rowKey; })); }
  /** Position (indice du moteur de calcul) ancienne → nouvelle ; en-tête historique et lignes hors tableau : inchangées. */
  function positions(el, order) {
    var oldRows = calcRows(el), offset = el.style.showHeader !== false ? 1 : 0, newRows = oldRows.slice(0, offset).concat(order);
    return function (row) { return row < offset || row >= oldRows.length ? row : newRows.indexOf(oldRows[row]); };
  }
  /** Correspondance identité pour calculationModel.normalize : les expressions sont déjà réécrites par plan(). */
  function identityMap() {
    var m = function (ref) { return { row: ref.row, col: ref.col }; };
    m.range = function (a, b) { return { first: { row: a.row, col: a.col }, last: { row: b.row, col: b.col } }; };
    return m;
  }
  function addr(ref, row) {
    var m = /^([A-Z]+)(\d+)$/.exec(DM.formulaPreview.address(row, ref.col));
    return (ref.absoluteColumn ? '$' : '') + m[1] + (ref.absoluteRow ? '$' : '') + m[2];
  }
  /** Références et plages dans l'ordre du texte (parcours préfixe de l'AST), avec la fonction qui les reçoit DIRECTEMENT. */
  function leaves(node, ctx, out) {
    if (!node || typeof node !== 'object') return;
    if (node.kind === 'ref' || node.kind === 'range') { out.push({ node: node, call: ctx.direct ? ctx.call : null }); return; }
    if (node.kind === 'call') { node.args.forEach(function (a) { leaves(a, { call: node, direct: true }, out); }); return; }
    var inner = { call: null, direct: false };   // opérateur, groupe : la plage n'est plus un argument direct
    if (node.kind === 'binary') { leaves(node.left, inner, out); leaves(node.right, inner, out); }
    else if (node.kind === 'unary' || node.kind === 'group') leaves(node.value, inner, out);
  }
  function span(n) { return [Math.min(n.first.row, n.last.row), Math.max(n.first.row, n.last.row)]; }
  /** Nouvelle expression (mêmes cellules logiques) ou { error }. Jamais de réécriture des textes entre guillemets. */
  function rewriteFormula(expr, pos) {
    var parsed = DM.formulaPreview.parse(expr, { functions: true });
    if (!parsed.ok) return rewriteUnparsed(expr, pos);
    var list = [], texts = [], added = [];
    leaves(parsed.value, { call: null, direct: false }, list);
    for (var i = 0; i < list.length; i++) {
      var n = list[i].node, call = list[i].call, name = call ? call.name : null;
      if (n.kind === 'ref') { var r = pos(n.row); if (r < 0) return { error: 'référence perdue' }; texts.push(addr(n, r)); continue; }
      var sp = span(n), ps = [];
      for (var k = sp[0]; k <= sp[1]; k++) ps.push(pos(k));
      if (ps.some(function (p) { return p < 0; })) return { error: 'référence perdue' };
      var lo = Math.min.apply(null, ps), hi = Math.max.apply(null, ps), asc = n.first.row <= n.last.row;
      var rangeText = function (a, b, up) { return addr(n.first, up ? a : b) + ':' + addr(n.last, up ? b : a); };
      if (hi - lo + 1 === ps.length) {
        var inOrder = ps.every(function (p, j) { return p === lo + j; });
        if (!inOrder && ORDER_FREE.indexOf(name) === -1 && !(PAIRWISE.indexOf(name) !== -1 && paired(call, sp))) {
          return { error: 'ordre', range: rangeText(sp[0], sp[1], asc), fn: name };
        }
        texts.push(rangeText(lo, hi, asc));
        continue;
      }
      if (SPLITTABLE.indexOf(name) === -1) return { error: 'discontinue', range: rangeText(sp[0], sp[1], asc), fn: name };
      var sorted = ps.slice().sort(function (a, b) { return a - b; }), runs = [[sorted[0], sorted[0]]];
      sorted.slice(1).forEach(function (p) { var last = runs[runs.length - 1]; if (p === last[1] + 1) last[1] = p; else runs.push([p, p]); });
      added.push({ call: call, n: runs.length - 1 });
      texts.push(runs.map(function (x) { return rangeText(x[0], x[1], true); }).join(';'));
    }
    var calls = [];
    added.forEach(function (a) { var c = calls.filter(function (x) { return x.call === a.call; })[0]; if (c) c.n += a.n; else calls.push({ call: a.call, n: a.n }); });
    if (calls.some(function (c) { return c.call.args.length + c.n > MAX_ARGS; })) return { error: 'arguments' };
    var at = 0, out = expr.replace(TOKEN, function (t) { if (t[0] === '"') return t; return at < texts.length ? texts[at++] : (at++, t); });
    if (at !== texts.length || !DM.formulaPreview.parse(out, { functions: true }).ok) return { error: 'analyse' };
    return { expr: out };
  }
  /** Formule non analysable (erreur de saisie préexistante) : références suivies une à une ; toute plage qui bouge
      autrement qu'en bloc ordonné est refusée (aucune preuve possible sans arbre). */
  function rewriteUnparsed(expr, pos) {
    var bad = null;
    var t = function (ref) { return { row: pos(ref.row), col: ref.col }; };
    t.range = function (first, last) {
      var a = Math.min(first.row, last.row), b = Math.max(first.row, last.row), ps = [];
      for (var r = a; r <= b; r++) ps.push(pos(r));
      var lo = Math.min.apply(null, ps), up = first.row <= last.row;
      if (ps.some(function (p, j) { return p !== lo + j; })) { bad = bad || 'ordre'; return null; }
      return { first: { row: up ? lo : lo + ps.length - 1, col: first.col }, last: { row: up ? lo + ps.length - 1 : lo, col: last.col } };
    };
    var out = DM.calculationModel.rewrite(expr, t);
    return bad ? { error: bad } : /#REF!/.test(out) && !/#REF!/.test(expr) ? { error: 'référence perdue' } : { expr: out };
  }
  /** Fonction appariée : toutes ses plages (arguments directs) couvrent exactement les mêmes lignes. */
  function paired(call, sp) {
    return call.args.every(function (a) {
      if (a.kind === 'range') { var s = span(a); return s[0] === sp[0] && s[1] === sp[1]; }
      var inner = [];
      leaves(a, { call: null, direct: false }, inner);
      return inner.every(function (x) { return x.node.kind === 'ref'; });   // critère : une cellule au plus, jamais une plage
    });
  }
  /** Prépare la réécriture de TOUTES les formules du tableau : { ok, exprs: {rowKey: {colKey: expr}}, map, rewritten }
      ou refus explicite (rien modifié). */
  function checkFormulas(el, order) {
    var CM = DM.calculationModel, has = false;
    el.content.rows.forEach(function (r) { Object.keys(r.cells).forEach(function (k) { if (r.cells[k] && r.cells[k].formula) has = true; }); });
    if (!has) return { ok: true, exprs: {}, map: identityMap(), rewritten: 0 };
    if (!CM || !CM.enabled() || !DM.formulaPreview) return fail('Tri refusé : le moteur de formules est indisponible, les références ne peuvent pas suivre les données.', 'formula');
    var pos = positions(el, order), exprs = {}, count = 0;
    for (var i = 0; i < el.content.rows.length; i++) {
      var row = el.content.rows[i], ks = Object.keys(row.cells);
      for (var j = 0; j < ks.length; j++) {
        var f = row.cells[ks[j]] && row.cells[ks[j]].formula;
        if (!f) continue;
        var res = rewriteFormula(f.expr, pos), where = ' (formule ' + f.expr + ')';
        if (res.error === 'ordre') return fail('Tri refusé : l’ordre des cellules de la plage ' + (res.range || '') + ' changerait' + (res.fn ? ' le résultat de ' + res.fn : ' le résultat') + where + ' (fonction sensible à l’ordre ou aux associations entre lignes). Aucune donnée modifiée.', 'formula');
        if (res.error === 'discontinue') return fail('Tri refusé : la plage ' + (res.range || '') + ' deviendrait discontinue' + where + ' ; seules SOMME, MOYENNE, MIN, MAX et NB acceptent une réécriture équivalente en plusieurs plages. Aucune donnée modifiée.', 'formula');
        if (res.error === 'arguments') return fail('Tri refusé : la réécriture dépasserait ' + MAX_ARGS + ' arguments' + where + '. Aucune donnée modifiée.', 'formula');
        if (res.error) return fail('Tri refusé : formule non réécrivable de façon sûre' + where + '. Aucune donnée modifiée.', 'formula');
        if (res.expr !== f.expr) { (exprs[row.rowKey] = exprs[row.rowKey] || {})[ks[j]] = res.expr; count++; }
      }
    }
    return { ok: true, exprs: exprs, map: identityMap(), rewritten: count };
  }

  /* --- opération complète --------------------------------------------------------------------------------- */
  /** Élément trié (copie) + correspondance des formules ; refus sans rien modifier. mode : 'asc' | 'desc' | 'restore'. */
  function plan(el, mode, columnKey) {
    var res = mode === 'restore' ? restoredOrder(el) : sortedOrder(el, columnKey, mode);
    if (!res.ok) return res;
    var current = el.content.rows.map(function (r) { return r.rowKey; }), moved = Object.create(null);
    res.order.forEach(function (k, i) { if (current[i] !== k) moved[k] = true; });
    var bad = mergeInfo(el).vertical.find(function (keys) { return keys.some(function (k) { return moved[k]; }); });
    if (bad) return fail('Tri refusé : une fusion verticale couvre des lignes qui changeraient de place. Aucune donnée modifiée.', 'merge');
    var fm = checkFormulas(el, res.order);
    if (!fm.ok) return fm;
    var next = U.clone(el), byKey = Object.create(null);
    next.content.rows.forEach(function (r) {
      byKey[r.rowKey] = r;
      Object.keys((fm.exprs || {})[r.rowKey] || {}).forEach(function (ck) { r.cells[ck].formula.expr = fm.exprs[r.rowKey][ck]; });
    });
    next.content.rows = res.order.map(function (k) { return byKey[k]; });
    var s = obj(next.content.sort) ? next.content.sort : {};
    // D2 : « Annuler le tri » désactive aussi le tri automatique (sinon la prochaine actualisation retrierait le tableau)
    if (mode === 'restore') { delete s.originalOrder; s.last = null; s.auto = null; }
    else {
      if (!Array.isArray(s.originalOrder)) s.originalOrder = current.slice();   // premier tri : ordre de départ mémorisé
      else s.originalOrder = s.originalOrder.filter(function (k) { return k in byKey; });   // lignes supprimées oubliées ; lignes nouvelles : restoredOrder
      s.last = { columnKey: columnKey, direction: mode };
    }
    cleanSort(next, s);
    return { ok: true, element: next, changed: res.changed, map: fm.map, rewritten: fm.rewritten };
  }
  function cleanSort(el, s) {
    if (!s.last) delete s.last;
    if (!s.auto) delete s.auto;
    if (Object.keys(s).length) el.content.sort = s; else delete el.content.sort;
  }
  /** Réglage du tri automatique (null = aucun) ; aucune ligne déplacée ici. */
  function setAuto(el, auto) {
    if (auto !== null && (!obj(auto) || DIRECTIONS.indexOf(auto.direction) === -1 || !el.content.columns.some(function (c) { return c.columnKey === auto.columnKey; }))) return fail('Tri automatique : colonne ou sens inconnu.');
    var next = U.clone(el), s = obj(next.content.sort) ? next.content.sort : {};
    s.auto = auto ? { columnKey: auto.columnKey, direction: auto.direction } : null;
    cleanSort(next, s);
    return { ok: true, element: next };
  }
  function autoRule(el) { var s = el && el.content && el.content.sort; return obj(s) && obj(s.auto) ? s.auto : null; }
  /** D2 : activation (tri immédiat, faisabilité vérifiée, règle enregistrée) ou désactivation (auto = null : aucune ligne
      déplacée). Échec : refus explicite, tableau et règle précédente inchangés (rien n'est renvoyé à écrire). */
  function planAuto(el, auto) {
    if (auto === null) { var off = setAuto(el, null); off.changed = false; off.map = identityMap(); off.rewritten = 0; return off; }
    if (!obj(auto) || DIRECTIONS.indexOf(auto.direction) === -1) return fail('Tri automatique : colonne ou sens inconnu.');
    var p = plan(el, auto.direction, auto.columnKey);
    if (!p.ok) return p;
    p.element.content.sort.auto = { columnKey: auto.columnKey, direction: auto.direction };
    return p;
  }

  DM.workspace.tableSort = Object.freeze({ plan: plan, planAuto: planAuto, sortedOrder: sortedOrder, restoredOrder: restoredOrder,
    checkFormulas: checkFormulas, rewriteFormula: rewriteFormula, positions: positions, identityMap: identityMap, setAuto: setAuto,
    autoRule: autoRule, headerRows: headerRows, setHeaderRow: setHeaderRow, fixedRows: fixedRows, keyOf: keyOf,
    ORDER_FREE: ORDER_FREE, SPLITTABLE: SPLITTABLE, PAIRWISE: PAIRWISE });
})(window.DeckMaker = window.DeckMaker || {});
