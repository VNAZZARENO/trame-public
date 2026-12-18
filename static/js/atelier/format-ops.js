/* =============================================================================
   Trame — ATELIER — OPÉRATIONS DE MISE EN FORME (TASK 11 : T05.2 et T05.7)
   -----------------------------------------------------------------------------
   Fonctions PURES (aucun DOM, aucun état) : chacune lit des éléments et renvoie
   des changements à valider par le Workspace en une seule entrée d'historique.

   - Reproduire la mise en forme (T05.2) : extractFormat → applyFormat. Seules
     des clés de STYLE listées ici sont recopiées : jamais une valeur, un texte,
     un identifiant, une liaison DataLoader, une position ou une clé de ligne ou de
     colonne (styles de cellules, formats de colonnes : propres à leur tableau).
   - Modifier la casse, effacer la mise en forme (T05.7) : passages et paragraphes
     conservés (puces, niveaux, alignements) ; une cellule reliée n'est jamais
     touchée.
   - Remplacer une police (T05.7) : toutes les slides, en un seul changement.

   Publie : DeckMaker.workspace.formatOps — Agent 1 (TASK 11).
   Dépend de : contrats.js, text-model.js (passages), element-ops.js (palette, cellules : facultatif).
   ========================================================================== */
(function (DM) {
  'use strict';

  var U = DM.utils;
  var C = DM.contracts;
  function TM() { return DM.workspace.textModel; }
  function ops07() { return DM.workspace && DM.workspace.ops07; }

  function ok(changes, extra) {
    var r = { ok: true, changes: changes };
    Object.keys(extra || {}).forEach(function (k) { r[k] = extra[k]; });
    return r;
  }
  function fail(message) { return { ok: false, message: message }; }
  function isObj(v) { return v !== null && typeof v === 'object' && !Array.isArray(v); }
  function has(o, k) { return isObj(o) && Object.prototype.hasOwnProperty.call(o, k); }

  /* --- Reproduire la mise en forme (T05.2) ------------------------------------------------------ */
  // Clés recopiées, par type. Tout le reste (contenu, liaisons, titre, axes et formats de nombres liés aux données,
  // styles indexés par rowKey / columnKey / seriesKey) reste celui de la cible.
  var STYLE_KEYS = {
    text: ['align', 'verticalAlign', 'background'],   // + police, taille, gras… : style effectif du texte source (runStyle)
    shape: ['fill', 'stroke', 'strokeWidthPt', 'fillOpacity', 'strokeDash', 'strokeOpacity'],   // T05.23 : contour
    table: ['fontFamily', 'fontSizePt', 'headerBackground', 'headerColor', 'bodyColor', 'bodyBackground', 'bodyBandBackground', 'borderColor', 'zebra', 'showHeader', 'headerBold', 'border'],
    chart: ['fontFamily', 'fontSizePt', 'background', 'showTitle', 'showLegend', 'legendPosition', 'showGridlines', 'gridlines', 'dataLabels', 'titleStyle', 'titlePosition', 'legendStyle', 'chartMargins'],   // P10-13 : quadrillage complet + P10-06/07/10
    image: ['objectFit']
  };
  var FONT_KINDS = ['text', 'table', 'chart'];
  var TEXT_ZONE_RUN_KEYS = ['fontFamily', 'fontSizePt', 'bold', 'italic', 'underline', 'color'];
  var SERIES_FORMAT_KEYS = ['color', 'lineWidthPt', 'showMarkers', 'markerSizePt', 'showLine'];

  /** Mise en forme d'un élément. Pour un texte : style effectif des caractères à `pos` (début du texte par défaut). */
  function extractFormat(element, pos) {
    if (!element || !STYLE_KEYS[element.kind]) return fail('Élément sans mise en forme reproductible.');
    var st = element.style || {}, fmt = { kind: element.kind, style: {} };
    STYLE_KEYS[element.kind].forEach(function (k) { if (has(st, k)) fmt.style[k] = U.clone(st[k]); });
    if (element.kind === 'text') {
      var paras = element.content.paragraphs, run = TM().styleAt(paras, pos || { p: 0, o: 0 });
      fmt.run = {};
      C.POC2.RUN_STYLE_KEYS.forEach(function (k) { fmt.run[k] = TM().effective(run, k, st); });
    }
    if (element.kind === 'chart') {
      var ss = st.seriesStyles || {}, sl = st.sliceStyles || {};
      fmt.series = (element.content.series || []).map(function (s) {
        var o = {};
        SERIES_FORMAT_KEYS.forEach(function (k) { if (has(ss[s.seriesKey], k)) o[k] = ss[s.seriesKey][k]; });
        return o;
      });
      fmt.sliceColors = (element.content.slices || []).map(function (s) { return sl[s.sliceKey] ? sl[s.sliceKey].color : null; }).filter(Boolean);
      if (!fmt.series.length && fmt.sliceColors.length) fmt.series = fmt.sliceColors.map(function (c) { return { color: c }; });
    }
    if (element.kind === 'text') fmt.font = { fontFamily: fmt.run.fontFamily, fontSizePt: fmt.run.fontSizePt };
    else if (FONT_KINDS.indexOf(element.kind) !== -1) fmt.font = { fontFamily: st.fontFamily, fontSizePt: st.fontSizePt };
    return { ok: true, format: fmt };
  }
  function describeFormat(fmt) {
    var labels = { text: 'du texte', shape: 'de la forme', table: 'du tableau', chart: 'du graphique', image: 'de l\'image' };
    return 'Mise en forme ' + (labels[fmt.kind] || '');
  }
  function isBlank(v) { return v === null || v === undefined; }
  /** Applique une mise en forme à `target` (toute la cible). Renvoie { ok, changes:[{path,value}], partial? } ou { ok:false }. */
  function applyFormat(target, fmt) {
    if (!target || !fmt) return fail('Rien à reproduire.');
    if (target.kind !== fmt.kind) {
      // types différents : seulement la police et la taille, entre texte, tableau et graphique
      if (FONT_KINDS.indexOf(target.kind) === -1 || !fmt.font) return fail('Mise en forme incompatible : ' + describeFormat(fmt).toLowerCase() + ' ne s\'applique pas à cet élément.');
      if (target.kind === 'text') {
        var z = zoneChanges(target, { fontFamily: fmt.font.fontFamily, fontSizePt: fmt.font.fontSizePt });
        return z.ok ? ok(z.changes, { partial: true }) : z;
      }
      var st0 = U.clone(target.style);
      if (!isBlank(fmt.font.fontFamily)) st0.fontFamily = fmt.font.fontFamily;
      if (!isBlank(fmt.font.fontSizePt)) st0.fontSizePt = fmt.font.fontSizePt;
      return ok([{ path: 'style', value: st0 }], { partial: true });
    }
    if (target.kind === 'text') return applyTextFormat(target, fmt);
    var st = U.clone(target.style || {});
    Object.keys(fmt.style).forEach(function (k) { st[k] = U.clone(fmt.style[k]); });
    // T05.23 : forme — une clé facultative absente de la source vaut le défaut (opaque, continu) : retirée de la cible
    if (target.kind === 'shape') ['fillOpacity', 'strokeDash', 'strokeOpacity'].forEach(function (k) { if (!has(fmt.style, k)) delete st[k]; });
    if (target.kind === 'chart' && !has(fmt.style, 'gridlines')) delete st.gridlines;   // P10-13 : quadrillage reproduit tel quel (défauts compris)
    if (target.kind === 'shape' && st.stroke) delete st.restoreStroke;   // P9 clôture (D6) : contour reproduit, plus de mémoire
    if (target.kind === 'chart') {
      var isPie = ['pie', 'doughnut'].indexOf(target.content.chartType) !== -1;
      // les étiquettes en pourcentage n'existent que sur un camembert ou un anneau (contrat § 7.6)
      if (!isPie && st.dataLabels && /ercent/.test(st.dataLabels.content || '')) st.dataLabels.content = 'value';
      var keys = (target.content.series || []).map(function (s) { return s.seriesKey; });
      if (fmt.series && fmt.series.length && keys.length) {
        keys.forEach(function (k, i) {
          var src = fmt.series[i % fmt.series.length];
          if (!st.seriesStyles[k]) return;
          SERIES_FORMAT_KEYS.forEach(function (key) {
            if (!has(src, key)) return;
            if ((key === 'markerSizePt' || key === 'showLine') && target.content.chartType !== 'scatter') return;   // propres au nuage
            st.seriesStyles[k][key] = src[key];
          });
        });
      }
      if (isPie && fmt.series && fmt.series.length && st.sliceStyles) {
        (target.content.slices || []).forEach(function (s, i) {
          var c = fmt.series[i % fmt.series.length].color;
          if (c && st.sliceStyles[s.sliceKey]) st.sliceStyles[s.sliceKey] = { color: c };
        });
      }
    }
    return ok([{ path: 'style', value: st }]);
  }
  /** Toute une zone de texte : style de zone + clés de passage retirées (ou posées si la zone ne les porte pas). */
  function zoneChanges(target, keys) {
    var st = U.clone(target.style || {}), paras = U.clone(target.content.paragraphs);
    Object.keys(keys).forEach(function (k) {
      var v = keys[k];
      if (TEXT_ZONE_RUN_KEYS.indexOf(k) !== -1) {
        if (!isBlank(v) || has(st, k)) st[k] = v;
        paras.forEach(function (p) { p.runs.forEach(function (r) { delete r.style[k]; }); });
      } else {
        var r = TM().applyRunStyle(paras, TM().wholeRange(paras), k, v, st);
        if (!r.ok) return;
        paras = r.paragraphs;
      }
    });
    paras = U.text.normalize(paras);
    return ok([{ path: 'style', value: st }, { path: 'content.paragraphs', value: paras }]);
  }
  function applyTextFormat(target, fmt) {
    var keys = U.clone(fmt.run);
    var z = zoneChanges(target, keys);
    if (!z.ok) return z;
    var st = z.changes[0].value, paras = z.changes[1].value;
    Object.keys(fmt.style).forEach(function (k) { st[k] = U.clone(fmt.style[k]); });
    if (has(fmt.style, 'align')) paras.forEach(function (p) { delete p.align; });   // alignement de la zone source, partout
    return ok([{ path: 'style', value: st }, { path: 'content.paragraphs', value: U.text.normalize(paras) }]);
  }
  /** Style des caractères à appliquer à une sélection de texte (édition en cours) : clé → valeur effective source. */
  function runStyleOf(fmt) {
    if (fmt.kind === 'text') return U.clone(fmt.run);
    if (fmt.font) return { fontFamily: fmt.font.fontFamily, fontSizePt: fmt.font.fontSizePt };
    return null;
  }

  /* --- Modifier la casse (T05.7) ---------------------------------------------------------------- */
  var CASE_MODES = ['sentence', 'lower', 'upper', 'title', 'toggle'];
  var LETTER = /\p{L}/u;
  var SENTENCE_END = /[.!?…]/;
  /** Change la casse de la plage, caractère par caractère : chaque caractère reste dans son passage (styles conservés). */
  function changeCase(paras, rg, mode) {
    if (CASE_MODES.indexOf(mode) === -1) return fail('Casse inconnue : ' + mode + '.');
    var out = U.clone(paras), T = TM();
    for (var pi = rg.start.p; pi <= rg.end.p; pi++) {
      var p = out[pi], s = pi === rg.start.p ? rg.start.o : 0, e = pi === rg.end.p ? rg.end.o : T.paraLength(p);
      var before = T.paraText(p).slice(0, s);
      var sentenceStart = !/\S/.test(before) || SENTENCE_END.test(before.replace(/\s+$/, '').slice(-1));
      var wordStart = !before || !LETTER.test(before.slice(-1));
      var acc = 0;
      p.runs.forEach(function (r) {
        var text = '';
        Array.from(r.text).forEach(function (ch) {
          var len = ch.length, inside = acc >= s && acc < e;
          acc += len;
          var res = ch;
          if (inside) {
            if (mode === 'lower') res = ch.toLocaleLowerCase('fr');
            else if (mode === 'upper') res = ch.toLocaleUpperCase('fr');
            else if (mode === 'toggle') res = ch === ch.toLocaleUpperCase('fr') ? ch.toLocaleLowerCase('fr') : ch.toLocaleUpperCase('fr');
            else if (mode === 'title') res = LETTER.test(ch) && wordStart ? ch.toLocaleUpperCase('fr') : ch.toLocaleLowerCase('fr');
            else res = LETTER.test(ch) && sentenceStart ? ch.toLocaleUpperCase('fr') : ch.toLocaleLowerCase('fr');
          }
          if (LETTER.test(ch)) { sentenceStart = false; wordStart = false; }
          else if (SENTENCE_END.test(ch) || ch === '\n') sentenceStart = true;
          if (!LETTER.test(ch) && ch !== '\'' && ch !== '’') wordStart = true;   // « l'été » : le é suit une apostrophe, pas un début de mot
          text += res;
        });
        r.text = text;
      });
    }
    var last = rg.end.p;
    var endO = rg.end.o + (T.paraLength(out[last]) - T.paraLength(paras[last]));   // ß → SS : la plage s'allonge
    return { ok: true, paragraphs: U.text.normalize(out), range: { start: rg.start, end: { p: last, o: endO } } };
  }
  /** Casse d'un tableau : en-têtes et textes des cellules non reliées (les nombres et cellules reliées restent).
      cells (facultatif) : [{ row: rowKey | null (en-tête), col }] — sinon tout le tableau. */
  function tableCaseChanges(element, mode, cells) {
    if (CASE_MODES.indexOf(mode) === -1) return fail('Casse inconnue : ' + mode + '.');
    var inSel = function (row, col) { return !cells || cells.some(function (x) { return x.row === row && x.col === col; }); };
    var linked = {};
    (element.bindings || []).forEach(function (b) { if (b.seriesId) linked[b.bindingId] = true; });
    var conv = function (t) {
      var r = changeCase(U.text.fromPlainText(t), TM().wholeRange(U.text.fromPlainText(t)), mode);
      return U.text.toPlainText(r.paragraphs);
    };
    var changes = [];
    element.content.rows.forEach(function (r) {
      Object.keys(r.cells).forEach(function (k) {
        var cell = r.cells[k];
        if (typeof cell.value !== 'string' || !cell.value || (cell.bindingId && linked[cell.bindingId]) || !inSel(r.rowKey, k)) return;
        var v = conv(cell.value);
        if (v !== cell.value) changes.push({ path: 'content.rows.@' + r.rowKey + '.cells.' + k, value: { value: v, bindingId: cell.bindingId } });
      });
    });
    return ok(changes);
  }

  /* --- Effacer la mise en forme (T05.7) ------------------------------------------------------------ */
  /** Retire toute mise en forme des caractères de la plage ; paragraphes, puces, niveaux et alignements restent. */
  function clearRunFormatting(paras, rg, zone) {
    var cur = paras, T = TM();
    for (var i = 0; i < C.POC2.RUN_STYLE_KEYS.length; i++) {
      var r = T.applyRunStyle(cur, rg, C.POC2.RUN_STYLE_KEYS[i], null, zone);
      if (!r.ok) return r;
      cur = r.paragraphs;
    }
    return { ok: true, paragraphs: cur };
  }
  function clearFormatChanges(element) {
    if (element.kind === 'text') {
      var paras = element.content.paragraphs;
      var r = clearRunFormatting(paras, TM().wholeRange(paras), element.style || {});
      return r.ok ? ok([{ path: 'content.paragraphs', value: r.paragraphs }]) : r;
    }
    if (element.kind === 'table') {
      var st = U.clone(element.style);
      ['cellStyles', 'headerCellStyles'].forEach(function (k) { delete st[k]; });
      // Une hauteur de ligne est une dimension : effacer les couleurs ne doit pas déplacer les cellules.
      Object.keys(st.rowStyles || {}).forEach(function (k) {
        var height = st.rowStyles[k].heightPt;
        if (height !== undefined && height !== null) st.rowStyles[k] = { heightPt: height };
        else delete st.rowStyles[k];
      });
      return ok([{ path: 'style', value: st }]);
    }
    return fail('Effacer la mise en forme : zones de texte et tableaux uniquement.');
  }

  /* --- Remplacer une police (T05.7) --------------------------------------------------------------- */
  function forEachFontSlot(element, fn) {
    if (FONT_KINDS.indexOf(element.kind) !== -1 && element.style && typeof element.style.fontFamily === 'string') fn(element.style, 'fontFamily');
    if (element.kind === 'text' && Array.isArray(element.content.paragraphs)) {
      element.content.paragraphs.forEach(function (p) {
        p.runs.forEach(function (r) { if (typeof r.style.fontFamily === 'string') fn(r.style, 'fontFamily'); });
        if (p.list && typeof p.list.font === 'string') fn(p.list, 'font');
      });
    }
    if (element.kind === 'table' && element.style) {   // contrat v1.3 : police par cellule (corps et en-tête)
      var st = element.style, slot = function (cs) { if (cs && typeof cs.fontFamily === 'string') fn(cs, 'fontFamily'); };
      Object.keys(st.cellStyles || {}).forEach(function (rk) { Object.keys(st.cellStyles[rk] || {}).forEach(function (ck) { slot(st.cellStyles[rk][ck]); }); });
      Object.keys(st.headerCellStyles || {}).forEach(function (ck) { slot(st.headerCellStyles[ck]); });
    }
  }
  /** Polices utilisées dans le projet : [{ font, uses }] (nombre d'emplacements), triées par nom. */
  function listFonts(project) {
    var count = {};
    project.slides.forEach(function (s) {
      s.elements.forEach(function (e) { forEachFontSlot(e, function (o, k) { count[o[k]] = (count[o[k]] || 0) + 1; }); });
    });
    return Object.keys(count).sort(function (a, b) { return a.localeCompare(b, 'fr'); }).map(function (f) { return { font: f, uses: count[f] }; });
  }
  /** Copies des éléments touchés : [{ slideId, elementId, element }], et le nombre d'emplacements remplacés. */
  function replaceFont(project, from, to) {
    if (!from || !to || typeof to !== 'string') return fail('Polices à remplacer non indiquées.');
    if (from === to) return fail('Choisissez une police différente.');
    var touched = [], n = 0;
    project.slides.forEach(function (s) {
      s.elements.forEach(function (e) {
        var copy = U.clone(e), hit = 0;
        forEachFontSlot(copy, function (o, k) { if (o[k] === from) { o[k] = to; hit += 1; } });
        if (hit) { n += hit; touched.push({ slideId: s.slideId, elementId: e.elementId, element: copy }); }
      });
    });
    if (!n) return fail('Police « ' + from + ' » introuvable dans la présentation.');
    return { ok: true, elements: touched, count: n };
  }

  /* --- Interligne saisi (T05.6) ------------------------------------------------------------------ */
  /**
   * « 1,25 » → multiple de l'interligne simple (0,5 à 5) ; « 14 pt » → hauteur exacte des lignes (1 à 400 pt), bornes du
   * contrat § 4.3. Renvoie { mode, value }, ou null si la saisie est illisible ou hors bornes.
   */
  function parseLineSpacing(text) {
    var m = /^\s*(\d+(?:[.,]\d+)?)\s*(pt)?\s*$/i.exec(String(text === null || text === undefined ? '' : text));
    if (!m) return null;
    var v = Number(m[1].replace(',', '.')), L = C.POC2.LIMITS;
    if (m[2]) return v >= L.lineExactMin && v <= L.lineExactMax ? { mode: 'exact', value: v } : null;
    return v >= L.lineMultipleMin && v <= L.lineMultipleMax ? { mode: 'multiple', value: v } : null;
  }
  /** Libellé d'un interligne (null = simple) : « 1,5 », « 14 pt » ; inverse de parseLineSpacing. */
  function lineSpacingLabel(ls) {
    if (!ls) return '1';
    return String(ls.value).replace('.', ',') + (ls.mode === 'exact' ? ' pt' : '');
  }

  /**
   * Espacement des caractères saisi (T05.6, contrat v1.4) : « 2,5 », « -1,5 pt », « +3 » ; bornes LIMITS.letterSpacingPt*.
   * Renvoie un nombre arrondi au centième de point (précision de PowerPoint), 0 pour l'espacement normal, ou null.
   */
  function parseLetterSpacing(text) {
    var s = String(text === null || text === undefined ? '' : text).replace(String.fromCharCode(0x2212), '-');
    var m = /^\s*([+-]?)\s*(\d+(?:[.,]\d+)?)\s*(pt)?\s*$/i.exec(s);
    if (!m) return null;
    var v = Math.round(Number(m[2].replace(',', '.')) * (m[1] === '-' ? -100 : 100)) / 100, L = C.POC2.LIMITS;
    return v >= L.letterSpacingPtMin && v <= L.letterSpacingPtMax ? v + 0 : null;
  }
  /** Libellé d'un espacement : « 0 », « 1,5 pt », « -3 pt ». */
  function letterSpacingLabel(v) {
    return !v ? '0' : String(v).replace('.', ',') + ' pt';
  }

  /* --- Presse-papiers vers une autre application (T05.1) ------------------------------------------- */
  var FONT_SAFE = /^[^"\\<>{};]{1,64}$/;
  var HEX6 = /^#[0-9A-Fa-f]{6}$/;
  function esc(t) { return U.escapeHtml(t); }
  /**
   * HTML mis en forme d'un texte multistyle (Word, Outlook, Excel) : un <p> par paragraphe, un <span> par passage, styles
   * en ligne construits seulement à partir de valeurs contrôlées (police du contrat, couleurs #RRGGBB, nombres).
   * Puces et numéros écrits en tête de paragraphe, tels qu'affichés.
   */
  function paragraphsToHtml(paras, zone) {
    var z = zone || {}, markers = DM.workspace.textRender ? DM.workspace.textRender.listMarkers(paras) : paras.map(function () { return null; });
    var T = TM();
    return paras.map(function (p, i) {
      var pst = [];
      var align = p.align || z.align;
      if (align && C.TEXT_ALIGNS.indexOf(align) !== -1) pst.push('text-align:' + align);
      if (p.level) pst.push('margin-left:' + (27 * p.level) + 'pt');
      // interligne et espacements (T05.6) : Word et Outlook lisent un pourcentage comme un multiple, des pt comme « exactement »
      var ls = p.lineSpacing;
      if (ls && typeof ls.value === 'number' && isFinite(ls.value)) pst.push('line-height:' + (ls.mode === 'exact' ? ls.value + 'pt' : Math.round(ls.value * 100) + '%'));
      if (typeof p.spaceBeforePt === 'number' && isFinite(p.spaceBeforePt)) pst.push('margin-top:' + p.spaceBeforePt + 'pt');
      if (typeof p.spaceAfterPt === 'number' && isFinite(p.spaceAfterPt)) pst.push('margin-bottom:' + p.spaceAfterPt + 'pt');
      var body = p.runs.map(function (r) {
        var s = [], k = function (key) { return T.effective(r.style, key, z); };
        var font = k('fontFamily'), size = k('fontSizePt'), color = k('color'), hl = k('highlightColor');
        if (font && FONT_SAFE.test(font)) s.push('font-family:\'' + font + '\'');
        if (typeof size === 'number' && isFinite(size)) s.push('font-size:' + size + 'pt');
        if (k('bold')) s.push('font-weight:bold');
        if (k('italic')) s.push('font-style:italic');
        var deco = (k('underline') ? 'underline ' : '') + (k('strike') ? 'line-through' : '');
        if (deco.trim()) s.push('text-decoration:' + deco.trim());
        if (color && HEX6.test(color)) s.push('color:' + color);
        if (hl && HEX6.test(hl)) s.push('background-color:' + hl);
        var ls = k('letterSpacingPt');   // v1.4 (T05.6)
        if (typeof ls === 'number' && isFinite(ls) && ls) s.push('letter-spacing:' + ls + 'pt');
        if (k('shadow') === true) s.push('text-shadow:2.12pt 2.12pt 3pt rgba(0,0,0,0.43)');
        var t = esc(r.field ? U.formatTextField(r.field) : r.text).replace(/\n/g, '<br>');
        var b = k('baseline');
        if (b === 'super' || b === 'sub') t = '<' + (b === 'super' ? 'sup' : 'sub') + '>' + t + '</' + (b === 'super' ? 'sup' : 'sub') + '>';
        return s.length ? '<span style="' + s.join(';') + '">' + t + '</span>' : t;
      }).join('');
      var marker = markers[i] ? esc(markers[i]) + '&nbsp;' : '';
      return '<p' + (pst.length ? ' style="' + pst.join(';') + '"' : '') + '>' + marker + (body || '<br>') + '</p>';
    }).join('');
  }

  DM.workspace = DM.workspace || {};
  DM.workspace.formatOps = Object.freeze({
    paragraphsToHtml: paragraphsToHtml,
    parseLineSpacing: parseLineSpacing, lineSpacingLabel: lineSpacingLabel,
    parseLetterSpacing: parseLetterSpacing, letterSpacingLabel: letterSpacingLabel,
    STYLE_KEYS: STYLE_KEYS, CASE_MODES: CASE_MODES,
    extractFormat: extractFormat, applyFormat: applyFormat, describeFormat: describeFormat, runStyleOf: runStyleOf,
    changeCase: changeCase, tableCaseChanges: tableCaseChanges,
    clearRunFormatting: clearRunFormatting, clearFormatChanges: clearFormatChanges,
    listFonts: listFonts, replaceFont: replaceFont
  });
})(window.DeckMaker = window.DeckMaker || {});
