/* =============================================================================
   DECK MAKER — LOT C — COMPOSANT « PANNEAU PERSONNALISER » (TASK 09)
   -----------------------------------------------------------------------------
   Fichier  : 03_PANNEAUX/customize-panel.js
   Contrat  : 00_CONTRATS/UI_CONTRACTS.md (poc-1) § 4.4, § 7.3, § 9.1, § 9.2
   Publie   : DeckMaker.panels.createCustomizePanel(container, PanelProps) → PanelInstance
   Dépend   : contrats.js, ribbon-commands.js (palette commune), static/css/atelier/panels.css

   Quatre sections : Couleurs et styles · Textes et légendes · Axes et formats ·
   Disposition. Les réglages proposés dépendent de element.kind (chart, table,
   text, shape, image) — cadrage § 7.4.

   Règles respectées :
   - toute modification passe par props.onChange({ elementId, path, value }) → Result ;
     le composant n'écrit jamais dans context.element ;
   - Result.ok === false → message près du champ, saisie conservée, rien appliqué ;
   - un réglage absent du modèle poc-1 est AFFICHÉ DÉSACTIVÉ avec la mention
     « Non disponible dans le POC » (jamais simulé) ;
   - « Réinitialiser la section » → props.onReset({ elementId, paths }) après confirmation.
   ========================================================================== */
