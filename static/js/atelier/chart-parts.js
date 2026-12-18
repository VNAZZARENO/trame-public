/* P10-03 / P10-04 / P10-05 (Phase 10, batch 1) : composants internes d'un graphique.
   Composants : chartArea (zone du graphique), plotArea (zone de traçage), title, legend, axisTitleX, axisTitleY,
   series (une série, toutes ses barres / points / segments) et slice (une part de camembert ou d'anneau).
   Opérations pures au format des opérations du panneau ({ ok, path, value } | { ok: false, message }) : une seule
   entrée d'historique par appel. Positions : fractions de la Chart Area (0–1), comme c:manualLayout (mode edge) de
   PowerPoint ; la Plot Area est la zone INTÉRIEURE (c:layoutTarget inner : axes et graduations autour).
   Décisions (arbitrages du 17/11) : titres déplaçables sans redimensionnement ; légende et Plot Area
   déplaçables et redimensionnables ; contour de la Plot Area uniforme (quatre côtés, natif) ou absent ; un point de nuage
   vise sa série ; une part se colorie seule ; un graphique verrouillé garde ses positions mais reste personnalisable. */
(function (DM) {
  'use strict';

  var HEX = /^#?([0-9A-Fa-f]{6})$/;
  var SIDES = ['top', 'right', 'bottom', 'left'];
  var DASHES = ['solid', 'dashed', 'dotted'];
  var LABELS = { chartArea: 'Zone du graphique', plotArea: 'Zone de traçage', title: 'Titre', legend: 'Légende',
    axisTitleX: 'Titre de l\'axe X', axisTitleY: 'Titre de l\'axe Y', series: 'Série', slice: 'Part', description: 'Description',
    axisX: 'Graduations de l\'axe X', axisY: 'Graduations de l\'axe Y' };   // P10-17 : libellés (graduations) d'un axe, sélectionnables pour le surlignage
  // composant → clé de style.layout ; seuls ces composants se déplacent
  var LAYOUT_KEY = { plotArea: 'plot', legend: 'legend', title: 'title', axisTitleX: 'axisTitleX', axisTitleY: 'axisTitleY', description: 'description' };
  var RESIZABLE = { plotArea: true, legend: true, description: true };
  var MIN_SIZE = 0.05;      // plus petite Plot Area / légende à la souris (fraction de la Chart Area)
  var HALF = 'Demi-anneau : disposition et zone de traçage automatiques (export PowerPoint natif propre au demi-anneau).';
  var BORDER_DEFAULT = { enabled: false, sides: { top: true, right: true, bottom: true, left: true }, widthPt: 1, dash: 'solid', color: '#1D2939' };

  function ok(path, value) { return { ok: true, path: path, value: value }; }
  function fail(message) { return { ok: false, message: message }; }
  function clone(v) { return JSON.parse(JSON.stringify(v)); }
  function hex(v) { var m = HEX.exec(String(v || '').trim()); return m ? '#' + m[1].toUpperCase() : null; }
  function num(v) { return typeof v === 'number' && isFinite(v); }
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function round5(v) { return Math.round(v * 100000) / 100000; }
  function isChart(el) { return !!el && el.kind === 'chart'; }
  function isHalf(el) { return isChart(el) && el.content.chartType === 'doughnut' && !!(el.style && el.style.pie && el.style.pie.arc === 'half'); }

  /** Motif de refus d'un déplacement ou d'un redimensionnement interne ; null si permis. */
  function layoutReason(el, part) {
    if (!isChart(el)) return 'Graphiques uniquement.';
    if (!LAYOUT_KEY[part]) return LABELS[part] ? LABELS[part] + ' : sélection et couleur seulement (pas de position propre).' : 'Composant inconnu.';
    if (el.locked) return 'Graphique verrouillé : positions et dimensions fixes (couleurs, fonds et bordures restent modifiables).';
    if (isHalf(el)) return HALF;
    return null;
  }
  function canResize(part) { return !!RESIZABLE[part]; }

  /** Nouvelle position d'un composant : box = { x, y, w, h } (w, h : Plot Area et légende seulement). */
  function setLayout(el, part, box) {
    var r = layoutReason(el, part);
    if (r) return fail(r);
    var key = LAYOUT_KEY[part], v;
    if (!box || !num(box.x) || !num(box.y)) return fail('Position invalide.');
    if (RESIZABLE[part]) {
      if (!num(box.w) || !num(box.h) || box.w <= 0 || box.h <= 0) return fail('Dimensions invalides.');
      var w = clamp(box.w, 0.01, 1), h = clamp(box.h, 0.01, 1);
      v = { x: round5(clamp(box.x, 0, 1 - w)), y: round5(clamp(box.y, 0, 1 - h)), w: round5(w), h: round5(h) };
      v.w = round5(Math.min(v.w, 1 - v.x)); v.h = round5(Math.min(v.h, 1 - v.y));
    } else {
      v = { x: round5(clamp(box.x, 0, 1)), y: round5(clamp(box.y, 0, 1)) };
    }
    var st = clone(el.style || {});
    st.layout = st.layout && typeof st.layout === 'object' ? st.layout : {};
    st.layout[key] = v;
    return ok('style', st);
  }
  /** Retour à la disposition automatique d'un composant ; ses autres personnalisations sont gardées. */
  function resetLayout(el, part) {
    if (!isChart(el)) return fail('Graphiques uniquement.');
    var key = LAYOUT_KEY[part];
    if (!key) return fail('Ce composant n\'a pas de position propre.');
    if (el.locked) return fail(layoutReason(el, part));
    if (!(el.style && el.style.layout && el.style.layout[key])) return fail('Disposition déjà automatique.');
    var st = clone(el.style);
    delete st.layout[key];
    if (!Object.keys(st.layout).length) delete st.layout;
    return ok('style', st);
  }
  function hasManualLayout(el, part) { return !!(isChart(el) && el.style && el.style.layout && el.style.layout[LAYOUT_KEY[part]]); }

  /** Couleur actuelle du composant (null : aucune / automatique). */
  function fillOf(el, sel) {
    if (!isChart(el) || !sel) return null;
    var st = el.style || {};
    if (sel.part === 'chartArea') return st.background || null;
    if (sel.part === 'plotArea') return (st.plotArea && st.plotArea.background) || null;
    if (sel.part === 'series') return ((st.seriesStyles || {})[sel.key] || {}).color || null;
    if (sel.part === 'slice') return ((st.sliceStyles || {})[sel.key] || {}).color || null;
    return null;
  }
  function fillReason(el, sel) {
    if (!isChart(el) || !sel) return 'Graphiques uniquement.';
    if (sel.part === 'plotArea' && isHalf(el)) return HALF;
    if (sel.part === 'chartArea' || sel.part === 'plotArea') return null;
    if (sel.part === 'series') return (el.style.seriesStyles || {})[sel.key] ? null : 'Série introuvable.';
    if (sel.part === 'slice') return (el.style.sliceStyles || {})[sel.key] ? null : 'Part introuvable.';
    return LABELS[sel.part] + ' : pas de couleur de remplissage (police : onglet Accueil).';
  }
  /**
   * Couleur du composant sélectionné. Zones : null = aucun remplissage (l'opacité propre est retirée : un nouveau fond
   * repart à 100 %) ; un changement de couleur garde l'opacité choisie. Série, part : couleur obligatoire ; les valeurs,
   * identifiants et liaisons ne sont jamais touchés.
   */
  function setFill(el, sel, color) {
    var r = fillReason(el, sel);
    if (r) return fail(r);
    var c = color === null ? null : hex(color);
    if (color !== null && !c) return fail('Couleur #RRGGBB attendue.');
    var st = clone(el.style || {});
    if (sel.part === 'chartArea') {
      if (!c || !st.background) delete st.backgroundOpacity;   // nouveau fond : opaque (arbitrage 7)
      st.background = c;
      return ok('style', st);
    }
    if (sel.part === 'plotArea') {
      var pa = st.plotArea && typeof st.plotArea === 'object' ? st.plotArea : {};
      if (!c || !pa.background) delete pa.opacity;
      if (c) pa.background = c; else delete pa.background;
      st.plotArea = pa;
      if (!Object.keys(pa).length) delete st.plotArea;
      return ok('style', st);
    }
    if (!c) return fail(sel.part === 'slice' ? 'Une part garde une couleur.' : 'Une série garde une couleur.');
    var map = sel.part === 'series' ? st.seriesStyles : st.sliceStyles;
    map[sel.key].color = c;
    return ok('style', st);
  }
  /** Opacité 0–1 du fond (Chart Area ou Plot Area) ; 1 retire la clé (absente = 100 %). */
  function opacityOf(el, part) {
    if (!isChart(el)) return null;
    var st = el.style || {};
    if (part === 'chartArea') return st.background ? (num(st.backgroundOpacity) ? st.backgroundOpacity : 1) : null;
    if (part === 'plotArea') return st.plotArea && st.plotArea.background ? (num(st.plotArea.opacity) ? st.plotArea.opacity : 1) : null;
    return null;
  }
  function opacityReason(el, part) {
    if (!isChart(el)) return 'Graphiques uniquement.';
    if (part !== 'chartArea' && part !== 'plotArea') return 'Transparence : zone du graphique ou zone de traçage.';
    if (part === 'plotArea' && isHalf(el)) return HALF;
    return opacityOf(el, part) === null ? 'Choisissez d\'abord une couleur de fond.' : null;
  }
  function setOpacity(el, part, ratio) {
    var r = opacityReason(el, part);
    if (r) return fail(r);
    if (!num(ratio) || ratio < 0 || ratio > 1) return fail('Opacité attendue entre 0 et 100 %.');
    var v = Math.round(ratio * 100) / 100, st = clone(el.style);
    if (part === 'chartArea') { if (v === 1) delete st.backgroundOpacity; else st.backgroundOpacity = v; }
    else { if (v === 1) delete st.plotArea.opacity; else st.plotArea.opacity = v; }
    return ok('style', st);
  }
  /* P12-07 : opacité d'une COURBE (série de type line, y compris dans un graphique combiné) = style.seriesStyles[clé].lineOpacity,
     0–1, clé absente = 100 %. Trait et marqueurs de la série seulement ; indépendante du fond (backgroundOpacity) et du remplissage
     d'une aire (P12-13) ; couleur, épaisseur, données et liaisons jamais touchées. */
  function isCurve(el, key) {
    if (!isChart(el) || !el.style || !el.style.seriesStyles || !el.style.seriesStyles[key]) return false;
    return (el.style.seriesStyles[key].chartType || el.content.chartType) === 'line';
  }
  function curveOpacityReason(el, key) {
    if (!isChart(el)) return 'Graphiques uniquement.';
    return isCurve(el, key) ? null : 'Opacité de la courbe : sélectionnez une série de type courbe.';
  }
  function curveOpacityOf(el, key) {
    if (curveOpacityReason(el, key)) return null;
    var v = el.style.seriesStyles[key].lineOpacity;
    return num(v) && v >= 0 && v <= 1 ? v : 1;
  }
  function setCurveOpacity(el, key, ratio) {
    var r = curveOpacityReason(el, key);
    if (r) return fail(r);
    if (!num(ratio) || ratio < 0 || ratio > 1) return fail('Opacité attendue entre 0 et 100 %.');
    var v = Math.round(ratio * 100) / 100, st = clone(el.style);
    if (v === 1) delete st.seriesStyles[key].lineOpacity; else st.seriesStyles[key].lineOpacity = v;
    return ok('style', st);
  }
  function plotBorderOf(el) { return (isChart(el) && el.style && el.style.plotArea && el.style.plotArea.frameBorder) || null; }
  /**
   * Contour de la Plot Area (arbitrage 3) : natif PowerPoint = un seul contour, les quatre côtés ensemble. patch :
   * { enabled, widthPt, dash, color } ; les côtés sont toujours les quatre. ON/OFF sans perte des réglages.
   */
  function setPlotBorder(el, patch) {
    if (!isChart(el)) return fail('Graphiques uniquement.');
    if (isHalf(el)) return fail(HALF);
    patch = patch || {};
    var st = clone(el.style || {}), pa = st.plotArea && typeof st.plotArea === 'object' ? st.plotArea : {};
    var fb = clone(pa.frameBorder || BORDER_DEFAULT);
    fb.sides = { top: true, right: true, bottom: true, left: true };
    if (Object.prototype.hasOwnProperty.call(patch, 'widthPt')) {
      if (!num(patch.widthPt) || patch.widthPt <= 0 || patch.widthPt > 6) return fail('Épaisseur attendue de plus de 0 à 6 pt.');
      fb.widthPt = patch.widthPt;
    }
    if (Object.prototype.hasOwnProperty.call(patch, 'dash')) {
      if (DASHES.indexOf(patch.dash) === -1) return fail('Style de trait inconnu : ' + patch.dash + '.');
      fb.dash = patch.dash;
    }
    if (Object.prototype.hasOwnProperty.call(patch, 'color')) {
      if (!hex(patch.color)) return fail('Couleur #RRGGBB attendue.');
      fb.color = hex(patch.color);
    }
    if (Object.prototype.hasOwnProperty.call(patch, 'enabled')) fb.enabled = patch.enabled === true;
    pa.frameBorder = fb;
    st.plotArea = pa;
    return ok('style', st);
  }

  /* --- Géométrie (fractions de la Chart Area) ------------------------------------------------------------ */
  /** Déplacement d'un cadre [x, y, w, h] sans sortir de la Chart Area. */
  function moveRect(r, dx, dy) {
    return [clamp(r[0] + dx, 0, Math.max(0, 1 - r[2])), clamp(r[1] + dy, 0, Math.max(0, 1 - r[3])), r[2], r[3]];
  }
  /** Redimensionnement par une poignée (n, s, e, w, ne, …), bord opposé fixe, taille minimale, dans la Chart Area. */
  function resizeRect(r, dir, dx, dy) {
    var x0 = r[0], y0 = r[1], x1 = r[0] + r[2], y1 = r[1] + r[3];
    if (dir.indexOf('w') !== -1) x0 = clamp(x0 + dx, 0, x1 - MIN_SIZE);
    if (dir.indexOf('e') !== -1) x1 = clamp(x1 + dx, x0 + MIN_SIZE, 1);
    if (dir.indexOf('n') !== -1) y0 = clamp(y0 + dy, 0, y1 - MIN_SIZE);
    if (dir.indexOf('s') !== -1) y1 = clamp(y1 + dy, y0 + MIN_SIZE, 1);
    return [x0, y0, x1 - x0, y1 - y0];
  }
  /** Cadre [x, y, w, h] → valeur de style.layout du composant. */
  function rectToBox(part, r) { return RESIZABLE[part] ? { x: r[0], y: r[1], w: r[2], h: r[3] } : { x: r[0], y: r[1] }; }

  /** Cadres des composants dessinés (data-chart-parts du SVG) : { plot, legend, title, axisTitleX, axisTitleY }. */
  function partRects(svgRoot) {
    try { return JSON.parse((svgRoot && svgRoot.getAttribute('data-chart-parts')) || '{}') || {}; } catch (e) { return {}; }
  }
  var RECT_KEY = { plotArea: 'plot', legend: 'legend', title: 'title', axisTitleX: 'axisTitleX', axisTitleY: 'axisTitleY', description: 'description' };
  function partRect(svgRoot, part) { return partRects(svgRoot)[RECT_KEY[part]] || null; }
  /**
   * Composant visé par un clic : la cible porte data-chart-part (série, part, titre, légende, zone de traçage) ; sinon
   * (quadrillage, graduation, étiquette) : la Plot Area si le point (fractions locales fx, fy) y est, la Chart Area sinon.
   */
  function hit(svgRoot, target, fx, fy) {
    var n = target && target.closest ? target.closest('[data-chart-part]') : null;
    if (n && svgRoot && svgRoot.contains(n)) {
      var part = n.getAttribute('data-chart-part');
      return { part: part, key: n.getAttribute('data-chart-key') || null };
    }
    var p = partRects(svgRoot).plot;
    if (p && num(fx) && num(fy) && fx >= p[0] && fx <= p[0] + p[2] && fy >= p[1] && fy <= p[1] + p[3]) return { part: 'plotArea', key: null };
    return { part: 'chartArea', key: null };
  }
  /** Le composant existe-t-il encore (série ou part supprimée, titre masqué) ? */
  function exists(el, sel, svgRoot) {
    if (!isChart(el) || !sel) return false;
    if (sel.part === 'chartArea') return true;
    if (sel.part === 'series') return !!(el.style.seriesStyles || {})[sel.key];
    if (sel.part === 'slice') return !!(el.style.sliceStyles || {})[sel.key];
    if (sel.part === 'axisX' || sel.part === 'axisY') return !svgRoot || !!svgRoot.querySelector('[data-chart-part="' + sel.part + '"]');   // P10-17 : graduations affichées
    return !svgRoot || !!partRect(svgRoot, sel.part);
  }
  function label(el, sel) {
    if (!sel) return '';
    if (sel.part === 'series') {
      var s = (el.content.series || []).filter(function (x) { return x.seriesKey === sel.key; })[0];
      return 'Série « ' + ((s && s.label) || sel.key) + ' »';
    }
    if (sel.part === 'slice') {
      var p = (el.content.slices || []).filter(function (x) { return x.sliceKey === sel.key; })[0];
      return 'Part « ' + ((p && p.label) || sel.key) + ' »';
    }
    return LABELS[sel.part] || sel.part;
  }

  /* --- P10-06 : texte du titre et de la description (style unique par composant, arbitrage du 18/11) ---------------- */
  var TEXT_PARTS = ['title', 'description'];
  var TEXT_KEYS = ['fontFamily', 'fontSizePt', 'bold', 'italic', 'underline', 'color', 'highlightColor', 'align'];
  var POSITIONS = ['top', 'bottom', 'left', 'right'];
  var POSITION_LABELS = { top: 'Haut', bottom: 'Bas', left: 'Gauche', right: 'Droite' };
  function isText(part) { return TEXT_PARTS.indexOf(part) !== -1; }
  function descOf(el) { return (el.style && el.style.description && typeof el.style.description === 'object' && el.style.description) || null; }
  /** Texte, visibilité, style et position d'un composant texte ; null si le composant n'a pas de texte à lui. */
  function textInfo(el, part) {
    if (!isChart(el) || !isText(part)) return null;
    var st = el.style || {}, d = descOf(el);
    if (part === 'title') return { text: st.title || '', visible: st.showTitle !== false, style: st.titleStyle || {}, position: st.titlePosition || 'top', exists: true };
    return { text: d ? d.text || '' : '', visible: !!d && d.show !== false, style: (d && d.style) || {}, position: (d && d.position) || 'top', exists: !!d };
  }
  function textReason(el, part) {
    if (!isChart(el)) return 'Graphiques uniquement.';
    if (!isText(part)) return (LABELS[part] || 'Composant inconnu') + ' : pas de texte propre.';
    return null;
  }
  /** Nouveau texte : titre vidé = null ; description vidée gardée (style conservé). Une seule modification, rien d'autre. */
  function setText(el, part, value) {
    var r = textReason(el, part);
    if (r) return fail(r);
    var max = part === 'title' ? 160 : 500;
    if (typeof value !== 'string' || value.length > max) return fail('Texte attendu (' + max + ' caractères au plus).');
    var st = clone(el.style || {});
    if (part === 'title') st.title = value || null;
    else { st.description = st.description || { show: true }; st.description.text = value; }
    return ok('style', st);
  }
  /** Propriété de style du composant (null retire la clé) ; ne touche ni au texte, ni aux autres composants. */
  function setTextStyle(el, part, key, value) {
    var r = textReason(el, part);
    if (r) return fail(r);
    if (TEXT_KEYS.indexOf(key) === -1) return fail('Propriété de texte inconnue : ' + key + '.');
    var st = clone(el.style || {}), d;
    if (part === 'title') { st.titleStyle = st.titleStyle || {}; d = st.titleStyle; }
    else { st.description = st.description || { show: true, text: '' }; st.description.style = st.description.style || {}; d = st.description.style; }
    if (value === null || value === undefined) delete d[key]; else d[key] = value;
    if (part === 'title' && !Object.keys(d).length) delete st.titleStyle;
    if (part === 'description' && !Object.keys(d).length) delete st.description.style;
    return ok('style', st);
  }
  /** Affichage ON/OFF : le texte et sa mise en forme sont conservés (masquer ne supprime rien). */
  function setTextVisible(el, part, on) {
    var r = textReason(el, part);
    if (r) return fail(r);
    var st = clone(el.style || {});
    if (part === 'title') st.showTitle = !!on;
    else { st.description = st.description || { text: '' }; st.description.show = !!on; }
    return ok('style', st);
  }
  /** Position prédéfinie (arbitrage 4) : retire UNIQUEMENT la position manuelle de ce composant, garde texte et mise en forme. */
  function setTextPosition(el, part, pos) {
    var r = textReason(el, part);
    if (r) return fail(r);
    if (POSITIONS.indexOf(pos) === -1) return fail('Position inconnue : ' + pos + '.');
    var st = clone(el.style || {});
    if (part === 'title') { if (pos === 'top') delete st.titlePosition; else st.titlePosition = pos; }
    else { st.description = st.description || { show: true, text: '' }; if (pos === 'top') delete st.description.position; else st.description.position = pos; }
    if (st.layout && st.layout[part]) { delete st.layout[part]; if (!Object.keys(st.layout).length) delete st.layout; }
    return ok('style', st);
  }

  /* --- P10-07 : légende (ON/OFF, position, style de texte unique) et libellés des séries / parts ---------------------------- */
  var LEGEND_KEYS = ['fontFamily', 'fontSizePt', 'bold', 'italic', 'underline', 'color', 'highlightColor', 'align'];   // P12-18 : alignement de chaque ligne (left, center, right)
  var LABEL_MAX = 120;   // limite contractuelle existante (contrats.js labelMaxLength), inchangée
  function legendInfo(el) {
    if (!isChart(el)) return null;
    var st = el.style || {};
    return { visible: !!st.showLegend, position: st.legendPosition || 'bottom', style: st.legendStyle || {} };
  }
  function legendVisible(el, on) {
    if (!isChart(el)) return fail('Graphiques uniquement.');
    var st = clone(el.style || {});
    st.showLegend = !!on;   // contenu, style (legendStyle) et position enregistrés sont conservés
    return ok('style', st);
  }
  /** Position prédéfinie : retire UNIQUEMENT la position manuelle de la légende (style.layout.legend), jamais celle du titre, de la description ni de la zone de traçage. */
  function legendPosition(el, pos) {
    if (!isChart(el)) return fail('Graphiques uniquement.');
    if (POSITIONS.indexOf(pos) === -1) return fail('Position inconnue : ' + pos + '.');
    var st = clone(el.style || {});
    st.legendPosition = pos;
    if (st.layout && st.layout.legend) { delete st.layout.legend; if (!Object.keys(st.layout).length) delete st.layout; }
    return ok('style', st);
  }
  function setLegendStyle(el, key, value) {
    if (!isChart(el)) return fail('Graphiques uniquement.');
    if (LEGEND_KEYS.indexOf(key) === -1) return fail('Propriété de texte inconnue : ' + key + '.');
    if (key === 'align' && value !== null && value !== undefined && ['left', 'center', 'right'].indexOf(value) === -1) return fail('Alignement attendu : left, center ou right.');
    var st = clone(el.style || {}), d = st.legendStyle = st.legendStyle || {};
    if (value === null || value === undefined) delete d[key]; else d[key] = value;
    if (!Object.keys(d).length) delete st.legendStyle;
    return ok('style', st);
  }
  /** Libellé affiché d'une série (kind « series », clé seriesKey) ou d'une part (kind « slice », clé sliceKey) : seule cette propriété
   *  change (identifiant, liaison, valeurs, couleurs intacts). Une série ou une part portant le même nom n'est jamais touchée. */
  function setEntryLabel(el, kind, key, value) {
    if (!isChart(el)) return fail('Graphiques uniquement.');
    var list = kind === 'slice' ? el.content.slices : el.content.series, id = kind === 'slice' ? 'sliceKey' : 'seriesKey';
    var found = (list || []).filter(function (x) { return x[id] === key; })[0];
    if (!found) return fail('Série ou part introuvable.');
    if (typeof value !== 'string' || !value.trim() || value.length > LABEL_MAX) return fail('Nom attendu (1 à ' + LABEL_MAX + ' caractères).');
    return ok('content.' + (kind === 'slice' ? 'slices' : 'series') + '.@' + key + '.label', value);
  }
  /* --- P10-17 : surlignage généralisé des textes du graphique (arbitrages du 23/11) ------------------------------------------
     Titres d'axes : style.axisX / axisY.titleStyle (vocabulaire du titre, facultatif). Graduations : style.<axe>.labelStyle.highlightColor (P10-15).
     Étiquettes : seriesStyles[clé].dataLabels.highlightColor (série) ou style.dataLabels.highlightColor (camembert / anneau : une seule série).
     Propriétés d'APPARENCE du texte seulement : jamais de données, de libellés de séries, de formats, de bornes ni de fond de zone. */
  var AXIS_TITLE_AXIS = { axisTitleX: 'axisX', axisTitleY: 'axisY' };
  function isAxisTitle(part) { return !!AXIS_TITLE_AXIS[part]; }
  function axisTitleStyle(el, part) {
    var ax = isChart(el) && AXIS_TITLE_AXIS[part] && (el.style || {})[AXIS_TITLE_AXIS[part]];
    return ax && ax.titleStyle && typeof ax.titleStyle === 'object' ? ax.titleStyle : {};
  }
  /** Propriété du style d'un titre d'axe (null retire la clé ; style vide retiré) ; ni le texte ni l'axe ne changent. */
  function setAxisTitleStyle(el, part, key, value) {
    if (!isChart(el)) return fail('Graphiques uniquement.');
    if (!isAxisTitle(part)) return fail((LABELS[part] || 'Composant inconnu') + ' : pas un titre d\'axe.');
    if (TEXT_KEYS.indexOf(key) === -1) return fail('Propriété de texte inconnue : ' + key + '.');
    var st = clone(el.style || {}), k = AXIS_TITLE_AXIS[part], ax = st[k];
    if (!ax || typeof ax !== 'object') return fail('Axe introuvable.');
    var d = ax.titleStyle = ax.titleStyle && typeof ax.titleStyle === 'object' ? ax.titleStyle : {};
    if (value === null || value === undefined) delete d[key]; else d[key] = value;
    if (!Object.keys(d).length) delete ax.titleStyle;
    return ok('style', st);
  }
  /** Cible de surlignage des libellés générés (graduations, étiquettes) pour le composant sélectionné ; null si aucune. */
  function labelHighlightTarget(el, sel) {
    if (!isChart(el) || !sel) return null;
    var st = el.style || {}, pie = el.content && (el.content.chartType === 'pie' || el.content.chartType === 'doughnut');
    if (sel.part === 'axisX' || sel.part === 'axisY') return st[sel.part] && typeof st[sel.part] === 'object' ? { kind: 'axis', axis: sel.part } : null;
    if (sel.part === 'series' && !pie) return (st.seriesStyles || {})[sel.key] ? { kind: 'series', key: sel.key } : null;
    if (sel.part === 'slice' && pie) return { kind: 'pie' };
    return null;
  }
  function labelHighlightOf(el, sel) {
    var t = labelHighlightTarget(el, sel), st = (el && el.style) || {};
    if (!t) return null;
    var o = t.kind === 'axis' ? st[t.axis].labelStyle : t.kind === 'series' ? st.seriesStyles[t.key].dataLabels : st.dataLabels;
    return o && typeof o === 'object' && o.highlightColor || null;
  }
  function setLabelHighlight(el, sel, value) {
    var t = labelHighlightTarget(el, sel);
    if (!t) return fail('Sélectionnez les graduations d\'un axe, une série ou une part du graphique.');
    if (value !== null && !(typeof value === 'string' && /^#[0-9A-Fa-f]{6}$/.test(value))) return fail('Couleur #RRGGBB attendue.');
    var st = clone(el.style || {}), holder, key;
    if (t.kind === 'axis') { holder = st[t.axis]; key = 'labelStyle'; }
    else if (t.kind === 'series') { holder = st.seriesStyles[t.key]; key = 'dataLabels'; }
    else { holder = st; key = 'dataLabels'; }
    var o = holder[key] && typeof holder[key] === 'object' ? holder[key] : null;
    if (value === null) {
      if (!o) return ok('style', st);
      delete o.highlightColor;
      if (!Object.keys(o).length) delete holder[key];
    } else {
      // réglage général des étiquettes : show est obligatoire (contrat) ; absent = false, exactement le comportement historique
      if (!o) { o = holder[key] = t.kind === 'pie' ? { show: false } : {}; }
      o.highlightColor = value;
    }
    return ok('style', st);
  }
  function entryLabel(el, kind, key) {
    var list = kind === 'slice' ? el.content.slices : el.content.series, id = kind === 'slice' ? 'sliceKey' : 'seriesKey';
    var f = (list || []).filter(function (x) { return x[id] === key; })[0];
    return f ? f.label || '' : null;
  }

  DM.workspace = DM.workspace || {};
  DM.workspace.chartParts = Object.freeze({
    TEXT_PARTS: TEXT_PARTS, TEXT_KEYS: TEXT_KEYS, POSITIONS: POSITIONS, POSITION_LABELS: POSITION_LABELS, isText: isText,
    LEGEND_KEYS: LEGEND_KEYS, LABEL_MAX: LABEL_MAX, legendInfo: legendInfo, legendVisible: legendVisible, legendPosition: legendPosition, setLegendStyle: setLegendStyle,
    setEntryLabel: setEntryLabel, entryLabel: entryLabel,
    isAxisTitle: isAxisTitle, axisTitleStyle: axisTitleStyle, setAxisTitleStyle: setAxisTitleStyle,   // P10-17
    labelHighlightTarget: labelHighlightTarget, labelHighlightOf: labelHighlightOf, setLabelHighlight: setLabelHighlight,   // P10-17
    textInfo: textInfo, setText: setText, setTextStyle: setTextStyle, setTextVisible: setTextVisible, setTextPosition: setTextPosition,
    LABELS: LABELS, LAYOUT_KEY: LAYOUT_KEY, SIDES: SIDES,
    layoutReason: layoutReason, canResize: canResize, setLayout: setLayout, resetLayout: resetLayout, hasManualLayout: hasManualLayout,
    fillOf: fillOf, fillReason: fillReason, setFill: setFill, opacityOf: opacityOf, opacityReason: opacityReason, setOpacity: setOpacity, curveOpacityOf: curveOpacityOf, curveOpacityReason: curveOpacityReason, setCurveOpacity: setCurveOpacity,
    plotBorderOf: plotBorderOf, setPlotBorder: setPlotBorder,
    moveRect: moveRect, resizeRect: resizeRect, rectToBox: rectToBox, partRects: partRects, partRect: partRect, hit: hit,
    exists: exists, label: label
  });
})(window.DeckMaker = window.DeckMaker || {});
