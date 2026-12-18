/* ==========================================================================
   Trame — P10-21 : APPLICATION des thèmes enregistrés (catalogue partagé P10-14 / P10-15 / P10-16) à un tableau ou à un graphique.
   Moteur UNIQUE et PUR : utilisé par la galerie du bouton « Thèmes » et par « Appliquer au tableau » de l'éditeur. Il calcule le style
   complet suivant et le renvoie comme UNE opération { ok, path: 'style', value } : un seul pas d'annulation, atomique (le Workspace valide
   le contrat avant d'écrire ; un échec n'écrit rien). Apparence seulement : jamais contenu, formules, liaisons, séries, dates, axes (bornes,
   formats, titres), types de graphique.
   Priorité des personnalisations manuelles : un thème n'écrit une propriété que si elle n'a pas de valeur manuelle. La trace facultative
   style.appliedTheme = { kind, id, owned: [{ p: chemin, h: existait, o: ancienne valeur, v: valeur du thème }] } mémorise exactement ce
   que le thème a écrit : appliquer un autre thème retire d'abord les valeurs du précédent ENCORE intactes (une valeur modifiée depuis à
   la main est devenue manuelle et reste), puis pose le nouveau thème. Sans trace (anciens objets), tout l'existant est conservé.
   Tableaux : fond / texte / taille de BASE = couche thème historique (P5-04 : toujours réécrite, taille gardée si absente, sans trace) ;
   la grille d'aperçu 5 × 6 du thème (cells) est reportée par ZONES, comme les styles de tableau Office : 1re ligne, dernière
   ligne (3 lignes au moins), 1re colonne, dernière colonne (3 colonnes au moins), corps identique s'il tient dans l'aperçu, sinon alterné
   (bandes) ; un tableau 5 × 6 reçoit exactement l'aperçu. Manuel = style de cellule existant, ou style de LIGNE pour fond / texte / gras.
   Graphiques : traduction du fragment de style P10-15 (mêmes règles que l'aperçu theme-charts.js › previewElement). Manuel = valeur
   présente qui diffère de la valeur par défaut d'un graphique neuf (contracts.defaultChartStyle).
   ========================================================================== */