(function (DM) {
  'use strict';

  var C = DM.contracts;
  var U = DM.utils;
  if (!C || !U) {
    throw new Error('[DeckMaker:panels] contrats.js doit être chargé avant customize-panel.js');
  }
  var M = C.MESSAGES;
  var MODULE = 'panels';
  // format de la slide du projet ouvert, fourni par le rendu du Workspace (Trame), sinon le 16:9 du POC
  function slideSize() {
    var R = DM.workspace && DM.workspace.render;
    return R && typeof R.slideSize === 'function' ? R.slideSize() : { widthPt: C.SLIDE.widthPt, heightPt: C.SLIDE.heightPt };
  }
  var HEX = /^#?([0-9A-Fa-f]{6})$/;

  var KIND_LABELS = { chart: 'Graphique', table: 'Tableau', text: 'Texte', shape: 'Forme', image: 'Image' };
  var SECTIONS = [
    { id: 'colors', tab: 'Couleurs', title: 'Couleurs et styles', icon: 'palette' },
    { id: 'texts', tab: 'Textes', title: 'Textes et légendes', icon: 'type' },
    { id: 'axes', tab: 'Axes', title: 'Axes et formats', icon: 'axes' }
  ];   // P10-10 : rubrique Disposition supprimée (marges = bouton Marges du ruban Format)
  var FONT_FAMILIES = ['Calibri', 'Arial', 'Segoe UI', 'Georgia', 'Times New Roman', 'Verdana', 'Consolas'];
  var CURRENCIES = ['EUR', 'USD', 'GBP', 'CHF', 'JPY'];
  var CHART_TYPES = [
    { value: 'line', label: 'Courbes' }, { value: 'column', label: 'Colonnes' },
    { value: 'bar', label: 'Barres horizontales' }, { value: 'area', label: 'Aires' }
  ];
  var FORMAT_LABELS = {
    text: 'Texte', number: 'Nombre', percent: 'Pourcentage (%)', bps: 'Points de base (pb)',
    currency: 'Devise', date: 'Date (JJ/MM/AAAA)'
  };

  var ICONS = {
    chart: '<path d="M4 19.5h16"/><path d="M5 15.5l4-5 4 3 6-7.5"/>',
    table: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M3.5 9.5h17M3.5 14.5h17M9.5 9.5v10"/>',
    text: '<path d="M5 6h14M12 6v13M9 19h6"/>',
    shape: '<rect x="4" y="4" width="9" height="9" rx="1.5"/><circle cx="15.5" cy="15.5" r="4.5"/>',
    image: '<rect x="3.5" y="5" width="17" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M5 17l4.5-4.5 3 3 2.5-2.5 4 4"/>',
    close: '<path d="M6 6l12 12M18 6L6 18"/>',
    palette: '<path d="M12 3.5a8.5 8.5 0 1 0 0 17c1.2 0 1.8-.8 1.8-1.7 0-1.3-1.1-1.5-1.1-2.7 0-1 .8-1.6 1.8-1.6h2.2a3.8 3.8 0 0 0 3.8-3.8c0-4-3.8-7.2-8.5-7.2z"/><circle cx="7.6" cy="11.2" r="1"/><circle cx="10.2" cy="7.6" r="1"/><circle cx="14.6" cy="7.6" r="1"/>',
    type: '<path d="M4 18.5L8.5 6l4.5 12.5M5.6 14h5.8"/><path d="M14.5 13.2c.5-1 1.4-1.5 2.6-1.5 1.7 0 2.6 1 2.6 2.6v4.2M19.7 15.6c-3.2 0-5 .7-5 2.1 0 .9.7 1.4 1.8 1.4 1.6 0 3.2-1.1 3.2-3.5"/>',
    axes: '<path d="M5 4v15.5h15"/><path d="M8.5 15l3-4 3 2.5 4.5-6"/>',
    layout: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M3.5 10h17M10 10v9.5"/>',
    reset: '<path d="M4.5 12a7.5 7.5 0 1 0 2.3-5.4"/><path d="M4.5 4.5v4h4"/>',
    lock: '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8h.01"/>',
    warning: '<path d="M12 4.5l8.5 15h-17z"/><path d="M12 10.5v4M12 17h.01"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
    cursor: '<path d="M6 4l12 7-5.5 1.5L10 18z"/>',
    'al-left': '<path d="M4.5 4v16"/><rect x="7.5" y="7" width="11" height="4" rx="1"/><rect x="7.5" y="13" width="6.5" height="4" rx="1"/>',
    'al-hcenter': '<path d="M12 4v16"/><rect x="6" y="7" width="12" height="4" rx="1"/><rect x="8.5" y="13" width="7" height="4" rx="1"/>',
    'al-right': '<path d="M19.5 4v16"/><rect x="5.5" y="7" width="11" height="4" rx="1"/><rect x="10" y="13" width="6.5" height="4" rx="1"/>',
    'al-top': '<path d="M4 4.5h16"/><rect x="7" y="7.5" width="4" height="11" rx="1"/><rect x="13" y="7.5" width="4" height="6.5" rx="1"/>',
    'al-vmiddle': '<path d="M4 12h16"/><rect x="7" y="6" width="4" height="12" rx="1"/><rect x="13" y="8.5" width="4" height="7" rx="1"/>',
    'al-bottom': '<path d="M4 19.5h16"/><rect x="7" y="5.5" width="4" height="11" rx="1"/><rect x="13" y="10" width="4" height="6.5" rx="1"/>',
    'tx-left': '<path d="M4 6h16M4 10h10M4 14h16M4 18h10"/>',
    'tx-center': '<path d="M4 6h16M7 10h10M4 14h16M7 18h10"/>',
    'tx-right': '<path d="M4 6h16M10 10h10M4 14h16M10 18h10"/>',
    'tx-justify': '<path d="M4 6h16M4 10h16M4 14h16M4 18h16"/>',
    'va-top': '<path d="M4 4.5h16M12 8v11M8.5 11.5L12 8l3.5 3.5"/>',
    'va-middle': '<path d="M4 12h16M12 3.5v5M12 15.5v5M9.5 6.5L12 9l2.5-2.5M9.5 17.5L12 15l2.5 2.5"/>',
    'va-bottom': '<path d="M4 19.5h16M12 5v11M8.5 12.5L12 16l3.5-3.5"/>',
    'lg-top': '<rect x="4" y="9" width="16" height="11" rx="1.5"/><path d="M8 5h8"/>',
    'lg-bottom': '<rect x="4" y="4" width="16" height="11" rx="1.5"/><path d="M8 19h8"/>',
    'lg-left': '<rect x="9" y="4" width="11" height="16" rx="1.5"/><path d="M5 8v8"/>',
    'lg-right': '<rect x="4" y="4" width="11" height="16" rx="1.5"/><path d="M19 8v8"/>'
  };

  var instanceSeq = 0;

  /* --- Aides DOM (identiques à data-panel.js : chaque fichier reste autonome) --- */
  function h(tag, attrs, children) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        var v = attrs[k];
        if (v === null || v === undefined || v === false) return;
        if (k === 'className') node.className = v;
        else if (k === 'text') node.textContent = v;
        else if (k === 'hidden') node.hidden = true;
        else node.setAttribute(k, v === true ? '' : String(v));
      });
    }
    append(node, children);
    return node;
  }
  function append(node, children) {
    if (children === null || children === undefined) return;
    (Array.isArray(children) ? children : [children]).forEach(function (c) {
      if (c === null || c === undefined || c === false) return;
      node.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
    });
  }
  function icon(name, extraClass) {
    var span = document.createElement('span');
    span.className = 'dm-panel-icon' + (extraClass ? ' ' + extraClass : '');
    span.setAttribute('aria-hidden', 'true');
    span.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" ' +
      'stroke-linecap="round" stroke-linejoin="round" focusable="false">' + (ICONS[name] || '') + '</svg>';
    return span;
  }
  function round(v, d) { var f = Math.pow(10, d); return Math.round(v * f) / f; }
  function upperHex(v) { var m = HEX.exec(String(v || '').trim()); return m ? '#' + m[1].toUpperCase() : null; }

  /* =============================================================================
     DÉFINITION DES RÉGLAGES PAR TYPE D'ÉLÉMENT
     Chaque section renvoie { groups:[{ title, hint?, controls:[desc] }], notApplicable? }.
     desc.type ∈ color | text | number | select | toggle | segmented | styleToggles |
                 palette | align | unavailable | note | actions
     ========================================================================== */


  /* =============================================================================
     OPÉRATIONS DE PERSONNALISATION — réutilisables par le futur ruban (TASK 07)
     Fonctions pures : (élément, paramètres) → { ok:true, path, value } | { ok:false, message }.
     L'appelant applique { path, value } par le circuit habituel (onChange → utils.applyElementChange
     → historique) : une opération = un seul pas d'annulation. Aucune propriété nouvelle n'est créée :
     seules des propriétés déjà produites par le modèle ou l'import sont écrites.
     ========================================================================== */
  var MIN_AUTO_COLUMN = 0.05;     // part minimale laissée à chaque colonne en largeur automatique
  var SHAPE_KINDS = [{ value: 'rect', label: 'Rectangle' }, { value: 'roundRect', label: 'Rectangle arrondi' }, { value: 'ellipse', label: 'Ellipse' },
    // T05.22 : formes dessinées (workspace-render.js) ; une ligne ou un connecteur garde son type
    { value: 'triangle', label: 'Triangle isocèle' }, { value: 'rightTriangle', label: 'Triangle rectangle' }, { value: 'diamond', label: 'Losange' },
    { value: 'pentagon', label: 'Pentagone' }, { value: 'hexagon', label: 'Hexagone' }, { value: 'parallelogram', label: 'Parallélogramme' },
    { value: 'trapezoid', label: 'Trapèze' }, { value: 'arrowRight', label: 'Flèche droite' }, { value: 'arrowLeft', label: 'Flèche gauche' },
    { value: 'arrowUp', label: 'Flèche haut' }, { value: 'arrowDown', label: 'Flèche bas' }, { value: 'arrowLeftRight', label: 'Double flèche horizontale' },
    { value: 'arrowUpDown', label: 'Double flèche verticale' }, { value: 'chevron', label: 'Chevron' }, { value: 'homePlate', label: 'Pentagone (flèche)' }];
  // T05.23 : style d'une forme insérée (contrats.js) et clés facultatives du contour / remplissage (absentes = défaut)
  var SHAPE_DEFAULT_STYLE = Object.freeze({ fill: '#DCE6F5', stroke: '#24528F', strokeWidthPt: 1 });
  var SHAPE_OPTIONAL_KEYS = ['fillOpacity', 'strokeDash', 'strokeOpacity'];
  function isLine(el) { return U.shapes.isStroke(el); }   // T05.22 : ligne ou connecteur (un trait seul)
  /** Copie du style d'une forme dont le contour se voit (épaisseur 0 → 1 pt), ou null sans couleur de contour. Une ligne a toujours son trait. */
  function strokedStyle(el) {
    var st = U.clone(el.style || {});
    if (isLine(el)) return st;
    if (!st.stroke) return null;
    if (!(typeof st.strokeWidthPt === 'number' && st.strokeWidthPt > 0)) st.strokeWidthPt = 1;
    return st;
  }
  // P9-03 : bordure de cadre par défaut (désactivée, aucun côté : un clic sur un côté n’active que lui ; ON sans côté = quatre côtés ; 1 pt continu, couleur des bordures de tableau)
  var FRAME_BORDER_DEFAULT = Object.freeze({ enabled: false, sides: Object.freeze({ top: false, right: false, bottom: false, left: false }), widthPt: 1, dash: 'solid', color: '#1D2939' });
  function opOk(path, value) { return { ok: true, path: path, value: value }; }
  function opFail(message) { return { ok: false, message: message }; }
  function pct(ratio) { return String(round(ratio * 100, 1)).replace('.', ','); }
  function hasKey(obj, key) { return !!obj && Object.prototype.hasOwnProperty.call(obj, key); }

  /** Copie de style.columnStyles où chaque colonne reçoit fn(colonne) comme largeur relative. */
  function columnStylesWith(el, fn) {
    var cs = el.style && el.style.columnStyles;
    if (!cs || typeof cs !== 'object') return opFail('Styles de colonnes absents du modèle de ce tableau.');
    var cols = columnsOf(el);
    if (!cols.length) return opFail('Tableau sans colonne.');
    var next = U.clone(cs);
    cols.forEach(function (c) {
      var s = next[c.columnKey] || { align: 'left', widthRatio: null, format: { kind: 'text', decimals: 0, currency: null } };
      s.widthRatio = fn(c, cols.length);
      next[c.columnKey] = s;
    });
    return opOk('style.columnStyles', next);
  }

  var OPS = {
    /** null si la largeur relative (0–1, ou null = automatique) est acceptable pour la colonne, sinon le motif. */
    checkColumnWidth: function (el, columnKey, ratio) {
      if (ratio === null) return null;
      if (typeof ratio !== 'number' || !isFinite(ratio) || ratio <= 0 || ratio > 1) return 'Largeur attendue entre 1 et 100 %.';
      var fixed = 0, autos = 0;
      columnsOf(el).forEach(function (c) {
        if (c.columnKey === columnKey) return;
        var w = U.getAtPath(el, 'style.columnStyles.' + c.columnKey + '.widthRatio');
        if (typeof w === 'number') fixed += w; else autos += 1;
      });
      var max = 1 - autos * MIN_AUTO_COLUMN;
      if (fixed + ratio > max + 1e-9) {
        return 'Total des largeurs fixées : ' + pct(fixed + ratio) + ' % (maximum ' + pct(max) + ' %' +
          (autos ? ', chaque colonne automatique garde au moins 5 %' : '') + ').';
      }
      return null;
    },
    setColumnWidth: function (el, columnKey, ratio) {
      var col = U.getAtPath(el, 'style.columnStyles.' + columnKey);
      if (!col || typeof col !== 'object') return opFail('Colonne inconnue : ' + columnKey + '.');
      var msg = OPS.checkColumnWidth(el, columnKey, ratio);
      if (msg) return opFail(msg);
      if (hasKey(col, 'widthRatio')) return opOk('style.columnStyles.' + columnKey + '.widthRatio', ratio);
      var copy = U.clone(col);
      copy.widthRatio = ratio;
      return opOk('style.columnStyles.' + columnKey, copy);
    },
    /** Toutes les colonnes à la même largeur (arrondie vers le bas : le total ne dépasse jamais 100 %). */
    equalColumnWidths: function (el) {
      return columnStylesWith(el, function (c, n) { return Math.floor(10000 / n) / 10000; });
    },
    autoColumnWidths: function (el) {
      return columnStylesWith(el, function () { return null; });
    },
    /** Opacité du remplissage d'une forme (0–1). style.fillOpacity est déjà produit par l'import et dessiné. */
    setFillOpacity: function (el, ratio) {
      if (el.kind !== 'shape') return opFail('Réglage réservé aux formes.');
      if (isLine(el)) return opFail('Une ligne ou un connecteur n\'a pas de remplissage.');
      if (typeof ratio !== 'number' || !isFinite(ratio) || ratio < 0 || ratio > 1) return opFail('Opacité attendue entre 0 et 100 %.');
      if (!el.style || !el.style.fill) return opFail('Choisissez d\'abord une couleur de remplissage.');
      if (hasKey(el.style, 'fillOpacity')) return opOk('style.fillOpacity', ratio);
      var st = U.clone(el.style);
      st.fillOpacity = ratio;
      return opOk('style', st);
    },
    /**
     * T05.23 : couleur du contour d'une forme (null = sans contour). Un contour coloré doit se voir : une forme importée
     * sans contour a souvent une épaisseur de 0 pt, qui passe alors à 1 pt dans la même modification (une épaisseur déjà
     * choisie est gardée). Utilisé par le panneau, le ruban (Couleur du contour) et les styles rapides.
     */
    setStroke: function (el, color) {
      if (el.kind !== 'shape') return opFail('Réglage réservé aux formes.');
      if (color !== null && !upperHex(color)) return opFail('Couleur #RRGGBB attendue.');
      if (color === null && isLine(el)) return opFail('Une ligne ou un connecteur garde son trait : choisissez une couleur.');
      var st = U.clone(el.style || {});
      // P9 clôture (Q3) : « Sans contour » mémorise la couleur (style.restoreStroke) ; épaisseur, tirets et opacité restent
      // dans le style. Une couleur choisie remplace la mémoire. Tous les accès (Police, Dessin, Format de la forme) passent ici.
      if (color === null) { if (st.stroke) st.restoreStroke = st.stroke; } else delete st.restoreStroke;
      st.stroke = color === null ? null : upperHex(color);
      if (st.stroke && !(typeof st.strokeWidthPt === 'number' && st.strokeWidthPt > 0)) st.strokeWidthPt = 1;
      return opOk('style', st);
    },
    /**
     * P9-03 : bordure du cadre d'une zone de texte ou d'un graphique (style.frameBorder). patch : { enabled, sides
     * (côtés modifiés seulement), widthPt, dash, color }. Les réglages absents du patch sont gardés : désactiver puis
     * réactiver restitue la bordure à l'identique. Activer (interrupteur, style, couleur) sans aucun côté choisi coche les
     * quatre côtés ; un clic sur un côté ne change que ce côté (le dernier retiré : plus aucune bordure visible).
     */
    setFrameBorder: function (el, patch) {
      if (el.kind !== 'text' && el.kind !== 'chart') return opFail('Bordures du cadre : zones de texte et graphiques.');
      var P = C.POC2, st = U.clone(el.style || {}), fb = U.clone(st.frameBorder || FRAME_BORDER_DEFAULT);
      patch = patch || {};
      if (hasKey(patch, 'sides')) P.BORDER_SIDES.forEach(function (c) { if (hasKey(patch.sides, c)) fb.sides[c] = patch.sides[c] === true; });
      if (hasKey(patch, 'widthPt')) {
        if (typeof patch.widthPt !== 'number' || !isFinite(patch.widthPt) || patch.widthPt <= 0 || patch.widthPt > P.LIMITS.borderWidthPtMax) return opFail('Épaisseur attendue de plus de 0 à 6 pt.');
        fb.widthPt = patch.widthPt;
      }
      if (hasKey(patch, 'dash')) {
        if (P.BORDER_DASHES.indexOf(patch.dash) === -1) return opFail('Style de trait inconnu : ' + patch.dash + '.');
        fb.dash = patch.dash;
      }
      if (hasKey(patch, 'color')) {
        if (!upperHex(patch.color)) return opFail('Couleur #RRGGBB attendue.');
        fb.color = upperHex(patch.color);
      }
      if (hasKey(patch, 'enabled')) fb.enabled = patch.enabled === true;
      // quatre côtés par défaut seulement pour une activation volontaire sans configuration (interrupteur, style,
      // couleur) ; un clic sur un côté (patch.sides) n'en coche jamais d'autres : retirer le dernier côté le retire (D1)
      if (fb.enabled && !hasKey(patch, 'sides') && !P.BORDER_SIDES.some(function (c) { return fb.sides[c]; })) P.BORDER_SIDES.forEach(function (c) { fb.sides[c] = true; });
      st.frameBorder = fb;
      return opOk('style', st);
    },
    /** P9 clôture (D4) : réactive le contour mémorisé PROPRE à la forme (style.restoreStroke, Q3), jamais celui d'une
     *  autre forme ; un contour déjà actif reste inchangé ; sans mémoire, la couleur par défaut `fallback`. Épaisseur,
     *  tirets et opacité propres à la forme sont dans son style (gardés). Aucune nouvelle couleur appliquée. */
    restoreShapeStroke: function (el, fallback) {
      if (el.kind !== 'shape') return opFail('Réglage réservé aux formes.');
      var st = U.clone(el.style || {});
      if (st.stroke) return opOk('style', st);
      var c = upperHex(st.restoreStroke) || upperHex(fallback);
      if (!c) return opFail('Couleur #RRGGBB attendue.');
      st.stroke = c;
      delete st.restoreStroke;
      if (!(typeof st.strokeWidthPt === 'number' && st.strokeWidthPt > 0)) st.strokeWidthPt = 1;
      return opOk('style', st);
    },
    /** T05.23 : couleur de remplissage d'une forme (null = aucun remplissage) ; une ligne n'en a pas. */
    setShapeFill: function (el, color) {
      if (el.kind !== 'shape') return opFail('Réglage réservé aux formes.');
      if (isLine(el)) return opFail('Une ligne n\'a pas de remplissage.');
      if (color !== null && !upperHex(color)) return opFail('Couleur #RRGGBB attendue.');
      var st = U.clone(el.style || {});
      st.fill = color === null ? null : upperHex(color);
      return opOk('style', st);
    },
    /** T05.23 : épaisseur du contour (plus de 0 à 20 pt). Une forme sans contour reçoit le contour par défaut (PowerPoint). */
    setStrokeWidth: function (el, widthPt) {
      if (el.kind !== 'shape') return opFail('Réglage réservé aux formes.');
      if (typeof widthPt !== 'number' || !isFinite(widthPt) || widthPt <= 0 || widthPt > 20) return opFail('Épaisseur attendue entre 0 (exclu) et 20 pt.');
      var st = U.clone(el.style || {});
      st.strokeWidthPt = widthPt;
      if (!st.stroke) st.stroke = SHAPE_DEFAULT_STYLE.stroke;
      return opOk('style', st);
    },
    /** T05.23 : trait continu, en tirets ou en pointillés ; « solid » retire la clé (absente = continu, anciens projets). */
    setStrokeDash: function (el, dash) {
      if (el.kind !== 'shape') return opFail('Réglage réservé aux formes.');
      if (C.POC2.BORDER_DASHES.indexOf(dash) === -1) return opFail('Style de trait inconnu : ' + dash + '.');
      var st = strokedStyle(el);
      if (!st) return opFail('Choisissez d\'abord une couleur de contour.');
      if (dash === 'solid') delete st.strokeDash; else st.strokeDash = dash;
      return opOk('style', st);
    },
    /** T05.23 : opacité du contour (0–1), indépendante de celle du remplissage ; 1 retire la clé (absente = opaque). */
    setStrokeOpacity: function (el, ratio) {
      if (el.kind !== 'shape') return opFail('Réglage réservé aux formes.');
      if (typeof ratio !== 'number' || !isFinite(ratio) || ratio < 0 || ratio > 1) return opFail('Opacité attendue entre 0 et 100 %.');
      var st = strokedStyle(el);
      if (!st) return opFail('Choisissez d\'abord une couleur de contour.');
      if (ratio === 1) delete st.strokeOpacity; else st.strokeOpacity = ratio;
      return opOk('style', st);
    },
    /**
     * T05.23 : style rapide en une seule modification. Remplissage, contour, tirets et transparences viennent du style
     * (clé absente du style = valeur par défaut : opaque, continu), pour que la forme ressemble à l'aperçu. L'épaisseur
     * est gardée, sauf si le style en fixe une ou si elle vaut 0 (1 pt). Autres clés, géométrie, contenu : inchangés.
     */
    applyShapeStyle: function (el, q) {
      if (el.kind !== 'shape') return opFail('Réglage réservé aux formes.');
      if (isLine(el)) return opFail('Une ligne n\'a pas de remplissage : utilisez la couleur du contour.');
      if (!q || (q.fill !== null && !upperHex(q.fill)) || (q.stroke !== null && !upperHex(q.stroke))) return opFail('Style rapide invalide.');
      var st = U.clone(el.style || {});
      st.fill = q.fill === null ? null : upperHex(q.fill);
      st.stroke = q.stroke === null ? null : upperHex(q.stroke);
      delete st.restoreStroke;   // Q3 : le style rapide fixe le contour
      if (typeof q.strokeWidthPt === 'number') st.strokeWidthPt = q.strokeWidthPt;
      else if (st.stroke && !(typeof st.strokeWidthPt === 'number' && st.strokeWidthPt > 0)) st.strokeWidthPt = 1;
      SHAPE_OPTIONAL_KEYS.forEach(function (k) { if (q[k] === undefined || q[k] === null) delete st[k]; else st[k] = q[k]; });
      return opOk('style', st);
    },
    /** Rectangle, rectangle arrondi ou ellipse ; une ligne reste une ligne. */
    setShapeType: function (el, type) {
      if (el.kind !== 'shape') return opFail('Réglage réservé aux formes.');
      if (isLine(el)) return opFail('Une ligne ou un connecteur ne peut pas devenir une forme pleine.');
      if (!SHAPE_KINDS.some(function (k) { return k.value === type; })) return opFail('Forme inconnue : ' + type + '.');
      return opOk('content.shapeType', type);
    },
    /** T05.22 : tracé d'un connecteur (droit, en angle, courbe) ; ses extrémités et leurs attaches sont gardées. */
    setConnectorRoute: function (el, route) {
      if (!U.shapes.isConnector(el)) return opFail('Réglage réservé aux connecteurs.');
      if (C.POC2.CONNECTOR_ROUTES.indexOf(route) === -1) return opFail('Tracé inconnu : ' + route + '.');
      var k = U.clone(el.content.connector);
      k.route = route;
      return opOk('content.connector', k);
    },
    /** T05.22 : pointe de flèche au début ou à la fin d'un connecteur ('none' retire la clé : sans pointe). */
    setArrowHead: function (el, which, head) {
      if (!U.shapes.isConnector(el)) return opFail('Réglage réservé aux connecteurs.');
      if ((which !== 'start' && which !== 'end') || C.POC2.ARROW_HEADS.indexOf(head) === -1) return opFail('Pointe de flèche inconnue.');
      var st = U.clone(el.style || {}), key = which === 'start' ? 'arrowStart' : 'arrowEnd';
      if (head === 'none') delete st[key]; else st[key] = head;
      return opOk('style', st);
    },
    /** T05.22 : les deux extrémités d'un connecteur rendues libres, à leur place. */
    detachConnector: function (el) {
      if (!U.shapes.isConnector(el)) return opFail('Réglage réservé aux connecteurs.');
      var k = U.clone(el.content.connector);
      if (!k.start.elementId && !k.end.elementId) return opFail('Ce connecteur n\'est attaché à aucun objet.');
      U.shapes.detachEnd(k.start);
      U.shapes.detachEnd(k.end);
      return opOk('content.connector', k);
    },
    /** Palette appliquée à toutes les séries en une seule modification (un seul pas d'annulation). */
    applyPalette: function (el, colors) {
      if (DM.workspace && DM.workspace.ops07) return DM.workspace.ops07.applyPalette(el, colors);   // TASK 07 : parts comprises
      var ss = el.style && el.style.seriesStyles;
      if (!ss || typeof ss !== 'object') return opFail('Styles des séries absents du modèle.');
      if (!Array.isArray(colors) || colors.some(function (c) { return !upperHex(c); })) return opFail('Palette invalide.');
      var next = U.clone(ss);
      seriesOf(el).forEach(function (s, i) { if (next[s.seriesKey]) next[s.seriesKey].color = upperHex(colors[i] || C.CHART_OTHER_COLOR); });
      return opOk('style.seriesStyles', next);
    },
    /**
     * P5-04 : thème d'un tableau SANS en-tête ni bandes — fond et texte de base des cellules (taille facultative), en une
     * seule modification. Les styles manuels (cellule, ligne) ne sont jamais retirés : ils priment toujours sur le thème.
     * theme : { bodyBackground, bodyColor, fontSizePt? } ; les clés d'en-tête et d'alternance d'un ancien thème sont ignorées.
     */
    applyTableTheme: function (el, theme) {
      if (el.kind !== 'table' || !el.style) return opFail('Réglage réservé aux tableaux.');
      if (!theme || !upperHex(theme.bodyBackground) || !upperHex(theme.bodyColor)) return opFail('Couleurs de thème invalides.');
      var size = theme.fontSizePt;
      if (size !== undefined && size !== null && !(typeof size === 'number' && size >= C.LIMITS.fontSizePtMin && size <= C.LIMITS.fontSizePtMax)) return opFail('Taille de thème invalide.');
      var st = U.clone(el.style);
      st.bodyBackground = upperHex(theme.bodyBackground);
      st.bodyColor = upperHex(theme.bodyColor);
      if (typeof size === 'number') st.fontSizePt = size;
      ['headerBackground', 'headerColor', 'headerBold', 'headerCellStyles', 'bodyBandBackground'].forEach(function (k) { delete st[k]; });
      st.showHeader = false;
      st.zebra = false;
      return opOk('style', st);
    }
  };
  function note(text, tone) { return { type: 'note', text: text, tone: tone || 'info' }; }
  function lockedReason(el) { return el.locked ? 'Élément verrouillé : déverrouillez-le pour le déplacer ou le redimensionner.' : null; }

  function seriesOf(el) { return (el.content && Array.isArray(el.content.series)) ? el.content.series : []; }
  function columnsOf(el) { return (el.content && Array.isArray(el.content.columns)) ? el.content.columns : []; }

  function buildSection(sectionId, ctx) {
    var el = ctx.element;
    var fn = BUILDERS[el.kind] && BUILDERS[el.kind][sectionId];
    return fn ? fn(el, ctx) : { groups: [], notApplicable: 'Aucun réglage de ce type pour cet élément.' };
  }

  function identityGroup(el, withTitleHint) {
    return {
      title: 'Nom et description',
      hint: withTitleHint ? null : 'Affichés dans le panneau Données et les infobulles.',
      controls: [
        { type: 'text', label: 'Nom de l\'élément', path: 'name', nullable: true, maxLength: C.LIMITS.nameMaxLength },
        { type: 'text', label: 'Description', path: 'description', nullable: true, multiline: true, maxLength: 400 }
      ]
    };
  }

  function fontControls(withSize) {
    var list = [{
      type: 'select', label: 'Police', path: 'style.fontFamily',
      options: FONT_FAMILIES.map(function (f) { return { value: f, label: f }; }), keepUnknown: true
    }];
    if (withSize !== false) {
      list.push({ type: 'number', label: 'Taille', path: 'style.fontSizePt', unit: 'pt', min: C.LIMITS.fontSizePtMin, max: C.LIMITS.fontSizePtMax, step: 0.5 });
    }
    return list;
  }

  /* TASK 07 : opérations poc-2 (element-ops.js), chargé avant ce fichier ; accès différé par prudence. */
  function O7() { return DM.workspace.ops07; }
  var PIE_TYPES = ['pie', 'doughnut'];
  var COMBINABLE = ['column', 'line', 'area'];
  var NUMERIC_FORMATS = ['number', 'percent', 'bps', 'currency'];
  function slicesOf(el) { return (el.content && Array.isArray(el.content.slices)) ? el.content.slices : []; }
  function seriesStyleOf(el, key) { return (el.style.seriesStyles || {})[key] || {}; }
  // Réglages poc-2 : « Réinitialiser la section » ne les concerne pas (propriétés souvent absentes de l'état
  // initial) ; chaque groupe offre son propre retour (Hériter, Bordures d'origine, Effacer la mise en forme…).
  var NO_RESET = [];

  // P10-08 : les étiquettes de données (réglage global et par série) se règlent depuis le bouton Étiquettes du ruban Format
  // (ON/OFF + menu compact, mêmes opérations ops07.setDataLabels) ; sections « Étiquettes de données » / « par série » retirées.

  /* Étape 5 (textes multistyles, Agent 1) : les réglages de texte du panneau ont la même portée et les mêmes
     opérations que le ruban — toute la zone (style de la zone et des passages, en une entrée d'historique) quand elle
     est seulement sélectionnée, la sélection de caractères pendant l'édition. L'état affiché est celui des passages. */
  var TEXT_SCOPE = 'S\'applique à toute la zone (styles des passages compris), comme le ruban quand la zone est sélectionnée. ' +
    'Pour une partie du texte : double-cliquez sur la zone, sélectionnez les caractères, puis utilisez le ruban.';
  function isSimpleText(el) {
    var paras = el && el.content && el.content.paragraphs;
    return !Array.isArray(paras) || !U.text || typeof U.text.isSimple !== 'function' || U.text.isSimple(paras);
  }
  /** Réglage de style de texte : valeur réelle des passages (ou 'mixed') et commande de texte du Workspace. */
  function textStyle(desc, key) {
    desc.value = function (e, st) { return st && st[key] !== undefined ? st[key] : U.getAtPath(e, 'style.' + key); };
    desc.apply = function (e, v) { return { ok: true, textCommand: { op: 'style', key: key, value: v } }; };
    if (desc.type) desc.resetPaths = NO_RESET;   // Ctrl+Z ; la réinitialisation ne rétablirait que la zone, pas les passages
    return desc;
  }

  var BUILDERS = {
    chart: {
      colors: function (el) {
        var type = el.content.chartType;
        var isPie = PIE_TYPES.indexOf(type) !== -1, isScatter = type === 'scatter';
        var series = seriesOf(el), slices = slicesOf(el);
        var isHalf = O7().chartTypeOf(el) === 'halfDoughnut';
        var typeOptions = isPie ? [{ value: 'pie', label: 'Camembert' }, { value: 'doughnut', label: 'Anneau' }]
          : isScatter ? [{ value: 'scatter', label: 'Nuage de points' }] : CHART_TYPES;
        var groups = [{
          title: 'Type et palette',
          controls: [
            {
              type: 'select', label: 'Type de graphique', path: 'content.chartType', options: typeOptions, resetPaths: isPie ? NO_RESET : undefined,
              apply: function (e, v) { return O7().setChartType(e, v); },
              disabledWhen: isScatter ? function () { return 'Un nuage de points garde son type : ses points X / Y n\'ont pas la forme de séries datées.'; } : null,
              hint: isPie ? 'Camembert ↔ anneau (complet ou demi-anneau : réglage Forme). Les parts n\'ont pas la forme de séries : pour un autre type, insérez un nouveau graphique (ruban Insertion).'
                : isScatter ? null : 'Les séries restent les mêmes. Camembert, anneau et nuage de points : ruban Insertion.'
            },
            {
              type: 'palette', label: isPie ? 'Palette des parts' : 'Palette des séries',
              resetPaths: isPie ? NO_RESET : undefined,   // une part ajoutée depuis l'ouverture n'a pas d'état initial
              colorPaths: isPie ? slices.map(function (p) { return 'style.sliceStyles.' + p.sliceKey + '.color'; })
                : series.map(function (s) { return 'style.seriesStyles.' + s.seriesKey + '.color'; })
            }
          ]
        }];
        if (isPie) {
          groups.push({
            title: 'Couleurs des parts',
            controls: slices.map(function (p) {
              return { type: 'color', label: p.label || p.sliceKey, path: 'style.sliceStyles.' + p.sliceKey + '.color', swatchPath: 'style.sliceStyles.' + p.sliceKey + '.color', resetPaths: NO_RESET };
            })
          });
          var pieSet = function (prop) { return function (e, v) { return O7().setPieOption(e, prop, v); }; };
          groups.push({
            title: isHalf ? 'Forme du demi-anneau' : type === 'doughnut' ? 'Forme de l\'anneau' : 'Forme du camembert',
            controls: [
              // P6-15 : anneau complet ou demi-anneau (style.pie.arc) ; changement de forme par la même opération que la galerie
              type === 'doughnut' ? {
                type: 'select', label: 'Forme', path: 'style.pie.arc', defaultValue: 'full', resetPaths: NO_RESET,
                options: [{ value: 'full', label: 'Anneau complet' }, { value: 'half', label: 'Demi-anneau' }],
                apply: function (e, v) { return O7().setChartType(e, v === 'half' ? 'halfDoughnut' : 'doughnut'); }
              } : null,
              // demi-anneau : orientation fixe (demi-cercle supérieur) ; épaisseur = rayon non évidé, même champ holeRatio
              isHalf ? null : { type: 'number', label: 'Angle de départ', path: 'style.pie.startAngleDeg', unit: '°', min: 0, max: 359, step: 1, defaultValue: 0, apply: pieSet('startAngleDeg'), resetPaths: NO_RESET },
              isHalf ? {
                type: 'number', label: 'Épaisseur', path: 'style.pie.holeRatio', unit: '% du rayon', min: 10, max: 90, step: 5, defaultValue: 0.5,
                fromModel: function (v) { return round(100 - v * 100, 1); }, toModel: function (n) { return round(1 - n / 100, 4); }, apply: pieSet('holeRatio'), resetPaths: NO_RESET
              } : type === 'doughnut' ? {
                type: 'number', label: 'Trou central', path: 'style.pie.holeRatio', unit: '% du rayon', min: 10, max: 90, step: 5, defaultValue: 0.5,
                fromModel: function (v) { return round(v * 100, 1); }, toModel: function (n) { return round(n / 100, 4); }, apply: pieSet('holeRatio'), resetPaths: NO_RESET
              } : null,
              {
                type: 'select', label: 'Ordre des parts', path: 'style.pie.sort', defaultValue: 'none', apply: pieSet('sort'), resetPaths: NO_RESET,
                options: [{ value: 'none', label: 'Ordre des données' }, { value: 'desc', label: 'Décroissant' }, { value: 'asc', label: 'Croissant' }]
              }
            ].filter(Boolean)
          });
        }
        series.forEach(function (s) {
          var base = 'style.seriesStyles.' + s.seriesKey;
          var ss = seriesStyleOf(el, s.seriesKey);
          var eff = isScatter ? 'scatter' : (ss.chartType || type);
          var controls = [{ type: 'color', label: 'Couleur', path: base + '.color' }];
          var scatterSet = function (prop) { return function (e, v) { return O7().setScatterSeries(e, s.seriesKey, prop, v); }; };
          if (isScatter) {
            controls.push(
              { type: 'toggle', label: 'Afficher les points', path: base + '.showMarkers', defaultValue: true, apply: scatterSet('showMarkers'), resetPaths: NO_RESET },
              { type: 'number', label: 'Taille des points', path: base + '.markerSizePt', unit: 'pt', min: 1, max: 20, step: 0.5, defaultValue: 5, apply: scatterSet('markerSizePt'), resetPaths: NO_RESET },
              { type: 'toggle', label: 'Relier les points', path: base + '.showLine', defaultValue: false, apply: scatterSet('showLine'), resetPaths: NO_RESET }
            );
            if (ss.showLine) controls.push({ type: 'number', label: 'Épaisseur du trait', path: base + '.lineWidthPt', unit: 'pt', min: 0.5, max: 12, step: 0.5 });
          } else {
            if (eff === 'line' || eff === 'area') controls.push({ type: 'number', label: 'Épaisseur du trait', path: base + '.lineWidthPt', unit: 'pt', min: 0.5, max: 12, step: 0.5 });
            if (eff === 'line') controls.push({ type: 'toggle', label: 'Afficher les marqueurs', path: base + '.showMarkers', defaultValue: false });
            if (COMBINABLE.indexOf(type) !== -1) {
              controls.push(
                {
                  type: 'select', label: 'Type de la série', path: base + '.chartType', nullable: true, resetPaths: NO_RESET,
                  placeholder: 'Type principal (' + CHART_TYPES.filter(function (t) { return t.value === type; })[0].label.toLowerCase() + ')',
                  options: [{ value: 'column', label: 'Colonnes' }, { value: 'line', label: 'Courbe' }, { value: 'area', label: 'Aire' }],
                  apply: function (e, v) { return O7().setSeriesType(e, s.seriesKey, v); }
                },
              );
              // P10-12 : plus d'axe Y droit proposé aux nouveaux graphiques ; un graphique HISTORIQUE qui en possède déjà un garde ses affectations modifiables
              if (el.style.axisY2 && typeof el.style.axisY2 === 'object') controls.push({
                type: 'segmented', label: 'Axe des valeurs (graphique historique)', path: base + '.axis', defaultValue: 'primary', resetPaths: NO_RESET,
                options: [{ value: 'primary', label: 'Principal (gauche)' }, { value: 'secondary', label: 'Secondaire (droite)' }],
                apply: function (e, v) { return O7().setSeriesAxis(e, s.seriesKey, v); }
              });
            }
          }
          groups.push({ title: 'Série « ' + (s.label || s.seriesKey) + ' »', titlePath: 'content.series.@' + s.seriesKey + '.label', titleFormat: 'Série « %s »', swatchPath: base + '.color', controls: controls });
        });
        groups.push({
          title: 'Fond',
          controls: [
            { type: 'color', label: 'Fond du graphique', path: 'style.background', nullable: true, noneLabel: 'Transparent' }
          ]
        });
        groups.push({
          title: isPie ? 'Parts' : 'Séries',
          controls: [isPie || isScatter
            ? note('Ajouter, retirer ou modifier ' + (isPie ? 'des parts' : 'des points') + ' : ruban Accueil › Modifier les données (F2). Les données reliées restent en lecture seule.')
            : note('Ajouter ou supprimer une série : panneau Données, ruban Création de graphique › Séries, ou Modifier les données (F2). Une série reliée au DataLoader n\'est pas supprimable.')]
        });
        return { groups: groups };
      },
      texts: function (el) {
        var isPie = PIE_TYPES.indexOf(el.content.chartType) !== -1;
        var groups = [
          // P10-06 : « Titre » (texte, afficher), « Nom et description » retirés — le titre et la description se modifient
          // directement dans le graphique (double-clic), s'affichent depuis Format, se mettent en forme depuis Accueil ;
          // le nom de l'objet se renomme dans le volet de sélection (double-clic ou F2).
          {
            title: 'Police',
            controls: fontControls()
          },
          // P10-07 : ON/OFF et position de la légende = bouton Légende du ruban Format (doublon supprimé) ; noms des séries : double-clic sur le libellé
          isPie ? {
            title: 'Noms des parts (légende)',
            controls: slicesOf(el).map(function (p) {
              return { type: 'text', label: 'Part ' + p.sliceKey.replace(/^p/, ''), path: 'content.slices.@' + p.sliceKey + '.label', maxLength: 120, swatchPath: 'style.sliceStyles.' + p.sliceKey + '.color', resetPaths: NO_RESET };
            })
          } : {
            title: 'Noms des séries (légende)',
            controls: seriesOf(el).map(function (s) {
              return { type: 'text', label: 'Série ' + s.seriesKey.replace(/^s/, ''), path: 'content.series.@' + s.seriesKey + '.label', maxLength: 120, swatchPath: 'style.seriesStyles.' + s.seriesKey + '.color' };
            })
          }
        ];
        return { groups: groups };
      },
      axes: function (el, ctx) {
        var type = el.content.chartType;
        if (PIE_TYPES.indexOf(type) !== -1) {
          return { groups: [], notApplicable: 'Un camembert ou un anneau n\'a pas d\'axe : réglez les étiquettes avec le bouton Étiquettes du ruban Format.' };
        }
        var notCurrency = function (path) { return function (e) { return U.getAtPath(e, path + '.kind') === 'currency' ? null : 'Choisissez le format « Devise » pour activer ce réglage.'; }; };
        var isScatter = type === 'scatter';
        var xControls = [
          { type: 'toggle', label: 'Afficher l\'axe', path: 'style.axisX.show' },
          { type: 'text', label: 'Titre de l\'axe', path: 'style.axisX.title', nullable: true, maxLength: 80 }
        ];
        if (isScatter) {
          var xBound = function (which) {
            return { type: 'number', label: which === 'min' ? 'Minimum' : 'Maximum', path: 'style.axisX.' + which, nullable: true, placeholder: 'Auto', step: 'any', resetPaths: NO_RESET,
              apply: function (e, v) { return O7().setAxisXBound(e, which, v); } };
          };
          xControls.push(xBound('min'), xBound('max'),
            formatKindSelect('Format', 'style.axisX.format', NUMERIC_FORMATS.map(function (k) { return { value: k, label: FORMAT_LABELS[k] }; })),
            { type: 'select', label: 'Devise', path: 'style.axisX.format.currency', nullable: true, placeholder: 'Aucune', options: CURRENCIES.map(function (c) { return { value: c, label: c }; }), disabledWhen: notCurrency('style.axisX.format') });
        } else if (el.content.xKind === 'date') {
          // TASK 07 : le choix est désormais dessiné (dates « mois année » ou brutes AAAA-MM-JJ)
          xControls.push(formatKindSelect('Libellés', 'style.axisX.format',
            [{ value: 'date', label: 'Dates (mois année)' }, { value: 'text', label: 'Valeurs brutes (AAAA-MM-JJ)' }]));
        }
        var groups = [
          // P10-11 : les réglages de l'axe X (affichage, titre, libellés, limites, graduations) sont désormais dans le ruban › Axes
          { title: isScatter ? 'Axe X (valeurs)' : type === 'bar' ? 'Axe des catégories (vertical)' : 'Axe des catégories (X)',
            controls: [note('Les réglages de l\'axe X (affichage, titre, format, limites, graduations) sont dans le ruban : Création de graphique › Axes.')] },
          {
            // P10-12 : affichage, titre, limites, graduations et format des valeurs de l'axe Y sont désormais dans le ruban › Axes (onglet Axe Y)
            title: type === 'bar' ? 'Axe des valeurs (horizontal)' : 'Axe des valeurs (Y)',
            controls: [
              note('Les réglages de l\'axe Y (affichage, titre, limites, graduations, format des valeurs : nombre, pourcentage, devise, décimales) sont dans le ruban : Création de graphique › Axes.'),
              unitsNote(el, ctx)
            ]
          }
        ];
        if (COMBINABLE.indexOf(type) !== -1) {
          if (el.style.axisY2 && typeof el.style.axisY2 === 'object') {
            var y2 = function (prop) { return function (e, v) { return O7().setAxisY2(e, prop, v); }; };
            groups.push({
              title: 'Axe des valeurs secondaire (à droite)',
              controls: [
                { type: 'toggle', label: 'Afficher l\'axe', path: 'style.axisY2.show' },
                { type: 'text', label: 'Titre de l\'axe', path: 'style.axisY2.title', nullable: true, maxLength: 80 },
                { type: 'number', label: 'Minimum', path: 'style.axisY2.min', nullable: true, placeholder: 'Auto', step: 'any', apply: y2('min') },
                { type: 'number', label: 'Maximum', path: 'style.axisY2.max', nullable: true, placeholder: 'Auto', step: 'any', apply: y2('max') },
                formatKindSelect('Format', 'style.axisY2.format', NUMERIC_FORMATS.map(function (k) { return { value: k, label: FORMAT_LABELS[k] }; })),
                { type: 'select', label: 'Décimales', path: 'style.axisY2.format.decimals', numeric: true, options: [0, 1, 2, 3, 4].map(function (n) { return { value: n, label: String(n) }; }) },
                { type: 'select', label: 'Devise', path: 'style.axisY2.format.currency', nullable: true, placeholder: 'Aucune', options: CURRENCIES.map(function (c) { return { value: c, label: c }; }), disabledWhen: notCurrency('style.axisY2.format') },
                {
                  type: 'actions', label: 'Axe secondaire',
                  actions: [{ id: 'remove-y2', label: 'Supprimer l\'axe secondaire', apply: function (e) { return O7().removeAxisY2(e); },
                    disabledWhen: function (e) { return Object.keys(e.style.seriesStyles || {}).some(function (k) { return (e.style.seriesStyles[k] || {}).axis === 'secondary'; }) ? 'Des séries utilisent encore cet axe.' : null; } }]
                }
              ]
            });
          }
        }
        // P10-13 : section « Graduations et grille » retirée (doublon) : le quadrillage horizontal et vertical se règle dans le ruban
        // › Création de graphique › Quadrillage ; « Échelle logarithmique » n'était qu'une mention indisponible (aucune fonctionnalité).
        return { groups: groups };
      }
    },

    // Tableaux : aucune section ici. Le Workspace n'ouvre pour eux que le panneau Données (nom, description, liaisons) ;
    // toute la mise en forme est dans le ruban.

    text: {
      colors: function () {
        return {
          groups: [{
            title: 'Couleurs',
            hint: TEXT_SCOPE,
            controls: [
              textStyle({ type: 'color', label: 'Couleur du texte', path: 'style.color' }, 'color'),
              { type: 'color', label: 'Fond de la zone', path: 'style.background', nullable: true, noneLabel: 'Aucun' }
            ]
          }]
        };
      },
      texts: function (el) {
        var simple = isSimpleText(el);
        return {
          groups: [
            {
              title: 'Contenu',
              controls: [{
                type: 'text', label: 'Texte', path: 'content.text', multiline: true, rows: 4, maxLength: C.POC2.LIMITS.textChars,
                hint: 'Zone simple : chaque ligne devient un paragraphe.',
                // zone mise en forme : réécrire le texte brut effacerait styles et listes → modification sur la slide
                disabledWhen: function (e) { return isSimpleText(e) ? null : 'Zone mise en forme (styles par passage ou listes) : modifiez son texte directement sur la slide (double-clic) pour conserver la mise en forme.'; },
                resetPaths: simple ? undefined : NO_RESET
              }]
            },
            {
              title: 'Police et style',
              hint: TEXT_SCOPE,
              controls: [
                textStyle({ type: 'select', label: 'Police', path: 'style.fontFamily', options: FONT_FAMILIES.map(function (f) { return { value: f, label: f }; }), keepUnknown: true }, 'fontFamily'),
                textStyle({ type: 'number', label: 'Taille', path: 'style.fontSizePt', unit: 'pt', min: C.LIMITS.fontSizePtMin, max: C.LIMITS.fontSizePtMax, step: 0.5 }, 'fontSizePt'),
                {
                  type: 'styleToggles', label: 'Style', resetPaths: NO_RESET,
                  items: [['bold', 'Gras', 'G', 'b'], ['italic', 'Italique', 'I', 'i'], ['underline', 'Souligné', 'S', 'u']].map(function (x) {
                    return textStyle({ path: 'style.' + x[0], label: x[1], glyph: x[2], cls: x[3] }, x[0]);
                  })
                }
              ]
            },
            {
              title: 'Alignement du texte',
              controls: [
                {
                  type: 'segmented', label: 'Horizontal', path: 'style.align', iconOnly: true, resetPaths: NO_RESET,
                  options: [
                    { value: 'left', label: 'À gauche', icon: 'tx-left' }, { value: 'center', label: 'Centré', icon: 'tx-center' },
                    { value: 'right', label: 'À droite', icon: 'tx-right' }, { value: 'justify', label: 'Justifié', icon: 'tx-justify' }
                  ],
                  // même opération que le ruban : alignement de la zone, alignements par paragraphe retirés
                  value: function (e, st) { return st && st.align ? st.align : e.style.align; },
                  apply: function (e, v) { return { ok: true, textCommand: { op: 'setAlign', value: v } }; }
                },
                {
                  type: 'segmented', label: 'Vertical', path: 'style.verticalAlign', iconOnly: true,
                  options: [
                    { value: 'top', label: 'En haut', icon: 'va-top' }, { value: 'middle', label: 'Au milieu', icon: 'va-middle' },
                    { value: 'bottom', label: 'En bas', icon: 'va-bottom' }
                  ]
                }
              ]
            },
            identityGroup(el)
          ]
        };
      },
      axes: function () {
        return { groups: [], notApplicable: 'Une zone de texte n\'a ni axe ni format numérique.' };
      }
    },

    shape: {
      colors: function () {
        // une ligne n'a ni remplissage ni forme : ces réglages n'auraient aucun effet (jamais simulés)
        var isLine = function (e) { return U.shapes.isStroke(e) ? 'Une ligne ou un connecteur n\'a pas de remplissage.' : null; };
        return {
          groups: [{
            title: 'Forme',
            controls: [{
              type: 'select', label: 'Type de forme', path: 'content.shapeType', options: SHAPE_KINDS,
              apply: OPS.setShapeType,
              disabledWhen: function (e) { return isLine(e) ? 'Une ligne ne peut pas devenir une forme pleine.' : null; }
            }]
          }, {
            title: 'Remplissage et contour',
            controls: [
              { type: 'color', label: 'Remplissage', path: 'style.fill', nullable: true, noneLabel: 'Aucun', disabledWhen: isLine },
              {
                // TASK 07 : style.fillOpacity est produit par l'import et déjà dessiné ; absent = opaque
                type: 'number', label: 'Opacité du remplissage', path: 'style.fillOpacity', unit: '%', min: 0, max: 100, step: 5,
                defaultValue: 1, fromModel: function (v) { return round(v * 100, 1); }, toModel: function (n) { return round(n / 100, 4); },
                apply: OPS.setFillOpacity, resetPaths: ['style'],
                disabledWhen: function (e) { return isLine(e) || (!e.style.fill ? 'Choisissez d\'abord une couleur de remplissage.' : null); }
              },
              { type: 'color', label: 'Contour', path: 'style.stroke', nullable: true, noneLabel: 'Aucun', apply: OPS.setStroke },
              { type: 'number', label: 'Épaisseur du contour', path: 'style.strokeWidthPt', unit: 'pt', min: 0, max: 20, step: 0.5 }
            ]
          }]
        };
      },
      texts: function (el) {
        // T05.22 : le texte d'une forme se saisit sur la slide (double-clic, F2, Entrée) avec l'éditeur des zones de texte
        var how = U.shapes.isStroke(el) ? note('Une ligne ou un connecteur ne porte pas de texte.')
          : note('Double-cliquez sur la forme (ou F2) pour saisir ou modifier son texte. Police, taille, couleur et alignements : ruban Accueil.');
        return { groups: [identityGroup(el), { title: 'Texte dans la forme', controls: [how] }] };
      },
      axes: function () {
        return { groups: [], notApplicable: 'Une forme n\'a ni axe ni format numérique.' };
      }
    },

    image: {
      colors: function () {
        return { groups: [], notApplicable: 'Aucun réglage de couleur pour une image.' };
      },
      texts: function (el) {
        return {
          groups: [identityGroup(el), {
            title: 'Accessibilité',
            controls: [{ type: 'text', label: 'Texte alternatif', path: 'content.alt', maxLength: 200 }]
          }]
        };
      },
      axes: function () {
        return { groups: [], notApplicable: 'Une image n\'a ni axe ni format numérique.' };
      }
    }
  };

  /**
   * Sélecteur du type de format. La feuille `kind` est protégée par
   * utils.applyElementChange (UI_CONTRACTS § 7.3, prévue pour element.kind mais
   * appliquée à toute feuille de ce nom) : on écrit donc l'objet `format` complet,
   * chemin autorisé, en ne changeant que `kind`. Écart signalé dans le README.
   */
  function formatKindSelect(label, formatPath, options, extra) {
    var desc = { type: 'select', label: label, path: formatPath + '.kind', options: options, objectPath: formatPath, objectKey: 'kind' };
    if (extra) Object.keys(extra).forEach(function (k) { desc[k] = extra[k]; });
    return desc;
  }

  function boundValidator(which) {
    return function (value, el) {
      if (value === null) return null;
      var other = which === 'min' ? el.style.axisY.max : el.style.axisY.min;
      if (other === null || other === undefined) return null;
      if (which === 'min' && value >= other) return 'Le minimum doit être strictement inférieur au maximum (' + other + ').';
      if (which === 'max' && value <= other) return 'Le maximum doit être strictement supérieur au minimum (' + other + ').';
      return null;
    };
  }

  /** Information : unités des séries reliées (un seul axe Y par graphique — contrat § 5.5). */
  function unitsNote(el, ctx) {
    var units = {};
    (el.bindings || []).forEach(function (b) {
      var s = b.seriesId && ctx.seriesById ? ctx.seriesById[b.seriesId] : null;
      if (s && s.metadata && s.metadata.unit) units[s.metadata.unit] = true;
    });
    var list = Object.keys(units).map(function (u) { return C.UNIT_LABELS[u] || u; });
    if (!list.length) return note('Unité des données : ' + M.missingValue.toLowerCase() + ' (aucune série reliée résolue).');
    if (list.length === 1) return note('Unité des séries reliées : ' + list[0] + '.');
    return note('Unités hétérogènes (' + list.join(', ') + ') : un graphique n\'a qu\'un seul axe des valeurs.', 'warning');
  }

  /** Clé de structure : un changement reconstruit les contrôles ; sinon simple synchronisation. */
  function structureKey(ctx, sectionId) {
    var el = ctx.element;
    var c = el.content || {};
    var units = (el.bindings || []).map(function (b) {
      var s = b.seriesId && ctx.seriesById ? ctx.seriesById[b.seriesId] : null;
      return s && s.metadata ? s.metadata.unit : '-';
    });
    return [
      el.elementId, el.kind, sectionId, c.chartType || '', c.xKind || '',
      seriesOf(el).map(function (s) {
        var ss = (el.style && el.style.seriesStyles || {})[s.seriesKey] || {};
        return s.seriesKey + ':' + (ss.chartType || '') + ':' + (ss.axis || '') + ':' + (ss.showLine ? 'l' : '');
      }).join(','),
      slicesOf(el).map(function (p) { return p.sliceKey; }).join(','),   // TASK 07
      el.style && el.style.axisY2 ? 'y2' : '',
      el.style && el.style.pie && el.style.pie.arc === 'half' ? 'demi' : '',   // P6-15 : épaisseur au lieu de l'angle
      el.kind === 'text' ? (isSimpleText(el) ? 'simple' : 'riche') : '',   // étape 5
      columnsOf(el).map(function (col) { return col.columnKey; }).join(','),
      units.join(','), ctx.readOnly ? 'ro' : 'rw'
    ].join('|');
  }

  /* =============================================================================
     FABRIQUE
     ========================================================================== */

  /**
   * @param {HTMLElement} container
   * @param {PanelProps}  props  { context, chrome, onClose, onChange, onReset } — § 9.2
   * @returns {{update:function(Object):void, destroy:function():void}}
   */
  function createCustomizePanel(container, props) {
    if (!container || container.nodeType !== 1) {
      throw new Error('[DeckMaker:panels] createCustomizePanel : conteneur DOM invalide.');
    }
    instanceSeq += 1;
    var uid = 'dm-panel-cz' + instanceSeq;
    var fieldSeq = 0;

    var state = {
      props: { context: null, chrome: 'none', onClose: null, onChange: null, onReset: null, onReplace: null, textOps: null },
      section: 'colors',
      key: null,
      elementId: null,
      controls: [],
      confirmReset: false,
      status: null,          // { tone, text } message de section (réinitialisation…)
      destroyed: false
    };
    mergeProps(props);

    var root = h('section', { className: 'dm-panel-root dm-panel-customize', 'aria-label': 'Panneau Personnaliser', 'data-dm-panel': 'customize' });
    var topbar = h('div', { className: 'dm-panel-topbar' }, [
      h('span', { className: 'dm-panel-topbar__title' }, [icon('palette'), 'Personnaliser']),
      h('button', {
        type: 'button', className: 'dm-ui-btn dm-ui-btn--ghost dm-ui-btn--icon dm-ui-btn--sm dm-panel-topbar__close',
        'data-dm-action': 'close', 'aria-label': 'Fermer le panneau', title: 'Fermer le panneau (Échap)'
      }, icon('close'))
    ]);
    var live = h('p', { className: 'dm-ui-sr-only', 'aria-live': 'polite' });
    var identSlot = h('div', { className: 'dm-panel-customize__ident' });
    var tablist = h('div', { className: 'dm-panel-tabs', role: 'tablist', 'aria-label': 'Catégories de personnalisation' });
    SECTIONS.forEach(function (s) {
      append(tablist, h('button', {
        type: 'button', role: 'tab', className: 'dm-panel-tab', id: uid + '-tab-' + s.id,
        'aria-controls': uid + '-tabpanel', 'data-dm-section': s.id, title: s.title
      }, [icon(s.icon), h('span', { className: 'dm-panel-tab__label', text: s.tab })]));
    });
    var scroller = h('div', {
      className: 'dm-panel-scroll dm-ui-scroll', role: 'tabpanel', id: uid + '-tabpanel', tabindex: '-1'
    });
    var footer = h('div', { className: 'dm-panel-section-footer' });
    append(root, [topbar, live, identSlot, tablist, scroller, footer]);
    container.appendChild(root);

    var onClick = guard(function (ev) {
      var tab = ev.target.closest('[data-dm-section]');
      if (tab && tablist.contains(tab)) { selectSection(tab.getAttribute('data-dm-section'), false); return; }
      var target = ev.target.closest('[data-dm-action]');
      if (!target || !root.contains(target)) return;
      var action = target.getAttribute('data-dm-action');
      if (action === 'close') requestClose();
      else if (action === 'reset-ask') { state.confirmReset = true; state.status = null; renderFooter(true); }
      else if (action === 'reset-cancel') { state.confirmReset = false; renderFooter(false, true); }
      else if (action === 'reset-confirm') doReset();
    });
    var onKeydown = guard(function (ev) {
      if (ev.target.getAttribute && ev.target.getAttribute('role') === 'tab') {
        var idx = SECTIONS.map(function (s) { return s.id; }).indexOf(state.section);
        var next = null;
        if (ev.key === 'ArrowRight') next = (idx + 1) % SECTIONS.length;
        else if (ev.key === 'ArrowLeft') next = (idx - 1 + SECTIONS.length) % SECTIONS.length;
        else if (ev.key === 'Home') next = 0;
        else if (ev.key === 'End') next = SECTIONS.length - 1;
        if (next !== null) { ev.preventDefault(); selectSection(SECTIONS[next].id, true); return; }
      }
      if (ev.key === 'Escape') {
        if (state.confirmReset) { ev.stopPropagation(); state.confirmReset = false; renderFooter(false, true); return; }
        if (typeof state.props.onClose === 'function') { ev.stopPropagation(); requestClose(); }
      }
    });
    root.addEventListener('click', onClick);
    root.addEventListener('keydown', onKeydown);

    render();

    return {
      update: function (partialProps) {
        if (state.destroyed) {
          if (window.console) window.console.warn('[DeckMaker:panels] update() appelé après destroy() — ignoré.');
          return;
        }
        try { mergeProps(partialProps); render(); } catch (e) { fatal(e); }
      },
      destroy: function () {
        if (state.destroyed) return;
        state.destroyed = true;
        state.controls.forEach(function (c) { if (c.dispose) c.dispose(); });
        root.removeEventListener('click', onClick);
        root.removeEventListener('keydown', onKeydown);
        if (root.parentNode) root.parentNode.removeChild(root);
      }
    };

    /* --- Cycle de rendu ------------------------------------------------------- */

    function mergeProps(partial) {
      if (!partial || typeof partial !== 'object') return;
      Object.keys(partial).forEach(function (k) {
        if (Object.prototype.hasOwnProperty.call(state.props, k)) state.props[k] = partial[k];
      });
      if (state.props.chrome !== 'standalone') state.props.chrome = 'none';
    }
    function guard(fn) { return function (ev) { try { fn(ev); } catch (e) { fatal(e); } }; }
    function fatal(e) {
      U.reportError(MODULE, { code: C.ERROR_CODES.UNKNOWN, message: M.unexpectedError, details: { component: 'customize-panel', error: String(e && e.message || e) } });
      state.status = { tone: 'danger', text: M.unexpectedError };
      try { renderFooter(false); } catch (ignored) { /* déjà journalisé */ }
    }
    function requestClose() { if (typeof state.props.onClose === 'function') state.props.onClose(); }
    function ctx() { var c = state.props.context; return c && c.element ? c : null; }

    function selectSection(id, focusTab) {
      if (SECTIONS.map(function (s) { return s.id; }).indexOf(id) === -1) return;
      if (state.section !== id) {
        state.section = id;
        state.confirmReset = false;
        state.status = null;
        render();
        scroller.scrollTop = 0;
      }
      if (focusTab) document.getElementById(uid + '-tab-' + id).focus();
    }

    function render() {
      var c = ctx();
      topbar.hidden = state.props.chrome !== 'standalone';
      var newId = c ? c.element.elementId : null;
      if (newId !== state.elementId) {
        state.elementId = newId;
        state.confirmReset = false;
        state.status = null;
        live.textContent = c ? 'Personnalisation de l\'élément ' + (c.element.name || KIND_LABELS[c.element.kind]) + '.' : 'Aucun élément sélectionné.';
      }
      root.setAttribute('data-dm-element-id', newId || '');
      renderTabs(c);
      renderIdent(c);
      if (!c) {
        disposeControls();
        state.key = null;
        scroller.textContent = '';
        append(scroller, emptyState('cursor', 'Aucun élément sélectionné',
          'Sélectionnez un graphique, un tableau ou un texte dans la slide pour personnaliser son apparence.'));
        footer.hidden = true;
        return;
      }
      var key = structureKey(c, state.section);
      if (key === state.key) {
        syncControls(c.element);
      } else {
        var sameElement = state.key && state.key.split('|')[0] === c.element.elementId && state.key.split('|')[2] === state.section;
        var keepScroll = sameElement ? scroller.scrollTop : 0;
        var focusKey = focusedKey();
        buildControls(c);
        state.key = key;
        syncControls(c.element);
        scroller.scrollTop = keepScroll;
        restoreFocus(focusKey);
      }
      renderFooter(false);
    }

    function renderTabs(c) {
      Array.prototype.forEach.call(tablist.querySelectorAll('[role="tab"]'), function (tab) {
        var id = tab.getAttribute('data-dm-section');
        var selected = id === state.section;
        tab.setAttribute('aria-selected', selected ? 'true' : 'false');
        tab.setAttribute('tabindex', selected ? '0' : '-1');
        var na = c && buildSection(id, c).notApplicable;
        tab.classList.toggle('dm-panel-tab--na', !!na);
        tab.setAttribute('title', SECTIONS.filter(function (s) { return s.id === id; })[0].title + (na ? ' — non applicable à cet élément' : ''));
      });
      scroller.setAttribute('aria-labelledby', uid + '-tab-' + state.section);
    }

    function renderIdent(c) {
      identSlot.textContent = '';
      if (!c) return;
      var el = c.element;
      append(identSlot, h('div', { className: 'dm-panel-ident dm-panel-ident--compact' }, [
        h('span', { className: 'dm-panel-kind dm-panel-kind--' + el.kind, title: KIND_LABELS[el.kind] }, [icon(el.kind), KIND_LABELS[el.kind] || el.kind]),
        h('div', { className: 'dm-panel-ident__compact-text' }, [
          h('p', { className: 'dm-panel-ident__name dm-panel-ident__name--compact', title: el.name || '', text: el.name || (KIND_LABELS[el.kind] + ' sans nom') }),
          h('p', { className: 'dm-panel-ident__pos' }, [
            'Slide ' + c.slideNumber, h('span', { className: 'dm-panel-sep', 'aria-hidden': 'true', text: '·' }),
            'Élément n° ' + c.elementNumber, h('span', { className: 'dm-panel-sep', 'aria-hidden': 'true', text: '·' }),
            h('code', { className: 'dm-panel-code', text: el.elementId })
          ])
        ]),
        el.locked ? h('span', { className: 'dm-panel-lockbadge', title: 'Élément verrouillé' }, [icon('lock', 'dm-panel-icon--xs'), 'Verrouillé']) : null,
        c.readOnly ? h('span', { className: 'dm-ui-badge dm-ui-badge--unavailable', text: 'Lecture seule' }) : null
      ]));
    }

    function renderFooter(focusConfirm, focusAsk) {
      var c = ctx();
      footer.textContent = '';
      var section = SECTIONS.filter(function (s) { return s.id === state.section; })[0];
      var paths = c ? sectionPaths() : [];
      footer.hidden = !c || (!paths.length && !state.status);
      if (footer.hidden) return;
      if (state.status) {
        append(footer, h('p', { className: 'dm-panel-section-footer__status dm-panel-section-footer__status--' + state.status.tone, role: 'status' }, [
          icon(state.status.tone === 'success' ? 'check' : state.status.tone === 'danger' ? 'warning' : 'info', 'dm-panel-icon--xs'),
          state.status.text
        ]));
      }
      if (!paths.length) return;
      if (state.confirmReset) {
        var confirmBtn = h('button', { type: 'button', className: 'dm-ui-btn dm-ui-btn--sm dm-ui-btn--danger', 'data-dm-action': 'reset-confirm' }, 'Réinitialiser');
        append(footer, h('div', { className: 'dm-panel-confirm', role: 'group', 'aria-label': 'Confirmer la réinitialisation' }, [
          h('p', { className: 'dm-panel-confirm__text' }, [
            'Rétablir les valeurs initiales de « ', h('strong', { text: section.title }), ' » pour cet élément ?'
          ]),
          h('div', { className: 'dm-panel-confirm__actions' }, [
            h('button', { type: 'button', className: 'dm-ui-btn dm-ui-btn--sm', 'data-dm-action': 'reset-cancel' }, 'Annuler'),
            confirmBtn
          ])
        ]));
        if (focusConfirm) confirmBtn.focus();
      } else {
        var ask = h('button', {
          type: 'button', className: 'dm-ui-btn dm-ui-btn--sm dm-ui-btn--ghost dm-panel-section-footer__reset',
          'data-dm-action': 'reset-ask', disabled: c.readOnly ? true : null,
          title: 'Restaurer les valeurs d\'origine de cette section'
        }, [icon('reset'), 'Réinitialiser la section']);
        append(footer, ask);
        if (focusAsk) ask.focus();
      }
    }

    function sectionPaths() {
      var seen = {};
      var paths = [];
      state.controls.forEach(function (ctl) {
        (ctl.paths || []).forEach(function (p) {
          if (!seen[p]) { seen[p] = true; paths.push(p); }
        });
      });
      return paths;
    }

    function doReset() {
      var c = ctx();
      if (!c) return;
      var paths = sectionPaths();
      state.confirmReset = false;
      if (typeof state.props.onReset !== 'function') {
        state.status = { tone: 'danger', text: 'Aucun hôte connecté : réinitialisation non appliquée.' };
        renderFooter(false);
        return;
      }
      var res = state.props.onReset({ elementId: c.element.elementId, paths: paths });
      if (res && res.ok === false) {
        state.status = { tone: 'danger', text: (res.error && res.error.message) || M.unexpectedError };
      } else {
        state.controls.forEach(function (ctl) { ctl.clearError(); });
        state.status = { tone: 'success', text: 'Section « ' + SECTIONS.filter(function (s) { return s.id === state.section; })[0].title + ' » réinitialisée.' };
        var cc = ctx();
        if (cc) syncControls(cc.element);
      }
      renderFooter(false, true);
    }

    /* --- Construction des contrôles -------------------------------------------- */

    function disposeControls() {
      state.controls.forEach(function (c) { if (c.dispose) c.dispose(); });
      state.controls = [];
    }

    function buildControls(c) {
      disposeControls();
      scroller.textContent = '';
      var section = SECTIONS.filter(function (s) { return s.id === state.section; })[0];
      var spec = buildSection(state.section, c);
      append(scroller, h('h2', { className: 'dm-panel-section-title' }, [icon(section.icon), section.title]));
      if (spec.notApplicable) {
        append(scroller, h('div', { className: 'dm-panel-empty dm-panel-empty--inline' }, [
          h('span', { className: 'dm-panel-empty__icon' }, icon('info')),
          h('p', { className: 'dm-panel-empty__title', text: 'Non applicable' }),
          h('p', { className: 'dm-panel-empty__text', text: spec.notApplicable })
        ]));
        return;
      }
      spec.groups.forEach(function (g) {
        var body = h('div', { className: 'dm-panel-group__body' + (g.grid ? ' dm-panel-group__body--grid' : '') });
        var titleNodes = [];
        if (g.swatchPath) {
          var sw = h('span', { className: 'dm-panel-swatch dm-panel-swatch--lg', 'aria-hidden': 'true' });
          titleNodes.push(sw);
          state.controls.push({ paths: [], sync: function (el) { sw.style.background = U.getAtPath(el, g.swatchPath) || 'transparent'; }, clearError: noop });
        }
        var titleSpan = h('span', { text: g.title });
        titleNodes.push(titleSpan);
        if (g.titlePath) {
          // Titre dépendant du modèle (nom de série / en-tête) : synchronisé sans reconstruction.
          state.controls.push({ paths: [], clearError: noop, sync: function (el) {
            var v = U.getAtPath(el, g.titlePath);
            titleSpan.textContent = g.titleFormat.replace('%s', v === null || v === undefined ? '' : String(v));
          } });
        }
        var group = h('fieldset', { className: 'dm-panel-group' }, [
          h('legend', { className: 'dm-panel-group__title' }, titleNodes),
          g.hint ? h('p', { className: 'dm-panel-group__hint', text: g.hint }) : null,
          body
        ]);
        g.controls.forEach(function (desc) {
          var ctl = makeControl(desc);
          state.controls.push(ctl);
          append(body, ctl.node);
        });
        append(scroller, group);
      });
    }

    function syncControls(el) {
      var readOnly = !!(ctx() && ctx().readOnly);
      state.controls.forEach(function (ctl) { ctl.sync(el, readOnly); });
    }

    function focusedKey() {
      var a = document.activeElement;
      return a && root.contains(a) ? a.getAttribute('data-dm-focus-key') : null;
    }
    function restoreFocus(key) {
      if (!key) return;
      var node = scroller.querySelector('[data-dm-focus-key="' + key.replace(/["\\]/g, '\\$&') + '"]');
      if (node && !node.disabled) node.focus();
    }

    /* --- Écriture vers l'hôte ---------------------------------------------------- */

    /** Envoie une modification ; renvoie true si l'hôte l'a acceptée. */
    /**
     * TASK 07 : résultat d'une opération (element-ops.js / OPS) → hôte. { path, value } passe par onChange ;
     * { replace } (les liaisons changent : fusion de cellules, type de graphique) par onReplace ; { ok:false } : message.
     */
    function commitResult(ctl, r) {
      if (!r || !r.ok) { ctl.setError((r && r.message) || M.unexpectedError); return false; }
      if (r.textCommand) return commitText(ctl, r.textCommand);
      if (!r.replace) return commit(ctl, r.path, r.value);
      var c = ctx();
      if (!c || c.readOnly) return false;
      if (typeof state.props.onReplace !== 'function') { ctl.setError('Aucun hôte connecté : modification non appliquée.'); return false; }
      state.status = null;
      var res = state.props.onReplace({ elementId: c.element.elementId, element: r.replace });
      if (res && res.ok === false) { ctl.setError((res.error && res.error.message) || M.unexpectedError); return false; }
      ctl.clearError();
      return true;
    }

    /**
     * Étape 5 : modification de texte (style de toute la zone ou de la sélection en cours d'édition, alignement)
     * confiée au Workspace, qui applique les opérations de texte du ruban (text-model.js) : un seul moteur.
     */
    function commitText(ctl, cmd) {
      var c = ctx();
      if (!c || c.readOnly) return false;
      var t = state.props.textOps;
      if (!t || typeof t.command !== 'function') { ctl.setError('Aucun hôte connecté : modification non appliquée.'); return false; }
      state.status = null;
      var res = t.command({ elementId: c.element.elementId, op: cmd.op, key: cmd.key, value: cmd.value });
      if (res && res.ok === false) { ctl.setError((res.error && res.error.message) || M.unexpectedError); return false; }
      ctl.clearError();
      return true;
    }
    /** Valeur affichée : desc.value(élément, état du texte) si fourni (état réel des passages), sinon le chemin. */
    function modelValue(desc, el) {
      if (typeof desc.value !== 'function') return U.getAtPath(el, desc.path);
      var t = state.props.textOps;
      return desc.value(el, t && typeof t.state === 'function' ? t.state(el) : null);
    }

    function commit(ctl, path, value) {
      var c = ctx();
      if (!c || c.readOnly) return false;
      if (typeof state.props.onChange !== 'function') {
        ctl.setError('Aucun hôte connecté : modification non appliquée.');
        return false;
      }
      state.status = null;
      var res = state.props.onChange({ elementId: c.element.elementId, path: path, value: value });
      if (res && res.ok === false) {
        ctl.setError((res.error && res.error.message) || M.unexpectedError);
        return false;
      }
      ctl.clearError();
      return true;
    }


    /* --- Fabrique de contrôles ------------------------------------------------- */

    function nextId() { fieldSeq += 1; return uid + '-f' + fieldSeq; }

    /** Ossature commune d'un champ : libellé, zone de contrôle, aide, erreur. */
    function field(desc, inputId, controlNodes, opts) {
      var o = opts || {};
      var errId = inputId + '-err';
      var err = h('p', { className: 'dm-ui-field-error dm-panel-field__error', id: errId, role: 'alert', hidden: true });
      var reason = h('p', { className: 'dm-panel-field__reason', hidden: true });
      var warn = h('p', { className: 'dm-panel-field__warn', hidden: true });
      // TASK 07 : réglage enregistré mais pas (ou pas entièrement) dessiné sur la slide — dit explicitement
      var pending = desc.pending ? h('p', { className: 'dm-panel-field__pending' }, [
        h('span', { className: 'dm-ui-badge dm-ui-badge--unavailable', text: 'Pas encore affiché' }), ' ', desc.pending
      ]) : null;
      var label = o.labelTag === 'span'
        ? h('span', { className: 'dm-panel-field__label', id: inputId + '-label' }, labelNodes(desc))
        : h('label', { className: 'dm-panel-field__label', 'for': inputId, id: inputId + '-label' }, labelNodes(desc));
      var node = h('div', {
        className: 'dm-panel-field' + (o.inline ? ' dm-panel-field--inline' : '') + (desc.compact ? ' dm-panel-field--compact' : ''),
        'data-dm-path': desc.path || null
      }, [
        label,
        h('div', { className: 'dm-panel-field__control' }, controlNodes),
        desc.hint ? h('p', { className: 'dm-panel-field__hint', text: desc.hint }) : null,
        pending,
        reason,
        warn,
        err
      ]);
      return {
        node: node, errId: errId,
        setWarn: function (text) { warn.textContent = text || ''; warn.hidden = !text; },
        showError: function (msg, inputs) {
          err.textContent = msg; err.hidden = false;
          inputs.forEach(function (i) { i.setAttribute('aria-invalid', 'true'); i.setAttribute('aria-describedby', errId); });
        },
        hideError: function (inputs) {
          err.textContent = ''; err.hidden = true;
          inputs.forEach(function (i) { i.removeAttribute('aria-invalid'); i.removeAttribute('aria-describedby'); });
        },
        setReason: function (text) { reason.textContent = text || ''; reason.hidden = !text; node.classList.toggle('dm-panel-field--disabled', !!text); }
      };
    }

    function labelNodes(desc) {
      var nodes = [];
      if (desc.swatchPath) {
        var sw = h('span', { className: 'dm-panel-swatch', 'aria-hidden': 'true', 'data-dm-swatch': desc.swatchPath });
        nodes.push(sw);
      }
      nodes.push(desc.label);
      return nodes;
    }

    /**
     * Contrôle générique : { node, paths, sync(el, readOnly), setError(msg), clearError(), dispose? }.
     * `hasError` bloque la resynchronisation pour conserver la saisie à corriger.
     */
    function makeControl(desc) {
      switch (desc.type) {
        case 'color': return colorControl(desc);
        case 'text': return textControl(desc);
        case 'number': return numberControl(desc);
        case 'select': return selectControl(desc);
        case 'toggle': return toggleControl(desc);
        case 'segmented': return segmentedControl(desc);
        case 'styleToggles': return styleTogglesControl(desc);
        case 'palette': return paletteControl(desc);
        case 'align': return alignControl(desc);
        case 'unavailable': return unavailableControl(desc);
        case 'note': return noteControl(desc);
        case 'actions': return actionsControl(desc);
        default: throw new Error('[DeckMaker:panels] type de contrôle inconnu : ' + desc.type);
      }
    }

    function baseCtl(desc, f, inputs) {
      var ctl = {
        node: f.node,
        // resetPaths : chemins restaurés par « Réinitialiser la section » quand la propriété peut être
        // absente de l'état initial (ex. fillOpacity d'une forme créée dans l'atelier → tout le style)
        paths: desc.resetPaths || (desc.path ? [desc.path] : []),
        hasError: false,
        setError: function (msg) { ctl.hasError = true; f.showError(msg, inputs); },
        clearError: function () { ctl.hasError = false; f.hideError(inputs); },
        applyDisabled: function (el, readOnly) {
          var reason = readOnly ? 'Élément en lecture seule.' : (desc.disabledWhen ? desc.disabledWhen(el) : null);
          inputs.forEach(function (i) { i.disabled = !!reason; });
          f.setReason(readOnly ? null : reason);
          f.setWarn(desc.warnWhen ? desc.warnWhen(el) : null);
          return !!reason;
        }
      };
      return ctl;
    }

    /**
     * Écrit une valeur : par l'opération du descripteur (desc.apply → OPS, qui choisit le chemin et
     * contrôle la valeur), sinon directement au chemin du descripteur.
     */
    function commitValue(ctl, desc, value) {
      var c = ctx();
      if (!c) return false;
      if (typeof desc.apply === 'function') return commitResult(ctl, desc.apply(c.element, value));
      return commit(ctl, desc.path, value);
    }

    function swatchSync(el) {
      Array.prototype.forEach.call(scroller.querySelectorAll('[data-dm-swatch]'), function (sw) {
        sw.style.background = U.getAtPath(el, sw.getAttribute('data-dm-swatch')) || 'transparent';
      });
    }

    function colorControl(desc) {
      var id = nextId();
      var P = DM.workspace.colorPalette, palette = null;
      var family = /(?:stroke|border)/i.test(desc.path) ? 'border' : /(?:background|fill)/i.test(desc.path) ? 'fill' : 'text';
      var picker = h('button', { type: 'button', className: 'dm-panel-color__picker', id: id, 'data-dm-focus-key': desc.path + '#picker', 'aria-label': desc.label + ' — palette Trame', 'aria-haspopup': 'dialog' });
      var hex = h('input', {
        type: 'text', className: 'dm-ui-input dm-panel-color__hex', maxlength: '7', spellcheck: 'false', autocomplete: 'off',
        'data-dm-focus-key': desc.path + '#hex', 'aria-label': desc.label + ' — code hexadécimal', placeholder: '#RRGGBB'
      });
      var none = null;
      var noneWrap = null;
      if (desc.nullable) {
        none = h('input', { type: 'checkbox', className: 'dm-panel-check__input', 'data-dm-focus-key': desc.path + '#none' });
        noneWrap = h('label', { className: 'dm-panel-check' }, [none, h('span', { text: desc.noneLabel || 'Aucun' })]);
      }
      var inputs = [picker, hex].concat(none ? [none] : []);
      var f = field(desc, id, [h('div', { className: 'dm-panel-color' }, [picker, hex, noneWrap])]);
      var ctl = baseCtl(desc, f, inputs);
      var lastColor = '#FFFFFF';
      function send(value) {
        if (value !== null) P.remember(family, value);
        commitValue(ctl, desc, value);
      }
      picker.addEventListener('click', guard(function () {
        var c = ctx();
        if (!c || picker.disabled) return;
        palette = P.open({ anchor: picker, container: root, family: family, title: desc.label,
          current: modelValue(desc, c.element), none: desc.nullable ? { label: desc.noneLabel || 'Aucun' } : null,
          onPick: send });
      }));
      hex.addEventListener('input', guard(function () { if (ctl.hasError) ctl.clearError(); }));
      hex.addEventListener('change', guard(function () {
        var v = upperHex(hex.value);
        if (!v) { ctl.setError('Couleur attendue au format #RRGGBB.'); return; }
        hex.value = v;
        send(v);
      }));
      if (none) {
        none.addEventListener('change', guard(function () { send(none.checked ? null : lastColor); }));
      }
      ctl.sync = function (el, readOnly) {
        var disabled = ctl.applyDisabled(el, readOnly);
        if (ctl.hasError) return;
        var v = modelValue(desc, el);
        var mixed = v === 'mixed';
        if (mixed) v = null;
        var isNull = v === null || v === undefined;
        if (!isNull) lastColor = v;
        if (document.activeElement !== hex) hex.value = isNull ? '' : v;
        picker.style.background = isNull ? 'transparent' : v;
        if (mixed) { if (none) none.checked = false; picker.disabled = !!disabled; hex.disabled = !!disabled; hex.placeholder = 'Plusieurs couleurs'; swatchSync(el); return; }
        if (none) none.checked = isNull;
        if (isNull) { picker.disabled = !!disabled; hex.disabled = true; hex.placeholder = desc.noneLabel || 'Aucun'; }
        else if (!disabled) { picker.disabled = false; hex.disabled = false; hex.placeholder = '#RRGGBB'; }
        swatchSync(el);
      };
      ctl.dispose = function () { if (palette && palette.node.isConnected) palette.close(false); };
      return ctl;
    }

    function textControl(desc) {
      var id = nextId();
      var input = desc.multiline
        ? h('textarea', { className: 'dm-ui-textarea dm-panel-textarea', id: id, rows: String(desc.rows || 2), maxlength: desc.maxLength ? String(desc.maxLength) : null, 'data-dm-focus-key': desc.path })
        : h('input', { type: 'text', className: 'dm-ui-input', id: id, maxlength: desc.maxLength ? String(desc.maxLength) : null, 'data-dm-focus-key': desc.path, autocomplete: 'off', placeholder: desc.nullable ? M.missingValue : null });
      var f = field(desc, id, [input]);
      var ctl = baseCtl(desc, f, [input]);
      input.addEventListener('input', guard(function () { if (ctl.hasError) ctl.clearError(); }));
      input.addEventListener('change', guard(function () {
        var raw = input.value;
        var value = desc.nullable && raw.trim() === '' ? null : (desc.multiline ? raw : raw.trim());
        commit(ctl, desc.path, value);
      }));
      if (!desc.multiline) {
        input.addEventListener('keydown', guard(function (ev) {
          if (ev.key === 'Enter') { ev.preventDefault(); input.blur(); }
        }));
      }
      ctl.sync = function (el, readOnly) {
        ctl.applyDisabled(el, readOnly);
        if (ctl.hasError || document.activeElement === input) return;
        var v = modelValue(desc, el);
        input.value = v === null || v === undefined ? '' : String(v);
        swatchSync(el);
      };
      return ctl;
    }

    function numberControl(desc) {
      var id = nextId();
      var input = h('input', {
        type: 'number', className: 'dm-ui-input dm-panel-number__input', id: id, inputmode: 'decimal',
        min: desc.min !== undefined ? String(desc.min) : null, max: desc.max !== undefined ? String(desc.max) : null,
        step: desc.step !== undefined ? String(desc.step) : 'any', placeholder: desc.placeholder || null,
        'data-dm-focus-key': desc.path
      });
      var wrap = h('div', { className: 'dm-panel-number' }, [input, desc.unit ? h('span', { className: 'dm-panel-number__unit', text: desc.unit }) : null]);
      var f = field(desc, id, [wrap]);
      var ctl = baseCtl(desc, f, [input]);
      input.addEventListener('input', guard(function () { if (ctl.hasError) ctl.clearError(); }));
      input.addEventListener('keydown', guard(function (ev) { if (ev.key === 'Enter') { ev.preventDefault(); input.blur(); } }));
      input.addEventListener('change', guard(function () {
        var c = ctx();
        if (!c) return;
        if (input.validity && input.validity.badInput) { ctl.setError('Nombre invalide.'); return; }
        var raw = input.value.trim();
        if (raw === '') {
          if (desc.nullable) { commitValue(ctl, desc, null); return; }
          ctl.setError('Valeur requise.');
          return;
        }
        var n = Number(raw);
        if (!isFinite(n)) { ctl.setError('Nombre invalide.'); return; }
        if (desc.min !== undefined && n < desc.min) { ctl.setError('Valeur minimale : ' + desc.min + (desc.unit ? ' ' + desc.unit : '') + '.'); return; }
        if (desc.max !== undefined && n > desc.max) { ctl.setError('Valeur maximale : ' + desc.max + (desc.unit ? ' ' + desc.unit : '') + '.'); return; }
        var value = desc.toModel ? desc.toModel(n) : n;
        if (desc.validate) {
          var msg = desc.validate(value, c.element);
          if (msg) { ctl.setError(msg); return; }
        }
        commitValue(ctl, desc, value);
      }));
      ctl.sync = function (el, readOnly) {
        ctl.applyDisabled(el, readOnly);
        if (ctl.hasError || document.activeElement === input) return;
        var v = modelValue(desc, el);
        if (v === undefined && desc.defaultValue !== undefined) v = desc.defaultValue;   // propriété absente = valeur implicite du rendu
        input.placeholder = v === 'mixed' ? 'Plusieurs valeurs' : (desc.placeholder || '');
        if (v === 'mixed') v = null;
        input.value = v === null || v === undefined ? '' : String(desc.fromModel ? desc.fromModel(v) : v);
      };
      return ctl;
    }

    /** Boutons d'opérations : chacune passe par desc.actions[i].apply(élément) → OPS. */
    function actionsControl(desc) {
      var id = nextId();
      var buttons = desc.actions.map(function (a) {
        return h('button', { type: 'button', className: 'dm-ui-btn dm-ui-btn--sm', 'data-dm-op': a.id, title: a.title || a.label, 'data-dm-focus-key': 'op=' + a.id }, a.label);
      });
      var f = field(desc, id, [h('div', { className: 'dm-panel-actions', role: 'group', 'aria-labelledby': id + '-label' }, buttons)], { labelTag: 'span' });
      var ctl = baseCtl(desc, f, buttons);
      ctl.paths = desc.resetPaths || [];
      f.node.addEventListener('click', guard(function (ev) {
        var b = ev.target.closest('[data-dm-op]');
        var c = ctx();
        if (!b || b.disabled || !c) return;
        var a = desc.actions.filter(function (x) { return x.id === b.getAttribute('data-dm-op'); })[0];
        commitResult(ctl, a.apply(c.element));
      }));
      ctl.sync = function (el, readOnly) {
        ctl.applyDisabled(el, readOnly);
        // TASK 07 : action indisponible dans l'état courant (ex. pas d'axe secondaire à supprimer)
        desc.actions.forEach(function (a, i) {
          var why = !readOnly && a.disabledWhen ? a.disabledWhen(el) : null;
          if (why) { buttons[i].disabled = true; buttons[i].title = why; } else if (!readOnly && !(desc.disabledWhen && desc.disabledWhen(el))) { buttons[i].disabled = false; buttons[i].title = a.title || a.label; }
        });
      };
      return ctl;
    }

    function selectControl(desc) {
      var id = nextId();
      var select = h('select', { className: 'dm-ui-select', id: id, 'data-dm-focus-key': desc.path });
      if (desc.nullable) append(select, h('option', { value: '', text: desc.placeholder || M.missingValue }));
      desc.options.forEach(function (o) { append(select, h('option', { value: String(o.value), text: o.label })); });
      var unknownOpt = null;
      var f = field(desc, id, [select]);
      var ctl = baseCtl(desc, f, [select]);
      if (desc.objectPath) ctl.paths = [desc.objectPath];
      select.addEventListener('change', guard(function () {
        var raw = select.value;
        var value = raw === '' && desc.nullable ? null : (desc.numeric ? Number(raw) : raw);
        var c = ctx();
        if (desc.objectPath && c) {
          var obj = U.clone(U.getAtPath(c.element, desc.objectPath));
          obj[desc.objectKey] = value;
          commit(ctl, desc.objectPath, obj);
          return;
        }
        commitValue(ctl, desc, value);
      }));
      ctl.sync = function (el, readOnly) {
        ctl.applyDisabled(el, readOnly);
        if (ctl.hasError) return;
        var v = modelValue(desc, el);
        if ((v === undefined || (v === null && !desc.nullable)) && desc.defaultValue !== undefined) v = desc.defaultValue;
        var str = v === null || v === undefined ? '' : String(v);
        var exists = Array.prototype.some.call(select.options, function (o) { return o.value === str; });
        if (!exists && str !== '') {
          // Valeur du modèle hors liste (ex. police d'un futur import) : affichée telle quelle ; 'mixed' : texte multistyle
          if (!unknownOpt) { unknownOpt = h('option', { value: str }); select.insertBefore(unknownOpt, select.firstChild); }
          unknownOpt.value = str;
          unknownOpt.textContent = str === 'mixed' ? 'Plusieurs valeurs' : str + ' (valeur actuelle)';
        }
        select.value = str;
      };
      return ctl;
    }

    function toggleControl(desc) {
      var id = nextId();
      var input = h('input', { type: 'checkbox', role: 'switch', className: 'dm-panel-switch__input', id: id, 'data-dm-focus-key': desc.path });
      var sw = h('span', { className: 'dm-panel-switch' }, [input, h('span', { className: 'dm-panel-switch__track', 'aria-hidden': 'true' })]);
      var f = field(desc, id, [sw], { inline: true });
      var ctl = baseCtl(desc, f, [input]);
      input.addEventListener('change', guard(function () {
        if (!commitValue(ctl, desc, input.checked)) input.checked = !input.checked;
      }));
      ctl.sync = function (el, readOnly) {
        ctl.applyDisabled(el, readOnly);
        var v = modelValue(desc, el);
        if ((v === undefined || v === null) && desc.defaultValue !== undefined) v = desc.defaultValue;   // poc-2 : absent = valeur du rendu
        input.indeterminate = v === 'mixed';
        input.checked = v === true || (v !== 'mixed' && !!v);
      };
      return ctl;
    }

    function segmentedControl(desc) {
      var id = nextId();
      var buttons = desc.options.map(function (o) {
        return h('button', {
          type: 'button', className: 'dm-panel-seg__btn' + (desc.iconOnly ? ' dm-panel-seg__btn--icon' : ''),
          'data-value': o.value, 'aria-pressed': 'false', 'aria-label': desc.iconOnly ? o.label : null, title: o.label,
          'data-dm-focus-key': desc.path + '=' + o.value
        }, desc.iconOnly && o.icon ? icon(o.icon) : o.label);
      });
      var group = h('div', { className: 'dm-panel-seg', role: 'group', 'aria-labelledby': id + '-label' }, buttons);
      var f = field(desc, id, [group], { labelTag: 'span' });
      var ctl = baseCtl(desc, f, buttons);
      group.addEventListener('click', guard(function (ev) {
        var b = ev.target.closest('.dm-panel-seg__btn');
        if (!b || b.disabled) return;
        commitValue(ctl, desc, b.getAttribute('data-value'));
      }));
      ctl.sync = function (el, readOnly) {
        ctl.applyDisabled(el, readOnly);
        var v = modelValue(desc, el);
        if ((v === undefined || v === null) && desc.defaultValue !== undefined) v = desc.defaultValue;
        buttons.forEach(function (b) { b.setAttribute('aria-pressed', b.getAttribute('data-value') === v ? 'true' : 'false'); });
      };
      return ctl;
    }

    function styleTogglesControl(desc) {
      var id = nextId();
      var buttons = desc.items.map(function (it) {
        return h('button', {
          type: 'button', className: 'dm-panel-seg__btn dm-panel-seg__btn--icon dm-panel-seg__btn--' + it.cls,
          'data-path': it.path, 'aria-pressed': 'false', 'aria-label': it.label, title: it.label, 'data-dm-focus-key': it.path
        }, it.glyph);
      });
      var group = h('div', { className: 'dm-panel-seg dm-panel-seg--loose', role: 'group', 'aria-labelledby': id + '-label' }, buttons);
      var f = field(desc, id, [group], { labelTag: 'span' });
      var ctl = baseCtl(desc, f, buttons);
      ctl.paths = desc.resetPaths || desc.items.map(function (it) { return it.path; });
      group.addEventListener('click', guard(function (ev) {
        var b = ev.target.closest('.dm-panel-seg__btn');
        if (!b || b.disabled) return;
        var it = desc.items[buttons.indexOf(b)];
        var c = ctx();
        if (it.apply && c) { commitResult(ctl, it.apply(c.element, b.getAttribute('aria-pressed') !== 'true')); return; }
        commit(ctl, b.getAttribute('data-path'), b.getAttribute('aria-pressed') !== 'true');
      }));
      ctl.sync = function (el, readOnly) {
        ctl.applyDisabled(el, readOnly);
        buttons.forEach(function (b, i) {
          var v = modelValue(desc.items[i], el);
          b.setAttribute('aria-pressed', v === 'mixed' ? 'mixed' : v ? 'true' : 'false');
        });
      };
      return ctl;
    }

    function paletteControl(desc) {
      var id = nextId();
      var paths = desc.colorPaths || [];   // TASK 07 : couleurs des séries ou des parts d'un camembert
      var palettes = DM.workspace.colorPalette.presets();
      var buttons = palettes.map(function (p) {
        return h('button', {
          type: 'button', className: 'dm-panel-palette', 'data-palette': p.id, 'aria-pressed': 'false', title: p.note,
          'data-dm-focus-key': 'palette=' + p.id
        }, [
          h('span', { className: 'dm-panel-palette__swatches', 'aria-hidden': 'true' }, p.colors.map(function (col) {
            return h('span', { className: 'dm-panel-palette__swatch', style: 'background:' + col });
          })),
          h('span', { className: 'dm-panel-palette__label', text: p.label }),
          h('span', { className: 'dm-panel-palette__note', text: p.note })
        ]);
      });
      var list = h('div', { className: 'dm-panel-palettes', role: 'group', 'aria-labelledby': id + '-label' }, buttons);
      var f = field(desc, id, [list], { labelTag: 'span' });
      var ctl = baseCtl(desc, f, buttons);
      ctl.paths = desc.resetPaths || paths.slice();
      list.addEventListener('click', guard(function (ev) {
        var b = ev.target.closest('.dm-panel-palette');
        if (!b || b.disabled) return;
        var p = palettes.filter(function (x) { return x.id === b.getAttribute('data-palette'); })[0];
        var c = ctx();
        if (!c) return;
        // TASK 07 : une seule modification (un seul pas d'annulation) au lieu d'une par série ou par part
        commitResult(ctl, O7().applyPalette(c.element, p.colors));
      }));
      ctl.sync = function (el, readOnly) {
        ctl.applyDisabled(el, readOnly);
        buttons.forEach(function (b) {
          var p = palettes.filter(function (x) { return x.id === b.getAttribute('data-palette'); })[0];
          var pie = PIE_TYPES.indexOf(el.content.chartType) !== -1;
          var match = paths.length > 0 && paths.every(function (path, i) {
            var want = pie ? p.colors[i % p.colors.length] : (p.colors[i] || C.CHART_OTHER_COLOR);
            return String(U.getAtPath(el, path)).toUpperCase() === want.toUpperCase();
          });
          b.setAttribute('aria-pressed', match ? 'true' : 'false');
        });
      };
      return ctl;
    }

    function alignControl(desc) {
      var id = nextId();
      var defs = [
        { key: 'left', label: 'Aligner à gauche de la slide', icon: 'al-left', axis: 'x' },
        { key: 'hcenter', label: 'Centrer horizontalement', icon: 'al-hcenter', axis: 'x' },
        { key: 'right', label: 'Aligner à droite de la slide', icon: 'al-right', axis: 'x' },
        { key: 'top', label: 'Aligner en haut de la slide', icon: 'al-top', axis: 'y' },
        { key: 'vmiddle', label: 'Centrer verticalement', icon: 'al-vmiddle', axis: 'y' },
        { key: 'bottom', label: 'Aligner en bas de la slide', icon: 'al-bottom', axis: 'y' }
      ];
      var buttons = defs.map(function (d) {
        return h('button', {
          type: 'button', className: 'dm-panel-seg__btn dm-panel-seg__btn--icon', 'data-align': d.key,
          'aria-label': d.label, title: d.label, 'data-dm-focus-key': 'align=' + d.key
        }, icon(d.icon));
      });
      var group = h('div', { className: 'dm-panel-align', role: 'group', 'aria-labelledby': id + '-label' }, [
        h('div', { className: 'dm-panel-seg' }, buttons.slice(0, 3)),
        h('div', { className: 'dm-panel-seg' }, buttons.slice(3))
      ]);
      var f = field(desc, id, [group], { labelTag: 'span' });
      var ctl = baseCtl(desc, f, buttons);
      ctl.paths = [];   // la réinitialisation de la position est couverte par les champs X / Y
      group.addEventListener('click', guard(function (ev) {
        var b = ev.target.closest('[data-align]');
        var c = ctx();
        if (!b || b.disabled || !c) return;
        var l = c.element.layout;
        // Arrondi vers le bas : l'élément reste strictement dans la slide (x + width ≤ 1).
        var floor = function (v) { return Math.max(0, Math.floor(v * 1e6) / 1e6); };
        var k = b.getAttribute('data-align');
        var change = {
          left: { path: 'layout.x', value: 0 },
          hcenter: { path: 'layout.x', value: floor((1 - l.width) / 2) },
          right: { path: 'layout.x', value: floor(1 - l.width) },
          top: { path: 'layout.y', value: 0 },
          vmiddle: { path: 'layout.y', value: floor((1 - l.height) / 2) },
          bottom: { path: 'layout.y', value: floor(1 - l.height) }
        }[k];
        commit(ctl, change.path, change.value);
      }));
      ctl.sync = function (el, readOnly) { ctl.applyDisabled(el, readOnly); };
      return ctl;
    }

    /* --- TASK 07 : mise en forme des cellules (sélection dans une mini-grille du tableau) -------------- */
    function unavailableControl(desc) {
      var node = h('div', { className: 'dm-panel-field dm-panel-field--unavailable', title: desc.reason }, [
        h('span', { className: 'dm-panel-field__label', text: desc.label }),
        h('span', { className: 'dm-ui-badge dm-ui-badge--unavailable', text: M.notAvailable }),
        h('p', { className: 'dm-panel-field__hint', text: desc.reason })
      ]);
      return { node: node, paths: [], sync: noop, setError: noop, clearError: noop };
    }

    function noteControl(desc) {
      var node = h('p', { className: 'dm-panel-note dm-panel-note--' + desc.tone }, [
        icon(desc.tone === 'warning' ? 'warning' : 'info', 'dm-panel-icon--xs'), h('span', { text: desc.text })
      ]);
      return { node: node, paths: [], sync: noop, setError: noop, clearError: noop };
    }
  }

  function noop() {}

  function emptyState(iconName, title, text) {
    return h('div', { className: 'dm-panel-empty' }, [
      h('span', { className: 'dm-panel-empty__icon' }, icon(iconName)),
      h('p', { className: 'dm-panel-empty__title', text: title }),
      h('p', { className: 'dm-panel-empty__text', text: text })
    ]);
  }

  DM.panels = DM.panels || {};
  DM.panels.createCustomizePanel = createCustomizePanel;
  DM.panels.customizeOps = Object.freeze(OPS);   // TASK 07 : mêmes opérations pour le futur ruban
})(window.DeckMaker = window.DeckMaker || {});
