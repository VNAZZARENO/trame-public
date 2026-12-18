/* =============================================================================
   Trame — ATELIER — REGISTRE DES COMMANDES DU RUBAN (TASK 11)
   -----------------------------------------------------------------------------
   Point d'accroche entre le ruban (Agent 1, workspace.js) et les opérations des
   autres modules (Agent 2 : sélection, organisation, recherche, tableaux).

   Contrat (figé, communiqué à l'Agent 2) :
     DM.workspace.ribbonCommandMap[id] = {
       label: 'Libellé du bouton',            // obligatoire
       icon:  'nom-d-icone',                   // facultatif (icônes du Workspace), sinon icône générique
       title: 'Infobulle',                     // facultatif
       state: function (api) { return { disabled: bool, reason: 'motif', pressed: bool }; },   // facultatif
       run:   function (api) { … }             // obligatoire
     };
   La table est créée par le premier script qui l'utilise : l'ordre de chargement est indifférent.
   Le ruban n'affiche une case QUE si une commande y est enregistrée : aucun bouton fictif.

   api (fourni par le Workspace à chaque appel) :
     current() → élément principal | null          selection() → éléments sélectionnés (ordre de la slide)
     slide() → slide active                         project() → copie du projet
     changeElement(id, path, value) → Result        commitChanges(id, [{path, value}]) → Result (une entrée d'historique)
     replaceElement(id, next) → Result              (tableau ou graphique : garde des données reliées)
     commitElements(mutator(draft), reason) → Result  (plusieurs éléments, une entrée d'historique ; garde des données
                                                       reliées et validateProject au commit)
     insertElement(kind, variant) → Result          select(ids)    toast(message, kind)    openPanel(tab)

   Publie : DeckMaker.workspace.ribbonCommands (lecture, cases) — Agent 1.
   ========================================================================== */