(function (DM) {
  'use strict';
  DM.workspace = DM.workspace || {};
  var ROWS = 5, COLS = 6, MAX_OWNED = 50000;
  var CELL_KEYS = ['background', 'color', 'bold', 'fontSizePt', 'align', 'borders', 'fontFamily'];
  var ROW_KEYS = ['background', 'color', 'bold'];   // propriétés qu'un style de LIGNE manuel peut porter (priorité ligne > thème)
  var ID = /^[a-z0-9-]{1,64}$/;

  function C() { return DM.contracts; }
  function U() { return DM.utils; }   // contrôle de la trace (contre-audit V108)
  function clone(o) { return o === undefined ? undefined : JSON.parse(JSON.stringify(o)); }
  function same(a, b) { return JSON.stringify(a) === JSON.stringify(b); }
  function isObj(o) { return !!o && typeof o === 'object' && !Array.isArray(o); }
  function hex(v) { return typeof v === 'string' && /^#[0-9A-Fa-f]{6}$/.test(v) ? v.toUpperCase() : null; }
  function fail(message) { return { ok: false, message: message }; }
  var BAD_TRACE = 'Trace du thème précédent invalide : aucune modification.';
  /** Aucune exception ne sort du moteur : échec propre, rien n'est écrit (le style est calculé sur une copie). */
  function guarded(fn) { return function (el, theme) { try { return fn(el, theme); } catch (e) { return fail('Thème non appliqué : aucune modification.'); } }; }

  // Contre-audit V108 : propriétés PROPRES seulement (jamais le prototype) ; les chemins sont en plus filtrés par la liste blanche du contrat.
  function own(o, k) { return isObj(o) && Object.prototype.hasOwnProperty.call(o, k); }
  function get(o, p) { for (var i = 0; i < p.length; i++) { if (!own(o, p[i])) return undefined; o = o[p[i]]; } return o; }
  function put(o, p, v) {
    for (var i = 0; i < p.length - 1; i++) { if (!own(o, p[i]) || !isObj(o[p[i]])) o[p[i]] = {}; o = o[p[i]]; }
    o[p[p.length - 1]] = clone(v);
  }
  function drop(o, p) {   // retire la propriété puis les objets devenus vides (jamais la racine du style)
    var chain = [o];
    for (var i = 0; i < p.length - 1; i++) { if (!own(o, p[i])) return; o = o[p[i]]; if (!isObj(o)) return; chain.push(o); }
    if (!own(o, p[p.length - 1])) return;
    delete o[p[p.length - 1]];
    for (var j = chain.length - 1; j > 0; j--) { if (Object.keys(chain[j]).length) break; delete chain[j - 1][p[j - 1]]; }
  }

  /** Retire du style les valeurs du thème précédent encore intactes (valeur d'origine restaurée) ; renvoie le nombre de valeurs devenues manuelles.
      Contre-audit V108 : seuls les chemins de la liste blanche du genre (utils.appliedThemePathOk, contrats.js) sont restaurés ; table() / chart() refusent
      d'abord toute trace invalide (aucune modification). */
  function unapply(st, kind) {
    var rec = st.appliedTheme, changed = 0;
    delete st.appliedTheme;
    if (!isObj(rec) || !Array.isArray(rec.owned)) return 0;
    kind = kind || rec.kind;
    for (var i = rec.owned.length - 1; i >= 0; i--) {
      var w = rec.owned[i];
      if (!isObj(w) || !U().appliedThemePathOk(kind, w.p)) continue;
      if (!same(get(st, w.p), w.v)) { changed++; continue; }   // modifiée depuis : personnalisation manuelle, conservée
      if (w.h) put(st, w.p, w.o); else drop(st, w.p);
    }
    return changed;
  }
  /** Pose les écritures prévues (chemin, valeur) et construit la trace. */
  function write(st, kind, id, writes) {
    var owned = [];
    writes.forEach(function (w) {
      if (!U().appliedThemePathOk(kind, w.p)) return;   // jamais hors liste blanche (cohérence avec le contrat)
      var cur = get(st, w.p);
      if (same(cur, w.v)) return;
      owned.push(cur === undefined ? { p: w.p, h: false, v: clone(w.v) } : { p: w.p, h: true, o: clone(cur), v: clone(w.v) });
      put(st, w.p, w.v);
    });
    if (owned.length > MAX_OWNED) return false;
    if (owned.length) st.appliedTheme = { kind: kind, id: id, owned: owned };
    return true;
  }

  /* ---- tableaux ------------------------------------------------------------------------------------------------------------------------ */
  /** Zone de l'aperçu (0..size-1) pour l'indice i d'un tableau de n lignes / colonnes. */
  function zone(i, n, size) {
    if (i === 0) return 0;
    if (n >= 3 && i === n - 1) return size - 1;
    var k = i - 1, body = n >= 3 ? n - 2 : n - 1;
    return 1 + (body <= size - 2 ? k : k % 2);
  }
  function coveredCells(content) {
    var cov = {}, rows = content.rows || [], cols = content.columns || [];
    (content.merges || []).forEach(function (m) {
      var r0 = rows.map(function (r) { return r.rowKey; }).indexOf(m.rowKey), c0 = cols.map(function (c) { return c.columnKey; }).indexOf(m.columnKey);
      if (r0 < 0 || c0 < 0) return;
      for (var r = r0; r < r0 + (m.rowSpan || 1); r++) for (var c = c0; c < c0 + (m.colSpan || 1); c++) if (r !== r0 || c !== c0) cov[r + '|' + c] = true;
    });
    return cov;
  }
  function table(el, theme) {
    if (!el || el.kind !== 'table' || !isObj(el.style) || !isObj(el.content)) return fail('Thème de tableau : sélectionnez un tableau.');
    if (!isObj(theme) || !hex(theme.bodyBackground) || !hex(theme.bodyColor)) return fail('Thème de tableau invalide : aucune modification.');
    var size = theme.fontSizePt, L = C().LIMITS;
    if (size !== undefined && size !== null && !(typeof size === 'number' && size >= L.fontSizePtMin && size <= L.fontSizePtMax)) return fail('Taille de thème invalide : aucune modification.');
    if (theme.cells !== undefined && !(Array.isArray(theme.cells) && theme.cells.length === ROWS * COLS)) return fail('Styles individuels du thème invalides : aucune modification.');
    var st = clone(el.style), id = typeof theme.id === 'string' && ID.test(theme.id) ? theme.id : 'theme';
    if (U().appliedThemeErrors(st.appliedTheme, 'table').length) return fail(BAD_TRACE);
    unapply(st, 'table');
    // base du tableau (P5-04, inchangé) : couche « thème » réécrite par tout thème de tableau, sans trace ; taille conservée si le thème n'en a pas
    st.bodyBackground = hex(theme.bodyBackground); st.bodyColor = hex(theme.bodyColor);
    if (typeof size === 'number') st.fontSizePt = size;
    ['headerBackground', 'headerColor', 'headerBold', 'headerCellStyles', 'bodyBandBackground'].forEach(function (k) { delete st[k]; });   // comme customizeOps.applyTableTheme (P5-04)
    st.showHeader = false; st.zebra = false;
    var writes = [], kept = 0;
    if (theme.cells) {
      var rows = el.content.rows || [], cols = el.content.columns || [], cov = coveredCells(el.content), rs = st.rowStyles || {}, cs = st.cellStyles || {};
      rows.forEach(function (row, i) {
        cols.forEach(function (col, j) {
          if (cov[i + '|' + j]) return;
          var tc = theme.cells[zone(i, rows.length, ROWS) * COLS + zone(j, cols.length, COLS)];
          if (!isObj(tc)) return;
          var own = (cs[row.rowKey] || {})[col.columnKey] || {}, rowOwn = rs[row.rowKey] || {};
          CELL_KEYS.forEach(function (k) {
            var v = tc[k];
            if (v === undefined || v === null) return;   // « Sans fond » (null) : la cellule garde le fond du tableau (le contrat de cellule n'a pas de « transparent »)
            if (own[k] !== undefined || (ROW_KEYS.indexOf(k) !== -1 && rowOwn[k] !== undefined && rowOwn[k] !== null)) { kept++; return; }   // manuel prioritaire
            writes.push({ p: ['cellStyles', row.rowKey, col.columnKey, k], v: v });
          });
        });
      });
    }
    if (!write(st, 'table', id, writes)) return fail('Tableau trop grand pour mémoriser le thème : aucune modification.');
    return { ok: true, path: 'style', value: st, kept: kept };
  }

  /* ---- graphiques ---------------------------------------------------------------------------------------------------------------------- */
  var LINE_TYPES = ['line', 'area', 'scatter'];
  function chartDefault(el, p) {   // valeur d'un graphique neuf (contracts.defaultChartStyle) ; undefined = absente par défaut
    var K = C(), top = p[0];
    if (top === 'seriesStyles' || top === 'sliceStyles') {
      if (p[2] === 'color') {
        var list = top === 'seriesStyles' ? (el.content.series || []).map(function (s) { return s.seriesKey; }) : (el.content.slices || []).map(function (s) { return s.sliceKey; });
        var i = list.indexOf(p[1]);
        return i < 0 ? undefined : (K.CHART_PALETTE[i] || K.CHART_OTHER_COLOR);
      }
      if (top === 'seriesStyles' && p[2] === 'lineWidthPt') return 2;
      if (top === 'seriesStyles' && p[2] === 'showMarkers') return false;
      return undefined;
    }
    if (p.length === 1) return { fontFamily: 'Calibri', fontSizePt: 11, background: null, showGridlines: true }[top];
    return undefined;
  }
  function chart(el, theme) {
    if (!el || el.kind !== 'chart' || !isObj(el.style) || !isObj(el.content)) return fail('Thème graphique : sélectionnez un graphique.');
    if (!isObj(theme) || !isObj(theme.style)) return fail('Thème graphique invalide : aucune modification.');
    var s = theme.style, st = clone(el.style), id = typeof theme.id === 'string' && ID.test(theme.id) ? theme.id : 'theme', writes = [], kept = 0;
    if (U().appliedThemeErrors(st.appliedTheme, 'chart').length) return fail(BAD_TRACE);
    unapply(st, 'chart');
    var leaf = function (p, v) { if (v !== undefined) writes.push({ p: p, v: v }); };
    var leaves = function (base, obj) { if (isObj(obj)) Object.keys(obj).forEach(function (k) { leaf(base.concat(k), obj[k]); }); };
    // palette → couleurs des séries / parts par indice (comme l'aperçu P10-15)
    var pal = Array.isArray(s.palette) && s.palette.length ? s.palette : null, series = el.content.series || [], slices = el.content.slices || [];
    if (pal) {
      series.forEach(function (x, i) { leaf(['seriesStyles', x.seriesKey, 'color'], pal[i % pal.length]); });
      slices.forEach(function (x, i) { leaf(['sliceStyles', x.sliceKey, 'color'], pal[i % pal.length]); });
    }
    series.forEach(function (x) {   // épaisseur et marqueurs : séries tracées en ligne seulement
      var ss = (st.seriesStyles || {})[x.seriesKey] || {}, t = ss.chartType || el.content.chartType;
      if (LINE_TYPES.indexOf(t) === -1) return;
      leaf(['seriesStyles', x.seriesKey, 'lineWidthPt'], s.lineWidthPt);
      if (t !== 'area') { leaf(['seriesStyles', x.seriesKey, 'showMarkers'], s.showMarkers); leaf(['seriesStyles', x.seriesKey, 'markerSizePt'], s.markerSizePt); }
    });
    ['background', 'backgroundOpacity', 'frameBorder', 'fontFamily', 'fontSizePt', 'gapWidthPct', 'showGridlines'].forEach(function (k) { leaf([k], s[k]); });
    leaves(['titleStyle'], s.titleStyle); leaves(['legendStyle'], s.legendStyle);
    ['axisX', 'axisY'].forEach(function (a) { if (isObj(s[a]) && isObj(st[a])) leaves([a, 'labelStyle'], s[a].labelStyle); });   // apparence des libellés seulement
    if (isObj(s.plotArea)) leaves(['plotArea'], s.plotArea);
    if (isObj(s.gridlines)) ['value', 'category'].forEach(function (r) { leaves(['gridlines', r], s.gridlines[r]); });
    if (isObj(s.dataLabels) && (isObj(st.dataLabels) || s.dataLabels.show !== undefined)) leaves(['dataLabels'], s.dataLabels);   // étiquettes globales : « show » obligatoire
    if (isObj(s.description) && isObj(st.description)) {   // jamais le texte ; afficher seulement une description qui a un texte
      leaf(['description', 'position'], s.description.position); leaves(['description', 'style'], s.description.style);
      if (s.description.show !== undefined && typeof st.description.text === 'string' && st.description.text.trim()) leaf(['description', 'show'], s.description.show);
    }
    writes = writes.filter(function (w) {
      var cur = get(st, w.p);
      if (cur === undefined || cur === null || same(cur, chartDefault(el, w.p))) return true;
      kept++;   // valeur manuelle (différente du défaut et non posée par le thème précédent) : prioritaire
      return false;
    });
    if (!write(st, 'chart', id, writes)) return fail('Graphique trop complexe pour mémoriser le thème : aucune modification.');
    return { ok: true, path: 'style', value: st, kept: kept };
  }

  DM.workspace.themeApply = Object.freeze({ table: guarded(table), chart: guarded(chart), zone: zone, unapply: unapply, ROWS: ROWS, COLS: COLS });
})(window.DeckMaker = window.DeckMaker || {});
