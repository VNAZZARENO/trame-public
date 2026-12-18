/* ==========================================================================
   DECK MAKER — Structure des tableaux (T05.11, T05.13)
   Lot Agent 2 « tableaux et sélection », branche agent2/tableaux-selection.
   Rôle prévu : Taille d'un nouveau tableau (lignes × colonnes) ; insérer / supprimer une ligne ou une colonne
   (fusions, styles indexés par clé, largeurs, liaisons protégées). Opérations pures.
   Opérations sans mutation de l'entrée ; suppression liée refusée, contenu non vide à confirmer.
   Commandes du ruban : DM.workspace.ribbonCommandMap (protocole de l'Agent 1, voir la passation).
   ========================================================================== */
(function (DM) {
  'use strict';
  DM.workspace = DM.workspace || {};
  var U = DM.utils, MAX_ROWS = 50, MAX_COLS = 20;
  function fail(message) { return { ok: false, message: message }; }
  function dimensions(rows, cols) {
    return Number.isInteger(rows) && rows >= 1 && rows <= MAX_ROWS && Number.isInteger(cols) && cols >= 1 && cols <= MAX_COLS;
  }
  function fresh(list, field, prefix) {
    var n = 1;
    while (list.some(function (x) { return x[field] === prefix + n; })) n++;
    return prefix + n;
  }
  function create(rows, cols) {
    if (!dimensions(rows, cols)) return fail('Choisissez 1 à ' + MAX_ROWS + ' lignes et 1 à ' + MAX_COLS + ' colonnes (entiers).');
    var e = U.createElement('table'), proto = U.clone(e.style.columnStyles.c1);
    e.content.columns = []; e.content.rows = []; e.style.columnStyles = {}; e.bindings = [];
    for (var c = 0; c < cols; c++) {
      var ck = 'c' + (c + 1);
      e.content.columns.push({ columnKey: ck, header: 'Colonne ' + (c + 1) });
      e.style.columnStyles[ck] = U.clone(proto);
    }
    for (var r = 0; r < rows; r++) {
      var row = { rowKey: 'r' + (r + 1), cells: {} };
      e.content.columns.forEach(function (col) {
        var b = { bindingId: U.createId('binding'), role: 'cell', label: 'Ligne ' + (r + 1) + ' — ' + col.header, seriesId: null, universeId: null };
        row.cells[col.columnKey] = { value: '', bindingId: b.bindingId }; e.bindings.push(b);
      });
      e.content.rows.push(row);
    }
    return { ok: true, element: e };
  }
  function edit(element, axis, index, remove, confirmed) {
    if (!element || element.kind !== 'table') return fail('Sélectionnez un tableau.');
    if (axis !== 'row' && axis !== 'column') return fail('Axe inconnu.');
    var e = U.clone(element), rows = e.content.rows, cols = e.content.columns, isRow = axis === 'row';
    var list = isRow ? rows : cols, key = isRow ? 'rowKey' : 'columnKey', span = isRow ? 'rowSpan' : 'colSpan';
    if (!Number.isInteger(index) || index < 0 || index > list.length - (remove ? 1 : 0)) return fail('Position hors du tableau.');
    if (remove && list.length <= 1) return fail('Conservez au moins une ligne et une colonne.');
    if (!remove && list.length >= (isRow ? MAX_ROWS : MAX_COLS)) return fail('Limite atteinte : ' + (isRow ? MAX_ROWS + ' lignes' : MAX_COLS + ' colonnes') + '.');
    var affected = [], bids = [], nonempty = 0;
    if (remove) {
      if (isRow) affected = Object.keys(rows[index].cells).map(function (k) { return rows[index].cells[k]; });
      else affected = rows.map(function (r) { return r.cells[cols[index].columnKey]; }).filter(Boolean);   // P5 : intitulé de colonne non affiché, pas compté
      affected.forEach(function (cell) {
        if (cell.formula || cell.value !== '' && cell.value != null) nonempty++;
        var bid=cell.bindingId||cell.formula&&cell.formula.sourceBindingId;if(bid)bids.push(bid);
      });
      if (e.bindings.some(function (b) { return bids.indexOf(b.bindingId) !== -1 && b.seriesId; })) return fail('Suppression refusée : cette ' + (isRow ? 'ligne' : 'colonne') + ' contient une liaison financière, dont les données doivent être conservées. Le retrait d’une liaison n’est pas proposé par les commandes de structure.');
      if (nonempty && !confirmed) return { ok: false, needsConfirmation: true, count: nonempty, message: nonempty + ' valeur(s) non vide(s) seront supprimées. Confirmez explicitement ou annulez.' };
    }
    // Les indices sont calculés AVANT mutation ; les origines gardent leurs clés stables.
    var merges = (e.content.merges || []).map(function (m) {
      var start = list.findIndex(function (x) { return x[key] === m[key]; });
      var end = start + m[span];
      if (!remove) { if (index > start && index < end) m[span]++; }
      else if (index >= start && index < end) {
        m[span]--;
        if (index === start && m[span] > 0) m[key] = list[index + 1][key];
      }
      return m;
    }).filter(function (m) { return m.rowSpan > 0 && m.colSpan > 0 && (m.rowSpan > 1 || m.colSpan > 1); });
    if (remove) {
      var deleted = list[index][key];
      list.splice(index, 1);
      e.bindings = e.bindings.filter(function (b) { return bids.indexOf(b.bindingId) === -1; });
      if (isRow) {
        if (e.style.rowStyles) delete e.style.rowStyles[deleted];
        if (e.style.cellStyles) delete e.style.cellStyles[deleted];
      } else {
        rows.forEach(function (r) { delete r.cells[deleted]; });
        if (e.style.columnStyles) delete e.style.columnStyles[deleted];
        if (e.style.headerCellStyles) delete e.style.headerCellStyles[deleted];
        Object.keys(e.style.cellStyles || {}).forEach(function (rk) { delete e.style.cellStyles[rk][deleted]; });
      }
    } else if (isRow) {
      var rk = fresh(rows, 'rowKey', 'r'), row = { rowKey: rk, cells: {} };
      cols.forEach(function (c) { row.cells[c.columnKey] = { value: '', bindingId: null }; });
      // Dimensions et styles des lignes existantes restent inchangés. La nouvelle ligne hérite de la voisine.
      var near = rows[Math.min(index, rows.length - 1)];
      if (near && e.style.rowStyles && e.style.rowStyles[near.rowKey]) e.style.rowStyles[rk] = U.clone(e.style.rowStyles[near.rowKey]);
      if (near && e.style.cellStyles && e.style.cellStyles[near.rowKey]) e.style.cellStyles[rk] = U.clone(e.style.cellStyles[near.rowKey]);
      rows.splice(index, 0, row);
    } else {
      var ck = fresh(cols, 'columnKey', 'c'), nearCol = cols[Math.min(index, cols.length - 1)];
      cols.splice(index, 0, { columnKey: ck, header: '' });
      rows.forEach(function (r) { r.cells[ck] = { value: '', bindingId: null }; });
      e.style.columnStyles = e.style.columnStyles || {};
      if (nearCol && e.style.columnStyles[nearCol.columnKey]) {
        e.style.columnStyles[ck] = U.clone(e.style.columnStyles[nearCol.columnKey]);
        // La largeur automatique absorbe l'ajout sans réécrire les ratios des colonnes existantes.
        e.style.columnStyles[ck].widthRatio = null;
      }
      // P12-22 : même convention qu'une ligne insérée (styles propres de la voisine) — chaque cellule de la nouvelle colonne
      // reprend le style propre de sa voisine de ligne (police, taille, gras, couleurs, alignement…). Avant : aucune, d'où une
      // colonne à la police du tableau au milieu de cellules mises en forme une à une.
      if (nearCol && e.style.cellStyles) Object.keys(e.style.cellStyles).forEach(function (rk) {
        var own = (e.style.cellStyles[rk] || {})[nearCol.columnKey];
        if (own) e.style.cellStyles[rk][ck] = U.clone(own);
      });
    }
    if (e.content.merges !== undefined || merges.length) e.content.merges = merges;
    var guard = DM.workspace.ops07.linkedDataPreserved(element, e);
    if (!guard.ok) return guard;
    return { ok: true, element: e };
  }
  // P5-09 : insertion sans redistribution des cellules existantes. Les mesures
  // sont en points de slide ; lignes : modèle (P12-22) ; colonnes : DOM, sinon calcul pur de repli.
  function insert(e, axis, index, geometry) {
    var result = edit(e, axis, index, false, false);
    if (!result.ok) return result;
    if (e.locked) return fail('Insertion refusée : le tableau est verrouillé.');
    var g = geometry || {}, W = g.slideWidthPt || 960, H = g.slideHeightPt || 540;
    if (isFixed(e) && axis === 'row') {   // P12-33 : hauteurs et proportions existantes gardées ; la nouvelle ligne prend celles de sa voisine
      var near = ((e.style || {}).rowStyles || {})[e.content.rows[Math.min(index, e.content.rows.length - 1)].rowKey] || {}, nk = result.element.content.rows[index].rowKey;
      var all = result.element.style.rowStyles = result.element.style.rowStyles || {}, ns = all[nk] = all[nk] || {};
      ['heightPt', 'heightRefPt'].forEach(function (p) { if (typeof near[p] === 'number') ns[p] = near[p]; else delete ns[p]; });
      if (!Object.keys(ns).length) delete all[nk];
      return fitFixedFrame(e, result.element, H);
    }
    var T = DM.workspace.tables, isRow = axis === 'row', old = isRow ? e.content.rows : e.content.columns;
    var frame = isRow ? e.layout.height * H : e.layout.width * W;
    /* P12-22 (bug critique n° 1) : les hauteurs des lignes viennent du MODÈLE (même calcul que le rendu, displayedRowHeights),
       jamais du DOM. Les hauteurs mesurées à l'écran dépendent du zoom (arrondis du navigateur, jusqu'à +0,045 pt par ligne
       observés à 2560 px) : écrites comme hauteurs imposées, elles dépassaient le cadre d'une fraction de point et le rendu
       réduisait toutes les polices à 2 pt. Les largeurs de colonnes mesurées restent utilisées (ratios normalisés). */
    var sizes;
    if (isRow) {
      var shown = displayedRowHeights(e, H);
      sizes = old.map(function (r) { return shown[r.rowKey]; });
    } else if (g.columnsPt) {
      sizes = g.columnsPt;
    } else {
      var cs = e.style.columnStyles || {}, ratios = old.map(function (c) { return (cs[c.columnKey] || {}).widthRatio; });
      var total = ratios.reduce(function (s, v) { return s + (typeof v === 'number' ? v : 0); }, 0), auto = ratios.filter(function (v) { return typeof v !== 'number'; }).length;
      sizes = ratios.map(function (v) { return frame * (typeof v === 'number' ? v / Math.max(1, total) : Math.max(0, 1 - total) / auto); });
      if (!auto && total > 0 && total < 1) sizes = sizes.map(function (v) { return v / total; });
    }
    if (!sizes.length || sizes.length !== old.length || sizes.some(function (v) { return !isFinite(v) || v <= 0 || isRow && (v < ROW_MIN || v > ROW_MAX); })) {
      return fail('Insertion refusée : les dimensions affichées ne peuvent pas être conservées dans les limites du tableau.');
    }
    var next = result.element, added = sizes[Math.min(index, old.length - 1)], key = isRow ? 'height' : 'width', framePt = frame + added;
    if (isRow) {
      next.style.rowStyles = next.style.rowStyles || {};
      var stored = 0;
      next.content.rows.forEach(function (r, i) {
        var height = i === index ? added : sizes[i < index ? i : i - 1];
        var style = next.style.rowStyles[r.rowKey] = next.style.rowStyles[r.rowKey] || {};
        style.heightPt = Math.round(height * 1e4) / 1e4;
        stored += style.heightPt;
        delete style.heightRefPt;   // P8-10 (D2) : hauteurs affichées reposées = nouvelles références
      });
      // P12-22 : le cadre contient toujours les hauteurs RÉELLEMENT écrites (arrondies) et les traits extérieurs : jamais
      // une hauteur imposée hors du cadre, quel que soit l'arrondi. Cas courant : exactement l'ancien cadre + la nouvelle ligne.
      framePt = Math.max(framePt, stored + T.frameBorderInsetPt(next));
    }
    var fixed = isFixed(e);   // P12-33 : cadre inchangé, les lignes ou colonnes se partagent la place
    if (!fixed) next.layout[key] = Math.ceil(framePt / (isRow ? H : W) * 1e6) / 1e6;
    /* P12-17 (contre-audit C1) : l'ancienne protection (« le cadre agrandi doit rester dans la slide ») ne s'applique plus qu'à un
       tableau qui y était ENTIÈREMENT (quatre côtés, rotation comprise : comportement historique P12-22). Un tableau déjà
       (même partiellement) hors slide s'agrandit librement, dans les limites de l'espace de travail (même validateur que le projet). */
    if (insideSlide(e.layout, W, H) && !insideSlide(next.layout, W, H)) {
      return fail('Insertion refusée : agrandir le tableau dépasserait les limites de la slide. Déplacez ou redimensionnez le tableau avant de recommencer.');
    }
    if (!inWorkspace(next.layout)) return fail('Insertion refusée : ' + LIMIT_MESSAGE.replace(/^Modification refusée : /, ''));
    if (!isRow) {
      var sum = sizes.reduce(function (a, b) { return a + b; }, added);
      next.content.columns.forEach(function (col, i) {
        var width = i === index ? added : sizes[i < index ? i : i - 1];
        var style = next.style.columnStyles[col.columnKey] = next.style.columnStyles[col.columnKey] || {};
        style.widthRatio = width / sum;
      });
    }
    return fixed ? fitFixedFrame(e, next, H) : result;
  }
  function remove(e, axis, index, confirmed, slideH) {
    var r = edit(e, axis, index, true, confirmed === true);
    return r.ok && isFixed(e) ? fitFixedFrame(e, r.element, slideH) : r;   // P12-33 : les lignes restantes occupent le cadre
  }

  /* --- T05.14 : hauteurs des lignes et cadre du tableau (calculs purs, en points ; slide 960 × 540 pt) ---------
     Le rendu (table-render.js) étire les lignes sans hauteur imposée pour remplir le cadre (parts égales, TASK 10) ;
     une hauteur imposée (rowStyles.heightPt) est un minimum. Une cellule ne passe pas à la ligne (white-space: nowrap) :
     la hauteur naturelle d'une ligne = plus grande police × interligne 1,2 + marges (2 pt + 2 pt) + filet (0,75 pt). */
  var SLIDE_H_PT = 540, ROW_MIN = 4, ROW_MAX = 400;
  function round1(v) { return Math.round(v * 10) / 10; }
  function naturalHeights(el) { return DM.workspace.tables.naturalHeights(el); }   // même calcul que le rendu
  /** Hauteur (pt) en dessous de laquelle des lignes seraient coupées : en-tête + chaque ligne (imposée ou naturelle). */
  function neededHeightPt(el) {
    var nat = naturalHeights(el), rs = (el.style && el.style.rowStyles) || {};
    return el.content.rows.reduce(function (sum, r) { return sum + Math.max(nat.rows[r.rowKey], (rs[r.rowKey] || {}).heightPt || 0); }, nat.header + DM.workspace.tables.frameBorderInsetPt(el));
  }
  /** Copie dont le cadre est agrandi (vers le bas, sinon remonté) si les lignes n'y tiennent plus ; inchangée sinon.
      slideH : hauteur de la slide en points (format du projet ; 540 par défaut). Tableau verrouillé : cadre inchangé
      (TASK 10 ; le rendu compacte les marges, puis signale ce qui ne tient pas). */
  /** P12-17 : un tableau entièrement dans la slide y reste (hauteur au plus celle de la slide, remonté si besoin : comportement
      existant) ; un tableau qui en dépasse déjà n'est jamais déplacé (placement libre) et sa hauteur n'est bornée que par
      l'espace de travail. `from` : cadre de référence avant l'ajustement. */
  var refusal = null;   // message du dernier refus de croissance (jamais d'état invalide produit : l'appelant refuse explicitement)
  function growthRefusal() { var m = refusal; refusal = null; return m; }
  var LIMIT_MESSAGE = 'Modification refusée : agrandir le tableau dépasserait les limites techniques de l\'espace de travail (20 slides autour de la slide). Déplacez ou réduisez le tableau avant de recommencer.';
  /** Boîte englobante (points) d'un cadre, rotation comprise. */
  function boxOf(l, W, H) {
    var a = (l.rotation || 0) * Math.PI / 180, c = Math.abs(Math.cos(a)), s2 = Math.abs(Math.sin(a));
    var hw = (l.width * W * c + l.height * H * s2) / 2, hh = (l.width * W * s2 + l.height * H * c) / 2;
    var cx = (l.x + l.width / 2) * W, cy = (l.y + l.height / 2) * H;
    return { left: cx - hw, top: cy - hh, right: cx + hw, bottom: cy + hh };
  }
  /** P12-17 (contre-audit C2) : vrai si le cadre est ENTIÈREMENT dans la slide sur les quatre côtés (rotation comprise). */
  function insideSlide(l, W, H) {
    var b = boxOf(l, W, H);
    return b.left >= -1e-4 && b.top >= -1e-4 && b.right <= W + 1e-4 && b.bottom <= H + 1e-4;
  }
  /** Largeur (pt) de la slide du projet ouvert (4:3, 16:10, A4... : jamais supposée 16:9), à l'échelle de la hauteur H. */
  function slideWidthPt(H) {
    var R = DM.workspace && DM.workspace.render, s = R && R.slideSize ? R.slideSize() : DM.contracts.SLIDE;
    return H * s.widthPt / s.heightPt;
  }
  function inWorkspace(l) { return !U.layoutInWorkspace || U.layoutInWorkspace(l); }
  /** Hauteur du cadre demandée : un tableau entièrement dans la slide y reste (hauteur au plus celle de la slide, remonté si
      besoin : comportement historique) ; un tableau qui en dépasse, même d'un seul côté, n'est jamais déplacé et grandit
      librement. Si le cadre obtenu sort de l'espace de travail (même validateur que le projet), la croissance est REFUSÉE
      (refusal renseigné, faux renvoyé) : jamais de géométrie invalide, de déplacement ni de compression silencieuse. */
  function setFrameHeight(e, from, h, H) {
    var W = slideWidthPt(H || SLIDE_H_PT), inside = insideSlide(from.layout, W, H || SLIDE_H_PT);
    e.layout.height = inside ? Math.min(1, h) : h;
    if (inside && e.layout.y + e.layout.height > 1) e.layout.y = Math.round((1 - e.layout.height) * 1e4) / 1e4;
    if (!inWorkspace(e.layout)) { refusal = LIMIT_MESSAGE; return false; }
    return true;
  }
  /* --- P12-33 : mode Cadre fixe (element.fixedFrame === true, tableaux seulement ; absent = mode normal, inchangé) ----------
     Le cadre extérieur (layout) n'est JAMAIS modifié par le contenu ou la structure : ce sont les lignes qui s'adaptent. Aucun
     moteur parallèle : besoins et compression viennent de rowLayout / naturalHeights (table-render.js, miroir de l'export). */
  var FIXED_MIN_FONT_PT = 5;   // décision (14/12/2026) : en dessous, la modification est refusée
  function isFixed(el) { return !!el && el.kind === 'table' && el.fixedFrame === true; }
  function availablePt(el, H) { return Math.max(0, el.layout.height * H - DM.workspace.tables.frameBorderInsetPt(el)); }
  /** Vrai si, au facteur k, aucune cellule non vide ne s'affiche sous le plancher (une police choisie plus petite que le plancher reste admise, jamais réduite). */
  function readableAt(el, k) {
    if (k >= 1) return true;
    var T = DM.workspace.tables, st = el.style || {}, cs = st.cellStyles || {};
    return !el.content.rows.some(function (r) { return el.content.columns.some(function (c) {
      var v = (r.cells[c.columnKey] || {}).value;
      if (v === null || v === undefined || String(v).trim() === '') return false;
      var size = ((cs[r.rowKey] || {})[c.columnKey] || {}).fontSizePt || st.fontSizePt || 11;
      return T.fitSize(size, k) < Math.min(FIXED_MIN_FONT_PT, size) - 1e-9;
    }); });
  }
  /** Le contenu tient-il lisiblement dans le cadre ? before (facultatif) : état actuel ; une compression déjà acceptée par
      l'utilisateur (cadre réduit à la main) n'est pas refusée tant qu'elle ne s'aggrave pas. */
  function frameReadable(el, before, slideH) {
    var T = DM.workspace.tables, H = slideH || SLIDE_H_PT, fit = T.rowLayout(el, availablePt(el, H));
    if (fit.overflow || fit.narrow) {
      if (!before) return false;
      var old = T.rowLayout(before, availablePt(before, H));
      return !!(old.overflow || old.narrow) && old.narrow === fit.narrow && fit.minNeedPt <= old.minNeedPt + 1e-6;
    }
    return readableAt(el, fit.k) || (!!before && fit.k >= T.rowLayout(before, availablePt(before, H)).k - 1e-9);
  }
  function fixedMessage(el, slideH, chosen) {
    var T = DM.workspace.tables, H = slideH || SLIDE_H_PT, e = autoRows(el, null), k = 100;
    while (k > 1 && readableAt(e, (k - 1) / 100)) k -= 1;
    var nat = T.naturalHeights(e, 0, 0, k / 100), need = e.content.rows.reduce(function (s, r) { return s + nat.rows[r.rowKey]; }, T.frameBorderInsetPt(e));
    if (chosen && !nat.narrow && need <= el.layout.height * H) return 'Cadre fixe : cette hauteur ne laisse pas assez de place aux autres lignes. Réduisez-la, agrandissez le tableau ou désactivez Cadre fixe.';
    return 'Cadre fixe : le contenu ne tient pas dans le cadre sans descendre sous ' + FIXED_MIN_FONT_PT + ' pt. ' +
      (nat.narrow ? 'Une colonne est trop étroite pour son texte : élargissez le tableau' : 'Hauteur nécessaire : ' + (Math.ceil(need / 72 * 2.54 * 100) / 100).toLocaleString('fr-FR') + ' cm ; agrandissez le tableau') +
      ' ou désactivez Cadre fixe, puis recommencez. Aucune donnée modifiée.';
  }
  /** Copie sans hauteurs imposées, sauf celles des lignes `keep` ({ rowKey: true }). */
  function autoRows(el, keep) {
    var e = Object.assign({}, el), rs = {}, src = (el.style || {}).rowStyles || {};
    Object.keys(src).forEach(function (k) { rs[k] = Object.assign({}, src[k]); if (!(keep && keep[k])) delete rs[k].heightPt; });
    e.style = Object.assign({}, el.style, { rowStyles: rs });
    return e;
  }
  /**
   * Lignes adaptées au cadre inchangé : les hauteurs imposées gardent leurs proportions relatives et remplissent exactement le
   * cadre ; une ligne dont le texte demande davantage prend ce qu'il lui faut. Marges puis polices ne sont compactées que si la
   * somme des besoins dépasse le cadre (rowLayout). heightRefPt garde la hauteur proportionnelle d'une ligne relevée par son texte :
   * le texte redevenu court, elle retrouve sa proportion (aucune dérive d'une actualisation à l'autre). Lignes automatiques :
   * elles restent automatiques. pinned : lignes dont la hauteur vient d'être choisie (les autres absorbent la différence).
   */
  function fitRowsToFrame(el, slideH, pinned) {
    var T = DM.workspace.tables, H = slideH || SLIDE_H_PT, src = (el.style && el.style.rowStyles) || {}, rows = el.content.rows.map(function (r) { return r.rowKey; });
    var set = rows.filter(function (k) { return typeof (src[k] || {}).heightPt === 'number'; });
    if (!set.length) return el;
    var room = availablePt(el, H) - 0.02;   // centième de point de garde : la somme écrite ne dépasse jamais le cadre
    var autos = rows.length - set.length, full = T.naturalHeights(el).rows;
    var wish = function (k) { var r = src[k] || {}; return typeof r.heightPt !== 'number' ? 0 : typeof r.heightRefPt === 'number' && r.heightRefPt > 0 ? r.heightRefPt : r.heightPt; };
    if (autos && rows.reduce(function (s, k) { return s + Math.max(full[k], wish(k)); }, 0) <= room) {   // les lignes automatiques absorbent
      if (!set.some(function (k) { return typeof src[k].heightRefPt === 'number' && wish(k) >= ROW_MIN && wish(k) <= ROW_MAX; })) return el;
      var back = U.clone(el);   // la place est revenue : chaque ligne réduite retrouve la hauteur choisie
      set.forEach(function (k) { var r = back.style.rowStyles[k]; if (typeof r.heightRefPt === 'number') { r.heightPt = Math.min(ROW_MAX, Math.max(ROW_MIN, r.heightRefPt)); delete r.heightRefPt; } });
      return back;
    }
    var keep = {};
    (pinned || []).forEach(function (k) { if (set.indexOf(k) !== -1) keep[k] = true; });
    if (!autos && Object.keys(keep).length === set.length) keep = {};   // toutes les lignes choisies : parts proportionnelles
    var fit = T.rowLayout(autoRows(el, keep), room), nat = T.naturalHeights(el, fit.pad, fit.hx, fit.k).rows, h = {}, weight = {}, free = room;
    rows.forEach(function (k) {
      var r = src[k] || {}, min = Math.max(nat[k], set.indexOf(k) !== -1 ? ROW_MIN : 0);
      if (set.indexOf(k) === -1) { free -= min; return; }
      if (keep[k]) { h[k] = Math.max(min, r.heightPt); free -= h[k]; return; }
      weight[k] = wish(k);
    });
    var active = Object.keys(weight), ratio = 0, again = true;
    while (again && active.length) {
      ratio = Math.max(0, free) / active.reduce(function (s, k) { return s + weight[k]; }, 0);
      if (autos) ratio = Math.min(1, ratio);   // jamais plus que la hauteur choisie : les lignes automatiques prennent le reste
      again = false;
      active = active.filter(function (k) {
        var min = Math.max(nat[k], ROW_MIN);
        if (weight[k] * ratio >= min - 1e-9) return true;
        h[k] = min; free -= min; again = true;
        return false;
      });
    }
    active.forEach(function (k) { h[k] = weight[k] * ratio; });
    var e = U.clone(el), rs = e.style.rowStyles, moved = false;
    set.forEach(function (k) {
      var r = rs[k], v = Math.floor(h[k] * 1e4 + 1e-6) / 1e4, ref = Math.round((weight[k] || 0) * (autos ? 1 : ratio) * 1e4) / 1e4;   // avec des lignes automatiques : hauteur choisie, à retrouver telle quelle
      if (v > ROW_MAX) { delete r.heightPt; delete r.heightRefPt; moved = true; return; }   // plus haute que la limite d'une hauteur imposée : automatique, elle remplit le cadre
      if (Math.abs(v - r.heightPt) > 0.005) moved = true;
      r.heightPt = v;
      if (weight[k] && ref >= 1e-4 && Math.abs(ref - v) > 0.005) r.heightRefPt = ref; else delete r.heightRefPt;
      if (typeof src[k].heightRefPt !== typeof r.heightRefPt) moved = true;
    });
    return moved ? e : el;   // déjà ajusté : objet inchangé (aucune dérive d'arrondi)
  }
  /** Hauteurs de lignes à laisser telles quelles : mêmes lignes et colonnes, cadre déjà rempli, et soit seules les hauteurs viennent
      d'être choisies, soit le nouveau contenu n'est pas plus compressé qu'avant (une actualisation de valeurs ne défait jamais un
      réglage de l'utilisateur). Une ligne relevée par son texte (heightRefPt) est réajustée : elle retrouve sa proportion. */
  function keepsRows(before, after, slideH) {
    var keys = function (e) { return JSON.stringify([e.content.rows.map(function (r) { return r.rowKey; }).sort(), e.content.columns.map(function (c) { return c.columnKey; })]); };
    if (keys(before) !== keys(after)) return false;
    var T = DM.workspace.tables, H = slideH || SLIDE_H_PT, rs = (after.style || {}).rowStyles || {}, room = availablePt(after, H), fit = T.rowLayout(after, room);
    var list = after.content.rows.map(function (r) { return rs[r.rowKey] || {}; }), auto = list.some(function (r) { return typeof r.heightPt !== 'number'; });
    if (fit.overflow || fit.narrow || (!auto && list.reduce(function (s, r) { return s + r.heightPt; }, 0) < room - 0.5)) return false;
    var bare = function (e) {
      var c = U.clone(e), s = c.style.rowStyles || {};
      Object.keys(s).forEach(function (k) { delete s[k].heightPt; delete s[k].heightRefPt; if (!Object.keys(s[k]).length) delete s[k]; });
      if (!Object.keys(s).length) delete c.style.rowStyles;
      return c;
    };
    if (sameInside(bare(before), bare(after))) return true;
    if (list.some(function (r) { return typeof r.heightPt === 'number' && typeof r.heightRefPt === 'number'; })) return false;
    var old = T.rowLayout(before, availablePt(before, H));
    return fit.k >= old.k && fit.hx >= old.hx && fit.pad >= old.pad;
  }
  /** Tableau à cadre fixe modifié (contenu, style ou structure) : cadre de `before` conservé, lignes ajustées ; refus explicite si
      le contenu n'est plus lisible dans ce cadre. { ok, element } ; aucune mutation des entrées. */
  function fitFixedFrame(before, after, slideH, pinned) {
    var e = after;
    if (before && JSON.stringify(before.layout) !== JSON.stringify(after.layout)) { e = U.clone(after); e.layout = U.clone(before.layout); }
    if (pinned || !before || !keepsRows(before, e, slideH)) e = fitRowsToFrame(e, slideH, pinned);
    return frameReadable(e, before, slideH) ? { ok: true, element: e } : fail(fixedMessage(e, slideH, !!pinned));
  }
  /** Même protocole que les fonctions de croissance : élément ajusté, ou élément inchangé et refus à lire par growthRefusal(). */
  function fixedOrRefusal(before, after, slideH) {
    var r = fitFixedFrame(before, after, slideH);
    refusal = r.ok ? null : r.message;
    return r.ok ? r.element : after;
  }
  function fitFrameCore(el, slideH) {
    if (isFixed(el)) return fixedOrRefusal(null, el, slideH);   // P12-33
    if (el.locked) return el;
    var need = neededHeightPt(el) / (slideH || SLIDE_H_PT);
    if (need <= el.layout.height + 1e-4) return el;
    var e = U.clone(el);
    return setFrameHeight(e, el, Math.ceil(need * 1e4) / 1e4, slideH) ? e : el;
  }
  function fitFrame(el, slideH) { refusal = null; return fitFrameCore(el, slideH); }
  /** { ok, element } ou refus explicite si la croissance sortirait de l'espace de travail. */
  function fitResult(e, slideH, before, pinned) {
    if (isFixed(e)) return fitFixedFrame(before || null, e, slideH, pinned);   // P12-33
    refusal = null;
    var out = fitFrameCore(e, slideH), m = growthRefusal();
    return m ? fail(m) : { ok: true, element: out };
  }
  /** P11-12 : style sans ses bordures (style.border, style.borderColor, borders de chaque cellule ; objets devenus vides élagués). */
  function withoutBorders(style) {
    var st = U.clone(style || {});
    delete st.border; delete st.borderColor;
    var prune = function (o, depth) {
      if (!o || typeof o !== 'object') return;
      Object.keys(o).forEach(function (k) {
        if (k === 'borders') { delete o[k]; return; }
        if (depth > 0) { prune(o[k], depth - 1); if (o[k] && typeof o[k] === 'object' && !Object.keys(o[k]).length) delete o[k]; }
      });
    };
    ['cellStyles', 'headerCellStyles'].forEach(function (k) { prune(st[k], 2); if (st[k] && !Object.keys(st[k]).length) delete st[k]; });
    return st;
  }
  /** Vrai si les deux tableaux ne diffèrent que par des bordures (ni police, ni marges, ni en-tête, ni structure). */
  function onlyBordersChanged(before, after) {
    return JSON.stringify(withoutBorders(before.style)) === JSON.stringify(withoutBorders(after.style)) && JSON.stringify(before.style) !== JSON.stringify(after.style);
  }
  /**
   * TASK 10 : style d'un tableau modifié, contenu et cadre inchangés (police d'une cellule ou du tableau, en-tête
   * affiché) : si les lignes ne tiennent plus, le cadre grandit de ce que la modification ajoute (règle de fitFrame).
   * Un tableau déjà plus haut que son cadre (import, affiché compacté) ne grandit que de la différence ; un tableau
   * verrouillé garde son cadre (le rendu compacte les marges).
   */
  function fitStyleChange(before, after, slideH) {
    if (isFixed(after) && isFixed(before)) {   // P12-33 : le cadre ne change pas ; un déplacement ou un redimensionnement volontaire passe tel quel
      return JSON.stringify(before.layout) !== JSON.stringify(after.layout) || sameInside(before, after) ? after : fixedOrRefusal(before, after, slideH);
    }
    if (after.locked || JSON.stringify(before.layout) !== JSON.stringify(after.layout) || JSON.stringify(before.content) !== JSON.stringify(after.content)) return after;
    if (onlyBordersChanged(before, after)) return after;   // P11-12 : une bordure ne redimensionne ni ne déplace jamais le tableau
    return growFrame(before, after, slideH);
  }
  /**
   * P7-20 : contenu modifié (texte saisi, collé, recalculé), même structure (lignes, colonnes, fusions) et même cadre :
   * le texte revient à la ligne ; s'il demande plus de hauteur, le cadre grandit de ce que la modification ajoute
   * (règle de fitStyleChange). Un texte raccourci ne rétrécit jamais le cadre. Insertion ou suppression : fitFrame.
   */
  function fitContentChange(before, after, slideH) {
    if (isFixed(after) && isFixed(before)) return fitStyleChange(before, after, slideH);   // P12-33 : structure comprise
    if (after.locked || JSON.stringify(before.layout) !== JSON.stringify(after.layout)) return after;
    var shape = function (e) { return JSON.stringify([e.content.rows.map(function (r) { return r.rowKey; }), e.content.columns.map(function (c) { return c.columnKey; }), e.content.merges || []]); };
    if (shape(before) !== shape(after) || JSON.stringify(before.content) === JSON.stringify(after.content)) return after;
    return growFrame(before, after, slideH);
  }
  function sameInside(a, b) { return JSON.stringify(a.content) === JSON.stringify(b.content) && JSON.stringify(a.style) === JSON.stringify(b.style); }
  function growFrame(before, after, slideH) {
    var H = slideH || SLIDE_H_PT, grow = (neededHeightPt(after) - Math.max(before.layout.height * H, neededHeightPt(before))) / H;
    if (!(grow > 1e-4)) return after;
    var e = U.clone(after);
    refusal = null;
    return setFrameHeight(e, after, Math.ceil((after.layout.height + grow) * 1e4) / 1e4, H) ? e : after;
  }
  /**
   * Nouveau cadre demandé (poignées, champs Taille) : les hauteurs imposées suivent la hauteur du cadre, comme dans
   * PowerPoint (même rapport pour toutes, calculé depuis l'état d'avant le geste). Largeurs : ratios de colonnes, inchangés.
   * P8-10A : le cadre demandé est CONSERVÉ, jamais réagrandi en silence ; le rendu y adapte le contenu (marges compactées,
   * TASK 10). Une hauteur imposée reste un minimum que le texte peut dépasser (rowLayout). Renvoie l'élément complet.
   */
  /* P8-10 (D2, contre-audit) : une hauteur bornée (4 à 400 pt) ou arrondie au dixième perdait sa proportion (5 / 20 pt
     → 4 / 10 → 8 / 20). heightRefPt garde la hauteur PROPORTIONNELLE exacte quand elle diffère de heightPt (bornes,
     arrondi) ; absente sinon. Elle ne sert que si heightPt en est toujours l'image (borne + arrondi) : une hauteur réglée
     à la main depuis (champ, trait, insertion) devient la nouvelle référence. Rien d'autre ne la lit (rendu, export :
     heightPt, inchangé) ; projets anciens : absente, comportement d'avant. */
  function boundedRow(v) { return Math.min(ROW_MAX, Math.max(ROW_MIN, round1(v))); }
  function resizeFrame(el, layout) {
    var e = U.clone(el), rs = e.style.rowStyles || {}, f = layout.height / el.layout.height;
    e.layout = U.clone(layout);
    if (isFinite(f) && Math.abs(f - 1) > 1e-6) {
      Object.keys(rs).forEach(function (k) {
        var r = rs[k] || {};
        if (typeof r.heightPt !== 'number') { delete r.heightRefPt; return; }
        var ref = typeof r.heightRefPt === 'number' && boundedRow(r.heightRefPt) === r.heightPt ? r.heightRefPt : r.heightPt;
        var v = Math.round(ref * f * 1e4) / 1e4;
        r.heightPt = boundedRow(v);
        if (Math.abs(v - r.heightPt) > 1e-9) r.heightRefPt = v; else delete r.heightRefPt;
      });
    }
    return e;
  }
  /**
   * P8-10A : le contenu tient-il dans le cadre (rendu le plus compact autorisé) ? { ok, minHeightPt } : minHeightPt =
   * hauteur de cadre nécessaire à cette largeur (bordures comprises), pour un message explicite. slideH : hauteur de slide.
   * P8-10 (D1) : narrow = même au plus compact (marges à 0, police à 2 pt), un caractère ne tient pas dans sa colonne ;
   * minWidthPt = largeur de tableau nécessaire avec les mêmes proportions de colonnes (null si indéterminée).
   */
  function frameFeasible(el, slideH) {
    var T = DM.workspace.tables, inset = T.frameBorderInsetPt(el), fit = T.rowLayout(el, Math.max(0, el.layout.height * (slideH || SLIDE_H_PT) - inset));
    return { ok: !fit.overflow, narrow: fit.narrow, minHeightPt: isFinite(fit.minNeedPt) ? round1(fit.minNeedPt + inset) : null,
      minWidthPt: isFinite(fit.minWidthPt) ? Math.ceil(fit.minWidthPt * 10) / 10 : null };
  }
  /** Hauteur imposée d'une ou plusieurs lignes (null = automatique), puis cadre ajusté : une seule modification. */
  function setRowHeights(el, rowKeys, heightPt, slideH) {
    if (heightPt !== null && !(typeof heightPt === 'number' && heightPt >= ROW_MIN && heightPt <= ROW_MAX)) {
      return fail('Hauteur de ligne attendue de ' + ROW_MIN + ' à ' + ROW_MAX + ' pt (0 : automatique).');
    }
    var keys = el.content.rows.map(function (r) { return r.rowKey; });
    if (!rowKeys.length || rowKeys.some(function (k) { return keys.indexOf(k) === -1; })) return fail('Sélectionnez une cellule du corps du tableau.');
    var e = U.clone(el);
    e.style.rowStyles = e.style.rowStyles || {};
    rowKeys.forEach(function (k) {
      var rs = e.style.rowStyles[k] = e.style.rowStyles[k] || {};
      if (heightPt === null) delete rs.heightPt; else rs.heightPt = round1(heightPt);
      delete rs.heightRefPt;   // P8-10 (D2) : hauteur réglée à la main = nouvelle référence
      if (!Object.keys(rs).length) delete e.style.rowStyles[k];
    });
    return fitResult(e, slideH, el, heightPt === null ? null : rowKeys);
  }
  /**
   * Trait vertical entre les colonnes index et index + 1, déplacé de deltaPx (largeurs mesurées à l'écran, en px) :
   * les deux colonnes voisines échangent de la largeur, la largeur du tableau ne change pas (PowerPoint). Toutes les
   * colonnes reçoivent leur largeur affichée (ratio), pour que les autres ne bougent pas. Minimum : 5 % du tableau.
   */
  var COL_MIN = 0.05;
  function moveColumnLine(el, widthsPx, index, deltaPx) {
    var cols = el.content.columns, cs = (el.style && el.style.columnStyles) || {};
    if (widthsPx.length !== cols.length || index < 0 || index >= cols.length - 1) return fail('Trait de colonne inconnu.');
    if (cols.some(function (c) { return !cs[c.columnKey]; })) return fail('Styles de colonnes absents du modèle de ce tableau.');
    var total = widthsPx.reduce(function (a, b) { return a + b; }, 0), min = total * COL_MIN;
    var d = Math.max(min - widthsPx[index], Math.min(widthsPx[index + 1] - min, deltaPx));
    var w = widthsPx.slice();
    w[index] += d;
    w[index + 1] -= d;
    var e = U.clone(el);
    cols.forEach(function (c, i) { e.style.columnStyles[c.columnKey].widthRatio = Math.floor(w[i] / total * 1e4) / 1e4; });   // somme ≤ 1
    return { ok: true, element: e };
  }
  /**
   * Trait horizontal sous la ligne rowKey : la ligne prend newPt (jamais sous la hauteur de son texte) et le cadre
   * grandit ou rétrécit d'autant (PowerPoint) ; shownPt : hauteur affichée avant le glisser.
   */
  function moveRowLine(el, rowKey, shownPt, newPt, slideH) {
    var nat = naturalHeights(el).rows[rowKey], H = slideH || SLIDE_H_PT;
    if (nat === undefined) return fail('Ligne inconnue.');
    var h = Math.min(ROW_MAX, Math.max(ROW_MIN, nat, round1(newPt)));
    var e = U.clone(el);
    e.style.rowStyles = e.style.rowStyles || {};
    e.style.rowStyles[rowKey] = e.style.rowStyles[rowKey] || {};
    e.style.rowStyles[rowKey].heightPt = h;
    delete e.style.rowStyles[rowKey].heightRefPt;   // P8-10 (D2) : hauteur réglée à la main = nouvelle référence
    if (isFixed(e)) return fitResult(e, H, el, [rowKey]);   // P12-33 : les autres lignes absorbent la différence
    refusal = null;
    if (!setFrameHeight(e, el, Math.max(0.01, Math.round((el.layout.height + (h - shownPt) / H) * 1e4) / 1e4), H)) return fail(growthRefusal());
    return fitResult(e, H);
  }

  /* --- P12-15 : tailles affichées, lignes égales, colonnes égales (calculs purs, géométrie seule) ------------------
     Aucune donnée n'est touchée : seuls style.rowStyles[].heightPt, style.columnStyles[].widthRatio et, si le texte l'impose,
     layout.height changent. Les tailles de départ sont celles AFFICHÉES (rowLayout / columnWidthsPt), jamais les valeurs
     brutes : une ligne ou une colonne automatique compte pour ce qu'elle mesure à l'écran. */
  /** Hauteur affichée (pt) de chaque ligne du corps : { rowKey: pt }. */
  function displayedRowHeights(el, slideH) {
    var T = DM.workspace.tables, H = slideH || SLIDE_H_PT, rs = (el.style && el.style.rowStyles) || {};
    var fit = T.rowLayout(el, Math.max(0, el.layout.height * H - T.frameBorderInsetPt(el)));
    var nat = T.naturalHeights(el, fit.pad, fit.hx, fit.k).rows, out = {};
    el.content.rows.forEach(function (r) {
      var h = (rs[r.rowKey] || {}).heightPt;
      out[r.rowKey] = typeof h === 'number' ? Math.max(h, nat[r.rowKey]) : fit.heights[r.rowKey];
    });
    return out;
  }
  /** Part affichée (0–1) de chaque colonne : { columnKey: ratio } (somme 1). */
  function displayedColumnRatios(el) {
    var w = DM.workspace.tables.columnWidthsPt(el), tot = w.reduce(function (s, v) { return s + v; }, 0), out = {};
    el.content.columns.forEach(function (c, i) { out[c.columnKey] = tot > 0 ? w[i] / tot : 0; });
    return out;
  }
  /** Clés demandées, dédoublonnées, dans l'ordre du tableau ; moins de deux clés = tout le tableau (comme PowerPoint :
      une seule ligne ou colonne n'a rien à égaliser). Renvoie { keys, whole } ou null si une clé est inconnue. */
  function equalTargets(all, wanted) {
    if (!wanted || !wanted.length || wanted.some(function (k) { return all.indexOf(k) === -1; })) return null;
    var keys = all.filter(function (k) { return wanted.indexOf(k) !== -1; });
    return keys.length < 2 ? { keys: all.slice(), whole: true } : { keys: keys, whole: keys.length === all.length };
  }
  /**
   * Lignes égales : les lignes visées se partagent à parts égales la hauteur qu'elles occupent déjà (le total est conservé,
   * donc le cadre aussi). Toutes les lignes du corps visées et le texte tient : plus de hauteur imposée (rendu et export les
   * répartissent exactement). Sinon hauteur imposée commune (au centième de point, vers le bas : jamais de dépassement) ; les
   * lignes non visées ne bougent pas. Une ligne dont le texte exige plus que la part commune relève la part de toutes
   * (cadre agrandi vers le bas, règle de fitFrame) ; tableau verrouillé : refus explicite. { ok, element, changed, note }.
   */
  function equalRows(el, rowKeys, slideH) {
    var H = slideH || SLIDE_H_PT, all = el.content.rows.map(function (r) { return r.rowKey; });
    if (all.length < 2) return fail('Une seule ligne : il n\'y a rien à égaliser.');
    var t = equalTargets(all, rowKeys);
    if (!t) return fail('Sélectionnez une cellule du corps du tableau.');
    var shown = displayedRowHeights(el, H), nat = naturalHeights(el).rows, n = t.keys.length;
    var total = t.keys.reduce(function (s, k) { return s + shown[k]; }, 0);
    var minShare = t.keys.reduce(function (m, k) { return Math.max(m, nat[k]); }, ROW_MIN), share = total / n, grown = false;
    if (share < minShare - 1e-9) { share = minShare; grown = true; }
    if (share > ROW_MAX) return fail('Lignes égales impossible : chaque ligne dépasserait ' + ROW_MAX + ' pt.');
    var e = U.clone(el), rs = e.style.rowStyles = e.style.rowStyles || {};
    if (t.whole && !grown) {
      t.keys.forEach(function (k) { var r = rs[k]; if (!r) return; delete r.heightPt; delete r.heightRefPt; if (!Object.keys(r).length) delete rs[k]; });
    } else {
      var h = grown ? Math.ceil(share * 100 - 1e-6) / 100 : Math.floor(share * 100 + 1e-6) / 100;
      h = Math.min(ROW_MAX, Math.max(ROW_MIN, h));
      t.keys.forEach(function (k) { var r = rs[k] = rs[k] || {}; r.heightPt = h; delete r.heightRefPt; });
    }
    if (!Object.keys(rs).length) delete e.style.rowStyles;
    var fit = fitResult(e, H, el, t.keys);
    if (!fit.ok) return fit;
    var out = fit.element;
    if (!frameFeasible(out, H).ok && frameFeasible(el, H).ok) {
      return fail('Lignes égales impossible : le texte de la ligne la plus haute demande ' + round1(minShare) + ' pt par ligne' + (el.locked ? ' et le tableau est verrouillé (cadre inchangé)' : ', le cadre ne peut pas grandir davantage') + '. Aucune modification.');
    }
    var changed = JSON.stringify(out.style.rowStyles || null) !== JSON.stringify(el.style.rowStyles || null) || JSON.stringify(out.layout) !== JSON.stringify(el.layout);
    return { ok: true, element: changed ? out : el, changed: changed, whole: t.whole, grown: grown && JSON.stringify(out.layout) !== JSON.stringify(el.layout),
      note: changed ? null : 'Les lignes sont déjà égales.' };
  }
  /**
   * Colonnes égales : les colonnes visées se partagent à parts égales la largeur qu'elles occupent déjà (total conservé :
   * largeur du tableau inchangée). Arrondi au 1/10 000, reste réparti sur les dernières colonnes (somme exacte : 33,33 / 33,33 /
   * 33,34 %). Colonnes non visées inchangées (une colonne automatique reste automatique tant que le total fixé le permet).
   * Refus explicite si le texte d'une colonne ne tiendrait plus (même au plus compact). { ok, element, changed, note }.
   */
  function equalColumns(el, colKeys, slideH) {
    var all = el.content.columns.map(function (c) { return c.columnKey; });
    if (all.length < 2) return fail('Une seule colonne : il n\'y a rien à égaliser.');
    var t = equalTargets(all, colKeys);
    if (!t) return fail('Sélectionnez une cellule du tableau.');
    var d = displayedColumnRatios(el), n = t.keys.length, cs = (el.style && el.style.columnStyles) || {};
    if (all.some(function (k) { return !cs[k]; })) return fail('Styles de colonnes absents du modèle de ce tableau.');
    var S = t.keys.reduce(function (s, k) { return s + d[k]; }, 0);
    var S4 = t.whole ? 10000 : Math.floor(S * 1e4 + 1e-6), base = Math.floor(S4 / n), rem = S4 - base * n;
    if (base < 1) return fail('Colonnes égales impossible : trop de colonnes pour la largeur disponible.');
    var e = U.clone(el), ncs = e.style.columnStyles, stored = function (k) { var w = (cs[k] || {}).widthRatio; return typeof w === 'number' && w > 0 ? w : null; };
    var fixedAll = all.reduce(function (s, k) { return s + (stored(k) || 0); }, 0), free = all.filter(function (k) { return stored(k) === null; }).length;
    var scaled = fixedAll > 1 || (!free && fixedAll > 0 && Math.abs(fixedAll - 1) > 1e-9);   // le rendu met les largeurs à l'échelle : on écrit ce qui s'affiche
    t.keys.forEach(function (k, j) { ncs[k].widthRatio = (base + (j >= n - rem ? 1 : 0)) / 1e4; });
    all.forEach(function (k) {
      if (t.keys.indexOf(k) !== -1) return;
      if (stored(k) !== null && scaled) ncs[k].widthRatio = Math.floor(d[k] * 1e4 + 1e-6) / 1e4;
    });
    var autos = all.filter(function (k) { return t.keys.indexOf(k) === -1 && stored(k) === null; });
    var fixedNew = all.reduce(function (s, k) { return s + (typeof ncs[k].widthRatio === 'number' && !(autos.indexOf(k) !== -1) ? ncs[k].widthRatio : 0); }, 0);
    if (autos.length && fixedNew > 1 - autos.length * COL_MIN + 1e-9) {   // plus assez de place pour garder des colonnes automatiques : leur largeur affichée est écrite
      autos.forEach(function (k) { ncs[k].widthRatio = Math.floor(d[k] * 1e4 + 1e-6) / 1e4; });
    }
    var out = e;
    var before = frameFeasible(el, slideH), after = frameFeasible(out, slideH);
    if (!after.ok && before.ok || (after.narrow && !before.narrow)) {
      return fail('Colonnes égales impossible : le texte d\'une colonne ne tiendrait plus' + (after.minWidthPt ? ' (largeur de tableau nécessaire : ' + after.minWidthPt + ' pt)' : '') + '. Aucune modification.');
    }
    var changed = JSON.stringify(out.style.columnStyles) !== JSON.stringify(el.style.columnStyles);
    return { ok: true, element: changed ? out : el, changed: changed, whole: t.whole, note: changed ? null : 'Les colonnes sont déjà égales.' };
  }

  // Référence fournie par le Workspace : cellule active de la sélection sur la slide (ou dernière cellule cliquée).
  var map = DM.workspace.ribbonCommandMap = DM.workspace.ribbonCommandMap || {};
  map['insert.table'] = { label: 'Tableau', icon: 'table', run: function (api) { api.tableDialog(); } };
  [
    ['insertRowAbove', 'Insérer une ligne au-dessus', 'row', -1], ['insertRowBelow', 'Insérer une ligne en dessous', 'row', 1],
    ['insertColumnLeft', 'Insérer une colonne à gauche', 'column', -1], ['insertColumnRight', 'Insérer une colonne à droite', 'column', 1],
    ['deleteRow', 'Supprimer la ligne', 'row', 0], ['deleteColumn', 'Supprimer la colonne', 'column', 0]
  ].forEach(function (def) {
    var shortLabels = { insertRowAbove: 'Ligne au-dessus', insertRowBelow: 'Ligne en dessous', insertColumnLeft: 'Colonne à gauche', insertColumnRight: 'Colonne à droite', deleteRow: 'Supprimer ligne', deleteColumn: 'Supprimer colonne' };
    map['table.' + def[0]] = { label: def[1], text: shortLabels[def[0]], icon: 'table',
      state: function (api) {
        var e = api.current();
        if (!e || e.kind !== 'table') return { disabled: true, reason: 'Sélectionnez un tableau.' };
        var ref = api.tableReference(e), index = ref[def[2]];
        var r = def[3] ? insert(e, def[2], index + (def[3] > 0 ? 1 : 0), api.tableInsertionGeometry ? api.tableInsertionGeometry(e) : null) : remove(e, def[2], index, false, api.tableInsertionGeometry ? api.tableInsertionGeometry(e).slideHeightPt : null);
        return { disabled: !r.ok && !r.needsConfirmation, reason: r.ok ? 'Par rapport à la cellule active (cliquez une cellule du tableau).' : r.message };
      },
      run: function (api) { api.tableStructure(def[2], def[3]); } };
  });
  DM.workspace.tableStructure = Object.freeze({ MAX_ROWS: MAX_ROWS, MAX_COLS: MAX_COLS, dimensions: dimensions, create: create, insert: insert, remove: remove,
    naturalHeights: naturalHeights, neededHeightPt: neededHeightPt, fitFrame: fitFrame, growthRefusal: growthRefusal, isFixed: isFixed, fitFixedFrame: fitFixedFrame, frameReadable: frameReadable, FIXED_MIN_FONT_PT: FIXED_MIN_FONT_PT, insideSlide: insideSlide, fitStyleChange: fitStyleChange, fitContentChange: fitContentChange, resizeFrame: resizeFrame, frameFeasible: frameFeasible, setRowHeights: setRowHeights,
    moveColumnLine: moveColumnLine, moveRowLine: moveRowLine, equalRows: equalRows, equalColumns: equalColumns, displayedRowHeights: displayedRowHeights, displayedColumnRatios: displayedColumnRatios });
})(window.DeckMaker = window.DeckMaker || {});