(function (DM) {
  'use strict';

  DM.workspace = DM.workspace || {};
  var map = DM.workspace.ribbonCommandMap = DM.workspace.ribbonCommandMap || {};

  // Cases réservées par le ruban, avec leur emplacement (onglet › groupe). Un nom absent de cette liste n'est pas affiché.
  var SLOTS = [
    { id: 'select.all', place: 'Accueil › Modification' },
    { id: 'select.pane', place: 'Accueil › Modification' },
    { id: 'find', place: 'Accueil › Modification' },
    { id: 'replace', place: 'Accueil › Modification' },
    { id: 'arrange.distributeH', place: 'Accueil › Dessin › Organiser ; onglets Format' },
    { id: 'arrange.distributeV', place: 'Accueil › Dessin › Organiser ; onglets Format' },
    { id: 'arrange.rotate90L', place: 'Accueil › Dessin › Organiser ; onglets Format' },
    { id: 'arrange.rotate90R', place: 'Accueil › Dessin › Organiser ; onglets Format' },
    { id: 'insert.table', place: 'Insertion › Tableaux' },
    { id: 'table.insertRowAbove', place: 'Tableau › Disposition' },
    { id: 'table.insertRowBelow', place: 'Tableau › Disposition' },
    { id: 'table.insertColumnLeft', place: 'Tableau › Disposition' },
    { id: 'table.insertColumnRight', place: 'Tableau › Disposition' },
    { id: 'table.deleteRow', place: 'Tableau › Disposition' },
    { id: 'table.deleteColumn', place: 'Tableau › Disposition' }
  ];
  var SLOT_IDS = SLOTS.map(function (s) { return s.id; });

  function valid(cmd) { return !!cmd && typeof cmd.run === 'function' && typeof cmd.label === 'string' && !!cmd.label; }

  DM.workspace.ribbonCommands = Object.freeze({
    SLOTS: Object.freeze(SLOTS.map(function (s) { return Object.freeze(s); })),
    /** Commande enregistrée et valide pour une case réservée, sinon null. */
    get: function (id) { return SLOT_IDS.indexOf(id) !== -1 && valid(map[id]) ? map[id] : null; },
    has: function (id) { return !!this.get(id); },
    register: function (id, cmd) {
      if (SLOT_IDS.indexOf(id) === -1) throw new Error('[DeckMaker:ribbon] case inconnue : ' + id);
      if (!valid(cmd)) throw new Error('[DeckMaker:ribbon] commande invalide pour ' + id + ' (label et run obligatoires).');
      map[id] = cmd;
    }
  });

  /* ===========================================================================
     PALETTE DE COULEURS DU RUBAN (composant partagé, retour utilisateur du 20/10)
     -----------------------------------------------------------------------------
     Une seule palette pour toutes les couleurs du ruban (texte, remplissage, surlignage, bordures et contours) :
     couleurs du thème ACME et leurs variantes, couleurs standard, couleurs récentes, « aucune » si la propriété le
     permet, « Autres couleurs… » (HEX validé ou sélecteur du système). Intégrée à la page (jamais de fenêtre Windows
     pour une couleur prédéfinie), au clavier (flèches, Entrée, Échap) et à la souris.

     Mémoire PAR FAMILLE (text, fill, highlight, border) : dernière couleur CHOISIE par l'utilisateur, réappliquée d'un
     clic sur la partie principale du bouton ; elle ne suit pas la couleur de la cellule sélectionnée. Couleurs
     récentes partagées. Stockage local au navigateur (localStorage, préférence de l'utilisateur) : rien n'entre dans
     le JSON des projets. Couleurs produites : #RRGGBB majuscules (contrat POC-2, sans transparence).
     Publie : DeckMaker.workspace.colorPalette = { open, close, last, remember, recent, normalize, THEME, STANDARD }.
     ========================================================================== */
  var THEME = [['#FFFFFF', 'Blanc'], ['#101828', 'Encre'], ['#F2F4F7', 'Gris clair'], ['#344054', 'Ardoise'], ['#1D4274', 'Marine'],
    ['#24528F', 'Bleu ACME'], ['#028282', 'Sarcelle'], ['#CC9017', 'Or'], ['#96174B', 'Framboise'], ['#1BAF7A', 'Vert']];
  var STANDARD = [['#C00000', 'Rouge foncé'], ['#FF0000', 'Rouge'], ['#FFC000', 'Orange'], ['#FFFF00', 'Jaune'], ['#92D050', 'Vert clair'],
    ['#00B050', 'Vert'], ['#00B0F0', 'Bleu clair'], ['#0070C0', 'Bleu'], ['#002060', 'Bleu foncé'], ['#7030A0', 'Violet']];
  var DEFAULTS = { text: '#C00000', fill: '#FFFF00', highlight: '#FFFF00', border: '#1D2939' };
  var STORE = 'dm-ruban-couleurs-v1', MAX_RECENT = 10, COLS = 10;
  var HEX6 = /^#?([0-9A-Fa-f]{6})$/;

  function normalize(v) { var m = HEX6.exec(String(v || '').trim()); return m ? '#' + m[1].toUpperCase() : null; }
  var catalogAdapter = null, catalog = null;
  /** P10-15 : thèmes graphiques { id, name, style } ; style = fragment de style du moteur (mêmes bornes que trame/themes.py) ; jamais de donnée, de date, de limite d'axe ni de format financier. */
  var CHART_STYLE_KEYS = ['gridlines', 'axisX', 'axisY', 'gapWidthPct', 'palette', 'lineWidthPt', 'markerSizePt', 'showMarkers', 'background', 'backgroundOpacity', 'frameBorder', 'plotArea', 'titleStyle', 'legendStyle', 'showGridlines', 'fontFamily', 'fontSizePt', 'description', 'dataLabels'];
  var TEXT_KEYS = ['fontFamily', 'fontSizePt', 'bold', 'italic', 'underline', 'color', 'highlightColor', 'align'];
  /** Convention commune JS / Python (D6) : « vide » = uniquement espaces, séparateurs, caractères de contrôle ou de format invisibles ; longueur en POINTS DE CODE ; pas de normalisation du nom enregistré. Parité : trame/themes.py › _nom_valide. */
  var BLANK = /^[\p{Cc}\p{Cf}\p{Z}\s]*$/u;
  function nameOk(n) { return typeof n === 'string' && !BLANK.test(n) && Array.from(n).length <= 80 && !/[\u0000-\u001f]/.test(n); }
  function validChartStyle(s) {
    // Même contrat que trame/themes.py › _style_graphique_valide : apparence seulement ; null refusé partout sauf background et couleurs de texte (« aucune », contrat existant).
    var P = (DM.contracts && DM.contracts.POC2) || {};
    var hex = function (v) { return typeof v === 'string' && /^#[0-9A-Fa-f]{6}$/.test(v); }, num = function (v, a, b) { return typeof v === 'number' && isFinite(v) && v >= a && v <= b; };
    var obj = function (v) { return !!v && typeof v === 'object' && !Array.isArray(v); }, bool = function (v) { return typeof v === 'boolean'; };
    var has = function (o, k) { return Object.prototype.hasOwnProperty.call(o, k); }, opt = function (o, k, f) { return !has(o, k) || f(o[k]); };
    var only = function (o, keys) { return obj(o) && Object.keys(o).every(function (k) { return keys.indexOf(k) !== -1; }); };
    var colorOrNone = function (v) { return v === null || hex(v); };
    var sides = ['top', 'right', 'bottom', 'left'];
    var border = function (b) { return only(b, ['enabled', 'sides', 'widthPt', 'dash', 'color']) && opt(b, 'enabled', bool) && opt(b, 'widthPt', function (v) { return num(v, 0.25, 12); }) &&
      opt(b, 'dash', function (v) { return ['solid', 'dashed', 'dotted'].indexOf(v) !== -1; }) && opt(b, 'color', hex) && opt(b, 'sides', function (sd) { return only(sd, sides) && Object.keys(sd).every(function (k) { return bool(sd[k]); }); }); };
    var font = function (v) { return typeof v === 'string' && Array.from(v).length >= 1 && Array.from(v).length <= 64 && !/["\\<>{};]/.test(v); };
    var text = function (t) { return only(t, TEXT_KEYS) && opt(t, 'fontFamily', font) && opt(t, 'fontSizePt', function (v) { return num(v, 1, 4000); }) &&
      ['bold', 'italic', 'underline'].every(function (k) { return opt(t, k, bool); }) && ['color', 'highlightColor'].every(function (k) { return opt(t, k, colorOrNone); }) &&
      opt(t, 'align', function (v) { return ['left', 'center', 'right'].indexOf(v) !== -1; }); };
    var POS_TEXT = P.CHART_TEXT_POSITIONS || ['top', 'bottom', 'left', 'right'], POS_DL = P.DATA_LABEL_POSITIONS || ['auto', 'above', 'below', 'center', 'insideEnd', 'outsideEnd'], CONT_DL = P.DATA_LABEL_CONTENTS || ['value', 'category', 'percent', 'categoryPercent'];
    var description = function (d) { return only(d, ['show', 'position', 'style']) && opt(d, 'show', bool) && opt(d, 'position', function (v) { return POS_TEXT.indexOf(v) !== -1; }) && opt(d, 'style', text); };   // jamais de texte (`text`)
    var labels = function (d) { return only(d, ['show', 'position', 'content', 'fontSizePt', 'color', 'lastPointOnly', 'hideAll']) && ['show', 'lastPointOnly', 'hideAll'].every(function (k) { return opt(d, k, bool); }) &&
      opt(d, 'position', function (v) { return POS_DL.indexOf(v) !== -1; }) && opt(d, 'content', function (v) { return CONT_DL.indexOf(v) !== -1; }) && opt(d, 'fontSizePt', function (v) { return num(v, 1, 4000); }) && opt(d, 'color', colorOrNone); };   // jamais de format
    var gridRole = function (c, extra) { return only(c, ['color', 'widthPt', 'dash', 'intensity'].concat(extra)) && opt(c, 'show', bool) && opt(c, 'color', hex) && opt(c, 'widthPt', function (v) { return num(v, 0.25, 6); }) &&
      opt(c, 'dash', function (v) { return ['solid', 'dash', 'dot'].indexOf(v) !== -1; }) && opt(c, 'intensity', function (v) { return ['full', 'medium', 'light'].indexOf(v) !== -1; }); };   // jamais every ni minor
    var grid = function (g) { return only(g, ['value', 'category']) && opt(g, 'value', function (c) { return gridRole(c, []); }) && opt(g, 'category', function (c) { return gridRole(c, ['show']); }); };
    var axisTheme = function (a) { return only(a, ['labelStyle']) && opt(a, 'labelStyle', text); };   // apparence des libellés seulement : jamais bornes, format, titre ni graduations
    var plot = function (pa) { return only(pa, ['background', 'opacity', 'frameBorder']) && opt(pa, 'background', colorOrNone) && opt(pa, 'opacity', function (v) { return num(v, 0, 1); }) &&
      opt(pa, 'frameBorder', function (b) { return border(b) && obj(b.sides) && sides.every(function (k) { return b.sides[k] === true; }) && Object.keys(b.sides).length === 4; }); };
    if (!only(s, CHART_STYLE_KEYS)) return false;
    return opt(s, 'palette', function (p) { return Array.isArray(p) && p.length >= 1 && p.length <= 12 && p.every(hex); }) &&
      opt(s, 'lineWidthPt', function (v) { return num(v, 0.5, 12); }) && opt(s, 'markerSizePt', function (v) { return num(v, 1, 20); }) &&
      opt(s, 'showMarkers', bool) && opt(s, 'showGridlines', bool) && opt(s, 'background', colorOrNone) && opt(s, 'backgroundOpacity', function (v) { return num(v, 0, 1); }) &&
      opt(s, 'frameBorder', border) && opt(s, 'titleStyle', text) && opt(s, 'legendStyle', text) && opt(s, 'plotArea', plot) && opt(s, 'gridlines', grid) && opt(s, 'axisX', axisTheme) && opt(s, 'axisY', axisTheme) && opt(s, 'gapWidthPct', function (v) { return num(v, 0, 500); }) &&
      opt(s, 'fontFamily', font) && opt(s, 'fontSizePt', function (v) { return num(v, 1, 4000); }) && opt(s, 'description', description) && opt(s, 'dataLabels', labels);
  }
  function validChartThemes(list) {
    if (!Array.isArray(list) || list.length > 100) return false;
    var seen = [];
    return list.every(function (t) {
      if (!t || typeof t.id !== 'string' || !/^[a-z0-9-]{1,64}$/.test(t.id) || seen.indexOf(t.id) !== -1 || !nameOk(t.name)) return false;
      seen.push(t.id);
      return Object.keys(t).sort().join('|') === 'id|name|style' && validChartStyle(t.style);
    });
  }
  /* P10-14 : styles individuels d'un thème de tableau = 30 cellules (grille d'aperçu 5 x 6), mêmes règles que style.cellStyles (validateCellStyle)
     restreintes à l'apparence, couleurs #RRGGBB ; parité : trame/themes.py › _cellules. */
  var THEME_CELL_KEYS = ['background', 'color', 'bold', 'fontSizePt', 'align', 'borders', 'fontFamily'];
  function validThemeCells(cells) {
    if (!Array.isArray(cells) || cells.length !== 30) return false;
    var hex = function (v) { return v === null || v === undefined || (typeof v === 'string' && /^#[0-9A-Fa-f]{6}$/.test(v)); };
    return cells.every(function (c) {
      if (!c || typeof c !== 'object' || Array.isArray(c) || Object.keys(c).some(function (k) { return THEME_CELL_KEYS.indexOf(k) === -1; })) return false;
      if (!hex(c.background) || !hex(c.color)) return false;
      var b = c.borders && typeof c.borders === 'object' ? c.borders : {};
      if (['top', 'right', 'bottom', 'left'].some(function (s) { return b[s] && typeof b[s] === 'object' && !hex(b[s].color); })) return false;
      return !(DM.utils && DM.utils.validateCellStyle(c, 'cell').length);
    });
  }
  function validPipette(list) {
    if (!Array.isArray(list) || list.length > 100) return false;
    var seen = [];
    return list.every(function (v) {
      if (typeof v !== 'string' || !/^#[0-9A-F]{6}$/.test(v) || seen.indexOf(v) !== -1) return false;
      seen.push(v);
      return true;
    });
  }
  /** P11-33 : palettes personnalisées ; parité : trame/themes.py › _valider_palettes_perso (30 palettes, nom de 1 à 50 caractères unique, 100 couleurs #RRGGBB majuscules sans doublon). */
  var RESERVED_NAMES = ['pipette', 'couleurs rapides'], MAX_CUSTOM = 30, MAX_PALETTE_COLORS = 100, MAX_PALETTE_NAME = 50;
  function customNameOk(n) { return nameOk(n) && Array.from(n).length <= MAX_PALETTE_NAME && n === n.trim(); }
  function validCustomPalettes(list) {
    if (!Array.isArray(list) || list.length > MAX_CUSTOM) return false;
    var ids = [], names = RESERVED_NAMES.slice();
    return list.every(function (p) {
      if (!p || typeof p !== 'object' || Array.isArray(p) || Object.keys(p).sort().join('|') !== 'colors|id|name' || typeof p.id !== 'string' || !/^[a-z0-9-]{1,64}$/.test(p.id) || ids.indexOf(p.id) !== -1) return false;
      ids.push(p.id);
      if (!customNameOk(p.name) || names.indexOf(p.name.toLowerCase()) !== -1) return false;
      names.push(p.name.toLowerCase());
      return p.colors.length <= MAX_PALETTE_COLORS && validPipette(p.colors);
    });
  }
  function validCatalog(c) {
    var keys = function (o, allowed) { return o && typeof o === 'object' && !Array.isArray(o) && Object.keys(o).sort().join('|') === allowed.slice().sort().join('|'); };
    var withCharts = !!c && typeof c === 'object' && Object.prototype.hasOwnProperty.call(c, 'chartThemes');   // P10-15 : thèmes graphiques, facultatif (anciens catalogues inchangés)
    var withPipette = !!c && typeof c === 'object' && Object.prototype.hasOwnProperty.call(c, 'pipette');   // P11-32 : palette Pipette, facultative
    var withCustom = !!c && typeof c === 'object' && Object.prototype.hasOwnProperty.call(c, 'customPalettes');   // P11-33 : palettes personnalisées, facultatives
    if (!keys(c, ['revision', 'activePalette', 'palettes', 'themes'].concat(withCharts ? ['chartThemes'] : []).concat(withPipette ? ['pipette'] : []).concat(withCustom ? ['customPalettes'] : [])) || !Number.isInteger(c.revision) || c.revision < 0 ||
        !Array.isArray(c.palettes) || c.palettes.length < 1 || c.palettes.length > 32 || !Array.isArray(c.themes) || c.themes.length > 100) return false;
    var ids = [], check = function (items, theme) {
      var seen = [];
      return items.every(function (p) {
        if (!p || typeof p.id !== 'string' || !/^[a-z0-9-]{1,64}$/.test(p.id) || seen.indexOf(p.id) !== -1 ||
            !nameOk(p.name)) return false;
        seen.push(p.id);
        // P5-04 : taille facultative (1 à 4 000 pt), même règle que trame/themes.py
        var withSize = p && Object.prototype.hasOwnProperty.call(p, 'fontSizePt');
        if (theme && withSize && !(typeof p.fontSizePt === 'number' && isFinite(p.fontSizePt) && p.fontSizePt >= 1 && p.fontSizePt <= 4000)) return false;
        if (theme && Object.prototype.hasOwnProperty.call(p, 'cells') && !validThemeCells(p.cells)) return false;   // P10-14 : styles individuels facultatifs
        if (theme) return keys(p, ['id', 'name', 'headerBackground', 'headerColor', 'bodyBackground', 'bodyBandBackground', 'bodyColor', 'zebra'].concat(withSize ? ['fontSizePt'] : []).concat(Object.prototype.hasOwnProperty.call(p, 'cells') ? ['cells'] : [])) &&
          typeof p.zebra === 'boolean' && ['headerBackground', 'headerColor', 'bodyBackground', 'bodyBandBackground', 'bodyColor'].every(function (k) { return typeof p[k] === 'string' && /^#[0-9A-Fa-f]{6}$/.test(p[k]); });
        ids.push(p.id);
        return keys(p, ['id', 'name', 'colors']) && Array.isArray(p.colors) && p.colors.length >= 2 && p.colors.length <= 12 && p.colors.every(function (v) { return typeof v === 'string' && /^#[0-9A-Fa-f]{6}$/.test(v); });
      });
    };
    return check(c.palettes, false) && check(c.themes, true) && (!withCharts || validChartThemes(c.chartThemes)) && (!withPipette || validPipette(c.pipette)) && (!withCustom || validCustomPalettes(c.customPalettes)) && typeof c.activePalette === 'string' && ids.indexOf(c.activePalette) !== -1;
  }
  function acceptCatalog(c) {
    if (!validCatalog(c)) throw new Error('Catalogue partagé invalide : aucune couleur ni présentation modifiée.');
    // P11-33 : des réponses asynchrones peuvent arriver dans le désordre ; une réponse plus ancienne que l'état connu ne le remplace jamais
    if (!catalog || c.revision >= catalog.revision) catalog = JSON.parse(JSON.stringify(c));
    return JSON.parse(JSON.stringify(catalog));
  }
  function readCatalog() {
    if (!catalogAdapter) return Promise.reject(new Error('Catalogue partagé non connecté.'));
    return catalogAdapter.load().then(acceptCatalog);
  }
  function saveCatalog(c) {
    if (!catalogAdapter || !validCatalog(c)) return Promise.reject(new Error('Catalogue partagé invalide ou non connecté.'));
    return catalogAdapter.save(c).then(acceptCatalog);
  }
  function addPipette(color) {
    var c = normalize(color);
    if (!c) return Promise.reject(new Error('Couleur HEX invalide.'));
    if (!catalogAdapter || typeof catalogAdapter.addPipette !== 'function') return Promise.reject(new Error('Catalogue partagé non connecté.'));
    return catalogAdapter.addPipette(c).then(function (res) {
      if (res && res.catalog) acceptCatalog(res.catalog);
      memory.palette = 'pipette'; save();   // P11-33 : la couleur prélevée est accessible dès la prochaine ouverture d'un menu de couleurs
      return res;
    });
  }
  function removePipette(color) {
    var c = normalize(color);
    if (!c) return Promise.reject(new Error('Couleur HEX invalide.'));
    if (!catalogAdapter || typeof catalogAdapter.removePipette !== 'function') return Promise.reject(new Error('Catalogue partagé non connecté.'));
    return catalogAdapter.removePipette(c).then(function (res) {
      if (res && res.catalog) acceptCatalog(res.catalog);
      return res;
    });
  }
  /** P11-33 : enregistre Pipette (suppressions) + palettes personnalisées en une écriture atomique ; 409 si le catalogue a changé depuis `base`. */
  function savePalettes(base, pipette, custom) {
    if (!catalogAdapter || typeof catalogAdapter.savePalettes !== 'function') return Promise.reject(new Error('Catalogue partagé non connecté.'));
    return catalogAdapter.savePalettes(base, pipette, custom).then(acceptCatalog);
  }
  // P5-16 : les palettes de graphiques proviennent du même catalogue que les autres couleurs.
  function presets() {
    return (catalog ? catalog.palettes : [{ id: 'actuelle', name: 'Actuelle', colors: THEME.map(function (t) { return t[0]; }) }])
      .map(function (p) { return { id: p.id, label: p.name, colors: p.colors.slice() }; });
  }
  function rgb(hex) { return [1, 3, 5].map(function (i) { return parseInt(hex.slice(i, i + 2), 16); }); }
  function toHex(c) { return '#' + c.map(function (x) { return ('0' + Math.round(Math.max(0, Math.min(255, x))).toString(16)).slice(-2); }).join('').toUpperCase(); }
  /** Variantes à la manière d'Excel : éclaircies (vers le blanc) puis assombries (vers le noir). */
  function variants(hex) {
    var c = rgb(hex), l = (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255;
    var light = function (t) { return [toHex(c.map(function (x) { return x + (255 - x) * t; })), 'plus clair ' + Math.round(t * 100) + ' %']; };
    var dark = function (t) { return [toHex(c.map(function (x) { return x * (1 - t); })), 'plus foncé ' + Math.round(t * 100) + ' %']; };
    if (l > 0.9) return [dark(0.05), dark(0.15), dark(0.25), dark(0.35), dark(0.5)];
    if (l < 0.15) return [light(0.5), light(0.35), light(0.25), light(0.15), light(0.05)];
    return [light(0.8), light(0.6), light(0.4), dark(0.25), dark(0.5)];
  }

  function load() {
    try {
      var s = JSON.parse(window.localStorage.getItem(STORE) || 'null');
      if (s && typeof s === 'object') return { last: s.last && typeof s.last === 'object' ? s.last : {}, recent: Array.isArray(s.recent) ? s.recent.filter(normalize) : [], palette: typeof s.palette === 'string' ? s.palette : 'quick' };
    } catch (e) { /* stockage indisponible : mémoire de session seulement */ }
    return { last: {}, recent: [], palette: 'quick' };
  }
  var memory = load();
  function save() { try { window.localStorage.setItem(STORE, JSON.stringify(memory)); } catch (e) { /* session seulement */ } }
  var KNOWN = {};
  THEME.forEach(function (t) { KNOWN[t[0]] = true; variants(t[0]).forEach(function (v) { KNOWN[v[0]] = true; }); });
  STANDARD.forEach(function (s) { KNOWN[s[0]] = true; });
  function last(family) { return normalize(memory.last[family]) || DEFAULTS[family] || DEFAULTS.fill; }
  /** Couleur choisie pour une famille ; une couleur hors palette rejoint les couleurs récentes. */
  function remember(family, hex) {
    var c = normalize(hex);
    if (!c) return;
    memory.last[family] = c;
    if (!KNOWN[c]) memory.recent = [c].concat(memory.recent.filter(function (x) { return x !== c; })).slice(0, MAX_RECENT);
    save();
  }

  var openPalette = null;
  function close(returnFocus) {
    if (!openPalette) return;
    var p = openPalette;
    openPalette = null;
    document.removeEventListener('pointerdown', p.outside, true);
    if (p.node.parentNode) p.node.parentNode.removeChild(p.node);
    if (returnFocus && p.anchor && p.anchor.focus) p.anchor.focus();
  }
  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text) n.textContent = text; return n; }

  /** P11-33 : palettes proposées dans le sélecteur des menus (la palette Pipette est permanente, « Couleurs rapides » = pastilles historiques). */
  function paletteLists(c) {
    return [{ id: 'quick', name: 'Couleurs rapides', colors: [] }, { id: 'pipette', name: 'Pipette', colors: (c && c.pipette) || [] }]
      .concat(((c && c.customPalettes) || []).map(function (p) { return { id: p.id, name: p.name, colors: p.colors }; }));
  }
  function activePaletteId(c) {
    return paletteLists(c).some(function (p) { return p.id === memory.palette; }) ? memory.palette : 'quick';
  }
  var ICON_PATHS = {
    palette: '<path d="M12 3a9 9 0 1 0 0 18c2 0 3-1 2-3s0-3 2-3h3c2 0 2-2 2-4a9 9 0 0 0-9-8Z"/><circle cx="7" cy="10" r=".8"/><circle cx="11" cy="6.5" r=".8"/><circle cx="16" cy="8" r=".8"/>',
    pipette: '<path d="m14 5 5 5M16 3l5 5-2 2-1-1L8 19l-5 2 2-5L15 6l-1-1Z"/>',
    plus: '<path d="M12 5v14M5 12h14"/>', close: '<path d="m6 6 12 12M18 6 6 18"/>',
    trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14M10 10v7m4-7v7"/>', lock: '<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>'
  };
  function icon(name) {
    var n = el('span', 'dm-palmgr__ico');
    n.setAttribute('aria-hidden', 'true');
    n.innerHTML = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">' + ICON_PATHS[name] + '</svg>';
    return n;
  }

  /**
   * P11-33 : gestionnaire de palettes (fenêtre compacte). Travaille sur un BROUILLON : rien n'est enregistré avant « Enregistrer » (« Annuler » / Échap abandonnent) ;
   * l'enregistrement est atomique côté serveur et refusé (conflit) si le catalogue a changé depuis l'ouverture. Ne touche jamais une présentation ni son Undo/Redo.
   * hooks : { returnFocus, afterSave(catalog) }.
   */
  var manager = null;
  function closeManager(returnFocus) {
    if (!manager) return;
    var m = manager;
    manager = null;
    if (m.overlay.parentNode) m.overlay.parentNode.removeChild(m.overlay);
    if (returnFocus && m.hooks.returnFocus && m.hooks.returnFocus.isConnected) m.hooks.returnFocus.focus({ preventScroll: true });
  }
  function openManager(c, hooks) {
    if (manager) return;
    var draft = { pipette: (c.pipette || []).slice(), custom: JSON.parse(JSON.stringify(c.customPalettes || [])) };
    var revision = c.revision, saving = false;
    var snapshot = JSON.stringify(draft), dirty = function () { return JSON.stringify(draft) !== snapshot; };   // brouillon modifié depuis l'ouverture ?
    var editing = memory.palette === 'pipette' || draft.custom.some(function (p) { return p.id === memory.palette; }) ? memory.palette : 'pipette';
    var overlay = el('div', 'dm-workspace-overlay dm-palmgr-overlay'), box = el('section', 'dm-workspace-dialog dm-palmgr');
    box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-label', 'Gestion des palettes');
    var title = el('div', 'dm-palmgr__head');
    title.appendChild(icon('palette')); title.appendChild(el('span', 'dm-palmgr__title', 'Gestion des palettes'));
    var closeBtn = el('button', 'dm-palmgr__x'); closeBtn.type = 'button'; closeBtn.title = 'Fermer sans enregistrer'; closeBtn.setAttribute('aria-label', 'Fermer sans enregistrer'); closeBtn.appendChild(icon('close'));
    title.appendChild(closeBtn);
    var body = el('div', 'dm-palmgr__body'), left = el('div', 'dm-palmgr__left'), editor = el('div', 'dm-palmgr__editor');
    left.appendChild(el('div', 'dm-palmgr__lefttitle', 'Palettes communes'));
    var list = el('div', 'dm-palmgr__list'); left.appendChild(list);
    var addPal = el('button', 'dm-ui-btn dm-ui-btn--sm dm-palmgr__new'); addPal.type = 'button'; addPal.appendChild(icon('plus')); addPal.appendChild(document.createTextNode(' Nouvelle palette'));
    left.appendChild(addPal);
    body.appendChild(left); body.appendChild(editor);
    var conflict = el('p', 'dm-palmgr__conflict'); conflict.setAttribute('role', 'alert'); conflict.hidden = true;
    var foot = el('div', 'dm-palmgr__foot');
    foot.appendChild(el('span', 'dm-palmgr__note', 'Les couleurs déjà appliquées aux slides restent inchangées.'));
    var cancel = el('button', 'dm-ui-btn', 'Annuler'), saveBtn = el('button', 'dm-ui-btn dm-ui-btn--primary', 'Enregistrer');
    cancel.type = 'button'; saveBtn.type = 'button';
    foot.appendChild(cancel); foot.appendChild(saveBtn);
    box.appendChild(title); box.appendChild(body); box.appendChild(conflict); box.appendChild(foot);
    overlay.appendChild(box);
    manager = { overlay: overlay, hooks: hooks };

    var current = function () {
      if (editing === 'pipette') return { id: 'pipette', name: 'Pipette', colors: draft.pipette };
      return draft.custom.filter(function (p) { return p.id === editing; })[0] || (editing = 'pipette', { id: 'pipette', name: 'Pipette', colors: draft.pipette });
    };
    var setErr = function (m) { var e = editor.querySelector('.dm-palmgr__err'); if (e) e.textContent = m || ''; };
    var render = function () {
      var cur = current(), isPip = cur.id === 'pipette';
      list.textContent = '';
      [{ id: 'pipette', name: 'Pipette', colors: draft.pipette }].concat(draft.custom).forEach(function (p) {
        var b = el('button', 'dm-palmgr__item' + (p.id === editing ? ' dm-palmgr__item--active' : ''));
        b.type = 'button'; b.setAttribute('data-palette', p.id); b.setAttribute('aria-label', 'Modifier la palette ' + p.name); b.title = p.name;
        if (p.id === editing) b.setAttribute('aria-current', 'true');
        b.appendChild(icon(p.id === 'pipette' ? 'pipette' : 'palette'));
        b.appendChild(el('span', 'dm-palmgr__pn', p.name || 'Sans nom'));
        b.appendChild(el('span', 'dm-palmgr__pc', String(p.colors.length)));
        b.addEventListener('click', function () { editing = p.id; render(); });
        list.appendChild(b);
      });
      editor.textContent = '';
      var h = el('div', 'dm-palmgr__edittitle');
      h.appendChild(icon(isPip ? 'pipette' : 'palette'));
      var ht = el('span', null, isPip ? 'Pipette' : (cur.name || 'Nouvelle palette')); h.appendChild(ht);
      if (isPip) { var lk = icon('lock'); lk.title = 'Palette permanente : ni renommable ni supprimable'; h.appendChild(lk); }
      editor.appendChild(h);
      editor.appendChild(el('p', 'dm-palmgr__help', isPip ? 'Les couleurs prélevées sont ajoutées automatiquement ici.' : 'Palette réutilisable dans toutes les présentations.'));
      if (!isPip) {
        editor.appendChild(el('label', 'dm-palmgr__label', 'Nom de la palette'));
        var nameIn = el('input', 'dm-ui-input dm-palmgr__name'); nameIn.type = 'text'; nameIn.value = cur.name; nameIn.maxLength = MAX_PALETTE_NAME; nameIn.setAttribute('aria-label', 'Nom de la palette');
        nameIn.addEventListener('input', function () {
          cur.name = nameIn.value; ht.textContent = nameIn.value || 'Nouvelle palette';
          var pn = list.querySelector('.dm-palmgr__item--active .dm-palmgr__pn'); if (pn) pn.textContent = nameIn.value || 'Sans nom';
          setErr('');
        });
        editor.appendChild(nameIn);
      }
      editor.appendChild(el('label', 'dm-palmgr__label', 'Couleurs · ' + cur.colors.length));
      var chips = el('div', 'dm-palmgr__chips'); chips.setAttribute('role', 'list');
      cur.colors.forEach(function (hex) {
        var chip = el('div', 'dm-palmgr__chip'); chip.setAttribute('role', 'listitem'); chip.setAttribute('data-color', hex);
        var sw = el('i'); sw.style.background = hex;
        var rm = el('button', 'dm-palmgr__rm'); rm.type = 'button'; rm.title = 'Retirer ' + hex; rm.setAttribute('aria-label', 'Retirer ' + hex); rm.appendChild(icon('close'));
        rm.addEventListener('click', function () { cur.colors.splice(cur.colors.indexOf(hex), 1); render(); });
        chip.appendChild(sw); chip.appendChild(el('span', null, hex)); chip.appendChild(rm);
        chips.appendChild(chip);
      });
      if (!cur.colors.length) chips.appendChild(el('div', 'dm-palmgr__emptybox', isPip ? 'Aucune couleur prélevée. Utilisez la pipette du ruban.' : 'Ajoutez vos premières couleurs ci-dessous.'));
      editor.appendChild(chips);
      if (!isPip) {
        var tryAdd = function (hex) {
          if (cur.colors.length >= MAX_PALETTE_COLORS) { setErr(MAX_PALETTE_COLORS + ' couleurs au plus par palette.'); return false; }
          if (cur.colors.indexOf(hex) !== -1) { setErr('Cette couleur est déjà présente.'); return false; }
          cur.colors.push(hex); render(); return true;
        };
        editor.appendChild(el('label', 'dm-palmgr__label', 'Ajouter une couleur (code HEX)'));
        var row = el('div', 'dm-palmgr__row');
        var hexIn = el('input', 'dm-ui-input dm-palmgr__hex'); hexIn.type = 'text'; hexIn.maxLength = 7; hexIn.placeholder = '#00843C'; hexIn.setAttribute('aria-label', 'Nouvelle couleur HEX');
        var hexAdd = el('button', 'dm-ui-btn dm-ui-btn--sm', 'Ajouter'); hexAdd.type = 'button'; hexAdd.setAttribute('aria-label', 'Ajouter la couleur saisie');
        var doHex = function () { var hex = normalize(hexIn.value); if (!hex) { setErr('Saisir un code HEX à six chiffres (ex. #00843C).'); hexIn.focus(); return; } tryAdd(hex); };
        hexAdd.addEventListener('click', doHex);
        hexIn.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); doHex(); } });
        hexIn.addEventListener('input', function () { setErr(''); });
        row.appendChild(hexIn); row.appendChild(hexAdd); editor.appendChild(row);
        editor.appendChild(el('label', 'dm-palmgr__label', 'Réutiliser une couleur de Pipette'));
        var row2 = el('div', 'dm-palmgr__row');
        var sel = el('select', 'dm-ui-select dm-palmgr__pipsel'); sel.setAttribute('aria-label', 'Couleur de la palette Pipette à copier');
        sel.appendChild(new Option('Choisir une couleur…', ''));
        draft.pipette.forEach(function (hex) { sel.appendChild(new Option(hex, hex)); });
        var pipAdd = el('button', 'dm-ui-btn dm-ui-btn--sm', 'Ajouter'); pipAdd.type = 'button'; pipAdd.setAttribute('aria-label', 'Ajouter la couleur de Pipette choisie'); pipAdd.disabled = !draft.pipette.length;
        pipAdd.addEventListener('click', function () { if (!sel.value) { setErr('Choisir une couleur de Pipette.'); return; } tryAdd(sel.value); });
        row2.appendChild(sel); row2.appendChild(pipAdd); editor.appendChild(row2);
        var del = el('div', 'dm-palmgr__delete');
        var delBtn = el('button', 'dm-ui-btn dm-ui-btn--sm dm-ui-btn--danger'); delBtn.type = 'button'; delBtn.appendChild(icon('trash')); delBtn.appendChild(document.createTextNode(' Supprimer la palette'));
        delBtn.addEventListener('click', function () {
          del.textContent = '';
          del.appendChild(el('span', 'dm-palmgr__confirm', 'Supprimer cette palette ? Les couleurs déjà appliquées restent inchangées.'));
          var yes = el('button', 'dm-ui-btn dm-ui-btn--sm dm-ui-btn--danger', 'Confirmer la suppression'), no = el('button', 'dm-ui-btn dm-ui-btn--sm', 'Conserver');
          yes.type = 'button'; no.type = 'button';
          yes.addEventListener('click', function () { draft.custom = draft.custom.filter(function (p) { return p.id !== cur.id; }); editing = 'pipette'; render(); });
          no.addEventListener('click', function () { render(); });
          del.appendChild(yes); del.appendChild(no); no.focus();
        });
        del.appendChild(delBtn); editor.appendChild(del);
      }
      var err = el('div', 'dm-palmgr__err'); err.setAttribute('role', 'alert'); editor.appendChild(err);
    };
    addPal.addEventListener('click', function () {
      if (draft.custom.length >= MAX_CUSTOM) { setErr(MAX_CUSTOM + ' palettes personnalisées au plus.'); return; }
      var n = 1, used = function (name) { return draft.custom.some(function (p) { return p.name.toLowerCase() === name.toLowerCase(); }); };
      while (used('Palette ' + n)) n++;
      var id = 'p' + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
      draft.custom.push({ id: id, name: 'Palette ' + n, colors: [] });
      editing = id; render();
      var f = editor.querySelector('.dm-palmgr__name'); if (f) { f.focus(); f.select(); }
    });
    var cancelAll = function () { if (!saving) closeManager(true); };
    cancel.addEventListener('click', cancelAll); closeBtn.addEventListener('click', cancelAll);
    // un clic hors de la fenêtre ne ferme que si rien n'a été modifié : un brouillon modifié n'est jamais abandonné en silence (Annuler / ✕ / Échap restent explicites)
    var downOnOverlay = false;
    overlay.addEventListener('pointerdown', function (e) { downOnOverlay = e.target === overlay; });
    overlay.addEventListener('click', function (e) {   // sur `click` (et non à l'appui) : le clic ne « traverse » pas vers la slide, un glisser depuis la fenêtre ne ferme pas
      if (e.target !== overlay || !downOnOverlay || saving) return;
      downOnOverlay = false;
      if (!dirty()) { closeManager(true); return; }
      conflict.textContent = 'Modifications non enregistrées : utilisez Enregistrer, ou Annuler pour les abandonner.';
      conflict.hidden = false;
    });
    saveBtn.addEventListener('click', function () {
      if (saving) return;
      var seen = RESERVED_NAMES.slice(), out = [];
      for (var i = 0; i < draft.custom.length; i++) {
        var p = draft.custom[i], name = p.name.trim(), key = name.toLowerCase();
        if (!customNameOk(name) || seen.indexOf(key) !== -1) { editing = p.id; render(); setErr('Le nom doit être renseigné (50 caractères au plus), unique, et différent de « Pipette » et « Couleurs rapides ».'); var f = editor.querySelector('.dm-palmgr__name'); if (f) f.focus(); return; }
        seen.push(key); out.push({ id: p.id, name: name, colors: p.colors.slice() });
      }
      saving = true; saveBtn.disabled = true; conflict.hidden = true;
      savePalettes(revision, draft.pipette, out).then(function (next) {
        saving = false;
        var ids = ['pipette'].concat(next.customPalettes ? next.customPalettes.map(function (p) { return p.id; }) : []);
        memory.palette = ids.indexOf(editing) !== -1 ? editing : 'quick'; save();
        closeManager(false);
        if (hooks.afterSave) hooks.afterSave(next);
      }, function (error) {
        saving = false; saveBtn.disabled = false;
        conflict.textContent = error && error.status === 409 ? 'La bibliothèque a changé dans un autre onglet ou navigateur. Annulez puis rouvrez le gestionnaire pour éviter d’écraser les nouvelles couleurs.' : 'Enregistrement impossible : ' + (error && error.message || 'erreur');
        conflict.hidden = false;
      });
    });
    box.addEventListener('keydown', function (e) {
      e.stopPropagation();   // les raccourcis de l'atelier ne s'appliquent pas dans la fenêtre
      if (e.key === 'Escape') { e.preventDefault(); cancelAll(); return; }
      if (e.key !== 'Tab') return;
      var ctl = Array.prototype.slice.call(box.querySelectorAll('button:not(:disabled), input:not(:disabled), select:not(:disabled)')).filter(function (n) { return n.offsetParent !== null; });
      if (!ctl.length) return;
      var a = ctl[0], z = ctl[ctl.length - 1];
      if (e.shiftKey && document.activeElement === a) { e.preventDefault(); z.focus(); } else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus(); }
    });
    document.body.appendChild(overlay);
    render();
    addPal.focus();
  }

  /**
   * Ouvre la palette sous `anchor`. cfg : { anchor, container, family, title, current (#RRGGBB | null | 'mixed'),
   * none: null | { label }, onPick(hex | null) }. Une seule palette ouverte à la fois.
   */
  function open(cfg) {
    close(false);
    var current = cfg.current === 'mixed' ? 'mixed' : normalize(cfg.current);
    var node = el('div', 'dm-workspace-menu dm-palette');
    node.setAttribute('role', 'dialog');
    node.tabIndex = -1;
    node.setAttribute('aria-label', cfg.title || 'Couleurs');
    var pick = function (hex) { close(true); cfg.onPick(hex); };
    var swatches = [];
    var swatch = function (hex, name, round) {
      var b = el('button', 'dm-palette__sw' + (round ? ' dm-palette__sw--round' : ''));
      b.type = 'button';
      b.style.background = hex;
      b.setAttribute('data-color', hex);
      b.setAttribute('aria-label', name + ' (' + hex + ')');
      b.title = name + ' — ' + hex;
      if (current === hex) { b.classList.add('dm-palette__sw--current'); b.setAttribute('aria-current', 'true'); }
      b.addEventListener('mousedown', function (e) { e.preventDefault(); });   // une saisie de texte en cours garde sa sélection
      b.addEventListener('click', function () { pick(hex); });
      swatches.push(b);
      return b;
    };
    var grid = function (title, cells) {
      node.appendChild(el('div', 'dm-palette__title', title));
      var g = el('div', 'dm-palette__grid');
      g.setAttribute('role', 'group');
      g.setAttribute('aria-label', title);
      cells.forEach(function (c) { g.appendChild(c); });
      node.appendChild(g);
      return g;
    };
    if (current === 'mixed') node.appendChild(el('p', 'dm-palette__note', 'Plusieurs couleurs dans la sélection.'));
    // P11-33 : ligne d'en-tête = commande « aucune couleur » (inchangée) + icône du gestionnaire de palettes en haut à droite
    var head = el('div', 'dm-palette__head'), manage = null;
    if (cfg.none) {
      var none = el('button', 'dm-palette__none');
      none.type = 'button';
      none.setAttribute('data-color', 'none');
      none.appendChild(el('span', 'dm-palette__none-sw'));
      none.appendChild(el('span', null, cfg.none.label));
      none.addEventListener('mousedown', function (e) { e.preventDefault(); });
      none.addEventListener('click', function () { pick(null); });
      head.appendChild(none);
    } else head.appendChild(el('span', 'dm-palette__head-fill'));
    if (catalogAdapter) {
      manage = el('button', 'dm-palette__manage');
      manage.type = 'button';
      manage.title = 'Gérer les palettes de couleurs';
      manage.setAttribute('aria-label', 'Gérer les palettes de couleurs');
      manage.appendChild(icon('palette'));
      head.appendChild(manage);
    }
    node.appendChild(head);
    // zone des palettes : sélecteur compact + pastilles rondes ; « Couleurs rapides » = les trois pastilles historiques (palettes de thème partagées)
    var zone = el('div', 'dm-palette__zone'), selRow = el('div', 'dm-palette__selrow');
    var paletteSelect = el('select', 'dm-ui-select dm-palette__select'), paletteCount = el('span', 'dm-palette__count');
    paletteSelect.setAttribute('aria-label', 'Palette affichée');
    selRow.appendChild(paletteSelect); selRow.appendChild(paletteCount);
    var dots = el('div', 'dm-palette__themes'), status = el('p', 'dm-palette__status');   // distinct de la note « Plusieurs couleurs »
    dots.setAttribute('role', 'group'); dots.setAttribute('aria-label', 'Palettes partagées');
    status.setAttribute('role', 'status'); status.hidden = true;
    var rounds = el('div', 'dm-palette__rounds');
    rounds.setAttribute('role', 'group');
    zone.appendChild(selRow); zone.appendChild(dots); zone.appendChild(rounds);
    zone.hidden = !catalogAdapter;
    node.appendChild(zone); node.appendChild(status);
    var themeGrid = grid('Couleurs du thème', []), busy = false;
    var paintTheme = function (colors) {
      swatches = swatches.filter(function (b) { return !themeGrid.contains(b); });
      themeGrid.textContent = '';
      themeGrid.style.gridTemplateColumns = 'repeat(' + colors.length + ', 1fr)';
      var base = colors.map(function (hex) { var named = THEME.filter(function (t) { return t[0] === hex.toUpperCase(); })[0]; return [hex.toUpperCase(), named ? named[1] : 'Couleur du thème']; });
      base.forEach(function (t) { themeGrid.appendChild(swatch(t[0], t[1])); });
      for (var r = 0; r < 5; r++) base.forEach(function (t) { var v = variants(t[0])[r]; themeGrid.appendChild(swatch(v[0], t[1] + ', ' + v[1])); });
    };
    var paintZone = function (c) {
      var lists = paletteLists(c), active = activePaletteId(c);
      paletteSelect.textContent = '';
      lists.forEach(function (p) { var o = new Option(p.name, p.id, false, p.id === active); paletteSelect.appendChild(o); });
      paletteSelect.value = active;
      var cur = lists.filter(function (p) { return p.id === active; })[0];
      swatches = swatches.filter(function (b) { return !rounds.contains(b); });
      rounds.textContent = '';
      dots.hidden = active !== 'quick';
      rounds.hidden = active === 'quick';
      paletteCount.textContent = active === 'quick' ? '' : cur.colors.length + (cur.colors.length > 1 ? ' couleurs' : ' couleur');
      rounds.setAttribute('aria-label', 'Couleurs de la palette ' + cur.name);
      if (active !== 'quick') {
        if (!cur.colors.length) rounds.appendChild(el('span', 'dm-palette__empty', active === 'pipette' ? 'Aucune couleur prélevée' : 'Palette vide'));
        cur.colors.forEach(function (hex) { var b = swatch(hex, cur.name, true); b.setAttribute('data-palette', active); rounds.appendChild(b); });
      }
    };
    paletteSelect.addEventListener('change', function () {
      memory.palette = paletteSelect.value; save();
      paintZone(catalog); place();
    });
    var showCatalog = function (c) {
      if (!node.isConnected) return;
      var keepFocus = node.contains(document.activeElement);
      var gridIndex = Array.prototype.indexOf.call(themeGrid.children, document.activeElement);   // couleur du thème focalisée
      dots.textContent = ''; status.hidden = true;
      var active = c.palettes.filter(function (p) { return p.id === c.activePalette; })[0];
      paintTheme(active.colors);
      paintZone(c);
      c.palettes.forEach(function (p) {
        var b = el('button', 'dm-palette__theme'); b.type = 'button';
        b.title = 'Palette ' + p.name; b.setAttribute('aria-label', 'Palette ' + p.name);
        b.setAttribute('aria-pressed', String(p.id === c.activePalette));
        b.style.background = p.colors[Math.min(1, p.colors.length - 1)];
        b.addEventListener('mousedown', function (e) { e.preventDefault(); });
        b.addEventListener('click', function () {
          if (busy || p.id === c.activePalette) return;
          node.focus({ preventScroll: true });
          busy = true; Array.prototype.forEach.call(dots.children, function (x) { x.disabled = true; });
          var next = JSON.parse(JSON.stringify(c)); next.activePalette = p.id;
          saveCatalog(next).then(showCatalog).catch(function (error) { status.textContent = error.message; status.hidden = false; })
            .finally(function () { busy = false; Array.prototype.forEach.call(dots.children, function (x) { x.disabled = false; }); });
        });
        dots.appendChild(b);
      });
      place();
      // le focus reste sur la même couleur redessinée ; après un changement de palette, sur la palette active
      if (gridIndex !== -1) (themeGrid.children[gridIndex] || themeGrid.firstChild).focus({ preventScroll: true });
      else if (keepFocus && (!node.contains(document.activeElement) || document.activeElement === node)) (dots.querySelector('[aria-pressed=true]') || themeGrid.firstChild).focus({ preventScroll: true });
    };
    paintTheme(THEME.map(function (t) { return t[0]; }));
    grid('Couleurs standard', STANDARD.map(function (s) { return swatch(s[0], s[1]); }));
    if (memory.recent.length) grid('Couleurs récentes', memory.recent.map(function (c) { return swatch(c, 'Couleur récente'); }));
    if (catalogAdapter) paintZone(catalog);
    if (manage) manage.addEventListener('click', function () {
      manage.disabled = true;
      readCatalog().then(function (c) {
        manage.disabled = false;
        if (!node.isConnected) return;
        openManager(c, { returnFocus: manage, afterSave: function (next) { if (node.isConnected) { showCatalog(next); manage.focus({ preventScroll: true }); } } });
      }, function (error) { manage.disabled = false; if (node.isConnected) { status.textContent = 'Catalogue partagé indisponible : ' + error.message; status.hidden = false; } });
    });
    // Autres couleurs… : code HEX validé, ou sélecteur du système (seulement sur demande)
    var more = el('button', 'dm-palette__more', 'Autres couleurs…');
    more.type = 'button';
    more.setAttribute('aria-expanded', 'false');
    var custom = el('div', 'dm-palette__custom');
    custom.hidden = true;
    var hexInput = el('input', 'dm-ui-input dm-palette__hex');
    hexInput.type = 'text';
    hexInput.maxLength = 7;
    hexInput.placeholder = '#1D4274';
    hexInput.setAttribute('aria-label', (cfg.title || 'Couleur') + ' : code HEX');
    hexInput.value = current && current !== 'mixed' ? current : last(cfg.family);
    // P10 palettes unifiées : plus de sélecteur système (il ouvrait le dialogue Windows « Couleurs ») ; saisie HEX validée + Appliquer
    var apply = el('button', 'dm-ui-btn dm-ui-btn--sm dm-ui-btn--primary', 'Appliquer');
    apply.type = 'button';
    var err = el('p', 'dm-palette__err');
    err.setAttribute('role', 'alert');
    var applyHex = function () {
      var c = normalize(hexInput.value);
      if (!c) { err.textContent = 'Code attendu : # suivi de 6 chiffres hexadécimaux (ex. #1D4274).'; hexInput.focus(); return; }
      pick(c);
    };
    hexInput.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); applyHex(); } });
    hexInput.addEventListener('input', function () { err.textContent = ''; });
    apply.addEventListener('click', applyHex);
    var row = el('div', 'dm-palette__custom-row');
    [hexInput, apply].forEach(function (n) { row.appendChild(n); });
    custom.appendChild(row);
    custom.appendChild(err);
    more.addEventListener('click', function () {
      custom.hidden = !custom.hidden;
      more.setAttribute('aria-expanded', String(!custom.hidden));
      if (!custom.hidden) { hexInput.focus(); hexInput.select(); place(); }
    });
    node.appendChild(more);
    node.appendChild(custom);
    // clavier : flèches dans chaque grille (10 colonnes), Échap pour fermer
    node.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(true); return; }
      e.stopPropagation();   // les raccourcis de l'atelier ne s'appliquent pas pendant le choix
      if (swatches.indexOf(document.activeElement) === -1) return;
      var list = Array.prototype.slice.call(document.activeElement.parentNode.children), j = list.indexOf(document.activeElement);
      var step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: COLS, ArrowUp: -COLS }[e.key];
      if (!step) return;
      e.preventDefault();
      if (list[j + step]) list[j + step].focus();
    });
    (cfg.container || document.body).appendChild(node);
    if (catalogAdapter) readCatalog().then(showCatalog).catch(function (error) { if (node.isConnected) { status.textContent = 'Catalogue partagé indisponible : ' + error.message; status.hidden = false; } });
    // position : sous le bouton, gardée dans la fenêtre (au-dessus si la place manque)
    var place = function () {
      var a = cfg.anchor.getBoundingClientRect(), w = node.offsetWidth, h = node.offsetHeight;
      node.style.left = Math.max(8, Math.min(a.left, window.innerWidth - w - 8)) + 'px';
      node.style.top = (a.bottom + 4 + h > window.innerHeight - 8 ? Math.max(8, Math.min(a.top - h - 4, window.innerHeight - h - 8)) : a.bottom + 4) + 'px';
    };
    place();
    var outside = function (e) { if (!node.contains(e.target) && !cfg.anchor.contains(e.target) && !(manager && manager.overlay.contains(e.target))) close(false); };
    document.addEventListener('pointerdown', outside, true);
    openPalette = { node: node, anchor: cfg.anchor, outside: outside };
    var focus = node.querySelector('.dm-palette__sw--current') || swatches[0];
    if (focus) focus.focus({ preventScroll: true });
    return { node: node, close: close };
  }

  DM.workspace.colorPalette = Object.freeze({
    open: open, close: close, last: last, remember: remember, normalize: normalize, variants: variants,
    recent: function () { return memory.recent.slice(); }, isOpen: function () { return !!openPalette; },
    THEME: THEME, STANDARD: STANDARD, DEFAULTS: DEFAULTS,
    presets: presets,
    connectCatalog: function (adapter) {
      catalogAdapter = adapter; catalog = null;
      readCatalog().catch(function () { /* la palette signale l'indisponibilité à son ouverture */ });
    },
    readCatalog: readCatalog, saveCatalog: saveCatalog, validCatalog: validCatalog, nameOk: nameOk,
    addPipette: addPipette, removePipette: removePipette, savePalettes: savePalettes
  });
})(window.DeckMaker = window.DeckMaker || {});
