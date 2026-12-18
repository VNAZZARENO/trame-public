/* =============================================================================
   DECK MAKER — OPÉRATIONS TABLEAUX ET GRAPHIQUES poc-2 (TASK 07, Agent 2)
   -----------------------------------------------------------------------------
   Fichier  : static/js/atelier/element-ops.js
   Rôle     : fonctions PURES (élément, paramètres) → résultat, sur une copie :
                { ok:true, path, value }  écriture d'un chemin (utils.applyElementChange) ;
                { ok:true, replace: el }  élément complet (fusions, parts : les liaisons changent) ;
                { ok:false, message }     refus motivé, rien n'est modifié.
              Une opération = une seule modification = un seul pas d'annulation.
   Publie   : DeckMaker.workspace.ops07
   Contrat  : POC2_CONTRAT_COMMUN.md v1.2 (§ 6 tableaux, § 7 graphiques, § 8 liaisons).

   Garde des données financières (§ 8) : linkedDataPreserved(avant, après) refuse toute
   modification d'une liaison RELIÉE (seriesId renseigné) ou des valeurs qu'elle porte
   (points d'une série, valeur d'une cellule, valeur d'une part). Les opérations de style
   n'écrivent que dans style.* : elles ne touchent jamais une valeur.
   ========================================================================== */
