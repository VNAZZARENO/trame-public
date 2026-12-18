/* =============================================================================
   Trame — ATELIER — CONTRATS JS COMMUNS
   -----------------------------------------------------------------------------
   Repris du POC Deck Maker (contrats.js, poc-1, 14/10/2026),
   sans le jeu de démonstration : les projets viennent de /api/projets et le
   catalogue des séries du DataLoader (/api/donnees/catalogue), via trame-atelier.js.

   Espaces de noms exposés sur window.DeckMaker (voir docs/deck-maker/UI_CONTRACTS.md § 4) :
     DeckMaker.contracts  constantes figées : énumérations, événements, codes
                          d'erreur, messages, limites
     DeckMaker.utils      fonctions pures partagées : ids, clonage, chemins,
                          duplication, validation, formatage, événements

   Écarts au POC : sources de projet « blank » / « import » / « template »
   (au lieu de « demo » / « import-simulated ») ; les univers ne sont plus une
   liste figée, ils viennent du DataLoader ; messages sans mention de démonstration.
   Dépendances : aucune.
   ========================================================================== */
(function (global) {
  'use strict';

  var DM = global.DeckMaker = global.DeckMaker || {};
  if (DM.contracts) {
    // Double inclusion : on conserve la première instance (ids et données inchangés).
    if (global.console) global.console.warn('[DeckMaker:contracts] contrats.js chargé deux fois — second chargement ignoré.');
    return;
  }

  /* ===========================================================================
     1. CONTRATS — constantes
     ======================================================================== */

  var EVENTS = {
    // --- Accueil (lot A) -----------------------------------------------------
    HOME_NEW_PRESENTATION: 'dm:home:new-presentation',   // intention
    HOME_IMPORT_FILE:      'dm:home:import-file',        // intention
    HOME_OPEN_PROJECT:     'dm:home:open-project',       // intention
    HOME_OPEN_EXTERNAL:    'dm:home:open-external',      // intention
    PROJECT_FAVORITE_TOGGLE: 'dm:project:favorite-toggle', // information
    PROJECT_DUPLICATE:     'dm:project:duplicate',       // information
    PROJECT_DELETE:        'dm:project:delete',          // information
    FAVORITE_UPDATE:       'dm:favorite:update',         // information
    // --- Workspace (lot B) ---------------------------------------------------
    WORKSPACE_EXIT:          'dm:workspace:exit',          // intention
    WORKSPACE_EXPORT:        'dm:workspace:export',        // intention
    WORKSPACE_SAVE:          'dm:workspace:save',          // information
    WORKSPACE_SAVE_TEMPLATE: 'dm:workspace:save-template', // intention
    PROJECT_CHANGE:   'dm:project:change',    // information
    SLIDE_SELECT:     'dm:slide:select',      // information
    SLIDE_ADD:        'dm:slide:add',         // information
    SLIDE_DUPLICATE:  'dm:slide:duplicate',   // information
    SLIDE_DELETE:     'dm:slide:delete',      // information
    SLIDE_REORDER:    'dm:slide:reorder',     // information
    ELEMENT_SELECT:   'dm:element:select',    // information
    ELEMENT_ADD:      'dm:element:add',       // information
    ELEMENT_DELETE:   'dm:element:delete',    // information
    ELEMENT_CHANGE:   'dm:element:change',    // information
    PANEL_OPEN:       'dm:panel:open',        // information
    PANEL_CLOSE:      'dm:panel:close',       // information
    BINDING_REPLACE_REQUEST: 'dm:binding:replace-request', // intention
    BINDING_REPLACED: 'dm:binding:replaced',  // information
    // --- Catalogue (lot C) ---------------------------------------------------
    CATALOG_SERIES_CHOSEN: 'dm:catalog:series-chosen', // intention
    CATALOG_CANCEL:        'dm:catalog:cancel',        // intention
    // --- Transverse ------------------------------------------------------------
    ERROR: 'dm:error' // information (journalisation / QA)
  };

  var ERROR_CODES = {
    NOT_FOUND:         'DM_E_NOT_FOUND',          // objet introuvable (id inconnu)
    CONTEXT_LOST:      'DM_E_CONTEXT_LOST',       // slide/élément/liaison ciblé disparu
    INVALID_PATH:      'DM_E_INVALID_PATH',       // chemin de propriété refusé
    INVALID_VALUE:     'DM_E_INVALID_VALUE',      // valeur de mauvais type ou hors bornes
    OUT_OF_BOUNDS:     'DM_E_OUT_OF_BOUNDS',      // élément sortant de la slide
    NOT_AVAILABLE:     'DM_E_NOT_AVAILABLE',      // fonction absente du POC
    FILE_TYPE:         'DM_E_FILE_TYPE',          // type de fichier refusé
    REGEX_INVALID:     'DM_E_REGEX_INVALID',      // expression régulière invalide
    REGEX_TOO_LONG:    'DM_E_REGEX_TOO_LONG',     // expression trop longue
    STORAGE:           'DM_E_STORAGE',            // stockage local indisponible/plein
    INVARIANT:         'DM_E_INVARIANT',          // modèle incohérent (ids, liaisons)
    UNKNOWN:           'DM_E_UNKNOWN'
  };

  var MESSAGES = {
    notAvailable:      'Pas encore disponible dans Trame',
    connectionLater:   'Connexion prévue ultérieurement',
    missingValue:      'Non renseigné',
    demoBadge:         'Provisoire',
    demoData:          'Valeurs du fichier d\'origine, pas encore reliées à une donnée',
    exportUnavailable: 'L\'export PowerPoint n\'est pas encore branché à Trame : aucun fichier .pptx n\'a été créé.',
    importNotParsed:   'Présentation reconstruite depuis le fichier : vérifiez la mise en page avant de l\'automatiser.',
    unexpectedError:   'Une erreur inattendue est survenue. L\'action n\'a pas été appliquée.'
  };

  var contracts = {
    SCHEMA_VERSION: 'poc-2',
    // Versions lisibles : un projet poc-1 est migré à la lecture (utils.migrateProject) — contrat poc-2 § 10.
    READABLE_SCHEMA_VERSIONS: ['poc-1', 'poc-2'],
    ID_PREFIXES: {
      project: 'prj', slide: 'sld', element: 'el', binding: 'bnd', series: 'ser', group: 'grp',
      favorite: 'fav', category: 'cat', template: 'tpl', user: 'usr',
      section: 'sec', layout: 'lay',   // contrat v1.4 (T05.28)
      field: 'fld',   // Phase 6 (P6-19) : identifiant stable d'un champ dynamique de texte
      automation: 'axl',   // P9-12 : identifiant stable d'une automatisation Excel (excelLink.automationId)
      queryAutomation: 'aql',   // 09/12/2026 : identifiant stable d'un objet Query (queryLink.automationId)
      chartFillZone: 'zrg'
    },
    SOURCE_KINDS: ['blank', 'import', 'template'],
    ELEMENT_KINDS: ['chart', 'table', 'text', 'shape', 'image'],
    CHART_TYPES: ['line', 'column', 'bar', 'area', 'pie', 'doughnut', 'scatter'],   // poc-2 : pie, doughnut, scatter
    CHART_X_KINDS: ['date', 'category', 'number'],                                  // poc-2 : number (nuage XY)
    // T05.22 : géométries ajoutées (dessin SVG, workspace-render.js) et connecteur (deux extrémités attachables)
    SHAPE_TYPES: ['rect', 'roundRect', 'ellipse', 'line', 'triangle', 'rightTriangle', 'diamond', 'pentagon', 'hexagon',
      'parallelogram', 'trapezoid', 'arrowRight', 'arrowLeft', 'arrowUp', 'arrowDown', 'arrowLeftRight', 'arrowUpDown',
      'chevron', 'homePlate', 'connector', 'freeform'],
    // 'pptx-import' : élément reconstruit depuis un .pptx importé (trame/conversion.py).
    DETECTION_ORIGINS: ['demo-model', 'user-inserted', 'pptx-import'],
    BINDING_ROLES: ['series', 'cell'],
    FORMAT_KINDS: ['text', 'number', 'percent', 'bps', 'currency', 'date'],
    DISPLAY_UNITS: ['k', 'M', 'Md'],   // P12-27 : unité d'AFFICHAGE (×1 = absente) ; milliers, millions, milliards ; formats Nombre et Devise seulement
    TEXT_ALIGNS: ['left', 'center', 'right', 'justify'],
    VERTICAL_ALIGNS: ['top', 'middle', 'bottom'],
    LEGEND_POSITIONS: ['top', 'bottom', 'left', 'right', 'none'],
    FREQUENCIES: ['daily', 'weekly', 'monthly', 'quarterly', 'semiannual', 'annual', 'irregular'],
    FREQUENCY_LABELS: {
      daily: 'Quotidienne', weekly: 'Hebdomadaire', monthly: 'Mensuelle',
      quarterly: 'Trimestrielle', semiannual: 'Semestrielle', annual: 'Annuelle',
      irregular: 'Irrégulière'
    },
    UNITS: ['index_points', 'percent', 'bps', 'amount', 'ratio', 'count'],
    UNIT_LABELS: {
      index_points: 'Points d\'indice', percent: '%', bps: 'pb', amount: 'Montant',
      ratio: 'Ratio', count: 'Nombre'
    },
    DATA_STATUSES: ['up_to_date', 'stale', 'error', 'unknown'],
    DATA_STATUS_LABELS: {
      up_to_date: 'À jour', stale: 'En retard', error: 'Erreur', unknown: 'Inconnu'
    },
    PANEL_TABS: ['data', 'customize'],
    NAV_TARGETS: ['home', 'workspace', 'catalog', 'external'],
    EXTERNAL_LINKS: ['tools-portal', 'report-monthly', 'commercial-presentation', 'documentation'],
    EXIT_CHOICES: ['save-and-exit', 'exit-without-saving'],
    // Univers du DataLoader au moment de l'écriture du POC : sert d'ordre d'affichage par défaut
    // du catalogue ; les univers réels viennent de /api/donnees/catalogue.
    UNIVERSE_IDS: [
      'euro_credit', 'global_macro', 'igv', 'jp', 'macro', 'macro_inflation', 'nky',
      'option_europe', 'FUND_C', 'splpeqty', 'spx', 'sx5e', 'sxxr'
    ],
    SLIDE: { aspectRatio: '16:9', widthPt: 960, heightPt: 540 },
    CHART_PALETTE: ['#2A78D6', '#1BAF7A', '#EDA100', '#E87BA4', '#008300'],
    CHART_OTHER_COLOR: '#98A2B3',
    LIMITS: {
      favoritesQuickList: 10,
      chartMaxSeries: 5,
      regexMaxLength: 200,
      nameMaxLength: 120,
      fontSizePtMin: 1,   // P11-16 : de 1 à 4 000 pt (P8-10C : 2 à 200 pt ; avant : 4)
      fontSizePtMax: 4000,
      // P12-17 : espace de travail autour de la slide (fractions de la slide) ; protège des valeurs aberrantes, jamais aux bords de la slide
      layoutSpan: 20,
      zoomLevels: [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2, 3, 4],
      zoomDefault: 1,
      importAccept: '.pptx',
      imageAccept: '.png,.jpg,.jpeg,.gif,.svg,.webp'
    },
    KEY_FIELDS: ['seriesKey', 'columnKey', 'rowKey', 'sliceKey', 'bindingId'],   // poc-2 : sliceKey (parts)
    // Schéma poc-2 (contrat commun POC2_CONTRAT_COMMUN.md) : énumérations et bornes des nouveaux objets.
    POC2: {
      // letterSpacingPt et shadow : v1.4 (T05.6, facultatives : absentes = comportement antérieur)
      RUN_STYLE_KEYS: ['fontFamily', 'fontSizePt', 'bold', 'italic', 'underline', 'strike', 'color', 'highlightColor', 'baseline',
        'letterSpacingPt', 'shadow'],
      // Style de zone d'un texte (§ 4.1) ; textDirection : v1.4 (orientation du texte DANS la zone, distincte de layout.rotation)
      TEXT_ZONE_STYLE_KEYS: ['fontFamily', 'fontSizePt', 'bold', 'italic', 'underline', 'color', 'align', 'verticalAlign', 'background', 'textDirection', 'frameBorder', 'textMarginsPt'],
      // P9-03 : bordure du cadre d'une zone de texte ou d'un graphique (style.frameBorder, facultatif, absent = aucune)
      FRAME_BORDER_KEYS: ['enabled', 'sides', 'widthPt', 'dash', 'color'],
      // P10-03 / P10-05 : composants internes d'un graphique (style.layout, style.plotArea), facultatifs
      CHART_LAYOUT_BOXES: ['plot', 'legend', 'description'], CHART_LAYOUT_POINTS: ['title', 'axisTitleX', 'axisTitleY'],
      CHART_PLOT_AREA_KEYS: ['background', 'opacity', 'frameBorder'],
      // P10-06 (arbitrages du 18/11) : style.titleStyle, style.titlePosition, style.description {show, text, position, style}
      // — texte de composant (style unique pour tout le texte), additif et facultatif ; pas de bordure (aucun sens pour un titre)
      CHART_TEXT_STYLE_KEYS: ['fontFamily', 'fontSizePt', 'bold', 'italic', 'underline', 'color', 'highlightColor', 'align'],
      CHART_TEXT_POSITIONS: ['top', 'bottom', 'left', 'right'],
      CHART_DESCRIPTION_KEYS: ['show', 'text', 'position', 'style'],
      CHART_DESCRIPTION_MAX: 500,
      TEXT_DIRECTIONS: ['horizontal', 'rotate90', 'rotate270', 'stacked'],
      BASELINES: ['super', 'sub'],
      PARAGRAPH_KEYS: ['runs', 'level', 'list', 'align', 'indent', 'spaceBeforePt', 'spaceAfterPt', 'lineSpacing'],
      LIST_TYPES: ['bullet', 'number'],
      BULLET_KEYS: ['type', 'char', 'font', 'color', 'sizeRatio'],
      NUMBER_KEYS: ['type', 'format', 'start'],
      NUMBER_FORMATS: ['arabicPeriod', 'arabicParenR', 'alphaLcPeriod', 'alphaUcPeriod', 'alphaLcParenR', 'romanLcPeriod', 'romanUcPeriod'],
      // Phase 6 (P6-18, extension additive à faire valider) : champs dynamiques des textes. fieldId (identifiant stable,
      // unique dans la zone) et dateRule (champ Date interne) sont facultatifs ; un champ numérique peut porter
      // thousands, plusSign et suffix ; un champ Date a format { kind: 'date', decimals: 0, currency: null, pattern }.
      TEXT_FIELD_KEYS: ['value', 'format', 'bindingId', 'fieldId', 'dateRule'],
      TEXT_FIELD_NUMBER_KEYS: ['kind', 'decimals', 'currency', 'thousands', 'plusSign', 'suffix', 'percentBasis'],
      TEXT_FIELD_NUMBER_KINDS: ['number', 'percent', 'currency', 'bps'],
      TEXT_FIELD_DATE_PATTERNS: ['dd/mm/yyyy', 'dd/mm/yy', 'yyyy-mm-dd', 'd mmm yyyy', 'd mmmm yyyy', 'dddd d mmmm yyyy', 'mmmm yyyy', 'mmm yyyy', 'mm/yyyy', 'yyyy'],
      TEXT_FIELD_DATE_RULES: ['report', 'offset', 'ytd', 'fixed', 'calendar'],
      TEXT_FIELD_SUFFIX_MAX: 16,
      LINE_SPACING_MODES: ['multiple', 'exact'],
      DEFAULT_BULLETS: ['•', '–', '▪', '•', '–', '▪', '▪', '▪', '▪'],
      BORDER_DASHES: ['solid', 'dashed', 'dotted'],
      BORDER_INNER: ['none', 'horizontal', 'all'],
      CELL_ALIGNS: ['left', 'center', 'right'],
      CELL_STYLE_KEYS: ['background', 'color', 'bold', 'italic', 'underline', 'fontSizePt', 'align', 'verticalAlign', 'borders', 'fontFamily', 'format', 'percentRestore', 'paddingPt', 'wrap', 'highlightColor'],   // paddingPt : P7-20 (D1) ; highlightColor : P10-17 (surlignage du TEXTE de la cellule, facultatif, jamais le fond)   // format et percentRestore : corps seulement ; wrap : clé HISTORIQUE P7-20, acceptée, sans effet
      ROW_STYLE_KEYS: ['background', 'color', 'bold', 'heightPt', 'heightRefPt'],
      BORDER_KEYS: ['widthPt', 'dash', 'inner', 'outer'],
      BORDER_SIDES: ['top', 'right', 'bottom', 'left'],
      PIE_TYPES: ['pie', 'doughnut'],
      PIE_SORTS: ['none', 'desc', 'asc'],
      PIE_ARCS: ['full', 'half'],   // P6-15 (proposition) : style.pie.arc, « half » = demi-anneau (anneau seulement)
      COMBINED_TYPES: ['column', 'line', 'area'],
      STACKINGS: ['stacked', 'percent'], STACKABLE_TYPES: ['column', 'bar', 'area'],   // v1.5 proposée (T05.26) : empilement
      SERIES_AXES: ['primary', 'secondary'],
      DATA_LABEL_KEYS: ['show', 'position', 'content', 'format', 'fontSizePt', 'color', 'lastPointOnly', 'highlightColor'],   // highlightColor : P10-17 (facultatif)
      DATA_LABEL_POSITIONS: ['auto', 'above', 'below', 'center', 'insideEnd', 'outsideEnd'],
      DATA_LABEL_CONTENTS: ['value', 'category', 'percent', 'categoryPercent'],
      // T05.22 : formes. Une ligne et un connecteur n'ont qu'un trait (ni remplissage ni texte).
      STROKE_SHAPES: ['line', 'connector'],
      SHAPE_CONTENT_KEYS: ['shapeType', 'text', 'paragraphs', 'connector', 'paths'],
      SHAPE_TEXT_STYLE_KEYS: ['fontFamily', 'fontSizePt', 'bold', 'italic', 'underline', 'color', 'align', 'verticalAlign'],
      CONNECTOR_ROUTES: ['straight', 'elbow', 'curved'],
      CONNECTOR_SITES: ['top', 'right', 'bottom', 'left'],
      CONNECTOR_END_KEYS: ['elementId', 'site', 'exit', 'x', 'y'],
      ARROW_HEADS: ['none', 'triangle'],
      IMAGE_CROP_SIDES: ['left', 'top', 'right', 'bottom'],   // T05.24 : style.crop d'une image
      LIMITS: {
        paragraphs: 1000, runsPerParagraph: 500, textChars: 20000, levelMax: 8, slices: 12, labelMaxLength: 120,
        borderWidthPtMax: 6, rowHeightPtMin: 4, rowHeightPtMax: 400, indentLeftPtMax: 800, firstLinePtMin: -400,
        firstLinePtMax: 400, spacePtMax: 200, lineMultipleMin: 0.5, lineMultipleMax: 5, lineExactMin: 1,
        lineExactMax: 400, bulletSizeRatioMin: 0.25, bulletSizeRatioMax: 4, numberStartMax: 9999, markerSizePtMin: 1,
        markerSizePtMax: 20, holeRatioMax: 0.9, holeRatioDoughnutMin: 0.1, decimalsMax: 6, cellPaddingPtMax: 100, fontNameMaxLength: 64,
        axisTitleMaxLength: 160, letterSpacingPtMin: -10, letterSpacingPtMax: 50, cropSumMax: 0.99
      }
    },
    // Chemins facultatifs poc-2 dont utils.setOptionalPath peut créer les objets intermédiaires (contrat § 11.3).
    OPTIONAL_PATHS: [
      'style.headerBold', 'style.stacking', 'style.rebase', 'style.border.*', 'style.rowStyles.*.*', 'style.cellStyles.*.*.*', 'style.cellStyles.*.*.borders.*',
      'style.headerCellStyles.*.*', 'style.headerCellStyles.*.borders.*', 'style.sliceStyles.*.color', 'style.pie.*',
      'style.axisY2.*', 'style.axisY2.format.*', 'style.axisX.min', 'style.axisX.max', 'style.axisX.labelFormat', 'style.axisX.timeScale', 'style.axisX.ticks.*', 'style.axisX.labelLayout', 'style.axisY.ticks', 'style.axisY.ticks.*', 'style.seriesStyles.*.chartType',
      'style.seriesStyles.*.axis', 'style.seriesStyles.*.markerSizePt', 'style.seriesStyles.*.showLine', 'style.seriesStyles.*.lineOpacity',
      'style.seriesStyles.*.dataLabels.*', 'style.dataLabels.*', 'style.dataLabels.format.*', 'style.titleStyle.*', 'style.legendStyle.*', 'style.chartMargins.*', 'style.description.*', 'style.description.style.*',
      'style.gridlines', 'style.gridlines.*', 'style.gridlines.*.*',   // P10-13
      'style.gapWidthPct', 'style.axisX.labelStyle', 'style.axisX.labelStyle.*', 'style.axisY.labelStyle', 'style.axisY.labelStyle.*',   // P10-15 (intégration)
      'style.axisX.titleStyle', 'style.axisX.titleStyle.*', 'style.axisY.titleStyle', 'style.axisY.titleStyle.*',   // P10-17 : style du titre d'axe (facultatif)
      'style.axisX.line', 'style.axisX.line.*', 'style.axisY.line', 'style.axisY.line.*'   // P11-29 : trait de l'axe (facultatif)
    ],
    STORAGE_PREFIX: 'dm:',
    EVENTS: EVENTS,
    INTENT_EVENTS: [
      EVENTS.HOME_NEW_PRESENTATION, EVENTS.HOME_IMPORT_FILE, EVENTS.HOME_OPEN_PROJECT,
      EVENTS.HOME_OPEN_EXTERNAL, EVENTS.WORKSPACE_EXIT, EVENTS.WORKSPACE_EXPORT,
      EVENTS.WORKSPACE_SAVE_TEMPLATE, EVENTS.BINDING_REPLACE_REQUEST,
      EVENTS.CATALOG_SERIES_CHOSEN, EVENTS.CATALOG_CANCEL
    ],
    ERROR_CODES: ERROR_CODES,
    MESSAGES: MESSAGES
  };

  /* ===========================================================================
     2. UTILITAIRES PURS PARTAGÉS
     ======================================================================== */

  var hasOwn = function (obj, key) { return Object.prototype.hasOwnProperty.call(obj, key); };
  var isPlainObject = function (v) { return v !== null && typeof v === 'object' && !Array.isArray(v); };
  var FORBIDDEN_SEGMENTS = ['__proto__', 'prototype', 'constructor'];
  var PROTECTED_LEAVES = ['elementId', 'kind', 'seriesKey', 'columnKey', 'rowKey', 'sliceKey', 'bindingId'];
  var PROTECTED_ROOTS = ['elementId', 'kind', 'bindings'];
  var HEX_COLOR = /^#[0-9A-Fa-f]{6}$/;
  var COLOR_KEY = /(color|fill|stroke|background)$/i;
  var EPS = 1e-9;

  function ok(value) { return { ok: true, value: value }; }
  function fail(code, message, details) {
    return { ok: false, error: { code: code, message: message, details: details === undefined ? null : details } };
  }

  var idCounter = 0;
  /** Nouvel identifiant opaque, ex. createId('slide') → "sld-lq3k2x-1a9f". Ne jamais l'analyser. */
  function createId(kind) {
    var prefix = contracts.ID_PREFIXES[kind];
    if (!prefix) throw new Error('[DeckMaker:utils] createId : type inconnu « ' + kind + ' »');
    idCounter += 1;
    return prefix + '-' + Date.now().toString(36) + '-' + idCounter.toString(36) +
      Math.random().toString(36).slice(2, 6);
  }

  /**
   * Copie profonde d'une donnée du modèle (JSON uniquement). Volontairement
   * basée sur JSON : aucune référence partagée ne survit à la copie.
   */
  function clone(value) {
    if (value === undefined) return undefined;
    return JSON.parse(JSON.stringify(value));
  }

  /** Copie du detail d'un événement : conserve File/Blob (import) quand structuredClone existe. */
  function cloneDetail(value) {
    if (typeof global.structuredClone === 'function') return global.structuredClone(value);
    return clone(value);
  }

  function deepFreeze(obj) {
    if (obj && typeof obj === 'object' && !Object.isFrozen(obj)) {
      Object.freeze(obj);
      Object.keys(obj).forEach(function (k) { deepFreeze(obj[k]); });
    }
    return obj;
  }

  /* --- Chemins de propriétés (UI_CONTRACTS.md § 7.3) ----------------------- */

  /** "style.seriesStyles.s1.color" ou "content.series.@s1.label" → segments, ou null si invalide. */
  function parsePath(path) {
    if (typeof path !== 'string' || !path.length) return null;
    var segs = path.split('.');
    for (var i = 0; i < segs.length; i++) {
      var s = segs[i];
      if (!s.length || FORBIDDEN_SEGMENTS.indexOf(s) !== -1 || /^\d+$/.test(s)) return null;
      if (s.charAt(0) === '@' && s.length < 2) return null;
    }
    return segs;
  }

  function findByKey(arr, key) {
    for (var i = 0; i < arr.length; i++) {
      var item = arr[i];
      if (!isPlainObject(item)) continue;
      for (var k = 0; k < contracts.KEY_FIELDS.length; k++) {
        if (item[contracts.KEY_FIELDS[k]] === key) return item;
      }
    }
    return undefined;
  }

  function stepInto(cur, seg) {
    if (Array.isArray(cur)) return seg.charAt(0) === '@' ? findByKey(cur, seg.slice(1)) : undefined;
    if (isPlainObject(cur) && seg.charAt(0) !== '@' && hasOwn(cur, seg)) return cur[seg];
    return undefined;
  }

  /** Lecture d'une valeur par chemin ; undefined si le chemin n'existe pas. */
  function getAtPath(obj, path) {
    var segs = parsePath(path);
    if (!segs) return undefined;
    var cur = obj;
    for (var i = 0; i < segs.length; i++) {
      cur = stepInto(cur, segs[i]);
      if (cur === undefined) return undefined;
    }
    return cur;
  }

  function validateLeafValue(segs, current, value) {
    var leaf = segs[segs.length - 1];
    if (value === undefined || typeof value === 'function') {
      return fail(ERROR_CODES.INVALID_VALUE, 'Valeur absente ou non sérialisable.');
    }
    if (value !== null && current !== null && current !== undefined && typeof current !== typeof value) {
      return fail(ERROR_CODES.INVALID_VALUE, 'Type attendu : ' + typeof current + '.', { path: segs.join('.') });
    }
    if (typeof value === 'number' && !isFinite(value)) {
      return fail(ERROR_CODES.INVALID_VALUE, 'Nombre invalide.', { path: segs.join('.') });
    }
    if (COLOR_KEY.test(leaf) && typeof value === 'string' && !HEX_COLOR.test(value)) {
      return fail(ERROR_CODES.INVALID_VALUE, 'Couleur attendue au format #RRGGBB.', { path: segs.join('.') });
    }
    if (leaf === 'fontSizePt' && typeof value === 'number' &&
        (value < contracts.LIMITS.fontSizePtMin || value > contracts.LIMITS.fontSizePtMax)) {
      return fail(ERROR_CODES.INVALID_VALUE, 'Taille de police hors bornes (' +
        contracts.LIMITS.fontSizePtMin + '–' + contracts.LIMITS.fontSizePtMax + ' pt).');
    }
    if (segs[0] === 'layout') {
      if (typeof value !== 'number') return fail(ERROR_CODES.INVALID_VALUE, 'Valeur numérique attendue.');
      var span = contracts.LIMITS.layoutSpan;   // P12-17 : hors slide permis, valeurs non finies ou aberrantes refusées
      if (!isFinite(value)) return fail(ERROR_CODES.INVALID_VALUE, 'Valeur numérique finie attendue.');
      if ((leaf === 'x' || leaf === 'y') && (value < -span || value > span)) {
        return fail(ERROR_CODES.OUT_OF_BOUNDS, 'Position hors de l\'espace de travail (−' + span + ' à ' + span + ' slides).');
      }
      if ((leaf === 'width' || leaf === 'height') && (value <= 0 || value > span)) {
        return fail(ERROR_CODES.OUT_OF_BOUNDS, 'Dimension hors bornes (supérieure à 0, au plus ' + span + ' slides).');
      }
      if (leaf === 'rotation' && (value < -360 || value > 360)) {
        return fail(ERROR_CODES.INVALID_VALUE, 'Rotation hors bornes (−360 à 360°).');
      }
    }
    return ok(true);
  }

  /* --- Texte structuré poc-2 (contrat § 4) ---------------------------------- */

  var PARAGRAPH_OPTIONAL = ['align', 'indent', 'spaceBeforePt', 'spaceAfterPt', 'lineSpacing'];
  /** « a\nb » → deux paragraphes simples (migration poc-1, contrat § 10.1) ; toPlainText(fromPlainText(t)) === t. */
  function textFromPlain(text) {
    return String(text === null || text === undefined ? '' : text).split('\n').map(function (line) {
      return { runs: [{ text: line, style: {} }], level: 0, list: null };
    });
  }
  /** Projection (§ 4.4) : passages joints, paragraphes séparés par \n, sans puces ni numéros — jamais une source. */
  function textToPlain(paragraphs) {
    return (Array.isArray(paragraphs) ? paragraphs : []).map(function (p) {
      return (p && Array.isArray(p.runs) ? p.runs : []).map(function (r) { return r && typeof r.text === 'string' ? r.text : ''; }).join('');
    }).join('\n');
  }
  function isBlank(v) { return v === null || v === undefined; }
  function cleanStyle(st) {
    var out = {};
    Object.keys(isPlainObject(st) ? st : {}).sort().forEach(function (k) { if (!isBlank(st[k])) out[k] = st[k]; });
    return out;
  }
  /** Zone simple (§ 4.5) : un passage sans style par paragraphe, niveau 0, ni liste ni réglage de paragraphe. */
  function textIsSimple(paragraphs) {
    return Array.isArray(paragraphs) && paragraphs.every(function (p) {
      return isPlainObject(p) && Array.isArray(p.runs) && p.runs.length === 1 && isPlainObject(p.runs[0]) &&
        !hasOwn(p.runs[0], 'field') &&
        Object.keys(cleanStyle(p.runs[0].style)).length === 0 && (p.level || 0) === 0 && !p.list &&
        PARAGRAPH_OPTIONAL.every(function (k) { return isBlank(p[k]); });
    });
  }
  /** Forme normalisée : passages adjacents de même style fusionnés, passages vides retirés, valeurs null retirées. */
  function textNormalize(paragraphs) {
    return (Array.isArray(paragraphs) ? paragraphs : []).map(function (p) {
      var q = { runs: [], level: p.level || 0, list: p.list ? clone(p.list) : null };
      PARAGRAPH_OPTIONAL.forEach(function (k) { if (!isBlank(p[k])) q[k] = clone(p[k]); });
      (Array.isArray(p.runs) ? p.runs : []).forEach(function (r) {
        var run = { text: String(r.text), style: cleanStyle(r.style) };
        if (hasOwn(r, 'field')) run.field = clone(r.field);
        var last = q.runs[q.runs.length - 1];
        if (last && !hasOwn(last, 'field') && !hasOwn(run, 'field') && JSON.stringify(last.style) === JSON.stringify(run.style)) last.text += run.text;
        else if (run.text !== '') q.runs.push(run);
      });
      if (!q.runs.length) q.runs.push({ text: '', style: {} });
      return q;
    });
  }

  /**
   * Applique une modification à une COPIE de l'élément.
   * @returns {{ok:true, value:Element} | {ok:false, error:DmError}} — l'original n'est jamais modifié.
   */
  function applyElementChange(element, path, value) {
    if (!isPlainObject(element) || typeof element.elementId !== 'string') {
      return fail(ERROR_CODES.INVALID_VALUE, 'Élément invalide.');
    }
    var segs = parsePath(path);
    if (!segs) return fail(ERROR_CODES.INVALID_PATH, 'Chemin invalide : « ' + path + ' ».');
    if (PROTECTED_ROOTS.indexOf(segs[0]) !== -1 || PROTECTED_LEAVES.indexOf(segs[segs.length - 1]) !== -1) {
      return fail(ERROR_CODES.INVALID_PATH, 'Propriété protégée : « ' + path + ' ».');
    }
    var copy = clone(element);
    var parent = copy;
    for (var i = 0; i < segs.length - 1; i++) {
      parent = stepInto(parent, segs[i]);
      if (parent === undefined || parent === null || typeof parent !== 'object') {
        return fail(ERROR_CODES.INVALID_PATH, 'Chemin inexistant : « ' + path + ' ».');
      }
    }
    var leaf = segs[segs.length - 1];
    if (!isPlainObject(parent) || leaf.charAt(0) === '@' || !hasOwn(parent, leaf)) {
      return fail(ERROR_CODES.INVALID_PATH, 'Chemin inexistant : « ' + path + ' ».');
    }
    var check = validateLeafValue(segs, parent[leaf], value);
    if (!check.ok) return check;
    parent[leaf] = clone(value);
    if (segs[0] === 'layout') {
      var l = copy.layout;
      if (!layoutInWorkspace(l)) {
        return fail(ERROR_CODES.OUT_OF_BOUNDS, 'L\'élément sortirait de l\'espace de travail.', { layout: clone(l) });
      }
    }
    // Texte poc-2 (contrat § 4.4) : content.text reste la projection de content.paragraphs (T05.22 : aussi dans une forme).
    if (copy.kind === 'shape' && segs.join('.') === 'content.paragraphs' && Array.isArray(value) && isPlainObject(copy.content)) {
      copy.content.text = textToPlain(copy.content.paragraphs);
    }
    if (copy.kind === 'text' && segs[0] === 'content' && isPlainObject(copy.content)) {
      var joined = segs.join('.');
      if (joined === 'content.text' && element.content && Array.isArray(element.content.paragraphs)) {
        if (!textIsSimple(element.content.paragraphs)) {
          return fail(ERROR_CODES.INVALID_VALUE, 'Cette zone de texte contient une mise en forme locale ou des listes : ' +
            'son texte ne peut pas être remplacé en texte brut sans perte.', { path: joined });
        }
        if (typeof value !== 'string') return fail(ERROR_CODES.INVALID_VALUE, 'Texte attendu.', { path: joined });
        copy.content.paragraphs = textFromPlain(value.replace(/\r\n?/g, '\n'));
        copy.content.text = textToPlain(copy.content.paragraphs);
      } else if (joined === 'content.paragraphs') {
        if (!Array.isArray(value)) return fail(ERROR_CODES.INVALID_VALUE, 'Liste de paragraphes attendue.', { path: joined });
        copy.content.text = textToPlain(copy.content.paragraphs);
      }
    }
    return ok(copy);
  }

  /** Vrai si les segments correspondent à un motif de contracts.OPTIONAL_PATHS (« * » = une clé quelconque). */
  function isOptionalPath(segs) {
    return contracts.OPTIONAL_PATHS.some(function (pattern) {
      var ps = pattern.split('.');
      if (ps.length !== segs.length) return false;
      for (var i = 0; i < ps.length; i++) {
        if (segs[i].charAt(0) === '@' || (ps[i] !== '*' && ps[i] !== segs[i])) return false;
      }
      return true;
    });
  }

  /**
   * Comme applyElementChange, mais crée les objets intermédiaires manquants d'un chemin facultatif poc-2
   * (contracts.OPTIONAL_PATHS, contrat § 11.3). Un chemin existant, ou hors registre, suit applyElementChange.
   * La valeur est ensuite contrôlée par validateProject (appelée à chaque commit du Workspace).
   */
  function setOptionalPath(element, path, value) {
    var segs = parsePath(path);
    if (!segs) return fail(ERROR_CODES.INVALID_PATH, 'Chemin invalide : « ' + path + ' ».');
    if (!isPlainObject(element) || !isOptionalPath(segs) || getAtPath(element, path) !== undefined) {
      return applyElementChange(element, path, value);
    }
    var copy = clone(element), parent = copy;
    for (var i = 0; i < segs.length - 1; i++) {
      if (!hasOwn(parent, segs[i]) || parent[segs[i]] === null) parent[segs[i]] = {};
      parent = parent[segs[i]];
      if (!isPlainObject(parent)) return fail(ERROR_CODES.INVALID_PATH, 'Chemin inexistant : « ' + path + ' ».');
    }
    var check = validateLeafValue(segs, undefined, value);
    if (!check.ok) return check;
    parent[segs[segs.length - 1]] = clone(value);
    return ok(copy);
  }

  /** Remplace la série d'UNE liaison, sur une copie de l'élément. */
  function applyBindingReplacement(element, bindingId, seriesId, universeId) {
    if (!isPlainObject(element) || !Array.isArray(element.bindings)) {
      return fail(ERROR_CODES.INVALID_VALUE, 'Élément invalide.');
    }
    if (typeof seriesId !== 'string' || !seriesId || typeof universeId !== 'string' || !universeId) {
      return fail(ERROR_CODES.INVALID_VALUE, 'seriesId et universeId sont obligatoires.');
    }
    var copy = clone(element);
    var binding = findByKey(copy.bindings, bindingId);
    if (!binding || binding.bindingId !== bindingId) {
      return fail(ERROR_CODES.CONTEXT_LOST, 'Liaison introuvable sur cet élément : aucune modification appliquée.',
        { elementId: element.elementId, bindingId: bindingId });
    }
    var previous = { seriesId: binding.seriesId, universeId: binding.universeId };
    binding.seriesId = seriesId;
    binding.universeId = universeId;
    return { ok: true, value: copy, previous: previous };
  }

  /* --- Recherche dans un projet --------------------------------------------- */

  function findSlide(project, slideId) {
    if (!project || !Array.isArray(project.slides)) return null;
    for (var i = 0; i < project.slides.length; i++) {
      if (project.slides[i].slideId === slideId) return { slide: project.slides[i], index: i };
    }
    return null;
  }

  function findElement(project, elementId) {
    if (!project || !Array.isArray(project.slides)) return null;
    for (var i = 0; i < project.slides.length; i++) {
      var els = project.slides[i].elements;
      for (var j = 0; j < els.length; j++) {
        if (els[j].elementId === elementId) {
          return { slide: project.slides[i], slideIndex: i, element: els[j], elementIndex: j };
        }
      }
    }
    return null;
  }

  /* --- Duplication (invariant : nouvelles identités) -------------------------- */

  function remapBindingRefs(node, bindingMap) {
    if (Array.isArray(node)) { node.forEach(function (n) { remapBindingRefs(n, bindingMap); }); return; }
    if (!isPlainObject(node)) return;
    Object.keys(node).forEach(function (k) {
      if ((k === 'bindingId' || k === 'sourceBindingId') && typeof node[k] === 'string' && hasOwn(bindingMap, node[k])) {
        node[k] = bindingMap[node[k]];
      } else {
        remapBindingRefs(node[k], bindingMap);
      }
    });
  }

  function regenerateElementIds(element, idMap) {
    var oldId = element.elementId;
    element.elementId = createId('element');
    idMap.elements[oldId] = element.elementId;
    if (isPlainObject(element.excelLink)) element.excelLink.automationId = createId('automation');   // P9-12 (A11) : liaison conservée, nouvelle identité
    if (isPlainObject(element.queryLink)) element.queryLink.automationId = createId('queryAutomation');   // objet Query : définition gardée, nouvelle identité
    var local = {};
    element.bindings.forEach(function (b) {
      var nb = createId('binding');
      local[b.bindingId] = nb;
      idMap.bindings[b.bindingId] = nb;
      b.bindingId = nb;
    });
    remapBindingRefs(element.content, local);
    return element;
  }

  /** P12-12 : le lien d'un graphique suit la copie de son tableau ; un tableau non copié reste la source (même présentation). */
  function remapTableLink(el, elementIds) {
    if (el && el.kind === 'chart' && isPlainObject(el.tableLink) && hasOwn(elementIds, el.tableLink.tableElementId)) el.tableLink.tableElementId = elementIds[el.tableLink.tableElementId];
  }

  /** Copie d'une slide avec NOUVEAUX slideId, elementId et bindingId (séries conservées). */
  function duplicateSlide(slide) {
    var copy = clone(slide);
    var idMap = { slides: {}, elements: {}, bindings: {} };
    copy.slideId = createId('slide');
    idMap.slides[slide.slideId] = copy.slideId;
    copy.elements.forEach(function (el) { regenerateElementIds(el, idMap); });
    var groups = Object.create(null);
    copy.elements.forEach(function (el) { ['groupId','lastGroupId'].forEach(function (key) { if (el[key]) { groups[el[key]] = groups[el[key]] || createId('group'); el[key] = groups[el[key]]; } }); });
    copy.elements.forEach(function (el) { remapConnector(el, idMap.elements); });   // T05.22 : connexions gardées, vers les copies
    copy.elements.forEach(function (el) { remapTableLink(el, idMap.elements); });   // P12-12 : graphique relié, tableau copié dans la même opération
    return { slide: copy, idMap: idMap };
  }

  /** Copie d'un élément (nouvel elementId et nouveaux bindingId). T05.22 : un connecteur copié seul arrive détaché, à la même place. */
  function duplicateElement(element) {
    var idMap = { slides: {}, elements: {}, bindings: {} };
    var copy = regenerateElementIds(clone(element), idMap);
    delete copy.groupId; delete copy.lastGroupId; delete copy.groupName;   // P8-06 : un objet copié seul quitte son groupe et son nom
    connectorEnds(copy).forEach(detachEnd);
    return { element: copy, idMap: idMap };
  }

  function nowIso() { return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'); }

  /** Copie complète d'un projet : nouvelles identités à tous les niveaux. */
  function duplicateProject(project, options) {
    var opts = options || {};
    var copy = clone(project);
    var now = opts.now || nowIso();
    copy.projectId = createId('project');
    copy.name = opts.name || (project.name + ' (copie)');
    copy.createdAt = now;
    copy.updatedAt = now;
    copy.generatedAt = null;
    if (opts.createdBy) copy.createdBy = clone(opts.createdBy);
    var slideMap = {};
    var allElementIds = {};
    copy.slides = project.slides.map(function (s) { var d = duplicateSlide(s); slideMap[s.slideId] = d.slide.slideId; Object.keys(d.idMap.elements).forEach(function (k) { allElementIds[k] = d.idMap.elements[k]; }); return d.slide; });
    copy.slides.forEach(function (sl) { sl.elements.forEach(function (el) { remapTableLink(el, allElementIds); }); });   // P12-12 : liens entre slides remappés sur tout le projet
    // contrat v1.4 : décor des dispositions à nouvelles identités ; sections renommées en identité, mêmes slides de départ
    (Array.isArray(copy.layouts) ? copy.layouts : []).forEach(function (d) {
      if (!Array.isArray(d.decor)) return;
      var ids = {};
      var copies = d.decor.map(function (el) { var c = duplicateElement(el).element; ids[el.elementId] = c.elementId; return c; });
      // T05.22 × T05.28 : un connecteur du décor reste relié aux copies des objets du même décor
      copies.forEach(function (c, i) { if (isConnectorEl(d.decor[i])) { c.content.connector = clone(d.decor[i].content.connector); remapConnector(c, ids); } });
      d.decor = copies;
    });
    (Array.isArray(copy.sections) ? copy.sections : []).forEach(function (s) {
      s.sectionId = createId('section');
      if (slideMap[s.startSlideId]) s.startSlideId = slideMap[s.startSlideId];
    });
    return copy;
  }

  /* --- Fabriques ------------------------------------------------------------- */

  /**
   * Format de la slide d'un projet (Trame) : project.slideSize s'il est cohérent, sinon le 16:9 du POC.
   * Un .pptx importé garde son format d'origine (A4 paysage, 4:3...) ; les tailles restent en points.
   */
  function slideSize(project, slide) {
    var s = project && project.slideSize;
    var ok = s && typeof s.widthPt === 'number' && typeof s.heightPt === 'number' &&
      s.widthPt >= 100 && s.heightPt >= 100 && s.widthPt <= 5000 && s.heightPt <= 5000;
    var size = ok ? { aspectRatio: s.aspectRatio || null, widthPt: s.widthPt, heightPt: s.heightPt } : clone(contracts.SLIDE);
    if (slide && ((slide.orientation === 'portrait' && size.widthPt > size.heightPt) || (slide.orientation === 'landscape' && size.widthPt < size.heightPt))) {
      var w = size.widthPt; size.widthPt = size.heightPt; size.heightPt = w; size.aspectRatio = null;
    }
    return size;
  }

  function createBlankSlide() {
    return { slideId: createId('slide'), name: null, background: '#FFFFFF', elements: [] };
  }

  /** Nouvelle présentation vierge : 1 slide blanche (convention POC À CONFIRMER). */
  function createBlankProject(options) {
    var opts = options || {};
    var now = opts.now || nowIso();
    return {
      schemaVersion: contracts.SCHEMA_VERSION,
      projectId: createId('project'),
      name: opts.name || 'Nouvelle présentation',
      isMock: false,
      sourceKind: 'blank',
      importedFileName: null,
      createdBy: opts.createdBy ? clone(opts.createdBy) : null,
      createdAt: now,
      updatedAt: now,
      generatedAt: null,
      slideSize: clone(contracts.SLIDE),
      slides: [createBlankSlide()]
    };
  }

  var PLACEHOLDER_POINTS = [
    ['2026-04-30', 100], ['2026-05-31', 102.4], ['2026-06-30', 101.1],
    ['2026-07-31', 104.8], ['2026-08-31', 103.9], ['2026-09-30', 106.2]
  ];

  /**
   * Nouvel élément par défaut (ruban Insertion). `overrides` est fusionné à plat
   * sur l'élément (ex. { layout: {...} } remplace tout le bloc layout).
   */
  function createElement(kind, overrides) {
    if (contracts.ELEMENT_KINDS.indexOf(kind) === -1) {
      throw new Error('[DeckMaker:utils] createElement : type inconnu « ' + kind + ' »');
    }
    var base = {
      elementId: createId('element'),
      kind: kind,
      name: null,
      description: null,
      layout: { x: 0.3, y: 0.3, width: 0.4, height: 0.4, rotation: 0 },
      locked: false,
      detection: { detected: true, origin: 'user-inserted' },
      bindings: [],
      content: {},
      style: {}
    };
    if (kind === 'chart') {
      var b = { bindingId: createId('binding'), role: 'series', label: 'Série 1', seriesId: null, universeId: null };
      base.name = 'Nouveau graphique';
      base.description = 'Graphique inséré — valeurs d\'exemple, aucune série reliée';
      base.bindings = [b];
      base.content = {
        chartType: 'line', xKind: 'date',
        series: [{
          seriesKey: 's1', label: 'Série 1', bindingId: b.bindingId,
          cachedPoints: PLACEHOLDER_POINTS.map(function (p) { return { x: p[0], y: p[1] }; })
        }]
      };
      base.style = defaultChartStyle(['s1'], 'Nouveau graphique');
    } else if (kind === 'table') {
      base.name = 'Nouveau tableau';
      base.description = 'Tableau inséré — contenu à saisir';
      base.layout = { x: 0.25, y: 0.3, width: 0.5, height: 0.3, rotation: 0 };
      base.content = {
        columns: [{ columnKey: 'c1', header: 'Colonne 1' }, { columnKey: 'c2', header: 'Colonne 2' }, { columnKey: 'c3', header: 'Colonne 3' }],
        rows: ['r1', 'r2', 'r3'].map(function (rk) {
          return { rowKey: rk, cells: { c1: { value: null, bindingId: null }, c2: { value: null, bindingId: null }, c3: { value: null, bindingId: null } } };
        })
      };
      base.style = defaultTableStyle(['c1', 'c2', 'c3']);
    } else if (kind === 'text') {
      base.name = 'Zone de texte';
      base.layout = { x: 0.3, y: 0.42, width: 0.4, height: 0.12, rotation: 0 };
      base.content = { text: 'Saisissez votre texte', paragraphs: textFromPlain('Saisissez votre texte') };
      base.style = defaultTextStyle(18);
    } else if (kind === 'shape') {
      base.name = 'Forme';
      base.detection = { detected: false, origin: 'user-inserted' };
      base.layout = { x: 0.4, y: 0.35, width: 0.2, height: 0.3, rotation: 0 };
      base.content = { shapeType: 'rect' };
      base.style = { fill: '#DCE6F5', stroke: '#24528F', strokeWidthPt: 1 };
    } else if (kind === 'image') {
      base.name = 'Image';
      base.detection = { detected: false, origin: 'user-inserted' };
      base.content = { src: null, alt: '', fileName: null };
      base.style = { objectFit: 'contain' };
    }
    if (overrides && isPlainObject(overrides)) {
      Object.keys(overrides).forEach(function (k) {
        if (k !== 'elementId' && k !== 'kind') base[k] = clone(overrides[k]);
      });
    }
    // texte poc-2 : un contenu fourni en texte brut reçoit ses paragraphes (zone simple)
    if (kind === 'text' && isPlainObject(base.content) && typeof base.content.text === 'string' && !Array.isArray(base.content.paragraphs)) {
      base.content.paragraphs = textFromPlain(base.content.text);
    }
    return base;
  }

  function defaultChartStyle(seriesKeys, title) {
    var seriesStyles = {};
    seriesKeys.forEach(function (key, i) {
      seriesStyles[key] = {
        color: contracts.CHART_PALETTE[i] || contracts.CHART_OTHER_COLOR,
        lineWidthPt: 2,
        showMarkers: false
      };
    });
    return {
      title: title || null,
      showTitle: true,
      showLegend: seriesKeys.length > 1,
      legendPosition: 'bottom',
      fontFamily: 'Calibri',
      fontSizePt: 11,
      background: null,
      showGridlines: true,
      axisX: { show: true, title: null, timeScale: 'index', format: { kind: 'date', decimals: 0, currency: null } },   // P12-26A : espacement régulier (index). time = proportionnel, seulement si enregistré.
      axisY: { show: true, title: null, min: null, max: null, format: { kind: 'number', decimals: 1, currency: null } },
      seriesStyles: seriesStyles
    };
  }

  function defaultTableStyle(columnKeys, formats) {
    var columnStyles = {};
    columnKeys.forEach(function (key) {
      var f = (formats && formats[key]) || { kind: 'text', decimals: 0, currency: null };
      columnStyles[key] = { align: f.kind === 'text' ? 'left' : 'right', widthRatio: null, format: clone(f) };
    });
    // P5-05 (BUG 10) : tableau neuf entièrement neutre — fond blanc opaque, texte noir, quadrillage noir simple, sans
    // thème, sans en-tête ni bandes ; toutes les cellules (et celles ajoutées ensuite) suivent les mêmes règles
    return {
      fontFamily: 'Calibri',
      fontSizePt: 11,
      bodyBackground: '#FFFFFF',
      bodyColor: '#000000',
      borderColor: '#000000',
      border: { widthPt: 0.75, dash: 'solid', inner: 'all', outer: true },
      zebra: false,
      showHeader: false,
      columnStyles: columnStyles
    };
  }

  function defaultTextStyle(sizePt, extra) {
    var s = {
      fontFamily: 'Calibri', fontSizePt: sizePt, bold: false, italic: false, underline: false,
      color: '#101828', align: 'left', verticalAlign: 'top', background: null
    };
    if (extra) Object.keys(extra).forEach(function (k) { s[k] = extra[k]; });
    return s;
  }

  /** Modèle enregistré localement (« Enregistrer le modèle », POC). */
  function createTemplate(project, name) {
    return {
      templateId: createId('template'),
      name: name || project.name,
      isMock: false,
      sourceProjectId: project.projectId,
      savedAt: nowIso(),
      snapshot: clone(project)
    };
  }

  /* --- Contexte du panneau droit (UI_CONTRACTS.md § 9) ----------------------- */

  /**
   * @param lookup {{getSeries:function(string):Series|null, getUniverse:function(string):Universe|null}}
   * @returns PanelContext | null si la slide ou l'élément n'existe pas.
   */
  function buildPanelContext(project, slideId, elementId, lookup) {
    var s = findSlide(project, slideId);
    if (!s) return null;
    var idx = -1;
    for (var i = 0; i < s.slide.elements.length; i++) {
      if (s.slide.elements[i].elementId === elementId) { idx = i; break; }
    }
    if (idx === -1) return null;
    var element = clone(s.slide.elements[idx]);
    var seriesById = {};
    var universesById = {};
    element.bindings.forEach(function (b) {
      if (b.seriesId && lookup && typeof lookup.getSeries === 'function') {
        var ser = lookup.getSeries(b.seriesId);
        if (ser) seriesById[b.seriesId] = ser;
      }
      if (b.universeId && lookup && typeof lookup.getUniverse === 'function') {
        var uni = lookup.getUniverse(b.universeId);
        if (uni) universesById[b.universeId] = uni;
      }
    });
    return {
      projectId: project.projectId,
      slideId: slideId,
      slideNumber: s.index + 1,
      elementNumber: idx + 1,
      element: element,
      seriesById: seriesById,
      universesById: universesById,
      readOnly: false
    };
  }

  /* --- Validation poc-2 (contrat § 9) : objets nouveaux et invariants ------------ */

  var KEY_PATTERN = /^[A-Za-z0-9_-]{1,64}$/;
  var DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
  var CURRENCY_PATTERN = /^[A-Z]{3}$/;
  // G8 : mêmes formes que le serveur (trame/projets.py : _DATA_URI à l'enregistrement, NOM_IMAGE ensuite)
  var IMAGE_DATA_PATTERN = /^data:image\/(png|jpeg|jpg|gif|webp|svg\+xml);base64,/;
  var IMAGE_FILE_PATTERN = /^api\/images\/[0-9a-f]{24}\.(png|jpg|gif|webp|svg)$/;
  function isTrameImageSrc(v) { return typeof v === 'string' && (IMAGE_DATA_PATTERN.test(v) || IMAGE_FILE_PATTERN.test(v)); }
  var FONT_FORBIDDEN = ['"', String.fromCharCode(92), '<', '>', '{', '}', ';'];
  function isNum(v) { return typeof v === 'number' && isFinite(v); }
  function inRange(v, min, max) { return isNum(v) && v >= min && v <= max; }
  function isInt(v) { return isNum(v) && Math.floor(v) === v; }
  function isBool(v) { return v === true || v === false; }
  function isFontName(v) {
    return typeof v === 'string' && Array.from(v).length >= 1 && Array.from(v).length <= contracts.POC2.LIMITS.fontNameMaxLength &&   // points de code (parité trame/poc2.py › _police)
      FONT_FORBIDDEN.every(function (c) { return v.indexOf(c) === -1; });
  }
  /** Objet simple dont les clés appartiennent à la liste ; signale chaque clé inconnue. */
  function onlyKeys(obj, allowed, where, push) {
    if (!isPlainObject(obj)) { push(where + ' : objet attendu.'); return false; }
    Object.keys(obj).forEach(function (k) { if (allowed.indexOf(k) === -1) push(where + ' : clé inconnue « ' + k + ' ».'); });
    return true;
  }
  function checkOpt(obj, key, test, where, message, push) {
    if (hasOwn(obj, key) && !isBlank(obj[key]) && !test(obj[key])) push(where + ' : ' + key + ' ' + message);
  }
  /** Chemins des nombres non finis d'un nœud (G9). */
  function nonFinite(node, path, out) {
    if (typeof node === 'number') { if (!isFinite(node)) out.push(path || '(racine)'); return out; }
    if (Array.isArray(node)) { node.forEach(function (x, i) { nonFinite(x, path + '[' + i + ']', out); }); return out; }
    if (isPlainObject(node)) Object.keys(node).forEach(function (k) { nonFinite(node[k], path ? path + '.' + k : k, out); });
    return out;
  }
  /** Feuilles couleur (COLOR_KEY) non conformes d'un nœud : [{ path, value }]. */
  function badColors(node, path, out) {
    if (Array.isArray(node)) { node.forEach(function (x, i) { badColors(x, path + '[' + i + ']', out); }); return out; }
    if (!isPlainObject(node)) return out;
    Object.keys(node).forEach(function (k) {
      var v = node[k], p = path ? path + '.' + k : k;
      if (COLOR_KEY.test(k) && v !== null && typeof v !== 'object' && !(typeof v === 'string' && HEX_COLOR.test(v))) out.push({ path: p, value: v });
      else if (v && typeof v === 'object') badColors(v, p, out);
    });
    return out;
  }
  function validateFormatObject(f, where, push, allowUnit) {
    if (!onlyKeys(f, allowUnit ? ['kind', 'decimals', 'currency', 'percentBasis', 'auto', 'displayUnit'] : ['kind', 'decimals', 'currency', 'percentBasis', 'auto'], where, push)) return;   // auto : P7-20 (D3), format déduit ; displayUnit : P12-27 (cellules et colonnes de tableau seulement)
    if (hasOwn(f, 'displayUnit') && (contracts.DISPLAY_UNITS.indexOf(f.displayUnit) === -1 || ['number', 'currency'].indexOf(f.kind) === -1)) push(where + ' : displayUnit k, M ou Md attendu, réservé aux formats Nombre et Devise.');
    if (hasOwn(f, 'auto') && typeof f.auto !== 'boolean') push(where + ' : auto : booléen attendu.');
    if (hasOwn(f, 'percentBasis') && (f.percentBasis !== 'fraction' || f.kind !== 'percent')) push(where + ' : percentBasis fraction réservé au pourcentage.');
    if (contracts.FORMAT_KINDS.indexOf(f.kind) === -1) push(where + ' : kind invalide « ' + f.kind + ' ».');
    if (!isInt(f.decimals) || f.decimals < 0 || f.decimals > contracts.POC2.LIMITS.decimalsMax) push(where + ' : decimals entier de 0 à 6 attendu.');
    if (f.currency !== null && !(typeof f.currency === 'string' && CURRENCY_PATTERN.test(f.currency))) push(where + ' : currency : code ISO 4217 ou null attendu.');
  }
  /* Phase 6 (P6-17 à P6-19) : champ dynamique d'un texte (passage U+FFFC). Champ numérique : valeur brute (nombre ou
     null) + format d'affichage, liaison DataLoader facultative (sa règle de date est sur la liaison). Champ Date
     interne : valeur AAAA-MM-JJ calculée par sa dateRule, sans liaison ni série. Validé à l'identique par trame/poc2.py. */
  var FIELD_ID_PATTERN = /^[A-Za-z0-9_-]{1,64}$/;
  function printableSuffix(v) {
    if (typeof v !== 'string' || v.length < 1 || v.length > contracts.POC2.TEXT_FIELD_SUFFIX_MAX || v.trim() !== v) return false;
    for (var i = 0; i < v.length; i++) { var code = v.charCodeAt(i); if (code < 32 || code === 127 || v[i] === '<' || v[i] === '>') return false; }
    return true;
  }
  function checkFieldDateRule(rule, w, push) {
    var P = contracts.POC2;
    if (!isPlainObject(rule) || P.TEXT_FIELD_DATE_RULES.indexOf(rule.kind) === -1) { push(w + ' : dateRule du champ Date : report, offset, ytd, fixed ou calendar attendu.'); return; }
    if (rule.kind === 'calendar') {
      var keys = rule.direction === 'present' ? ['kind', 'direction'] : ['kind', 'direction', 'n', 'unit'];
      if (['past', 'present', 'future'].indexOf(rule.direction) === -1) push(w + ' : dateRule.direction : past, present ou future attendu.');
      else if (!sameKeys(rule, keys)) push(w + ' : dateRule calendar attend ' + keys.join(', ') + '.');
      else if (rule.direction !== 'present' && !(isInt(rule.n) && rule.n >= 1 && rule.n <= DATE_RULE_MAX_N)) push(w + ' : dateRule.n : entier de 1 à ' + DATE_RULE_MAX_N + ' attendu.');
      else if (rule.direction !== 'present' && ['days', 'weeks', 'months', 'years'].indexOf(rule.unit) === -1) push(w + ' : dateRule.unit : days, weeks, months ou years attendu.');
      return;
    }
    if (!sameKeys(rule, DATE_RULE_KEYS[rule.kind].concat(rule.kind !== 'fixed' && hasOwn(rule, 'reference') ? ['reference'] : []))) push(w + ' : dateRule « ' + rule.kind + ' » attend exactement ' + DATE_RULE_KEYS[rule.kind].join(', ') + (rule.kind === 'fixed' ? '' : ' (+ reference facultative)') + '.');
    else if (hasOwn(rule, 'reference') && !isIsoDay(rule.reference)) push(w + ' : dateRule.reference : date AAAA-MM-JJ attendue.');
    else if (rule.kind === 'fixed' && !isIsoDay(rule.date)) push(w + ' : dateRule.date : date AAAA-MM-JJ attendue.');
    else if (rule.kind === 'offset' && !(isInt(rule.n) && rule.n >= 0 && rule.n <= DATE_RULE_MAX_N)) push(w + ' : dateRule.n : entier de 0 à ' + DATE_RULE_MAX_N + ' attendu.');
    else if (rule.kind === 'offset' && DATE_RULE_UNITS.indexOf(rule.unit) === -1) push(w + ' : dateRule.unit : days, months ou years attendu.');
  }
  function validateTextField(f, wr, push, seen) {
    var P = contracts.POC2;
    if (!isPlainObject(f)) { push(wr + ' : field objet attendu.'); return; }
    if (!onlyKeys(f, P.TEXT_FIELD_KEYS, wr + ', field', push)) return;
    if (!hasOwn(f, 'value') || !hasOwn(f, 'format') || !hasOwn(f, 'bindingId')) { push(wr + ' : field : value, format et bindingId requis.'); return; }
    if (hasOwn(f, 'fieldId')) {
      if (typeof f.fieldId !== 'string' || !FIELD_ID_PATTERN.test(f.fieldId)) push(wr + ' : fieldId : 1 à 64 caractères A-Z, a-z, 0-9, _ ou - attendus.');
      else if (hasOwn(seen, f.fieldId)) push(wr + ' : fieldId « ' + f.fieldId + ' » déjà utilisé dans cette zone.');
      else seen[f.fieldId] = true;
    }
    if (!(f.bindingId === null || (typeof f.bindingId === 'string' && f.bindingId.length))) push(wr + ' : bindingId non vide ou null attendu.');
    var fmt = f.format;
    if (!isPlainObject(fmt)) { push(wr + ', field.format : objet attendu.'); return; }
    if (fmt.kind === 'date') {
      if (!sameKeys(fmt, ['kind', 'decimals', 'currency', 'pattern'])) push(wr + ', field.format : champ Date : kind, decimals, currency et pattern attendus.');
      else if (fmt.decimals !== 0 || fmt.currency !== null) push(wr + ', field.format : champ Date : decimals 0 et currency null attendus.');
      else if (P.TEXT_FIELD_DATE_PATTERNS.indexOf(fmt.pattern) === -1) push(wr + ', field.format : format de date inconnu « ' + String(fmt.pattern).slice(0, 20) + ' ».');
      if (!(f.value === null || isIsoDay(f.value))) push(wr + ' : champ Date : valeur AAAA-MM-JJ ou null attendue.');
      if (f.bindingId !== null) push(wr + ' : un champ Date interne ne porte pas de liaison.');
      if (!hasOwn(f, 'dateRule')) push(wr + ' : dateRule requise pour un champ Date.');
      else checkFieldDateRule(f.dateRule, wr, push);
      return;
    }
    if (hasOwn(f, 'dateRule')) push(wr + ' : dateRule réservée aux champs Date (la règle d\'une valeur DataLoader est sur sa liaison).');
    if (f.value !== null && !(typeof f.value === 'number' && Number.isFinite(f.value) && Math.abs(f.value) <= Number.MAX_SAFE_INTEGER)) push(wr + ' : valeur numérique finie ou null attendue, magnitude maximale 9007199254740991.');
    if (!onlyKeys(fmt, P.TEXT_FIELD_NUMBER_KEYS, wr + ', field.format', push)) return;
    if (!hasOwn(fmt, 'kind') || !hasOwn(fmt, 'decimals') || !hasOwn(fmt, 'currency')) { push(wr + ', field.format : format numérique complet attendu.'); return; }
    validateFormatObject({ kind: fmt.kind, decimals: fmt.decimals, currency: fmt.currency }, wr + ', field.format', push);
    if (hasOwn(fmt, 'percentBasis') && (fmt.percentBasis !== 'fraction' || fmt.kind !== 'percent')) push(wr + ', field.format : percentBasis fraction réservé au pourcentage.');
    if (P.TEXT_FIELD_NUMBER_KINDS.indexOf(fmt.kind) === -1) push(wr + ' : format numérique attendu.');
    if (fmt.kind === 'currency' && !fmt.currency) push(wr + ' : devise requise.');
    checkOpt(fmt, 'thousands', isBool, wr + ', field.format', ': booléen attendu.', push);
    checkOpt(fmt, 'plusSign', isBool, wr + ', field.format', ': booléen attendu.', push);
    if (hasOwn(fmt, 'suffix') && !printableSuffix(fmt.suffix)) push(wr + ', field.format : suffix : 1 à ' + P.TEXT_FIELD_SUFFIX_MAX + ' caractères imprimables, sans espace aux bords ni < >.');
  }
  function validateRunStyle(st, where, push) {
    var P = contracts.POC2;
    if (!onlyKeys(st, P.RUN_STYLE_KEYS, where + ', style', push)) return;
    checkOpt(st, 'fontFamily', isFontName, where, ': police invalide.', push);
    checkOpt(st, 'fontSizePt', function (v) { return inRange(v, contracts.LIMITS.fontSizePtMin, contracts.LIMITS.fontSizePtMax); }, where, ': taille hors bornes (1 à 4 000 pt).', push);
    ['bold', 'italic', 'underline', 'strike', 'shadow'].forEach(function (k) { checkOpt(st, k, isBool, where, ': booléen attendu.', push); });
    checkOpt(st, 'baseline', function (v) { return P.BASELINES.indexOf(v) !== -1; }, where, ': super ou sub attendu.', push);
    checkOpt(st, 'letterSpacingPt', function (v) { return inRange(v, P.LIMITS.letterSpacingPtMin, P.LIMITS.letterSpacingPtMax); }, where,
      ': espacement des caractères hors bornes (' + P.LIMITS.letterSpacingPtMin + ' à ' + P.LIMITS.letterSpacingPtMax + ' pt).', push);
  }
  /**
   * Style de zone d'un texte (v1.4) : valeurs des clés connues contrôlées (types, énumérations). Une clé inconnue reste
   * tolérée, comme avant v1.4 : la refuser rendrait illisible un projet ancien qui en porterait une (aucune relevée sur
   * 12 107 zones de projets réels, mais l'atelier ne la refusait pas). Couleurs : règle G3.
   */
  function validateTextZoneStyle(st, where, push) {
    var P = contracts.POC2, w = where + ' : style';
    if (isBlank(st)) return;
    if (!isPlainObject(st)) { push(w + ' : objet attendu.'); return; }
    checkOpt(st, 'fontFamily', isFontName, w, ': police invalide.', push);
    checkOpt(st, 'fontSizePt', function (v) { return inRange(v, contracts.LIMITS.fontSizePtMin, contracts.LIMITS.fontSizePtMax); }, w, ': taille hors bornes (1 à 4 000 pt).', push);
    ['bold', 'italic', 'underline'].forEach(function (k) { checkOpt(st, k, isBool, w, ': booléen attendu.', push); });
    checkOpt(st, 'align', function (v) { return contracts.TEXT_ALIGNS.indexOf(v) !== -1; }, w, ': left, center, right ou justify attendu.', push);
    checkOpt(st, 'verticalAlign', function (v) { return contracts.VERTICAL_ALIGNS.indexOf(v) !== -1; }, w, ': top, middle ou bottom attendu.', push);
    checkOpt(st, 'textDirection', function (v) { return P.TEXT_DIRECTIONS.indexOf(v) !== -1; }, w, ': horizontal, rotate90, rotate270 ou stacked attendu.', push);
    if (!isBlank(st.textMarginsPt) && onlyKeys(st.textMarginsPt, ['left', 'right', 'top', 'bottom'], w + '.textMarginsPt', push)) {
      ['left', 'right', 'top', 'bottom'].forEach(function (k) {
        if (!inRange(st.textMarginsPt[k], 0, 5000)) push(w + '.textMarginsPt.' + k + ' : de 0 à 5 000 pt attendu.');
      });
    }
  }
  function validateList(list, where, push) {
    var P = contracts.POC2, L = P.LIMITS;
    if (!isPlainObject(list) || P.LIST_TYPES.indexOf(list.type) === -1) { push(where + ' : list.type doit valoir bullet ou number.'); return; }
    var w = where + ', liste';
    if (list.type === 'bullet') {
      if (!onlyKeys(list, P.BULLET_KEYS, w, push)) return;
      checkOpt(list, 'char', function (v) { return typeof v === 'string' && Array.from(v).length === 1 && v.trim() !== ''; }, w, ': un seul caractère visible attendu.', push);
      checkOpt(list, 'font', isFontName, w, ': police invalide.', push);
      checkOpt(list, 'sizeRatio', function (v) { return inRange(v, L.bulletSizeRatioMin, L.bulletSizeRatioMax); }, w, ': de 0,25 à 4 attendu.', push);
    } else {
      if (!onlyKeys(list, P.NUMBER_KEYS, w, push)) return;
      checkOpt(list, 'format', function (v) { return P.NUMBER_FORMATS.indexOf(v) !== -1; }, w, ': format de numérotation inconnu.', push);
      checkOpt(list, 'start', function (v) { return isInt(v) && v >= 1 && v <= L.numberStartMax; }, w, ': entier de 1 à 9999 attendu.', push);
    }
  }
  function validateTextElement(el, where, push) {
    var P = contracts.POC2, L = P.LIMITS, c = el.content;
    validateTextZoneStyle(el.style, where, push);
    if (isPlainObject(el.style)) validateFrameBorder(el.style.frameBorder, where, push);   // P9-03
    if (!isPlainObject(c) || !Array.isArray(c.paragraphs)) { push(where + ' : content.paragraphs obligatoire en poc-2.'); return; }
    if (typeof c.text !== 'string') push(where + ' : content.text (projection des paragraphes) manquant.');
    var ps = c.paragraphs, chars = 0, fieldIds = {};
    if (ps.length < 1 || ps.length > L.paragraphs) push(where + ' : de 1 à ' + L.paragraphs + ' paragraphes attendus.');
    ps.forEach(function (p, i) {
      var w = where + ' : paragraphe ' + (i + 1);
      if (!onlyKeys(p, P.PARAGRAPH_KEYS, w, push)) return;
      if (!Array.isArray(p.runs) || p.runs.length < 1 || p.runs.length > L.runsPerParagraph) {
        push(w + ' : de 1 à ' + L.runsPerParagraph + ' passages attendus.');
      } else {
        p.runs.forEach(function (r, j) {
          var wr = w + ', passage ' + (j + 1);
          if (!onlyKeys(r, ['text', 'style', 'field'], wr, push)) return;
          if (hasOwn(r, 'field')) {
            if (r.text !== '\uFFFC') push(wr + ' : un champ numérique occupe un caractère objet U+FFFC.');
            validateTextField(r.field, wr, push, fieldIds);
          }
          if (typeof r.text !== 'string') { push(wr + ' : texte attendu.'); } else {
            chars += r.text.length;
            if (r.text.indexOf('\r') !== -1) push(wr + ' : retour chariot interdit.');
            if (r.text === '' && p.runs.length > 1) push(wr + ' : passage vide (seul le passage unique d\'un paragraphe vide est permis).');
          }
          validateRunStyle(r.style, wr, push);
        });
      }
      if (!hasOwn(p, 'level') || !isInt(p.level) || p.level < 0 || p.level > L.levelMax) push(w + ' : niveau hors bornes (0 à 8).');
      if (!hasOwn(p, 'list')) push(w + ' : list obligatoire (null ou liste).');
      else if (p.list !== null) validateList(p.list, w, push);
      checkOpt(p, 'align', function (v) { return contracts.TEXT_ALIGNS.indexOf(v) !== -1; }, w, ': alignement inconnu.', push);
      if (!isBlank(p.indent) && (!onlyKeys(p.indent, ['leftPt', 'firstLinePt'], w + ', indent', push) ||
          !inRange(p.indent.leftPt, 0, L.indentLeftPtMax) || !inRange(p.indent.firstLinePt, L.firstLinePtMin, L.firstLinePtMax))) {
        push(w + ' : indent attendu { leftPt 0–800, firstLinePt −400–400 }.');
      }
      ['spaceBeforePt', 'spaceAfterPt'].forEach(function (k) { checkOpt(p, k, function (v) { return inRange(v, 0, L.spacePtMax); }, w, ': de 0 à 200 pt attendu.', push); });
      if (!isBlank(p.lineSpacing)) {
        var ls = p.lineSpacing;
        var okLs = onlyKeys(ls, ['mode', 'value'], w + ', lineSpacing', push) &&
          ((ls.mode === 'multiple' && inRange(ls.value, L.lineMultipleMin, L.lineMultipleMax)) ||
           (ls.mode === 'exact' && inRange(ls.value, L.lineExactMin, L.lineExactMax)));
        if (!okLs) push(w + ' : lineSpacing attendu { mode: multiple 0,5–5 | exact 1–400 pt }.');
      }
    });
    if (chars > L.textChars) push(where + ' : plus de ' + L.textChars + ' caractères dans la zone.');
    if (typeof c.text === 'string' && c.text !== textToPlain(ps)) push(where + ' : content.text ne correspond pas aux paragraphes (projection attendue).');
  }
  /** P9-03 : style.frameBorder (texte, graphique). Toutes les clés sont obligatoires quand l'objet est présent ;
   *  enabled false garde les réglages (ON/OFF sans perte). Mêmes règles que trame/poc2.py (_CADRE). */
  function validateFrameBorder(fb, where, push) {
    var P = contracts.POC2, w = where + ' : style.frameBorder';
    if (isBlank(fb)) return;
    if (!onlyKeys(fb, P.FRAME_BORDER_KEYS, w, push)) return;
    P.FRAME_BORDER_KEYS.forEach(function (k) { if (!hasOwn(fb, k) || fb[k] === null) push(w + ' : ' + k + ' obligatoire.'); });
    if (hasOwn(fb, 'enabled') && fb.enabled !== null && !isBool(fb.enabled)) push(w + ' : enabled booléen attendu.');
    if (hasOwn(fb, 'sides') && fb.sides !== null && onlyKeys(fb.sides, P.BORDER_SIDES, w + '.sides', push)) {
      P.BORDER_SIDES.forEach(function (c) { if (!isBool(fb.sides[c])) push(w + '.sides : ' + c + ' booléen obligatoire.'); });
    }
    if (hasOwn(fb, 'widthPt') && fb.widthPt !== null && !(inRange(fb.widthPt, 0, P.LIMITS.borderWidthPtMax) && fb.widthPt > 0)) push(w + ' : widthPt de plus de 0 à 6 pt attendu.');
    if (hasOwn(fb, 'dash') && fb.dash !== null && P.BORDER_DASHES.indexOf(fb.dash) === -1) push(w + ' : dash solid, dashed ou dotted attendu.');
  }
  function validateBorderSide(b, where, push) {
    var P = contracts.POC2;
    if (!onlyKeys(b, ['widthPt', 'dash', 'color'], where, push)) return;
    if (!inRange(b.widthPt, 0, P.LIMITS.borderWidthPtMax)) push(where + ' : widthPt de 0 à 6 attendu.');
    if (P.BORDER_DASHES.indexOf(b.dash) === -1) push(where + ' : dash solid, dashed ou dotted attendu.');
    if (!hasOwn(b, 'color')) push(where + ' : color obligatoire (#RRGGBB ou null).');
  }
  function validateCellStyle(cs, where, push, header) {
    var P = contracts.POC2;
    if (!onlyKeys(cs, P.CELL_STYLE_KEYS, where, push)) return;
    // v1.5 (proposition) : format numérique propre à une cellule du corps (prime sur celui de la colonne) ; pas d'en-tête
    if (header && hasOwn(cs, 'format')) push(where + ' : format non permis sur un en-tête (format de cellule : corps du tableau seulement).');
    else if (!isBlank(cs.format)) validateFormatObject(cs.format, where + ', format', push, true);
    if (header && hasOwn(cs, 'percentRestore')) push(where + ' : percentRestore non permis sur un en-tête.');
    else if (!isBlank(cs.percentRestore) && onlyKeys(cs.percentRestore, ['format', 'source'], where + ', percentRestore', push)) {
      validateFormatObject(cs.percentRestore.format, where + ', percentRestore.format', push, true);
      if (['cell', 'column', 'null'].indexOf(cs.percentRestore.source) === -1) push(where + ' : origine de percentRestore invalide.');
    }
    ['bold', 'italic', 'underline', 'wrap'].forEach(function (k) { checkOpt(cs, k, isBool, where, ': booléen attendu.', push); });
    checkOpt(cs, 'fontSizePt', function (v) { return inRange(v, contracts.LIMITS.fontSizePtMin, contracts.LIMITS.fontSizePtMax); }, where, ': taille hors bornes (1 à 4 000 pt).', push);
    checkOpt(cs, 'highlightColor', function (v) { return typeof v === 'string' && HEX_COLOR.test(v); }, where, ': couleur de surlignage #RRGGBB ou null attendue.', push);   // P10-17
    checkOpt(cs, 'align', function (v) { return P.CELL_ALIGNS.indexOf(v) !== -1; }, where, ': left, center ou right attendu.', push);
    checkOpt(cs, 'verticalAlign', function (v) { return contracts.VERTICAL_ALIGNS.indexOf(v) !== -1; }, where, ': top, middle ou bottom attendu.', push);
    checkOpt(cs, 'fontFamily', isFontName, where, ': police invalide.', push);   // v1.3 : police par cellule
    if (!isBlank(cs.paddingPt)) validatePadding(cs.paddingPt, where + ', paddingPt', push);
    if (!isBlank(cs.borders) && onlyKeys(cs.borders, P.BORDER_SIDES, where + ', borders', push)) {
      P.BORDER_SIDES.forEach(function (side) { if (!isBlank(cs.borders[side])) validateBorderSide(cs.borders[side], where + ', borders.' + side, push); });
    }
  }
  /** P7-20 (D1) : marges intérieures { top, right, bottom, left } en pt, de 0 à 100, les quatre côtés requis (poc2._MARGES). */
  function validatePadding(p, where, push) {
    if (!onlyKeys(p, ['top', 'right', 'bottom', 'left'], where, push)) return;
    ['top', 'right', 'bottom', 'left'].forEach(function (k) {
      if (!inRange(p[k], 0, contracts.POC2.LIMITS.cellPaddingPtMax)) push(where + '.' + k + ' : de 0 à 100 pt attendu.');
    });
  }
  /** P10-21 : trace FACULTATIVE du thème appliqué (theme-apply.js) — style.appliedTheme = { kind, id, owned: [{ p, h, o?, v }] } ; parité trame/poc2.py. */
  var APPLIED_THEME_ID = /^[a-z0-9-]{1,64}$/, APPLIED_THEME_MAX = 50000;
  /* Contre-audit V108 : LISTE BLANCHE des chemins de style qu'un thème peut écrire (et donc restaurer), par genre ; '*' = clé locale
     (rowKey, columnKey, seriesKey, sliceKey). Tout autre chemin est refusé : données, bornes / formats / titres d'axes, dates, séries,
     contenu, et segments __proto__ / prototype / constructor. Parité exacte : trame/poc2.py › _CHEMINS_THEME_APPLIQUE. */
  var THEME_TEXT_KEYS = ['fontFamily', 'fontSizePt', 'bold', 'italic', 'underline', 'color', 'highlightColor', 'align'];
  var APPLIED_THEME_PATHS = {
    table: [[['cellStyles'], '*', '*', ['background', 'color', 'bold', 'fontSizePt', 'align', 'borders', 'fontFamily']]],
    chart: [
      [['background', 'backgroundOpacity', 'frameBorder', 'fontFamily', 'fontSizePt', 'gapWidthPct', 'showGridlines']],
      [['titleStyle', 'legendStyle'], THEME_TEXT_KEYS],
      [['axisX', 'axisY'], ['labelStyle'], THEME_TEXT_KEYS],
      [['plotArea'], ['background', 'opacity', 'frameBorder']],
      [['gridlines'], ['value'], ['color', 'widthPt', 'dash', 'intensity']],
      [['gridlines'], ['category'], ['show', 'color', 'widthPt', 'dash', 'intensity']],
      [['dataLabels'], ['show', 'position', 'content', 'fontSizePt', 'color', 'lastPointOnly', 'hideAll']],
      [['description'], ['show', 'position']],
      [['description'], ['style'], THEME_TEXT_KEYS],
      [['seriesStyles'], '*', ['color', 'lineWidthPt', 'showMarkers', 'markerSizePt']],
      [['sliceStyles'], '*', ['color']]
    ]
  };
  function appliedThemePathOk(kind, p) {
    var pats = (kind === 'table' || kind === 'chart') ? APPLIED_THEME_PATHS[kind] : null;
    if (!pats || !Array.isArray(p)) return false;
    return pats.some(function (pat) {
      return pat.length === p.length && pat.every(function (seg, i) {
        var k = p[i];
        if (typeof k !== 'string' || FORBIDDEN_SEGMENTS.indexOf(k) !== -1) return false;
        return seg === '*' ? KEY_PATTERN.test(k) : seg.indexOf(k) !== -1;
      });
    });
  }
  function validateAppliedTheme(at, kind, where, push) {
    if (isBlank(at)) return;
    var w = where + ' : style.appliedTheme';
    if (!isPlainObject(at) || !sameKeys(at, ['kind', 'id', 'owned'])) { push(w + ' : { kind, id, owned } attendu.'); return; }
    if (at.kind !== kind) push(w + '.kind : « ' + kind + ' » attendu.');
    if (typeof at.id !== 'string' || !APPLIED_THEME_ID.test(at.id)) push(w + '.id : identifiant de thème attendu.');
    if (!Array.isArray(at.owned) || at.owned.length > APPLIED_THEME_MAX) { push(w + '.owned : liste de ' + APPLIED_THEME_MAX + ' écritures au plus attendue.'); return; }
    at.owned.some(function (x, i) {
      var ok = isPlainObject(x) && Array.isArray(x.p) && typeof x.h === 'boolean' && sameKeys(x, x.h ? ['p', 'h', 'o', 'v'] : ['p', 'h', 'v']);
      if (!ok) { push(w + '.owned[' + i + '] : { p, h, o?, v } attendu.'); return true; }
      if (!appliedThemePathOk(kind, x.p)) { push(w + '.owned[' + i + '].p : chemin de style non autorisé pour un thème.'); return true; }
      return false;
    });
  }
  /* P10-18 : métadonnée de tri facultative (absente = aucun tri, projets anciens inchangés). originalOrder : rowKeys
     uniques (une clé de ligne supprimée depuis est tolérée et ignorée) ; last / auto : { columnKey, direction asc|desc }
     ou null (colonne supprimée depuis : tolérée, règle alors inexécutable et signalée). Jamais exportée. */
  function validateTableSort(s, w, push) {
    if (isBlank(s)) return;
    if (!onlyKeys(s, ['originalOrder', 'last', 'auto', 'headerRows'], w, push)) return;
    ['originalOrder', 'headerRows'].forEach(function (k) {   // P10-18 D1 : headerRows = lignes d'en-tête déclarées (fixes au tri)
      var l = s[k];
      if (isBlank(l)) return;
      if (!Array.isArray(l) || l.length > 10000 || l.some(function (x) { return typeof x !== 'string' || !x; })) push(w + '.' + k + ' : liste de rowKey attendue.');
      else if (new Set(l).size !== l.length) push(w + '.' + k + ' : rowKey en double.');
    });
    ['last', 'auto'].forEach(function (k) {
      var r = s[k];
      if (isBlank(r)) return;
      if (!onlyKeys(r, ['columnKey', 'direction'], w + '.' + k, push)) return;
      if (typeof r.columnKey !== 'string' || !r.columnKey) push(w + '.' + k + '.columnKey : columnKey attendu.');
      if (r.direction !== 'asc' && r.direction !== 'desc') push(w + '.' + k + '.direction : asc ou desc attendu.');
    });
  }
  function validateTablePoc2(el, where, push) {
    var P = contracts.POC2, st = el.style || {}, c = el.content || {};
    validateAppliedTheme(st.appliedTheme, 'table', where, push);   // P10-21
    if (!isBlank(st.cellPaddingPt)) validatePadding(st.cellPaddingPt, where + ' : style.cellPaddingPt', push);   // P7-20 (D1)
    checkOpt(st, 'verticalAlign', function (v) { return contracts.VERTICAL_ALIGNS.indexOf(v) !== -1; }, where + ' : style', ': top, middle ou bottom attendu.', push);
    ['bodyBackground', 'bodyBandBackground'].forEach(function (key) {
      checkOpt(st, key, function (v) { return typeof v === 'string' && HEX_COLOR.test(v); }, where + ' : style.' + key, ' : couleur #RRGGBB ou null attendue.', push);
    });
    var cols = (c.columns || []).map(function (x) { return x.columnKey; });
    var rows = (c.rows || []).map(function (x) { return x.rowKey; });
    checkOpt(st, 'headerBold', isBool, where, ': booléen attendu.', push);
    if (!isBlank(st.border) && onlyKeys(st.border, P.BORDER_KEYS, where + ' : style.border', push)) {
      checkOpt(st.border, 'widthPt', function (v) { return inRange(v, 0, P.LIMITS.borderWidthPtMax); }, where + ' : style.border', ': de 0 à 6 attendu.', push);
      checkOpt(st.border, 'dash', function (v) { return P.BORDER_DASHES.indexOf(v) !== -1; }, where + ' : style.border', ': solid, dashed ou dotted attendu.', push);
      checkOpt(st.border, 'inner', function (v) { return P.BORDER_INNER.indexOf(v) !== -1; }, where + ' : style.border', ': none, horizontal ou all attendu.', push);
      checkOpt(st.border, 'outer', isBool, where + ' : style.border', ': booléen attendu.', push);
    }
    if (!isBlank(st.rowStyles) && onlyKeys(st.rowStyles, rows, where + ' : style.rowStyles (clé = rowKey existant)', push)) {
      Object.keys(st.rowStyles).forEach(function (rk) {
        var rs = st.rowStyles[rk], w = where + ' : style.rowStyles.' + rk;
        if (!onlyKeys(rs, P.ROW_STYLE_KEYS, w, push)) return;
        checkOpt(rs, 'bold', isBool, w, ': booléen attendu.', push);
        checkOpt(rs, 'heightPt', function (v) { return inRange(v, P.LIMITS.rowHeightPtMin, P.LIMITS.rowHeightPtMax); }, w, ': de 4 à 400 pt attendu.', push);
        // P8-10 (D2) : hauteur proportionnelle exacte (table-structure.js › resizeFrame), facultative
        checkOpt(rs, 'heightRefPt', function (v) { return inRange(v, 0.0001, 1000000); }, w, ': de 0,0001 à 1 000 000 pt attendu.', push);
      });
    }
    if (!isBlank(st.cellStyles) && onlyKeys(st.cellStyles, rows, where + ' : style.cellStyles (clé = rowKey existant)', push)) {
      Object.keys(st.cellStyles).forEach(function (rk) {
        var w = where + ' : style.cellStyles.' + rk;
        if (!onlyKeys(st.cellStyles[rk], cols, w + ' (clé = columnKey existant)', push)) return;
        Object.keys(st.cellStyles[rk]).forEach(function (ck) { validateCellStyle(st.cellStyles[rk][ck], w + '.' + ck, push); });
      });
    }
    if (!isBlank(st.headerCellStyles) && onlyKeys(st.headerCellStyles, cols, where + ' : style.headerCellStyles (clé = columnKey existant)', push)) {
      Object.keys(st.headerCellStyles).forEach(function (ck) { validateCellStyle(st.headerCellStyles[ck], where + ' : style.headerCellStyles.' + ck, push, true); });
    }
    validateTableSort(c.sort, where + ' : content.sort', push);   // P10-18
    if (!isBlank(st.conditionalRules)) {   // P11-10 : règles conditionnelles (conditional-format.js, même contrôle que poc2.py)
      var CF = global.DeckMaker && global.DeckMaker.conditionalFormat;
      if (CF) CF.validateRules(st.conditionalRules, where + ' : style.conditionalRules', push);
      else push(where + ' : style.conditionalRules : module conditional-format.js non chargé.');
    }
    if (isBlank(c.merges)) return;
    if (!Array.isArray(c.merges)) { push(where + ' : content.merges doit être un tableau.'); return; }
    var covered = {};
    c.merges.forEach(function (m, i) {
      var w = where + ' : fusion ' + (i + 1);
      if (!onlyKeys(m, ['rowKey', 'columnKey', 'rowSpan', 'colSpan'], w, push)) return;
      var r0 = rows.indexOf(m.rowKey), c0 = cols.indexOf(m.columnKey);
      if (r0 === -1 || c0 === -1) { push(w + ' : cellule d\'origine inconnue.'); return; }
      if (!isInt(m.rowSpan) || !isInt(m.colSpan) || m.rowSpan < 1 || m.colSpan < 1 || (m.rowSpan === 1 && m.colSpan === 1)) { push(w + ' : rowSpan et colSpan entiers ≥ 1, l\'un au moins > 1.'); return; }
      if (r0 + m.rowSpan > rows.length || c0 + m.colSpan > cols.length) { push(w + ' : la fusion sort du tableau.'); return; }
      for (var dr = 0; dr < m.rowSpan; dr++) {
        for (var dc = 0; dc < m.colSpan; dc++) {
          var key = rows[r0 + dr] + '|' + cols[c0 + dc];
          if (covered[key]) push(w + ' : chevauche une autre fusion.');
          covered[key] = true;
          if (dr || dc) {
            var cell = c.rows[r0 + dr].cells[cols[c0 + dc]];
            if (cell && ((cell.value !== '' && cell.value !== null) || cell.bindingId !== null)) push(w + ' : cellule couverte ' + key.replace('|', '/') + ' non vide ou reliée.');
          }
        }
      }
    });
  }
  function validateDataLabels(dl, where, isPie, partial, push) {
    var P = contracts.POC2;
    // P10-08 D1 : hideAll (facultatif, réglage GÉNÉRAL seulement) = interrupteur général OFF ; absent sur les anciens graphiques
    if (!onlyKeys(dl, partial ? P.DATA_LABEL_KEYS : P.DATA_LABEL_KEYS.concat(['hideAll']), where, push)) return;
    checkOpt(dl, 'show', isBool, where, ': booléen attendu.', push);
    checkOpt(dl, 'hideAll', isBool, where, ': booléen attendu.', push);
    checkOpt(dl, 'lastPointOnly', isBool, where, ': booléen attendu.', push);
    checkOpt(dl, 'position', function (v) { return P.DATA_LABEL_POSITIONS.indexOf(v) !== -1; }, where, ': position inconnue.', push);
    checkOpt(dl, 'content', function (v) { return P.DATA_LABEL_CONTENTS.indexOf(v) !== -1 && (isPie || v.indexOf('ercent') === -1); }, where,
      ': contenu inconnu (percent et categoryPercent : camembert et anneau seulement).', push);
    checkOpt(dl, 'fontSizePt', function (v) { return inRange(v, contracts.LIMITS.fontSizePtMin, contracts.LIMITS.fontSizePtMax); }, where, ': taille hors bornes.', push);
    checkOpt(dl, 'highlightColor', function (v) { return typeof v === 'string' && HEX_COLOR.test(v); }, where, ': couleur de surlignage #RRGGBB ou null attendue.', push);   // P10-17
    if (!isBlank(dl.format)) validateFormatObject(dl.format, where + '.format', push);
    if (!partial && !hasOwn(dl, 'show')) push(where + ' : show obligatoire.');
  }
  /** P11-29 : trait d'un axe — { show, color, widthPt, dash } facultatifs. Parité : trame/poc2.py › _controler_ligne_axe. */
  function validateAxisLine(l, where, push) {
    if (isBlank(l)) return;
    var w = where + '.line';
    if (!onlyKeys(l, ['show', 'color', 'widthPt', 'dash'], w, push)) return;
    checkOpt(l, 'show', isBool, w, ': booléen attendu.', push);
    if (!isBlank(l.color) && !(typeof l.color === 'string' && HEX_COLOR.test(l.color))) push(w + '.color : #RRGGBB ou null attendue.');
    if (!isBlank(l.widthPt) && !inRange(l.widthPt, 0.25, 6)) push(w + '.widthPt : de 0,25 à 6 pt attendu.');
    if (!isBlank(l.dash) && ['solid', 'dash', 'dot'].indexOf(l.dash) === -1) push(w + '.dash : solid, dash, dot ou null attendu.');
  }
  function validateAxisY2(ax, where, push) {
    if (!onlyKeys(ax, ['show', 'title', 'min', 'max', 'format', 'line'], where, push)) return;
    validateAxisLine(ax.line, where, push);
    if (!isBool(ax.show)) push(where + ' : show booléen obligatoire.');
    if (!isBlank(ax.title) && !(typeof ax.title === 'string' && ax.title.length <= contracts.POC2.LIMITS.axisTitleMaxLength)) push(where + ' : titre trop long ou invalide.');
    if (!(isBlank(ax.min) || isNum(ax.min)) || !(isBlank(ax.max) || isNum(ax.max))) push(where + ' : min et max nombres ou null.');
    else if (isNum(ax.min) && isNum(ax.max) && ax.min >= ax.max) push(where + ' : min doit être inférieur à max.');
    if (!isPlainObject(ax.format)) push(where + ' : format obligatoire.');
    else validateFormatObject(ax.format, where + '.format', push);
  }
  /**
   * P10-03 / P10-05 (extension additive validée le 17/11) : composants internes.
   * style.layout : positions manuelles en fractions de la Chart Area (c:manualLayout, mode edge) ; plot et legend
   * { x, y, w, h } (plot = zone intérieure), title / axisTitleX / axisTitleY { x, y } (coin supérieur gauche). Absent =
   * disposition automatique. style.backgroundOpacity : opacité du fond de la Chart Area (0–1, absente = 1).
   * style.plotArea { background, opacity, frameBorder } : fond, opacité et contour de la Plot Area ; contour natif
   * PowerPoint uniforme (les quatre côtés). Demi-anneau (D9-C, arbitrage du 17/11 : « conserver en sommeil ») :
   * layout et plotArea permis et validés, mais ignorés par le rendu et l'export du demi-anneau ; ils reprennent effet au
   * retour à l'anneau. Mêmes règles que trame/poc2.py (_controler_zones).
   */
  function validateChartZones(st, where, push) {
    var P = contracts.POC2, inUnit = function (v) { return isNum(v) && v >= 0 && v <= 1; };
    if (!isBlank(st.backgroundOpacity) && !inUnit(st.backgroundOpacity)) push(where + ' : style.backgroundOpacity de 0 à 1 attendue.');
    if (!isBlank(st.layout) && onlyKeys(st.layout, P.CHART_LAYOUT_BOXES.concat(P.CHART_LAYOUT_POINTS), where + ' : style.layout', push)) {
      Object.keys(st.layout).forEach(function (k) {
        var b = st.layout[k], w = where + ' : style.layout.' + k, box = P.CHART_LAYOUT_BOXES.indexOf(k) !== -1;
        if (!onlyKeys(b, box ? ['x', 'y', 'w', 'h'] : ['x', 'y'], w, push)) return;
        if (!inUnit(b.x) || !inUnit(b.y)) { push(w + ' : x et y de 0 à 1 attendus.'); return; }
        if (!box) return;
        if (!(isNum(b.w) && b.w > 0 && b.w <= 1) || !(isNum(b.h) && b.h > 0 && b.h <= 1)) push(w + ' : w et h de plus de 0 à 1 attendus.');
        else if (b.x + b.w > 1 + 1e-6 || b.y + b.h > 1 + 1e-6) push(w + ' : le cadre sort de la zone du graphique.');
      });
    }
    if (!isBlank(st.plotArea) && onlyKeys(st.plotArea, P.CHART_PLOT_AREA_KEYS, where + ' : style.plotArea', push)) {
      var pa = st.plotArea;
      if (!isBlank(pa.background) && !(typeof pa.background === 'string' && HEX_COLOR.test(pa.background))) push(where + ' : style.plotArea.background #RRGGBB ou null attendue.');
      if (!isBlank(pa.opacity) && !inUnit(pa.opacity)) push(where + ' : style.plotArea.opacity de 0 à 1 attendue.');
      if (!isBlank(pa.frameBorder)) {
        validateFrameBorder(pa.frameBorder, where + ' : style.plotArea', push);
        var sd = isPlainObject(pa.frameBorder.sides) ? pa.frameBorder.sides : {};
        if (!P.BORDER_SIDES.every(function (c) { return sd[c] === true; })) push(where + ' : style.plotArea.frameBorder : contour natif sur les quatre côtés (sides tous à true).');
      }
    }
  }
  /** P10-06 : style.titleStyle, style.titlePosition, style.description. Mêmes règles que trame/poc2.py (_controler_textes). */
  function validateChartTextStyle(ts, where, push) {
    var P = contracts.POC2;
    if (!onlyKeys(ts, P.CHART_TEXT_STYLE_KEYS, where, push)) return;
    checkOpt(ts, 'fontFamily', isFontName, where, ': police invalide.', push);
    checkOpt(ts, 'fontSizePt', function (v) { return inRange(v, contracts.LIMITS.fontSizePtMin, contracts.LIMITS.fontSizePtMax); }, where, ': taille hors bornes (1 à 4 000 pt).', push);
    ['bold', 'italic', 'underline'].forEach(function (k) { checkOpt(ts, k, isBool, where, ': booléen attendu.', push); });
    ['color', 'highlightColor'].forEach(function (k) { checkOpt(ts, k, function (v) { return typeof v === 'string' && HEX_COLOR.test(v); }, where, ': couleur #RRGGBB ou null attendue.', push); });
    checkOpt(ts, 'align', function (v) { return P.CELL_ALIGNS.indexOf(v) !== -1; }, where, ': left, center ou right attendu.', push);
  }
  function validateChartTexts(st, where, push) {
    var P = contracts.POC2;
    if (!isBlank(st.titleStyle)) validateChartTextStyle(st.titleStyle, where + ' : style.titleStyle', push);
    if (!isBlank(st.legendStyle)) validateChartTextStyle(st.legendStyle, where + ' : style.legendStyle', push);   // P10-07 : style de texte de la légende (facultatif)
    if (!isBlank(st.chartMargins)) {   // P10-10 : marges intérieures du graphique (facultatif ; absent = automatique). Mêmes règles que trame/poc2.py
      var m = st.chartMargins, wm = where + ' : style.chartMargins';
      if (onlyKeys(m, ['mode', 'top', 'right', 'bottom', 'left'], wm, push)) {
        if (['compact', 'large', 'custom'].indexOf(m.mode) === -1) push(wm + ' : mode compact, large ou custom attendu.');
        ['top', 'right', 'bottom', 'left'].forEach(function (k) { if (!(isNum(m[k]) && m[k] >= 0 && m[k] <= 60)) push(wm + '.' + k + ' : nombre de 0 à 60 pt requis.'); });
      }
    }
    if (!isBlank(st.titlePosition) && P.CHART_TEXT_POSITIONS.indexOf(st.titlePosition) === -1) push(where + ' : style.titlePosition top, bottom, left ou right attendu.');
    var d = st.description;
    if (isBlank(d)) return;
    var w = where + ' : style.description';
    if (!onlyKeys(d, P.CHART_DESCRIPTION_KEYS, w, push)) return;
    checkOpt(d, 'show', isBool, w, ': booléen attendu.', push);
    checkOpt(d, 'text', function (v) { return typeof v === 'string' && v.length <= P.CHART_DESCRIPTION_MAX; }, w, ' : texte de 500 caractères au plus attendu.', push);
    if (!isBlank(d.position) && P.CHART_TEXT_POSITIONS.indexOf(d.position) === -1) push(w + ' : position top, bottom, left ou right attendue.');
    if (!isBlank(d.style)) validateChartTextStyle(d.style, w + '.style', push);
  }
  /* P10-11 : style.axisX facultatif — min / max (date ISO si xKind date, nombre sinon), labelFormat (dates, catégories) et
     ticks {mode, keepLast, majorStep, majorUnit, minorStep, minorUnit}. Parité : trame/poc2.py › _controler_axe_x. */
  var AXIS_X_LABEL_FORMATS = { date: ['day', 'monthYear', 'full', 'year'], category: ['full', 'short'] };
  var AXIS_X_UNITS = ['days', 'months', 'years'];
  function isIsoDay(v) {
    if (typeof v !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return false;
    var d = new Date(v + 'T00:00:00Z');
    return !isNaN(d.getTime()) && d.toISOString().slice(0, 10) === v;
  }
  /* P10-12 : style.axisY — bornes min / max (nombre ou null, min < max) et ticks facultatifs {majorStep, minorStep, minorMode}
     (même schéma que l'axe X numérique). Absent = comportement historique. Parité : trame/poc2.py › _controler_axe_y. */
  function validateAxisY(ax, where, push) {
    if (!isPlainObject(ax)) return;
    var w = where + ' : style.axisY';
    validateAxisLine(ax.line, w, push);   // P11-29
    ['min', 'max'].forEach(function (k) { checkOpt(ax, k, isNum, w, ': nombre ou null attendu.', push); });
    if (isNum(ax.min) && isNum(ax.max) && ax.min >= ax.max) push(w + ' : min doit être inférieur à max.');
    if (!isBlank(ax.labelStyle)) validateChartTextStyle(ax.labelStyle, w + '.labelStyle', push);   // P10-15 : apparence des libellés de l'axe (facultatif)
    if (!isBlank(ax.titleStyle)) validateChartTextStyle(ax.titleStyle, w + '.titleStyle', push);   // P10-17 : style du titre de l'axe (facultatif, vocabulaire du titre)
    if (isBlank(ax.ticks)) return;
    var t = ax.ticks;
    if (!onlyKeys(t, ['majorStep', 'minorStep', 'minorMode'], w + '.ticks', push)) return;
    ['majorStep', 'minorStep'].forEach(function (k) { if (!isBlank(t[k]) && !(isNum(t[k]) && t[k] > 0)) push(w + '.ticks.' + k + ' : nombre strictement positif ou null attendu.'); });
    if (!isBlank(t.minorMode) && ['none', 'auto', 'custom'].indexOf(t.minorMode) === -1) push(w + '.ticks.minorMode : none, auto, custom ou null attendu.');
    if (t.minorMode === 'custom' && !(isNum(t.minorStep) && t.minorStep > 0)) push(w + '.ticks.minorMode : custom exige ticks.minorStep (nombre strictement positif).');
  }
  /* P10-13 : style.gridlines { value, category } facultatif — réglages visuels du quadrillage par axe (l'affichage de l'axe des valeurs reste
     style.showGridlines). Absent = rendu historique. Ignoré par les camemberts et anneaux. Parité : trame/poc2.py › _controler_quadrillage. */
  var GRID_KEYS = { value: ['minor', 'color', 'widthPt', 'dash', 'intensity'], category: ['show', 'every', 'minor', 'color', 'widthPt', 'dash', 'intensity'] };
  function validateGridlines(g, where, push) {
    if (isBlank(g)) return;
    var w = where + ' : style.gridlines';
    if (!onlyKeys(g, ['value', 'category'], w, push)) return;
    ['value', 'category'].forEach(function (role) {
      var c = g[role], wr = w + '.' + role;
      if (isBlank(c) || !onlyKeys(c, GRID_KEYS[role], wr, push)) return;
      ['show', 'minor'].forEach(function (k) { checkOpt(c, k, isBool, wr, ': booléen attendu.', push); });
      if (!isBlank(c.every) && !(Number.isInteger(c.every) && c.every >= 1 && c.every <= 1000)) push(wr + '.every : entier de 1 à 1000 attendu.');
      if (!isBlank(c.color) && !(typeof c.color === 'string' && HEX_COLOR.test(c.color))) push(wr + '.color : #RRGGBB ou null attendue.');
      if (!isBlank(c.widthPt) && !inRange(c.widthPt, 0.25, 6)) push(wr + '.widthPt : de 0,25 à 6 pt attendu.');
      if (!isBlank(c.dash) && ['solid', 'dash', 'dot'].indexOf(c.dash) === -1) push(wr + '.dash : solid, dash, dot ou null attendu.');
      if (!isBlank(c.intensity) && ['full', 'medium', 'light'].indexOf(c.intensity) === -1) push(wr + '.intensity : full, medium, light ou null attendu.');
    });
  }
  /* P12-30 : style.axisX.labelLayout (facultatif, axe de dates) = disposition des libellés. Parité : trame/poc2.py › _controler_disposition_x. */
  function validateLabelLayout(l, xKind, w, push) {
    if (isBlank(l)) return;
    if (!isPlainObject(l) || xKind !== 'date') { push(w + ' : objet réservé aux axes de dates.'); return; }
    if (!onlyKeys(l, ['density', 'angle', 'fontSizePt', 'minFontPt'], w, push)) return;
    if (!isBlank(l.density) && ['auto', 'sparse', 'dense'].indexOf(l.density) === -1) push(w + '.density : auto, sparse, dense ou null attendu.');
    if (!isBlank(l.angle) && ['auto', 0, 30, 45, 60].indexOf(l.angle) === -1) push(w + '.angle : auto, 0, 30, 45, 60 ou null attendu.');
    if (!isBlank(l.fontSizePt) && !inRange(l.fontSizePt, 6, 24)) push(w + '.fontSizePt : de 6 à 24 pt ou null attendu.');
    if (!isBlank(l.minFontPt) && !inRange(l.minFontPt, 6, 12)) push(w + '.minFontPt : de 6 à 12 pt ou null attendu.');
  }
  function validateAxisX(ax, xKind, where, push) {
    if (!isPlainObject(ax)) return;
    var w = where + ' : style.axisX';
    validateAxisLine(ax.line, w, push);   // P11-29
    ['min', 'max'].forEach(function (k) {
      var v = ax[k];
      if (xKind === 'date') { if (!isBlank(v) && !isIsoDay(v)) push(w + '.' + k + ' : date ISO AAAA-MM-JJ ou null attendue (xKind date).'); }
      else checkOpt(ax, k, isNum, w, ': nombre ou null attendu.', push);
    });
    if (xKind === 'date' ? (isIsoDay(ax.min) && isIsoDay(ax.max) && !(ax.min < ax.max)) : (isNum(ax.min) && isNum(ax.max) && ax.min >= ax.max)) push(w + ' : min doit être inférieur à max.');
    if (!isBlank(ax.labelFormat) && (AXIS_X_LABEL_FORMATS[xKind] || []).indexOf(ax.labelFormat) === -1) {
      push(w + '.labelFormat : ' + ((AXIS_X_LABEL_FORMATS[xKind] || []).join(', ') || 'non applicable') + ' ou null attendu.');
    }
    if (!isBlank(ax.timeScale) && ax.timeScale !== 'time' && ax.timeScale !== 'index') push(w + '.timeScale : time, index ou null attendu.');   // absent = espacement historique par observation
    if (!isBlank(ax.labelStyle)) validateChartTextStyle(ax.labelStyle, w + '.labelStyle', push);   // P10-15 : apparence des libellés de l'axe (facultatif)
    if (!isBlank(ax.titleStyle)) validateChartTextStyle(ax.titleStyle, w + '.titleStyle', push);   // P10-17 : style du titre de l'axe (facultatif, vocabulaire du titre)
    validateLabelLayout(ax.labelLayout, xKind, w + '.labelLayout', push);
    if (isBlank(ax.ticks)) return;
    var t = ax.ticks;
    if (!onlyKeys(t, ['mode', 'keepLast', 'majorStep', 'majorUnit', 'minorStep', 'minorUnit', 'minorMode'], w + '.ticks', push)) return;
    if (!isBlank(t.mode) && t.mode !== 'classic' && t.mode !== 'smart') push(w + '.ticks.mode : classic, smart ou null attendu.');
    checkOpt(t, 'keepLast', isBool, w + '.ticks', ': booléen ou null attendu.', push);
    // P10-11 (micro-patch) : minorMode none | auto | custom (graduations secondaires) ; custom exige un intervalle strictement positif
    if (!isBlank(t.minorMode) && ['none', 'auto', 'custom'].indexOf(t.minorMode) === -1) push(w + '.ticks.minorMode : none, auto, custom ou null attendu.');
    if (t.minorMode === 'custom' && !(isNum(t.minorStep) && t.minorStep > 0)) push(w + '.ticks.minorMode : custom exige ticks.minorStep (nombre strictement positif).');
    ['majorStep', 'minorStep'].forEach(function (k) { if (!isBlank(t[k]) && !(isNum(t[k]) && t[k] > 0)) push(w + '.ticks.' + k + ' : nombre strictement positif ou null attendu.'); });
    ['majorUnit', 'minorUnit'].forEach(function (k) { if (!isBlank(t[k]) && (AXIS_X_UNITS.indexOf(t[k]) === -1 || xKind !== 'date')) push(w + '.ticks.' + k + ' : days, months ou years (axe de dates) ou null attendu.'); });
  }
  function validateFillZones(zones, where, push) {
    if (zones === undefined) return;
    if (!Array.isArray(zones)) { push(where + ' : liste attendue.'); return; }
    var seen = new Set();
    var key = function (v) { return typeof v === 'string' && KEY_PATTERN.test(v); };
    zones.forEach(function (z, i) {
      var w = where + '[' + i + ']';
      if (!onlyKeys(z, ['id', 'mode', 'seriesA', 'seriesB', 'color', 'opacity', 'enabled'], w, push)) return;
      if (!key(z.id) || seen.has(z.id)) push(w + '.id : clé unique attendue.');
      seen.add(z.id);
      if (!key(z.seriesA)) push(w + '.seriesA : clé de série attendue.');
      if (z.mode === 'between') {
        if (!key(z.seriesB) || z.seriesB === z.seriesA) push(w + '.seriesB : autre clé de série attendue.');
      } else if (z.mode !== 'under' || hasOwn(z, 'seriesB')) {
        push(w + ' : mode under sans série B ou between attendu.');
      }
      if (typeof z.color !== 'string' || !HEX_COLOR.test(z.color)) push(w + '.color : couleur #RRGGBB attendue.');
      if (!isInt(z.opacity) || !inRange(z.opacity, 0, 100)) push(w + '.opacity : entier de 0 à 100 attendu.');
      if (!isBool(z.enabled)) push(w + '.enabled : booléen attendu.');
    });
  }

  function validateChartPoc2(el, where, push) {
    var P = contracts.POC2, L = P.LIMITS, c = el.content || {}, st = el.style || {};
    var type = c.chartType, isPie = P.PIE_TYPES.indexOf(type) !== -1;
    validateFrameBorder(st.frameBorder, where, push);   // P9-03
    validateAppliedTheme(st.appliedTheme, 'chart', where, push);   // P10-21
    validateChartZones(st, where, push);   // P10-03 / P10-05 (demi-anneau : propriétés en sommeil, D9-C)
    validateFillZones(st.fillZones, where + ' : style.fillZones', push);
    validateChartTexts(st, where, push);   // P10-06
    if (!isBlank(st.gapWidthPct) && !inRange(st.gapWidthPct, 0, 500)) push(where + ' : style.gapWidthPct de 0 à 500 attendu.');   // P10-15 : espacement des colonnes (gapWidth OOXML, % de la largeur d'une colonne)
    // Base 100 (style.rebase) : booléen facultatif, affichage seul ; sans effet hors courbes / aires non empilées (le type et
    // l'empilement restent modifiables sans le retirer). Parité : trame/poc2.py.
    if (!isBlank(st.rebase) && !isBool(st.rebase)) push(where + ' : style.rebase booléen attendu.');
    if (contracts.CHART_TYPES.indexOf(type) === -1) push(where + ' : chartType inconnu « ' + type + ' ».');
    if (contracts.CHART_X_KINDS.indexOf(c.xKind) === -1) push(where + ' : xKind inconnu « ' + c.xKind + ' ».');
    if ((type === 'scatter') !== (c.xKind === 'number')) push(where + ' : scatter et xKind « number » vont ensemble.');
    var series = Array.isArray(c.series) ? c.series : [];
    var styles = isPlainObject(st.seriesStyles) ? st.seriesStyles : {};
    if (isPie) {
      if (c.xKind !== 'category') push(where + ' : un camembert ou un anneau a xKind « category ».');
      if (series.length || Object.keys(styles).length) push(where + ' : un camembert n\'a ni series ni seriesStyles (ses parts sont dans content.slices).');
      if (!Array.isArray(c.slices) || c.slices.length < 1 || c.slices.length > L.slices) {
        push(where + ' : de 1 à ' + L.slices + ' parts attendues (content.slices).');
      } else {
        var keys = [];
        c.slices.forEach(function (sl, i) {
          var w = where + ' : part ' + (i + 1);
          if (!onlyKeys(sl, ['sliceKey', 'label', 'value', 'bindingId'], w, push)) return;
          if (typeof sl.sliceKey !== 'string' || !KEY_PATTERN.test(sl.sliceKey)) push(w + ' : sliceKey invalide.');
          else if (keys.indexOf(sl.sliceKey) !== -1) push(w + ' : sliceKey dupliqué ' + sl.sliceKey + '.');
          keys.push(sl.sliceKey);
          if (typeof sl.label !== 'string' || sl.label.length > L.labelMaxLength) push(w + ' : libellé attendu (120 caractères au plus).');
          if (sl.value !== null && !(isNum(sl.value) && sl.value >= 0)) push(w + ' : valeur positive ou nulle, ou null, attendue.');
          if (sl.bindingId !== null && typeof sl.bindingId !== 'string') push(w + ' : bindingId chaîne ou null attendu.');
        });
        var ss = st.sliceStyles;
        if (!isPlainObject(ss)) {
          push(where + ' : style.sliceStyles obligatoire (une couleur par part).');
        } else {
          keys.forEach(function (k) { if (!ss[k]) push(where + ' : sliceStyles manquant pour ' + k + '.'); });
          Object.keys(ss).forEach(function (k) {
            if (keys.indexOf(k) === -1) push(where + ' : sliceStyles orphelin ' + k + '.');
            else if (onlyKeys(ss[k], ['color'], where + ' : sliceStyles.' + k, push) && !(typeof ss[k].color === 'string' && HEX_COLOR.test(ss[k].color))) {
              push(where + ' : sliceStyles.' + k + ' : couleur #RRGGBB obligatoire.');
            }
          });
        }
      }
      if (!isBlank(st.pie) && onlyKeys(st.pie, ['startAngleDeg', 'holeRatio', 'sort', 'arc'], where + ' : style.pie', push)) {
        checkOpt(st.pie, 'startAngleDeg', function (v) { return isInt(v) && v >= 0 && v <= 359; }, where + ' : style.pie', ': entier de 0 à 359 attendu.', push);
        checkOpt(st.pie, 'sort', function (v) { return P.PIE_SORTS.indexOf(v) !== -1; }, where + ' : style.pie', ': none, desc ou asc attendu.', push);
        checkOpt(st.pie, 'holeRatio', function (v) { return type === 'pie' ? v === 0 : inRange(v, L.holeRatioDoughnutMin, L.holeRatioMax); },
          where + ' : style.pie', type === 'pie' ? ': 0 pour un camembert.' : ': de 0,1 à 0,9 pour un anneau.', push);
        // P6-15 (proposition) : demi-anneau = anneau dessiné sur le demi-cercle supérieur, orientation fixe
        checkOpt(st.pie, 'arc', function (v) { return P.PIE_ARCS.indexOf(v) !== -1; }, where + ' : style.pie', ': full ou half attendu.', push);
        if (st.pie.arc === 'half') {
          if (type !== 'doughnut') push(where + ' : style.pie.arc « half » réservé à l\'anneau (demi-anneau).');
          if (!isBlank(st.pie.startAngleDeg) && st.pie.startAngleDeg !== 0) push(where + ' : style.pie.startAngleDeg : 0 pour un demi-anneau (orientation fixe).');
        }
      }
    } else {
      if (hasOwn(c, 'slices')) push(where + ' : content.slices réservé au camembert et à l\'anneau.');
      if (hasOwn(st, 'sliceStyles') || hasOwn(st, 'pie')) push(where + ' : style.sliceStyles et style.pie réservés au camembert et à l\'anneau.');
    }
    var combined = P.COMBINED_TYPES.indexOf(type) !== -1, secondary = 0, primary = 0;
    series.forEach(function (s, i) {
      if (!isPlainObject(s)) return;
      var w = where + ' : série ' + (s.seriesKey || i + 1);
      var points = Array.isArray(s.cachedPoints) ? s.cachedPoints : [];
      if (hasOwn(s, 'percentNature') && ['cumulative', 'other'].indexOf(s.percentNature) === -1) push(w + ' : percentNature cumulative ou other attendu.');   // P12-35 (C1)
      if (hasOwn(s, 'synthetic')) {
        var SYN = DM.syntheticBenchmarks, TD = DM.tableData, config = s.synthetic;
        var binding = (el.bindings || []).find(function (b) { return b.bindingId === s.bindingId; });
        if (!SYN || SYN.modelError(config) || !SYN.compatible(el) || TD.periodError(config.rule) || Object.keys(config).length !== 8 ||
            TD.SAMPLINGS.indexOf(config.frequency) < 0 || !TD.parseDay(config.anchor) ||
            !binding || binding.seriesId || s.xSource || points.length < 2 || points.length > TD.POINTS_LIMIT ||
            points.some(function (p, j) { return !p || !TD.parseDay(p.x) || !isNum(p.y) || (j && points[j - 1].x >= p.x); })) {
          push(w + ' : série synthétique invalide.');
        }
      }
      if (type === 'scatter') {
        points.forEach(function (pt, j) {
          if (!isPlainObject(pt) || !isNum(pt.x) || !isNum(pt.y)) push(w + ' : point ' + (j + 1) + ' : x et y numériques attendus.');
          else if (hasOwn(pt, 'date') && !(typeof pt.date === 'string' && DATE_PATTERN.test(pt.date))) push(w + ' : point ' + (j + 1) + ' : date AAAA-MM-JJ attendue.');
        });
        if (!isBlank(s.xSource) && onlyKeys(s.xSource, ['bindingId', 'label'], w + ', xSource', push)) {
          if (s.xSource.bindingId !== null && typeof s.xSource.bindingId !== 'string') push(w + ' : xSource.bindingId chaîne ou null attendu.');
          if (typeof s.xSource.label !== 'string' || s.xSource.label.length > L.labelMaxLength) push(w + ' : xSource.label attendu.');
        }
      } else {
        if (hasOwn(s, 'xSource')) push(w + ' : xSource réservé au nuage de points.');
        points.forEach(function (pt, j) {
          if (!isPlainObject(pt) || typeof pt.x !== 'string' || !(pt.y === null || isNum(pt.y))) {
            push(w + ' : point ' + (j + 1) + ' : x texte (date ou catégorie) et y numérique attendus.');
          }
        });
      }
      var sst = styles[s.seriesKey];
      if (!isPlainObject(sst)) return;
      if (!isBlank(sst.chartType)) {
        if (P.COMBINED_TYPES.indexOf(sst.chartType) === -1) push(w + ' : type de série column, line, area ou null attendu.');
        else if (!combined) push(w + ' : type par série seulement si le type principal est column, line ou area.');
      }
      if (!isBlank(sst.axis) && P.SERIES_AXES.indexOf(sst.axis) === -1) push(w + ' : axis primary ou secondary attendu.');
      if (sst.axis === 'secondary') secondary += 1; else primary += 1;
      checkOpt(sst, 'markerSizePt', function (v) { return inRange(v, L.markerSizePtMin, L.markerSizePtMax); }, w, ': de 1 à 20 pt attendu.', push);
      checkOpt(sst, 'showLine', isBool, w, ': booléen attendu.', push);
      checkOpt(sst, 'lineOpacity', function (v) { return isNum(v) && v >= 0 && v <= 1; }, w, ': opacité de la courbe de 0 à 1 attendue (P12-07).', push);
      if (!isBlank(sst.dataLabels)) validateDataLabels(sst.dataLabels, w + ', dataLabels', isPie, true, push);
    });
    if (secondary) {
      if (!combined) push(where + ' : axe secondaire seulement pour column, line ou area.');
      if (!isPlainObject(st.axisY2)) push(where + ' : style.axisY2 obligatoire quand une série est sur l\'axe secondaire.');
      if (!primary) push(where + ' : au moins une série doit rester sur l\'axe principal.');
    }
    // v1.5 proposée (T05.26) : histogrammes, barres et aires empilés ou empilés 100 % ; un seul type, axe principal seul
    if (!isBlank(st.stacking)) {
      if (P.STACKINGS.indexOf(st.stacking) === -1) push(where + ' : stacking stacked, percent ou null attendu.');
      else if (P.STACKABLE_TYPES.indexOf(type) === -1) push(where + ' : stacking réservé à column, bar et area.');
      else if (Object.keys(styles).some(function (k) { var x = styles[k]; return isPlainObject(x) && ((!isBlank(x.chartType) && x.chartType !== type) || x.axis === 'secondary'); })) {
        push(where + ' : stacking : ni type par série ni axe secondaire.');
      }
    }
    if (!isBlank(st.axisY2)) validateAxisY2(st.axisY2, where + ' : style.axisY2', push);
    validateAxisX(st.axisX, el.content && el.content.xKind, where, push);
    validateAxisY(st.axisY, where, push);
    validateGridlines(st.gridlines, where, push);   // P10-13
    if (!isBlank(st.dataLabels)) validateDataLabels(st.dataLabels, where + ' : style.dataLabels', isPie, false, push);
  }
  /** Cohérence des rôles (contrat § 8, G4) : séries (et série X) → « series » ; cellules et parts → « cell ». */
  function validateRoles(el, where, push) {
    var role = {}, c = el.content || {};
    (Array.isArray(el.bindings) ? el.bindings : []).forEach(function (b) { if (b && b.bindingId) role[b.bindingId] = b.role; });
    var expect = function (id, wanted, what) {
      if (typeof id === 'string' && role[id] && role[id] !== wanted) push(where + ' : liaison ' + id + ' (' + what + ') : rôle « ' + wanted + ' » attendu.');
    };
    (Array.isArray(c.series) ? c.series : []).forEach(function (s) {
      if (!isPlainObject(s)) return;
      expect(s.bindingId, 'series', 'série');
      if (isPlainObject(s.xSource)) expect(s.xSource.bindingId, 'series', 'série X');
    });
    (Array.isArray(c.rows) ? c.rows : []).forEach(function (r) {
      if (r && isPlainObject(r.cells)) Object.keys(r.cells).forEach(function (k) { if (isPlainObject(r.cells[k])) {expect(r.cells[k].bindingId, 'cell', 'cellule');if(isPlainObject(r.cells[k].formula))expect(r.cells[k].formula.sourceBindingId,'series','source de formule');} });
    });
    (Array.isArray(c.slices) ? c.slices : []).forEach(function (sl) { if (isPlainObject(sl)) expect(sl.bindingId, 'cell', 'part'); });
    (Array.isArray(c.paragraphs) ? c.paragraphs : []).forEach(function (p) { (p && Array.isArray(p.runs) ? p.runs : []).forEach(function (r) { if (r && isPlainObject(r.field)) expect(r.field.bindingId, 'cell', 'champ numérique'); }); });
  }
  /** Règles poc-2 propres à un élément (G3 à G7). */
  function validatePoc2Element(el, where, push) {
    badColors(el, '', []).forEach(function (b) { push(where + ' : ' + b.path + ' : couleur #RRGGBB ou null attendue.'); });
    if (el.kind === 'image' && isPlainObject(el.content) && !isBlank(el.content.src) && !isTrameImageSrc(el.content.src)) {
      push(where + ' : content.src : null, données intégrées data:image/… ou fichier api/images/… attendu.');
    }
    validateRoles(el, where, push);
    if (el.kind === 'text') validateTextElement(el, where, push);
    else if (el.kind === 'table') validateTablePoc2(el, where, push);
    else if (el.kind === 'chart') validateChartPoc2(el, where, push);
    else if (el.kind === 'shape') validateShapePoc2(el, where, push);
    else if (el.kind === 'image') validateImagePoc2(el, where, push);
    validateRestoreStroke(el, where, push);   // P9 clôture (D6) : tous les types (refus hors des formes pleines)
  }
  /** T05.24 : rognage non destructif — style.crop facultatif, fractions de l'image source mesurées depuis chaque bord. */
  function validateImagePoc2(el, where, push) {
    if (!isPlainObject(el.style) || isBlank(el.style.crop)) return;
    var P = contracts.POC2, c = el.style.crop, w = where + ' : style.crop';
    if (!onlyKeys(c, P.IMAGE_CROP_SIDES, w, push)) return;
    var valid = true;
    P.IMAGE_CROP_SIDES.forEach(function (k) {
      if (!inRange(c[k], 0, 1)) { push(w + '.' + k + ' : nombre de 0 à 1 attendu.'); valid = false; }
    });
    if (!valid) return;
    if (c.left + c.right > P.LIMITS.cropSumMax) push(w + ' : left + right de 0,99 au plus (1 % de l\'image conservé).');
    if (c.top + c.bottom > P.LIMITS.cropSumMax) push(w + ' : top + bottom de 0,99 au plus (1 % de l\'image conservé).');
  }
  /**
   * T05.23 : contour d'une forme — style.strokeDash (solid | dashed | dotted) et style.strokeOpacity (0 à 1), facultatifs.
   * T05.22 : type de forme fermé (SHAPE_TYPES) ; texte dans la forme (content.text + content.paragraphs, même modèle et
   * mêmes règles qu'une zone de texte ; style de zone dans le style de la forme) ; pointes de flèche et extrémités d'un
   * connecteur. Les références d'un connecteur à d'autres objets sont contrôlées par slide (validateConnectorRefs).
   */
  /** P9 clôture (D6) : style.restoreStroke (Q3) — facultative ; présente : chaîne #RRGGBB seulement, sur une forme
   *  pleine dont le contour est désactivé (stroke null). Même règle que trame/poc2.py (_restore_stroke). */
  function validateRestoreStroke(el, where, push) {
    var st = isPlainObject(el.style) ? el.style : {};
    if (!hasOwn(st, 'restoreStroke')) return;
    var v = st.restoreStroke, c = isPlainObject(el.content) ? el.content : {};
    if (!(typeof v === 'string' && HEX_COLOR.test(v))) push(where + ' : style.restoreStroke : couleur #RRGGBB attendue.');
    if (el.kind !== 'shape' || contracts.POC2.STROKE_SHAPES.indexOf(c.shapeType) !== -1) push(where + ' : style.restoreStroke : réservé aux formes pleines (contour mémorisé).');
    else if (!isBlank(st.stroke)) push(where + ' : style.restoreStroke : contour mémorisé seulement quand le contour est désactivé (stroke null).');
  }
  function validateShapePoc2(el, where, push) {
    var P = contracts.POC2, L = contracts.LIMITS, c = el.content, st = isPlainObject(el.style) ? el.style : {};
    checkOpt(st, 'strokeDash', function (v) { return P.BORDER_DASHES.indexOf(v) !== -1; }, where, ': solid, dashed ou dotted attendu.', push);
    checkOpt(st, 'strokeOpacity', function (v) { return inRange(v, 0, 1); }, where, ': nombre de 0 à 1 attendu.', push);
    if (!isPlainObject(c)) { push(where + ' : content objet attendu.'); return; }
    var type = c.shapeType;
    if (contracts.SHAPE_TYPES.indexOf(type) === -1) { push(where + ' : content.shapeType inconnu « ' + type + ' ».'); return; }
    onlyKeys(c, P.SHAPE_CONTENT_KEYS, where + ' : content', push);
    if (type === 'freeform') {
      var total = 0, arities = { M: 3, L: 3, C: 7, Q: 5, Z: 1 };
      var number = function (n) { return isNum(n) && Math.abs(n) <= 2147483647; };
      var valid = Array.isArray(c.paths) && c.paths.length > 0 && c.paths.length <= 64 && c.paths.every(function (path) {
        if (!isPlainObject(path) || Object.keys(path).sort().join(',') !== 'commands,filled,height,stroked,width' ||
            !number(path.width) || path.width <= 0 || !number(path.height) || path.height <= 0 || !isBool(path.filled) || !isBool(path.stroked) ||
            !Array.isArray(path.commands) || !path.commands.length || !Array.isArray(path.commands[0]) || path.commands[0][0] !== 'M') return false;
        total += path.commands.length;
        return total <= 20000 && path.commands.every(function (cmd) {
          return Array.isArray(cmd) && typeof cmd[0] === 'string' && Object.prototype.hasOwnProperty.call(arities, cmd[0]) &&
            cmd.length === arities[cmd[0]] && cmd.slice(1).every(number);
        });
      });
      if (!valid) push(where + ' : content.paths : geometrie libre invalide.');
    } else if (hasOwn(c, 'paths')) push(where + ' : content.paths réservé aux formes libres.');
    var strokeOnly = P.STROKE_SHAPES.indexOf(type) !== -1;
    if (hasOwn(c, 'text') || hasOwn(c, 'paragraphs')) {
      if (strokeOnly) push(where + ' : une ligne ou un connecteur ne porte pas de texte.');
      else validateTextElement({ content: c }, where + ' : texte de la forme', push);
    }
    checkOpt(st, 'fontFamily', isFontName, where, ': police invalide.', push);
    checkOpt(st, 'fontSizePt', function (v) { return inRange(v, L.fontSizePtMin, L.fontSizePtMax); }, where, ': taille hors bornes (1 à 4 000 pt).', push);
    ['bold', 'italic', 'underline'].forEach(function (k) { checkOpt(st, k, isBool, where, ': booléen attendu.', push); });
    checkOpt(st, 'align', function (v) { return contracts.TEXT_ALIGNS.indexOf(v) !== -1; }, where, ': alignement inconnu.', push);
    checkOpt(st, 'verticalAlign', function (v) { return contracts.VERTICAL_ALIGNS.indexOf(v) !== -1; }, where, ': top, middle ou bottom attendu.', push);
    ['arrowStart', 'arrowEnd'].forEach(function (k) {
      checkOpt(st, k, function (v) { return P.ARROW_HEADS.indexOf(v) !== -1; }, where, ': none ou triangle attendu.', push);
      if (type !== 'connector' && hasOwn(st, k) && !isBlank(st[k]) && st[k] !== 'none') push(where + ' : style.' + k + ' réservé au connecteur.');
    });
    if (type === 'connector') validateConnector(el, c.connector, where, push);
    else if (hasOwn(c, 'connector')) push(where + ' : content.connector réservé au connecteur.');
  }
  /** T05.22 : { route, start, end } ; extrémité { elementId, site, exit, x, y } : attachée (identifiant, site, sortie) ou libre (trois null). */
  function validateConnector(el, k, where, push) {
    var P = contracts.POC2, w = where + ' : connecteur';
    if (isPlainObject(el.layout) && el.layout.rotation) push(where + ' : un connecteur ne pivote pas (layout.rotation 0 attendu).');
    if (!isPlainObject(k)) { push(w + ' : content.connector obligatoire.'); return; }
    onlyKeys(k, ['route', 'start', 'end'], w, push);
    if (P.CONNECTOR_ROUTES.indexOf(k.route) === -1) push(w + ' : route straight, elbow ou curved attendue.');
    ['start', 'end'].forEach(function (side) {
      var e = k[side], we = w + ', extrémité ' + (side === 'start' ? 'de début' : 'de fin');
      if (!isPlainObject(e)) { push(we + ' : objet attendu.'); return; }
      onlyKeys(e, P.CONNECTOR_END_KEYS, we, push);
      P.CONNECTOR_END_KEYS.forEach(function (key) { if (!hasOwn(e, key)) push(we + ' : ' + key + ' obligatoire.'); });
      if (!inRange(e.x, 0, 1) || !inRange(e.y, 0, 1)) push(we + ' : x et y de 0 à 1 attendus (fraction du cadre du connecteur).');
      if (e.elementId === null) {
        if (e.site !== null || e.exit !== null) push(we + ' : extrémité libre : site et exit null attendus.');
      } else if (typeof e.elementId !== 'string' || !e.elementId) {
        push(we + ' : elementId chaîne ou null attendu.');
      } else {
        if (P.CONNECTOR_SITES.indexOf(e.site) === -1) push(we + ' : site top, right, bottom ou left attendu.');
        if (P.CONNECTOR_SITES.indexOf(e.exit) === -1) push(we + ' : exit top, right, bottom ou left attendu.');
        if (e.elementId === el.elementId) push(we + ' : un connecteur ne s\'attache pas à lui-même.');
      }
    });
  }
  /** T05.22 : une extrémité attachée désigne un objet de la MÊME slide, qui n'est ni une ligne ni un connecteur (aucune référence orpheline). */
  function validateConnectorRefs(slide, push) {
    var byId = {};
    slide.elements.forEach(function (x) { if (isPlainObject(x) && typeof x.elementId === 'string') byId[x.elementId] = x; });
    slide.elements.forEach(function (x) {
      if (!isConnectorEl(x)) return;
      connectorEnds(x).forEach(function (end) {
        if (!isPlainObject(end) || typeof end.elementId !== 'string') return;
        var t = byId[end.elementId], where = slide.slideId + '/' + x.elementId;
        if (!t) push(where + ' : connecteur attaché à ' + end.elementId + ', absent de cette slide (référence orpheline).');
        else if (isStrokeShape(t)) push(where + ' : un connecteur s\'attache à un objet, pas à une ligne ni à un connecteur (' + end.elementId + ').');
      });
    });
  }
  function isStrokeShape(el) {
    return isPlainObject(el) && el.kind === 'shape' && isPlainObject(el.content) && contracts.POC2.STROKE_SHAPES.indexOf(el.content.shapeType) !== -1;
  }
  function isConnectorEl(el) {
    return isPlainObject(el) && el.kind === 'shape' && isPlainObject(el.content) && el.content.shapeType === 'connector';
  }
  function connectorEnds(el) {
    var k = isConnectorEl(el) && el.content.connector;
    return isPlainObject(k) ? [k.start, k.end] : [];
  }
  /** Extrémité rendue libre, à la même place (copie, collage, objet supprimé). */
  function detachEnd(end) {
    if (isPlainObject(end)) { end.elementId = null; end.site = null; end.exit = null; }
  }
  /** Connecteur copié avec des objets renommés (idMap : ancien → nouveau) ; une extrémité vers un objet absent de la copie est détachée. */
  function remapConnector(el, idMap) {
    connectorEnds(el).forEach(function (end) {
      if (!isPlainObject(end) || typeof end.elementId !== 'string') return;
      if (hasOwn(idMap, end.elementId)) end.elementId = idMap[end.elementId]; else detachEnd(end);
    });
  }
  /** Forme qui peut porter du texte (pas une ligne ni un connecteur). */
  function shapeAcceptsText(el) {
    return isPlainObject(el) && el.kind === 'shape' && isPlainObject(el.content) && !isStrokeShape(el);
  }
  function shapeHasText(el) {
    return shapeAcceptsText(el) && Array.isArray(el.content.paragraphs);
  }

  /* --- Structure de la présentation (contrat poc-2 v1.4, T05.28) -------------------------------------
     Champs FACULTATIFS (un projet v1.3 reste valide tel quel) ; objets nouveaux à clés fermées. Parité exacte avec
     trame/structure.py : projet.sections, projet.layouts, slide.hidden, slide.layoutId, élément.placeholderKey,
     élément.decor, élément.slideNumber. */
  var STRUCTURE = {
    SECTION_KEYS: ['sectionId', 'name', 'startSlideId'],
    LAYOUT_KEYS: ['layoutId', 'name', 'origin', 'background', 'placeholders', 'decor'],
    PLACEHOLDER_KEYS: ['placeholderKey', 'kind', 'layout', 'style', 'prompt'],
    LAYOUT_ORIGINS: ['pptx', 'trame'],
    PLACEHOLDER_KINDS: ['text', 'object'],
    PLACEHOLDER_STYLE_KEYS: ['fontFamily', 'fontSizePt', 'bold', 'italic', 'underline', 'color', 'align', 'verticalAlign', 'background'],
    NAME_MAX: 120, KEY_MAX: 40, PROMPT_MAX: 500
  };
  var PLACEHOLDER_KEY = /^[a-z]+(?:-[0-9]{1,10})?$/;   // index OOXML : entier 32 bits (jusqu'à 4294967295)
  var CONTROL_CHARS = /[\u0000-\u001F\u007F]/;

  /** Nom d'une ligne : 1 à 120 caractères, sans caractère de contrôle ni espace en tête ou en fin. */
  function isStructureName(v) {
    return typeof v === 'string' && v.length >= 1 && v.length <= STRUCTURE.NAME_MAX && !CONTROL_CHARS.test(v) &&
      v.charAt(0) !== ' ' && v.charAt(v.length - 1) !== ' ';
  }
  function isNum(v) { return typeof v === 'number' && isFinite(v); }
  function isFrame(d) {
    if (!isPlainObject(d) || ![d.x, d.y, d.width, d.height].every(isNum)) return false;
    var r = d.rotation === undefined ? 0 : d.rotation;
    if (!isNum(r) || r < -360 || r > 360) return false;
    return d.width > 0 && d.width <= 2 + EPS && d.height > 0 && d.height <= 2 + EPS && d.x < 1 && d.y < 1 && d.x + d.width > 0 && d.y + d.height > 0;
  }
  function hasOwn(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }
  /** P12-17 : cadre d'un élément dans l'espace de travail (dépassement de la slide permis, même entièrement dehors) ;
   *  valeurs finies, dimensions strictement positives, ±layoutSpan slides au plus. Même règle dans trame/projets.py. */
  function layoutInWorkspace(l) {
    var span = contracts.LIMITS.layoutSpan;
    if (![l.x, l.y, l.width, l.height].every(function (v) { return typeof v === 'number' && isFinite(v); })) return false;
    return l.width > 0 && l.height > 0 && l.width <= span + EPS && l.height <= span + EPS &&
      l.x >= -span - EPS && l.y >= -span - EPS && l.x + l.width <= span + EPS && l.y + l.height <= span + EPS;
  }
  /** P8-06 : nom de groupe facultatif (null = absent) : texte non vide, 1 à 120 caractères (points de code, comme Python),
   *  sans caractère de contrôle (C0, C1) ni BOM : trim() et str.strip() voient alors les mêmes blancs. Même règle dans trame/projets.py. */
  var GROUP_NAME_MAX = 120;
  /* Slides modèles : référence d'une slide insérée depuis la bibliothèque (clé facultative de slide). Même règle que
     trame/projets.py › template_ref_valide : { templateId, version, params: { fonds?, date? }, ignoredVersion? } exactement. */
  function positiveInt(v) { return typeof v === 'number' && Math.floor(v) === v && v >= 1 && v <= 1000000; }
  function validTemplateRef(ref) {
    if (!isPlainObject(ref)) return false;
    var keys = Object.keys(ref), allowed = ['templateId', 'version', 'params', 'ignoredVersion'];
    if (!['templateId', 'version', 'params'].every(function (k) { return hasOwn(ref, k); })) return false;
    if (keys.some(function (k) { return allowed.indexOf(k) === -1; })) return false;
    var p = ref.params;
    return typeof ref.templateId === 'string' && /^sm-[0-9a-f]{12}$/.test(ref.templateId) && positiveInt(ref.version) &&
      (!hasOwn(ref, 'ignoredVersion') || positiveInt(ref.ignoredVersion)) && isPlainObject(p) &&
      Object.keys(p).every(function (k) { return k === 'fonds' || k === 'date'; }) &&
      (!hasOwn(p, 'fonds') || (typeof p.fonds === 'string' && /^[A-Z0-9_]{2,12}$/.test(p.fonds))) &&
      (!hasOwn(p, 'date') || isIsoDay(p.date));
  }
  /* Notes de l'orateur d'une slide (clé facultative notes, absente = aucune) : texte brut non vide de 1 à 10 000 caractères
     (points de code, comme Python), lignes séparées par \n, sans caractère de contrôle autre que \n et \t. Même règle que
     trame/projets.py › notes_valides. */
  var NOTES_MAX = 10000;
  function validNotes(v) { return typeof v === 'string' && v.length > 0 && !/[\u0000-\u0008\u000b-\u001f\u007f]/.test(v) && Array.from(v).length <= NOTES_MAX; }
  function validGroupName(v) { return v === null || (typeof v === 'string' && /^[^\u0000-\u001f\u007f-\u009f\ufeff]+$/.test(v) && v.trim() !== '' && Array.from(v).length <= GROUP_NAME_MAX); }

  /* P9-12 : automatisation Excel d'un objet (cl\u00e9 facultative excelLink, absente ou null = aucune). M\u00eame r\u00e8gle que
     trame/projets.py \u203a erreurs_liaison_excel. Une seule source d'automatisation par objet (A5) ; jamais de chemin absolu. */
  var EXCEL_KEY_LISTS = { columns: 'columns', rows: 'rows', series: 'series', slices: 'slices' };
  function excelText(v, max) { return typeof v === 'string' && /^[^\u0000-\u001f\u007f-\u009f\ufeff]+$/.test(v) && v.trim() !== '' && Array.from(v).length <= max; }
  function validateExcelLink(el, where, push) {
    var x = el.excelLink, w = where + ' : excelLink';
    if (!isPlainObject(x) || Object.keys(x).some(function (k) { return ['automationId', 'name', 'kind', 'source', 'keys', 'lastRefresh', 'scales', 'identity'].indexOf(k) === -1; }) ||
        ['automationId', 'name', 'kind', 'source', 'keys'].some(function (k) { return !hasOwn(x, k); })) {
      push(w + ' : objet { automationId, name, kind, source, keys, lastRefresh } attendu.'); return;
    }
    if (!(typeof x.automationId === 'string' && /^axl-[A-Za-z0-9_-]{1,64}$/.test(x.automationId))) push(w + ' : automationId invalide (axl-\u2026).');
    if (!excelText(x.name, 80)) push(w + ' : name : texte de 1 \u00e0 80 caract\u00e8res attendu.');
    if (['table', 'chart'].indexOf(x.kind) === -1 || x.kind !== el.kind) push(w + ' : kind : \u00ab table \u00bb ou \u00ab chart \u00bb, identique au type de l\'objet.');
    var s = x.source, sk = ['root', 'path', 'sheet', 'objectType', 'objectName', 'scope'];
    if (!isPlainObject(s) || Object.keys(s).length !== sk.length || sk.some(function (k) { return !hasOwn(s, k); })) {
      push(w + ' : source : { root, path, sheet, objectType, objectName, scope } attendu.');
    } else {
      if (!(typeof s.root === 'string' && /^[A-Za-z0-9_-]{1,40}$/.test(s.root))) push(w + ' : source.root invalide.');
      var p = s.path;
      if (!(typeof p === 'string' && p.length >= 1 && p.length <= 400 && /\.(xlsx|xlsm)$/i.test(p) && p.indexOf(':') === -1 && !/^[\\/]/.test(p) &&
            !/[\u0000-\u001f]/.test(p) && p.split(/[\\/]/).every(function (c) { return c !== '' && c !== '.' && c !== '..'; }))) {
        push(w + ' : source.path : chemin relatif .xlsx / .xlsm attendu (jamais de chemin absolu).');
      }
      if (!excelText(s.sheet, 31)) push(w + ' : source.sheet invalide.');
      var types = el.kind === 'chart' ? ['chart'] : ['table', 'name'];
      if (types.indexOf(s.objectType) === -1) push(w + ' : source.objectType : ' + types.join(' ou ') + ' attendu.');
      if (!excelText(s.objectName, 255)) push(w + ' : source.objectName invalide.');
      if (s.scope !== null && !excelText(s.scope, 31)) push(w + ' : source.scope : nom de feuille ou null attendu.');
    }
    var k = x.keys, c = el.content || {};
    var existing = {
      columns: (c.columns || []).map(function (o) { return o && o.columnKey; }), rows: (c.rows || []).map(function (o) { return o && o.rowKey; }),
      series: (c.series || []).map(function (o) { return o && o.seriesKey; }), slices: (c.slices || []).map(function (o) { return o && o.sliceKey; })
    };
    if (!isPlainObject(k) || Object.keys(k).some(function (n) { return !EXCEL_KEY_LISTS[n] && n !== 'headerRow'; })) {
      push(w + ' : keys : { columns, rows, headerRow, series, slices } attendu.');
    } else {
      Object.keys(EXCEL_KEY_LISTS).forEach(function (n) {
        var list = k[n];
        if (list === undefined || list === null) return;
        if (!Array.isArray(list) || !list.every(function (e) { return Array.isArray(e) && e.length === 2 && typeof e[0] === 'string' && e[0].length <= 255 && typeof e[1] === 'string'; })) {
          push(w + ' : keys.' + n + ' : liste de [identit\u00e9 Excel, cl\u00e9 Trame] attendue.'); return;
        }
        var targets = list.map(function (e) { return e[1]; });
        if (targets.some(function (t, i) { return targets.indexOf(t) !== i || existing[n].indexOf(t) === -1; })) push(w + ' : keys.' + n + ' : cl\u00e9 Trame inconnue ou en double.');
      });
      if (!isBlank(k.headerRow) && existing.rows.indexOf(k.headerRow) === -1) push(w + ' : keys.headerRow : ligne inconnue.');
    }
    if (hasOwn(x, 'scales') && x.scales !== null) {   // D2 : convention numérique de chaque colonne / série (percent, plain, none, mixed:xxxxxxxx)
      var allowed = existing.columns.concat(existing.series, ['slices', 'slices:x'], existing.series.map(function (n) { return n + ':x'; }));
      if (!isPlainObject(x.scales) || Object.keys(x.scales).some(function (n) { return allowed.indexOf(n) === -1 || !/^(percent|plain|none|mixed:[0-9a-f]{8})$/.test(String(x.scales[n])); })) {
        push(w + ' : scales : { clé Trame : percent | plain | none | mixed:xxxxxxxx } attendu.');
      }
    }
    if (hasOwn(x, 'identity') && x.identity !== 'label' && x.identity !== 'position') {   // P11-37 : mode d'identification des lignes (absent = « label »)
      push(w + ' : identity : « label » (libellé unique) ou « position » attendu.');
    }
    var lr = x.lastRefresh;
    if (!isBlank(lr) && !(isPlainObject(lr) && Object.keys(lr).length === 3 && typeof lr.at === 'string' && lr.at.length >= 1 && lr.at.length <= 40 &&
        ['sha256', 'signature'].every(function (h) { return typeof lr[h] === 'string' && /^[0-9a-f]{64}$/.test(lr[h]); }))) {
      push(w + ' : lastRefresh : { at, sha256, signature } ou null attendu.');
    }
    if ((el.bindings || []).some(function (b) { return b && b.seriesId !== null && b.seriesId !== undefined; })) {
      push(w + ' : un objet reli\u00e9 \u00e0 Excel ne peut pas \u00eatre reli\u00e9 aussi au DataLoader (une seule source d\'automatisation).');
    }
  }

  /* 09/12/2026 : objet Query (clé facultative queryLink, absente ou null = aucune). Même règle et mêmes messages que
     trame/query_source.py › erreurs_liaison_query (test de parité tests/query_contrat_parite.js). Une seule source
     d'automatisation par objet ; chaque colonne est reliée à Query OU libre ; lignes identifiées par leur clé. */
  var QUERY_KEYS = ['automationId', 'kind', 'source', 'definition', 'params', 'mapping', 'free', 'lastRefresh', 'protection', 'bandes'];
  var QUERY_REQUIRED = ['automationId', 'kind', 'source', 'definition', 'params', 'mapping'];
  var QUERY = { columnsMax: 15, keyMax: 3, orphansMax: 200, definitionMax: 64 * 1024, queriesMax: 4 };
  var QUERY_KINDS = { table: 'requete', chart: 'graphique' };                     // 10/12/2026, lot 2 : graphiques Visualize
  var QUERY_VIZ_TYPES = ['bar', 'line', 'pie', 'scatter', 'histogram'];
  function qVizDefinition(d) {
    if (!(isPlainObject(d) && qSameSet(Object.keys(d), ['viz', 'requetes']) && isPlainObject(d.viz) && isPlainObject(d.requetes))) return false;
    var v = d.viz, r = d.requetes, ks = Object.keys(r);
    return isPlainObject(v.data) && isPlainObject(v.data.query) && isPlainObject(v.chart) && QUERY_VIZ_TYPES.indexOf(v.chart.type) !== -1 &&
      ks.length >= 1 && ks.length <= QUERY.queriesMax && ks.every(function (k) { return k !== '' && isPlainObject(r[k]) && Array.isArray(r[k].steps) && r[k].steps.length > 0; });
  }
  function qPairs(v, max) { return Array.isArray(v) && v.every(function (e) { return Array.isArray(e) && e.length === 2 && qText(e[0], max) && typeof e[1] === 'string'; }); }
  function validateQueryChartMapping(x, c, err) {
    var series = (c.series || []).filter(isPlainObject).map(function (o) { return o.seriesKey; });
    var slices = (c.slices || []).filter(isPlainObject).map(function (o) { return o.sliceKey; });
    var m = x.mapping;
    if (!(isPlainObject(m) && qSameSet(Object.keys(m), ['series', 'slices']))) err('mapping : { series, slices } attendu pour un graphique.');
    else {
      [['series', series, 'seriesKey'], ['slices', slices, 'sliceKey']].forEach(function (t) {
        var v = m[t[0]];
        if (!qPairs(v, 200)) { err('mapping.' + t[0] + ' : liste de [nom Query, ' + t[2] + '] attendue.'); return; }
        var noms = v.map(function (e) { return e[0]; }), cles = v.map(function (e) { return e[1]; });
        var attendues = t[1].filter(function (k) { return typeof k === 'string'; }).slice().sort(), recues = cles.slice().sort();
        if (noms.some(function (n, i) { return noms.indexOf(n) !== i; }) || cles.some(function (k, i) { return cles.indexOf(k) !== i; }) ||
            JSON.stringify(recues) !== JSON.stringify(attendues)) {
          err('mapping.' + t[0] + ' : une entrée par ' + t[2] + ' du graphique, sans doublon.');
        }
      });
    }
    if (hasOwn(x, 'free')) err('free : réservé aux tableaux.');
  }
  function qText(v, max, empty) { return typeof v === 'string' && v.length <= max && (empty || v.trim() !== '') && !/[\u0000-\u001f]/.test(v); }
  function qDay(v) {
    if (typeof v !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return false;
    var d = new Date(v + 'T00:00:00Z');
    return !isNaN(d.getTime()) && d.toISOString().slice(0, 10) === v;
  }
  function qScalar(v) { return v === null || typeof v === 'string' || typeof v === 'boolean' || (typeof v === 'number' && isFinite(v)); }
  function qSameSet(a, b) { return a.length === b.length && a.every(function (k) { return b.indexOf(k) !== -1; }); }
  function queryParamsProblem(p) {
    if (!isPlainObject(p) || !qSameSet(Object.keys(p), ['asOf', 'fonds'])) return 'params : { asOf, fonds } attendu.';
    if (!(p.asOf === 'presentation' || p.asOf === 'requete' || qDay(p.asOf))) return 'params.asOf : « presentation », « requete » ou date AAAA-MM-JJ attendu.';
    var f = p.fonds;
    if (!(f === 'presentation' || f === 'requete' || f === 'tous' || (Array.isArray(f) && f.length >= 1 && f.length <= 20 &&
          f.every(function (c, i) { return typeof c === 'string' && /^[A-Z0-9_]{2,12}$/.test(c) && f.indexOf(c) === i; })))) {
      return 'params.fonds : « presentation », « requete », « tous » ou liste de codes de fonds attendu.';
    }
    return null;
  }
  function validateQueryLink(el, where, push) {
    var x = el.queryLink, w = where + ' : queryLink', err = function (m) { push(w + ' : ' + m); };
    if (!isPlainObject(x) || Object.keys(x).some(function (k) { return QUERY_KEYS.indexOf(k) === -1; }) || QUERY_REQUIRED.some(function (k) { return !hasOwn(x, k); })) {
      err('objet { automationId, kind, source, definition, params, mapping, free, lastRefresh } attendu.'); return;
    }
    if (!(typeof x.automationId === 'string' && /^aql-[A-Za-z0-9_-]{1,64}$/.test(x.automationId))) err('automationId invalide (aql-…).');
    var kind = x.kind;
    if (!hasOwn(QUERY_KINDS, kind) || el.kind !== kind) {
      err('kind : « table » ou « chart » attendu, identique au type de l\'objet.');
      kind = el.kind;
      if (!hasOwn(QUERY_KINDS, kind)) return;
    }
    var s = x.source;
    if (!(isPlainObject(s) && qSameSet(Object.keys(s), ['type', 'id', 'name', 'dossier', 'revision']))) err('source : { type, id, name, dossier, revision } attendu.');
    else {
      if (s.type !== QUERY_KINDS[kind]) err('source.type : « requete » pour un tableau, « graphique » pour un graphique.');
      if (!(typeof s.id === 'string' && /^[A-Za-z0-9_-]{1,40}$/.test(s.id))) err('source.id invalide.');
      if (!qText(s.name, 200)) err('source.name : texte de 1 à 200 caractères attendu.');
      if (!qText(s.dossier, 200, true)) err('source.dossier : texte de 200 caractères au plus attendu.');
      if (!(typeof s.revision === 'string' && /^[0-9a-f]{64}$/.test(s.revision))) err('source.revision : empreinte sha256 attendue.');
    }
    var d = x.definition;
    if (kind === 'table' && !(isPlainObject(d) && Array.isArray(d.steps) && d.steps.length)) err('definition : requête Query { steps, … } attendue.');
    else if (kind === 'chart' && !qVizDefinition(d)) err('definition : { viz, requetes } attendu (graphique Visualize et copie de ses 1 à ' + QUERY.queriesMax + ' requêtes).');
    else if (JSON.stringify(d).length > QUERY.definitionMax) err('definition : ' + (QUERY.definitionMax / 1024) + ' Kio au plus.');
    var pp = queryParamsProblem(x.params);
    if (pp) err(pp);
    var c = el.content || {};
    if (kind === 'chart') validateQueryChartMapping(x, c, err);
    else validateQueryTableMapping(x, c, err);
    if (hasOwn(x, 'protection') && x.protection !== 'mandates') err('protection : « mandates » attendu.');
    if (hasOwn(x, 'bandes')) {
      var b = x.bandes;
      if (kind !== 'table') err('bandes : réservées aux tableaux.');
      else if (!(isPlainObject(b) && qSameSet(Object.keys(b), ['paire', 'impaire']) && [b.paire, b.impaire].every(function (v) {
        return v === null || (typeof v === 'string' && /^#[0-9A-Fa-f]{6}$/.test(v));
      }))) err('bandes : { paire, impaire } attendu, couleurs #RRGGBB ou null.');
    }
    validateQueryTail(el, x, err);
  }
  function validateQueryTableMapping(x, c, err) {
    var cols = (c.columns || []).map(function (o) { return o && o.columnKey; }), rows = (c.rows || []).map(function (o) { return o && o.rowKey; });
    var m = x.mapping, mapped = [];
    if (!(isPlainObject(m) && qSameSet(Object.keys(m), ['columns', 'key', 'rows', 'headerRow']))) err('mapping : { columns, key, rows, headerRow } attendu.');
    else {
      var pairs = m.columns;
      if (!(Array.isArray(pairs) && pairs.length >= 1 && pairs.length <= QUERY.columnsMax &&
            pairs.every(function (e) { return Array.isArray(e) && e.length === 2 && qText(e[0], 120) && typeof e[1] === 'string'; }))) {
        err('mapping.columns : 1 à ' + QUERY.columnsMax + ' paires [colonne Query, clé TRAME] attendues.');
      } else {
        mapped = pairs.map(function (e) { return e[1]; });
        var qcols = pairs.map(function (e) { return e[0]; });
        if (mapped.some(function (k, i) { return mapped.indexOf(k) !== i || cols.indexOf(k) === -1; }) || qcols.some(function (k, i) { return qcols.indexOf(k) !== i; })) {
          err('mapping.columns : colonne Query ou clé TRAME en double, ou clé TRAME inconnue.');
        }
      }
      var k = m.key;
      if (!(Array.isArray(k) && k.length >= 1 && k.length <= QUERY.keyMax && k.every(function (e, i) { return qText(e, 120) && k.indexOf(e) === i; }))) {
        err('mapping.key : 1 à ' + QUERY.keyMax + ' colonnes Query attendues.');
      }
      var r = m.rows;
      if (!(Array.isArray(r) && r.every(function (e) { return Array.isArray(e) && e.length === 2 && qText(e[0], 400) && typeof e[1] === 'string'; }))) {
        err('mapping.rows : liste de [clé de ligne, rowKey] attendue.');
      } else {
        var targets = r.map(function (e) { return e[1]; }), ids = r.map(function (e) { return e[0]; });
        if (targets.some(function (t, i) { return targets.indexOf(t) !== i || rows.indexOf(t) === -1; }) || ids.some(function (t, i) { return ids.indexOf(t) !== i; })) {
          err('mapping.rows : clé de ligne ou rowKey en double, ou rowKey inconnue.');
        } else if (targets.indexOf(m.headerRow) !== -1) err('mapping.headerRow : la ligne d\'en-tête ne porte pas de clé.');
      }
      if (m.headerRow !== null && rows.indexOf(m.headerRow) === -1) err('mapping.headerRow : ligne inconnue.');
    }
    var fr = hasOwn(x, 'free') ? x.free : { columns: [], orphans: [] };
    if (!(isPlainObject(fr) && qSameSet(Object.keys(fr), ['columns', 'orphans']) && Array.isArray(fr.columns) &&
          fr.columns.every(function (k) { return typeof k === 'string'; }) && Array.isArray(fr.orphans))) {
      err('free : { columns, orphans } attendu.');
    } else {
      if (fr.columns.some(function (k, i) { return fr.columns.indexOf(k) !== i || cols.indexOf(k) === -1 || mapped.indexOf(k) !== -1; })) {
        err('free.columns : clé TRAME inconnue, en double ou déjà reliée à une colonne Query.');
      } else if (mapped.length && !qSameSet(mapped.concat(fr.columns).filter(function (k, i, a) { return a.indexOf(k) === i; }), cols.filter(function (k, i, a) { return a.indexOf(k) === i; }))) {
        err('chaque colonne du tableau est soit reliée à Query (mapping.columns), soit libre (free.columns).');
      }
      if (fr.orphans.length > QUERY.orphansMax || !fr.orphans.every(function (o) {
        return isPlainObject(o) && qSameSet(Object.keys(o), ['key', 'label', 'cells', 'since']) && qText(o.key, 400) && qText(o.label, 200, true) &&
          qDay(o.since) && isPlainObject(o.cells) && Object.keys(o.cells).every(function (ck) { return isPlainObject(o.cells[ck]) && qScalar(o.cells[ck].value === undefined ? null : o.cells[ck].value); });
      })) err('free.orphans : ' + QUERY.orphansMax + ' saisies au plus { key, label, cells, since }.');
    }
  }
  function validateQueryTail(el, x, err) {
    var lr = x.lastRefresh;
    if (lr !== undefined && lr !== null && !(isPlainObject(lr) && qSameSet(Object.keys(lr), ['at', 'requested', 'served', 'rows', 'warnings', 'status', 'revision']) &&
        qText(lr.at, 40) && (lr.requested === null || qDay(lr.requested)) && isPlainObject(lr.served) &&
        Object.keys(lr.served).every(function (k) { return qText(k, 40, true) && qDay(lr.served[k]); }) &&
        typeof lr.rows === 'number' && Math.floor(lr.rows) === lr.rows && lr.rows >= 0 &&
        Array.isArray(lr.warnings) && lr.warnings.length <= 20 && lr.warnings.every(function (t) { return qText(t, 500); }) &&
        (lr.status === 'ok' || lr.status === 'warning') && typeof lr.revision === 'string' && /^[0-9a-f]{64}$/.test(lr.revision))) {
      err('lastRefresh : { at, requested, served, rows, warnings, status, revision } ou null attendu.');
    }
    if (hasOwn(el, 'excelLink') && el.excelLink !== null && el.excelLink !== undefined) err('un objet relié à Query ne peut pas être relié aussi à Excel (une seule source d\'automatisation).');
    if ((el.bindings || []).some(function (b) { return b && b.seriesId !== null && b.seriesId !== undefined; })) {
      err('un objet relié à Query ne peut pas être relié aussi au DataLoader (une seule source d\'automatisation).');
    }
  }
  function isHexOrNull(v) { return v === null || (typeof v === 'string' && HEX_COLOR.test(v)); }

  /** Style de texte prévu par l'emplacement, appliqué aux zones de texte seulement (même pour un emplacement d'objet). */
  function checkPlaceholderStyle(style, where, push) {
    if (!isPlainObject(style)) { push(where + ' : style doit être un objet.'); return; }
    Object.keys(style).forEach(function (k) {
      var v = style[k];
      if (STRUCTURE.PLACEHOLDER_STYLE_KEYS.indexOf(k) === -1) push(where + ' : clé de style inconnue « ' + k + ' ».');
      else if ((k === 'bold' || k === 'italic' || k === 'underline') && typeof v !== 'boolean') push(where + ' : ' + k + ' doit être un booléen.');
      else if (k === 'fontSizePt' && !(isNum(v) && v >= 1 && v <= 4000)) push(where + ' : fontSizePt de 1 à 4 000 attendu.');
      else if (k === 'fontFamily' && !isFontName(v)) push(where + ' : police invalide.');
      else if (k === 'color' && !(typeof v === 'string' && HEX_COLOR.test(v))) push(where + ' : color #RRGGBB attendue.');
      else if (k === 'background' && !isHexOrNull(v)) push(where + ' : background #RRGGBB ou null attendue.');
      else if (k === 'align' && contracts.TEXT_ALIGNS.indexOf(v) === -1) push(where + ' : alignement inconnu.');
      else if (k === 'verticalAlign' && contracts.VERTICAL_ALIGNS.indexOf(v) === -1) push(where + ' : ancrage vertical inconnu.');
    });
  }

  /** Dispositions valides : { layoutId: { placeholderKey: kind } }. */
  function checkLayouts(project, push, checkElement) {
    if (!hasOwn(project, 'layouts')) return {};
    if (!Array.isArray(project.layouts)) { push('layouts doit être un tableau.'); return {}; }
    var known = {};
    project.layouts.forEach(function (d) {
      if (!isPlainObject(d)) { push('Disposition invalide (objet attendu).'); return; }
      var lid = d.layoutId, where = 'Disposition ' + lid;
      Object.keys(d).forEach(function (k) { if (STRUCTURE.LAYOUT_KEYS.indexOf(k) === -1) push(where + ' : clé inconnue « ' + k + ' ».'); });
      if (typeof lid !== 'string' || !lid) { push('Disposition : layoutId manquant.'); return; }
      if (hasOwn(known, lid)) push(where + ' : layoutId dupliqué.');
      if (!isStructureName(d.name)) push(where + ' : nom de 1 à 120 caractères attendu.');
      if (STRUCTURE.LAYOUT_ORIGINS.indexOf(d.origin) === -1) push(where + ' : origin pptx ou trame attendu.');
      if (!isHexOrNull(d.background)) push(where + ' : background #RRGGBB ou null attendue.');
      var keys = {}, list = d.placeholders;
      if (!Array.isArray(list)) { push(where + ' : placeholders doit être un tableau.'); list = []; }
      list.forEach(function (e) {
        if (!isPlainObject(e)) { push(where + ' : emplacement invalide (objet attendu).'); return; }
        var key = e.placeholderKey, w = where + '/' + key;
        Object.keys(e).forEach(function (k) { if (STRUCTURE.PLACEHOLDER_KEYS.indexOf(k) === -1) push(w + ' : clé inconnue « ' + k + ' ».'); });
        if (typeof key !== 'string' || key.length > STRUCTURE.KEY_MAX || !PLACEHOLDER_KEY.test(key)) { push(where + ' : placeholderKey invalide ' + String(key).slice(0, 40) + '.'); return; }
        if (hasOwn(keys, key)) push(w + ' : placeholderKey dupliquée.');
        var kind = e.kind;
        if (STRUCTURE.PLACEHOLDER_KINDS.indexOf(kind) === -1) { push(w + ' : kind text ou object attendu.'); kind = 'object'; }
        keys[key] = kind;
        if (!isFrame(e.layout)) push(w + ' : layout incomplet ou hors de la slide.');
        checkPlaceholderStyle(e.style, w, push);
        if (typeof e.prompt !== 'string' || e.prompt.length > STRUCTURE.PROMPT_MAX || e.prompt.indexOf('\r') !== -1) push(w + ' : prompt de 0 à 500 caractères sans « \\r » attendu.');
      });
      var decor = d.decor;
      if (!Array.isArray(decor)) { push(where + ' : decor doit être un tableau.'); decor = []; }
      decor.forEach(function (el) {
        if (!isPlainObject(el)) { push(where + ' : élément de décor invalide.'); return; }
        var w = where + '/' + el.elementId;
        if (el.decor !== true) push(w + ' : un élément du décor porte decor: true.');
        if (hasOwn(el, 'placeholderKey')) push(w + ' : un élément du décor n\'a pas de placeholderKey.');
        checkElement(el, w, where);
      });
      // T05.22 × T05.28 : un connecteur du décor désigne un objet du MÊME décor (aucune référence orpheline)
      validateConnectorRefs({ slideId: where, elements: decor.filter(isPlainObject) }, push);
      known[lid] = keys;
    });
    return known;
  }

  function checkSections(project, order, push) {
    if (!hasOwn(project, 'sections')) return;
    if (!Array.isArray(project.sections)) { push('sections doit être un tableau.'); return; }
    var seen = {}, starts = {}, ranks = [];
    project.sections.forEach(function (s) {
      if (!isPlainObject(s)) { push('Section invalide (objet attendu).'); return; }
      var sid = s.sectionId, where = 'Section ' + sid;
      Object.keys(s).forEach(function (k) { if (STRUCTURE.SECTION_KEYS.indexOf(k) === -1) push(where + ' : clé inconnue « ' + k + ' ».'); });
      if (typeof sid !== 'string' || !sid) push('Section : sectionId manquant.');
      else if (hasOwn(seen, sid)) push(where + ' : sectionId dupliqué.');
      seen[sid] = true;
      if (!isStructureName(s.name)) push(where + ' : nom de 1 à 120 caractères attendu.');
      var start = s.startSlideId;
      if (typeof start !== 'string' || !hasOwn(order, start)) { push(where + ' : slide de départ inconnue ' + String(start).slice(0, 40) + '.'); return; }
      if (hasOwn(starts, start)) push(where + ' : slide de départ déjà utilisée par une autre section.');
      starts[start] = true;
      ranks.push(order[start]);
    });
    for (var i = 1; i < ranks.length; i++) {
      if (ranks[i] <= ranks[i - 1]) { push('sections : ordre différent de celui des slides.'); break; }
    }
    if (ranks.length && Math.min.apply(null, ranks) !== 0) push('sections : la première section doit commencer à la première slide.');
  }

  function validateStructure(project, push, checkElement) {
    var layouts = checkLayouts(project, push, checkElement), order = {};
    project.slides.forEach(function (slide, rank) {
      if (!isPlainObject(slide)) return;
      var sid = slide.slideId;
      if (typeof sid === 'string' && !hasOwn(order, sid)) order[sid] = rank;
      if (hasOwn(slide, 'hidden') && typeof slide.hidden !== 'boolean') push(sid + ' : hidden doit être un booléen.');
      var lid = slide.layoutId;
      if (hasOwn(slide, 'layoutId') && (typeof lid !== 'string' || !hasOwn(layouts, lid))) { push(sid + ' : layoutId inconnu ' + String(lid).slice(0, 40) + '.'); lid = null; }
      var slots = lid ? layouts[lid] : {}, used = {};
      (Array.isArray(slide.elements) ? slide.elements : []).forEach(function (el) {
        if (!isPlainObject(el)) return;
        var where = sid + '/' + el.elementId;
        ['decor', 'slideNumber'].forEach(function (k) { if (hasOwn(el, k) && typeof el[k] !== 'boolean') push(where + ' : ' + k + ' doit être un booléen.'); });
        if (el.slideNumber === true && el.kind !== 'text') push(where + ' : slideNumber réservé aux zones de texte.');
        if (!hasOwn(el, 'placeholderKey')) return;
        var key = el.placeholderKey;
        if (!lid) push(where + ' : placeholderKey sans disposition sur la slide.');
        else if (!hasOwn(slots, key)) push(where + ' : placeholderKey inconnue de la disposition ' + lid + ' (' + String(key).slice(0, 40) + ').');
        else if (slots[key] === 'text' && el.kind !== 'text') push(where + ' : l\'emplacement ' + key + ' attend une zone de texte.');
        if (hasOwn(used, key)) push(where + ' : placeholderKey ' + String(key).slice(0, 40) + ' déjà utilisée sur la slide.');
        used[key] = true;
        if (el.decor === true) push(where + ' : un élément du décor n\'a pas de placeholderKey.');
      });
    });
    checkSections(project, order, push);
  }

  /* --- Phase 5 (TASK 17) : dates des automatisations de cellules -------------
     Champs optionnels, validés à l'identique par trame/projets.py (_erreurs_dates_liaison) :
     - project.reportingDate : P11-08 — NON un point d'ancrage saisi (l'ancre des règles variables est la date du jour à Paris,
       DM.tableData.parisToday) mais la date de référence de la DERNIÈRE ACTUALISATION COMPLÈTE réussie (AAAA-MM-JJ) ou null ; elle n'a de
       sens que si project.pitContract === 'trame-pit-1' (sinon : ancienne date manuelle, jamais une preuve d'actualisation) ;
     - binding.dateRule (liaison « cell » reliée) : règle temporelle de la cellule ; reference (facultative,
       sauf pour fixed) = date de départ fixe propre à la cellule, absente = project.reportingDate ;
     - binding.observation { requested, observed } : date demandée et date réellement observée
       au dernier calcul (observed <= requested : jamais d'observation postérieure). */
  var ISO_DAY = /^(19|20|21)\d{2}-\d{2}-\d{2}$/;   // années 1900 à 2199 : mêmes bornes en Python
  var DATE_RULE_KEYS = { report: ['kind'], latest: ['kind'], ytd: ['kind'], fixed: ['kind', 'date'], offset: ['kind', 'n', 'unit'] };
  var DATE_RULE_UNITS = ['days', 'months', 'years'];
  var DATE_RULE_MAX_N = 10000;
  function isIsoDay(v) {
    if (typeof v !== 'string' || !ISO_DAY.test(v)) return false;
    var d = new Date(v + 'T00:00:00Z');
    return Number.isFinite(d.getTime()) && d.toISOString().slice(0, 10) === v;
  }
  function sameKeys(o, keys) {
    var own = Object.keys(o);
    return own.length === keys.length && keys.every(function (k) { return hasOwn(o, k); });
  }
  /* P9-07 (arbitrage du 12/11) : PÉRIODE d'une série de graphique reliée = dateRule de sa liaison « series »
     (sans performance) : début de l'historique, offset (n ≥ 1) / ytd / fixed ; reference facultative = date de FIN fixe
     (absente = project.reportingDate), admise aussi avec fixed (période fixe : date ≤ reference). Pas d'observation, sauf (08/12/2026)
     une série enregistrée avec sa fréquence : { requested: fin de période demandée, observed: dernière observation utilisée }.
     Validé à l'identique par trame/projets.py (_erreurs_dates_liaison). */
  var CHART_PERIOD_KINDS = ['offset', 'ytd', 'fixed'];
  /* P10-25 (arbitrage du 23/11, facultatif) : dateRule.end = fin RELATIVE { kind: 'offset', n 1..10000, unit } (début offset ou ytd, exclusive de reference) ;
     binding.frequency = fréquence des points affichés. Absentes = comportement historique. Parité : trame/projets.py. */
  var CHART_FREQUENCIES = ['source', 'daily', 'weekly', 'monthly', 'quarterly', 'yearly'];
  function checkBindingDates(b, where, push, elementKind) {
    var rule = b.dateRule, obs = b.observation;
    var w = where + ' : liaison ' + b.bindingId;
    var period = b.role === 'series' && elementKind === 'chart' && !b.performance;
    if (!isBlank(rule)) {
      if (!isPlainObject(rule)) push(w + ' : dateRule doit être un objet ou null.');
      else if ((b.role !== 'cell' && !(b.role === 'series' && b.performance) && !period) || typeof b.seriesId !== 'string' || !b.seriesId) push(w + ' : dateRule réservée à une liaison de cellule ou de série de graphique reliée à une série.');
      else if (typeof rule.kind !== 'string' || !hasOwn(DATE_RULE_KEYS, rule.kind)) push(w + ' : dateRule.kind inconnu ' + String(rule.kind).slice(0, 20) + '.');
      else if (period && CHART_PERIOD_KINDS.indexOf(rule.kind) === -1) push(w + ' : période de série de graphique : offset, ytd ou fixed attendu.');
      else if (!sameKeys(rule, DATE_RULE_KEYS[rule.kind].concat((rule.kind !== 'fixed' || period) && hasOwn(rule, 'reference') ? ['reference'] : [],
        period && rule.kind !== 'fixed' && hasOwn(rule, 'end') ? ['end'] : []))) push(w + ' : dateRule « ' + rule.kind + ' » attend exactement ' + DATE_RULE_KEYS[rule.kind].join(', ') + (rule.kind === 'fixed' && !period ? '' : ' (+ reference facultative)') + '.');
      else if (hasOwn(rule, 'reference') && !isIsoDay(rule.reference)) push(w + ' : dateRule.reference : date AAAA-MM-JJ attendue.');
      else if (rule.kind === 'fixed' && !isIsoDay(rule.date)) push(w + ' : dateRule.date : date AAAA-MM-JJ attendue.');
      else if (rule.kind === 'offset' && !(typeof rule.n === 'number' && Number.isInteger(rule.n) && rule.n >= (period ? 1 : 0) && rule.n <= DATE_RULE_MAX_N)) push(w + ' : dateRule.n : entier de ' + (period ? 1 : 0) + ' à ' + DATE_RULE_MAX_N + ' attendu.');
      else if (rule.kind === 'offset' && DATE_RULE_UNITS.indexOf(rule.unit) === -1) push(w + ' : dateRule.unit : days, months ou years attendu.');
      else if (period && rule.kind === 'fixed' && hasOwn(rule, 'reference') && rule.date > rule.reference) push(w + ' : période de série : début postérieur à la fin (reference).');
      else if (hasOwn(rule, 'end') && hasOwn(rule, 'reference')) push(w + ' : période de série : end (fin relative) et reference (fin fixe) sont exclusives.');
      else if (hasOwn(rule, 'end') && !(isPlainObject(rule.end) && sameKeys(rule.end, ['kind', 'n', 'unit']) && rule.end.kind === 'offset' && typeof rule.end.n === 'number' && Number.isInteger(rule.end.n)
        && rule.end.n >= 1 && rule.end.n <= DATE_RULE_MAX_N && DATE_RULE_UNITS.indexOf(rule.end.unit) !== -1)) push(w + ' : dateRule.end : { kind: offset, n entier de 1 à ' + DATE_RULE_MAX_N + ', unit days/months/years } attendu.');
    }
    if (hasOwn(b, 'frequency') && (!(b.role === 'series' && elementKind === 'chart' && !b.performance && isPlainObject(rule)) || CHART_FREQUENCIES.indexOf(b.frequency) === -1))
      push(w + ' : frequency : ' + CHART_FREQUENCIES.join(', ') + ' attendu, sur une série de graphique à période.');
    if (!isBlank(obs)) {
      if (!isPlainObject(obs) || !sameKeys(obs, ['requested', 'observed'])) push(w + ' : observation attend exactement requested et observed.');
      else if (period && !hasOwn(b, 'frequency')) push(w + ' : observation non prévue pour la période d’une série de graphique sans fréquence.');   // 08/12/2026 : avec fréquence = fin demandée / dernière observation de la dernière actualisation
      else if (isBlank(rule)) push(w + ' : observation sans dateRule.');
      else if (!isIsoDay(obs.requested) || !isIsoDay(obs.observed)) push(w + ' : observation : dates AAAA-MM-JJ attendues.');
      else if (obs.observed > obs.requested) push(w + ' : observation postérieure à la date demandée.');
    }
  }

  /* --- Validation des invariants (cadrage § 10.6) --------------------------- */

  /**
   * Vérifie la cohérence d'un projet. `lookup.getSeries` (optionnel) contrôle
   * aussi l'existence des séries référencées.
   * @returns {{ok:boolean, errors:string[]}}
   */
  function validateProject(project, lookup) {
    var errors = [];
    var push = function (msg) { errors.push(msg); };
    if (!isPlainObject(project)) return { ok: false, errors: ['Projet absent ou invalide.'] };
    if (DM.calculationContract) errors = errors.concat(DM.calculationContract.errors(project));
    if (project.schemaVersion !== contracts.SCHEMA_VERSION) push('schemaVersion inattendue : ' + project.schemaVersion);
    if (typeof project.projectId !== 'string' || !project.projectId) push('projectId manquant.');
    if (contracts.SOURCE_KINDS.indexOf(project.sourceKind) === -1) push('sourceKind invalide : ' + project.sourceKind);
    if (!isBlank(project.reportingDate) && !isIsoDay(project.reportingDate)) push('reportingDate : date AAAA-MM-JJ ou null attendue.');
    if (project.pitAnchor != null && project.pitAnchor !== 'previous-business-day' && !(isIsoDay(project.pitAnchor))) push('pitAnchor : « previous-business-day », date AAAA-MM-JJ ou null attendu.');
    if (!Array.isArray(project.slides)) return { ok: false, errors: errors.concat('slides doit être un tableau.') };

    var slideIds = {}, elementIds = {}, bindingIds = {}, automationIds = {};
    // G9 (contrat v1.1) : aucun nombre non fini, où que ce soit (JSON.stringify en ferait null sans le dire)
    nonFinite(project, '', []).forEach(function (path) { push(path + ' : nombre non fini (NaN ou infini) interdit.'); });
    var groupOwners = Object.create(null);
    project.slides.forEach(function (slide) {
      if (!isPlainObject(slide)) { push('Slide illisible (objet attendu).'); return; }
      if (!slide.slideId) push('Slide sans slideId.');
      else if (slideIds[slide.slideId]) push('slideId dupliqué : ' + slide.slideId);
      slideIds[slide.slideId] = true;
      if (!Array.isArray(slide.elements)) { push('elements absent sur ' + slide.slideId); return; }
      if (!isBlank(slide.background) && !(typeof slide.background === 'string' && HEX_COLOR.test(slide.background))) {
        push(slide.slideId + ' : background : couleur #RRGGBB ou null attendue.');
      }

      slide.elements.forEach(function (el) {
        if (!isPlainObject(el)) { push(slide.slideId + ' : élément illisible (objet attendu).'); return; }
        checkElement(el, slide.slideId + '/' + el.elementId, slide.slideId);
      });
      validateConnectorRefs(slide, push);   // T05.22
      var groups = Object.create(null);
      slide.elements.forEach(function (e, i) { if (isPlainObject(e) && typeof e.groupId === 'string' && e.groupId) (groups[e.groupId] = groups[e.groupId] || []).push(i); });
      Object.keys(groups).forEach(function (id) {
        var indices = groups[id];
        if (groupOwners[id] || indices.length < 2 || indices[indices.length-1]-indices[0]+1 !== indices.length) push(slide.slideId + ' : groupe attendu sur une slide, au moins deux membres contigus.');
        // P8-06 : un seul nom par groupe — porté par tous ses membres ou par aucun ; jamais choisi au hasard
        var names = indices.map(function (i) { var n = slide.elements[i].groupName; return n === undefined ? null : n; });
        if (names.some(function (n) { return n !== names[0]; })) push(slide.slideId + ' : groupe ' + id + ' : groupName différent selon les membres (même nom sur tous les membres, ou aucun).');
        groupOwners[id] = true;
      });
      if (Object.prototype.hasOwnProperty.call(slide, 'orientation') && ['portrait', 'landscape'].indexOf(slide.orientation) === -1) push(slide.slideId + ' : orientation portrait ou landscape attendue.');
      if (hasOwn(slide, 'templateRef') && !validTemplateRef(slide.templateRef)) push(slide.slideId + ' : templateRef invalide.');
      if (hasOwn(slide, 'notes') && !validNotes(slide.notes)) push(slide.slideId + ' : notes : texte de 1 à ' + NOTES_MAX + ' caractères attendu, sans caractère de contrôle.');   // notes de l'orateur
    });
    validateStructure(project, push, checkElement);   // contrat v1.4 (T05.28) : sections, slides masquées, dispositions
    return { ok: errors.length === 0, errors: errors };

    /** Règles d'un élément (slide ou décor d'une disposition) ; identifiants uniques dans tout le projet. */
    function checkElement(el, where, owner) {
      ['groupId','lastGroupId'].forEach(function (key) { if (hasOwn(el,key) && !(el[key] === null || (typeof el[key] === 'string' && /^[A-Za-z0-9_-]{1,80}$/.test(el[key])))) push(where + ' : ' + key + ' invalide.'); });
      if (hasOwn(el, 'groupName') && !validGroupName(el.groupName)) push(where + ' : groupName invalide (texte non vide de 1 à ' + GROUP_NAME_MAX + ' caractères, sans caractère de contrôle).');
      else if (hasOwn(el, 'groupName') && el.groupName !== null && !(typeof el.groupId === 'string' && el.groupId)) push(where + ' : groupName sans groupe (groupId absent).');
      if (hasOwn(el, 'fixedFrame') && el.fixedFrame !== null) {   // P12-33 : Cadre fixe (clé facultative, absente = mode normal) ; même règle dans trame/projets.py
        if (typeof el.fixedFrame !== 'boolean') push(where + ' : fixedFrame doit être un booléen.');
        else if (el.fixedFrame && el.kind !== 'table') push(where + ' : fixedFrame réservé aux tableaux.');
      }
      if (hasOwn(el, 'excelLink') && el.excelLink !== null) {   // P9-12
        validateExcelLink(el, where, push);
        var aid = isPlainObject(el.excelLink) ? el.excelLink.automationId : null;
        if (typeof aid === 'string' && automationIds[aid]) push(where + ' : identifiant automation dupliqué ' + aid + '.');
        if (typeof aid === 'string') automationIds[aid] = true;
      }
      if (hasOwn(el, 'queryLink') && el.queryLink !== null) {   // 09/12/2026 : objet Query
        validateQueryLink(el, where, push);
        var qid = isPlainObject(el.queryLink) ? el.queryLink.automationId : null;
        if (typeof qid === 'string' && automationIds[qid]) push(where + ' : identifiant automation dupliqué ' + qid + '.');
        if (typeof qid === 'string') automationIds[qid] = true;
      }
      if (hasOwn(el, 'tableLink') && el.tableLink !== null) {   // P12-12 : graphique relié à un tableau (miroir : trame/table_chart_link.py)
        if (el.kind !== 'chart') push(where + ' : tableLink : réservé aux graphiques.');
        else {
          if (hasOwn(el, 'excelLink') && el.excelLink !== null) push(where + ' : tableLink : un objet relié à Excel ne peut pas aussi être relié à un tableau (une seule source d\'automatisation).');
          var tlv = typeof window !== 'undefined' && window.DeckMaker && window.DeckMaker.tableChartLink && window.DeckMaker.tableChartLink.validateLink;
          if (tlv) tlv(el.tableLink, function (m) { push(where + ' : ' + m); });
          else if (!isPlainObject(el.tableLink)) push(where + ' : tableLink : objet attendu.');
          var tlb = {};
          (Array.isArray(el.bindings) ? el.bindings : []).forEach(function (b) { if (isPlainObject(b)) tlb[b.bindingId] = b; });
          ((el.content && Array.isArray(el.content.series)) ? el.content.series : []).forEach(function (s) {
            if (isPlainObject(s) && tlb[s.bindingId] && tlb[s.bindingId].seriesId) push(where + ' : tableLink : une série reliée au catalogue DataLoader ne peut pas coexister avec une liaison à un tableau.');
          });
        }
      }
      if (!el.elementId) push('Élément sans elementId sur ' + owner);
      else if (elementIds[el.elementId]) push('elementId dupliqué : ' + el.elementId);
      elementIds[el.elementId] = true;
      if (contracts.ELEMENT_KINDS.indexOf(el.kind) === -1) push(where + ' : kind invalide ' + el.kind);
      var l = el.layout;
      if (!l || [l.x, l.y, l.width, l.height].some(function (v) { return typeof v !== 'number'; })) {
        push(where + ' : layout incomplet.');
      } else if (!layoutInWorkspace(l)) {
        // P12-17 : un élément peut dépasser de la slide, ou en être entièrement sorti (comme PowerPoint) ;
        // seules les valeurs non finies, nulles ou aberrantes sont refusées.
        push(where + ' : layout hors de l\'espace de travail (valeurs non finies, nulles ou aberrantes).');
      }
      if (!Array.isArray(el.bindings)) { push(where + ' : bindings doit être un tableau.'); return; }

      // Chaque liaison est unique et référencée exactement une fois par le contenu.
      var refs = {};
      var countRefs = function (node) {
        if (Array.isArray(node)) { node.forEach(countRefs); return; }
        if (!isPlainObject(node)) return;
        Object.keys(node).forEach(function (k) {
          if ((k === 'bindingId' || k === 'sourceBindingId') && typeof node[k] === 'string') refs[node[k]] = (refs[node[k]] || 0) + 1;
          else countRefs(node[k]);
        });
      };
      countRefs(el.content);
      el.bindings.forEach(function (b) {
        if (!isPlainObject(b)) { push(where + ' : liaison illisible (objet attendu).'); return; }
        if (!b.bindingId) { push(where + ' : liaison sans bindingId.'); return; }
        if (bindingIds[b.bindingId]) push('bindingId dupliqué : ' + b.bindingId);
        bindingIds[b.bindingId] = true;
        if (refs[b.bindingId] !== 1) push(where + ' : liaison ' + b.bindingId + ' référencée ' + (refs[b.bindingId] || 0) + ' fois (attendu : 1).');
        if (contracts.BINDING_ROLES.indexOf(b.role) === -1) push(where + ' : rôle de liaison invalide ' + b.role);
        if ((b.seriesId === null) !== (b.universeId === null)) push(where + ' : seriesId et universeId doivent être tous deux renseignés ou tous deux null (' + b.bindingId + ').');
        checkBindingDates(b, where, push, el.kind);
        if (b.seriesId && lookup && typeof lookup.getSeries === 'function') {
          var ser = lookup.getSeries(b.seriesId);
          if (!ser) push(where + ' : série introuvable ' + b.seriesId);
          else if (ser.universeId !== b.universeId) push(where + ' : univers incohérent pour ' + b.seriesId);
        }
      });
      Object.keys(refs).forEach(function (id) {
        if (!el.bindings.some(function (b) { return isPlainObject(b) && b.bindingId === id; })) push(where + ' : référence à une liaison inexistante ' + id);
      });

      if (el.kind === 'chart' && el.content && hasOwn(el.content, 'benchmark')) {   // P11-36 : benchmark synthétique (miroir Python : trame/benchmark.py)
        var bmv = typeof window !== 'undefined' && window.DeckMaker && window.DeckMaker.benchmark && window.DeckMaker.benchmark.validateStored;
        if (bmv) { var bmr = bmv(el.content.benchmark); if (bmr.error) push(where + ' : benchmark synthétique : ' + bmr.error); }
        else if (!isPlainObject(el.content.benchmark)) push(where + ' : benchmark synthétique illisible.');
      }
      if (el.kind === 'chart' && el.content && Array.isArray(el.content.series)) {
        if (!el.content.series.every(isPlainObject)) { push(where + ' : série illisible (objet attendu).'); return; }
        var keys = el.content.series.map(function (s) { return s.seriesKey; });
        var styles = (el.style && el.style.seriesStyles) || {};
        keys.forEach(function (k) { if (!styles[k]) push(where + ' : seriesStyles manquant pour ' + k); });
        Object.keys(styles).forEach(function (k) { if (keys.indexOf(k) === -1) push(where + ' : seriesStyles orphelin ' + k); });
        if (keys.length > contracts.LIMITS.chartMaxSeries) push(where + ' : plus de ' + contracts.LIMITS.chartMaxSeries + ' séries.');
      }
      if (el.kind === 'table' && el.content && Array.isArray(el.content.columns)) {
        if (!el.content.columns.every(isPlainObject) || !Array.isArray(el.content.rows) ||
            !el.content.rows.every(function (r) { return isPlainObject(r) && isPlainObject(r.cells); })) {
          push(where + ' : tableau illisible (colonnes, lignes ou cellules).'); return;
        }
        var cols = el.content.columns.map(function (c) { return c.columnKey; });
        el.content.rows.forEach(function (r) {
          Object.keys(r.cells).forEach(function (ck) { if (cols.indexOf(ck) === -1) push(where + ' : cellule hors colonne ' + ck); });
        });
      }
      validatePoc2Element(el, where, push);
    }
  }

  /* --- Migration poc-1 → poc-2 (contrat § 10) ---------------------------------- */

  /** Remplace par null, en place, chaque couleur non conforme ; signale chacune (M4). */
  function replaceBadColors(node, path, onReplace) {
    if (Array.isArray(node)) { node.forEach(function (x, i) { replaceBadColors(x, path + '[' + i + ']', onReplace); }); return; }
    if (!isPlainObject(node)) return;
    Object.keys(node).forEach(function (k) {
      var v = node[k], p = path ? path + '.' + k : k;
      if (COLOR_KEY.test(k) && v !== null && typeof v !== 'object' && !(typeof v === 'string' && HEX_COLOR.test(v))) {
        node[k] = null;
        onReplace(p, v);
      } else if (v && typeof v === 'object') {
        replaceBadColors(v, p, onReplace);
      }
    });
  }
  /** Étapes M2 à M4 sur un élément (copie modifiable) ; changes reçoit le rapport. */
  function migrateElementInPlace(el, slideId, changes) {
    var note = function (path, action, extra) {
      var c = { slideId: slideId, elementId: el.elementId === undefined ? null : el.elementId, path: path, action: action };
      Object.keys(extra || {}).forEach(function (k) { c[k] = extra[k]; });
      changes.push(c);
    };
    if (el.kind === 'text') {
      if (!isPlainObject(el.content)) return fail(ERROR_CODES.INVALID_VALUE, 'Zone de texte sans contenu lisible (' + el.elementId + ').');
      var t = el.content.text;
      if (typeof t !== 'string') return fail(ERROR_CODES.INVALID_VALUE, 'Zone de texte sans texte lisible (' + el.elementId + ') : migration refusée.');
      // paragraphes déjà là dans un poc-1 : écrits hors contrat ; ni les garder (texte à réécrire) ni les jeter (perte)
      if (hasOwn(el.content, 'paragraphs')) return fail(ERROR_CODES.INVALID_VALUE, 'Zone de texte ' + el.elementId + ' : champ paragraphs inattendu dans un projet poc-1 : migration refusée.');
      var n = t.replace(/\r\n?/g, '\n');
      if (n !== t) note('content.text', 'normalized', { before: t, after: n, reason: 'retours chariot remplacés par des sauts de ligne' });
      el.content.paragraphs = textFromPlain(n);
      note('content.paragraphs', 'added', { reason: 'texte structuré poc-2 (une ligne = un paragraphe)' });
      el.content.text = n;
    }
    replaceBadColors(el, '', function (path, before) {
      note(path, 'replaced', { before: before, after: null, reason: 'couleur non conforme (#RRGGBB attendu)' });
    });
    // G8 (contrat v1.1) : image = null, données intégrées ou fichier du serveur Trame
    if (el.kind === 'image' && isPlainObject(el.content) && !isBlank(el.content.src) && !isTrameImageSrc(el.content.src)) {
      note('content.src', 'replaced', { before: el.content.src, after: null, reason: 'adresse d\'image non conforme (fichier Trame ou données intégrées attendus)' });
      el.content.src = null;
    }
    return ok(true);
  }
  /* Phase 5 (P5-03, décisions du 28/10) : plus de ligne d'en-tête ni de bandes automatiques. A1 : l'en-tête
     affiché devient une VRAIE 1re ligne, couleurs et gras en styles explicites (même rendu) ; A2 : les bandes deviennent
     des fonds de ligne explicites ; A3 : un en-tête masqué garde ses intitulés (columns[].header), sans affichage.
     Parité : poc2.py › _sans_entete (même règle, mêmes valeurs). Idempotent : un tableau migré n'a plus rien à migrer. */
  var LEGACY_HEADER = { background: '#1D4274', color: '#FFFFFF', band: '#F5F7FA' };   // jetons CSS de l'ancien rendu
  var HEADER_KEYS = ['headerBackground', 'headerColor', 'headerBold', 'headerCellStyles', 'bodyBandBackground'];
  var HEADER_REASON = 'tableau sans en-tête (P5) : rendu conservé en styles explicites';
  function tableNeedsMigration(el) {
    var st = isPlainObject(el) && el.kind === 'table' ? el.style : null;
    return isPlainObject(st) && (st.showHeader !== false || st.zebra === true || HEADER_KEYS.some(function (k) { return hasOwn(st, k); }));
  }
  function round2(n) { return Math.round(n * 100) / 100; }
  function migrateTableHeader(el, slideId, changes) {
    var c = isPlainObject(el) ? el.content : null;
    if (!tableNeedsMigration(el) || !isPlainObject(c) || !Array.isArray(c.rows) || !Array.isArray(c.columns) ||
        !c.columns.concat(c.rows).every(isPlainObject)) return;   // tableau illisible : laissé tel quel, la validation le signale
    var st = el.style;
    if (['rowStyles', 'cellStyles', 'headerCellStyles'].some(function (k) { return !isBlank(st[k]) && !isPlainObject(st[k]); })) return;
    var before = clone(st);   // rapport réversible : chaque clé de style changée, avec avant / après
    ['rowStyles', 'cellStyles'].forEach(function (k) { if (hasOwn(st, k) && isBlank(st[k])) delete st[k]; });
    var note = function (path, action, extra) {
      var x = { slideId: slideId, elementId: el.elementId === undefined ? null : el.elementId, path: path, action: action };
      Object.keys(extra || {}).forEach(function (k) { x[k] = extra[k]; });
      x.reason = HEADER_REASON;
      changes.push(x);
    };
    var keys = c.columns.map(function (col) { return col.columnKey; });
    if (st.zebra === true) {   // A2 : indices du corps AVANT l'ajout de la ligne d'en-tête
      var band = st.bodyBandBackground || LEGACY_HEADER.band;
      st.rowStyles = st.rowStyles || {};
      c.rows.forEach(function (r, i) {
        if (i % 2 !== 1 || !isBlank((st.rowStyles[r.rowKey] || {}).background)) return;
        st.rowStyles[r.rowKey] = st.rowStyles[r.rowKey] || {};
        st.rowStyles[r.rowKey].background = band;
      });
    }
    if (st.showHeader !== false) {   // A1
      var taken = {}, key = 'r0', n = 1;
      c.rows.forEach(function (r) { taken[r.rowKey] = true; });
      if (taken[key]) { while (taken['rh' + n]) n += 1; key = 'rh' + n; }
      var own = st.headerCellStyles || {}, size = st.fontSizePt || 11, cells = {}, styles = {};
      var sizes = keys.map(function (k) { return (own[k] || {}).fontSizePt || size; }).concat([size]);
      c.columns.forEach(function (col) {
        cells[col.columnKey] = { value: typeof col.header === 'string' ? col.header : '', bindingId: null };
        styles[col.columnKey] = clone(own[col.columnKey] || {});
        styles[col.columnKey].format = { kind: 'text', decimals: 0, currency: null };
      });
      c.rows.unshift({ rowKey: key, cells: cells });
      st.rowStyles = st.rowStyles || {};
      st.rowStyles[key] = { background: st.headerBackground || LEGACY_HEADER.background, color: st.headerColor || LEGACY_HEADER.color,
        bold: st.headerBold !== false, heightPt: round2(Math.min(400, Math.max(4, Math.max.apply(null, sizes) * 1.2 + 0.75 + 4))) };
      st.cellStyles = st.cellStyles || {};
      st.cellStyles[key] = styles;
      note('content.rows.@' + key, 'added');
    }
    HEADER_KEYS.forEach(function (k) { delete st[k]; });
    st.showHeader = false;
    st.zebra = false;
    if (isBlank(st.rowStyles) || !Object.keys(st.rowStyles).length) delete st.rowStyles;
    ['showHeader', 'zebra', 'rowStyles', 'cellStyles'].concat(HEADER_KEYS).forEach(function (k) {
      var had = hasOwn(before, k), has = hasOwn(st, k);
      if (had && !has) note('style.' + k, 'removed', { before: before[k] });
      else if (!had && has) note('style.' + k, 'added', { after: clone(st[k]) });
      else if (has && !sameValue(before[k], st[k])) note('style.' + k, 'converted', { before: before[k], after: clone(st[k]) });
    });
  }
  /** Égalité profonde de valeurs JSON (ordre des clés indifférent), comme == en Python. */
  function sameValue(a, b) {
    if (a === b) return true;
    if (Array.isArray(a) || Array.isArray(b)) return Array.isArray(a) && Array.isArray(b) && a.length === b.length && a.every(function (x, i) { return sameValue(x, b[i]); });
    if (!isPlainObject(a) || !isPlainObject(b)) return false;
    var ka = Object.keys(a), kb = Object.keys(b);
    return ka.length === kb.length && ka.every(function (k) { return hasOwn(b, k) && sameValue(a[k], b[k]); });
  }
  function readableStructure(project) {
    return Array.isArray(project.slides) && project.slides.every(function (s) {
      return isPlainObject(s) && Array.isArray(s.elements) && s.elements.every(isPlainObject);
    });
  }
  /**
   * Migre un projet vers la version courante (contrat § 10) : pur (l'entrée n'est pas modifiée), idempotent,
   * tout ou rien. Renvoie { ok:true, value, report: { from, to, changes } } ou { ok:false, error }.
   */
  function migrateProject(project) {
    if (!isPlainObject(project)) return fail(ERROR_CODES.INVALID_VALUE, 'Projet absent ou invalide.');
    var from = project.schemaVersion, to = contracts.SCHEMA_VERSION;
    if (from === to) {   // P5 : tableaux sans en-tête, aussi pour un projet déjà à la version courante
      var same = clone(project), done = [];
      if (readableStructure(same)) same.slides.forEach(function (s) { s.elements.forEach(function (e) { migrateTableHeader(e, s.slideId, done); }); });
      return { ok: true, value: same, report: { from: from, to: to, changes: done } };
    }
    if (contracts.READABLE_SCHEMA_VERSIONS.indexOf(from) === -1) return fail(ERROR_CODES.INVALID_VALUE, 'Version de schéma inconnue : ' + from + '.');
    if (!readableStructure(project)) return fail(ERROR_CODES.INVALID_VALUE, 'Projet illisible : slides ou éléments invalides.');
    var copy = clone(project), changes = [{ slideId: null, elementId: null, path: 'schemaVersion', action: 'version', before: from, after: to }];
    copy.schemaVersion = to;
    for (var i = 0; i < copy.slides.length; i++) {
      var slide = copy.slides[i];
      if (!isBlank(slide.background) && !(typeof slide.background === 'string' && HEX_COLOR.test(slide.background))) {
        changes.push({ slideId: slide.slideId, elementId: null, path: 'background', action: 'replaced', before: slide.background, after: null,
          reason: 'couleur non conforme (#RRGGBB attendu)' });
        slide.background = null;
      }
      for (var j = 0; j < slide.elements.length; j++) {
        var r = migrateElementInPlace(slide.elements[j], slide.slideId, changes);
        if (!r.ok) return r;
        migrateTableHeader(slide.elements[j], slide.slideId, changes);
      }
    }
    return { ok: true, value: copy, report: { from: from, to: to, changes: changes } };
  }
  /** Même règle pour un élément isolé (presse-papiers, modèle local). */
  function migrateElement(element, fromVersion) {
    if (!isPlainObject(element)) return fail(ERROR_CODES.INVALID_VALUE, 'Élément absent ou invalide.');
    var to = contracts.SCHEMA_VERSION;
    if (fromVersion === to) {   // P5 : tableau sans en-tête (presse-papiers d'un onglet antérieur, modèle local)
      var same = clone(element), done = [];
      migrateTableHeader(same, null, done);
      return { ok: true, value: same, report: { from: fromVersion, to: to, changes: done } };
    }
    if (contracts.READABLE_SCHEMA_VERSIONS.indexOf(fromVersion) === -1) return fail(ERROR_CODES.INVALID_VALUE, 'Version de schéma inconnue : ' + fromVersion + '.');
    var copy = clone(element), changes = [];
    var r = migrateElementInPlace(copy, null, changes);
    if (!r.ok) return r;
    migrateTableHeader(copy, null, changes);
    return { ok: true, value: copy, report: { from: fromVersion, to: to, changes: changes } };
  }

  /* --- Formatage d'affichage (fr-FR) ---------------------------------------- */

  var NNBSP = ' ';

  /** "2026-10-14" → "14/10/2026" ; horodatage ISO → "14/10/2026 08:30" (Europe/Paris) ; null → "Non renseigné". */
  function formatDate(iso, options) {
    if (iso === null || iso === undefined || iso === '') return MESSAGES.missingValue;
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
    if (m) return m[3] + '/' + m[2] + '/' + m[1];
    var d = new Date(iso);
    if (isNaN(d.getTime())) return MESSAGES.missingValue;
    var withTime = !options || options.withTime !== false;
    var fmt = { timeZone: 'Europe/Paris', day: '2-digit', month: '2-digit', year: 'numeric' };
    if (withTime) { fmt.hour = '2-digit'; fmt.minute = '2-digit'; }
    return new Intl.DateTimeFormat('fr-FR', fmt).format(d).replace(',', '');
  }

  /** P12-27 : exposant décimal de chaque unité d'affichage (×1 = aucun). */
  var DISPLAY_UNIT_EXP = { k: 3, M: 6, Md: 9 };
  /** Valeur décalée de la puissance de 10 de l'unité, sous forme de chaîne décimale EXACTE (Intl.NumberFormat la lit sans erreur
      flottante) ; sans unité, la valeur elle-même. Même résultat que le décalage Decimal de export_formats.py. */
  function scaledForDisplay(value, unit) {
    var e = DISPLAY_UNIT_EXP[unit];
    if (!e || typeof value !== 'number' || !isFinite(value)) return value;
    var parts = value.toExponential().split('e');   // plus court aller-retour : mantisse décimale + exposant
    return parts[0] + 'e' + (Number(parts[1]) - e);
  }
  /** Texte brut (sans unité ni séparateur de milliers) d'une valeur numérique, pour l'édition d'une cellule affichée dans une unité. */
  function rawNumberText(value) {
    if (typeof value !== 'number' || !isFinite(value)) return String(value);
    // P12-27-C3 : écriture décimale complète (jamais d'exposant, que la saisie ne lit pas) des chiffres du plus court
    // aller-retour : Number(texte) redonne exactement la valeur enregistrée, sans limite de décimales
    var p = Math.abs(value).toExponential().split('e'), digits = p[0].replace('.', ''), point = Number(p[1]) + 1;
    var s = point <= 0 ? '0,' + '0'.repeat(-point) + digits
      : point >= digits.length ? digits + '0'.repeat(point - digits.length) : digits.slice(0, point) + ',' + digits.slice(point);
    if (/^[1-9]\d{0,2},\d{3}$/.test(s)) s += '0';   // « 1,234 » serait lu comme ambigu (milliers ou décimales)
    return (value < 0 ? '-' : '') + s;
  }
  /**
   * Formate une valeur numérique selon un format { kind, decimals, currency }.
   * percent : valeur en points de % (2.35 → "2,35 %") ; bps : 125 → "125 pb".
   */
  function formatNumber(value, format) {
    if (value === null || value === undefined || value === '' || (typeof value === 'number' && !isFinite(value))) {
      return MESSAGES.missingValue;
    }
    var f = format || { kind: 'number', decimals: 2 };
    if (f.kind === 'text' || typeof value !== 'number') return String(value);
    if (f.kind === 'date') return formatDate(value, { withTime: false });
    var d = typeof f.decimals === 'number' ? f.decimals : 2;
    var opts = { minimumFractionDigits: d, maximumFractionDigits: d };
    if (f.kind === 'percent' && f.percentBasis === 'fraction') { opts.style = 'percent'; return new Intl.NumberFormat('fr-FR', opts).format(value); }
    // P12-27 : unité d'AFFICHAGE (k, M, Md ; Nombre et Devise seulement) = décalage décimal EXACT de la valeur, sans division flottante ;
    // la valeur enregistrée n'est jamais modifiée et l'arrondi n'a lieu qu'une fois, à l'affichage.
    var shown = (f.kind === 'number' || f.kind === 'currency') ? scaledForDisplay(value, f.displayUnit) : value;
    if (f.kind === 'currency' && f.currency) {
      opts.style = 'currency';
      opts.currency = f.currency;
      return new Intl.NumberFormat('fr-FR', opts).format(shown);
    }
    var s = new Intl.NumberFormat('fr-FR', opts).format(shown);
    if (f.kind === 'percent') return s + NNBSP + '%';
    if (f.kind === 'bps') return s + NNBSP + 'pb';
    return s;
  }

  /* Phase 6 (P6-18) : texte affiché d'un champ dynamique. La valeur brute n'est jamais modifiée : seul son affichage
     dépend du format (milliers, signe +, suffixe ; pour une date : motif). Valeur absente → « Non renseigné ». */
  var MONTHS_FR = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
  var MONTHS_SHORT = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
  var WEEKDAYS_FR = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];
  var NBSP = String.fromCharCode(160);
  function formatDatePattern(iso, pattern) {
    var m = typeof iso === 'string' ? /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso) : null;
    if (!m) return MESSAGES.missingValue;
    var month = MONTHS_FR[Number(m[2]) - 1] || '', short = MONTHS_SHORT[Number(m[2]) - 1] || '';
    var dayNum = String(Number(m[3]));
    if (pattern === 'd mmmm yyyy') return dayNum + ' ' + month + ' ' + m[1];
    if (pattern === 'd mmm yyyy') return dayNum + ' ' + short + ' ' + m[1];
    if (pattern === 'dddd d mmmm yyyy') {
      var wdDate = new Date(iso + 'T12:00:00Z');   // un jour impossible n'est jamais normalisé en une autre date : jour de la semaine vide
      var wd = (Number(m[1]) >= 1 && !isNaN(wdDate.getTime()) && wdDate.toISOString().slice(0, 10) === iso) ? (WEEKDAYS_FR[wdDate.getUTCDay()] || '') : '';
      return wd + ' ' + dayNum + ' ' + month + ' ' + m[1];
    }
    if (pattern === 'mmmm yyyy') return month.charAt(0).toUpperCase() + month.slice(1) + ' ' + m[1];
    if (pattern === 'mmm yyyy') return short + ' ' + m[1];
    if (pattern === 'mm/yyyy') return m[2] + '/' + m[1];
    if (pattern === 'yyyy') return m[1];
    if (pattern === 'yyyy-mm-dd') return m[1] + '-' + m[2] + '-' + m[3];
    if (pattern === 'dd/mm/yy') return m[3] + '/' + m[2] + '/' + m[1].slice(2);
    return m[3] + '/' + m[2] + '/' + m[1];
  }
  function formatTextField(field) {
    var f = field || {}, fmt = f.format || { kind: 'number', decimals: 2, currency: null };
    if (fmt.kind === 'date') return formatDatePattern(f.value, fmt.pattern);
    var v = f.value;
    if (typeof v !== 'number' || !isFinite(v)) return MESSAGES.missingValue;
    var d = typeof fmt.decimals === 'number' ? fmt.decimals : 2;
    var opts = { minimumFractionDigits: d, maximumFractionDigits: d, useGrouping: fmt.thousands !== false };
    if (fmt.plusSign === true) opts.signDisplay = 'exceptZero';
    if (fmt.kind === 'percent' && fmt.percentBasis === 'fraction') {
      opts.style = 'percent';
      return new Intl.NumberFormat('fr-FR', opts).format(v) + (fmt.suffix ? NBSP + fmt.suffix : '');
    }
    if (fmt.kind === 'currency' && fmt.currency) { opts.style = 'currency'; opts.currency = fmt.currency; }
    var s = new Intl.NumberFormat('fr-FR', opts).format(v);
    if (fmt.kind === 'percent') s += NNBSP + '%';
    else if (fmt.kind === 'bps') s += NNBSP + 'pb';
    if (typeof fmt.suffix === 'string' && fmt.suffix) s += NBSP + fmt.suffix;
    return s;
  }

  function formatFrequency(freq) {
    return (freq && contracts.FREQUENCY_LABELS[freq]) || MESSAGES.missingValue;
  }

  function formatDataStatus(status) {
    return (status && contracts.DATA_STATUS_LABELS[status]) || MESSAGES.missingValue;
  }

  /** Échappement HTML — obligatoire avant toute insertion via innerHTML. */
  function escapeHtml(value) {
    return String(value === null || value === undefined ? '' : value)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  /* --- Événements (UI_CONTRACTS.md § 8) ------------------------------------- */

  var knownEvents = Object.keys(EVENTS).map(function (k) { return EVENTS[k]; });

  function dispatch(name, detail, cancelable) {
    if (knownEvents.indexOf(name) === -1 && global.console) {
      global.console.warn('[DeckMaker:utils] Événement hors contrat : ' + name);
    }
    if (typeof global.document === 'undefined' || typeof global.CustomEvent !== 'function') return true;
    var payload = deepFreeze(cloneDetail(detail === undefined ? {} : detail));
    var ev = new global.CustomEvent(name, { detail: payload, bubbles: false, cancelable: cancelable });
    return global.document.dispatchEvent(ev);
  }

  /** Événement d'information : rien n'est attendu en retour. */
  function notify(name, detail) { dispatch(name, detail, false); }

  /**
   * Événement d'intention : demande une action hors module (navigation, export…).
   * Un intégrateur l'accepte en appelant event.preventDefault() dans son écouteur.
   * @returns {{handled:boolean}} — handled=false : le module affiche lui-même
   *          son repli (ex. MESSAGES.connectionLater).
   */
  function requestIntent(name, detail) {
    if (contracts.INTENT_EVENTS.indexOf(name) === -1 && global.console) {
      global.console.warn('[DeckMaker:utils] ' + name + ' n\'est pas un événement d\'intention.');
    }
    return { handled: !dispatch(name, detail, true) };
  }

  /** Journalise une erreur (console + événement dm:error). Ne lève jamais. */
  function reportError(moduleName, error) {
    var e = error || {};
    var detail = {
      module: String(moduleName || 'unknown'),
      code: e.code || ERROR_CODES.UNKNOWN,
      message: e.message || MESSAGES.unexpectedError,
      details: e.details === undefined ? null : e.details
    };
    try {
      if (global.console) global.console.error('[DeckMaker:' + detail.module + ']', detail.code, detail.message, detail.details);
      dispatch(EVENTS.ERROR, JSON.parse(JSON.stringify(detail)), false);
    } catch (ignored) { /* la journalisation ne doit jamais casser l'interface */ }
  }

  /* --- Stockage local de démonstration (UI_CONTRACTS.md § 10.3) ------------- */

  var storage = {
    /** Lit dm:<key> ; renvoie `fallback` si absent, illisible ou stockage bloqué. */
    get: function (key, fallback) {
      try {
        var raw = global.localStorage.getItem(contracts.STORAGE_PREFIX + key);
        return raw === null ? fallback : JSON.parse(raw);
      } catch (e) { return fallback; }
    },
    set: function (key, value) {
      try {
        global.localStorage.setItem(contracts.STORAGE_PREFIX + key, JSON.stringify(value));
        return ok(true);
      } catch (e) {
        return fail(ERROR_CODES.STORAGE, 'Stockage local indisponible ou plein.', { key: key });
      }
    },
    remove: function (key) {
      try { global.localStorage.removeItem(contracts.STORAGE_PREFIX + key); return ok(true); }
      catch (e) { return fail(ERROR_CODES.STORAGE, 'Stockage local indisponible.', { key: key }); }
    }
  };

  var utils = {
    ok: ok,
    fail: fail,
    createId: createId,
    clone: clone,
    deepFreeze: deepFreeze,
    nowIso: nowIso,
    parsePath: parsePath,
    getAtPath: getAtPath,
    applyElementChange: applyElementChange,
    setOptionalPath: setOptionalPath,
    migrateProject: migrateProject,
    migrateElement: migrateElement,
    isTrameImageSrc: isTrameImageSrc,
    text: Object.freeze({ fromPlainText: textFromPlain, toPlainText: textToPlain, isSimple: textIsSimple, normalize: textNormalize,
      displayText: function (paras) { return (paras || []).map(function (p) { return p.runs.map(function (r) { return r.field ? formatTextField(r.field) : r.text; }).join(''); }).join('\n'); }
    }),
    applyBindingReplacement: applyBindingReplacement,
    findSlide: findSlide,
    findElement: findElement,
    duplicateSlide: duplicateSlide,
    duplicateElement: duplicateElement,
    duplicateProject: duplicateProject,
    // T05.22 : formes à texte et connecteurs
    shapes: Object.freeze({
      isStroke: isStrokeShape, isConnector: isConnectorEl, connectorEnds: connectorEnds, detachEnd: detachEnd,
      remapConnector: remapConnector, acceptsText: shapeAcceptsText, hasText: shapeHasText
    }),
    createBlankSlide: createBlankSlide,
    slideSize: slideSize,
    createBlankProject: createBlankProject,
    createElement: createElement,
    createTemplate: createTemplate,
    buildPanelContext: buildPanelContext,
    validateProject: validateProject,
    layoutInWorkspace: layoutInWorkspace,   // P12-17
    // P10-14 : même validateur que style.cellStyles, utilisé pour les styles individuels d'un thème de tableau (retourne la liste des erreurs)
    validateCellStyle: function (cs, where) { var errs = []; validateCellStyle(cs, where || 'style', function (m) { errs.push(m); }); return errs; },
    // P10-21 (contre-audit V108) : contrôle de la trace style.appliedTheme avant tout retrait d'un thème (retourne la liste des erreurs)
    appliedThemeErrors: function (at, kind) { var errs = []; validateAppliedTheme(at, kind, 'élément', function (m) { errs.push(m); }); return errs; },
    appliedThemePathOk: appliedThemePathOk,
    validGroupName: validGroupName, GROUP_NAME_MAX: GROUP_NAME_MAX,   // P8-06
    validTemplateRef: validTemplateRef,   // slides modèles
    validNotes: validNotes, NOTES_MAX: NOTES_MAX,   // notes de l'orateur
    STRUCTURE: STRUCTURE, isStructureName: isStructureName,   // contrat v1.4 (T05.28)
    formatDate: formatDate,
    formatNumber: formatNumber,
    rawNumberText: rawNumberText,   // P12-27
    formatTextField: formatTextField,   // Phase 6 (P6-18)
    formatFrequency: formatFrequency,
    formatDataStatus: formatDataStatus,
    escapeHtml: escapeHtml,
    notify: notify,
    requestIntent: requestIntent,
    reportError: reportError,
    storage: storage
  };

  /* ===========================================================================
     3. PUBLICATION
     ======================================================================== */
  DM.contracts = deepFreeze(contracts);
  DM.utils = Object.freeze(utils);
})(typeof window !== 'undefined' ? window : this);
