/* =============================================================================
   DECK MAKER — RENDU DES GRAPHIQUES (TASK 07, Agent 2)
   -----------------------------------------------------------------------------
   Fichier  : static/js/atelier/chart-render.js
   Rôle     : fonction PURE de rendu SVG d'un graphique (coordonnées en pt), selon le
              contrat POC2_CONTRAT_COMMUN.md v1.2, § 7 :
              - courbes, histogrammes, barres, aires (rendu poc-1 repris à l'identique) ;
              - graphique combiné (seriesStyles[k].chartType) et axe secondaire (axis, axisY2) ;
              - camembert, anneau et demi-anneau (slices, sliceStyles, pie ; pie.arc « half », P6-15) ;
              - nuage de points XY (xKind « number », x et y numériques) ;
              - étiquettes de données (style.dataLabels et surcharges par série) ;
              - titres d'axes (axisX.title, axisY.title, axisY2.title).
   Publie   : DeckMaker.workspace.charts.render(body, element)
   Appelé   : par workspace-render.js (renderChart délègue ici).
   ========================================================================== */
(function (DM) {
  'use strict';

  var C = DM.contracts;
  var U = DM.utils;
  var SVGNS = 'http://www.w3.org/2000/svg';
  var MONTH_FMT = new Intl.DateTimeFormat('fr-FR', { month: 'short', year: '2-digit', timeZone: 'UTC' });
  var PIE_TYPES = ['pie', 'doughnut'];

  /* --- Aides ------------------------------------------------------------------ */
  function svg(tag, attrs) {
    var n = document.createElementNS(SVGNS, tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (attrs[k] !== null && attrs[k] !== undefined) n.setAttribute(k, attrs[k]);
    });
    return n;
  }
  function text(parent, attrs, value) {
    var t = svg('text', attrs);
    t.textContent = value;
    parent.appendChild(t);
    return t;
  }
  function fontStack(name) {
    return name ? '"' + String(name).replace(/["\\]/g, '') + '", Calibri, "Segoe UI", Arial, sans-serif' : 'var(--dm-font-family-slide)';
  }
  function truncate(value, maxChars) {
    var s = String(value === null || value === undefined ? '' : value);
    return s.length > maxChars ? s.slice(0, Math.max(1, maxChars - 1)) + '…' : s;
  }
  function textWidth(value, fs) { return String(value).length * fs * 0.54; } // estimation suffisante pour la mise en page
  function num(v) { return typeof v === 'number' && isFinite(v); }
  function slideSize() {
    var R = DM.workspace && DM.workspace.render;
    return R && typeof R.slideSize === 'function' ? R.slideSize() : { widthPt: C.SLIDE.widthPt, heightPt: C.SLIDE.heightPt };
  }
  /** Couleur de texte lisible sur un fond #RRGGBB (étiquettes posées dans une barre ou une part). */
  function contrastOn(hex) {
    var m = /^#([0-9A-Fa-f]{6})$/.exec(String(hex || ''));
    if (!m) return '#FFFFFF';
    var v = parseInt(m[1], 16), r = (v >> 16) & 255, g = (v >> 8) & 255, b = v & 255;
    return (0.299 * r + 0.587 * g + 0.114 * b) > 160 ? '#101828' : '#FFFFFF';
  }

  function niceStep(range, targetTicks) {
    var raw = range / Math.max(1, targetTicks);
    var mag = Math.pow(10, Math.floor(Math.log10(raw)));
    var norm = raw / mag;
    var step = norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10;
    return step * mag;
  }

  /** D6.2 : intervalle personnalisé valide (fini, > 0, au plus 200 graduations), sinon null (automatique). Parité : export_graphiques.py › pas_valide. */
  function validStep(step, lo, hi) {
    return typeof step === 'number' && isFinite(step) && step > 0 && isFinite(lo) && isFinite(hi) && hi > lo && step <= hi - lo && (hi - lo) / step <= 200 ? step : null;
  }
  function computeScale(values, includeZero, minOverride, maxOverride, exactTicks, stepOverride) {
    var min = Math.min.apply(null, values);
    var max = Math.max.apply(null, values);
    if (includeZero) { min = Math.min(0, min); max = Math.max(0, max); }
    if (typeof minOverride === 'number') min = minOverride;
    if (typeof maxOverride === 'number') max = maxOverride;
    // D10 : une seule borne manuelle incompatible avec les données → seule la borne AUTOMATIQUE s'ajuste (± 1) ; les deux bornes manuelles
    // incompatibles (min ≥ max) → échelle marquée invalide (géométrie finie, jamais NaN) et message explicite, aucune borne modifiée en silence
    var minManual = typeof minOverride === 'number' && isFinite(minOverride), maxManual = typeof maxOverride === 'number' && isFinite(maxOverride), invalid = false;
    // garde-fou numérique : écart adapté à l'ordre de grandeur (≥ 1, ou 0,1 % de la valeur) pour que la borne calculée soit représentable
    var gapOf = function (x) { return Math.max(1, Math.abs(x) * 1e-3); };
    if (minManual && maxManual && min >= max) { invalid = true; max = min + gapOf(min); }
    else if (!(max > min)) { if (minManual) max = min + gapOf(min); else if (maxManual) min = max - gapOf(max); else { var gg = gapOf(min); min -= gg; max += gg; } }
    if (!(isFinite(min) && isFinite(max) && max > min)) { invalid = true; min = 0; max = 1; }   // échelle non représentable : message, jamais NaN / Infinity
    var step = validStep(stepOverride, min, max) || niceStep(max - min, 4);
    var lo = minManual ? min : Math.floor(min / step) * step;
    var hi = maxManual ? max : Math.ceil(max / step) * step;
    var ticks = [];
    // P10-11 (axe X numérique) : graduations exactement depuis la limite manuelle (jamais arrondies au multiple du pas, donc jamais hors limites)
    // P10-12 (D3-A) : hors ancrage exact (axe X numérique à borne manuelle), graduations = multiples de l'intervalle COMPRIS dans [min ; max]
    // (minimum manuel 0,3 et intervalle 1 → 1, 2, 3, 4 : jamais 0) ; aucune borne n'est modifiée
    var start = exactTicks ? lo : Math.ceil(lo / step - 1e-9) * step + 0;   // « + 0 » : jamais de zéro négatif (libellé « -0 »)
    for (var v = start, k = 0; v <= hi + step * 1e-6 && k < 1000; k++, v = start + k * step) ticks.push(exactTicks ? +v.toFixed(10) : Math.round(v / step) * step + 0);
    if (!ticks.length) ticks.push(lo, hi);   // aucun multiple dans la fenêtre : les deux bornes (jamais une liste vide)
    return { min: lo, max: hi, ticks: ticks, invalid: invalid };
  }

  /** P10-12 (axe Y) : intervalle principal personnalisé (style.axisY.ticks.majorStep) ou undefined (automatique). */
  function yMajorStep(ax) { return ax && ax.ticks && typeof ax.ticks === 'object' && typeof ax.ticks.majorStep === 'number' ? ax.ticks.majorStep : undefined; }
  /** P10-12 : valeurs des graduations secondaires de l'axe Y selon style.axisY.ticks.minorMode (none | auto | custom). Absent : intervalle valide =
      custom, sinon aucune (modifier le principal n'active jamais le secondaire). Auto = moitié de l'intervalle principal ; jamais sur une graduation principale. */
  /* P10-12 (D3-D) : état EFFECTIF des graduations secondaires { mode, values } — mode « custom » (intervalle personnalisé appliqué), « auto »,
     « none », « fallback » (intervalle personnalisé devenu incompatible : repli automatique RÉELLEMENT dessiné, réglage conservé) ou
     « impossible » (repli automatique non calculable : aucune graduation dessinée). Parité : export_graphiques.py › mineur_y. */
  function yMinorInfo(sc, ax) {
    var t = ax && ax.ticks && typeof ax.ticks === 'object' ? ax.ticks : null;
    if (!t) return { mode: 'none', values: [] };
    var mode = t.minorMode;
    if (mode === undefined || mode === null) mode = validStep(t.minorStep, sc.min, sc.max) ? 'custom' : 'none';
    var step = null, auto = false;
    var autoStep = function () {   // convention existante : moitié de l'intervalle principal effectif
      return sc.ticks.length > 1 ? validStep((sc.ticks[1] - sc.ticks[0]) / 2, sc.min, sc.max) : null;
    };
    if (mode === 'custom') {
      step = validStep(t.minorStep, sc.min, sc.max);
      if (!step) { step = autoStep(); auto = true; mode = step ? 'fallback' : 'impossible'; }
    } else if (mode === 'auto') { step = autoStep(); auto = true; }
    var out = [];
    var first = step ? Math.ceil(sc.min / step - 1e-9) * step + 0 : 0;   // D3-A : secondaires aussi ancrées sur les multiples, dans [min ; max]
    if (step) for (var v = first, k = 0; v <= sc.max + step * 1e-6 && k < 1000; k++, v = first + k * step) {
      if (auto && sc.ticks.some(function (tv) { return Math.abs(tv - v) < step * 1e-6; })) continue;
      out.push(v);
    }
    return { mode: mode, values: out };
  }
  function yMinorValues(sc, ax) { return yMinorInfo(sc, ax).values; }

  /* P10-13 : quadrillage. Réglages VISUELS propres à chaque axe — style.gridlines.value (axe des valeurs) et style.gridlines.category
     (axe des abscisses : catégories, dates ou X numérique) — indépendants des réglages des axes, qui restent la seule référence des positions.
     Affichage : axe des valeurs = style.showGridlines (propriété historique, défaut oui) ; axe des abscisses = gridlines.category.show (défaut non).
     Défauts = rendu historique exact (couleur du jeton, 0,75 pt, trait continu, opacité pleine). Parité : export_graphiques.py › grille_cfg. */
  var GRID_WIDTH = 0.75, GRID_OPACITY = { full: 1, medium: 0.65, light: 0.35 };
  function gridCfg(st, role) {
    var all = st && st.gridlines && typeof st.gridlines === 'object' ? st.gridlines : {}, g = all[role] && typeof all[role] === 'object' ? all[role] : {};
    return { show: role === 'value' ? !st || st.showGridlines !== false : g.show === true, minor: g.minor === true,
      color: typeof g.color === 'string' ? g.color : null, widthPt: num(g.widthPt) && g.widthPt > 0 ? g.widthPt : GRID_WIDTH,
      dash: g.dash === 'dash' || g.dash === 'dot' ? g.dash : 'solid', intensity: GRID_OPACITY[g.intensity] !== undefined ? g.intensity : 'full',
      every: num(g.every) && g.every >= 1 ? Math.floor(g.every) : 1 };
  }
  /** Une ligne du quadrillage. Réglage par défaut : élément identique au rendu historique (classe seule, couleur et épaisseur du jeton). */
  function gridLine(parent, cfg, role, minor, a) {
    a['class'] = minor ? 'dm-workspace-chart__gridminor' : 'dm-workspace-chart__grid';
    a['data-dm-grid'] = role + (minor ? '-minor' : '');
    var css = [], w = cfg.widthPt;
    if (cfg.color) css.push('stroke:' + cfg.color);
    if (w !== GRID_WIDTH) css.push('stroke-width:' + w);
    if (GRID_OPACITY[cfg.intensity] < 1) css.push('stroke-opacity:' + GRID_OPACITY[cfg.intensity]);
    if (cfg.dash === 'dash') css.push('stroke-dasharray:' + 4 * w + ' ' + 3 * w);   // DrawingML « dash » (4:3)
    else if (cfg.dash === 'dot') css.push('stroke-dasharray:' + w + ' ' + w);       // DrawingML « sysDot » (1:1)
    if (css.length) a.style = css.join(';');
    parent.appendChild(svg('line', a));
  }
  /** P11-29 : trait d'un axe (style.axisX / axisY / axisY2 .line = { show, color, widthPt, dash }, tout facultatif). Sans réglage : trait historique
      (classe CSS, 0,9 px) ; `defShow` = présence historique du trait. Le trait seul : graduations, valeurs, titres, échelles et quadrillage inchangés.
      Parité : export_graphiques.py › ligne_axe. */
  function axisLine(parent, ax, defShow, a) {
    var l = ax && ax.line && typeof ax.line === 'object' ? ax.line : null;
    if (!(l && typeof l.show === 'boolean' ? l.show : defShow)) return;
    a['class'] = 'dm-workspace-chart__axis';
    a['data-dm-axis-line'] = '1';
    if (l) {
      var css = [], w = typeof l.widthPt === 'number' ? l.widthPt : null;
      if (l.color) css.push('stroke:' + l.color);
      if (w !== null) css.push('stroke-width:' + w);
      if (l.dash === 'dash') css.push('stroke-dasharray:' + 4 * (w || 0.9) + ' ' + 3 * (w || 0.9));
      else if (l.dash === 'dot') css.push('stroke-dasharray:' + (w || 0.9) + ' ' + (w || 0.9));
      if (css.length) a.style = css.join(';');
    }
    parent.appendChild(svg('line', a));
  }
  /** Lignes intermédiaires d'un axe de VALEURS : positions des graduations secondaires effectives de l'axe (personnalisées, auto ou repli
      D3-D) ou, sans graduation secondaire, moitié de l'intervalle principal (convention existante). Proposées seulement si PowerPoint peut les
      reproduire fidèlement : intervalle secondaire personnalisé valide, ou intervalle principal fixé (menu Axes) ; sinon null (indisponible).
      Jamais sur une ligne principale. Parité : export_graphiques.py › pas_grille_mineure. */
  function valueGridMinor(sc, ax) {
    var info = yMinorInfo(sc, ax), majorFixed = validStep(yMajorStep(ax), sc.min, sc.max) !== null;
    if (info.mode !== 'custom' && !majorFixed) return null;
    var vals = info.mode === 'custom' || info.mode === 'fallback' || info.mode === 'auto' ? info.values : yMinorInfo(sc, { ticks: { minorMode: 'auto' } }).values;
    var eps = (sc.max - sc.min) * 1e-9;
    return vals.filter(function (v) { return !sc.ticks.some(function (t) { return Math.abs(t - v) <= eps; }); });
  }
  /** Nuage de points, axe X numérique : graduations secondaires de l'axe (personnalisées, sinon moitié de l'intervalle principal), depuis
      le minimum comme les marques de l'axe ; jamais sur une ligne principale. Parité : export (c:minorUnit de l'axe X). */
  function scatterGridMinorX(scX, axisX) {
    var tk = axisX && axisX.ticks && typeof axisX.ticks === 'object' ? axisX.ticks : {}, mm = tk.minorMode;
    if (mm === undefined || mm === null) mm = validStep(tk.minorStep, scX.min, scX.max) ? 'custom' : 'auto';
    var step = mm === 'custom' ? validStep(tk.minorStep, scX.min, scX.max) : null;
    if (!step && scX.ticks.length > 1) step = validStep((scX.ticks[1] - scX.ticks[0]) / 2, scX.min, scX.max);
    var out = [], eps = (scX.max - scX.min) * 1e-9;
    if (step) for (var v = scX.min, k = 0; v <= scX.max + step * 1e-6 && k < 1000; k++, v = scX.min + k * step) {
      if (!scX.ticks.some(function (t) { return Math.abs(t - v) <= Math.max(eps, step * 1e-6); })) out.push(v);
    }
    return out;
  }
  /** Dates écrites comme dates sur un axe de catégories à l'export (parité export_graphiques.py › dates_cat) : PowerPoint en fait un axe de
      dates automatique et trace une ligne à chaque date en ignorant c:tickMarkSkip (mesuré) → une ligne par observation, sans intermédiaires. */
  function dateCategoryAxis(content, axisX, cats) {
    var A = DM.workspace && DM.workspace.axisX;
    return content.xKind === 'date' && !!axisX && (axisX.labelFormat !== undefined || axisX.timeScale === 'index') &&
      !!A && cats.length > 0 && cats.every(function (c) { return A.dayNumber(String(c)) !== null; });
  }
  /** Axe de dates natif : lignes intermédiaires seulement si l'axe X porte un intervalle secondaire exporté (minorStep + unité). */
  function dateGridMinorOk(axisX) {
    var t = axisX && axisX.ticks && typeof axisX.ticks === 'object' ? axisX.ticks : {};
    return false;   // P10-13 (D2) : aucune condition fiable d'équivalence Trame / PowerPoint (graduations choisies parmi les observations, c:minorUnit calendaire natif) : désactivé
  }
  /** Axe de catégories TEXTE : PowerPoint trace une ligne toutes les N catégories (c:tickMarkSkip, libellés inchangés) aux limites de bandes
      k = 0, N, 2N, … ≤ n, et les lignes intermédiaires au CENTRE de la catégorie médiane de chaque intervalle (k = N/2, 3N/2, …) : seulement
      pour N impair (N pair : le milieu tombe sur une limite et PowerPoint n'en trace aucune) — mesuré dans PowerPoint réel pour N = 1 à 4.
      posK(k) : position d'une limite de bande (k en nombre de catégories depuis le début). */
  function categoryGridPositions(n, every, minor, posK) {
    var major = [], mid = [];
    for (var k = 0; k <= n + 1e-9 && major.length < 2000; k += every) major.push(posK(k));
    if (minor && every % 2 === 1) for (var k2 = every / 2; k2 <= n + 1e-9 && mid.length < 2000; k2 += every) mid.push(posK(k2));
    return { major: major, minor: mid };
  }

  /** Libellé d'une catégorie ; axisX.format.kind « text » sur un axe de dates = date brute (AAAA-MM-JJ). */
  function formatCategory(x, xKind, axisX) {
    var raw = axisX && axisX.format && axisX.format.kind === 'text';
    var AX = DM.workspace && DM.workspace.axisX;   // P10-11 : labelFormat facultatif (absent = rendu historique), libellés seulement
    if (AX && axisX && axisX.labelFormat) {
      if (xKind === 'date' && !raw) { var dn = AX.dayNumber(String(x)); if (dn !== null) return AX.formatDate(dn, axisX.labelFormat); }
      else if (xKind === 'category') return AX.formatCategory(x, axisX.labelFormat);
    }
    if (xKind === 'date' && !raw && /^\d{4}-\d{2}-\d{2}$/.test(String(x))) {
      return MONTH_FMT.format(new Date(x + 'T00:00:00Z')).replace('.', '');
    }
    return String(x);
  }

  function axisFormat(format, allDecimals) {
    // Les axes restent compacts : 0 à 1 décimale suffit pour la lecture (Y, historique). P10-11 : l'axe X numérique (nuage)
    // applique la décimale choisie dans le menu Axes (0 à 4).
    var f = format || { kind: 'number', decimals: 1 };
    return { kind: f.kind === 'date' || f.kind === 'text' ? 'number' : f.kind, decimals: Math.min(typeof f.decimals === 'number' ? f.decimals : 1, allDecimals ? 4 : 1), currency: f.currency || null, percentBasis: f.percentBasis };
  }
  /** Format d'une étiquette de données : le sien, sinon celui de l'axe (toutes ses décimales). */
  function labelFormat(own, axisFmt) {
    var f = own || axisFmt || { kind: 'number', decimals: 1, currency: null };
    return { kind: f.kind === 'date' || f.kind === 'text' ? 'number' : f.kind, decimals: typeof f.decimals === 'number' ? f.decimals : 1, currency: f.currency || null, percentBasis: f.percentBasis };
  }

  /* --- Empilement (T05.26, contrat v1.5 proposée) ------------------------------------------ */
  /** 'stacked', 'percent' ou null : histogramme, barres ou aires d'un seul type sur l'axe principal (règle du contrat). */
  function stackingOf(content, st) {
    var m = st.stacking, ss = st.seriesStyles || {};
    if ((m !== 'stacked' && m !== 'percent') || ['column', 'bar', 'area'].indexOf(content.chartType) === -1) return null;
    return Object.keys(ss).some(function (k) { var x = ss[k] || {}; return (x.chartType && x.chartType !== content.chartType) || x.axis === 'secondary'; }) ? null : m;
  }

  /* --- Base 100 (style.rebase) ----------------------------------------------------------------------------------------
     Affichage seul : chaque courbe ou aire est dessinée en 100 × y / y du premier point visible (numérique, non nul) de la série.
     Axe de dates valide : premier point = date la plus ancienne dans la fenêtre [axisX.min, axisX.max] ; sinon premier point dans
     l'ordre enregistré. Graphique principal line, area ou column (combiné : seules les séries line / area sont rebasées), non
     empilé ; sinon sans effet. Les valeurs enregistrées ne changent jamais : copies superficielles. Les formats percent, bps et
     currency des axes et étiquettes concernés deviennent des nombres (mêmes décimales). Parité : trame/export_graphiques.py › base100. */
  var REBASE_MAIN = ['line', 'area', 'column'], REBASE_SERIES = ['line', 'area'];
  function rebaseTypeOf(content, st, s) { var t = ((st.seriesStyles || {})[s.seriesKey] || {}).chartType; return t || content.chartType; }
  /** Base 100 possible pour ce graphique (type et empilement), que la clé soit posée ou non : au moins une courbe ou aire non empilée. */
  function rebaseApplicable(content, st) {
    content = content || {}; st = st || {};
    if (REBASE_MAIN.indexOf(content.chartType) === -1 || stackingOf(content, st)) return false;
    return (content.series || []).some(function (s) { return s && REBASE_SERIES.indexOf(rebaseTypeOf(content, st, s)) !== -1; });
  }
  function rebaseNumberFormat(f) {
    return f && typeof f === 'object' && f.kind !== 'number' ? { kind: 'number', decimals: typeof f.decimals === 'number' ? f.decimals : 1, currency: null } : f;
  }
  function rebaseRound(x) { return Math.round(x * 1e9) / 1e9; }   // 100 × y / y = 100 exactement (pas de 100,00000000000001)
  /* P12-35 (C1) : origine commune d'un graphique comparé à un benchmark synthétique = départ du benchmark, déjà placé sur la première
     date commune à toutes les séries. Affichage et export seuls : les observations antérieures restent dans le modèle.
     percentNature « cumulative » (confirmée par l'utilisateur) : R → (1 + R) / (1 + R0) − 1, jamais une soustraction. */
  function syntheticOrigin(series) {
    return series.reduce(function (o, s) {
      var p = s && s.synthetic && Array.isArray(s.cachedPoints) && s.cachedPoints[0];
      return p && typeof p.x === 'string' && (o === null || p.x > o) ? p.x : o;
    }, null);
  }
  function cumulativeFormat(st, s) {
    var ax = (((st.seriesStyles || {})[s.seriesKey] || {}).axis === 'secondary' ? st.axisY2 : st.axisY) || {}, f = ax.format || {};
    return s.percentNature === 'cumulative' && f.kind === 'percent' ? f : null;
  }
  function growthOf(y, percent) { return !percent ? y : 1 + (percent.percentBasis === 'fraction' ? y : y / 100); }
  /** { content, style, active, origin } : copies rebasées (active), recalées sur l'origine commune (origin), ou les objets d'origine. */
  function rebased(content, st) {
    content = content || { series: [] }; st = st || {};
    var active = st.rebase === true && rebaseApplicable(content, st);
    var origin = syntheticOrigin(Array.isArray(content.series) ? content.series : []);
    var aligns = function (s) { return !!(origin && s && !s.synthetic && Array.isArray(s.cachedPoints) && cumulativeFormat(st, s)); };
    if (!active && !(content.series || []).some(aligns)) return { content: content, style: st, active: false, origin: null };
    var styles = st.seriesStyles || {}, axisX = st.axisX || {}, AXT = DM.workspace && DM.workspace.axisX;
    var y2 = !!(st.axisY2 && typeof st.axisY2 === 'object');
    var series = Array.isArray(content.series) ? content.series : [];
    var xs = [];
    series.forEach(function (s) { if (s && Array.isArray(s.cachedPoints)) s.cachedPoints.forEach(function (p) { xs.push(p && p.x); }); });
    var dates = !!(AXT && content.xKind === 'date' && xs.length && xs.every(function (x) { return AXT.dayNumber(String(x)) !== null; }));
    var lo = dates && typeof axisX.min === 'string' ? AXT.dayNumber(axisX.min) : null, hi = dates && typeof axisX.max === 'string' ? AXT.dayNumber(axisX.max) : null;
    var baseOf = function (points) {
      var base = null, best = Infinity;
      for (var i = 0; i < points.length; i++) {
        var p = points[i];
        if (!p || !num(p.y) || p.y === 0) continue;
        if (!dates) return p.y;
        var d = AXT.dayNumber(String(p.x));
        if ((lo === null || d >= lo) && (hi === null || d <= hi) && d < best) { best = d; base = p.y; }
      }
      return base;
    };
    var touched = { primary: false, secondary: false }, keys = [];
    /** Série ramenée à l'origine commune : base 100, ou performance cumulée dans son unité ; rien n'est interpolé. */
    var fromOrigin = function (s) {
      var percent = cumulativeFormat(st, s), p0 = s.cachedPoints.filter(function (p) { return p && p.x === origin && num(p.y); })[0];
      var base = p0 ? growthOf(p0.y, percent) : null, valid = base !== null && base > 0;
      var value = function (y) {
        var ratio = growthOf(y, percent) / base;
        return active ? rebaseRound(100 * ratio) : percent.percentBasis === 'fraction' ? rebaseRound(100 * (ratio - 1)) / 100 : rebaseRound(100 * (ratio - 1));
      };
      return Object.assign({}, s, { cachedPoints: s.cachedPoints.filter(function (p) { return p && p.x >= origin; }).map(function (p) {
        return Object.assign({}, p, { y: valid && num(p.y) ? value(p.y) : null });
      }) });
    };
    var out = series.map(function (s) {
      if (!active) return aligns(s) ? fromOrigin(s) : s;
      if (!s || !Array.isArray(s.cachedPoints) || REBASE_SERIES.indexOf(rebaseTypeOf(content, st, s)) === -1) return s;
      touched[y2 && (styles[s.seriesKey] || {}).axis === 'secondary' ? 'secondary' : 'primary'] = true;
      keys.push(s.seriesKey);
      // Le benchmark en base 100 est déjà matérialisé à partir de sa date effective.
      if (s.synthetic) return s;
      if (origin) return fromOrigin(s);
      var base = baseOf(s.cachedPoints);
      return Object.assign({}, s, { cachedPoints: s.cachedPoints.map(function (p) {
        return p && typeof p === 'object' ? Object.assign({}, p, { y: base !== null && num(p.y) ? rebaseRound(100 * p.y / base) : null }) : p;
      }) });
    });
    var nst = Object.assign({}, st);
    if (touched.primary && st.axisY && st.axisY.format) nst.axisY = Object.assign({}, st.axisY, { format: rebaseNumberFormat(st.axisY.format) });
    if (touched.secondary && st.axisY2.format) nst.axisY2 = Object.assign({}, st.axisY2, { format: rebaseNumberFormat(st.axisY2.format) });
    var gfmt = st.dataLabels && typeof st.dataLabels === 'object' ? st.dataLabels.format : null, nss = null;
    keys.forEach(function (k) {
      var ss = styles[k] || {}, own = ss.dataLabels && typeof ss.dataLabels === 'object' ? ss.dataLabels : {};
      var f = own.format || gfmt;
      if (!f || typeof f !== 'object' || f.kind === 'number') return;
      nss = nss || Object.assign({}, styles);
      nss[k] = Object.assign({}, ss, { dataLabels: Object.assign({}, own, { format: rebaseNumberFormat(f) }) });
    });
    if (nss) nst.seriesStyles = nss;
    return { content: Object.assign({}, content, { series: out }), style: nst, active: active, origin: origin };
  }
  /**
   * Segments à dessiner, calculés pour l'affichage seul (les valeurs ne changent jamais) : seg[série][catégorie] = { lo, hi,
   * p } ou null. Valeur d'une série pour une catégorie : son premier point numérique. Colonnes et barres : positives
   * empilées au-dessus de 0, négatives au-dessous ; aires : somme cumulée (absent = 0). percent : part de la somme des
   * valeurs absolues de la catégorie, en points de % (0–100) ; catégorie de total nul : rien.
   */
  /** D8 : message explicite quand plusieurs observations d'une même série partagent une date dans un empilement : rien n'est additionné,
      choisi ni supprimé, le graphique n'est pas tracé (données intactes). */
  function ambiguousStackMessage(root, cx, cy, fs) {
    var g = svg('g', { 'data-dm-stack-ambiguous': '1', 'font-size': fs, 'text-anchor': 'middle', 'class': 'dm-workspace-chart__label' });
    text(g, { x: cx, y: cy - fs * 0.6, fill: '#B42318' }, 'Empilement impossible : plusieurs observations d\'une même série à une même date.');
    text(g, { x: cx, y: cy + fs * 0.9, fill: '#B42318' }, 'Aucune donnée modifiée — corrigez ou désempilez le graphique.');
    root.appendChild(g);
  }
  function stackSegments(series, cats, mode, cumulative) {
    var vals = series.map(function (s) {
      return cats.map(function (c) { var p = s.cachedPoints.filter(function (q) { return q.x === c && num(q.y); })[0]; return p || null; });
    });
    var ambiguous = series.some(function (s) {
      return cats.some(function (c) { return s.cachedPoints.filter(function (q) { return q.x === c && num(q.y); }).length > 1; });
    });
    var totals = cats.map(function (c, ci) { return vals.reduce(function (t, row) { return t + (row[ci] ? Math.abs(row[ci].y) : 0); }, 0); });
    var pos = cats.map(function () { return 0; }), neg = pos.slice(), extent = [0];
    var seg = vals.map(function (row) {
      return row.map(function (p, ci) {
        if (mode === 'percent' && !totals[ci]) return null;
        var v = p ? (mode === 'percent' ? p.y / totals[ci] * 100 : p.y) : 0;
        var r9 = function (x) { return Math.round(x * 1e9) / 1e9; };   // 100 % : la somme des parts ne déborde pas (99,99999999999999)
        if (!p && !cumulative) return null;
        var lo, hi;
        if (cumulative || v >= 0) { lo = pos[ci]; hi = pos[ci] = lo + v; }   // cumuls exacts ; seules les bornes sont arrondies
        else { hi = neg[ci]; lo = neg[ci] = hi + v; }
        lo = r9(lo); hi = r9(hi);
        extent.push(lo, hi);
        return { lo: lo, hi: hi, p: p, share: v };
      });
    });
    return { seg: seg, extent: extent, ambiguous: ambiguous };
  }
  var PERCENT_AXIS = { kind: 'percent', decimals: 0, currency: null };

  /* --- Étiquettes de données (§ 7.6) ------------------------------------------------ */
  /** Réglages effectifs : style.dataLabels, surchargé clé par clé par seriesStyles[k].dataLabels. */
  function labelsFor(st, seriesKey) {
    var g = st.dataLabels && typeof st.dataLabels === 'object' ? st.dataLabels : {};
    var own = seriesKey && st.seriesStyles && st.seriesStyles[seriesKey] && st.seriesStyles[seriesKey].dataLabels;
    own = own && typeof own === 'object' ? own : {};
    var pick = function (k, dflt) {
      if (own[k] !== null && own[k] !== undefined) return own[k];
      if (g[k] !== null && g[k] !== undefined) return g[k];
      return dflt;
    };
    return {   // P10-08 D1 : hideAll (interrupteur général OFF) l'emporte sur les « Afficher » des séries, sans les effacer
      show: g.hideAll !== true && pick('show', false) === true, position: pick('position', 'auto'), content: pick('content', 'value'),
      format: pick('format', null), fontSizePt: pick('fontSizePt', null), color: pick('color', null), highlightColor: pick('highlightColor', null),   // P10-17
      lastPointOnly: pick('lastPointOnly', false) === true
    };
  }

  /* --- Graphique --------------------------------------------------------------------- */
  /** D7-B : rendu avec repli BORNÉ (4 niveaux au plus). Les données sont prioritaires : si la zone de tracé finale (axes, légende, marges
   *  compris) fait moins de 20 % de la largeur ou de la hauteur — ou n'existe pas —, on réduit la description à 1 ligne, puis on la
   *  masque, puis on masque le titre. Modèle inchangé ; Plot Area manuelle et composants manuels jamais modifiés ; sans texte
   *  automatique à replier, un seul rendu. Garde le niveau à la plus grande zone de tracé (égalité : le plus bas). */
  /** P10-10 : si les marges demandées ne laissent AUCUNE zone de tracé exploitable (moins de 10 % de la largeur ou de la hauteur) alors que la
   *  disposition automatique en laisse une, le graphique est dessiné en disposition automatique (data-margins-ignored) : valeurs enregistrées
   *  intactes, données jamais masquées par des marges. */
  function render(body, element, interactive) {
    var best = renderLoop(element, interactive), st = element.style || {}, mg = marginBox(st.chartMargins, 1, 1);
    if (mg) {
      var W = element.layout.width * slideSize().widthPt, H = element.layout.height * slideSize().heightPt;
      var plotOf = function (root) { var fr = {}; try { fr = JSON.parse(root.getAttribute('data-chart-parts') || '{}'); } catch (e) { fr = {}; } return fr.plot || null; };
      var pb = plotOf(best.root), ignored = false;
      if (!best.root.getAttribute('data-empty') && !(pb && pb[2] >= 0.1 && pb[3] >= 0.1)) {
        // D3 : trois états — compatibles / excessives mais utilisables (réduction au rendu) / incompatibles : repli automatique SEULEMENT s'il améliore
        // réellement la zone de tracé (valide : au moins 10 % de chaque dimension, et plus grande) ; sinon rien n'est remplacé et c'est signalé.
        var clone = JSON.parse(JSON.stringify(element));
        delete clone.style.chartMargins;
        var alt = renderLoop(clone, interactive), pa = plotOf(alt.root);
        if (pa && pa[2] >= 0.1 && pa[3] >= 0.1 && pa[2] * pa[3] > (pb ? pb[2] * pb[3] : 0)) {
          alt.root.setAttribute('data-margins-ignored', '1');
          best = alt; ignored = true;
        } else best.root.setAttribute('data-margins-unresolved', '1');
      }
      if (!ignored) {   // D2 : positions manuelles qui sortent de la zone de contenu : signalées, jamais déplacées
        var mc = marginBox(st.chartMargins, W, H), lay = layoutOf(st), bad = [];
        var rendered = {};
        try { rendered = JSON.parse(best.root.getAttribute('data-chart-parts') || '{}'); } catch (e2) { rendered = {}; }
        Object.keys(lay).forEach(function (k) {
          var q = lay[k], x = q.x * W, y = q.y * H, w = q.w ? q.w * W : 0, h = q.h ? q.h * H : 0;
          var r = rendered[k];   // D2-B : encombrement EFFECTIF du composant dessiné (texte mesuré), pas seulement son coin
          if (r && r.length === 4 && r.every(num) && (k === 'title' || k === 'description' || k === 'axisTitleX' || k === 'axisTitleY')) { x = r[0] * W; y = r[1] * H; w = r[2] * W; h = r[3] * H; }
          if (x < mc.left - 0.5 || y < mc.top - 0.5 || x + w > W - mc.right + 0.5 || y + h > H - mc.bottom + 0.5) bad.push(k);
        });
        if (bad.length) best.root.setAttribute('data-margins-conflict', bad.join(','));
      }
    }
    body.appendChild(best.root);
  }
  function renderLoop(element, interactive) {
    var st = element.style || {}, lay0 = layoutOf(st), best = null;
    var hideable = !lay0.plot && (textSpec(st, 'description', st.fontSizePt || 11) && !lay0.description || textSpec(st, 'title', st.fontSizePt || 11) && !lay0.title);
    var legendOn = !lay0.plot && !lay0.legend && !!st.showLegend;   // D1 : niveau 4 = légende masquée (dernier recours) ; position manuelle de la légende jamais touchée
    for (var lvl = 0; lvl <= (legendOn ? 4 : hideable ? 3 : 0); lvl++) {
      var tmp = document.createElement('div');
      renderOnce(tmp, element, lvl, interactive);
      var root = tmp.firstChild, fr = {};
      try { fr = JSON.parse(root.getAttribute('data-chart-parts') || '{}'); } catch (e) { fr = {}; }
      var p = fr.plot, area = p ? p[2] * p[3] : 0, ok = !!p && p[2] >= 0.2 && p[3] >= 0.2;
      if (!best || area > best.area) best = { root: root, area: area };
      if (ok || (root.getAttribute('data-empty') === '1')) { best = { root: root, area: area }; break; }
    }
    return best;
  }
  /** P10-10 : marges intérieures { mode, top, right, bottom, left } en pt (0 à 60). Le contenu garde au moins 30 % de la largeur et de la hauteur
   *  du cadre : au-delà, les marges sont réduites proportionnellement AU RENDU SEULEMENT (valeurs enregistrées intactes ; data-margins-clamped).
   *  Valeur absente, invalide ou non finie : null = disposition automatique historique. */
  function marginBox(m, W, H) {
    if (!m || typeof m !== 'object') return null;
    var s = {};
    var ok = ['top', 'right', 'bottom', 'left'].every(function (k) { var v = m[k]; if (!num(v) || v < 0) return false; s[k] = Math.min(60, v); return true; });
    if (!ok || !(W > 0) || !(H > 0)) return null;
    var clamped = false, fx = Math.min(1, 0.7 * W / Math.max(1e-9, s.left + s.right)), fy = Math.min(1, 0.7 * H / Math.max(1e-9, s.top + s.bottom));
    if (fx < 1) { s.left *= fx; s.right *= fx; clamped = true; }
    if (fy < 1) { s.top *= fy; s.bottom *= fy; clamped = true; }
    s.clamped = clamped;
    return s;
  }
  function renderOnce(body, element, level, interactive) {
    var RB = rebased(element.content || { series: [] }, element.style || {});   // base 100 (style.rebase) : copies d'affichage, modèle intact
    var st = RB.style;
    var content = RB.content;
    var size = slideSize();
    var W = element.layout.width * size.widthPt;
    var H = element.layout.height * size.heightPt;
    var fs = st.fontSizePt || 11;
    var isPie = PIE_TYPES.indexOf(content.chartType) !== -1;
    var root = svg('svg', {
      'class': 'dm-workspace-chart', viewBox: '0 0 ' + W.toFixed(2) + ' ' + H.toFixed(2),
      preserveAspectRatio: 'xMidYMid meet', role: 'img'
    });
    root.style.fontFamily = fontStack(st.fontFamily);
    if (RB.active) root.setAttribute('data-dm-rebase', '1');
    if (RB.origin) root.setAttribute('data-dm-origin', RB.origin);
    root.setAttribute('aria-label', (st.title || element.name || 'Graphique') + ' — ' +
      (isPie ? (content.slices || []).length + ' part(s)' : (content.series || []).length + ' série(s)'));
    // P10-05 : fond de la zone du graphique (Chart Area) ; opacité propre (absente = 100 %), indépendante de la Plot Area
    if (st.background) {
      var bg = svg('rect', { x: 0, y: 0, width: W, height: H, fill: st.background });
      if (num(st.backgroundOpacity) && st.backgroundOpacity < 1) bg.setAttribute('fill-opacity', Math.max(0, st.backgroundOpacity));
      root.appendChild(bg);
    }

    var pad = Math.max(4, fs * 0.5);
    // P10-03 : lay = positions manuelles (fractions de la Chart Area) ; parts = cadres de chaque composant, relus par le
    // Workspace (sélection, déplacement). Un composant sans position manuelle garde la mise en page automatique.
    // D9-C : demi-anneau = propriétés de disposition et de zone de traçage en sommeil (gardées, sans effet)
    var half = content.chartType === 'doughnut' && !!st.pie && st.pie.arc === 'half';
    var lay = half ? {} : layoutOf(st);
    // D3 : plotAnchor = dernier fond posé (la Plot Area s'insère juste après) ; over = titres et légende, ajoutés en fin
    var mg = marginBox(st.chartMargins, W, H);   // P10-10 : marges intérieures demandées (absentes = automatique, comportement historique)
    if (mg && mg.clamped) root.setAttribute('data-margins-clamped', '1');
    var box = { top: mg ? mg.top : pad, bottom: H - (mg ? mg.bottom : pad), left: mg ? mg.left : pad, right: W - (mg ? mg.right : pad), fs: fs, W: W, H: H, lay: lay, half: half, level: level || 0, lg: legendCtx(st, fs, W), parts: {}, plotAnchor: root.lastChild, over: [] };

    // P10-06 : titre puis description (zones de texte du graphique), place réservée selon leur position prédéfinie
    placeTexts(root, st, box, lay);

    var li = legendItems(element), items = li.items, hasData = li.hasData;

    // Légende
    var legendPos = st.showLegend && items.length ? (st.legendPosition || 'bottom') : 'none';
    if (legendPos !== 'none' && hasData) { if (box.level >= 4) hideLegendPart(root); else drawLegend(root, items, legendPos, box, pad); }

    var broken = element.tableLink && element.tableLink.status && element.tableLink.status.error;   // P12-12 : source indisponible, état explicite
    if (!hasData && broken) {
      root.setAttribute('data-empty', '1'); root.setAttribute('data-table-unavailable', '1');
      text(root, { x: W / 2, y: (box.top + box.bottom) / 2, 'text-anchor': 'middle', 'font-size': fs, fill: '#B42318', 'class': 'dm-workspace-chart__empty' }, 'Données du tableau indisponibles');
      finish(root, box, W, H);
      body.appendChild(root);
      paintHighlights(root);
      return;
    }
    if (!hasData) {   // D9-B : graphique vide — titre sélectionnable et déplaçable, cadres publiés
      root.setAttribute('data-empty', '1');
      text(root, { x: W / 2, y: (box.top + box.bottom) / 2, 'text-anchor': 'middle', 'font-size': fs, 'class': 'dm-workspace-chart__empty' }, 'Aucune donnée à afficher');
      finish(root, box, W, H);
      body.appendChild(root);
      paintHighlights(root);   // P10-17
      return;
    }

    if (interactive) observations.set(root, { points: new Map(), shapes: new Map(), style: st, content: content,
      title: st.title || element.name || 'Graphique', pie: isPie, base: RB.active });
    if (isPie) drawPie(root, content, st, items, box);
    else {
      var series = (content.series || []).filter(function (s) { return s && Array.isArray(s.cachedPoints); });
      var colorFn = function (s, i) { return colorOf(st, s, i); };
      if (content.chartType === 'scatter') drawScatter(root, content, series, st, colorFn, box);
      else if (content.chartType === 'bar') drawBars(root, content, series, st, colorFn, box);
      else drawXY(root, content, series, st, colorFn, box);
    }
    finish(root, box, W, H);
    body.appendChild(root);
    paintHighlights(root);   // P10-17 : après insertion (boîtes réelles des textes)
  }
  /** Fin de rendu : couches du dessus (D3) puis cadres des composants en fractions (data-chart-parts). */
  function finish(root, box, W, H) {
    box.over.forEach(function (n) { root.appendChild(n); });
    var fr = {};
    Object.keys(box.parts).forEach(function (k) {
      var r = box.parts[k];
      fr[k] = [r[0] / W, r[1] / H, r[2] / W, r[3] / H].map(function (v) { return Math.round(v * 100000) / 100000; });
    });
    root.setAttribute('data-chart-parts', JSON.stringify(fr));
  }

  /** Entrées de la légende (nom, couleur, pastille) et présence de données : partagées par le rendu et les poignées. */
  function legendItems(element) {
    var st = element.style || {}, content = element.content || { series: [] }, styles = st.seriesStyles || {};
    if (PIE_TYPES.indexOf(content.chartType) !== -1) {
      var slices = Array.isArray(content.slices) ? content.slices : [];
      return { items: slices.map(function (p, i) {
        var ps = st.sliceStyles && st.sliceStyles[p.sliceKey];
        return { key: p.sliceKey, kind: 'slice', name: p.label || ('Part ' + (i + 1)), color: (ps && ps.color) || C.CHART_PALETTE[i % C.CHART_PALETTE.length] || C.CHART_OTHER_COLOR, swatch: 'rect' };
      }), hasData: slices.some(function (p) { return num(p.value) && p.value > 0; }) };
    }
    var series0 = (content.series || []).filter(function (s) { return s && Array.isArray(s.cachedPoints); });
    return { items: series0.map(function (s, i) {
      var ss = styles[s.seriesKey] || {};
      var t = content.chartType === 'scatter' ? 'scatter' : (ss.chartType || content.chartType);
      return { key: s.seriesKey, kind: 'series', name: s.label || ('Série ' + (i + 1)), color: colorOf(st, s, i), swatch: t === 'line' ? 'line' : t === 'scatter' ? 'dot' : 'rect' };
    }), hasData: series0.some(function (s) { return s.cachedPoints.length > 0; }) };
  }


  /* --- P10-06 : titre et description du graphique ------------------------------------------------------------------ */
  /* --- P10-06 D5 : mesure réelle des textes du titre et de la description --------------------------------------------------
     Navigateur : largeur mesurée par le canvas avec LA police effective (police du composant sinon police de la slide), gras et
     italique compris (même principe que table-render.js › widestGlyphPt). Sans canvas (Node, export) ou police non chargée : modèle
     de largeurs par caractère (métriques Arial, gras +8 %, monospace 0,6 em, Verdana/Comic +17 %), identique à
     export_graphiques.py › largeur_texte — volontairement prudent (Arial est au moins aussi large que Calibri / Segoe UI).
     Les titres d'axes, légendes et étiquettes gardent leur estimation historique (P10-11). */
  var EM_GROUPS = [[0.222, 'ijl'], [0.278, ' !,./:;I[]ft|'], [0.333, '()-`r{}'], [0.355, '"'], [0.25, "'"], [0.389, '*'], [0.5, 'cksvxyzJ'],
    [0.556, '0123456789#$?_abdeghnopquL'], [0.584, '+<=>~'], [0.611, 'FTZ'], [0.667, 'ABEKPSVXY&'], [0.722, 'CDHNRUw'],
    [0.778, 'GOQ'], [0.833, 'Mm'], [0.889, '%'], [0.944, 'W'], [1.015, '@']];
  var EM = Object.create(null);
  EM_GROUPS.forEach(function (g) { g[1].split('').forEach(function (c) { EM[c] = g[0]; }); });
  function lookKey(look) { return look ? (look.family || '') + '|' + (look.bold ? 'b' : '') + (look.italic ? 'i' : '') : '|'; }
  function modelWidth(value, size, look) {
    var fam = (look && look.family) || '', mono = /courier|consolas|lucida console|monospace|\bmono\b/i.test(fam);
    var k = (look && look.bold ? 1.08 : 1) * (/verdana|comic sans/i.test(fam) ? 1.17 : 1), total = 0;
    Array.from(String(value)).forEach(function (ch) {
      if (mono) { total += 0.6; return; }
      var base = ch.normalize ? ch.normalize('NFD').charAt(0) : ch, em = EM[base];
      total += em !== undefined ? em : (base.charCodeAt(0) >= 0x2E80 ? 1 : 0.6);
    });
    return total * size * k;
  }
  var mCtx = null, mCache = Object.create(null), mCount = 0;
  function measureWidth(value, size, look) {
    var s = String(value);
    if (!s) return 0;
    if (mCtx === null) { try { mCtx = (typeof document !== 'undefined' && document.createElement('canvas').getContext('2d')) || false; } catch (err) { mCtx = false; } }
    if (mCtx) {
      var fam = (look && look.family) ? fontStack(look.family) : 'var(--dm-font-family-slide)', v = /^var\((--[\w-]+)\)$/.exec(fam);
      if (v) fam = getComputedStyle(document.documentElement).getPropertyValue(v[1]).trim() || 'Calibri, sans-serif';
      var font = (look && look.italic ? 'italic ' : '') + (look && look.bold ? '700 ' : '400 ') + '100px ' + fam, key = font + '\u0000' + s;
      if (mCache[key] !== undefined) return mCache[key] * size;
      mCtx.font = '10px serif'; mCtx.font = font;
      if (mCtx.font.indexOf('100px') !== -1) {
        var w = mCtx.measureText(s).width / 100;
        if (++mCount > 4000) { mCache = Object.create(null); mCount = 0; }
        if (!document.fonts || document.fonts.status === 'loaded') mCache[key] = w;   // police chargée seulement
        return w * size;
      }
    }
    return modelWidth(s, size, look);
  }
  /** Plus long début de la ligne qui tient avec « … » (la ligne entière si elle tient) ; '' si même « … » ne tient pas. */
  function fitLine(value, size, width, look) {
    var s = String(value);
    if (measureWidth(s, size, look) <= width) return s;
    var chars = Array.from(s);
    for (var n = chars.length - 1; n >= 1; n--) { var t = chars.slice(0, n).join('').replace(/\s+$/, '') + '…'; if (measureWidth(t, size, look) <= width) return t; }
    return measureWidth('…', size, look) <= width ? '…' : '';
  }
  /** Découpe un texte en lignes : mots, largeur MESURÉE ; un mot plus long que la largeur est coupé entre deux caractères ; au plus
   *  maxLines lignes (la dernière se termine par « … ») ; aucune ligne plus large que width (sinon « … » ou vide). Texte complet
   *  jamais modifié : seul l'affichage est coupé (out.cut). Même algorithme côté Python (export). */
  function wrapLines(value, size, width, maxLines, look) {
    var out = [], cut = false;
    var wide = function (t) { return measureWidth(t, size, look) > width; };
    String(value).split('\n').forEach(function (par) {
      var line = '';
      par.split(/\s+/).forEach(function (w) {
        if (wide(w)) {
          if (line) { out.push(line); line = ''; }
          var chunk = '';
          Array.from(w).forEach(function (ch) { if (chunk && wide(chunk + ch)) { out.push(chunk); chunk = ch; } else chunk += ch; });
          w = chunk;
        }
        var t = line ? line + ' ' + w : w;
        if (line && wide(t)) { out.push(line); line = w; } else line = t;
      });
      out.push(line);
    });
    if (out.length > maxLines) { out = out.slice(0, maxLines); out[maxLines - 1] = fitLine(out[maxLines - 1] + '…', size, width, look); cut = true; }
    out = out.map(function (l) { if (!wide(l)) return l; cut = true; return fitLine(l, size, width, look); });
    out.cut = cut;   // D3 / D5 : texte affiché ≠ texte enregistré (le modèle garde tout)
    return out;
  }
  /** Style, texte, position et visibilité d'un composant texte (« title » | « description »). null : non affiché. */
  function textSpec(st, kind, fs) {
    var d = st.description && typeof st.description === 'object' ? st.description : null;
    var title = kind === 'title';
    var value = title ? (st.showTitle !== false ? st.title : null) : (d && d.show !== false ? d.text : null);
    if (!value) return null;
    var ts = (title ? st.titleStyle : d.style) || {};
    return { kind: kind, value: String(value), ts: ts, size: ts.fontSizePt || (title ? fs * 1.25 : fs * 0.9),
      position: (title ? st.titlePosition : d.position) || 'top', align: ts.align || 'left' };
  }
  /** Attributs d'un texte stylé (le défaut garde le rendu historique : classes CSS, aucun attribut). */
  function styledAttrs(spec, extra) {
    var ts = spec.ts, a = extra || {}, css = [];
    a['font-size'] = spec.size;
    // P10-06 D1 : les personnalisations passent par le style EN LIGNE (attributs de présentation = priorité la plus basse, battus par
    // les classes .dm-workspace-chart__title / __desc) ; sans personnalisation rien n'est écrit : rendu historique (classes CSS).
    if (ts.bold === true) css.push('font-weight:700'); else if (ts.bold === false) css.push('font-weight:400');
    if (ts.italic === true) css.push('font-style:italic');
    if (ts.underline === true) css.push('text-decoration:underline');
    if (ts.color) css.push('fill:' + ts.color);
    if (ts.fontFamily) css.push('font-family:' + fontStack(ts.fontFamily).replace(/"/g, "'"));
    if (css.length) a.style = css.join(';');
    return a;
  }
  /** Réserve la place d'un bloc texte et le dessine ; manuel : titre {x, y}, description {x, y, w, h} (fractions).
   *  D5 : largeurs MESURÉES (police effective) ; jamais de ligne plus large que son bloc, jamais de bloc hors du graphique ; texte enregistré
   *  intact. Si une seule ligne est plus haute que le graphique, le composant n'est pas dessiné (data-texts-hidden) mais son texte reste
   *  dans le modèle et dans l'éditeur. */
  function placeText(root, box, spec, lay) {
    var W = box.W, H = box.H, size = spec.size, pos = spec.position, availW = box.right - box.left;
    var horiz = pos === 'top' || pos === 'bottom', title = spec.kind === 'title', hi = spec.ts.highlightColor;
    if (size * 1.3 > H || availW < 4) {   // aucune ligne ne peut tenir dans le graphique : comportement explicite
      var hid = (root.getAttribute('data-texts-hidden') || '').split(',').filter(Boolean); hid.push(spec.kind);
      root.setAttribute('data-texts-hidden', hid.join(','));
      return;
    }
    var look = { family: spec.ts.fontFamily || null, bold: spec.ts.bold === undefined || spec.ts.bold === null ? title : !!spec.ts.bold, italic: !!spec.ts.italic };
    var source = spec.value.split(/\r\n?|\n/);
    function widestLine(lines) {
      return lines.reduce(function (a, b) { return measureWidth(a, size, look) >= measureWidth(b, size, look) ? a : b; }, '');
    }
    var widest = widestLine(source);
    // D7 — LES DONNÉES SONT PRIORITAIRES : budget de place des textes = 40 % de la hauteur (positions Haut/Bas, titre puis description) et
    // 35 % de la largeur (Gauche/Droite) ; au-delà : moins de lignes (description), puis composant masqué dans le rendu seulement
    // (data-texts-hidden ; modèle, visibilité et taille enregistrés inchangés ; réapparaît quand la place revient).
    var m = lay[spec.kind], gap = Math.max(4, box.fs * 0.5);
    // D7-B : niveau de repli décidé sur la géométrie FINALE (axes + légende compris) par render() : 1 = description à 1 ligne,
    // 2 = description masquée, 3 = titre masqué aussi. Composants à position manuelle jamais touchés.
    var lvl = box.level || 0;
    if (!m && ((spec.kind === 'description' && lvl >= 2) || (title && lvl >= 3))) {
      var hid3 = (root.getAttribute('data-texts-hidden') || '').split(',').filter(Boolean); hid3.push(spec.kind);
      root.setAttribute('data-texts-hidden', hid3.join(','));
      return;
    }
    var remV = Math.max(0, 0.4 * H - (box.usedV || 0)), remH = Math.max(0, 0.35 * W - (box.usedH || 0));
    var bw = horiz ? availW : Math.min(Math.max(measureWidth(widest, size, look) + 8, 40), availW * 0.35);
    var availH = box.bottom - box.top, room = horiz ? Math.max(0, Math.min(availH - 0.25 * H, remV)) : availH;
    var maxL = Math.min(6, Math.floor((room - size * 0.3) / (size * 1.3)));
    if (!m && (horiz ? maxL < 1 : (maxL < 1 || remH - gap < 40))) {   // aucune ligne (ou aucune colonne) ne peut être réservée : composant masqué
      var hid2 = (root.getAttribute('data-texts-hidden') || '').split(',').filter(Boolean); hid2.push(spec.kind);
      root.setAttribute('data-texts-hidden', hid2.join(','));
      return;
    }
    if (!horiz && !m) bw = Math.min(bw, Math.max(40, remH - gap));
    maxL = Math.max(1, maxL);
    if (!title && !m && lvl >= 1) maxL = 1;
    function titleLines(width, count) {
      return source.slice(0, count).map(function (line) { return fitLine(line, size, width, look); });
    }
    var lines = title ? titleLines(bw, maxL) : wrapLines(spec.value, size, bw, maxL, look);
    var h = Math.min(size * 1.3 * lines.length + size * 0.3, H);
    var x0 = pos === 'right' ? box.right - bw : box.left, y0 = pos === 'bottom' ? box.bottom - h : box.top;   // bloc réservé automatique
    var resV = horiz ? Math.min(h, remV) : 0, resH = horiz ? 0 : Math.min(bw + gap, remH);   // réservation plafonnée au budget (positions manuelles comprises)
    if (pos === 'top') box.top += resV; else if (pos === 'bottom') box.bottom -= resV;
    else if (pos === 'left') box.left += resH; else box.right -= resH;
    box.usedV = (box.usedV || 0) + resV; box.usedH = (box.usedH || 0) + resH;
    var X = x0, Y = y0, BW = bw;
    var tb = title ? titleBox(widestLine(lines), size, false, W, H, look) : null;
    if (m && title) {   // D2 : coin supérieur gauche manuel borné par la boîte du titre.
      var maxTitle = Math.max(1, Math.min(6, Math.floor((H - size * 0.3) / (size * 1.3))));
      tb = titleBox(widestLine(titleLines(bw, maxTitle)), size, false, W, H, look);
      X = clampN(m.x * W, 0, W - tb.w);
      Y = clampN(m.y * H, 0, H - Math.min(H, tb.h + (Math.min(source.length, maxTitle) - 1) * size * 1.3));
      lines = titleLines(W - X, maxTitle);
      tb = titleBox(widestLine(lines), size, false, W, H, look); BW = tb.w;
      h = Math.min(size * 1.3 * lines.length + size * 0.3, H);
    } else if (m) {     // D3 : largeur manuelle → mise en lignes → hauteur effective (la hauteur enregistrée n'est pas utilisée) → position bornée
      BW = clampN(m.w * W, 10, W);
      lines = wrapLines(spec.value, size, BW, Math.max(1, Math.min(6, Math.floor((H - size * 0.3) / (size * 1.3)))), look);
      h = Math.min(size * 1.3 * lines.length + size * 0.3, H);
      X = clampN(m.x * W, 0, W - BW); Y = clampN(m.y * H, 0, Math.max(0, H - h));
    }
    Y = clampN(Y, 0, Math.max(0, H - h)); X = clampN(X, 0, Math.max(0, W - BW));
    var g = svg('g', { 'data-chart-part': spec.kind });
    var k = spec.align === 'center' ? 0.5 : spec.align === 'right' ? 1 : 0;
    var titleX = title ? X + Math.max(0, BW - measureWidth(widestLine(lines), size, look)) * k : X;
    if (lines.cut || (title && lines.join('\n') !== source.join('\n'))) g.setAttribute('data-text-truncated', '1');
    lines.forEach(function (ln, i) {
      if (!ln) return;
      var tw = measureWidth(ln, size, look), x = X + Math.max(0, BW - tw) * k, y = Y + size + i * size * 1.3;
      if (hi) g.appendChild(svg('rect', { x: x - 1, y: y - size * 0.95, width: tw + 2, height: size * 1.2, fill: hi }));
      text(g, styledAttrs(spec, { x: x, y: y, 'class': title ? 'dm-workspace-chart__title' : 'dm-workspace-chart__desc' }), ln);
    });
    if (!title) g.insertBefore(svg('rect', { x: X, y: Y, width: BW, height: h, fill: 'none', 'pointer-events': 'all' }), g.firstChild);   // zone de clic
    over(root, box, g);
    // D2 : titre = étendue réelle du texte (alignement compris) ; description = sa zone (largeur réglable, hauteur automatique)
    box.parts[spec.kind] = title ? [titleX, Y, Math.min(tb.w, W - titleX), Math.min(H - Y, tb.h + (lines.length - 1) * size * 1.3)] : [X, Y, BW, h];
  }
  function placeTexts(root, st, box, lay) {
    ['title', 'description'].forEach(function (k) { var sp = textSpec(st, k, box.fs); if (sp) placeText(root, box, sp, lay); });
  }

  /* --- P10-03 / P10-05 : composants internes ---------------------------------------------------------- */
  var LAYOUT_BOX_PARTS = ['plot', 'legend', 'description'], LAYOUT_POINT_PARTS = ['title', 'axisTitleX', 'axisTitleY'];
  /** style.layout lu prudemment : une entrée invalide est ignorée (mise en page automatique), jamais un plantage. */
  function layoutOf(st) {
    var src = st && st.layout && typeof st.layout === 'object' ? st.layout : {}, out = {};
    LAYOUT_BOX_PARTS.forEach(function (k) {
      var b = src[k];
      if (b && [b.x, b.y, b.w, b.h].every(num) && b.w > 0 && b.h > 0) out[k] = b;
    });
    LAYOUT_POINT_PARTS.forEach(function (k) { var p = src[k]; if (p && num(p.x) && num(p.y)) out[k] = p; });
    return out;
  }
  function dashArray(dash, w) { return dash === 'dashed' ? (w * 4) + ' ' + (w * 2.5) : dash === 'dotted' ? w + ' ' + (w * 1.6) : null; }
  /** Zone de traçage (Plot Area) : rectangle cliquable (fond transparent par défaut), fond, opacité et contour
   *  uniforme propres ; dessiné sous le quadrillage et les séries. */
  function plotArea(root, st, box, L, T, R, B) {
    var pa = !box.half && st.plotArea && typeof st.plotArea === 'object' ? st.plotArea : {};   // D9-C : en sommeil
    var rect = svg('rect', { x: L, y: T, width: Math.max(0, R - L), height: Math.max(0, B - T), fill: pa.background || 'none',
      'pointer-events': 'all', 'data-chart-part': 'plotArea', 'class': 'dm-workspace-chart__plot' });   // cliquable même sans fond
    if (pa.background && num(pa.opacity) && pa.opacity < 1) rect.setAttribute('fill-opacity', Math.max(0, pa.opacity));
    var fb = pa.frameBorder;
    if (fb && fb.enabled && num(fb.widthPt) && fb.color) {
      rect.setAttribute('stroke', fb.color);
      rect.setAttribute('stroke-width', fb.widthPt);
      var da = dashArray(fb.dash, fb.widthPt);
      if (da) rect.setAttribute('stroke-dasharray', da);
    }
    // D3 : sous tout le reste (juste après le fond de la Chart Area) : quadrillage, séries, titres et légende au-dessus
    root.insertBefore(rect, box.plotAnchor ? box.plotAnchor.nextSibling : root.firstChild);
    box.parts.plot = [L, T, R - L, B - T];
  }
  /** Cadre manuel de la zone de traçage (pt), ou null : mise en page automatique. */
  function manualPlot(box) {
    var p = box.lay.plot;
    return p ? { L: p.x * box.W, T: p.y * box.H, R: (p.x + p.w) * box.W, B: (p.y + p.h) * box.H } : null;
  }
  /** Titre d'axe : centre automatique (cx, cy, ligne de base) ou coin supérieur gauche manuel (PowerPoint, c:manualLayout
   *  x/y en mode edge). vertical : texte tourné de -90°. Le cadre enregistré est celui que l'export reprend. */
  function axisTitle(root, box, key, value, vertical, cx, cy, tfs, maxChars, tst) {
    var ts = tst && typeof tst === 'object' ? tst : {};   // P10-17 : style du titre d'axe ; mesure historique (textWidth) tant que police / gras / italique ne sont pas personnalisés
    var look = ts.fontFamily || ts.bold === true || ts.italic === true ? { family: ts.fontFamily || null, bold: ts.bold === true, italic: ts.italic === true } : null;
    var label = truncate(value, maxChars), b = titleBox(value, tfs, vertical, box.W, box.H, look), m = box.lay[key];
    // ligne de base (cx, cy) ↔ boîte : centre de la boîte décalé de 0,3 × taille vers le haut du texte
    var rect = vertical ? [cx - tfs * 0.3 - b.w / 2, cy - b.h / 2, b.w, b.h] : [cx - b.w / 2, cy - tfs * 0.3 - b.h / 2, b.w, b.h];
    if (m) {   // D2 : coin supérieur gauche manuel, boîte entière dans la Chart Area (PowerPoint fait de même à l'ouverture)
      rect[0] = clampN(m.x * box.W, 0, box.W - b.w); rect[1] = clampN(m.y * box.H, 0, box.H - b.h);
      cx = vertical ? rect[0] + b.w / 2 + tfs * 0.3 : rect[0] + b.w / 2;
      cy = vertical ? rect[1] + b.h / 2 : rect[1] + b.h / 2 + tfs * 0.3;
    }
    var g = svg('g', { 'data-chart-part': key });
    var attrs = { x: cx, y: cy, 'text-anchor': 'middle', 'font-size': tfs, 'class': 'dm-workspace-chart__axis-title' };
    if (vertical) attrs.transform = 'rotate(-90 ' + cx + ' ' + cy + ')';
    var css = [];   // P10-17 : style EN LIGNE seulement s'il est personnalisé (sinon rendu historique de la classe CSS)
    if (ts.bold === true) css.push('font-weight:700'); else if (ts.bold === false) css.push('font-weight:400');
    if (ts.italic === true) css.push('font-style:italic');
    if (ts.underline === true) css.push('text-decoration:underline');
    if (ts.color) css.push('fill:' + ts.color);
    if (ts.fontFamily) css.push('font-family:' + fontStack(ts.fontFamily).replace(/"/g, "'"));
    if (css.length) attrs.style = css.join(';');
    if (ts.highlightColor) attrs['data-dm-hl'] = ts.highlightColor;
    text(g, attrs, label);
    over(root, box, g);
    box.parts[key] = rect;
  }
  /** P12-07 : opacité propre d'une courbe (style.seriesStyles[k].lineOpacity, 0–1) ; null = 100 % (clé absente). Trait et marqueurs de la
   *  série seulement : indépendante du remplissage d'une aire (P12-13) et des données. */
  function curveOpacity(ss) { var v = ss && ss.lineOpacity; return typeof v === 'number' && isFinite(v) && v >= 0 && v < 1 ? v : null; }
  function seriesAttrs(attrs, key, part) { attrs['data-chart-part'] = part || 'series'; attrs['data-chart-key'] = key; return attrs; }
  /** Courbe : trait large invisible pour qu'un clic sur la ligne vise la série (le tracé visible fait 2 pt). Une
   *  polyline, pas un path : les tracés visibles (path) restent les seuls de leur sorte (structure du rendu inchangée). */
  function seriesHit(root, pts, key, lw) {
    var points = pts.map(function (q) { return q[0].toFixed(2) + ',' + q[1].toFixed(2); }).join(' ');
    root.appendChild(svg('polyline', seriesAttrs({ points: points, fill: 'none', 'stroke-width': Math.max(8, lw + 6), 'pointer-events': 'stroke', 'class': 'dm-workspace-chart__hit' }, key)));
  }

  function colorOf(st, s, i) {
    var styles = st.seriesStyles || {};
    return (styles[s.seriesKey] && styles[s.seriesKey].color) || C.CHART_PALETTE[i] || C.CHART_OTHER_COLOR;
  }

  /* P10-03 (D1, contre-audit) : la légende manuelle respecte son contenu. PowerPoint GARDE un cadre trop petit et place
     hors de la légende (donc masque) les entrées qui n'y tiennent pas (recette réelle du 17/11 : 3 entrées sur 6) ;
     Trame ne masque jamais une série : le cadre utilisé n'est jamais plus petit que le contenu (largeur : l'entrée la
     plus large ; hauteur : toutes les rangées). Le même calcul sert au rendu, aux poignées et à l'export (Python). */
  /* P10-07 : style de texte de la légende (style.legendStyle, facultatif, même schéma que titleStyle) ; absent = rendu historique.
     lg = { fs, look, W } : taille équivalente (la police de légende vaut fs × 0,9), apparence mesurée, largeur du graphique. */
  function legendCtx(st, fs, W) {
    var ts = st && st.legendStyle && typeof st.legendStyle === 'object' ? st.legendStyle : {}, base = fs || 11;
    return { fs: ts.fontSizePt ? ts.fontSizePt / 0.9 : base, ts: ts, W: W || 0,
      // D2 : le texte hérite de la police du graphique (root.style.fontFamily) quand la légende n'a pas la sienne : même police pour la mesure
      look: { family: ts.fontFamily || (st && st.fontFamily) || null, bold: ts.bold === true, italic: ts.italic === true } };
  }
  function lgOf(x) { return typeof x === 'number' ? { fs: x, ts: {}, look: null, W: 0 } : x; }
  var LEGEND_GAP = 12;
  /** P12-18 : plafond d'un nom horizontal = largeur utile moins la pastille la plus large et l'écart pastille/texte.
      L'écart de 12 pt entre entrées n'est pas réservé ici : il n'existe qu'entre deux entrées. */
  function legendCap(lg, availW) { return Math.max(20, availW - lg.fs * 0.9 * 0.9 * 1.4 - 4); }
  function legendMetrics(items, fsArg, cap, real) {
    var lg = lgOf(fsArg), fs = lg.fs, lfs = fs * 0.9, sw = lfs * 0.9;
    var swW = function (it) { return it.swatch === 'line' ? sw * 1.4 : sw; };
    // P12-18 : largeur réelle (police mesurée, sinon modèle de caractères). Le plancher 0,54 em ne reste que pour une
    // légende verticale (une colonne, disposition historique). Au-delà du plafond, le libellé affiché est coupé par « … ».
    var nameW = function (it) {
      var est = textWidth(it.name, lfs);
      var measured = (real || lg.look) ? measureWidth(it.name, lfs, lg.look || { family: null, bold: false, italic: false }) : 0;
      var w = real ? (measured > 0 ? measured : est) : Math.max(est, measured);
      return cap > 0 ? Math.min(w, cap) : w;
    };
    var item = items.map(function (it) { return swW(it) + 4 + nameW(it); });
    return { lfs: lfs, sw: sw, swW: swW, nameW: nameW, item: item,
      entry: item.map(function (w) { return w + LEGEND_GAP; }),
      col: items.length ? Math.max.apply(null, items.map(nameW)) + Math.max.apply(null, items.map(swW)) + 8 : 0 };
  }
  /** Rangées dans l'ordre des séries. L'écart de 12 pt sépare les entrées : il n'est pas compté après la dernière. */
  function packRows(widths, maxW) {
    var rows = [[]], rowW = 0;
    widths.forEach(function (w, i) {
      var add = rows[rows.length - 1].length ? LEGEND_GAP + w : w;
      if (rowW + add > maxW + 1e-6 && rows[rows.length - 1].length) { rows.push([]); rowW = 0; add = w; }
      rows[rows.length - 1].push(i);
      rowW += add;
    });
    return rows;
  }
  function rowUsed(widths, row) {
    var w = 0;
    for (var k = 0; k < row.length; k++) w += widths[row[k]] + (k ? LEGEND_GAP : 0);
    return w;
  }
  /** Alignement d'une ligne entière (pastilles + textes). Absent = gauche, rendu des projets déjà enregistrés.
      Une légende verticale ignore l'alignement horizontal. */
  function legendAlign(ts, horiz) {
    if (!horiz) return 'left';
    var a = ts && ts.align;
    return a === 'center' || a === 'right' ? a : 'left';
  }
  function legendOrigin(left, width, used, align) {
    var slack = Math.max(0, width - used);
    return left + (align === 'center' ? slack / 2 : align === 'right' ? slack : 0);
  }
  /** Taille nécessaire : horizontale (positions top / bottom) en rangées dans availW, verticale en une colonne. */
  function legendNeed(items, fs, horiz, availW, capped) {   // capped : mise en page d'AFFICHAGE (noms coupés par « … ») ; sinon besoin réel (détection D11-D14)
    var lg = lgOf(fs), m = legendMetrics(items, lg, !capped ? 0 : horiz ? legendCap(lg, availW) : (lg.W > 0 ? lg.W * 0.35 : 0), !!horiz);
    if (!horiz) return { w: m.col, h: items.length * m.lfs * 1.6 + m.lfs * 0.4, minW: m.col };
    var rows = packRows(m.item, availW);
    var used = rows.map(function (row) { return rowUsed(m.item, row); });
    return { w: Math.min(availW, Math.max.apply(null, used.concat([0]))),
      h: rows.length * m.lfs * 1.5, minW: Math.max.apply(null, m.item.concat([0])), rows: rows };
  }
  /** Cadre réellement utilisé (pt) pour un cadre demandé r {x, y, w, h} : jamais plus petit que le contenu, dans la
   *  Chart Area. Le modèle n'est pas réécrit : rendu, poignées et export utilisent ce cadre. */
  function fitLegendRect(items, fs, legendPos, r, W, H) {
    var horiz = legendPos === 'top' || legendPos === 'bottom';
    // D11 : besoin réel AVANT bornage ; fits = false quand le contenu ne peut physiquement pas tenir dans le graphique
    // (le cadre est alors borné au graphique, mais l'impossibilité est signalée : needW / needH > W / H)
    var needW = legendNeed(items, fs, horiz, W).minW;
    var w = clampN(Math.max(r.w, Math.min(needW, W)), 0, W);
    var needH = legendNeed(items, fs, horiz, w).h;
    var h = clampN(Math.max(r.h, needH), 0, H);
    // D13 : trois notions distinctes — fits = faisabilité avec la LARGEUR UTILISÉE ; canFit = faisabilité MAXIMALE (largeur
    // disponible du graphique) ; deficit = ce qui manque avec la largeur utilisée (sert à comparer un geste à l'état initial)
    var canFit = needW <= W + 1e-9 && legendNeed(items, fs, horiz, W).h <= H + 1e-9;
    var deficit = Math.max(0, needW - W) + Math.max(0, needH - H);
    return { x: clampN(r.x, 0, W - w), y: clampN(r.y, 0, H - h), w: w, h: h, needW: needW, needH: needH,
      fits: needW <= W + 1e-9 && needH <= H + 1e-9, canFit: canFit, deficit: deficit };
  }
  function clampN(v, a, b) { return Math.max(a, Math.min(Math.max(a, b), v)); }

  /** D14 : une légende AUTOMATIQUE peut déborder à cause de sa position réelle (titre qui la décale, graphique très bas)
   *  même si son besoin tient dans le graphique. Limites du TEXTE rendu (dernière ligne de base + 0,3 × taille) contre les
   *  quatre bords, tolérance de 0,5 pt (arrondis). rect = [x, y, w, h] du bloc dessiné ; horiz : légende haut / bas. */
  function legendPlacementOverflow(rect, horiz, lfs, W, H) {
    var tol = 0.5, bottom = rect[1] + rect[3] - (horiz ? 0.2 : 0.7) * lfs;
    return rect[0] < -tol || rect[1] < -tol || rect[0] + rect[2] > W + tol || bottom > H + tol;
  }
  /** D1 : légende non dessinée faute de place (rendu seulement) ; réapparaît quand la place revient. */
  function hideLegendPart(root) {
    var h = (root.getAttribute('data-texts-hidden') || '').split(',').filter(Boolean); h.push('legend');
    root.setAttribute('data-texts-hidden', h.join(','));
    // signalée explicitement (D11) : groupe vide, non sélectionnable, porteur de l'alerte et de son explication
    var g = svg('g', { 'class': 'dm-workspace-chart__legend', 'data-legend-overflow': 'true', 'data-legend-hidden': '1' }), tip = svg('title');
    tip.textContent = LEGEND_TIP;
    g.appendChild(tip);
    root.appendChild(g);
  }
  var LEGEND_TIP = 'La légende ne peut pas tenir dans ce graphique : agrandissez-le, réduisez la police ou raccourcissez les noms.';
  /** P10-08 D3 : étiquettes de données masquées TEMPORAIREMENT dans le rendu (Workspace et PDF) quand elles compromettent la lisibilité :
   *  (1) une ligne d'étiquette (1,2 × taille) dépasse 40 % de la hauteur de la zone de tracé (anneau / camembert : de son diamètre), ou
   *  (2) les étiquettes couvrent plus de 45 % de la zone de tracé (largeurs mesurées). Modèle, tailles et positions enregistrés inchangés ;
   *  elles réapparaissent dès que la place revient. Même règle à l'export PowerPoint (export_graphiques.etiquettes_masquees). */
  var LABELS_TIP = 'Certaines étiquettes sont temporairement masquées car l’espace disponible est insuffisant. Agrandissez le graphique ou réduisez leur taille.';
  function protectLabels(root, labels, st, plot) {
    var n = labels.childNodes.length;
    if (!n) return;
    var pw = Math.max(1, plot[2] - plot[0]), ph = Math.max(1, plot[3] - plot[1]), look = { family: st.fontFamily || null }, aire = 0, ligne = 0;
    for (var i = 0; i < n; i++) {
      var t = labels.childNodes[i], lfs = Number(t.getAttribute('font-size')) || 10;
      aire += measureWidth(t.textContent, lfs, look) * lfs * 1.2;
      ligne = Math.max(ligne, lfs * 1.2);
    }
    if (ligne <= 0.4 * ph && aire <= 0.45 * pw * ph) { root.appendChild(labels); return; }
    var h = (root.getAttribute('data-texts-hidden') || '').split(',').filter(Boolean); h.push('labels');
    root.setAttribute('data-texts-hidden', h.join(','));
    var g = svg('g', { 'class': 'dm-workspace-chart__datalabels-hidden', 'data-labels-overflow': 'true', 'data-labels-hidden': String(n) }), tip = svg('title');
    tip.textContent = LABELS_TIP;
    g.appendChild(tip);
    root.appendChild(g);
  }
  /* P10-15 (intégration) : apparence des libellés d'un axe — style.axisX / axisY.labelStyle { fontFamily, fontSizePt, color, bold } facultatif ; absent = rendu historique.
     N'agit jamais sur les bornes, graduations, formats ni valeurs. */
  function axisLook(ax, fs, part) {
    var ls = ax && ax.labelStyle && typeof ax.labelStyle === 'object' ? ax.labelStyle : {};
    return { fs: num(ls.fontSizePt) ? ls.fontSizePt : fs, family: typeof ls.fontFamily === 'string' && ls.fontFamily ? fontStack(ls.fontFamily) : null,
      color: typeof ls.color === 'string' && ls.color ? ls.color : null, bold: ls.bold === true,
      hl: typeof ls.highlightColor === 'string' && ls.highlightColor ? ls.highlightColor : null, part: part || null };   // P10-17 : surlignage des graduations ; part = composant cliquable
  }
  function lk(a, attrs) {
    if (a.family) attrs['font-family'] = a.family;
    if (a.color) attrs.style = 'fill:' + a.color;
    if (a.bold) attrs['font-weight'] = '700';
    if (a.hl) attrs['data-dm-hl'] = a.hl;   // P10-17 : peint derrière chaque libellé par paintHighlights (fin de rendu)
    if (a.part && !attrs['data-chart-part']) attrs['data-chart-part'] = a.part;   // P10-17 : les graduations d'un axe se sélectionnent (surlignage)
    return attrs;
  }
  /** P10-17 : titre d'axe — taille effective (style.axisX / axisY.titleStyle.fontSizePt, sinon 1,05 × police du graphique : rendu historique). */
  function axisTitleSize(ax, fs) { var ts = ax && ax.titleStyle; return ts && typeof ts === 'object' && num(ts.fontSizePt) ? ts.fontSizePt : fs * 1.05; }
  /** P10-17 : surlignage du TEXTE (jamais d'un fond de zone) — rectangle derrière chaque <text> porteur (ou enfant d'un porteur) de data-dm-hl,
   *  mêmes proportions que la légende ; la boîte réelle du texte (getBBox) quand le graphique est affiché, sinon la mesure du texte. Même
   *  transformation (titre vertical) et même composant cliquable que le texte. */
  function paintHighlights(root) {
    var list = root.querySelectorAll('text');
    for (var i = 0; i < list.length; i++) {
      var t = list[i], h = t.closest('[data-dm-hl]');
      if (!h || !root.contains(h) || !t.textContent) continue;
      var fsN = t.closest('[font-size]'), size = parseFloat(fsN && fsN.getAttribute('font-size')) || 11, b = null;
      try { b = t.getBBox(); } catch (err) { b = null; }
      if (!b || !(b.width > 0)) {
        var an = t.closest('[text-anchor]'), anchor = an ? an.getAttribute('text-anchor') : 'start', w = measureWidth(t.textContent, size, null);
        var x = parseFloat(t.getAttribute('x')) || 0, y = parseFloat(t.getAttribute('y')) || 0;
        b = { x: anchor === 'middle' ? x - w / 2 : anchor === 'end' ? x - w : x, y: y - size * 0.95, width: w, height: size * 1.2 };
      }
      var part = t.closest('[data-chart-part]'), key = t.closest('[data-chart-key]');   // le titre d'axe porte le composant sur son groupe, pas sur le <text>
      var attrs = { x: b.x - 1, y: b.y, width: b.width + 2, height: b.height, fill: h.getAttribute('data-dm-hl'), transform: t.getAttribute('transform'), 'data-dm-hl-rect': '1' };
      if (part) attrs['data-chart-part'] = part.getAttribute('data-chart-part');
      if (key) attrs['data-chart-key'] = key.getAttribute('data-chart-key');
      var r = svg('rect', attrs);
      t.parentNode.insertBefore(r, t);
    }
  }
  function drawLegend(root, items, legendPos, box, pad) {
    var availW0 = box.right - box.left;   // D12 : largeur disponible AVANT que la légende ne réserve sa place
    var horizPos = legendPos === 'top' || legendPos === 'bottom';
    var lg = box.lg, mt = legendMetrics(items, lg, horizPos ? legendCap(lg, availW0) : box.W * 0.35, horizPos), lfs = mt.lfs, sw = mt.sw, widthOf = mt.swW;
    var legendText = function (g, x, y, it, room) {   // P10-07 : libellé mesuré, ellipse si besoin ; nom complet en infobulle ; clé stable pour l'édition directe
      var shown = fitLine(it.name, lfs, Math.max(0, room), lg.look), a = styledAttrs({ ts: lg.ts, size: lfs }, { x: x, y: y, 'data-legend-key': it.key, 'data-legend-kind': it.kind });
      if (lg.ts.highlightColor) g.appendChild(svg('rect', { x: x - 1, y: y - lfs * 0.95, width: measureWidth(shown, lfs, lg.look) + 2, height: lfs * 1.2, fill: lg.ts.highlightColor }));
      var t = text(g, a, shown);
      if (shown !== it.name) { var tt = svg('title'); tt.textContent = it.name; t.appendChild(tt); }
    };
    // P12-31 : la pastille porte la clé STABLE de sa série / part (data-legend-sw-*, distinct de data-legend-key du libellé : le
    // renommage direct cherche le libellé) ; sert à la synchronisation courbe ↔ légende du Workspace, sans effet sur le rendu
    var drawSwatch = function (g, x, y, it) {
      var mark = function (a) { a['data-legend-sw-key'] = it.key; a['data-legend-sw-kind'] = it.kind; return a; };
      if (it.swatch === 'line') g.appendChild(svg('line', mark({ x1: x, y1: y - sw * 0.35, x2: x + sw * 1.4, y2: y - sw * 0.35, stroke: it.color, 'stroke-width': 2, 'stroke-linecap': 'round' })));
      else if (it.swatch === 'dot') g.appendChild(svg('circle', mark({ cx: x + sw / 2, cy: y - sw * 0.4, r: sw * 0.38, fill: it.color })));
      else g.appendChild(svg('rect', mark({ x: x, y: y - sw * 0.85, width: sw, height: sw, rx: 1.5, fill: it.color })));
    };
    // P10-03 : légende sélectionnable (cadre cliquable jamais peint) ; position et taille manuelles (style.layout.legend)
    // dessinées dans le cadre ajusté (D1), sans changer la place réservée : la zone de traçage ne bouge pas (PowerPoint).
    var g = svg('g', { 'class': 'dm-workspace-chart__legend', 'font-size': lfs, 'data-chart-part': 'legend', 'data-legend-align': legendAlign(lg.ts, horizPos) });
    var hit = svg('rect', { fill: 'none', 'pointer-events': 'all' });
    g.appendChild(hit);
    var m = box.lay && box.lay.legend;
    var fit = m ? fitLegendRect(items, lg, legendPos, { x: m.x * box.W, y: m.y * box.H, w: m.w * box.W, h: m.h * box.H }, box.W, box.H) : null;
    var area = fit ? { left: fit.x, right: fit.x + fit.w, top: fit.y, bottom: fit.y + fit.h } : box;
    var horiz = legendPos === 'top' || legendPos === 'bottom', rect;
    if (horiz) {
      var maxW = area.right - area.left, need = legendNeed(items, lg, true, maxW, true), rowH = lfs * 1.5;
      // D1 : les DONNÉES sont prioritaires — une légende automatique n'occupe jamais plus de 30 % de la hauteur : rangées en trop non dessinées
      // (signalées), aucune rangée possible = légende masquée dans le rendu seulement (data-texts-hidden) ; modèle, police et noms intacts
      if (!fit) {
        var maxRows = Math.floor(0.3 * box.H / rowH + 1e-9);
        if (need.rows.length > maxRows) {
          if (maxRows < 1) { hideLegendPart(root); return; }
          need = { rows: need.rows.slice(0, maxRows), w: need.w, h: maxRows * rowH, minW: need.minW }; g.setAttribute('data-legend-cut', '1');
        }
      }
      var mh = legendMetrics(items, lg, legendCap(lg, maxW), true);   // mêmes largeurs que legendNeed (plafond lié à la largeur de la légende)
      var align = legendAlign(lg.ts, true);
      var y0 = fit || legendPos === 'top' ? area.top + lfs : box.bottom - need.h + lfs;
      need.rows.forEach(function (row, ri) {
        var x = legendOrigin(area.left, maxW, rowUsed(mh.item, row), align);
        row.forEach(function (i, k) {
          var it = items[i], y = y0 + ri * rowH;
          drawSwatch(g, x, y, it);
          legendText(g, x + widthOf(it) + 4, y, it, mh.nameW(it));
          x += mh.item[i] + (k < row.length - 1 ? LEGEND_GAP : 0);
        });
      });
      var blockW = 0;
      need.rows.forEach(function (row) { blockW = Math.max(blockW, rowUsed(mh.item, row)); });
      rect = [legendOrigin(area.left, maxW, blockW, align), y0 - lfs, blockW, need.h];
      var autoH = fit ? legendNeed(items, lg, true, box.right - box.left, true).h : need.h;
      if (legendPos === 'top') box.top += autoH + lfs * 0.4; else box.bottom -= autoH + lfs * 0.2;
    } else {
      var colAuto = Math.min((box.right - box.left) * 0.35, mt.col);
      var colW = fit ? area.right - area.left : colAuto;
      var x0 = fit || legendPos === 'left' ? area.left : box.right - colW;
      var shown = items.length;   // D1 : entrées qui tiennent dans la hauteur du graphique (automatique) ; les autres ne sont pas dessinées (signalé)
      if (!fit) {
        shown = Math.min(items.length, Math.floor((box.H - 2 * pad - area.top + pad) / (lfs * 1.6)));
        if (shown < 1) { hideLegendPart(root); return; }
        if (shown < items.length) g.setAttribute('data-legend-cut', '1');
      }
      items.slice(0, shown).forEach(function (it, i) {
        var y = area.top + lfs + i * lfs * 1.6;
        drawSwatch(g, x0, y, it);
        legendText(g, x0 + widthOf(it) + 4, y, it, colW - widthOf(it) - 4);
      });
      rect = [x0, area.top, colW, shown * lfs * 1.6 + lfs * 0.4];
      if (legendPos === 'left') box.left += colAuto + pad; else box.right -= colAuto + pad;
    }
    if (fit) rect = [fit.x, fit.y, fit.w, fit.h];   // cadre sélectionné = cadre réellement utilisé
    hit.setAttribute('x', rect[0]); hit.setAttribute('y', rect[1]); hit.setAttribute('width', Math.max(0, rect[2])); hit.setAttribute('height', Math.max(0, rect[3]));
    if (box.parts) box.parts.legend = rect;
    // D12 : légende AUTOMATIQUE contrôlée comme la manuelle (largeur réellement utilisée par le rendu), sans changer sa disposition
    var chk = fit || fitLegendRect(items, lg, legendPos, { x: 0, y: 0, w: horiz ? availW0 : Math.min(availW0 * 0.35, mt.col), h: 0 }, box.W, box.H);
    // D14 : position réelle de la légende automatique (décalée par le titre, etc.) ; la manuelle est déjà bornée au graphique
    var placed = !fit && legendPlacementOverflow(rect, horiz, lfs, box.W, box.H);
    if (!chk.fits || placed || g.hasAttribute('data-legend-cut')) {   // D11 (+ D1 : entrées non dessinées) — interface seule, infobulle explicative
      g.setAttribute('data-legend-overflow', 'true');
      var tip = svg('title');
      tip.textContent = LEGEND_TIP;
      g.appendChild(tip);
    }
    over(root, box, g);
  }
  /** D3 : titres et légende au-dessus de la zone de traçage, des séries et des étiquettes (ordre de PowerPoint) ; ils
   *  sont ajoutés en fin de rendu. Sans boîte de rendu (appel direct) : ajout immédiat. */
  function over(root, box, node) { if (box && box.over) box.over.push(node); else root.appendChild(node); }
  /** D2 : boîte d'un titre (pt) — largeur du texte complet + 4 pt, hauteur 1,2 × taille + 3,5 pt (au moins la boîte
   *  mesurée dans PowerPoint réel), bornées par la Chart Area. Vertical : dimensions échangées. */
  function titleBox(value, tfs, vertical, W, H, look) {
    var w = (look ? measureWidth(String(value), tfs, look) : textWidth(String(value), tfs)) + 4, h = tfs * 1.2 + 3.5;
    return vertical ? { w: Math.min(h, W), h: Math.min(w, H) } : { w: Math.min(w, W), h: Math.min(h, H) };
  }

  /** Titres d'axes : place réservée dans la zone de tracé avant le calcul des échelles. */
  function axisTitles(root, st, box, fs, withY2) {
    var ax = st.axisX || {}, ay = st.axisY || {}, ay2 = st.axisY2 || {};
    var tfs = fs * 1.05, tX = axisTitleSize(ax, fs), tY = axisTitleSize(ay, fs);   // P10-17 : taille propre de chaque titre d'axe (absente = 1,05 × police)
    var out = { left: 0, right: 0, bottom: 0 };
    // P10-03 : titres des axes X et Y déplaçables (style.layout.axisTitleX / axisTitleY) ; place réservée inchangée
    if (ax.show !== false && ax.title) {
      axisTitle(root, box, 'axisTitleX', ax.title, false, (box.left + box.right) / 2, box.bottom - tX * 0.2, tX, Math.floor((box.right - box.left) / (tX * 0.54)), ax.titleStyle);
      out.bottom = tX * 1.4;
    }
    var vTitle = function (value, x, rot) {
      var cy = (box.top + box.bottom - out.bottom) / 2;
      text(root, { x: x, y: cy, 'text-anchor': 'middle', 'font-size': tfs, transform: 'rotate(' + rot + ' ' + x + ' ' + cy + ')', 'class': 'dm-workspace-chart__axis-title' },
        truncate(value, Math.floor((box.bottom - box.top) / (tfs * 0.54))));
    };
    if (ay.show !== false && ay.title) {
      axisTitle(root, box, 'axisTitleY', ay.title, true, box.left + tY * 0.85, (box.top + box.bottom - out.bottom) / 2, tY, Math.floor((box.bottom - box.top) / (tY * 0.54)), ay.titleStyle);
      out.left = tY * 1.4;
    }
    if (withY2 && ay2.show && ay2.title) { vTitle(ay2.title, box.right - tfs * 0.85, 90); out.right = tfs * 1.4; }   // axe secondaire : position automatique
    return out;
  }

  /* P12-16 : position d'une catégorie en O(1). Remplace `cats.indexOf(x)` (≈ n² comparaisons sur un historique quotidien de plusieurs milliers de points :
     ~1,7 s pour 4 séries × 5 000 observations) ; mêmes résultats (première occurrence, égalité stricte), aucune observation ignorée ni déplacée. */
  /* P12-35 (C2) : les abscisses sont l'union des dates des séries ; sur un axe de dates elles suivent l'ordre chronologique, quelles que soient
     les séries qui les apportent. Chaque valeur reste associée à sa date (catIdx). Catégories textuelles : ordre enregistré. */
  function chronological(cats, xKind) {
    var A = DM.workspace && DM.workspace.axisX;
    if (!A || xKind !== 'date' || !cats.every(function (c) { return A.dayNumber(String(c)) !== null; })) return cats;
    return cats.sort(function (a, b) { return A.dayNumber(String(a)) - A.dayNumber(String(b)); });
  }
  function catIndexer(cats) {
    var m = new Map();
    for (var i = 0; i < cats.length; i++) if (!m.has(cats[i])) m.set(cats[i], i);
    return function (x) { var v = m.get(x); return v === undefined ? -1 : v; };
  }
  function fillSeries(content, st) {
    if (!REBASE_MAIN.includes(content.chartType) || stackingOf(content, st)) return [];
    return (content.series || []).filter(function (s) {
      var secondary = ((st.seriesStyles || {})[s.seriesKey] || {}).axis === 'secondary';
      return rebaseTypeOf(content, st, s) === 'line' && (!secondary || !!st.axisY2);
    }).map(function (s) {
      return { key: s.seriesKey, label: s.label || s.seriesKey,
        axis: ((st.seriesStyles || {})[s.seriesKey] || {}).axis === 'secondary' ? 'secondary' : 'primary', series: s };
    });
  }

  function fillPairReason(a, b) {
    if (a.key === b.key || a.axis !== b.axis) return 'Choisissez deux courbes distinctes sur le même axe Y.';
    var natureA = a.series.synthetic ? 'cumulative' : a.series.percentNature;
    var natureB = b.series.synthetic ? 'cumulative' : b.series.percentNature;
    return natureA && natureB && natureA !== natureB ? 'Les natures de pourcentage déclarées diffèrent.' : '';
  }

  function fillSegments(points, indexOf, chronologicalOrder) {
    var counts = new Map(), visible = [];
    points.forEach(function (p) {
      var index = indexOf(p.x);
      if (index < 0) return;
      counts.set(index, (counts.get(index) || 0) + 1);
      visible.push({ index: index, value: p.y });
    });
    if (chronologicalOrder) visible.sort(function (a, b) { return a.index - b.index; });
    var segments = new Map();
    for (var i = 1; i < visible.length; i++) {
      var a = visible[i - 1], b = visible[i];
      // Une courbe catégorielle à tracé rétrograde ne définit pas une surface univoque.
      if (a.index > b.index) return new Map();
      if (counts.get(a.index) === 1 && counts.get(b.index) === 1 && num(a.value) && num(b.value)) {
        segments.set(a.index, { end: b.index, from: a.value, to: b.value });
      }
    }
    return segments;
  }

  function fillGeometry(content, st, model, zones) {
    var available = new Map(fillSeries(content, st).map(function (s) { return [s.key, s]; }));
    var indexOf = catIndexer(model.cats), cached = new Map();
    function segmentsOf(s) {
      if (!cached.has(s.key)) cached.set(s.key, fillSegments(s.series.cachedPoints || [], indexOf, model.datesOk));
      return cached.get(s.key);
    }
    return zones.map(function (zone) {
      var a = available.get(zone.seriesA), b = available.get(zone.seriesB), between = zone.mode === 'between';
      var segments = [];
      var axis = a && (a.axis === 'secondary' ? model.sc2 : model.sc);
      var reason = !a || (between && !b) ? 'Série absente ou incompatible.' :
        axis && axis.invalid ? 'Les limites de l’axe Y sont incompatibles.' : between ? fillPairReason(a, b) : '';
      if (!reason) {
        var other = between ? segmentsOf(b) : null;
        segmentsOf(a).forEach(function (segment, index) {
          var opposite = other && other.get(index);
          if (other && (!opposite || segment.end !== index + 1 || opposite.end !== segment.end)) return;
          segments.push({ start: index, end: segment.end, upper: segment, lower: opposite });
        });
        if (!segments.length) reason = between ? 'Aucun intervalle commun sans lacune.' : 'Aucun segment de courbe à remplir.';
      }
      return { zone: zone, series: a && a.series, segments: segments, reason: reason };
    });
  }

  function fillPath(segments, xOf, yOf, bottom) {
    function vertex(x, y) { return x.toFixed(2) + ' ' + y.toFixed(2); }
    return segments.map(function (segment) {
      var l = xOf(segment.start), r = xOf(segment.end);
      var a = yOf(segment.upper.from), b = yOf(segment.upper.to);
      var c = segment.lower ? yOf(segment.lower.from) : bottom;
      var d = segment.lower ? yOf(segment.lower.to) : bottom;
      if (l === r || (a === c && b === d)) return '';
      var start = a - c, end = b - d;
      var ap = vertex(l, a), bp = vertex(r, b), cp = vertex(l, c), dp = vertex(r, d);
      if ((start < 0 && end > 0) || (start > 0 && end < 0)) {
        // Intersection dans le repère du SVG uniquement.
        var t = start / (start - end);
        var p = vertex(l + t * (r - l), a + t * (b - a));
        return 'M' + ap + 'L' + p + 'L' + cp + 'Z M' + p + 'L' + bp + 'L' + dp + 'Z';
      }
      return 'M' + ap + 'L' + bp + 'L' + dp + 'L' + cp + 'Z';
    }).join(' ');
  }

  function drawFills(root, content, st, model, xOf, yFor, L, T, R, B) {
    var zones = (st.fillZones || []).filter(function (z) { return z.enabled; });
    if (!zones.length) return;
    var paths = fillGeometry(content, st, model, zones).filter(function (entry) { return !entry.reason; });
    if (!paths.length) return;
    var id = 'dm-clip-' + (++clipSeq), clip = svg('clipPath', { id: id });
    clip.appendChild(svg('rect', { x: L, y: T, width: R - L, height: B - T }));
    root.appendChild(clip);
    var layer = svg('g', { 'clip-path': 'url(#' + id + ')', 'pointer-events': 'none', 'aria-hidden': 'true' });
    paths.forEach(function (entry) {
      var d = fillPath(entry.segments, xOf, yFor(entry.series), B);
      layer.appendChild(svg('path', { d: d, fill: entry.zone.color, 'fill-opacity': entry.zone.opacity / 100,
        stroke: 'none', 'data-dm-fill-zone': entry.zone.id }));
    });
    root.appendChild(layer);
  }
  /* P10-13 (D1) : modèle d'échelle EFFECTIF des courbes, aires et colonnes (catégories visibles, fenêtre de dates, empilement, échelles Y) : source
     UNIQUE du rendu, des graduations, du quadrillage et du menu Quadrillage (aucun second calcul). */
  function xyModel(content, series, st) {
    var main = content.chartType, styles = st.seriesStyles || {};
    var typeOf = function (s) { var t = (styles[s.seriesKey] || {}).chartType; return t || main; };
    var axisOf = function (s) { return (styles[s.seriesKey] || {}).axis === 'secondary' ? 'secondary' : 'primary'; };
    var axisY = st.axisY || {}, axisX = st.axisX || {};
    var axisY2 = st.axisY2 && typeof st.axisY2 === 'object' ? st.axisY2 : null;
    var AXT = DM.workspace && DM.workspace.axisX;
    var cats = [];
    var seen = new Set();
    series.forEach(function (s) {
      s.cachedPoints.forEach(function (p) { if (!seen.has(p.x)) { seen.add(p.x); cats.push(p.x); } });   // P12-16 : Set, plus de balayage linéaire par point
    });
    /* P10-11 : fenêtre de limites de dates (affichage seul : les points hors fenêtre ne sont pas dessinés, jamais supprimés) et
       échelle temporelle proportionnelle (timeScale « time ») : observations triées par date, positionnées selon leur vraie date. */
    var datesOk = !!(AXT && content.xKind === 'date' && cats.length && cats.every(function (c) { return AXT.dayNumber(String(c)) !== null; }));
    var timeMode = datesOk && axisX.timeScale === 'time', days = null, tLo = 0, tHi = 0;
    if (datesOk) {
      var wLo = AXT && typeof axisX.min === 'string' ? AXT.dayNumber(axisX.min) : null, wHi = AXT && typeof axisX.max === 'string' ? AXT.dayNumber(axisX.max) : null;
      cats = chronological(cats, content.xKind);
      cats = cats.filter(function (c) { var d = AXT.dayNumber(String(c)); return (wLo === null || d >= wLo) && (wHi === null || d <= wHi); });
      days = cats.map(function (c) { return AXT.dayNumber(String(c)); });
      tLo = wLo !== null ? wLo : days[0]; tHi = wHi !== null ? wHi : days[days.length - 1];
      if (!days.length) timeMode = false;
    }
    var catIdx = catIndexer(cats);   // P12-16 : cats est définitif ici (tri et fenêtre de dates appliqués)
    var stack = stackingOf(content, st);
    var stacked = stack ? stackSegments(series, cats, stack, main === 'area') : null;
    var scaleFor = function (axis, ax) {
      if (stacked && axis === 'primary') {
        var extent = stack === 'percent' && stacked.extent.every(function (v) { return v === 0; }) ? [0, 100] : stacked.extent;
        return computeScale(extent, true, ax.min, ax.max, false, axis === 'primary' ? yMajorStep(ax) : undefined);
      }
      var values = [], zero = false;
      series.forEach(function (s) {
        if (axisOf(s) !== axis) return;
        if (typeOf(s) !== 'line') zero = true;
        s.cachedPoints.forEach(function (p) { if (num(p.y) && (!datesOk || catIdx(p.x) !== -1)) values.push(p.y); });   // fenêtre de dates : échelle des points visibles
      });
      if (!values.length) values = [0];
      return computeScale(values, zero, ax.min, ax.max, false, axis === 'primary' ? yMajorStep(ax) : undefined);
    };
    var sc = scaleFor('primary', axisY);
    var sc2 = axisY2 ? scaleFor('secondary', axisY2) : null;
    return { cats: cats, datesOk: datesOk, timeMode: timeMode, days: days, tLo: tLo, tHi: tHi, stack: stack, stacked: stacked, sc: sc, sc2: sc2 };
  }

  /* --- Courbes, aires, histogrammes, combinés, axe secondaire ---------------------------- */
  function drawXY(root, content, series, st, colorOf, box) {
    var fs = box.fs * 0.85;
    var main = content.chartType;
    var styles = st.seriesStyles || {};
    var typeOf = function (s) { var t = (styles[s.seriesKey] || {}).chartType; return t || main; };
    var axisOf = function (s) { return (styles[s.seriesKey] || {}).axis === 'secondary' ? 'secondary' : 'primary'; };
    var axisY = st.axisY || {};
    var axisX = st.axisX || {};
    var aY = axisLook(axisY, fs, 'axisY'), aX = axisLook(axisX, fs, 'axisX');   // P10-15 : apparence des libellés des axes ; P10-17 : graduations sélectionnables
    var axisY2 = st.axisY2 && typeof st.axisY2 === 'object' ? st.axisY2 : null;
    var hasY2 = !!axisY2 && axisY2.show !== false;

    var M = xyModel(content, series, st);   // P10-13 (D1) : modèle d'échelle commun avec le menu Quadrillage
    var cats = M.cats, datesOk = M.datesOk, timeMode = M.timeMode, days = M.days, tLo = M.tLo, tHi = M.tHi, stack = M.stack, stacked = M.stacked, sc = M.sc, sc2 = M.sc2;
    var catIdx = catIndexer(cats);   // P12-16
    var AXT = DM.workspace && DM.workspace.axisX;
    var yFmt = stack === 'percent' ? PERCENT_AXIS : axisFormat(axisY.format, true);   // 100 % : l'axe porte des parts ; P10-12 : décimales de l'axe Y respectées (0 à 4)
    var y2Fmt = axisY2 ? axisFormat(axisY2.format) : null;
    var tickLabels = sc.ticks.map(function (v) { return U.formatNumber(v, yFmt); });
    var tick2Labels = sc2 ? sc2.ticks.map(function (v) { return U.formatNumber(v, y2Fmt); }) : [];
    var titles = axisTitles(root, st, box, box.fs, !!axisY2);
    var yLabelW = axisY.show === false ? 0 : Math.max.apply(null, tickLabels.map(function (l) { return textWidth(l, aY.fs); })) + aY.fs * 0.6;
    var y2LabelW = hasY2 ? Math.max.apply(null, tick2Labels.map(function (l) { return textWidth(l, fs); })) + fs * 0.6 : 0;
    var xLabelH = axisX.show === false ? 0 : aX.fs * 1.7;
    var L = box.left + titles.left + yLabelW, R = box.right - titles.right - y2LabelW, T = box.top + fs * 0.4, B = box.bottom - titles.bottom - xLabelH;
    var mp = manualPlot(box);   // P10-03 : zone de traçage intérieure manuelle (c:layoutTarget inner)
    if (mp) { L = mp.L; R = mp.R; T = mp.T; B = mp.B; }
    if (R - L < 10 || B - T < 10) return;
    var n = cats.length;
    var anyColumn = series.some(function (s) { return typeOf(s) === 'column'; });
    var flushDates = datesOk && !anyColumn;
    var band, inset, xOf, timeGroupW, colDays, pxPerDay;
    // Courbes/aires : marge interne pour que les libellés extrêmes restent dans le cadre ; avec des colonnes, centre des bandes.
    // P11-38 : sur un axe de dates SANS colonne, aucune marge artificielle : la première date du domaine est au bord gauche de la zone de tracé,
    // la dernière au bord droit (bornes automatiques ou personnalisées = bords du domaine). Colonnes et combinés (anyColumn) : inchangés.
    // P11-38 : un libellé centré sur une extrémité (graduation ou étiquette de donnée) qui sortirait du contenu du graphique (marges comprises)
    // est aligné sur son bord (début / fin) : la géométrie du tracé reste intacte (aucune marge réservée), seul l'ancrage du texte change.
    var edgeAnchor = function (x, label, size) {
      if (!flushDates) return 'middle';
      var half = textWidth(label, size) / 2;
      return x - half < box.left ? 'start' : x + half > box.right ? 'end' : 'middle';
    };
    var place = function () {   // P12-30 : rappelée si des libellés inclinés demandent un peu de place à gauche
      band = (R - L) / Math.max(1, n);
      inset = anyColumn || flushDates ? 0 : Math.min((R - L) / 6, fs * 1.8);
      xOf = anyColumn
        ? function (i) { return L + band * (i + 0.5); }
        : function (i) { return n === 1 ? (L + R) / 2 : L + inset + i * (R - L - 2 * inset) / (n - 1); };
      timeGroupW = 0; colDays = []; pxPerDay = 0;
      if (timeMode) {   // positions selon la vraie date ; largeur = fraction de l'écart de référence, jamais une durée fixe
        var spanD = tHi - tLo, refGap = Infinity;
        // P12-01 : seules les colonnes réellement dessinées (y numérique) fixent l'écart. Une courbe, une valeur absente ou
        // un point isolé plus proche ne rétrécit pas toutes les colonnes. Les dates ne sont ni déplacées ni inventées.
        if (anyColumn) {
          series.forEach(function (s) {
            if (typeOf(s) !== 'column') return;
            s.cachedPoints.forEach(function (p) {
              if (!num(p.y)) return;
              var d = AXT.dayNumber(String(p.x));
              if (d !== null && colDays.indexOf(d) === -1) colDays.push(d);
            });
          });
          colDays.sort(function (a, b) { return a - b; });
          var gaps = [];
          for (var gi = 1; gi < colDays.length; gi++) if (colDays[gi] > colDays[gi - 1]) gaps.push(colDays[gi] - colDays[gi - 1]);
          if (gaps.length) {
            gaps.sort(function (a, b) { return a - b; });
            var med = gaps[Math.floor((gaps.length - 1) / 2)];
            // Écart minimal si les écarts sont homogènes (géométrie P11-30 / P11-38 inchangée). S'il est isolé
            // (moins de la moitié de la médiane), la médiane fixe la largeur ; la paire serrée est rétrécie plus bas.
            refGap = gaps[0] >= med * 0.5 ? gaps[0] : med;
          }
        }
        var inset0 = inset, ins = inset0, W = R - L;   // P11-38 : inset0 = 0 sur un axe de dates sans colonne
        if (anyColumn) {   // marge = demi-groupe de l'écart de référence (médiane) ; une observation unique garde 72 % du cadre
          if (isFinite(refGap) && spanD > 0) { var kk = 0.72 * refGap / spanD; timeGroupW = Math.min(kk * (W - 2) / (1 + kk), W * 0.72); }
          else timeGroupW = (W - 2) * 0.72;
          ins = Math.max(inset0, timeGroupW / 2 + 1);
        }
        pxPerDay = spanD > 0 ? (R - L - 2 * ins) / spanD : 0;
        xOf = function (i) { return spanD > 0 ? L + ins + (days[i] - tLo) / spanD * (R - L - 2 * ins) : (L + R) / 2; };
      }
    };
    place();

    // P12-30 : disposition intelligente des libellés d'un axe de dates strictement croissantes (cadence régulière, angle, taille)
    var AXL = DM.workspace && DM.workspace.axisX, dl30 = null;
    var dayList = content.xKind === 'date' && AXL ? cats.map(function (c) { return AXL.dayNumber(String(c)); }) : null;
    var dayLabel = function (i) { return formatCategory(cats[i], content.xKind, axisX); };
    // une seule période affichable (ex. trois jours du même mois au format « mois année ») : rien à répartir, rendu historique conservé
    if (dayList && n > 0 && axisX.show !== false && dayList.every(function (d, i) { return d !== null && (i === 0 || d > dayList[i - 1]); }) &&
        cats.some(function (c, i) { return dayLabel(i) !== dayLabel(0); })) {
      var opt = AXL.layoutOptions(axisX), L0 = L, memo = {};
      var ls = axisX.labelStyle && typeof axisX.labelStyle === 'object' ? axisX.labelStyle : {};
      dl30 = AXL.layoutDates({ days: dayList, fmt: axisX.labelFormat || 'monthYear', ticks: axisX.ticks, time: timeMode,
        xs: function (extra) {
          if (!memo[extra]) { L = L0 + extra; place(); memo[extra] = cats.map(function (c, i) { return xOf(i); }); L = L0; place(); }
          return memo[extra];
        },
        minX: box.left, maxX: box.right, edge: 2, maxExtra: mp ? 0 : (R - L) * 0.15, hardHeight: mp ? 0 : (box.bottom - titles.bottom - T) * 0.6,
        maxHeight: mp ? Math.max(aX.fs * 1.7, box.H - B - 2) : Math.max(aX.fs * 1.7, (box.bottom - titles.bottom - T) * 0.32),
        font: opt.fontSizePt !== null ? opt.fontSizePt : aX.fs, fixed: opt.fontSizePt !== null || num(ls.fontSizePt), minFont: opt.minFontPt,
        angle: opt.angle, density: opt.density, family: ls.fontFamily || st.fontFamily || 'Calibri', bold: ls.bold === true,
        label: dayLabel });
      if (dl30.extraLeft) { L = L0 + dl30.extraLeft; place(); }
      if (!mp) B = box.bottom - titles.bottom - dl30.height;
    }
    // P12-30 (A1) : noms de catégories longs → mêmes noms, même inclinaison et même saut que dans PowerPoint
    var noms = null;
    if (!dl30 && AXL && content.xKind === 'category' && n > 0 && axisX.show !== false && !(axisX.ticks && typeof axisX.ticks === 'object')) {
      var lsN = axisX.labelStyle && typeof axisX.labelStyle === 'object' ? axisX.labelStyle : {};
      noms = AXL.layoutNames({ labels: cats.map(function (c) { return formatCategory(c, content.xKind, axisX); }), left: L, right: R,
        minX: box.left, maxExtra: mp ? 0 : (R - L) * 0.3, maxHeight: mp ? box.H - B - 2 : (box.bottom - titles.bottom - T) * 0.55,
        font: aX.fs, minFont: num(lsN.fontSizePt) ? aX.fs : 7, family: lsN.fontFamily || st.fontFamily || 'Calibri', bold: lsN.bold === true });
      if (noms) {
        if (noms.extraLeft) { L += noms.extraLeft; place(); }
        if (!mp) B = box.bottom - titles.bottom - noms.height;
      }
    }
    if (B - T < 10) return;
    plotArea(root, st, box, L, T, R, B);
    var yOf = function (v) { return B - (v - sc.min) / (sc.max - sc.min) * (B - T); };
    var y2Of = sc2 ? function (v) { return B - (v - sc2.min) / (sc2.max - sc2.min) * (B - T); } : yOf;
    var yFor = function (s) { return axisOf(s) === 'secondary' && sc2 ? y2Of : yOf; };

    var grid = svg('g'), gridV = gridCfg(st, 'value'), gridC = gridCfg(st, 'category');   // P10-13 : quadrillage derrière les données
    sc.ticks.forEach(function (v, i) {
      var y = yOf(v);
      if (gridV.show) gridLine(grid, gridV, 'value', false, { x1: L, x2: R, y1: y, y2: y });
      if (axisY.show !== false) text(grid, lk(aY, { x: L - aY.fs * 0.4, y: y + aY.fs * 0.35, 'text-anchor': 'end', 'font-size': aY.fs, 'class': 'dm-workspace-chart__label' }), tickLabels[i]);
    });
    if (gridV.show && gridV.minor) (valueGridMinor(sc, axisY) || []).forEach(function (v) { var y = yOf(v); gridLine(grid, gridV, 'value', true, { x1: L, x2: R, y1: y, y2: y }); });
    var minorInfo = yMinorInfo(sc, axisY);
    grid.setAttribute('data-dm-minor-y-mode', minorInfo.mode);   // D3-D : mode EFFECTIF (custom | auto | fallback | impossible | none)
    if (axisY.show !== false) minorInfo.values.forEach(function (v) {   // P10-12 : graduations secondaires de l'axe Y
      var y = yOf(v);
      grid.appendChild(svg('line', { x1: L - fs * 0.3, x2: L, y1: y, y2: y, 'class': 'dm-workspace-chart__axis', 'data-dm-minor-y': '1' }));
    });
    if (hasY2) {
      sc2.ticks.forEach(function (v, i) {
        text(grid, { x: R + fs * 0.4, y: y2Of(v) + fs * 0.35, 'text-anchor': 'start', 'font-size': fs, 'class': 'dm-workspace-chart__label dm-workspace-chart__label--y2' }, tick2Labels[i]);
      });
      axisLine(grid, axisY2, true, { x1: R, x2: R, y1: T, y2: B });
    }
    root.appendChild(grid);

    var baseY = yOf(Math.max(sc.min, Math.min(0, sc.max)));
    axisLine(root, axisX, true, { x1: L, x2: R, y1: baseY, y2: baseY });   // P11-29 : trait de l'axe X (au croisement de la valeur 0)
    axisLine(root, axisY, false, { x1: L, x2: L, y1: T, y2: B });          // P11-29 : trait de l'axe Y principal (absent par défaut, comme avant)

    var AXX = DM.workspace && DM.workspace.axisX, tk = axisX.ticks;
    var smartX = !!(AXX && (timeMode || (tk && typeof tk === 'object')) && content.xKind !== 'number' && n > 0 &&
      (content.xKind !== 'date' || cats.every(function (c, i) { var d = AXX.dayNumber(String(c)); return d !== null && (i === 0 || d > AXX.dayNumber(String(cats[i - 1]))); })));   // dates strictement croissantes
    var picked = null;
    if (smartX) {   // P10-13 : graduations X calculées même axe masqué (le quadrillage vertical d'un axe de dates les suit)
      // P10-11 : graduations choisies parmi les observations réelles (classique : ancrage sur la 1re ; intelligent : sur la dernière)
      var widest = Math.max.apply(null, cats.map(function (c) { return textWidth(formatCategory(c, content.xKind, axisX), fs); })) + fs * 0.9;
      picked = AXX.selectTicks(cats.map(function (c) { return { day: content.xKind === 'date' ? AXX.dayNumber(String(c)) : undefined }; }),
        axisX, content.xKind, Math.max(1, Math.floor((R - L) / widest)));
      // chevauchements : écart minimal en pixels entre libellés (positions réelles, utile quand les dates sont irrégulières) ;
      // les libellés sont retenus depuis l'ancre (dernière observation en mode intelligent), jamais déplacés
      var fromLast = !!(tk && tk.mode === 'smart' && tk.keepLast !== false), keptPx = [], ordered = fromLast ? picked.major.slice().reverse() : picked.major.slice();
      ordered.forEach(function (i) { if (keptPx.every(function (j) { return Math.abs(xOf(i) - xOf(j)) >= widest; })) keptPx.push(i); });
      picked.major = keptPx.sort(function (a, b) { return a - b; });
      if (dl30) { picked.major = dl30.indices.slice(); picked.minor = picked.minor.filter(function (i) { return picked.major.indexOf(i) === -1; }); }
    }
    // P10-13 : quadrillage vertical (axe des abscisses). Axe de dates natif : graduations X effectives ; catégories : une ligne toutes les N
    // catégories aux limites de bandes (convention PowerPoint c:tickMarkSkip), lignes intermédiaires au milieu de chaque intervalle.
    if (gridC.show && n > 0) {
      var cg;
      if (timeMode) cg = { major: (picked ? picked.major : cats.map(function (c, i) { return i; })).map(xOf),
        minor: picked && gridC.minor && dateGridMinorOk(axisX) ? picked.minor.map(xOf) : [] };
      else {
        var stepX = n > 1 ? (R - L - 2 * inset) / (n - 1) : 0, dCat = dateCategoryAxis(content, axisX, cats);
        cg = categoryGridPositions(n, dCat ? 1 : gridC.every, gridC.minor && !dCat, anyColumn ? function (k) { return L + band * k; }
          // courbes / aires : points en retrait ; limite k entre les points k-1 et k, limites extrêmes sur les bords de la zone (comme PowerPoint)
          : function (k) { return n === 1 || k >= n ? L + (R - L) * Math.min(1, k / n) : k <= 0 ? L : Math.min(R, Math.max(L, L + inset + (k - 0.5) * stepX)); });
      }
      var inX = function (x) { return x >= L - 0.01 && x <= R + 0.01; };
      cg.major.filter(inX).forEach(function (x) { gridLine(grid, gridC, 'category', false, { x1: x, x2: x, y1: T, y2: B }); });
      cg.minor.filter(inX).forEach(function (x) { gridLine(grid, gridC, 'category', true, { x1: x, x2: x, y1: T, y2: B }); });
    }
    if (axisX.show !== false && dl30) {
      var gd = svg('g', lk(aX, { 'font-size': dl30.font, 'class': 'dm-workspace-chart__label', 'text-anchor': 'middle',
        'data-dm-layout': [dl30.angle, dl30.font, dl30.unit, dl30.step, dl30.fit ? 'ok' : 'insuffisant'].join('|') }));
      if (smartX) gd.setAttribute('data-dm-ticks', 'x');
      dl30.indices.forEach(function (i) {
        var lab = formatCategory(cats[i], content.xKind, axisX), x = xOf(i);
        if (!dl30.angle) {
          var anc = edgeAnchor(x, lab, dl30.font);
          text(gd, { x: x, y: B + dl30.font * 1.25, 'data-dm-tick': String(i), 'text-anchor': anc === 'middle' ? null : anc }, lab);
          return;
        }
        var tx = x + dl30.font * 0.3, ty = B + dl30.font * 0.95;
        text(gd, { x: tx, y: ty, 'data-dm-tick': String(i), 'text-anchor': 'end', transform: 'rotate(-' + dl30.angle + ' ' + tx + ' ' + ty + ')' }, lab);
      });
      if (smartX) picked.minor.forEach(function (i) { gd.appendChild(svg('line', { x1: xOf(i), x2: xOf(i), y1: B, y2: B + fs * 0.3, 'class': 'dm-workspace-chart__axis' })); });
      root.appendChild(gd);
    } else if (axisX.show !== false && smartX) {
      var gx = svg('g', lk(aX, { 'font-size': aX.fs, 'class': 'dm-workspace-chart__label', 'text-anchor': 'middle', 'data-dm-ticks': 'x' }));
      picked.major.forEach(function (i) {
        var lab = formatCategory(cats[i], content.xKind, axisX), anc = edgeAnchor(xOf(i), lab, aX.fs);
        text(gx, { x: xOf(i), y: B + aX.fs * 1.25, 'data-dm-tick': String(i), 'text-anchor': anc === 'middle' ? null : anc }, lab);
      });
      picked.minor.forEach(function (i) { gx.appendChild(svg('line', { x1: xOf(i), x2: xOf(i), y1: B, y2: B + fs * 0.3, 'class': 'dm-workspace-chart__axis' })); });
      root.appendChild(gx);
    } else if (noms) {
      var gn = svg('g', lk(aX, { 'font-size': noms.font, 'class': 'dm-workspace-chart__label', 'data-dm-noms': [noms.angle, noms.step, noms.font, noms.cut ? 'abrege' : 'complet'].join('|') }));
      noms.indices.forEach(function (i, k) {
        var tx = xOf(i) + noms.font * 0.3, ty = B + noms.font * 0.95;
        text(gn, { x: tx, y: ty, 'text-anchor': 'end', transform: 'rotate(-' + noms.angle + ' ' + tx + ' ' + ty + ')' }, noms.texts[k]);
      });
      root.appendChild(gn);
    } else if (axisX.show !== false) {
      var maxLabels = Math.max(1, Math.floor((R - L) / (aX.fs * 3.6)));
      var every = Math.max(1, Math.ceil(n / maxLabels));
      var xl = svg('g', lk(aX, { 'font-size': aX.fs, 'class': 'dm-workspace-chart__label', 'text-anchor': 'middle' }));
      cats.forEach(function (c, i) {
        if (i % every !== 0 && i !== n - 1) return;
        if (i === n - 1 && i % every !== 0 && (n - 1) % every < every * 0.6) return;
        var labC = truncate(formatCategory(c, content.xKind, axisX), Math.max(3, Math.floor(band * every / (aX.fs * 0.55)))), ancC = edgeAnchor(xOf(i), labC, aX.fs);
        text(xl, { x: xOf(i), y: B + aX.fs * 1.25, 'text-anchor': ancC === 'middle' ? null : ancC }, labC);
      });
      root.appendChild(xl);
    }

    var labels = svg('g', { 'class': 'dm-workspace-chart__datalabels' });
    var columns = series.filter(function (s) { return typeOf(s) === 'column'; });
    var gapPct = num(st.gapWidthPct) ? st.gapWidthPct : null, nSl = stacked ? 1 : Math.max(1, columns.length), gFrac = gapPct === null ? 0.72 : nSl / (nSl + gapPct / 100);
    var groupW = timeMode ? Math.min(timeGroupW / 0.72, timeGroupW * gFrac / 0.72) : band * gFrac;
    var colX = function (ci) { return timeMode ? xOf(ci) - groupW / 2 : L + band * ci + (band - groupW) / 2; };
    // D4 : à une même date, les observations d'une même série se rangent côte à côte dans le groupe (ni décalage de date, ni fusion)
    var dupMax = 1;
    if (timeMode) columns.forEach(function (s) { var cnt = {}; s.cachedPoints.forEach(function (p) { cnt[p.x] = (cnt[p.x] || 0) + 1; if (cnt[p.x] > dupMax) dupMax = cnt[p.x]; }); });
    var slots = columns.length * dupMax;
    var gap = timeMode ? Math.min(1.5, groupW * 0.04 / Math.max(1, slots - 1)) : Math.min(1.5, groupW * 0.04);
    var barW = stacked ? groupW : columns.length ? (timeMode ? Math.max(0, (groupW - gap * (slots - 1)) / slots) : Math.max(0.5, (groupW - gap * (columns.length - 1)) / columns.length)) : 0;
    // P12-01 : une paire plus serrée que l'écart de référence rétrécit seulement ses colonnes (pas de chevauchement), les autres gardent la largeur de la fréquence.
    function nearestCol(day) {
      var lo = 0, hi = colDays.length - 1, i = 0;
      while (lo <= hi) { var mid = (lo + hi) >> 1; if (colDays[mid] < day) lo = mid + 1; else hi = mid - 1; i = lo; }
      var best = Infinity;
      if (i < colDays.length && colDays[i] === day) {
        if (i > 0) best = day - colDays[i - 1];
        if (i + 1 < colDays.length) best = Math.min(best, colDays[i + 1] - day);
      } else {
        if (i > 0) best = day - colDays[i - 1];
        if (i < colDays.length) best = Math.min(best, colDays[i] - day);
      }
      return best;
    }
    function slotGeom(ci) {
      var gw = groupW, gp = gap, bw = barW, x0 = colX(ci);
      if (timeMode && pxPerDay > 0 && colDays.length > 1) {
        var near = nearestCol(days[ci]);
        if (isFinite(near)) gw = Math.min(groupW, near * pxPerDay * gFrac);
        var nSlot = stacked ? 1 : Math.max(1, slots);
        gp = Math.min(1.5, gw * 0.04 / Math.max(1, nSlot - 1));
        bw = stacked ? gw : Math.max(0, (gw - gp * (nSlot - 1)) / nSlot);
        x0 = xOf(ci) - gw / 2;
      }
      return { x0: x0, bw: bw, gp: gp };
    }

    // ordre de dessin (§ 7.4) : aires, colonnes, courbes
    var stackAmbiguous = !!(stacked && stacked.ambiguous);
    if (stackAmbiguous) ambiguousStackMessage(root, (L + R) / 2, (T + B) / 2, fs);
    // P10-12 (D3-B) : les éléments de données sont découpés à la zone de traçage (clipPath) ; titres, légende et axes ne sont pas concernés.
    // Une valeur hors limites reste dans le modèle, n'est jamais ramenée à la borne ; son marqueur et son étiquette ne sont pas dessinés.
    var outerRoot = root, clipYId = 'dm-clip-' + (++clipSeq), clipY = svg('clipPath', { id: clipYId });
    clipY.appendChild(svg('rect', { x: L - 1, y: T - 1, width: R - L + 2, height: B - T + 2 }));
    outerRoot.appendChild(clipY);
    root = svg('g', { 'clip-path': 'url(#' + clipYId + ')', 'data-dm-clip': 'y' });
    outerRoot.appendChild(root);
    if (!stackAmbiguous) drawFills(root, content, st, M, xOf, yFor, L, T, R, B);
    var inScale = function (s, v) { var k = axisOf(s) === 'secondary' && sc2 ? sc2 : sc, e = (k.max - k.min) * 1e-9; return v >= k.min - e && v <= k.max + e; };
    ['area', 'column', 'line'].forEach(function (kind) {
      series.forEach(function (s, si) {
        if (typeOf(s) !== kind || stackAmbiguous) return;
        var color = colorOf(s, si);
        var ss = styles[s.seriesKey] || {};
        var y = yFor(s);
        var sBase = y(Math.max(axisOf(s) === 'secondary' && sc2 ? sc2.min : sc.min, Math.min(0, axisOf(s) === 'secondary' && sc2 ? sc2.max : sc.max)));
        var dl = labelsFor(st, s.seriesKey);
        var fmt = labelFormat(dl.format, axisOf(s) === 'secondary' && axisY2 ? axisY2.format : axisY.format);
        var lastIdx = -1;
        if (datesOk) {   // D9 : dernier point de la fenêtre affichée selon la date (à date égale, le dernier enregistré) — jamais l'ordre de stockage
          var lastDay = -Infinity;
          s.cachedPoints.forEach(function (p, pi) {
            if (!num(p.y) || catIdx(p.x) === -1) return;
            var dd = AXT.dayNumber(String(p.x));
            if (dd >= lastDay) { lastDay = dd; lastIdx = pi; }
          });
        } else s.cachedPoints.forEach(function (p, pi) { if (num(p.y) && catIdx(p.x) !== -1) lastIdx = pi; });
        var label = function (p, pi, px, py, top, bottom, inside) {
          if (!dl.show || (dl.lastPointOnly && pi !== lastIdx)) return;
          if (!stacked && !inScale(s, p.y)) return;   // D3-B : étiquette d'une valeur hors limites non dessinée
          var lfs = dl.fontSizePt || fs * 0.95;
          var value = dl.content === 'category' ? formatCategory(p.x, content.xKind, axisX) : U.formatNumber(p.y, fmt);
          var pos = dl.position === 'auto' ? (stacked ? 'center' : kind === 'column' ? 'outsideEnd' : 'above') : dl.position;
          var neg = p.y < 0, ly;
          if (kind === 'column') {
            if (pos === 'center') ly = (top + bottom) / 2 + lfs * 0.35;
            else if (pos === 'insideEnd') ly = neg ? bottom - lfs * 0.4 : top + lfs * 1.1;
            else if (pos === 'below') ly = bottom + lfs * 1.1;
            else if (pos === 'above') ly = top - lfs * 0.35;
            else ly = neg ? bottom + lfs * 1.1 : top - lfs * 0.35;   // outsideEnd
          } else {
            ly = pos === 'below' ? py + lfs * 1.2 : pos === 'center' ? py + lfs * 0.35 : py - lfs * 0.55;
          }
          var insideBar = kind === 'column' && (pos === 'center' || pos === 'insideEnd');
          text(labels, seriesAttrs({ x: px, y: ly, 'text-anchor': kind === 'column' ? 'middle' : edgeAnchor(px, value, lfs), 'font-size': lfs, fill: dl.color || (insideBar ? contrastOn(color) : color), 'class': 'dm-workspace-chart__datalabel', 'data-dm-hl': dl.highlightColor }, s.seriesKey), value);   // P10-17 : étiquette = sa série (surlignage)
        };
        if (stacked && kind === 'column') {   // une colonne par catégorie, un segment par série
          stacked.seg[si].forEach(function (g, ci) {
            if (!g || g.hi === g.lo) return;
            var sg = slotGeom(ci), x = sg.x0, top = y(Math.max(g.lo, g.hi)), bottom = y(Math.min(g.lo, g.hi));
            root.appendChild(svg('rect', seriesAttrs({ x: x, y: top, width: sg.bw, height: Math.max(0.5, bottom - top), fill: color }, s.seriesKey)));
            observe(outerRoot, s, g.p, color, null, null, g, root.lastChild);
            label(g.p, s.cachedPoints.indexOf(g.p), x + sg.bw / 2, null, top, bottom);
          });
          return;
        }
        if (stacked && kind === 'area') {   // couche entre la somme précédente et la nouvelle
          var top2 = [], low2 = [];
          stacked.seg[si].forEach(function (g, ci) { if (g) { top2.push([xOf(ci), y(g.hi), g]); low2.push([xOf(ci), y(g.lo)]); } });
          if (!top2.length) return;
          var line = top2.map(function (q, i) { return (i ? 'L' : 'M') + q[0].toFixed(2) + ' ' + q[1].toFixed(2); }).join(' ');
          var back = low2.reverse().map(function (q) { return 'L' + q[0].toFixed(2) + ' ' + q[1].toFixed(2); }).join(' ');
          root.appendChild(svg('path', seriesAttrs({ d: line + ' ' + back + ' Z', fill: color, 'fill-opacity': 0.55, stroke: 'none' }, s.seriesKey)));
          root.appendChild(svg('path', seriesAttrs({ d: line, fill: 'none', stroke: color, 'stroke-width': typeof ss.lineWidthPt === 'number' ? ss.lineWidthPt : 2, 'stroke-linejoin': 'round' }, s.seriesKey)));
          top2.forEach(function (q) { observe(outerRoot, s, q[2].p, color, q[0], q[1], q[2]); });
          top2.forEach(function (q) { if (q[2].p) label(q[2].p, s.cachedPoints.indexOf(q[2].p), q[0], q[1]); });
          return;
        }
        if (kind === 'column') {
          var ci0 = columns.indexOf(s), seen = {};
          s.cachedPoints.forEach(function (p, pi) {
            var ci = catIdx(p.x);
            if (ci === -1 || !num(p.y)) return;
            var rank = timeMode ? (seen[p.x] = (seen[p.x] === undefined ? 0 : seen[p.x] + 1)) : 0;
            var sg = slotGeom(ci), x = sg.x0 + (timeMode ? ci0 * dupMax + rank : ci0) * (sg.bw + sg.gp);
            var lo = axisOf(s) === 'secondary' && sc2 ? sc2.min : sc.min;
            var y1 = y(Math.max(0, p.y)), y2 = y(Math.min(0, p.y));
            if (lo > 0) { y1 = y(p.y); y2 = B; }
            root.appendChild(svg('rect', seriesAttrs({ x: x, y: y1, width: sg.bw, height: Math.max(0.5, y2 - y1), rx: Math.min(1.5, sg.bw / 3), fill: color }, s.seriesKey)));
            observe(outerRoot, s, p, color, null, null, null, root.lastChild);
            label(p, pi, x + sg.bw / 2, null, y1, y2);
          });
          return;
        }
        var lw = typeof ss.lineWidthPt === 'number' ? ss.lineWidthPt : 2;
        var pts = [];
        s.cachedPoints.forEach(function (p, pi) {
          var ci = catIdx(p.x);
          if (num(p.y) && ci !== -1) pts.push([xOf(ci), y(p.y), p, pi]);
        });
        if (!pts.length) return;
        // D2 : sur un axe de dates, le tracé suit l'ordre chronologique (permutation de travail STABLE ; cachedPoints jamais modifié)
        if (datesOk) pts = pts.map(function (q, k) { return [q, k]; }).sort(function (a, b) { return (a[0][0] - b[0][0]) || (a[1] - b[1]); }).map(function (z) { return z[0]; });
        var d = pts.map(function (q, i) { return (i ? 'L' : 'M') + q[0].toFixed(2) + ' ' + q[1].toFixed(2); }).join(' ');
        if (kind === 'area') {
          var area = d + ' L' + pts[pts.length - 1][0].toFixed(2) + ' ' + sBase.toFixed(2) + ' L' + pts[0][0].toFixed(2) + ' ' + sBase.toFixed(2) + ' Z';
          root.appendChild(svg('path', seriesAttrs({ d: area, fill: color, 'fill-opacity': 0.16, stroke: 'none' }, s.seriesKey)));
        }
        var lop = kind === 'line' ? curveOpacity(ss) : null;   // P12-07
        var lineAttrs = { d: d, fill: 'none', stroke: color, 'stroke-width': lw, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' };
        if (lop !== null) lineAttrs['stroke-opacity'] = lop;
        root.appendChild(svg('path', seriesAttrs(lineAttrs, s.seriesKey)));
        if (!ss.showMarkers) pts.forEach(function (q) { if (inScale(s, q[2].y)) observe(outerRoot, s, q[2], color, q[0], q[1]); });
        seriesHit(root, pts, s.seriesKey, lw);
        if (ss.showMarkers) {
          pts.forEach(function (q) {
            if (!inScale(s, q[2].y)) return;   // D3-B : marqueur hors limites non dessiné (le segment, lui, est découpé au bord)
            var mkAttrs = { cx: q[0], cy: q[1], r: num(ss.markerSizePt) ? ss.markerSizePt / 2 : Math.max(2.4, lw * 1.3), fill: color, stroke: '#FFFFFF', 'stroke-width': 1 };
            if (lop !== null) mkAttrs.opacity = lop;
            root.appendChild(svg('circle', seriesAttrs(mkAttrs, s.seriesKey)));
            observe(outerRoot, s, q[2], color, q[0], q[1], null, root.lastChild);
          });
        }
        pts.forEach(function (q) { label(q[2], q[3], q[0], q[1]); });
      });
    });
    root = outerRoot;
    protectLabels(root, labels, st, [L, T, R, B]);   // P10-08 D3
  }

  /* P10-13 (D1) : échelle effective des barres horizontales (empilement compris), source unique du rendu et du menu Quadrillage. */
  function barModel(content, series, st) {
    var axisY = st.axisY || {}, cats = [], values = [];
    series.forEach(function (s) { s.cachedPoints.forEach(function (p) { if (cats.indexOf(p.x) === -1) cats.push(p.x); if (typeof p.y === 'number') values.push(p.y); }); });
    cats = chronological(cats, content.xKind);
    if (!values.length) values = [0];
    var stack = stackingOf(content, st), stacked = stack ? stackSegments(series, cats, stack, false) : null;
    var extent = stacked ? stacked.extent : values;
    if (stack === 'percent' && extent.every(function (v) { return v === 0; })) extent = [0, 100];
    return { stack: stack, stacked: stacked, sc: computeScale(extent, true, axisY.min, axisY.max, false, yMajorStep(axisY)) };
  }

  /* --- Barres horizontales (catégories en ordonnée) ------------------------------------ */
  function drawBars(root, content, series, st, colorOf, box) {
    var fs = box.fs * 0.85;
    var cats = [];
    series.forEach(function (s) { s.cachedPoints.forEach(function (p) { if (cats.indexOf(p.x) === -1) cats.push(p.x); }); });
    cats = chronological(cats, content.xKind);
    var values = [];
    series.forEach(function (s) { s.cachedPoints.forEach(function (p) { if (typeof p.y === 'number') values.push(p.y); }); });
    if (!values.length) values = [0];
    var axisY = st.axisY || {};
    var axisX = st.axisX || {};
    var aY = axisLook(axisY, fs, 'axisY'), aX = axisLook(axisX, fs, 'axisX');   // P10-15 : apparence des libellés (X = catégories à gauche, Y = valeurs en bas) ; P10-17
    var BM = barModel(content, series, st), stack = BM.stack, stacked = BM.stacked, sc = BM.sc;   // P10-13 (D1) : modèle commun avec le menu
    var fmt = stack === 'percent' ? PERCENT_AXIS : axisFormat(axisY.format, true);
    // barres : l'axe X porte les catégories (à gauche), l'axe Y les valeurs (en bas)
    var tX = axisTitleSize(axisX, box.fs), tY = axisTitleSize(axisY, box.fs);   // P10-17 : taille propre de chaque titre d'axe (absente = 1,05 × police)
    var titleLeft = axisX.show !== false && axisX.title ? tX * 1.4 : 0;
    var titleBottom = axisY.show !== false && axisY.title ? tY * 1.4 : 0;
    // barres : le titre de l'axe X (catégories) est vertical à gauche, celui de l'axe Y en bas (comme l'export)
    if (titleLeft) axisTitle(root, box, 'axisTitleX', axisX.title, true, box.left + tX * 0.85, (box.top + box.bottom - titleBottom) / 2, tX, 60, axisX.titleStyle);
    if (titleBottom) axisTitle(root, box, 'axisTitleY', axisY.title, false, (box.left + box.right) / 2, box.bottom - tY * 0.2, tY, 60, axisY.titleStyle);
    var catW = axisX.show === false ? 0 : Math.min((box.right - box.left) * 0.35, Math.max.apply(null, cats.map(function (c) { return textWidth(formatCategory(c, content.xKind, axisX), aX.fs); })) + aX.fs * 0.8);
    var valH = axisY.show === false ? 0 : aY.fs * 1.7;
    var L = box.left + titleLeft + catW, R = box.right - fs, T = box.top + fs * 0.3, B = box.bottom - titleBottom - valH;
    var mp = manualPlot(box);
    if (mp) { L = mp.L; R = mp.R; T = mp.T; B = mp.B; }
    if (R - L < 10 || B - T < 10) return;
    plotArea(root, st, box, L, T, R, B);
    var xOf = function (v) { return L + (v - sc.min) / (sc.max - sc.min) * (R - L); };
    var g = svg('g'), gridV = gridCfg(st, 'value'), gridC = gridCfg(st, 'category');   // P10-13 : barres = axe des valeurs horizontal
    sc.ticks.forEach(function (v) {
      var x = xOf(v);
      if (gridV.show) gridLine(g, gridV, 'value', false, { x1: x, x2: x, y1: T, y2: B });
      if (axisY.show !== false) text(g, lk(aY, { x: x, y: B + aY.fs * 1.25, 'text-anchor': 'middle', 'font-size': aY.fs, 'class': 'dm-workspace-chart__label' }), U.formatNumber(v, fmt));
    });
    if (gridV.show && gridV.minor) (valueGridMinor(sc, axisY) || []).forEach(function (v) { var x = xOf(v); gridLine(g, gridV, 'value', true, { x1: x, x2: x, y1: T, y2: B }); });
    if (gridC.show && cats.length) {   // catégories en ordonnée (première en haut, comme l'export c:orientation maxMin) : lignes horizontales
      var bandC = (B - T) / cats.length, dCatB = dateCategoryAxis(content, axisX, cats);
      var cgb = categoryGridPositions(cats.length, dCatB ? 1 : gridC.every, gridC.minor && !dCatB, function (k) { return T + bandC * k; });
      cgb.major.forEach(function (y) { gridLine(g, gridC, 'category', false, { x1: L, x2: R, y1: y, y2: y }); });
      cgb.minor.forEach(function (y) { gridLine(g, gridC, 'category', true, { x1: L, x2: R, y1: y, y2: y }); });
    }
    var minorInfoH = yMinorInfo(sc, axisY);
    g.setAttribute('data-dm-minor-y-mode', minorInfoH.mode);
    if (axisY.show !== false) minorInfoH.values.forEach(function (v) {   // P10-12 : graduations secondaires de l'axe des valeurs (horizontal)
      g.appendChild(svg('line', { x1: xOf(v), x2: xOf(v), y1: B, y2: B + fs * 0.3, 'class': 'dm-workspace-chart__axis', 'data-dm-minor-y': '1' }));
    });
    root.appendChild(g);
    var zeroX = xOf(Math.max(sc.min, Math.min(0, sc.max)));
    axisLine(root, axisX, true, { x1: zeroX, x2: zeroX, y1: T, y2: B });   // P11-29 : axe des catégories, vertical, au croisement de 0
    axisLine(root, axisY, false, { x1: L, x2: R, y1: B, y2: B });          // P11-29 : axe des valeurs, horizontal (absent par défaut)
    var band = (B - T) / Math.max(1, cats.length);
    var gapPct = num(st.gapWidthPct) ? st.gapWidthPct : null, nSb = stacked ? 1 : Math.max(1, series.length);
    var groupH = band * (gapPct === null ? 0.66 : nSb / (nSb + gapPct / 100));
    var barH = stacked ? groupH : groupH / series.length;
    var barsAmbiguous = !!(stacked && stacked.ambiguous);
    if (barsAmbiguous) ambiguousStackMessage(root, (L + R) / 2, (T + B) / 2, fs);
    cats.forEach(function (c, ci) {
      if (axisX.show !== false) {
        text(root, lk(aX, { x: L - aX.fs * 0.5, y: T + band * (ci + 0.5) + aX.fs * 0.35, 'text-anchor': 'end', 'font-size': aX.fs, 'class': 'dm-workspace-chart__label' }),
          truncate(formatCategory(c, content.xKind, axisX), Math.max(3, Math.floor(catW / (aX.fs * 0.55)))));
      }
    });
    var labels = svg('g', { 'class': 'dm-workspace-chart__datalabels' });
    var outerBars = root, clipBId = 'dm-clip-' + (++clipSeq), clipB = svg('clipPath', { id: clipBId });   // P10-12 (D3-B)
    clipB.appendChild(svg('rect', { x: L - 1, y: T - 1, width: R - L + 2, height: B - T + 2 }));
    outerBars.appendChild(clipB);
    root = svg('g', { 'clip-path': 'url(#' + clipBId + ')', 'data-dm-clip': 'y' });
    outerBars.appendChild(root);
    series.forEach(function (s, si) {
      var color = colorOf(s, si);
      var dl = labelsFor(st, s.seriesKey);
      var lfmt = labelFormat(dl.format, axisY.format);
      var lastIdx = -1;
      s.cachedPoints.forEach(function (p, pi) { if (num(p.y) && cats.indexOf(p.x) !== -1) lastIdx = pi; });
      s.cachedPoints.forEach(function (p, pi) {
        var ci = cats.indexOf(p.x);
        if (ci === -1 || typeof p.y !== 'number') return;
        if (barsAmbiguous) return;
        var g = stacked ? stacked.seg[si][ci] : null;
        if (stacked && (!g || g.p !== p || g.hi === g.lo)) return;   // empilé : le segment de ce point seulement
        var y = T + band * ci + (band - groupH) / 2 + (stacked ? 0 : si * barH);
        var x1 = xOf(g ? Math.min(g.lo, g.hi) : Math.min(0, p.y)), x2 = xOf(g ? Math.max(g.lo, g.hi) : Math.max(0, p.y));
        root.appendChild(svg('rect', seriesAttrs({ x: x1, y: y, width: Math.max(0.5, x2 - x1), height: Math.max(0.5, barH - 1), rx: stacked ? 0 : Math.min(1.5, barH / 3), fill: color }, s.seriesKey)));
        observe(outerBars, s, p, color, null, null, g, root.lastChild);
        if (!dl.show || (dl.lastPointOnly && pi !== lastIdx)) return;
        if (!stacked && !(p.y >= sc.min - (sc.max - sc.min) * 1e-9 && p.y <= sc.max + (sc.max - sc.min) * 1e-9)) return;   // D3-B
        var lfs = dl.fontSizePt || fs * 0.95;
        var pos = dl.position === 'auto' ? (stacked ? 'center' : 'outsideEnd') : dl.position;
        var neg = p.y < 0, inside = pos === 'center' || pos === 'insideEnd';
        var lx, anchor;
        if (pos === 'center') { lx = (x1 + x2) / 2; anchor = 'middle'; }
        else if (pos === 'insideEnd') { lx = neg ? x1 + lfs * 0.3 : x2 - lfs * 0.3; anchor = neg ? 'start' : 'end'; }
        else { lx = neg ? x1 - lfs * 0.3 : x2 + lfs * 0.3; anchor = neg ? 'end' : 'start'; }
        var value = dl.content === 'category' ? formatCategory(p.x, content.xKind, axisX) : U.formatNumber(p.y, lfmt);
        text(labels, seriesAttrs({ x: lx, y: y + barH / 2 + lfs * 0.3, 'text-anchor': anchor, 'font-size': lfs, fill: dl.color || (inside ? contrastOn(color) : color), 'class': 'dm-workspace-chart__datalabel', 'data-dm-hl': dl.highlightColor }, s.seriesKey), value);   // P10-17
      });
    });
    root = outerBars;
    protectLabels(root, labels, st, [L, T, R, B]);   // P10-08 D3
  }

  /* --- Nuage de points XY (§ 7.3) ---------------------------------------------------------- */
  var clipSeq = 0;
  function drawScatter(root, content, series, st, colorOf, box) {
    var fs = box.fs * 0.85;
    var axisY = st.axisY || {};
    var axisX = st.axisX || {};
    var aY = axisLook(axisY, fs, 'axisY'), aX = axisLook(axisX, fs, 'axisX');   // P10-15 ; P10-17 : graduations sélectionnables
    var styles = st.seriesStyles || {};
    var xs = [], ys = [];
    series.forEach(function (s) { s.cachedPoints.forEach(function (p) { if (num(p.x) && num(p.y)) { xs.push(p.x); ys.push(p.y); } }); });
    if (!xs.length) { xs = [0]; ys = [0]; }
    var tkX = axisX.ticks && typeof axisX.ticks === 'object' ? axisX.ticks : {};
    var scX = computeScale(xs, false, axisX.min, axisX.max, typeof axisX.min === 'number' || typeof axisX.max === 'number', tkX.majorStep);
    var scY = computeScale(ys, false, axisY.min, axisY.max, false, yMajorStep(axisY));
    var xFmt = axisFormat(axisX.format && axisX.format.kind !== 'date' ? axisX.format : { kind: 'number', decimals: 1 }, true);
    var yFmt = axisFormat(axisY.format, true);
    var yLabels = scY.ticks.map(function (v) { return U.formatNumber(v, yFmt); });
    var titles = axisTitles(root, st, box, box.fs, false);
    var yLabelW = axisY.show === false ? 0 : Math.max.apply(null, yLabels.map(function (l) { return textWidth(l, aY.fs); })) + aY.fs * 0.6;
    var xLabelH = axisX.show === false ? 0 : aX.fs * 1.7;
    var L = box.left + titles.left + yLabelW, R = box.right - fs * 0.8, T = box.top + fs * 0.4, B = box.bottom - titles.bottom - xLabelH;
    var mp = manualPlot(box);
    if (mp) { L = mp.L; R = mp.R; T = mp.T; B = mp.B; }
    if (R - L < 10 || B - T < 10) return;
    plotArea(root, st, box, L, T, R, B);
    if (scX.invalid || scY.invalid) {
      var gm = svg('g', { 'data-dm-scale-invalid': '1', 'font-size': fs, 'text-anchor': 'middle', 'class': 'dm-workspace-chart__label' });
      text(gm, { x: (L + R) / 2, y: (T + B) / 2, fill: '#B42318' }, 'Limites incompatibles : le minimum doit être inférieur au maximum.');
      root.appendChild(gm);
    }
    var xOf = function (v) { return L + (v - scX.min) / (scX.max - scX.min) * (R - L); };
    var yOf = function (v) { return B - (v - scY.min) / (scY.max - scY.min) * (B - T); };
    var grid = svg('g'), gridV = gridCfg(st, 'value'), gridC = gridCfg(st, 'category');   // P10-13 : nuage = Y valeurs, X numérique (rôle « category »)
    scY.ticks.forEach(function (v, i) {
      var y = yOf(v);
      if (gridV.show) gridLine(grid, gridV, 'value', false, { x1: L, x2: R, y1: y, y2: y });
      if (axisY.show !== false) text(grid, lk(aY, { x: L - aY.fs * 0.4, y: y + aY.fs * 0.35, 'text-anchor': 'end', 'font-size': aY.fs, 'class': 'dm-workspace-chart__label' }), yLabels[i]);
    });
    if (gridV.show && gridV.minor) (valueGridMinor(scY, axisY) || []).forEach(function (v) { gridLine(grid, gridV, 'value', true, { x1: L, x2: R, y1: yOf(v), y2: yOf(v) }); });
    if (gridC.show) {   // axe X numérique : intervalles toujours écrits à l'export (c:majorUnit / c:minorUnit) → lignes fidèles
      scX.ticks.forEach(function (v) { gridLine(grid, gridC, 'category', false, { x1: xOf(v), x2: xOf(v), y1: T, y2: B }); });
      if (gridC.minor) scatterGridMinorX(scX, axisX).forEach(function (v) { gridLine(grid, gridC, 'category', true, { x1: xOf(v), x2: xOf(v), y1: T, y2: B }); });
    }
    var minorInfoS = yMinorInfo(scY, axisY);
    grid.setAttribute('data-dm-minor-y-mode', minorInfoS.mode);
    if (axisY.show !== false) minorInfoS.values.forEach(function (v) {   // P10-12 : graduations secondaires de l'axe Y
      grid.appendChild(svg('line', { x1: L - fs * 0.3, x2: L, y1: yOf(v), y2: yOf(v), 'class': 'dm-workspace-chart__axis', 'data-dm-minor-y': '1' }));
    });
    if (axisX.show !== false) {
      // D6.2 : libellés identiques pour des graduations différentes (décimales insuffisantes) : le libellé répété n'est pas écrit
      // (la graduation et la précision demandée restent) ; graduations secondaires = petits traits
      var prevLabel = null;
      scX.ticks.forEach(function (v) {
        var lab = U.formatNumber(v, xFmt);
        if (lab !== prevLabel) text(grid, lk(aX, { x: xOf(v), y: B + aX.fs * 1.25, 'text-anchor': 'middle', 'font-size': aX.fs, 'class': 'dm-workspace-chart__label', 'data-dm-tick': String(v) }), lab);
        prevLabel = lab;
      });
      // D11-B : trois modes (style.axisX.ticks.minorMode none | auto | custom). Absent : intervalle valide = custom ; objet ticks présent sans
      // intervalle = auto (comportement V83) ; aucun objet ticks = aucune graduation secondaire. Auto = moitié de l'intervalle principal.
      var mm = tkX.minorMode, minorX = null, minorAuto = false;
      if (mm === undefined || mm === null) mm = validStep(tkX.minorStep, scX.min, scX.max) ? 'custom' : (axisX.ticks && typeof axisX.ticks === 'object' ? 'auto' : 'none');
      if (mm === 'custom') minorX = validStep(tkX.minorStep, scX.min, scX.max);
      else if (mm === 'auto' && scX.ticks.length > 1) { minorX = validStep((scX.ticks[1] - scX.ticks[0]) / 2, scX.min, scX.max); minorAuto = true; }
      if (minorX) for (var mv = scX.min, mk = 0; mv <= scX.max + minorX * 1e-6; mk++, mv = scX.min + mk * minorX) {
        if (minorAuto && scX.ticks.some(function (tv) { return Math.abs(tv - mv) < minorX * 1e-6; })) continue;
        grid.appendChild(svg('line', { x1: xOf(mv), x2: xOf(mv), y1: B, y2: B + fs * 0.3, 'class': 'dm-workspace-chart__axis', 'data-dm-minor': '1' }));
      }
    }
    root.appendChild(grid);
    var y0 = yOf(Math.max(scY.min, Math.min(0, scY.max))), x0 = xOf(Math.max(scX.min, Math.min(0, scX.max)));
    axisLine(root, axisX, true, { x1: L, x2: R, y1: y0, y2: y0 });   // P11-29
    axisLine(root, axisY, true, { x1: x0, x2: x0, y1: T, y2: B });
    var labels = svg('g', { 'class': 'dm-workspace-chart__datalabels' });
    // D6.1 : les segments sont découpés au bord de la zone de tracé (clipPath) ; un point hors des limites n'est ni dessiné ni étiqueté
    // (jamais déplacé vers la borne, jamais supprimé du modèle)
    var clipId = 'dm-clip-' + (++clipSeq), clip = svg('clipPath', { id: clipId });
    clip.appendChild(svg('rect', { x: L, y: T, width: R - L, height: B - T }));
    root.appendChild(clip);
    var clipped = svg('g', { 'clip-path': 'url(#' + clipId + ')' });
    root.appendChild(clipped);
    var inside = function (p) { var ex = (R - L) * 1e-9, ey = (B - T) * 1e-9, px = xOf(p.x), py = yOf(p.y); return px >= L - ex && px <= R + ex && py >= T - ey && py <= B + ey; };
    series.forEach(function (s, si) {
      var color = colorOf(s, si);
      var ss = styles[s.seriesKey] || {};
      var all = s.cachedPoints.filter(function (p) { return num(p.x) && num(p.y); });
      var pts = all.filter(inside);
      if (ss.showMarkers === false && ss.showLine) pts.forEach(function (p) { observe(root, s, p, color, xOf(p.x), yOf(p.y)); });
      if (!all.length) return;
      if (ss.showLine) {
        var d = all.map(function (p, i) { return (i ? 'L' : 'M') + xOf(p.x).toFixed(2) + ' ' + yOf(p.y).toFixed(2); }).join(' ');
        clipped.appendChild(svg('path', seriesAttrs({ d: d, fill: 'none', stroke: color, 'stroke-width': typeof ss.lineWidthPt === 'number' ? ss.lineWidthPt : 2, 'stroke-linejoin': 'round' }, s.seriesKey)));
        seriesHit(clipped, all.map(function (p) { return [xOf(p.x), yOf(p.y)]; }), s.seriesKey, typeof ss.lineWidthPt === 'number' ? ss.lineWidthPt : 2);
      }
      if (!pts.length) return;
      var r = (num(ss.markerSizePt) ? ss.markerSizePt : 5) / 2;
      if (ss.showMarkers !== false || !ss.showLine) {   // P10-04 (arbitrage 5) : un point vise toute sa série
        pts.forEach(function (p) {
          root.appendChild(svg('circle', seriesAttrs({ cx: xOf(p.x), cy: yOf(p.y), r: r, fill: color, 'fill-opacity': 0.85, stroke: '#FFFFFF', 'stroke-width': 0.75 }, s.seriesKey)));
          observe(root, s, p, color, xOf(p.x), yOf(p.y), null, root.lastChild);
        });
      }
      var dl = labelsFor(st, s.seriesKey);
      if (!dl.show) return;
      var fmt = labelFormat(dl.format, axisY.format);
      var lfs = dl.fontSizePt || fs * 0.95;
      (dl.lastPointOnly ? pts.slice(-1) : pts).forEach(function (p) {
        var pos = dl.position === 'auto' ? 'above' : dl.position;
        var ly = pos === 'below' ? yOf(p.y) + r + lfs : pos === 'center' ? yOf(p.y) + lfs * 0.35 : yOf(p.y) - r - lfs * 0.3;
        var value = dl.content === 'category' ? U.formatNumber(p.x, xFmt) : U.formatNumber(p.y, fmt);
        text(labels, seriesAttrs({ x: xOf(p.x), y: ly, 'text-anchor': 'middle', 'font-size': lfs, fill: dl.color || color, 'class': 'dm-workspace-chart__datalabel', 'data-dm-hl': dl.highlightColor }, s.seriesKey), value);   // P10-17
      });
    });
    protectLabels(root, labels, st, [L, T, R, B]);   // P10-08 D3
  }

  /* --- Camembert et anneau (§ 7.2) ---------------------------------------------------------- */
  function arcPath(cx, cy, r, r0, a0, a1) {
    var p = function (rad, a) { return [cx + rad * Math.sin(a), cy - rad * Math.cos(a)]; };
    var large = a1 - a0 > Math.PI ? 1 : 0;
    var o0 = p(r, a0), o1 = p(r, a1);
    if (r0 > 0) {
      var i1 = p(r0, a1), i0 = p(r0, a0);
      return 'M' + o0.join(' ') + ' A' + r + ' ' + r + ' 0 ' + large + ' 1 ' + o1.join(' ') +
        ' L' + i1.join(' ') + ' A' + r0 + ' ' + r0 + ' 0 ' + large + ' 0 ' + i0.join(' ') + ' Z';
    }
    return 'M' + cx + ' ' + cy + ' L' + o0.join(' ') + ' A' + r + ' ' + r + ' 0 ' + large + ' 1 ' + o1.join(' ') + ' Z';
  }

  function drawPie(root, content, st, items, box) {
    var fs = box.fs * 0.85;
    var pie = st.pie && typeof st.pie === 'object' ? st.pie : {};
    var hole = content.chartType === 'doughnut' ? (num(pie.holeRatio) && pie.holeRatio > 0 ? pie.holeRatio : 0.5) : 0;
    // P6-15 : demi-anneau (style.pie.arc « half ») — mêmes parts sur le demi-cercle supérieur, de 9 h à 3 h ; les
    // proportions et pourcentages restent ceux des valeurs (aucune part ajoutée pour compléter le cercle)
    var half = content.chartType === 'doughnut' && pie.arc === 'half';
    var sweep = half ? Math.PI : Math.PI * 2;
    var slices = content.slices.map(function (p, i) { return { p: p, i: i, v: num(p.value) && p.value > 0 ? p.value : 0 }; });
    var total = slices.reduce(function (a, s) { return a + s.v; }, 0);
    if (pie.sort === 'desc') slices.sort(function (a, b) { return b.v - a.v; });
    else if (pie.sort === 'asc') slices.sort(function (a, b) { return a.v - b.v; });
    var dl = labelsFor(st, null);
    var outside = dl.show && dl.position === 'outsideEnd';
    var w = box.right - box.left, h = box.bottom - box.top;
    var r = Math.max(4, (half ? Math.min(w / 2, h) : Math.min(w, h) / 2) * (outside ? 0.72 : 0.92));
    var cx = (box.left + box.right) / 2, cy = half ? box.top + (h + r) / 2 : (box.top + box.bottom) / 2;   // demi-cercle centré verticalement
    var mp = half ? null : manualPlot(box);   // demi-anneau : disposition automatique seulement (export natif propre, P6-27)
    if (mp) { r = Math.max(4, Math.min(mp.R - mp.L, mp.B - mp.T) / 2); cx = (mp.L + mp.R) / 2; cy = (mp.T + mp.B) / 2; }
    // zone de traçage d'un camembert = carré du cercle, centré dans le cadre manuel : PowerPoint ramène toujours la zone
    // intérieure d'un secteur à ce carré (recette PowerPoint réelle du 17/11) ; fond et contour y sont donc dessinés
    if (half) plotArea(root, st, box, cx - r, cy - r, cx + r, cy);
    else plotArea(root, st, box, cx - r, cy - r, cx + r, cy + r);
    var a = half ? -Math.PI / 2 : (num(pie.startAngleDeg) ? pie.startAngleDeg : 0) * Math.PI / 180;
    var g = svg('g', { 'class': 'dm-workspace-chart__pie' + (half ? ' dm-workspace-chart__pie--half' : '') });
    var labels = svg('g', { 'class': 'dm-workspace-chart__datalabels' });
    var fmt = labelFormat(dl.format, null);
    slices.forEach(function (s) {
      if (!s.v) return;
      var span = s.v / total * sweep;
      var color = items[s.i].color;
      if (!half && span >= Math.PI * 2 - 1e-9) {   // une seule part : cercle (ou anneau) complet
        g.appendChild(svg('circle', seriesAttrs({ cx: cx, cy: cy, r: hole ? (r + r * hole) / 2 : r, fill: hole ? 'none' : color, stroke: hole ? color : '#FFFFFF', 'stroke-width': hole ? r - r * hole : 1 }, s.p.sliceKey, 'slice')));
      } else {   // P10-04 (arbitrage 4) : chaque part se sélectionne seule (style.sliceStyles.<clé>.color)
        g.appendChild(svg('path', seriesAttrs({ d: arcPath(cx, cy, r, r * hole, a, a + span), fill: color, stroke: '#FFFFFF', 'stroke-width': 1, 'stroke-linejoin': 'round' }, s.p.sliceKey, 'slice')));
      }
      if (observations.has(root)) observations.get(root).shapes.set(g.lastChild, { p: s.p, color: color, share: s.v / total * 100, format: dl.format || fmt });
      if (dl.show) {
        var mid = a + span / 2;
        var pos = dl.position === 'auto' ? (hole ? 'center' : 'insideEnd') : dl.position;
        var rr = pos === 'outsideEnd' ? r + fs * 0.9 : pos === 'center' ? (hole ? r * (1 + hole) / 2 : r * 0.55) : r * (hole ? (1 + hole) / 2 : 0.72);
        var lx = cx + rr * Math.sin(mid), ly = cy - rr * Math.cos(mid);
        var share = s.v / total * 100;
        var pct = U.formatNumber(share, { kind: 'percent', decimals: fmt.kind === 'percent' ? fmt.decimals : 0, currency: null });
        var label = dl.content === 'category' ? s.p.label
          : dl.content === 'percent' ? pct
          : dl.content === 'categoryPercent' ? s.p.label + ' ' + pct
          : U.formatNumber(s.p.value, fmt);
        var anchor = pos === 'outsideEnd' ? (Math.sin(mid) > 0.15 ? 'start' : Math.sin(mid) < -0.15 ? 'end' : 'middle') : 'middle';
        var lfs = dl.fontSizePt || fs * 0.95;
        text(labels, seriesAttrs({ x: lx, y: ly + lfs * 0.35, 'text-anchor': anchor, 'font-size': lfs, fill: dl.color || (pos === 'outsideEnd' ? color : contrastOn(color)), 'class': 'dm-workspace-chart__datalabel', 'data-dm-hl': dl.highlightColor }, s.p.sliceKey, 'slice'),   // P10-17
          truncate(label, 28));
      }
      a += span;
    });
    root.appendChild(g);
    protectLabels(root, labels, st, [cx - r, cy - r, cx + r, half ? cy : cy + r]);   // P10-08 D3
  }

  DM.workspace = DM.workspace || {};
  // P12-26. Géométrie du rendu, jamais sérialisée dans le SVG ou le projet.
  var observations = new WeakMap();
  function observe(root, s, p, color, x, y, segment, node) {
    var index = observations.get(root);
    if (!index || !p || !num(p.y)) return;
    var hit = { s: s, p: p, color: color, x: x, y: y, segment: segment };
    if (node) index.shapes.set(node, hit);
    if (x != null) {
      var key = Math.floor(x / 8);
      if (!index.points.has(key)) index.points.set(key, []);
      index.points.get(key).push(hit);
    }
  }

  function observationAt(event, slide) {
    var host = event.target.closest('[data-dm-element-id]');
    if (!host || !slide.contains(host)) return;
    var root = host.querySelector('svg.dm-workspace-chart');
    var index = observations.get(root);
    if (!index) return;
    // Un rectangle, un secteur ou un marqueur identifie déjà son observation.
    var direct = index.shapes.get(event.target);
    if (direct) return { root: root, hit: direct, index: index };
    var seriesKey = event.target.getAttribute('data-chart-part') === 'series' && event.target.getAttribute('data-chart-key');
    var m = root.getScreenCTM();
    if (!m) return;
    var q = new DOMPoint(event.clientX, event.clientY).matrixTransform(m.inverse());
    var radius = 7 / Math.hypot(m.a, m.b);
    if (!isFinite(radius) || radius > 1000) return;
    var best, dist = radius * radius;
    for (var k = Math.floor((q.x - radius) / 8); k <= Math.floor((q.x + radius) / 8); k++) {
      var bucket = index.points.get(k);
      if (bucket) bucket.forEach(function (h) {
        if (seriesKey && h.s.seriesKey !== seriesKey) return;
        var d = (h.x - q.x) ** 2 + (h.y - q.y) ** 2;
        if (d <= dist) { best = h; dist = d; }
      });
    }
    if (index.pie) index.shapes.forEach(function (h, node) {
      if (node.getAttribute('fill') === 'none' ? node.isPointInStroke(q) : node.isPointInFill(q)) best = h;
    });
    if (best) return { root: root, hit: best, index: index };
  }

  // Les décimales du graphique sont un minimum : ne pas masquer une petite
  // observation par un arrondi à zéro. Conserver la convention de U.formatNumber.
  function observationValue(value, format) {
    var fmt = format || { kind: 'number', decimals: 2 };
    var parts = String(value).split('e');
    var decimals = (parts[0].split('.')[1] || '').length - Number(parts[1] || 0);
    if (fmt.kind === 'percent' && fmt.percentBasis === 'fraction') decimals -= 2;
    if (decimals > 20) {
      var unit = fmt.kind === 'percent' ? ' %' : fmt.kind === 'bps' ? ' pb' : '';
      var scientific = new Intl.NumberFormat('fr-FR', { notation: 'scientific', maximumSignificantDigits: 17,
        style: fmt.kind === 'percent' && fmt.percentBasis === 'fraction' ? 'percent' : 'decimal' });
      return scientific.format(value) + (fmt.kind === 'currency' ? ' ' + fmt.currency : fmt.percentBasis ? '' : unit);
    }
    return U.formatNumber(value, decimals > fmt.decimals ? Object.assign({}, fmt, { decimals: decimals }) : fmt);
  }

  function observationLines(index, h) {
    var st = index.style, c = index.content;
    if (index.pie) {
      return [h.p.label, index.title, observationValue(h.p.value, h.format) + ' · ' +
        U.formatNumber(h.share, { kind: 'percent', decimals: 2 })];
    }
    var s = h.s, p = h.p, xy = c.chartType === 'scatter';
    var secondary = st.axisY2 && ((st.seriesStyles || {})[s.seriesKey] || {}).axis === 'secondary';
    var axis = (secondary ? st.axisY2 : st.axisY) || {};
    var fmt = axis.format || { kind: 'number', decimals: 2 };
    var name = s.label || 'Série ' + (c.series.indexOf(s) + 1);
    var base = index.base && REBASE_SERIES.indexOf(rebaseTypeOf(c, st, s)) !== -1;
    var category = c.xKind === 'date' ? U.formatDate(p.x, { withTime: false }) : String(p.x);
    if (xy) category = (p.date ? U.formatDate(p.date, { withTime: false }) + ' · ' : '') + 'X  ' + observationValue(p.x, (st.axisX || {}).format);
    if (st.axisY2) name += secondary ? ' · Axe secondaire' : ' · Axe principal';
    var value = observationValue(p.y, fmt);
    if (h.segment && st.stacking === 'percent') value += ' · ' + U.formatNumber(h.segment.share, { kind: 'percent', decimals: 2 });
    return [category, name, (xy ? 'Y  ' : base ? 'Base 100  ' : '') + value];
  }

  function bindObservations(slide) {
    var tip, pin, down, active, chart;
    var observer = new MutationObserver(function () { if (chart && !slide.contains(chart)) close(); });
    var controller = new AbortController();
    var opts = { capture: true, signal: controller.signal };
    function close() {
      if (tip) tip.remove();
      observer.disconnect();
      tip = pin = active = down = chart = null;
    }
    function show(item, e) {
      if (!item) return close();
      if (active === item.hit) return;
      active = item.hit;
      chart = item.root;
      observer.observe(slide, { childList: true });
      if (!tip) {
        tip = document.createElement('div');
        tip.className = 'dm-chart-observation';
        tip.setAttribute('role', 'tooltip');
        document.body.appendChild(tip);
      }
      tip.replaceChildren();
      observationLines(item.index, active).forEach(function (line, i) {
        var row = document.createElement(i === 1 ? 'div' : 'strong');
        row.textContent = line;
        if (i === 1) row.style.borderLeft = '8px solid ' + active.color;
        tip.appendChild(row);
      });
      var w = tip.offsetWidth, h = tip.offsetHeight;
      tip.style.left = Math.max(4, e.clientX + w + 16 < innerWidth ? e.clientX + 12 : e.clientX - w - 12) + 'px';
      tip.style.top = Math.max(4, e.clientY + h + 16 < innerHeight ? e.clientY + 12 : e.clientY - h - 12) + 'px';
    }
    slide.addEventListener('pointermove', function (e) {
      if (!pin && !e.buttons) show(observationAt(e, slide), e);
    }, opts);
    slide.addEventListener('pointerleave', function () { if (!pin && !down) close(); }, opts);
    window.addEventListener('pointerdown', function (e) {
      close();
      if (e.button !== 0 || !slide.contains(e.target)) return;
      var item = observationAt(e, slide);
      if (item) down = { item: item, x: e.clientX, y: e.clientY };
    }, opts);
    window.addEventListener('pointerup', function (e) {
      if (!down) return;
      var start = down;
      down = null;
      if (Math.hypot(start.x - e.clientX, start.y - e.clientY) > 4) return;
      pin = true;
      show(start.item, e);
    }, opts);
    window.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' || e.key === 'F5' || e.key === 'Tab' || e.ctrlKey || e.metaKey) close();
    }, opts);
    ['blur', 'resize', 'scroll', 'pointercancel'].forEach(function (type) { window.addEventListener(type, close, opts); });
    return function () { close(); controller.abort(); };
  }

  DM.workspace.charts = Object.freeze({
    bindObservations: bindObservations,
    render: render,
    legendItems: legendItems, legendCtx: legendCtx, fitLegendRect: fitLegendRect, titleBox: titleBox, legendPlacementOverflow: legendPlacementOverflow,
    wrapLines: wrapLines, textSpec: textSpec, measureWidth: measureWidth, modelWidth: modelWidth, fitLine: fitLine,   // P10-03 (D1, D2)
    labelsFor: labelsFor,
    computeScale: computeScale,
    validStep: validStep,
    yMinorValues: yMinorValues,
    yMinorInfo: yMinorInfo,
    yMajorStep: yMajorStep,
    xyModel: xyModel, barModel: barModel,   // P10-13 (D1)
    fillSeries: fillSeries, fillPairReason: fillPairReason, fillGeometry: fillGeometry, fillPath: fillPath,
    rebased: rebased, rebaseApplicable: rebaseApplicable,   // base 100 (style.rebase) : rendu, menu Axes, API agent
    gridCfg: gridCfg, valueGridMinor: valueGridMinor, dateGridMinorOk: dateGridMinorOk, dateCategoryAxis: dateCategoryAxis,   // P10-13 : menu Quadrillage
    stackSegments: stackSegments,
    formatCategory: formatCategory
  });
})(window.DeckMaker = window.DeckMaker || {});