(function (DM) {
  'use strict';

  var C = DM.contracts;
  var U = DM.utils;
  var P2 = C.POC2;

  function ok(path, value) { return { ok: true, path: path, value: value }; }
  function replaceWith(el) { return { ok: true, replace: el }; }
  function fail(message) { return { ok: false, message: message }; }
  function obj(v) { return v && typeof v === 'object' && !Array.isArray(v) ? v : null; }
  function hasKey(o, k) { return !!o && Object.prototype.hasOwnProperty.call(o, k); }
  function isEmpty(o) { return !o || Object.keys(o).length === 0; }
  function num(v) { return typeof v === 'number' && isFinite(v); }
  var HEX = /^#[0-9A-Fa-f]{6}$/;

  /** Écriture d'une clé de style : chemin existant, sinon style complet (option B du contrat). */
  function styleWrite(el, key, value) {
    if (value === undefined) {
      if (!hasKey(el.style, key)) return ok('style', U.clone(el.style));
      var st = U.clone(el.style);
      delete st[key];
      return ok('style', st);
    }
    if (hasKey(el.style, key)) return ok('style.' + key, value);
    var st2 = U.clone(el.style);
    st2[key] = value;
    return ok('style', st2);
  }

  /* =============================================================================
     GARDE DES DONNÉES RELIÉES (§ 8)
     ========================================================================== */
  /** bindingId → ce que la liaison porte dans content (points, valeur de cellule ou de part). */
  function carried(el) {
    var out = {};
    var c = el && el.content ? el.content : {};
    (Array.isArray(c.series) ? c.series : []).forEach(function (s) {
      if (s && s.bindingId) out[s.bindingId] = { where: 'series ' + s.seriesKey, data: s.cachedPoints };
      if (s && s.xSource && s.xSource.bindingId) out[s.xSource.bindingId] = { where: 'série X de ' + s.seriesKey, data: s.cachedPoints };
    });
    (Array.isArray(c.rows) ? c.rows : []).forEach(function (r) {
      Object.keys(r.cells || {}).forEach(function (k) {
        var cell = r.cells[k];
        if (cell && cell.bindingId) out[cell.bindingId] = { where: 'cellule ' + r.rowKey + '/' + k, data: cell.value };
        if(cell&&cell.formula&&cell.formula.sourceBindingId){var id=cell.formula.sourceBindingId,source=(el.bindings||[]).find(function(b){return b.bindingId===id;});out[id]={where:'source de formule '+r.rowKey+'/'+k,data:source&&source.performance};}
      });
    });
    (Array.isArray(c.slices) ? c.slices : []).forEach(function (p) {
      if (p && p.bindingId) out[p.bindingId] = { where: 'part ' + p.sliceKey, data: p.value };
    });
    return out;
  }

  function linkedDataPreserved(before, after) {
    var b = carried(before), a = carried(after);
    var linked = (before.bindings || []).filter(function (x) { return x && x.seriesId; });
    for (var i = 0; i < linked.length; i++) {
      var bd = linked[i];
      var same = (after.bindings || []).filter(function (x) { return x && x.bindingId === bd.bindingId; })[0];
      if (!same || JSON.stringify(same) !== JSON.stringify(bd)) {
        return fail('La donnée reliée « ' + (bd.label || bd.bindingId) + ' » ne peut pas être retirée ni modifiée ici : remplacez la liaison dans le panneau Données.');
      }
      if (!a[bd.bindingId] || JSON.stringify(a[bd.bindingId].data) !== JSON.stringify(b[bd.bindingId] && b[bd.bindingId].data)) {
        return fail('Les valeurs de la donnée reliée « ' + (bd.label || bd.bindingId) + ' » viennent du DataLoader : elles ne sont pas modifiables à la main.');
      }
    }
    return { ok: true };
  }

  /* =============================================================================
     TABLEAUX (§ 6)
     Une sélection de cellules = liste de { row: rowKey | null (en-tête), col: columnKey }.
     ========================================================================== */
  function tableIndex(el) {
    var rows = {}, cols = {};
    el.content.rows.forEach(function (r, i) { rows[r.rowKey] = i; });
    el.content.columns.forEach(function (c, i) { cols[c.columnKey] = i; });
    return { rows: rows, cols: cols };
  }
  /** Rectangle englobant de la sélection (indices ; l'en-tête est la ligne -1). */
  function selectionRect(el, cells) {
    var ix = tableIndex(el);
    var r0 = Infinity, r1 = -Infinity, c0 = Infinity, c1 = -Infinity;
    var spans = DM.workspace.tables ? DM.workspace.tables.mergeMap(el.content).origins : {};
    cells.forEach(function (ref) {
      var r = ref.row === null ? -1 : ix.rows[ref.row], c = ix.cols[ref.col];
      if (r === undefined || c === undefined) return;
      var sp = r >= 0 ? spans[r + '|' + c] : null;
      r0 = Math.min(r0, r); c0 = Math.min(c0, c);
      r1 = Math.max(r1, r + (sp ? sp.rowSpan - 1 : 0)); c1 = Math.max(c1, c + (sp ? sp.colSpan - 1 : 0));
    });
    return r0 === Infinity ? null : { r0: r0, r1: r1, c0: c0, c1: c1 };
  }
  /** Cellules dessinées d'un rectangle (sans les cellules couvertes par une fusion). */
  function rectCells(el, rect) {
    var covered = DM.workspace.tables ? DM.workspace.tables.mergeMap(el.content).covered : {};
    var out = [];
    for (var r = rect.r0; r <= rect.r1; r++) {
      for (var c = rect.c0; c <= rect.c1; c++) {
        if (r >= 0 && covered[r + '|' + c]) continue;
        out.push({ row: r < 0 ? null : el.content.rows[r].rowKey, col: el.content.columns[c].columnKey, r: r, c: c });
      }
    }
    return out;
  }
  function checkCells(el, cells) {
    if (el.kind !== 'table') return 'Réglage réservé aux tableaux.';
    if (!Array.isArray(cells) || !cells.length) return 'Sélectionnez au moins une cellule dans la grille.';
    var ix = tableIndex(el);
    for (var i = 0; i < cells.length; i++) {
      if (ix.cols[cells[i].col] === undefined || (cells[i].row !== null && ix.rows[cells[i].row] === undefined)) return 'Cellule inconnue : la grille a changé, sélectionnez à nouveau.';
    }
    if (cells.some(function (c) { return c.row === null; }) && el.style.showHeader === false) return 'La ligne d\'en-tête est masquée.';
    return null;
  }
  /** Copie de style où fn(styleCellule) est appliquée à chaque cellule ; nettoie les objets vides. */
  function withCellStyles(el, cells, fn) {
    var st = U.clone(el.style);
    var body = obj(st.cellStyles) ? st.cellStyles : {};
    var head = obj(st.headerCellStyles) ? st.headerCellStyles : {};
    cells.forEach(function (ref) {
      if (ref.row === null) {
        var hs = obj(head[ref.col]) ? head[ref.col] : {};
        fn(hs, ref);
        if (isEmpty(hs)) delete head[ref.col]; else head[ref.col] = hs;
      } else {
        var row = obj(body[ref.row]) ? body[ref.row] : {};
        var cs = obj(row[ref.col]) ? row[ref.col] : {};
        fn(cs, ref);
        if (isEmpty(cs)) delete row[ref.col]; else row[ref.col] = cs;
        if (isEmpty(row)) delete body[ref.row]; else body[ref.row] = row;
      }
    });
    if (isEmpty(body)) delete st.cellStyles; else st.cellStyles = body;
    if (isEmpty(head)) delete st.headerCellStyles; else st.headerCellStyles = head;
    return st;
  }

  var CELL_PROPS = {
    background: function (v) { return v === null || HEX.test(v); },
    color: function (v) { return v === null || HEX.test(v); },
    bold: function (v) { return v === null || typeof v === 'boolean'; },
    italic: function (v) { return v === null || typeof v === 'boolean'; },
    underline: function (v) { return v === null || typeof v === 'boolean'; },
    fontSizePt: function (v) { return v === null || (num(v) && v >= C.LIMITS.fontSizePtMin && v <= C.LIMITS.fontSizePtMax); },
    align: function (v) { return v === null || P2.CELL_ALIGNS.indexOf(v) !== -1; },
    verticalAlign: function (v) { return v === null || C.VERTICAL_ALIGNS.indexOf(v) !== -1; },
    fontFamily: function (v) { return v === null || (typeof v === 'string' && FONT_NAME.test(v)); },   // contrat v1.3
    highlightColor: function (v) { return v === null || HEX.test(v); }   // P10-17 : surlignage du TEXTE de la cellule (jamais le fond)
  };
  var FONT_NAME = /^[^"\\<>{};]{1,64}$/;   // même règle que la police d'un passage de texte (contrats.js, poc2.py)

  /** Propriété d'apparence des cellules sélectionnées ; null = hérite (la clé est retirée). */
  function setCellStyle(el, cells, prop, value) {
    var m = checkCells(el, cells);
    if (m) return fail(m);
    if (!CELL_PROPS[prop]) return fail('Réglage de cellule inconnu : ' + prop + '.');
    if (!CELL_PROPS[prop](value)) return fail('Valeur refusée pour ce réglage.');
    return ok('style', withCellStyles(el, cells, function (cs) {
      if (value === null) delete cs[prop]; else cs[prop] = value;
    }));
  }

  /**
   * Bordures des cellules sélectionnées. mode : all | outline | inner | top | bottom | left | right
   * (côtés concernés du rectangle sélectionné), none (aucun trait, explicite), inherit (retour au tableau).
   */
  function setCellBorders(el, cells, mode, side, restyle) {
    var m = checkCells(el, cells);
    if (m) return fail(m);
    if (restyle) {
      if (!side || !Object.keys(side).length || Object.keys(side).some(function (k) { return ['widthPt', 'dash', 'color'].indexOf(k) === -1; }) ||
          ('widthPt' in side && (!num(side.widthPt) || side.widthPt < 0 || side.widthPt > P2.LIMITS.borderWidthPtMax)) ||
          ('dash' in side && P2.BORDER_DASHES.indexOf(side.dash) === -1) || ('color' in side && side.color !== null && !HEX.test(side.color))) return fail('Trait de bordure invalide.');
    } else if (mode !== 'inherit' && mode !== 'none') {
      if (!side || !num(side.widthPt) || side.widthPt < 0 || side.widthPt > P2.LIMITS.borderWidthPtMax) return fail('Épaisseur attendue de 0 à ' + P2.LIMITS.borderWidthPtMax + ' pt.');
      if (P2.BORDER_DASHES.indexOf(side.dash) === -1) return fail('Style de trait inconnu.');
      if (side.color !== null && !HEX.test(side.color)) return fail('Couleur #RRGGBB attendue.');
    }
    var rect = selectionRect(el, cells);
    var merges = DM.workspace.tables.mergeMap(el.content), spans = merges.origins;
    var ix = tableIndex(el);
    var line = mode === 'none' ? { widthPt: 0, dash: 'solid', color: null } : side ? { widthPt: side.widthPt, dash: side.dash, color: side.color } : null;
    var ALL = ['top', 'right', 'bottom', 'left'], FACING = { top: 'bottom', bottom: 'top', left: 'right', right: 'left' };
    var nRows = el.content.rows.length, nCols = el.content.columns.length, rMin = el.style.showHeader === false ? 0 : -1;
    var painted = {};
    if (restyle) DM.workspace.tables.borderCells(el).forEach(function (it) {
      for (var rr = it.pos.row; rr < it.pos.row + it.pos.rowSpan; rr++) {
        for (var cc = it.pos.col; cc < it.pos.col + it.pos.colSpan; cc++) painted[rr + '|' + cc] = it;
      }
    });
    function box(r, c) {   // cellule dessinée qui couvre (r, c) : { ref, r, c, rEnd, cEnd } (l'en-tête est la ligne -1)
      if (r < rMin || r >= nRows || c < 0 || c >= nCols) return null;
      if (r >= 0 && merges.covered[r + '|' + c]) {
        var key = Object.keys(spans).filter(function (k) {
          var p = k.split('|').map(Number), s = spans[k];
          return r >= p[0] && r < p[0] + s.rowSpan && c >= p[1] && c < p[1] + s.colSpan;
        })[0];
        if (!key) return null;
        var o = key.split('|').map(Number);
        return box(o[0], o[1]);
      }
      var sp = r >= 0 ? spans[r + '|' + c] : null;
      return { ref: { row: r < 0 ? null : el.content.rows[r].rowKey, col: el.content.columns[c].columnKey }, r: r, c: c,
               rEnd: r + (sp ? sp.rowSpan - 1 : 0), cEnd: c + (sp ? sp.colSpan - 1 : 0) };
    }
    // TASK 07 (P13A) : une commande s'applique à des ARÊTES, comme dans Excel. Chaque arête visée reçoit le même trait de
    // ses deux côtés (cellule de la plage ET voisine, même hors de la plage) : sinon l'ancien trait de la voisine restait
    // visible (border-collapse garde le plus épais / le continu / celui du haut-gauche) et « Aucune bordure » ou un trait
    // plus fin, en tirets ou d'une autre couleur était sans effet. Voisine fusionnée qui déborde de l'arête : non modifiée.
    var plan = {};   // clé de cellule → { ref, sides: { côté: trait | null (retiré) } }
    function put(b, sideName, value) {
      var k = b.r + '|' + b.c;
      plan[k] = plan[k] || { ref: b.ref, sides: {} };
      plan[k].sides[sideName] = value;
    }
    cells.forEach(function (ref) {
      var r = ref.row === null ? -1 : ix.rows[ref.row], c = ix.cols[ref.col];
      var me = box(r, c);
      if (!me) return;
      var want = mode === 'inherit' ? ALL : {
        all: ALL, none: ALL,
        outline: [me.r === rect.r0 && 'top', me.cEnd === rect.c1 && 'right', me.rEnd === rect.r1 && 'bottom', me.c === rect.c0 && 'left'],
        inner: [me.rEnd < rect.r1 && 'bottom', me.cEnd < rect.c1 && 'right'],
        top: [me.r === rect.r0 && 'top'], bottom: [me.rEnd === rect.r1 && 'bottom'], left: [me.c === rect.c0 && 'left'], right: [me.cEnd === rect.c1 && 'right'],
        // TASK 08 (comme Excel) : intérieures horizontales ou verticales seules, haut et bas de la plage
        innerH: [me.rEnd < rect.r1 && 'bottom'], innerV: [me.cEnd < rect.c1 && 'right'], topBottom: [me.r === rect.r0 && 'top', me.rEnd === rect.r1 && 'bottom']
      }[mode];
      if (!want) return;
      want.filter(Boolean).forEach(function (s) {
        var value = mode === 'inherit' ? null : line;
        var across = s === 'top' || s === 'bottom'
          ? indices(me.c, me.cEnd).map(function (cc) { return box(s === 'top' ? me.r - 1 : me.rEnd + 1, cc); })
          : indices(me.r, me.rEnd).map(function (rr) { return box(rr, s === 'left' ? me.c - 1 : me.cEnd + 1); });
        if (restyle) {
          var mine = painted[me.r + '|' + me.c], candidates = mine ? [mine.borders[s].stroke] : [];
          across.forEach(function (n) { var other = n && painted[n.r + '|' + n.c]; if (other) {
            if (s === 'top' || s === 'left') candidates.unshift(other.borders[FACING[s]].stroke);
            else candidates.push(other.borders[FACING[s]].stroke);
          } });
          candidates = candidates.filter(function (x) { return x && x.widthPt > 0; });
          if (!candidates.length) return;   // Never recreate an erased/nonexistent edge.
          var ranks = { dotted: 1, dashed: 2, solid: 3 };
          candidates.sort(function (a, b) { return b.widthPt - a.widthPt || ranks[b.dash] - ranks[a.dash]; });
          value = Object.assign({}, candidates[0], side);
        }
        put(me, s, value);
        across.forEach(function (n) {
          if (!n) return;
          var inside = s === 'top' || s === 'bottom' ? n.c >= me.c && n.cEnd <= me.cEnd : n.r >= me.r && n.rEnd <= me.rEnd;
          if (inside) put(n, FACING[s], value);
        });
      });
    });
    var targets = Object.keys(plan).map(function (k) { return plan[k].ref; });
    return ok('style', withCellStyles(el, targets, function (cs, ref) {
      var p = plan[(ref.row === null ? -1 : ix.rows[ref.row]) + '|' + ix.cols[ref.col]];
      var b = obj(cs.borders) ? cs.borders : {};
      Object.keys(p.sides).forEach(function (s) { if (p.sides[s]) b[s] = U.clone(p.sides[s]); else delete b[s]; });
      if (isEmpty(b)) delete cs.borders; else cs.borders = b;
    }));
  }
  function indices(from, to) { var out = []; for (var i = from; i <= to; i++) out.push(i); return out; }

  /* Ruban (intégration étape 5) : tableau ENTIER sélectionné, comme PowerPoint — toutes les cellules dessinées,
     en-tête compris. Gras, italique, souligné et alignements : posés sur chaque cellule. Police, taille, couleur :
     réglage par défaut du tableau ET retrait des surcharges de cellule, pour que l'effet soit visible partout. */
  var TABLE_CELL_PROPS = ['bold', 'italic', 'underline', 'align', 'verticalAlign', 'highlightColor'];   // P10-17 : surlignage posé sur chaque cellule
  var TABLE_DEFAULT_PROPS = { fontFamily: 'fontFamily', fontSizePt: 'fontSizePt', color: 'bodyColor', background: 'bodyBackground' };
  function allCells(el) {
    if (el.kind !== 'table' || !el.content.rows.length && el.style.showHeader === false) return [];
    var rect = { r0: el.style.showHeader === false ? 0 : -1, r1: el.content.rows.length - 1, c0: 0, c1: el.content.columns.length - 1 };
    return rectCells(el, rect).map(function (x) { return { row: x.row, col: x.col }; });
  }
  /** Valeur commune de la propriété propre aux cellules (null si aucune ne la porte), ou 'mixed'. cells : toutes par défaut. */
  function tableCellsState(el, prop, cells) {
    cells = cells || allCells(el);
    if (!cells.length) return null;
    var own = function (ref) {
      var s = ref.row === null ? (el.style.headerCellStyles || {})[ref.col] : ((el.style.cellStyles || {})[ref.row] || {})[ref.col];
      var v = s ? s[prop] : undefined;
      return v === undefined ? null : v;
    };
    var first = own(cells[0]);
    return cells.every(function (c) { return own(c) === first; }) ? first : 'mixed';
  }
  function setTableCells(el, prop, value) {
    if (TABLE_CELL_PROPS.indexOf(prop) === -1) return fail('Réglage de cellule inconnu : ' + prop + '.');
    return setCellStyle(el, allCells(el), prop, value);
  }
  function setTableDefault(el, key, value) {
    if (el.kind !== 'table') return fail('Réglage réservé aux tableaux.');
    var target = TABLE_DEFAULT_PROPS[key];
    if (!target) return fail('Réglage inconnu : ' + key + '.');
    if (key === 'fontSizePt' && !(num(value) && value >= C.LIMITS.fontSizePtMin && value <= C.LIMITS.fontSizePtMax)) return fail('Taille attendue de ' + C.LIMITS.fontSizePtMin + ' à ' + C.LIMITS.fontSizePtMax + ' pt.');
    if (key === 'color' && !HEX.test(value)) return fail('Couleur #RRGGBB attendue.');
    if (key === 'background' && value !== null && !HEX.test(value)) return fail('Couleur #RRGGBB ou aucun remplissage attendu.');
    if (key === 'fontFamily' && (typeof value !== 'string' || !FONT_NAME.test(value))) return fail('Police attendue.');
    var st = U.clone(el.style);
    st[target] = value;
    // surcharges retirées sur toutes les cellules ; P5 (plus d'en-tête) : couleur et fond aussi sur les LIGNES (ancien
    // en-tête et bandes migrés en styles de ligne), sinon le tableau entier ne changerait pas partout
    if (key === 'color' || key === 'background') {
      Object.keys(st.rowStyles || {}).forEach(function (rk) { var rs = st.rowStyles[rk]; if (rs && typeof rs === 'object') { delete rs[key]; if (isEmpty(rs)) delete st.rowStyles[rk]; } });
      if (st.rowStyles && isEmpty(st.rowStyles)) delete st.rowStyles;
    }
    var strip = function (map) {
      Object.keys(map || {}).forEach(function (k) {
        var cs = map[k];
        if (!cs || typeof cs !== 'object') return;
        delete cs[key];
        if (isEmpty(cs)) delete map[k];
      });
    };
    Object.keys(st.cellStyles || {}).forEach(function (rk) { strip(st.cellStyles[rk]); if (isEmpty(st.cellStyles[rk])) delete st.cellStyles[rk]; });
    if (st.cellStyles && isEmpty(st.cellStyles)) delete st.cellStyles;
    return ok('style', st);
  }

  /* Styles de LIGNE entière et alignement par défaut de COLONNE (restaurés dans le ruban, Création de tableau) :
     mêmes champs que l'ancien panneau (rowStyles, columnStyles.align), aucune valeur ni liaison touchée. */
  var ROW_LOOK = ['background', 'color', 'bold'];
  /** Retire fond, couleur et gras des lignes données ; la hauteur (dimension) reste. */
  function clearRowLook(el, rowKeys) {
    if (el.kind !== 'table') return fail('Réglage réservé aux tableaux.');
    if (!Array.isArray(rowKeys) || !rowKeys.length) return fail('Sélectionnez au moins une cellule du corps du tableau.');
    var st = U.clone(el.style), rs = obj(st.rowStyles) ? st.rowStyles : {};
    rowKeys.forEach(function (k) {
      if (!obj(rs[k])) return;
      ROW_LOOK.forEach(function (p) { delete rs[k][p]; });
      if (isEmpty(rs[k])) delete rs[k];
    });
    if (isEmpty(rs)) delete st.rowStyles; else st.rowStyles = rs;
    return ok('style', st);
  }
  /** Alignement par défaut des colonnes (columnStyles.align) ; une cellule qui a son propre alignement le garde (§ 6.3). */
  function setColumnsAlign(el, colKeys, align) {
    if (el.kind !== 'table') return fail('Réglage réservé aux tableaux.');
    if (P2.CELL_ALIGNS.indexOf(align) === -1) return fail('Alignement attendu : left, center ou right.');
    var ix = tableIndex(el);
    if (!Array.isArray(colKeys) || !colKeys.length || colKeys.some(function (k) { return ix.cols[k] === undefined; })) return fail('Sélectionnez au moins une cellule du tableau.');
    var cs = U.clone(obj(el.style.columnStyles) || {});
    colKeys.forEach(function (k) {
      var s = obj(cs[k]) || { align: 'left', widthRatio: null, format: { kind: 'text', decimals: 0, currency: null } };
      s.align = align;
      cs[k] = s;
    });
    return styleWrite(el, 'columnStyles', cs);
  }

  /* Ruban « comme Excel » : plage de cellules choisie sur la slide. Le contrat (§ 6) porte la largeur sur la COLONNE et la
     hauteur sur la LIGNE ; le format des nombres est porté par la colonne et, depuis la v1.5 (proposition), par la cellule
     (cellStyles[r][c].format, prioritaire). */
  var TEXT_FORMAT = { kind: 'text', decimals: 0, currency: null };
  var NUMERIC_KINDS = ['number', 'percent', 'bps', 'currency'];
  var DEFAULT_DECIMALS = { number: 2, percent: 1, bps: 0, currency: 2 };   // D2 : premier passage Texte / Date → numérique
  /** Format effectif d'une cellule du corps : le sien, sinon celui de sa colonne, sinon Texte. */
  function cellFormat(el, rowKey, colKey) {
    var own = ((((el.style || {}).cellStyles || {})[rowKey] || {})[colKey] || {}).format;
    return obj(own) ? own : (((el.style || {}).columnStyles || {})[colKey] || {}).format || TEXT_FORMAT;
  }
  /** Reversible percentage display; metadata belongs to the style, never to data. */
  function togglePercent(el, cells, forceOn) {
    var error = checkCells(el, cells);
    if (error) return fail(error);
    cells = cells.filter(function (c, i) { return c.row !== null && cells.findIndex(function (x) { return x.row === c.row && x.col === c.col; }) === i; });
    if (!cells.length) return fail('Sélectionnez une cellule du tableau.');
    var off = !forceOn && cells.every(function (ref) { return cellFormat(el, ref.row, ref.col).kind === 'percent'; });
    if (off && cells.some(function (ref) { return !((((el.style.cellStyles || {})[ref.row] || {})[ref.col] || {}).percentRestore); })) {
      return fail('Format précédent indisponible pour ce pourcentage existant. Choisissez le format souhaité dans la liste Format de nombre.');
    }
    return ok('style', withCellStyles(el, cells, function (cs, ref) {
      if (off) {
        var old = cs.percentRestore, column = (((el.style.columnStyles || {})[ref.col] || {}).format) || TEXT_FORMAT;
        if (old.source === 'cell' || JSON.stringify(column) !== JSON.stringify(old.format)) cs.format = U.clone(old.format);
        else if (old.source === 'null') cs.format = null;
        else delete cs.format;
        delete cs.percentRestore;
      } else {
        var current = cellFormat(el, ref.row, ref.col);
        if (current.kind !== 'percent' || !cs.percentRestore) {
          cs.percentRestore = { format: U.clone(current), source: obj(cs.format) ? 'cell' : hasKey(cs, 'format') ? 'null' : 'column' };
        }
        var next = nextFormat(current, { kind: 'percent' }); delete next.limit;
        var row=el.content.rows.find(function(r){return r.rowKey===ref.row;}),cell=row&&row.cells[ref.col];
        var binding=cell&&(el.bindings||[]).find(function(b){return b.bindingId===cell.bindingId;});
        if(cell&&(cell.formula||binding&&binding.performance))next.percentBasis='fraction';
        cs.format = next;
      }
    }));
  }
  /**
   * Format f après le patch { kind?, decimals?, decimalsDelta?, currency? } ; null si des décimales visent du Texte ou une
   * Date. D2 : un passage Texte / Date → numérique prend la précision par défaut du format, un format numérique garde la
   * sienne. Devise : EUR par défaut (aucune conversion, seulement l'affichage). limit : borne 0–6 dépassée.
   */
  function nextFormat(f, patch) {
    var was = NUMERIC_KINDS.indexOf(f.kind) !== -1, n = U.clone(f);
    delete n.auto;   // P7-20 (D3) : un format réglé au ruban est un choix explicite : il ne suit plus la saisie
    if (hasKey(patch, 'decimalsDelta') && !was) return null;
    if (hasKey(patch, 'kind')) n.kind = patch.kind;
    if(n.kind!=='percent')delete n.percentBasis;
    // P12-27 : l'unité d'affichage (k, M, Md) n'existe que pour Nombre et Devise ; un autre format l'abandonne, la valeur est intacte
    if (hasKey(patch, 'displayUnit')) {
      var unit = patch.displayUnit !== null && patch.displayUnit !== 'x1';
      // un « ×1 » accompagnant un changement de format n'a rien à retirer : il ne doit pas faire échouer le changement
      if (n.kind !== 'number' && n.kind !== 'currency') { if (unit || !hasKey(patch, 'kind')) return null; }
      else if (unit) n.displayUnit = patch.displayUnit; else delete n.displayUnit;
    }
    if (n.kind !== 'number' && n.kind !== 'currency') delete n.displayUnit;
    if (hasKey(patch, 'currency')) n.currency = patch.currency;
    else if (n.kind === 'currency' && !n.currency) n.currency = 'EUR';
    var d = hasKey(patch, 'decimals') ? patch.decimals : hasKey(patch, 'decimalsDelta') ? f.decimals + patch.decimalsDelta
      : !was && NUMERIC_KINDS.indexOf(n.kind) !== -1 ? DEFAULT_DECIMALS[n.kind] : f.decimals;
    n.decimals = Math.max(0, Math.min(P2.LIMITS.decimalsMax, d | 0));
    n.limit = d < 0 || d > P2.LIMITS.decimalsMax;
    return n;
  }
  var UNIT_UNAVAILABLE = 'L’unité d’affichage (×1, k, M, Md) ne s’applique qu’aux formats Nombre et Devise : Texte, Pourcentage, Points de base et Date n’en ont pas. Choisissez des cellules numériques.';
  function numberLike(kind) { return kind === 'number' || kind === 'currency'; }
  function checkFormatPatch(patch) {
    if (hasKey(patch, 'kind') && C.FORMAT_KINDS.indexOf(patch.kind) === -1) return 'Format inconnu : ' + patch.kind + '.';
    if (hasKey(patch, 'currency') && patch.currency !== null && !/^[A-Z]{3}$/.test(patch.currency)) return 'Code de devise attendu (ex. EUR).';
    if (hasKey(patch, 'displayUnit') && patch.displayUnit !== null && patch.displayUnit !== 'x1' && C.DISPLAY_UNITS.indexOf(patch.displayUnit) === -1) return 'Unité d’affichage attendue : x1, k, M ou Md.';
    // P12-27-C1 : format incompatible ET unité demandés ensemble = commande contradictoire, refusée avant toute écriture
    if (hasKey(patch, 'kind') && !numberLike(patch.kind) && hasKey(patch, 'displayUnit') && patch.displayUnit !== null && patch.displayUnit !== 'x1') return UNIT_UNAVAILABLE;
    return null;
  }
  /** Format d'affichage des colonnes : patch { kind?, decimals?, decimalsDelta?, currency? } ; les valeurs ne changent pas. */
  function setColumnsFormat(el, colKeys, patch) {
    if (el.kind !== 'table') return fail('Réglage réservé aux tableaux.');
    var ix = tableIndex(el);
    if (!Array.isArray(colKeys) || !colKeys.length || colKeys.some(function (k) { return ix.cols[k] === undefined; })) return fail('Sélectionnez au moins une cellule du tableau.');
    if (checkFormatPatch(patch)) return fail(checkFormatPatch(patch));
    var cs = U.clone(obj(el.style.columnStyles) || {}), limit = false, compatible = false;
    colKeys.filter(function (k, i) { return colKeys.indexOf(k) === i; }).forEach(function (k) {
      var s = obj(cs[k]) || { align: 'left', widthRatio: null, format: U.clone(TEXT_FORMAT) };
      var f = nextFormat(obj(s.format) ? s.format : TEXT_FORMAT, patch);
      if (!f) return;
      compatible = true;
      if (f.limit) limit = true;
      delete f.limit;
      s.format = f;
      cs[k] = s;
    });
    if (hasKey(patch, 'decimalsDelta') && !compatible) return fail('Les formats Texte et Date ne se règlent pas en décimales. Choisissez une colonne numérique.');
    if (hasKey(patch, 'displayUnit') && !hasKey(patch, 'kind') && !compatible) return fail(UNIT_UNAVAILABLE);
    if (limit && hasKey(patch, 'decimalsDelta') && JSON.stringify(cs) === JSON.stringify(el.style.columnStyles)) return fail('Limite atteinte : de 0 à ' + P2.LIMITS.decimalsMax + ' décimales.');
    return styleWrite(el, 'columnStyles', cs);
  }
  /**
   * Groupe Nombre du ruban : colKeys = colonnes ENTIÈRES (columnStyles ; les formats propres de leurs cellules sont
   * remplacés, ou décalés pour les décimales), cells = cellules du corps visées seules (cellStyles[r][c].format, à partir
   * de leur format effectif). Aucune autre cellule ne change ; les valeurs non plus (style seul).
   */
  function setNumberFormat(el, colKeys, cells, patch) {
    if (el.kind !== 'table') return fail('Réglage réservé aux tableaux.');
    var ix = tableIndex(el);
    cells = (cells || []).filter(function (c) { return c.row !== null && colKeys.indexOf(c.col) === -1; });
    if (!colKeys.length && !cells.length) return fail('Sélectionnez des cellules du corps du tableau.');
    if (colKeys.some(function (k) { return ix.cols[k] === undefined; }) || cells.some(function (c) { return ix.cols[c.col] === undefined || ix.rows[c.row] === undefined; })) {
      return fail('Cellule inconnue : la grille a changé, sélectionnez à nouveau.');
    }
    if (checkFormatPatch(patch)) return fail(checkFormatPatch(patch));
    var st = U.clone(el.style), limit = false, compatible = false;
    var apply = function (f) {
      var n = nextFormat(f, patch);
      if (!n) return null;
      compatible = true;
      if (n.limit) limit = true;
      delete n.limit;
      return n;
    };
    if (colKeys.length) {
      var relative = (hasKey(patch, 'decimalsDelta') || hasKey(patch, 'displayUnit')) && !hasKey(patch, 'kind');   // P12-27 : l'unité, comme les décimales, se superpose aux formats propres des cellules
      var col = setColumnsFormat(el, colKeys, patch);
      if (!col.ok && !relative) return col;
      if (col.ok) { st.columnStyles = col.path === 'style' ? col.value.columnStyles : col.value; compatible = true; }
      else if (/Limite/.test(col.message)) limit = true;
      Object.keys(st.cellStyles || {}).forEach(function (rk) {
        colKeys.forEach(function (k) {
          var own = st.cellStyles[rk][k];
          if (!own || !obj(own.format)) return;
          if (hasKey(patch, 'kind') && patch.kind !== 'percent') delete own.percentRestore;
          // P12-27-C2 : Nombre <-> Devise garde les réglages propres (unité, décimales) non demandés ; tout autre
          // changement de format remplace le format propre, comme avant
          var kept = relative || hasKey(patch, 'kind') && numberLike(patch.kind) && numberLike(own.format.kind);
          var n = kept ? apply(own.format) : null;
          if (n) own.format = n; else if (!relative) delete own.format;
        });
      });
    }
    var withCells = { style: st };
    st = withCellStyles(withCells, cells, function (cs, ref) {
      if (hasKey(patch, 'kind') && patch.kind !== 'percent') delete cs.percentRestore;
      var n = apply(cellFormat(el, ref.row, ref.col));
      if (n) cs.format = n;
    });
    el.content.rows.forEach(function(row){el.content.columns.forEach(function(col){
      if(colKeys.indexOf(col.columnKey)<0&&!cells.some(function(ref){return ref.row===row.rowKey&&ref.col===col.columnKey;}))return;
      var cell=row.cells[col.columnKey],binding=cell&&(el.bindings||[]).find(function(b){return b.bindingId===cell.bindingId;});
      if(!cell||!cell.formula&&!(binding&&binding.performance))return;
      var own=(((st.cellStyles||{})[row.rowKey]||{})[col.columnKey]||{}).format;
      var format=obj(own)||((st.columnStyles||{})[col.columnKey]||{}).format;
      if(!format||format.kind!=='percent')return;
      st.cellStyles=st.cellStyles||{};var rs=st.cellStyles[row.rowKey]=st.cellStyles[row.rowKey]||{},cs=rs[col.columnKey]=rs[col.columnKey]||{};
      cs.format=U.clone(format);cs.format.percentBasis='fraction';
    });});
    var empty = function (m) { Object.keys(m || {}).forEach(function (rk) { Object.keys(m[rk]).forEach(function (k) { if (isEmpty(m[rk][k])) delete m[rk][k]; }); if (isEmpty(m[rk])) delete m[rk]; }); };
    empty(st.cellStyles);
    if (st.cellStyles && isEmpty(st.cellStyles)) delete st.cellStyles;
    if (hasKey(patch, 'decimalsDelta') && !compatible) return fail('Les formats Texte et Date ne se règlent pas en décimales. Choisissez des cellules numériques.');
    if (hasKey(patch, 'displayUnit') && !hasKey(patch, 'kind') && !compatible) return fail(UNIT_UNAVAILABLE);
    if (limit && hasKey(patch, 'decimalsDelta') && JSON.stringify(st) === JSON.stringify(el.style)) return fail('Limite atteinte : de 0 à ' + P2.LIMITS.decimalsMax + ' décimales.');
    return ok('style', st);
  }
  /** Même largeur relative (0–1, null = automatique) pour les colonnes données ; le total reste ≤ 100 %. */
  function setColumnsWidth(el, colKeys, ratio) {
    if (el.kind !== 'table') return fail('Réglage réservé aux tableaux.');
    if (ratio !== null && !(num(ratio) && ratio > 0 && ratio <= 1)) return fail('Largeur attendue entre 1 et 100 %.');
    var ix = tableIndex(el);
    if (!Array.isArray(colKeys) || !colKeys.length || colKeys.some(function (k) { return ix.cols[k] === undefined; })) return fail('Sélectionnez au moins une cellule du tableau.');
    var cs = U.clone(obj(el.style.columnStyles) || {}), fixed = 0, autos = 0;
    el.content.columns.forEach(function (c) {
      var mine = colKeys.indexOf(c.columnKey) !== -1, w = mine ? ratio : (obj(cs[c.columnKey]) || {}).widthRatio;
      if (num(w)) fixed += w; else autos += 1;
    });
    if (fixed > 1 - autos * 0.05 + 1e-9) return fail('Total des largeurs fixées : ' + Math.round(fixed * 1000) / 10 + ' % (maximum ' + Math.round((1 - autos * 0.05) * 1000) / 10 + ' %, chaque colonne automatique garde au moins 5 %).');
    colKeys.forEach(function (k) {
      var s = obj(cs[k]) || { align: 'left', widthRatio: null, format: { kind: 'text', decimals: 0, currency: null } };
      s.widthRatio = ratio;
      cs[k] = s;
    });
    return styleWrite(el, 'columnStyles', cs);
  }
  /** Suppr sur une plage : valeurs des cellules NON reliées vidées ; { ok, changes:[{path,value}], protectedCount }. */
  /** Move whole cells atomically within one table; an outside occupied target cancels everything. */
  function moveCells(el, cells, dr, dc) {
    var error = checkCells(el, cells);
    if (error) return fail(error);
    if (!Number.isInteger(dr) || !Number.isInteger(dc)) return fail('Déplacement invalide.');
    var ix = tableIndex(el), selected = {}, transfers = [], next = U.clone(el);
    cells.forEach(function (ref) { selected[ref.row + '|' + ref.col] = true; });
    var merges = DM.workspace.tables.mergeMap(el.content);
    for (var i = 0; i < cells.length; i++) {
      var ref = cells[i], r = ix.rows[ref.row], c = ix.cols[ref.col], rr = r + dr, cc = c + dc;
      if (ref.row === null || rr < 0 || cc < 0 || rr >= el.content.rows.length || cc >= el.content.columns.length) return fail('Destination hors du tableau.');
      if (merges.covered[r + '|' + c] || merges.origins[r + '|' + c] || merges.covered[rr + '|' + cc] || merges.origins[rr + '|' + cc]) return fail('Déplacement refusé sur une cellule fusionnée : aucune donnée modifiée.');
      var dest = { row: el.content.rows[rr].rowKey, col: el.content.columns[cc].columnKey }, target = el.content.rows[rr].cells[dest.col];
      if (!selected[dest.row + '|' + dest.col] && (target.bindingId || (target.value !== null && target.value !== '') || Object.keys(target).some(function (key) { return key !== 'value' && key !== 'bindingId'; }))) return fail('Destination occupée');
      if (effectiveCellStyle(el, ref, 'background') === null && effectiveCellStyle(el, dest, 'background') !== null) return fail('Déplacement refusé : le fond transparent ne peut pas être conservé à cette destination.');
      var style = U.clone(((el.style.cellStyles || {})[ref.row] || {})[ref.col] || {});
      ['bold', 'italic', 'underline', 'fontSizePt', 'fontFamily', 'align', 'color', 'background'].forEach(function (key) {
        var value = effectiveCellStyle(el, ref, key);
        if (value !== null && value !== undefined) style[key] = U.clone(value);
      });
      style.format = U.clone(cellFormat(el, ref.row, ref.col));
      transfers.push({ from: ref, to: dest, r: rr, c: cc, cell: U.clone(el.content.rows[r].cells[ref.col]), style: style });
    }
    next.style.cellStyles = next.style.cellStyles || {};
    transfers.forEach(function (t) {
      next.content.rows[ix.rows[t.from.row]].cells[t.from.col] = { value: null, bindingId: null };
      var row = next.style.cellStyles[t.from.row];
      if (row) { delete row[t.from.col]; if (!Object.keys(row).length) delete next.style.cellStyles[t.from.row]; }
    });
    transfers.forEach(function (t) {
      next.content.rows[t.r].cells[t.to.col] = t.cell;
      (next.style.cellStyles[t.to.row] = next.style.cellStyles[t.to.row] || {})[t.to.col] = t.style;
    });
    if(DM.calculationModel && DM.calculationModel.enabled()){
      var offset=el.style.showHeader!==false?1:0;
      function relocate(ref){var moved=transfers.find(function(t){return ix.rows[t.from.row]+offset===ref.row&&ix.cols[t.from.col]===ref.col;});return moved?{row:moved.r+offset,col:ix.cols[moved.to.col]}:ref;}
      relocate.range=function(first,last){
        var count=(Math.abs(first.row-last.row)+1)*(Math.abs(first.col-last.col)+1);if(count>1024)return null;
        var points=[],seen=new Set();
        for(var r=Math.min(first.row,last.row);r<=Math.max(first.row,last.row);r++)for(var c=Math.min(first.col,last.col);c<=Math.max(first.col,last.col);c++){
          var p=relocate({row:r,col:c});points.push(p);seen.add(p.row+'|'+p.col);
        }
        var rs=points.map(function(p){return p.row;}),cs=points.map(function(p){return p.col;}),r0=Math.min.apply(null,rs),r1=Math.max.apply(null,rs),c0=Math.min.apply(null,cs),c1=Math.max.apply(null,cs);
        if(seen.size!==count||(r1-r0+1)*(c1-c0+1)!==count)return null;
        return {first:{row:first.row<=last.row?r0:r1,col:first.col<=last.col?c0:c1},last:{row:first.row<=last.row?r1:r0,col:first.col<=last.col?c1:c0}};
      };
      next.content.rows.forEach(function(row){Object.keys(row.cells).forEach(function(key){var cell=row.cells[key];if(!cell.formula)return;
        cell.formula.expr=DM.calculationModel.rewrite(cell.formula.expr,relocate);
      });});
    }
    return { ok: true, element: next, cells: transfers.map(function (t) { return { r: t.r, c: t.c }; }) };
  }

  function clearCellValues(el, cells) {
    var m = checkCells(el, cells);
    if (m) return fail(m);
    var linked = {}, changes = [], protectedCount = 0;
    (el.bindings || []).forEach(function (b) { if (b.seriesId) linked[b.bindingId] = true; });
    cells.forEach(function (ref) {
      if (ref.row === null) {
        var col = el.content.columns[tableIndex(el).cols[ref.col]];
        if (col.header !== '' && col.header !== null) changes.push({ path: 'content.columns.@' + ref.col + '.header', value: '' });
        return;
      }
      var cell = el.content.rows[tableIndex(el).rows[ref.row]].cells[ref.col];
      if (!cell) return;
      if (cell.bindingId && linked[cell.bindingId]) { protectedCount += 1; return; }
      if (!cell.formula && (cell.value === '' || cell.value === null)) return;
      changes.push({ path: 'content.rows.@' + ref.row + '.cells.' + ref.col, value: { value: '', bindingId: cell.bindingId } });
    });
    return { ok: true, changes: changes, protectedCount: protectedCount };
  }

  function clearCellStyles(el, cells) {
    var m = checkCells(el, cells);
    if (m) return fail(m);
    return ok('style', withCellStyles(el, cells, function (cs) { Object.keys(cs).forEach(function (k) { delete cs[k]; }); }));
  }

  var ROW_PROPS = {
    background: CELL_PROPS.background, color: CELL_PROPS.color, bold: CELL_PROPS.bold,
    heightPt: function (v) { return v === null || (num(v) && v >= P2.LIMITS.rowHeightPtMin && v <= P2.LIMITS.rowHeightPtMax); }
  };
  /** Style des lignes (corps) : rowStyles[rowKey].prop ; null = hérite. */
  function setRowStyle(el, rowKeys, prop, value) {
    if (el.kind !== 'table') return fail('Réglage réservé aux tableaux.');
    if (!Array.isArray(rowKeys) || !rowKeys.length) return fail('Sélectionnez au moins une cellule du corps du tableau.');
    if (!ROW_PROPS[prop]) return fail('Réglage de ligne inconnu : ' + prop + '.');
    if (!ROW_PROPS[prop](value)) {
      return fail(prop === 'heightPt' ? 'Hauteur attendue de ' + P2.LIMITS.rowHeightPtMin + ' à ' + P2.LIMITS.rowHeightPtMax + ' pt.' : 'Valeur refusée pour ce réglage.');
    }
    var ix = tableIndex(el);
    if (rowKeys.some(function (k) { return ix.rows[k] === undefined; })) return fail('Ligne inconnue : sélectionnez à nouveau.');
    var st = U.clone(el.style);
    var rs = obj(st.rowStyles) ? st.rowStyles : {};
    rowKeys.forEach(function (k) {
      var r = obj(rs[k]) ? rs[k] : {};
      if (value === null) delete r[prop]; else r[prop] = value;
      if (isEmpty(r)) delete rs[k]; else rs[k] = r;
    });
    if (isEmpty(rs)) delete st.rowStyles; else st.rowStyles = rs;
    return ok('style', st);
  }

  var DEFAULT_BORDER = { widthPt: 0.75, dash: 'solid', inner: 'horizontal', outer: false };
  /** Bordures du tableau (style.border) ; prop null = retour au rendu d'origine (clé retirée). */
  function setTableBorder(el, prop, value) {
    if (el.kind !== 'table') return fail('Réglage réservé aux tableaux.');
    if (prop === null) return styleWrite(el, 'border', undefined);
    var checks = {
      widthPt: function (v) { return num(v) && v >= 0 && v <= P2.LIMITS.borderWidthPtMax; },
      dash: function (v) { return P2.BORDER_DASHES.indexOf(v) !== -1; },
      inner: function (v) { return P2.BORDER_INNER.indexOf(v) !== -1; },
      outer: function (v) { return typeof v === 'boolean'; }
    };
    if (!checks[prop]) return fail('Réglage de bordure inconnu : ' + prop + '.');
    if (!checks[prop](value)) return fail(prop === 'widthPt' ? 'Épaisseur attendue de 0 à ' + P2.LIMITS.borderWidthPtMax + ' pt.' : 'Valeur refusée.');
    var b = U.clone(obj(el.style.border) || DEFAULT_BORDER);
    b[prop] = value;
    return styleWrite(el, 'border', b);
  }

  function setHeaderBold(el, value) {
    if (el.kind !== 'table') return fail('Réglage réservé aux tableaux.');
    if (typeof value !== 'boolean') return fail('Valeur booléenne attendue.');
    return styleWrite(el, 'headerBold', value);
  }

  /** Fusion des cellules sélectionnées (corps du tableau seulement, § 6.3). */
  function mergeCells(el, cells) {
    var m = checkCells(el, cells);
    if (m) return fail(m);
    if (cells.some(function (c) { return c.row === null; })) return fail('Les cellules de l\'en-tête ne se fusionnent pas.');
    var rect = selectionRect(el, cells);
    if (rect.r0 === rect.r1 && rect.c0 === rect.c1) return fail('Sélectionnez au moins deux cellules voisines (Maj + clic) à fusionner.');
    var merges = Array.isArray(el.content.merges) ? el.content.merges : [];
    var ix = tableIndex(el);
    var cut = merges.some(function (mg) {
      var r = ix.rows[mg.rowKey], c = ix.cols[mg.columnKey];
      return !(r + mg.rowSpan - 1 < rect.r0 || r > rect.r1 || c + mg.colSpan - 1 < rect.c0 || c > rect.c1);
    });
    if (cut) return fail('La sélection touche une fusion existante : annulez-la d\'abord.');
    // Préparer et vérifier toute la plage AVANT de construire le remplacement.
    // § 6.3 interdit une liaison sur une cellule couverte : refus pour toute liaison reliée ou portant une donnée ;
    // seule une liaison vraiment libre d'une cellule vide est retirée (option B, voir plus bas).
    var selected = {}, filled = [], bound = [];
    cells.forEach(function (ref) { selected[ix.rows[ref.row] + '|' + ix.cols[ref.col]] = true; });
    for (var r = rect.r0; r <= rect.r1; r++) {
      for (var c = rect.c0; c <= rect.c1; c++) {
        if (!selected[r + '|' + c]) return fail('Fusion impossible : sélectionnez une plage rectangulaire complète.');
        var row = el.content.rows[r], key = el.content.columns[c].columnKey;
        var cell = row.cells[key];
        if (!cell) continue;
        var ref = { row: row.rowKey, col: key };
        if (cell.formula || cell.value !== '' && cell.value !== null && cell.value !== undefined) filled.push(ref);
        if (cell.bindingId) bound.push(ref);
      }
    }
    var originRow = el.content.rows[rect.r0].rowKey, originCol = el.content.columns[rect.c0].columnKey;
    var source = filled.length === 1 ? filled[0] : null;
    var moving = source && (source.row !== originRow || source.col !== originCol);
    var covering = bound.filter(function (ref) {
      // La liaison de la valeur source sera remappée avec sa cellule, jamais recréée.
      if (moving) return ref.row !== source.row || ref.col !== source.col;
      return ref.row !== originRow || ref.col !== originCol;
    });
    // Intégration phase 3, option B (décision, 27/10/2026) : une cellule VIDE dont la liaison est vraiment
    // LIBRE (ni série ni univers, aucune autre clé renseignée, une seule référence) peut être couverte ; cette liaison
    // est alors retirée (§ 6.3 : cellule couverte sans binding). Toute autre liaison reste un refus, comme TASK 04.
    var dropIds = [];
    var blocked = covering.filter(function (ref) {
      var cell = el.content.rows[ix.rows[ref.row]].cells[ref.col];
      if (freeBinding(el, cell.bindingId) && (cell.value === '' || cell.value === null || cell.value === undefined)) {
        dropIds.push(cell.bindingId);
        return false;
      }
      return true;
    }).map(function (ref) { return ref.row + '/' + ref.col; });
    if (blocked.length) return fail('Fusion impossible : la sélection contient une liaison, reliée ou non, qui ne peut pas être conservée à sa place (' + blocked.join(', ') + '). Aucune liaison ni valeur n\'a été modifiée.');
    if (filled.length > 1) return fail('Fusion impossible : plusieurs cellules contiennent une valeur, même si elles sont identiques. Aucune valeur n\'a été modifiée.');
    var next = U.clone(el);
    if (moving) {
      // Arbitrage TASK 04 : reprendre le style et le format de la source.
      // Le contrat n'autorise le format qu'à la COLONNE : s'il diffère, refus
      // plutôt que de modifier aussi les cellules hors de la sélection.
      var colStyles = el.style.columnStyles || {};
      var srcFormat = (colStyles[source.col] || {}).format || { kind: 'text' };
      var dstFormat = (colStyles[originCol] || {}).format || { kind: 'text' };
      var formatKey = function (f) { return [f.kind, typeof f.decimals === 'number' ? f.decimals : 2, f.currency || null]; };
      if (JSON.stringify(formatKey(srcFormat)) !== JSON.stringify(formatKey(dstFormat))) {
        return fail('Fusion impossible : le format de la cellule source diffère du format de la colonne de destination. Le contrat ne permet pas de le conserver pour cette seule cellule ; aucune donnée n\'a été modifiée.');
      }
      var sourceRow = ix.rows[source.row];
      var originCell = next.content.rows[rect.r0].cells[originCol];
      next.content.rows[rect.r0].cells[originCol] = next.content.rows[sourceRow].cells[source.col];
      next.content.rows[sourceRow].cells[source.col] = originCell;
      // Conserver aussi la cellule vide d'origine ("" / null), sans fabriquer de valeur.
      var styles = next.style.cellStyles = next.style.cellStyles || {};
      styles[originRow] = styles[originRow] || {};
      var sourceStyle = U.clone(((el.style.cellStyles || {})[source.row] || {})[source.col] || {});
      styles[originRow][originCol] = sourceStyle;
      var destination = { row: originRow, col: originCol };
      var keys = ['bold', 'italic', 'underline', 'fontSizePt', 'fontFamily', 'align', 'color', 'background'];
      for (var i = 0; i < keys.length; i++) {
        var key = keys[i], value = effectiveCellStyle(el, source, key);
        if (value === effectiveCellStyle(next, destination, key)) continue;
        // null signifie « hérite » : impossible de neutraliser ainsi un fond de ligne.
        if (value === null || value === undefined) return fail('Fusion impossible : le style hérité de la cellule source ne peut pas être conservé à destination. Aucune donnée n\'a été modifiée.');
        sourceStyle[key] = U.clone(value);
      }
      if (isEmpty(sourceStyle)) delete styles[originRow][originCol];
      if (isEmpty(styles[originRow])) delete styles[originRow];
      if (isEmpty(styles)) delete next.style.cellStyles;
    }
    if (dropIds.length) {   // option B : retrait propre des liaisons libres couvertes (après l'échange éventuel)
      for (var dr = rect.r0; dr <= rect.r1; dr++) {
        for (var dc = rect.c0; dc <= rect.c1; dc++) {
          if (dr === rect.r0 && dc === rect.c0) continue;
          var covered = next.content.rows[dr].cells[next.content.columns[dc].columnKey];
          if (covered && dropIds.indexOf(covered.bindingId) !== -1) covered.bindingId = null;
        }
      }
      next.bindings = next.bindings.filter(function (b) { return dropIds.indexOf(b.bindingId) === -1; });
      if (dropIds.some(function (id) { return countBindingRefs(next.content, id) > 0; })) {
        return fail('Fusion impossible : une liaison libre est encore référencée hors des cellules couvertes. Aucune donnée n\'a été modifiée.');
      }
    }
    next.content.merges = merges.concat([{
      rowKey: next.content.rows[rect.r0].rowKey, columnKey: next.content.columns[rect.c0].columnKey,
      rowSpan: rect.r1 - rect.r0 + 1, colSpan: rect.c1 - rect.c0 + 1
    }]);
    return replaceWith(next);
  }

  /** Nombre de références à `bindingId` dans un contenu (cellules, séries, parts…). */
  function countBindingRefs(node, bindingId) {
    if (Array.isArray(node)) return node.reduce(function (s, x) { return s + countBindingRefs(x, bindingId); }, 0);
    if (!node || typeof node !== 'object') return 0;
    return Object.keys(node).reduce(function (s, k) {
      return s + (k === 'bindingId' ? (node[k] === bindingId ? 1 : 0) : countBindingRefs(node[k], bindingId));
    }, 0);
  }

  /** Liaison vraiment libre : ni série ni univers, aucune autre clé renseignée, référencée une seule fois. */
  function freeBinding(el, bindingId) {
    if (!bindingId) return false;
    var b = (el.bindings || []).filter(function (x) { return x && x.bindingId === bindingId; });
    if (b.length !== 1 || countBindingRefs(el.content, bindingId) !== 1) return false;
    b = b[0];
    if (b.seriesId !== null && b.seriesId !== undefined) return false;
    if (b.universeId !== null && b.universeId !== undefined) return false;
    return Object.keys(b).every(function (k) {
      return ['bindingId', 'role', 'label', 'seriesId', 'universeId'].indexOf(k) !== -1 || b[k] === null || b[k] === undefined;
    });
  }

  /** Annule les fusions touchées par la sélection ; les cellules libérées redeviennent reliables si l'origine l'était. */
  function unmergeCells(el, cells) {
    var m = checkCells(el, cells);
    if (m) return fail(m);
    var merges = Array.isArray(el.content.merges) ? el.content.merges : [];
    if (!merges.length) return fail('Ce tableau n\'a pas de cellules fusionnées.');
    var rect = selectionRect(el, cells);
    var ix = tableIndex(el);
    var next = U.clone(el), kept = [], undone = 0;
    merges.forEach(function (mg) {
      var r0 = ix.rows[mg.rowKey], c0 = ix.cols[mg.columnKey];
      var touched = !(r0 + mg.rowSpan - 1 < rect.r0 || r0 > rect.r1 || c0 + mg.colSpan - 1 < rect.c0 || c0 > rect.c1);
      if (!touched) { kept.push(mg); return; }
      undone += 1;
      var origin = next.content.rows[r0].cells[mg.columnKey];
      for (var r = r0; r < r0 + mg.rowSpan; r++) {
        for (var c = c0; c < c0 + mg.colSpan; c++) {
          if (r === r0 && c === c0) continue;
          var row = next.content.rows[r], col = next.content.columns[c];
          var cell = row.cells[col.columnKey];
          if (!cell || cell.bindingId || !(origin && origin.bindingId)) continue;
          var b = { bindingId: U.createId('binding'), role: 'cell', label: 'Ligne ' + (r + 1) + ' — ' + col.header, seriesId: null, universeId: null };
          next.bindings.push(b);
          cell.bindingId = b.bindingId;
        }
      }
    });
    if (!undone) return fail('La sélection ne contient aucune cellule fusionnée.');
    next.content.merges = kept;
    return replaceWith(next);
  }

  /* =============================================================================
     GRAPHIQUES (§ 7)
     ========================================================================== */
  var XY_TYPES = ['line', 'column', 'bar', 'area'];
  function seriesStyleWrite(el, key, fn) {
    var ss = obj(el.style.seriesStyles);
    if (!ss || !obj(ss[key])) return fail('Série inconnue : ' + key + '.');
    var copy = U.clone(ss[key]);
    var msg = fn(copy);
    if (msg) return fail(msg);
    return ok('style.seriesStyles.' + key, copy);
  }
  function secondaryKeys(el) {
    var ss = obj(el.style.seriesStyles) || {};
    return Object.keys(ss).filter(function (k) { return ss[k] && ss[k].axis === 'secondary'; });
  }
  function combinedKeys(el) {
    var ss = obj(el.style.seriesStyles) || {};
    return Object.keys(ss).filter(function (k) { return ss[k] && ss[k].chartType; });
  }

  /**
   * Type et empilement ensemble (galerie, T05.26 / TASK 14) : stacking 'stacked', 'percent' ou null. Données et liaisons
   * inchangées. Un empilement retiré sans être demandé (type qui ne s'empile pas) est signalé dans r.lost.
   */
  function setChartVariant(el, type, stacking) {
    if (el.kind !== 'chart') return fail('Réglage réservé aux graphiques.');
    if (stacking !== null && P2.STACKINGS.indexOf(stacking) === -1) return fail('Empilement inconnu : ' + stacking + '.');
    if (stacking && P2.STACKABLE_TYPES.indexOf(type) === -1) return fail('Empilement possible seulement pour les histogrammes, les barres et les aires.');
    if (stacking && (combinedKeys(el).length || secondaryKeys(el).length)) {
      return fail('Graphique empilé : un seul type et l\'axe principal. Remettez d\'abord chaque série sur le type principal et l\'axe principal (Modifier les séries).');
    }
    var cur = el.style.stacking || null;
    if (!cur && !stacking) return setChartType(el, type);
    var base = el.content.chartType === type ? null : setChartType(el, type, true);
    if (base && !base.ok) return base;
    if (!base && cur === stacking) return ok('style', U.clone(el.style));
    var next = base && base.replace ? base.replace : U.clone(el);
    next.content.chartType = type;
    if (stacking) next.style.stacking = stacking; else delete next.style.stacking;
    var r = replaceWith(next);
    if (cur && !stacking && P2.STACKABLE_TYPES.indexOf(type) === -1) r.lost = 'Empilement retiré : le type « ' + TYPE_LABELS[type] + ' » ne s\'empile pas.';
    return r;
  }
  /** P6-15 : « halfDoughnut » est une variante (insertion, galerie, panneau), pas un chartType : un anneau dont
   *  style.pie.arc vaut « half », dessiné sur le demi-cercle supérieur. */
  var HALF_DOUGHNUT = 'halfDoughnut';
  function isHalfDoughnut(el) { return el.content.chartType === 'doughnut' && !!obj(el.style.pie) && el.style.pie.arc === 'half'; }
  /** Type affiché d'un graphique : son chartType, ou « halfDoughnut » pour un demi-anneau. */
  function chartTypeOf(el) { return el.kind === 'chart' && isHalfDoughnut(el) ? HALF_DOUGHNUT : el.content.chartType; }

  /** Changement de type compatible avec les données : courbes/colonnes/barres/aires entre eux, camembert ↔ anneau ↔ demi-anneau. */
  function setChartType(el, type, raw) {
    if (el.kind !== 'chart') return fail('Réglage réservé aux graphiques.');
    if (!raw && el.style.stacking) return setChartVariant(el, type, P2.STACKABLE_TYPES.indexOf(type) !== -1 ? el.style.stacking : null);
    var cur = chartTypeOf(el);
    if (cur === type) return ok('content.chartType', el.content.chartType);
    var pies = P2.PIE_TYPES.concat([HALF_DOUGHNUT]);
    if (XY_TYPES.indexOf(cur) !== -1 && XY_TYPES.indexOf(type) !== -1) {
      if (type === 'bar' && (combinedKeys(el).length || secondaryKeys(el).length)) {
        return fail('Les barres horizontales n\'admettent ni type par série ni axe secondaire : remettez d\'abord chaque série sur le type principal et l\'axe principal.');
      }
      return ok('content.chartType', type);
    }
    if (pies.indexOf(cur) !== -1 && pies.indexOf(type) !== -1) {
      var next = U.clone(el);
      next.content.chartType = type === HALF_DOUGHNUT ? 'doughnut' : type;
      var pie = obj(next.style.pie);
      if (pie && type === 'pie' && num(pie.holeRatio) && pie.holeRatio > 0) pie.holeRatio = 0;
      if (pie && type !== 'pie' && num(pie.holeRatio) && pie.holeRatio < P2.LIMITS.holeRatioDoughnutMin) pie.holeRatio = 0.5;
      if (type === HALF_DOUGHNUT) {   // orientation fixe : l'angle de départ ne s'applique pas au demi-cercle
        next.style.pie = pie = pie || { holeRatio: 0.5, sort: 'none' };
        pie.arc = 'half';
        pie.startAngleDeg = 0;
      } else if (pie) {
        delete pie.arc;
      }
      return replaceWith(next);
    }
    return fail('Conversion impossible sans perte : les données d\'un ' + TYPE_LABELS[cur].toLowerCase() + ' n\'ont pas la forme d\'un ' +
      TYPE_LABELS[type].toLowerCase() + '. Insérez un nouveau graphique de ce type (ruban Insertion).');
  }
  var TYPE_LABELS = { line: 'Graphique en courbes', column: 'Histogramme', bar: 'Graphique en barres', area: 'Graphique en aires',
    pie: 'Camembert', doughnut: 'Anneau', halfDoughnut: 'Demi-anneau', scatter: 'Nuage de points' };

  /** Graphique combiné : type d'une série (null = type principal). */
  function setSeriesType(el, key, type) {
    if (type !== null && P2.COMBINED_TYPES.indexOf(type) === -1) return fail('Type de série : colonnes, courbe ou aire.');
    if (type !== null && type !== el.content.chartType && el.style.stacking) return fail('Graphique empilé : un seul type et l\'axe principal. Choisissez d\'abord une variante non empilée (Modifier le type).');
    if (type !== null && P2.COMBINED_TYPES.indexOf(el.content.chartType) === -1) return fail('Combinaison possible seulement si le type principal est Courbes, Histogramme ou Aires.');
    return seriesStyleWrite(el, key, function (s) { if (type === null || type === el.content.chartType) delete s.chartType; else s.chartType = type; });
  }

  /** Axe d'une série ; le premier passage à « secondaire » crée style.axisY2 (même format que l'axe principal). */
  function setSeriesAxis(el, key, axis) {
    if (P2.SERIES_AXES.indexOf(axis) === -1) return fail('Axe principal ou secondaire.');
    var ss = obj(el.style.seriesStyles);
    if (!ss || !obj(ss[key])) return fail('Série inconnue : ' + key + '.');
    if (axis === 'secondary') {
      if (el.style.stacking) return fail('Graphique empilé : un seul type et l\'axe principal. Choisissez d\'abord une variante non empilée (Modifier le type).');
      if (P2.COMBINED_TYPES.indexOf(el.content.chartType) === -1) return fail('Axe secondaire possible seulement pour Courbes, Histogramme ou Aires.');
      var others = Object.keys(ss).filter(function (k) { return k !== key && (!ss[k] || ss[k].axis !== 'secondary'); });
      if (!others.length) return fail('Au moins une série doit rester sur l\'axe principal.');
    }
    var st = U.clone(el.style);
    if (axis === 'secondary') {
      st.seriesStyles[key].axis = 'secondary';
      if (!obj(st.axisY2)) {
        var f = obj(st.axisY) && obj(st.axisY.format) ? U.clone(st.axisY.format) : { kind: 'number', decimals: 1, currency: null };
        st.axisY2 = { show: true, title: null, min: null, max: null, format: f };
      }
    } else {
      delete st.seriesStyles[key].axis;
    }
    return ok('style', st);
  }

  function removeAxisY2(el) {
    if (secondaryKeys(el).length) return fail('Des séries utilisent l\'axe secondaire : remettez-les d\'abord sur l\'axe principal.');
    return styleWrite(el, 'axisY2', undefined);
  }

  /** Propriété de l'axe secondaire ; format : objet complet ; min/max contrôlés ensemble. */
  function setAxisY2(el, prop, value) {
    var a = obj(el.style.axisY2);
    if (!a) return fail('Pas d\'axe secondaire : placez d\'abord une série sur l\'axe secondaire.');
    var next = U.clone(a);
    if (prop === 'format.kind') next.format.kind = value;
    else if (prop === 'format.decimals') next.format.decimals = value;
    else if (prop === 'format.currency') next.format.currency = value;
    else if (prop === 'line') { if (value === null || !Object.keys(value).length) delete next.line; else next.line = value; }   // P11-29 : trait de l'axe (facultatif)
    else next[prop] = value;
    if (prop === 'title' && value !== null && (typeof value !== 'string' || value.length > P2.LIMITS.axisTitleMaxLength)) return fail('Titre de ' + P2.LIMITS.axisTitleMaxLength + ' caractères au plus.');
    if ((prop === 'min' || prop === 'max') && value !== null && !num(value)) return fail('Nombre attendu (vide = automatique).');
    if (num(next.min) && num(next.max) && next.min >= next.max) return fail('Le minimum doit être strictement inférieur au maximum.');
    if (next.format.kind !== 'currency') next.format.currency = null;
    return ok('style.axisY2', next);
  }

  /** Bornes de l'axe X d'un nuage (style.axisX.min / max). */
  function setAxisXBound(el, which, value) {
    if (el.content.chartType !== 'scatter') return fail('Bornes de l\'axe X réservées au nuage de points.');
    if (value !== null && !num(value)) return fail('Nombre attendu (vide = automatique).');
    var ax = U.clone(el.style.axisX || {});
    ax[which] = value;
    if (num(ax.min) && num(ax.max) && ax.min >= ax.max) return fail('Le minimum doit être strictement inférieur au maximum.');
    return ok('style.axisX', ax);
  }

  var DEFAULT_LABELS = { show: false, position: 'auto', content: 'value', format: null, fontSizePt: null, color: null, lastPointOnly: false };
  /**
   * Étiquettes de données. seriesKey null = réglage global (style.dataLabels, créé au besoin) ;
   * sinon surcharge de la série (seriesStyles[k].dataLabels) ; value null = hérite du global.
   */
  function setDataLabels(el, seriesKey, prop, value) {
    if (el.kind !== 'chart') return fail('Réglage réservé aux graphiques.');
    var general = prop === 'hideAll' && seriesKey === null;   // P10-08 D1 : interrupteur général OFF (absent = hérité, jamais écrit à false)
    if (P2.DATA_LABEL_KEYS.indexOf(prop) === -1 && !general) return fail('Réglage d\'étiquette inconnu : ' + prop + '.');
    if (general) {
      var h = U.clone(obj(el.style.dataLabels) || DEFAULT_LABELS);
      if (value === true) h.hideAll = true; else delete h.hideAll;
      return styleWrite(el, 'dataLabels', h);
    }
    var isPie = P2.PIE_TYPES.indexOf(el.content.chartType) !== -1;
    if (prop === 'content' && value && value.indexOf('ercent') !== -1 && !isPie) return fail('Les pourcentages sont réservés aux camemberts et anneaux.');
    if (prop === 'fontSizePt' && value !== null && !(num(value) && value >= C.LIMITS.fontSizePtMin && value <= C.LIMITS.fontSizePtMax)) return fail('Taille attendue de ' + C.LIMITS.fontSizePtMin + ' à ' + C.LIMITS.fontSizePtMax + ' pt.');
    if (prop === 'color' && value !== null && !HEX.test(value)) return fail('Couleur #RRGGBB attendue.');
    if (seriesKey === null) {
      var g = U.clone(obj(el.style.dataLabels) || DEFAULT_LABELS);
      g[prop] = value === undefined ? null : value;
      if (prop === 'show') g.show = value === true;
      return styleWrite(el, 'dataLabels', g);
    }
    return seriesStyleWrite(el, seriesKey, function (s) {
      var d = obj(s.dataLabels) ? s.dataLabels : {};
      if (value === null || value === undefined) delete d[prop]; else d[prop] = value;
      if (isEmpty(d)) delete s.dataLabels; else s.dataLabels = d;
    });
  }

  /** P10-10 : marges intérieures du graphique (style.chartMargins). m = null : automatique (propriété retirée, comportement historique) ;
   *  sinon { mode: compact | large | custom, top, right, bottom, left } en pt, 0 à 60. Ne touche ni le cadre (layout) ni les données. */
  function setChartMargins(el, m) {
    if (el.kind !== 'chart') return fail('Réglage réservé aux graphiques.');
    if (m === null) return styleWrite(el, 'chartMargins', undefined);
    if (!obj(m) || ['compact', 'large', 'custom'].indexOf(m.mode) === -1) return fail('Mode de marges inconnu.');
    var out = { mode: m.mode };
    for (var i = 0, ks = ['top', 'right', 'bottom', 'left']; i < ks.length; i++) {
      if (!num(m[ks[i]]) || m[ks[i]] < 0 || m[ks[i]] > 60) return fail('Marge de 0 à 60 pt attendue (' + ks[i] + ').');
      out[ks[i]] = m[ks[i]];
    }
    return styleWrite(el, 'chartMargins', out);
  }

  /** Options du camembert / de l'anneau (style.pie). */
  function setPieOption(el, prop, value) {
    var type = el.content.chartType;
    if (P2.PIE_TYPES.indexOf(type) === -1) return fail('Réglage réservé aux camemberts et anneaux.');
    if (prop === 'startAngleDeg' && !(num(value) && value >= 0 && value <= 359 && Math.round(value) === value)) return fail('Angle entier de 0 à 359°.');
    if (prop === 'startAngleDeg' && value !== 0 && isHalfDoughnut(el)) return fail('Le demi-anneau a une orientation fixe (demi-cercle supérieur).');
    if (prop === 'sort' && P2.PIE_SORTS.indexOf(value) === -1) return fail('Tri inconnu.');
    if (prop === 'holeRatio') {
      if (type === 'pie') return fail('Un camembert n\'a pas de trou : choisissez le type Anneau.');
      if (!(num(value) && value >= P2.LIMITS.holeRatioDoughnutMin && value <= P2.LIMITS.holeRatioMax)) return fail('Trou de 10 à 90 % du rayon.');
    }
    if (['startAngleDeg', 'holeRatio', 'sort'].indexOf(prop) === -1) return fail('Option inconnue : ' + prop + '.');
    var pie = U.clone(obj(el.style.pie) || {});
    pie[prop] = value;
    return styleWrite(el, 'pie', pie);
  }

  /** Nuage de points : taille des marqueurs, trait reliant les points, marqueurs visibles. */
  function setScatterSeries(el, key, prop, value) {
    if (el.content.chartType !== 'scatter') return fail('Réglage réservé au nuage de points.');
    if (prop === 'markerSizePt' && !(num(value) && value >= P2.LIMITS.markerSizePtMin && value <= P2.LIMITS.markerSizePtMax)) return fail('Taille de ' + P2.LIMITS.markerSizePtMin + ' à ' + P2.LIMITS.markerSizePtMax + ' pt.');
    if ((prop === 'showLine' || prop === 'showMarkers') && typeof value !== 'boolean') return fail('Valeur booléenne attendue.');
    if (['markerSizePt', 'showLine', 'showMarkers'].indexOf(prop) === -1) return fail('Option inconnue : ' + prop + '.');
    return seriesStyleWrite(el, key, function (s) {
      s[prop] = value;
      if (prop === 'showLine' && !value && s.showMarkers === false) s.showMarkers = true;   // jamais un nuage invisible
      if (prop === 'showMarkers' && !value && !s.showLine) return 'Gardez les marqueurs ou affichez le trait : sinon les points ne sont plus visibles.';
      return null;
    });
  }

  /** Palette appliquée en une seule modification : séries, ou parts d'un camembert / anneau. */
  function applyPalette(el, colors) {
    if (!Array.isArray(colors) || colors.some(function (c) { return !HEX.test(c); })) return fail('Palette invalide.');
    if (P2.PIE_TYPES.indexOf(el.content.chartType) !== -1) {
      var sl = U.clone(obj(el.style.sliceStyles) || {});
      (el.content.slices || []).forEach(function (p, i) { sl[p.sliceKey] = { color: colors[i % colors.length].toUpperCase() }; });
      return ok('style.sliceStyles', sl);
    }
    var ss = obj(el.style.seriesStyles);
    if (!ss) return fail('Styles des séries absents du modèle.');
    var next = U.clone(ss);
    (el.content.series || []).forEach(function (s, i) { if (next[s.seriesKey]) next[s.seriesKey].color = (colors[i] || C.CHART_OTHER_COLOR).toUpperCase(); });
    return ok('style.seriesStyles', next);
  }

  /* =============================================================================
     SÉRIES : AJOUT ET SUPPRESSION (T05.27) — opérations atomiques série + liaison + style (§ 7.8, § 8)
     Une série ajoutée porte une liaison LIBRE (seriesId null), reliable ensuite par le panneau Données.
     Une série reliée au DataLoader n'est jamais supprimée : refus motivé (garde linkedDataPreserved en plus).
     ========================================================================== */
  function fillSeriesKeys(style) {
    return ((style && style.fillZones) || []).flatMap(function (z) { return [z.seriesA, z.seriesB]; }).filter(Boolean);
  }
  function freshSeriesKey(series, reserved, style) {
    var used = series.map(function (s) { return s.seriesKey; }).concat(reserved || [], fillSeriesKeys(style)), n = 1;
    while (used.indexOf('s' + n) !== -1) n++;
    return 's' + n;
  }
  /** Liaison reliée (seriesId) portée par la série ou par sa série X ; null si la série est libre. */
  function seriesLink(el, s) {
    var ids = [s.bindingId, s.xSource && s.xSource.bindingId].filter(Boolean);
    return (el.bindings || []).filter(function (b) { return b && b.seriesId && ids.indexOf(b.bindingId) !== -1; })[0] || null;
  }
  function seriesAddReason(el) {
    if (!el || el.kind !== 'chart') return 'Sélectionnez un graphique.';
    if (P2.PIE_TYPES.indexOf(el.content.chartType) !== -1) return 'Un camembert ou un anneau n\'a pas de séries : ajoutez des parts (Modifier les données).';
    if ((el.content.series || []).length >= C.LIMITS.chartMaxSeries) return 'Limite atteinte : ' + C.LIMITS.chartMaxSeries + ' séries au plus par graphique.';
    return null;
  }
  function seriesRemoveReason(el, key) {
    if (!el || el.kind !== 'chart') return 'Sélectionnez un graphique.';
    var series = el.content.series || [], s = series.filter(function (x) { return x.seriesKey === key; })[0];
    if (!s) return 'Série inconnue : ' + key + '.';
    var link = seriesLink(el, s);
    if (link) {
      return 'La série « ' + (s.label || key) + ' » est reliée au DataLoader (' + link.seriesId + ') : elle n\'est pas supprimable. ' +
        'Ses valeurs et sa liaison sont conservées ; vous pouvez la remplacer par une autre série dans le panneau Données.';
    }
    if (series.length <= 1) return 'Un graphique garde au moins une série.';
    var ss = obj(el.style.seriesStyles) || {};
    var primary = series.filter(function (x) { return x.seriesKey !== key && !(ss[x.seriesKey] && ss[x.seriesKey].axis === 'secondary'); });
    if (!primary.length) return 'Les séries restantes seraient toutes sur l\'axe secondaire : placez-en d\'abord une sur l\'axe principal.';
    return null;
  }
  /**
   * Ajoute une série libre, sans point (une case vide = pas de point) : opts.seriesKey et opts.label facultatifs.
   * Nuage de points : la série reçoit aussi sa série X libre. Couleur : première couleur de la palette non utilisée.
   */
  function addSeries(el, opts) {
    var why = seriesAddReason(el);
    if (why) return fail(why);
    var o = opts || {}, next = U.clone(el), series = next.content.series;
    var key = o.seriesKey || freshSeriesKey(series, null, next.style);
    if (!/^s\d+$/.test(key) || fillSeriesKeys(next.style).includes(key) || series.some(function (s) { return s.seriesKey === key; })) return fail('Clé de série invalide ou déjà utilisée : ' + key + '.');
    var label = typeof o.label === 'string' && o.label.trim() ? o.label.trim().slice(0, P2.LIMITS.labelMaxLength) : 'Série ' + key.slice(1);
    var b = binding('series', label), s = { seriesKey: key, label: label, bindingId: b.bindingId, cachedPoints: [] };
    next.bindings = (next.bindings || []).concat([b]);
    next.style.seriesStyles = obj(next.style.seriesStyles) || {};
    var used = Object.keys(next.style.seriesStyles).map(function (k) { return String(next.style.seriesStyles[k].color || '').toUpperCase(); });
    var color = C.CHART_PALETTE.filter(function (c) { return used.indexOf(c.toUpperCase()) === -1; })[0] || C.CHART_OTHER_COLOR;
    var st = { color: color, lineWidthPt: 2, showMarkers: false };
    if (next.content.chartType === 'scatter') {
      var first = series[0], xLabel = first && first.xSource ? first.xSource.label : 'Série X';
      var xb = binding('series', xLabel);
      next.bindings.push(xb);
      s.xSource = { bindingId: xb.bindingId, label: xLabel };
      st = { color: color, lineWidthPt: 2, showMarkers: true, markerSizePt: 6, showLine: false };
    }
    series.push(s);
    next.style.seriesStyles[key] = st;
    return replaceWith(next);
  }
  /** Supprime une série LIBRE (points, liaison(s) et style) ; une série reliée est refusée avec explication. */
  function removeSeries(el, key) {
    var why = seriesRemoveReason(el, key);
    if (why) return fail(why);
    var next = U.clone(el), s = next.content.series.filter(function (x) { return x.seriesKey === key; })[0];
    var ids = [s.bindingId, s.xSource && s.xSource.bindingId].filter(Boolean);
    next.content.series = next.content.series.filter(function (x) { return x !== s; });
    next.bindings = (next.bindings || []).filter(function (b) { return ids.indexOf(b.bindingId) === -1; });
    delete next.style.seriesStyles[key];
    return replaceWith(next);
  }

  /* =============================================================================
     FABRIQUE DES NOUVEAUX GRAPHIQUES (ruban Insertion) — valeurs d'EXEMPLE, aucune liaison reliée
     ========================================================================== */
  var NEW_VARIANTS = ['pie', 'doughnut', 'halfDoughnut', 'scatter', 'combo'];
  function binding(role, label) { return { bindingId: U.createId('binding'), role: role, label: label, seriesId: null, universeId: null }; }

  /** Complète l'élément `e` créé par utils.createElement('chart') pour la variante demandée. */
  function newChart(e, variant) {
    var st = e.style;
    if (variant === 'pie' || variant === 'doughnut' || variant === HALF_DOUGHNUT) {
      var parts = [['Part A', 40], ['Part B', 35], ['Part C', 25]];
      e.bindings = [];
      e.content = { chartType: variant === 'pie' ? 'pie' : 'doughnut', xKind: 'category', series: [], slices: parts.map(function (p, i) {
        var b = binding('cell', p[0]);
        e.bindings.push(b);
        return { sliceKey: 'p' + (i + 1), label: p[0], value: p[1], bindingId: b.bindingId };
      }) };
      st.seriesStyles = {};
      st.sliceStyles = {};
      e.content.slices.forEach(function (p, i) { st.sliceStyles[p.sliceKey] = { color: C.CHART_PALETTE[i] }; });
      st.pie = { startAngleDeg: 0, holeRatio: variant === 'pie' ? 0 : 0.5, sort: 'none' };
      if (variant === HALF_DOUGHNUT) st.pie.arc = 'half';
      st.showLegend = true;
      st.showGridlines = false;
      st.axisX.format = { kind: 'text', decimals: 0, currency: null };
      st.dataLabels = { show: true, position: 'auto', content: 'percent', format: null, fontSizePt: null, color: null, lastPointOnly: false };
      e.description = 'Graphique inséré — parts d\'exemple, à relier une à une à des données';
    } else if (variant === 'scatter') {
      var y = binding('series', 'Série Y'), x = binding('series', 'Série X');
      e.bindings = [y, x];
      e.content = { chartType: 'scatter', xKind: 'number', series: [{
        seriesKey: 's1', label: 'Série 1', bindingId: y.bindingId, xSource: { bindingId: x.bindingId, label: 'Série X' },
        cachedPoints: [[8.2, 2.1], [9.6, 3.4], [11.1, 2.8], [12.5, 4.6], [14.0, 3.9], [15.8, 5.2]].map(function (p) { return { x: p[0], y: p[1] }; })
      }] };
      st.axisX = { show: true, title: 'Série X', min: null, max: null, format: { kind: 'number', decimals: 1, currency: null } };
      st.axisY.title = 'Série Y';
      st.seriesStyles = { s1: { color: C.CHART_PALETTE[0], lineWidthPt: 2, showMarkers: true, markerSizePt: 6, showLine: false } };
      e.description = 'Nuage de points inséré — points d\'exemple, à relier à une série X et une série Y';
    } else if (variant === 'combo') {
      var b1 = e.bindings[0], b2 = binding('series', 'Série 2');
      b1.label = 'Série 1';
      e.bindings.push(b2);
      e.content.chartType = 'column';
      var s1 = e.content.series[0];
      e.content.series.push({ seriesKey: 's2', label: 'Série 2', bindingId: b2.bindingId,
        cachedPoints: s1.cachedPoints.map(function (p, i) { return { x: p.x, y: Math.round((2 + i * 0.15) * 100) / 100 }; }) });
      st.seriesStyles.s2 = { color: C.CHART_PALETTE[1], lineWidthPt: 2, showMarkers: true, chartType: 'line', axis: 'secondary' };
      st.axisY2 = { show: true, title: null, min: null, max: null, format: { kind: 'number', decimals: 1, currency: null } };
      st.showLegend = true;
      e.description = 'Graphique combiné inséré — valeurs d\'exemple, aucune série reliée';
    }
    return e;
  }

  /** Variante empilée insérée (T05.26) : trois séries d\'exemple positives sur les catégories de la première. */
  function stackChart(e, mode) {
    var s1 = e.content.series[0], st = e.style;
    s1.label = 'Série 1';
    // séries 2 et 3 proportionnelles à la première (même ordre de grandeur, empilement lisible)
    [['s2', 'Série 2', [0.6, 0.75, 0.5, 0.8, 0.65, 0.7]], ['s3', 'Série 3', [0.35, 0.3, 0.45, 0.25, 0.4, 0.3]]].forEach(function (d, i) {
      var b = binding('series', d[1]);
      e.bindings.push(b);
      e.content.series.push({ seriesKey: d[0], label: d[1], bindingId: b.bindingId,
        cachedPoints: s1.cachedPoints.map(function (p, j) { return { x: p.x, y: num(p.y) ? Math.round(Math.abs(p.y) * d[2][j % d[2].length] * 10) / 10 : null }; }) });
      st.seriesStyles[d[0]] = { color: C.CHART_PALETTE[i + 1], lineWidthPt: 2, showMarkers: false };
    });
    s1.cachedPoints.forEach(function (p) { if (num(p.y) && p.y < 0) p.y = -p.y; });   // exemple lisible : valeurs positives
    st.stacking = mode;
    st.showLegend = true;
    e.description = 'Graphique ' + (mode === 'percent' ? 'empilé 100 %' : 'empilé') + ' inséré — valeurs d\'exemple, aucune série reliée';
    return e;
  }

  /* =============================================================================
     SÉLECTION DE CELLULES « COMME EXCEL » (fonctions pures, utilisées par le Workspace)
     Une position = { r, c } (indices ; r = -1 : ligne d'en-tête). Une plage = { a, f } (ancre, extrémité).
     ========================================================================== */
  function cellInBounds(el, p) {
    return !!p && p.c >= 0 && p.c < el.content.columns.length && p.r < el.content.rows.length && p.r >= (el.style.showHeader === false ? 0 : -1);
  }
  function posRef(el, p) { return { row: p.r < 0 ? null : el.content.rows[p.r].rowKey, col: el.content.columns[p.c].columnKey }; }
  /** Rectangle d'une plage, élargi jusqu'à contenir ENTIÈREMENT chaque fusion qu'il touche (jamais de demi-fusion). */
  function cellRangeRect(el, g) {
    var rect = { r0: Math.min(g.a.r, g.f.r), r1: Math.max(g.a.r, g.f.r), c0: Math.min(g.a.c, g.f.c), c1: Math.max(g.a.c, g.f.c) };
    var origins = DM.workspace.tables ? DM.workspace.tables.mergeMap(el.content).origins : {};
    var grown = true;
    while (grown) {   // une fusion englobée peut en toucher une autre : jusqu'à stabilité
      grown = false;
      Object.keys(origins).forEach(function (k) {
        var o = k.split('|').map(Number), m = origins[k], r1 = o[0] + m.rowSpan - 1, c1 = o[1] + m.colSpan - 1;
        if (r1 < rect.r0 || o[0] > rect.r1 || c1 < rect.c0 || o[1] > rect.c1) return;   // aucune intersection
        if (o[0] < rect.r0) { rect.r0 = o[0]; grown = true; }
        if (r1 > rect.r1) { rect.r1 = r1; grown = true; }
        if (o[1] < rect.c0) { rect.c0 = o[1]; grown = true; }
        if (c1 > rect.c1) { rect.c1 = c1; grown = true; }
      });
    }
    return rect;
  }
  /** Cellules dessinées des plages, sans doublon : { cells:[{row,col}], rows (corps), cols, ranges:[[{row,col}]] }. */
  function cellRangeTarget(el, ranges) {
    var seen = {}, out = { cells: [], rows: [], cols: [], ranges: [] };
    ranges.forEach(function (g) {
      var own = [];
      rectCells(el, cellRangeRect(el, g)).forEach(function (x) {
        var ref = { row: x.row, col: x.col };
        own.push(ref);
        if (seen[x.r + '|' + x.c]) return;
        seen[x.r + '|' + x.c] = true;
        out.cells.push(ref);
        if (x.row !== null && out.rows.indexOf(x.row) === -1) out.rows.push(x.row);
        if (out.cols.indexOf(x.col) === -1) out.cols.push(x.col);
      });
      out.ranges.push(own);
    });
    return out;
  }
  /**
   * Plage copiée → paquet de tableau indépendant ; P5-13 le colle dans une cible ou crée un nouveau tableau sur fond de slide.
   * rect : { r0, r1, c0, c1 } en indices (en-tête = ligne -1), tel que la sélection l'affiche (fusions entières). Une fusion
   * seulement en partie dans la plage est refusée (aucun découpage silencieux). Garde valeurs, formats, styles, bordures,
   * hauteurs, largeurs (renormalisées), fusions incluses et les seules liaisons des cellules gardées ; l'en-tête n'est
   * affiché que s'il fait partie de la plage. Identifiants renouvelés au collage (duplicateElement), séries conservées.
   */
  function extractTableRange(el, rect) {
    if (el.kind !== 'table') return fail('Copie d\'une plage réservée aux tableaux.');
    var rows = el.content.rows, cols = el.content.columns, st = el.style, headerShown = st.showHeader !== false;
    if (!rect || rect.r0 > rect.r1 || rect.c0 > rect.c1 || rect.c0 < 0 || rect.c1 >= cols.length || rect.r1 >= rows.length ||
        rect.r0 < (headerShown ? -1 : 0)) return fail('Plage de cellules hors du tableau : sélectionnez-la à nouveau.');
    var withHeader = rect.r0 === -1;
    var keptRows = rows.slice(Math.max(0, rect.r0), rect.r1 + 1), keptCols = cols.slice(rect.c0, rect.c1 + 1);
    var rowIn = {}, colIn = {};
    keptRows.forEach(function (r) { rowIn[r.rowKey] = true; });
    keptCols.forEach(function (c) { colIn[c.columnKey] = true; });
    var rowIx = {}, colIx = {};
    rows.forEach(function (r, i) { rowIx[r.rowKey] = i; });
    cols.forEach(function (c, i) { colIx[c.columnKey] = i; });
    var merges = [];
    for (var i = 0; i < (el.content.merges || []).length; i++) {
      var m = el.content.merges[i], r0 = rowIx[m.rowKey], c0 = colIx[m.columnKey];
      if (r0 === undefined || c0 === undefined) continue;
      var r1 = r0 + Math.max(1, m.rowSpan | 0) - 1, c1 = c0 + Math.max(1, m.colSpan | 0) - 1;
      var inside = r0 >= Math.max(0, rect.r0) && r1 <= rect.r1 && c0 >= rect.c0 && c1 <= rect.c1;
      var apart = r1 < Math.max(0, rect.r0) || r0 > rect.r1 || c1 < rect.c0 || c0 > rect.c1;
      if (inside) merges.push(U.clone(m));
      else if (!apart) return fail('Copie refusée : la plage coupe une cellule fusionnée. Sélectionnez la fusion entière ou annulez-la avant de copier.');
    }
    var out = U.clone(el);
    out.content.columns = U.clone(keptCols);
    out.content.rows = keptRows.map(function (r) {
      var row = U.clone(r);
      row.cells = {};
      keptCols.forEach(function (c) { if (r.cells[c.columnKey]) row.cells[c.columnKey] = U.clone(r.cells[c.columnKey]); });
      return row;
    });
    if (merges.length) out.content.merges = merges; else delete out.content.merges;
    if (!keptRows.length) {   // en-tête seul : ses intitulés deviennent une ligne de cellules (liaisons libres, comme un bloc collé)
      var hr = { rowKey: 'r1', cells: {} };
      out.bindings = [];
      keptCols.forEach(function (c) {
        var b = { bindingId: U.createId('binding'), role: 'cell', label: 'Ligne 1 — ' + c.header, seriesId: null, universeId: null };
        out.bindings.push(b);
        hr.cells[c.columnKey] = { value: c.header || '', bindingId: b.bindingId };
      });
      out.content.rows = [hr];
      withHeader = false;
    }
    var used = {};
    out.content.rows.forEach(function (r) { Object.keys(r.cells).forEach(function (k) { var cell=r.cells[k],id=cell.bindingId||cell.formula&&cell.formula.sourceBindingId;if(id)used[id]=true; }); });
    if (keptRows.length) out.bindings = el.bindings.filter(function (b) { return used[b.bindingId]; }).map(U.clone);
    var keep = function (map, inSet) {
      var m = {};
      Object.keys(map || {}).forEach(function (k) { if (inSet[k]) m[k] = U.clone(map[k]); });
      return m;
    };
    out.style.showHeader = withHeader;
    out.style.columnStyles = keep(st.columnStyles, colIn);
    var ratios = keptCols.map(function (c) { var s = out.style.columnStyles[c.columnKey]; return s && typeof s.widthRatio === 'number' ? s.widthRatio : null; });
    var total = ratios.every(function (w) { return w !== null; }) ? ratios.reduce(function (a, b) { return a + b; }, 0) : 0;
    if (total > 0) keptCols.forEach(function (c, j) { out.style.columnStyles[c.columnKey].widthRatio = ratios[j] / total; });   // largeurs relatives gardées
    var rowStyles = keep(st.rowStyles, rowIn), cellStyles = {};   // en-tête seul : aucune ligne source
    Object.keys(st.cellStyles || {}).forEach(function (rk) { if (rowIn[rk]) { var c = keep(st.cellStyles[rk], colIn); if (Object.keys(c).length) cellStyles[rk] = c; } });
    var headerStyles = withHeader ? keep(st.headerCellStyles, colIn) : {};
    if (Object.keys(rowStyles).length) out.style.rowStyles = rowStyles; else delete out.style.rowStyles;
    if (Object.keys(cellStyles).length) out.style.cellStyles = cellStyles; else delete out.style.cellStyles;
    if (Object.keys(headerStyles).length) out.style.headerCellStyles = headerStyles; else delete out.style.headerCellStyles;
    // cadre proportionnel à la part du tableau copiée (lignes affichées, largeurs des colonnes)
    var colShare = total > 0 ? total / cols.reduce(function (a, c) { var s = (st.columnStyles || {})[c.columnKey]; return a + (s && typeof s.widthRatio === 'number' ? s.widthRatio : 0); }, 0)
      : keptCols.length / cols.length;
    var shown = Math.max(1, rows.length + (headerShown ? 1 : 0));
    var rowShare = Math.max(1, keptRows.length + (withHeader ? 1 : 0)) / shown;
    // position : celle de la plage dans le tableau source (le collage ajoute ensuite son décalage habituel)
    var allRatios = cols.map(function (c) { var s = (st.columnStyles || {})[c.columnKey]; return s && typeof s.widthRatio === 'number' ? s.widthRatio : null; });
    var sumAll = allRatios.every(function (w) { return w !== null; }) ? allRatios.reduce(function (a, b) { return a + b; }, 0) : 0;
    var leftShare = sumAll > 0 ? allRatios.slice(0, rect.c0).reduce(function (a, b) { return a + b; }, 0) / sumAll : rect.c0 / cols.length;
    var topShare = (Math.max(0, rect.r0) + (headerShown && rect.r0 >= 0 ? 1 : 0)) / shown;
    delete out.fixedFrame;   // P12-33 : une plage copiée devient un NOUVEAU tableau (mode normal par défaut)
    out.layout = U.clone(el.layout);
    out.layout.x = el.layout.x + el.layout.width * leftShare;
    out.layout.y = el.layout.y + el.layout.height * topShare;
    out.layout.width = Math.max(0.02, el.layout.width * Math.min(1, colShare || keptCols.length / cols.length));
    out.layout.height = Math.max(0.02, el.layout.height * Math.min(1, rowShare));
    out.name = ((el.name || 'Tableau') + ' — extrait').slice(0, 120);
    out.description = 'Plage copiée : ' + (out.content.rows.length + (withHeader ? 1 : 0)) + ' ligne(s) × ' + keptCols.length + ' colonne(s)';
    return ok('element', out);
  }
  /** Adresse comme Excel : colonnes A, B… ; lignes telles qu'affichées (en-tête = ligne 1). « B2:C4 ; A6 ». */
  function cellRangeAddress(el, ranges) {
    var first = el.style.showHeader === false ? 1 : 2;
    var name = function (r, c) { var n = c, l = ''; do { l = String.fromCharCode(65 + n % 26) + l; n = Math.floor(n / 26) - 1; } while (n >= 0); return l + (r + first); };
    return ranges.map(function (g) {
      var x = cellRangeRect(el, g);
      return x.r0 === x.r1 && x.c0 === x.c1 ? name(x.r0, x.c0) : name(x.r0, x.c0) + ':' + name(x.r1, x.c1);
    }).join(' ; ');
  }
  /** Sélection suivante après une flèche : cellule active déplacée, ou extrémité de la dernière plage (extend). null = bord. */
  function cellRangeMove(el, sel, dr, dc, extend) {
    var last = sel.ranges[sel.ranges.length - 1], from = extend ? last.f : sel.active;
    var maps = DM.workspace.tables.mergeMap(el.content), span = from.r >= 0 && maps.origins[from.r + '|' + from.c];
    var q = { r: from.r + (dr > 0 ? (span ? span.rowSpan : 1) : dr), c: from.c + (dc > 0 ? (span ? span.colSpan : 1) : dc) };
    if (!cellInBounds(el, q)) return null;
    if (q.r >= 0 && maps.covered[q.r + '|' + q.c]) {   // dans une fusion : sa cellule d'origine
      Object.keys(maps.origins).forEach(function (k) {
        var o = k.split('|').map(Number), m = maps.origins[k];
        if (q.r >= o[0] && q.r < o[0] + m.rowSpan && q.c >= o[1] && q.c < o[1] + m.colSpan) q = { r: o[0], c: o[1] };
      });
    }
    if (!extend) return { elementId: sel.elementId, ranges: [{ a: q, f: q }], active: q };
    var next = U.clone(sel);
    next.ranges[next.ranges.length - 1].f = q;
    return next;
  }
  /** Valeur VISIBLE d'une propriété de cellule : la sienne, sinon ligne, colonne, tableau (priorité du rendu, § 6.3). */
  function effectiveCellStyle(el, ref, key) {
    var st = el.style, own = ref.row === null ? (st.headerCellStyles || {})[ref.col] : ((st.cellStyles || {})[ref.row] || {})[ref.col];
    if (own && own[key] !== undefined && own[key] !== null) return own[key];
    var row = ref.row === null ? {} : (st.rowStyles || {})[ref.row] || {}, col = (st.columnStyles || {})[ref.col] || {};
    var pick = function (v, d) { return v === undefined || v === null ? d : v; };
    switch (key) {
      case 'bold': return ref.row === null ? st.headerBold !== false : pick(row.bold, false);
      case 'italic': case 'underline': return false;
      case 'align': return pick(col.align, 'left');
      case 'fontSizePt': return st.fontSizePt;
      case 'fontFamily': return st.fontFamily;
      case 'color': return ref.row === null ? st.headerColor : pick(row.color, st.bodyColor);
      case 'background':
        return ref.row === null ? st.headerBackground : pick(row.background, st.bodyBackground || null);
    }
    return null;
  }
  /** Bordures sur plusieurs plages : chaque plage reçoit les siennes (contour d'une plage = son propre rectangle). */
  function setRangesBorders(el, rangeCells, mode, side) {
    var cur = el;
    for (var i = 0; i < rangeCells.length; i++) {
      var r = setCellBorders(cur, rangeCells[i], mode, side);
      if (!r.ok) return r;
      cur = U.clone(cur);
      cur.style = r.value;
    }
    return ok('style', cur.style);
  }
  function restyleRangesBorders(el, rangeCells, patch, mode) {
    var cur = el;
    for (var i = 0; i < rangeCells.length; i++) {
      var result = setCellBorders(cur, rangeCells[i], mode || 'all', patch, true);
      if (!result.ok) return result;
      cur = U.clone(cur); cur.style = result.value;
    }
    return ok('style', cur.style);
  }

  DM.workspace = DM.workspace || {};
  DM.workspace.ops07 = Object.freeze({
    linkedDataPreserved: linkedDataPreserved,
    selectionRect: selectionRect, rectCells: rectCells,
    setCellStyle: setCellStyle, setCellBorders: setCellBorders, clearCellStyles: clearCellStyles,
    setRowStyle: setRowStyle, setTableBorder: setTableBorder, setHeaderBold: setHeaderBold,
    TABLE_CELL_PROPS: TABLE_CELL_PROPS, tableCellsState: tableCellsState, setTableCells: setTableCells, setTableDefault: setTableDefault,
    mergeCells: mergeCells, unmergeCells: unmergeCells,
    allCells: allCells, setColumnsFormat: setColumnsFormat, cellFormat: cellFormat, togglePercent: togglePercent, setNumberFormat: setNumberFormat, setColumnsWidth: setColumnsWidth, clearCellValues: clearCellValues, moveCells: moveCells,
    cellInBounds: cellInBounds, posRef: posRef, cellRangeRect: cellRangeRect, cellRangeTarget: cellRangeTarget, cellRangeAddress: cellRangeAddress,
    cellRangeMove: cellRangeMove, effectiveCellStyle: effectiveCellStyle, setRangesBorders: setRangesBorders, restyleRangesBorders: restyleRangesBorders, extractTableRange: extractTableRange,
    clearRowLook: clearRowLook, setColumnsAlign: setColumnsAlign,
    setChartType: setChartType, setSeriesType: setSeriesType, setSeriesAxis: setSeriesAxis, removeAxisY2: removeAxisY2,
    setAxisY2: setAxisY2, setAxisXBound: setAxisXBound, setDataLabels: setDataLabels, setChartMargins: setChartMargins, setPieOption: setPieOption,
    setScatterSeries: setScatterSeries, applyPalette: applyPalette,
    addSeries: addSeries, removeSeries: removeSeries, seriesAddReason: seriesAddReason, seriesRemoveReason: seriesRemoveReason,
    seriesLink: seriesLink, freshSeriesKey: freshSeriesKey,
    NEW_VARIANTS: NEW_VARIANTS, newChart: newChart, stackChart: stackChart, setChartVariant: setChartVariant, TYPE_LABELS: TYPE_LABELS,
    chartTypeOf: chartTypeOf
  });
})(window.DeckMaker = window.DeckMaker || {});
