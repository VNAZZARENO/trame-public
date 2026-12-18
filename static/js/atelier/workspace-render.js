/* =============================================================================
   DECK MAKER — WORKSPACE PPT — RENDU DES SLIDES (Lot B)
   Fichier   : 02_WORKSPACE/workspace-render.js
   Rôle      : fonctions PURES de rendu d'une slide et de ses éléments
               (texte, tableau, graphique SVG, forme, image), utilisées par le
               canvas et par les miniatures. Aucune lecture/écriture d'état.
   Dépend de : contrats.js (DeckMaker.contracts / utils)
   Publie    : DeckMaker.workspace.render — usage interne au lot B.

   Échelle : le conteneur de la slide porte la variable CSS
   --dm-workspace-scale (= px par pt, slide de 960 × 540 pt). Les tailles en pt
   du modèle sont converties par calc() ; les graphiques sont des SVG dont le
   viewBox est exprimé en pt, ils suivent donc le zoom sans re-rendu.
   ========================================================================== */
(function (DM) {
  'use strict';

  var C = DM.contracts;
  var U = DM.utils;
  var SVGNS = 'http://www.w3.org/2000/svg';
  // format de la slide du projet ouvert (Trame : setSlideSize au montage du Workspace)
  var SLIDE_W = C.SLIDE.widthPt;
  var SLIDE_H = C.SLIDE.heightPt;
  function setSlideSize(size) {
    SLIDE_W = size && size.widthPt > 0 ? size.widthPt : C.SLIDE.widthPt;
    SLIDE_H = size && size.heightPt > 0 ? size.heightPt : C.SLIDE.heightPt;
  }
  function slideSize() { return { widthPt: SLIDE_W, heightPt: SLIDE_H }; }
  var KIND_LABELS = { chart: 'Graphique', table: 'Tableau', text: 'Texte', shape: 'Forme', image: 'Image' };

  /* --- Aides DOM ------------------------------------------------------------ */
  function el(tag, className, text) {
    var n = document.createElement(tag);
    if (className) n.className = className;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function svg(tag, attrs) {
    var n = document.createElementNS(SVGNS, tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      if (attrs[k] !== null && attrs[k] !== undefined) n.setAttribute(k, attrs[k]);
    });
    return n;
  }
  function pt(n) { return 'calc(var(--dm-workspace-scale, 1) * ' + n + 'px)'; }
  function fontStack(name) {
    return name ? '"' + String(name).replace(/["\\]/g, '') + '", Calibri, "Segoe UI", Arial, sans-serif' : 'var(--dm-font-family-slide)';
  }
  function icon(id, extraClass) {
    var s = svg('svg', { 'class': 'dm-workspace-icon' + (extraClass ? ' ' + extraClass : ''), 'aria-hidden': 'true' });
    var u = svg('use');
    u.setAttribute('href', '#dm-workspace-i-' + id);
    s.appendChild(u);
    return s;
  }
  function truncate(text, maxChars) {
    var s = String(text === null || text === undefined ? '' : text);
    return s.length > maxChars ? s.slice(0, Math.max(1, maxChars - 1)) + '…' : s;
  }
  function textWidth(text, fs) { return String(text).length * fs * 0.54; } // estimation suffisante pour la mise en page

  /* --- Slide ------------------------------------------------------------------ */

  /**
   * Construit le contenu d'une slide.
   * @param {Slide} slide
   * @param {{interactive:boolean}} options — interactive : attributs de focus/ARIA (canvas)
   * @returns {HTMLElement} .dm-workspace-slide-content
   */
  function renderSlideContent(slide, options) {
    var opts = options || {};
    var root = el('div', 'dm-workspace-slide-content');
    root.style.background = slide.background || '#FFFFFF';
    slide.elements.forEach(function (element, index) {
      var node;
      try {
        node = renderElement(element, index, opts);
      } catch (e) {
        U.reportError('workspace', { code: C.ERROR_CODES.UNKNOWN, message: 'Rendu impossible pour ' + element.elementId, details: String(e && e.message) });
        node = el('div', 'dm-workspace-el');
        node.appendChild(el('div', 'dm-workspace-el__body dm-workspace-image-empty', 'Élément non affichable'));
        applyLayout(node, element.layout, index);
      }
      root.appendChild(node);
    });
    return root;
  }

  function applyLayout(node, layout, index) {
    node.style.left = (layout.x * 100) + '%';
    node.style.top = (layout.y * 100) + '%';
    node.style.width = (layout.width * 100) + '%';
    node.style.height = (layout.height * 100) + '%';
    node.style.zIndex = String(index + 1);
    node.style.transform = layout.rotation ? 'rotate(' + layout.rotation + 'deg)' : '';
  }
  /** P11-21A : étiquette au-dessus du cadre visible, cadenas vers le coin haut-droit écran. Le cadre tourne, pas ces indicateurs. */
  function uprightIndicators(node, rotation) {
    var tag = node.querySelector('.dm-workspace-el__tag');
    var lock = node.querySelector('.dm-workspace-el__lock');
    function clear(n) {
      if (!n) return;
      n.style.transform = ''; n.style.transformOrigin = '';
      n.style.left = ''; n.style.right = ''; n.style.top = ''; n.style.bottom = '';
    }
    var angle = ((Number(rotation) || 0) % 360 + 360) % 360;
    if (!angle) { clear(tag); clear(lock); return; }
    var w = node.offsetWidth, h = node.offsetHeight;
    if (!(w > 0) || !(h > 0)) return;
    var rad = angle * Math.PI / 180, c = Math.cos(rad), s = Math.sin(rad);
    function place(n, sx, sy) {
      if (!n) return;
      var lx = c * sx + s * sy, ly = -s * sx + c * sy;
      var bw = n.offsetWidth || n.getBoundingClientRect().width || 18;
      var bh = n.offsetHeight || n.getBoundingClientRect().height || 18;
      n.style.left = (w / 2 + lx - bw / 2) + 'px';
      n.style.top = (h / 2 + ly - bh / 2) + 'px';
      n.style.right = 'auto'; n.style.bottom = 'auto';
      n.style.transformOrigin = 'center center';
      n.style.transform = 'rotate(' + (-angle) + 'deg)';
    }
    var tagW = tag ? (tag.offsetWidth || 48) : 0, tagH = tag ? (tag.offsetHeight || 18) : 0;
    var extW = w / 2 * Math.abs(c) + h / 2 * Math.abs(s);
    var extH = w / 2 * Math.abs(s) + h / 2 * Math.abs(c);
    place(tag, -Math.max(0, extW - tagW / 2), -(extH + 6 + tagH / 2));
    place(lock, extW - 14, -(extH - 14));
  }

  function renderElement(element, index, opts) {
    var wrap = el('div', 'dm-workspace-el dm-workspace-el--' + element.kind);
    // L'identifiant métier n'est porté que par le canvas : les miniatures n'ont pas d'éléments ciblables.
    if (opts.interactive) wrap.setAttribute('data-dm-element-id', element.elementId);
    if (element.detection && element.detection.detected) wrap.classList.add('dm-workspace-el--detected');
    wrap.classList.add(element.locked ? 'dm-workspace-el--locked' : 'dm-workspace-el--unlocked');
    var fixedFrame = opts.interactive && element.kind === 'table' && element.fixedFrame === true;   // P12-33 : repère du Workspace seulement
    if (fixedFrame) wrap.classList.add('dm-workspace-el--fixedframe');
    applyLayout(wrap, element.layout, index);

    var body = el('div', 'dm-workspace-el__body');
    if (element.kind === 'text') renderText(body, element);
    else if (element.kind === 'table') renderTable(body, element);
    else if (element.kind === 'chart') renderChart(body, element, opts.interactive);
    else if (element.kind === 'shape') renderShape(body, element);
    else if (element.kind === 'image') renderImage(body, element);
    // T05.22 : un connecteur ne se clique que sur son tracé (son cadre ne masque pas les objets qu'il relie)
    if (body.classList.contains('dm-workspace-connector-body')) wrap.classList.add('dm-workspace-el--connector');
    wrap.appendChild(body);
    renderFrameBorder(wrap, element);   // P9-03 : bordure du cadre (texte, graphique), au-dessus du contenu

    if (opts.interactive) {
      var label = element.name || KIND_LABELS[element.kind];
      wrap.tabIndex = 0;
      wrap.setAttribute('role', 'button');
      wrap.setAttribute('aria-label', KIND_LABELS[element.kind] + ' : ' + label + (element.locked ? ' (verrouillé)' : '') + (fixedFrame ? ' (mode cadre fixe)' : '') +
        '. Double-cliquez ou appuyez sur Entrée pour modifier.');
      var tag = el('span', 'dm-workspace-el__tag', label);
      if (fixedFrame) {   // nom abrégé au besoin, mention toujours entière
        tag.textContent = '';
        tag.appendChild(el('span', 'dm-workspace-el__tagname', label));
        var mode = el('span', 'dm-workspace-el__fixed');
        mode.appendChild(icon('fixed-frame', 'dm-workspace-icon--sm'));
        mode.appendChild(document.createTextNode('MODE CADRE FIXE'));
        tag.appendChild(mode);
      }
      wrap.appendChild(tag);
      var lock = el('span', 'dm-workspace-el__lock');
      lock.appendChild(icon('lock', 'dm-workspace-icon--sm'));
      lock.title = 'Élément verrouillé : cliquez pour déverrouiller';
      wrap.appendChild(lock);
      uprightIndicators(wrap, element.layout && element.layout.rotation);   // P11-21A : étiquette et cadenas lisibles
    }
    return wrap;
  }

  /* P9-03 : bordure du cadre d'une zone de texte ou d'un graphique (style.frameBorder, côtés indépendants). Calque
     décoratif sans événement, centré sur le bord du cadre comme le contour de PowerPoint : le contenu ne bouge pas. */
  var FRAME_SIDES = { top: 'Top', right: 'Right', bottom: 'Bottom', left: 'Left' };
  function renderFrameBorder(wrap, element) {
    var fb = (element.kind === 'text' || element.kind === 'chart') && element.style && element.style.frameBorder;
    if (!fb || !fb.enabled || !fb.sides || !Object.keys(FRAME_SIDES).some(function (c) { return fb.sides[c]; })) return;   // D1 : aucun côté = aucun calque
    var w = fb.widthPt, frame = el('div', 'dm-workspace-el__frame-border');
    frame.setAttribute('aria-hidden', 'true');
    frame.style.cssText = 'position:absolute;pointer-events:none;box-sizing:border-box;inset:calc(' + pt(w) + ' / -2);';
    Object.keys(FRAME_SIDES).forEach(function (c) {
      frame.style['border' + FRAME_SIDES[c]] = fb.sides[c] ? pt(w) + ' ' + (fb.dash || 'solid') + ' ' + fb.color : 'none';
    });
    wrap.appendChild(frame);
  }

  /* --- Texte ------------------------------------------------------------------- */
  // P12-04 : le même rendu par paragraphes sert au canvas, à l'éditeur, aux miniatures et à la mesure.
  function renderText(body, element) {
    var st = element.style || {};
    var paras = element.content && element.content.paragraphs;
    body.classList.add('dm-workspace-text');
    if (st.textMarginsPt) body.style.padding = ['top', 'right', 'bottom', 'left'].map(function (k) { return pt(st.textMarginsPt[k]); }).join(' ');
    if (st.verticalAlign === 'middle') body.classList.add('dm-workspace-text--middle');
    if (st.verticalAlign === 'bottom') body.classList.add('dm-workspace-text--bottom');
    // orientation du texte DANS la zone (v1.4, T05.6) : écriture verticale CSS, la zone garde sa géométrie ; la rotation
    // de l'objet (layout.rotation) s'applique en plus, au cadre
    if (isVertical(st)) body.classList.add('dm-workspace-text--vertical', 'dm-workspace-text--' + st.textDirection);
    body.style.background = st.background || 'transparent';
    var inner = el('div', 'dm-workspace-text__inner');
    applyZoneFont(inner, st);
    renderParagraphs(inner, U.text.normalize(paras || U.text.fromPlainText((element.content || {}).text || '')),
      st, { bindings: element.bindings });
    body.appendChild(inner);
  }
  var VERTICAL_DIRECTIONS = ['rotate90', 'rotate270', 'stacked'];
  function isVertical(zone) { return !!zone && VERTICAL_DIRECTIONS.indexOf(zone.textDirection) !== -1; }
  function applyZoneFont(inner, st) {
    inner.style.fontFamily = fontStack(st.fontFamily);
    inner.style.fontSize = pt(st.fontSizePt || 18);
    inner.style.fontWeight = st.bold ? '700' : '400';
    inner.style.fontStyle = st.italic ? 'italic' : 'normal';
    inner.style.textDecoration = st.underline ? 'underline' : 'none';
    inner.style.color = st.color || '#101828';
    inner.style.textAlign = st.align || 'left';
  }

  /** Puces et numéros (contrat § 5.2 et § 5.4), calculés, jamais stockés : un libellé ou null par paragraphe. */
  function listMarkers(paras) {
    var cont = {};
    var dropFrom = function (level) { Object.keys(cont).forEach(function (k) { if (+k >= level) delete cont[k]; }); };
    return paras.map(function (p) {
      var level = p.level || 0, list = p.list;
      dropFrom(level + 1);                                   // un paragraphe de niveau inférieur remet à zéro les niveaux plus profonds
      if (!list) { dropFrom(level); return null; }           // un paragraphe sans liste interrompt la séquence de son niveau
      if (list.type === 'bullet') {
        cont[level] = { format: 'bullet' };
        return list.char || C.POC2.DEFAULT_BULLETS[level] || '•';
      }
      var format = list.format || 'arabicPeriod', prev = cont[level];
      var n = prev && prev.format === format ? prev.n + 1 : (list.start || 1);
      cont[level] = { format: format, n: n };
      return numberLabel(n, format);
    });
  }
  var ROMAN = [[1000, 'm'], [900, 'cm'], [500, 'd'], [400, 'cd'], [100, 'c'], [90, 'xc'], [50, 'l'], [40, 'xl'], [10, 'x'], [9, 'ix'], [5, 'v'], [4, 'iv'], [1, 'i']];
  function numberLabel(n, format) {
    var core;
    if (/^alpha/.test(format)) {
      core = new Array(Math.floor((n - 1) / 26) + 2).join(String.fromCharCode(97 + (n - 1) % 26));   // 27 → aa, comme PowerPoint
    } else if (/^roman/.test(format) && n < 4000) {
      core = '';
      ROMAN.forEach(function (r) { while (n >= r[0]) { core += r[1]; n -= r[0]; } });
    } else {
      core = String(n);
    }
    if (/Uc/.test(format)) core = core.toUpperCase();
    return core + (/ParenR$/.test(format) ? ')' : '.');
  }
  /** Retrait effectif (contrat § 5.3) : celui du paragraphe, sinon 27 pt par niveau (liste : un pas de plus, puce en retrait négatif). */
  function paragraphIndent(p) {
    if (p.indent) return p.indent;
    var level = p.level || 0;
    return p.list ? { leftPt: 27 * (level + 1), firstLinePt: -27 } : { leftPt: 27 * level, firstLinePt: 0 };
  }
  /** Style d'un passage : seules ses clés propres (le reste hérite de la zone) ; le soulignement est recalculé par passage. */
  function applyRunStyle(span, style, zone) {
    var s = style || {};
    if (s.fontFamily) span.style.fontFamily = fontStack(s.fontFamily);
    if (s.fontSizePt) span.style.fontSize = pt(s.fontSizePt);
    if (typeof s.bold === 'boolean') span.style.fontWeight = s.bold ? '700' : '400';
    if (typeof s.italic === 'boolean') span.style.fontStyle = s.italic ? 'italic' : 'normal';
    if (s.color) span.style.color = s.color;
    if (s.highlightColor) span.style.backgroundColor = s.highlightColor;
    // v1.4 (T05.6) : espacement des caractères et ombre prédéfinie de PowerPoint (3 pt à 45°, flou 3 pt, noir à 43 %)
    if (typeof s.letterSpacingPt === 'number' && s.letterSpacingPt) span.style.letterSpacing = pt(s.letterSpacingPt);
    if (s.shadow === true) span.style.textShadow = pt(2.12) + ' ' + pt(2.12) + ' ' + pt(3) + ' rgba(0, 0, 0, 0.43)';
    if (s.baseline) {
      span.style.verticalAlign = s.baseline === 'super' ? 'super' : 'sub';
      span.style.fontSize = s.fontSizePt ? pt(s.fontSizePt * 0.65) : '0.65em';
    }
    // une décoration de texte ne s'annule pas dans un élément enfant : chaque passage porte la sienne, la zone aucune
    var underline = typeof s.underline === 'boolean' ? s.underline : !!zone.underline;
    var deco = (underline ? 'underline ' : '') + (s.strike ? 'line-through' : '');
    span.style.textDecoration = deco.trim() || 'none';
  }
  /**
   * Dessine les paragraphes dans `inner` (vidé). opts.editable : attributs data-dm-p (réglages du paragraphe) et
   * data-dm-s (style du passage) lus par l'éditeur, et repères de fin de ligne (br data-dm-fill) pour le curseur.
   */
  /* Phase 6 (P6-19) : statut d'un champ automatisé d'après les données ENREGISTRÉES (aucune lecture ici).
     ok : date observée = date demandée ; warning : observation antérieure (décalage) ; error : valeur absente ;
     neutral : liaison sans source ou sans observation vérifiée. Champ manuel (sans liaison ni date) : null.
     Les statuts complets (actualisation en cours, échec d'actualisation) sont finalisés en P6-21. */
  function frDay(v) { return typeof v === 'string' && v.length >= 10 ? v.slice(8, 10) + '/' + v.slice(5, 7) + '/' + v.slice(0, 4) : '—'; }
  function fieldStatus(f, b) {
    if (f.format && f.format.kind === 'date') {
      return f.value ? { status: 'ok', text: 'Date automatisée (interne à Trame) : ' + frDay(f.value) + '. Clic : configuration dans Données.' }
        : { status: 'error', text: 'Date automatisée : valeur non calculée.' };
    }
    if (!f.bindingId) return null;
    if (!b || !b.seriesId) return { status: 'neutral', text: 'Champ relié sans source DataLoader : à configurer dans Données.' };
    var src = 'Source : ' + String(b.seriesId).split('|').slice(1).join(' · ');
    if (f.value === null) return { status: 'error', text: src + '\nValeur indisponible : aucune donnée fiable.' };
    var o = b.observation;
    if (!o) return { status: 'neutral', text: src + '\nDate d\'observation non vérifiée.' };
    var gap = Math.round((Date.parse(o.requested) - Date.parse(o.observed)) / 86400000);
    return o.observed === o.requested
      ? { status: 'ok', text: src + '\nDate demandée : ' + frDay(o.requested) + '\nDate observée : ' + frDay(o.observed) }
      : { status: 'warning', text: src + '\nDate demandée : ' + frDay(o.requested) + '\nDate observée : ' + frDay(o.observed) + ' (décalage de ' + gap + ' j)' };
  }
  function renderParagraphs(inner, paras, zone, opts) {
    var o = opts || {};
    var bindingsById = {};
    (o.bindings || []).forEach(function (b) { if (b && b.bindingId) bindingsById[b.bindingId] = b; });
    zone = zone || {};
    inner.textContent = '';
    inner.style.textDecoration = 'none';
    var markers = listMarkers(paras);
    // texte vertical (v1.4) : retrait et espacements suivent le sens d'écriture (propriétés logiques) ; en horizontal,
    // les propriétés physiques d'origine sont gardées (rendu identique aux versions précédentes)
    var vertical = isVertical(zone);
    paras.forEach(function (p, i) {
      var div = el('div', 'dm-workspace-tp');
      var ind = paragraphIndent(p);
      div.style[vertical ? 'paddingInlineStart' : 'paddingLeft'] = pt(ind.leftPt);
      div.style.textIndent = pt(ind.firstLinePt);
      if (p.align) div.style.textAlign = p.align;
      if (p.spaceBeforePt) div.style[vertical ? 'marginBlockStart' : 'marginTop'] = pt(p.spaceBeforePt);
      if (p.spaceAfterPt) div.style[vertical ? 'marginBlockEnd' : 'marginBottom'] = pt(p.spaceAfterPt);
      if (p.lineSpacing) div.style.lineHeight = p.lineSpacing.mode === 'exact' ? pt(p.lineSpacing.value) : String(1.2 * p.lineSpacing.value);
      if (markers[i] !== null) {
        var first = (p.runs[0] && p.runs[0].style) || {}, list = p.list;
        var size = (first.fontSizePt || zone.fontSizePt || 18) * (list.type === 'bullet' && list.sizeRatio ? list.sizeRatio : 1);
        div.setAttribute('data-dm-marker', markers[i] + (ind.firstLinePt < 0 ? '' : ' '));
        div.style.setProperty('--dm-tp-marker-w', pt(Math.max(0, -ind.firstLinePt)));
        div.style.setProperty('--dm-tp-marker-size', pt(size));
        div.style.setProperty('--dm-tp-marker-color', (list.type === 'bullet' && list.color) || first.color || zone.color || '#101828');
        div.style.setProperty('--dm-tp-marker-font', fontStack((list.type === 'bullet' && list.font) || first.fontFamily || zone.fontFamily));
        if (list.type === 'number') div.style.setProperty('--dm-tp-marker-weight', (typeof first.bold === 'boolean' ? first.bold : zone.bold) ? '700' : '400');
      }
      if (o.editable) {
        var props = {};
        Object.keys(p).forEach(function (k) { if (k !== 'runs') props[k] = p[k]; });
        div.setAttribute('data-dm-p', JSON.stringify(props));
      }
      var text = '';
      p.runs.forEach(function (r) {
        if (!r.text && p.runs.length > 1) return;
        var span = el('span', 'dm-workspace-tr', r.field ? U.formatTextField(r.field) : r.text || null);
        if (r.field) {
          span.classList.add('dm-numeric-field'); span.setAttribute('data-dm-field', JSON.stringify(r.field));
          span.setAttribute('contenteditable', 'false');
          var st = fieldStatus(r.field, bindingsById[r.field.bindingId]);
          if (st) {   // Phase 6 (P6-19) : champ automatisé, statut individuel (double soulignement en Repérage uniquement)
            span.classList.add('dm-text-field--auto');
            span.setAttribute('data-dm-field-status', st.status);
            if (r.field.fieldId) span.setAttribute('data-dm-field-id', r.field.fieldId);
            span.title = st.text;
          } else span.title = 'Champ numérique — sélectionnez-le puis « Champ numérique… » pour le modifier.';
        }
        applyRunStyle(span, r.style, zone);
        if (o.editable) span.setAttribute('data-dm-s', JSON.stringify(r.style || {}));
        div.appendChild(span);
        text += r.text;
      });
      // paragraphe vide ou terminé par un saut de ligne : sans ce repère, la ligne n'aurait pas de hauteur
      if (!text || text.charAt(text.length - 1) === '\n') {
        var br = el('br');
        br.setAttribute('data-dm-fill', '');
        div.appendChild(br);
      }
      inner.appendChild(div);
    });
  }
  DM.workspace = DM.workspace || {};
  DM.workspace.textRender = Object.freeze({
    renderParagraphs: renderParagraphs, applyZoneFont: applyZoneFont, listMarkers: listMarkers, numberLabel: numberLabel,
    isVertical: isVertical, fieldStatus: fieldStatus
  });

  /* --- Tableau ------------------------------------------------------------------ */
  // TASK 07 (Agent 2) : styles de cellule, de ligne et d'en-tête, bordures et fusions poc-2 — table-render.js
  function renderTable(body, element) { DM.workspace.tables.render(body, element); }

  /* --- Forme et image ---------------------------------------------------------- */
  // T05.23 : contour d'une forme. style.strokeDash (solid | dashed | dotted, absent = continu) ; style.strokeOpacity
  // (0 à 1, absent = opaque), indépendante de style.fillOpacity. Tirets et points en épaisseurs de trait (PowerPoint).
  var SHAPE_DASHES = { dashed: [4, 3], dotted: [1, 1] };
  function translucent(color, opacity) {
    return typeof opacity === 'number' && opacity < 1
      ? 'color-mix(in srgb, ' + color + ' ' + Math.round(Math.max(0, opacity) * 100) + '%, transparent)' : color;
  }
  function renderShape(body, element) {
    var st = element.style || {};
    var type = (element.content && element.content.shapeType) || 'rect';
    var dash = SHAPE_DASHES[st.strokeDash];
    if (type === 'connector') { renderConnector(body, element); return; }
    if (type === 'freeform') {
      (element.content.paths || []).forEach(function (path) {
        var s = svg('svg', { 'class': 'dm-workspace-chart', viewBox: '0 0 ' + path.width + ' ' + path.height, preserveAspectRatio: 'none' });
        var p = svg('path', { d: path.commands.map(function (c) { return c[0] + ' ' + c.slice(1).join(' '); }).join(' '),
          fill: path.filled && st.fill ? st.fill : 'none', 'fill-opacity': typeof st.fillOpacity === 'number' ? st.fillOpacity : 1,
          stroke: 'none' });
        if (path.stroked && st.stroke && st.strokeWidthPt > 0) applyStroke(p, st, st.strokeWidthPt, false);
        s.style.position = 'absolute'; s.style.inset = '0'; s.appendChild(p); body.appendChild(s);
      });
      renderShapeText(body, element); return;
    }
    if (OUTLINES[type]) { renderOutlineShape(body, element, type); renderShapeText(body, element); return; }
    if (type === 'line') {
      // épaisseur en pt de slide (suit le zoom), 1 px au moins pour rester visible dans les miniatures
      var w = st.strokeWidthPt > 0 ? st.strokeWidthPt : 1;
      var s = svg('svg', { 'class': 'dm-workspace-chart', viewBox: '0 0 100 100', preserveAspectRatio: 'none' });
      var line = svg('line', { x1: 0, y1: 50, x2: 100, y2: 50, stroke: st.stroke || '#24528F', 'vector-effect': 'non-scaling-stroke',
        'stroke-opacity': typeof st.strokeOpacity === 'number' && st.strokeOpacity < 1 ? Math.max(0, st.strokeOpacity) : null });
      line.style.strokeWidth = 'max(1px, ' + pt(w) + ')';
      if (dash) line.style.strokeDasharray = pt(dash[0] * w) + ' ' + pt(dash[1] * w);
      s.appendChild(line);
      body.appendChild(s);
      return;
    }
    var shape = el('div', 'dm-workspace-shape dm-workspace-shape--' + type);
    shape.style.background = st.fill || 'transparent';
    // Trame : remplissage translucide d'une forme importée (style.fillOpacity, de 0 à 1)
    if (st.fill && typeof st.fillOpacity === 'number' && st.fillOpacity < 1) shape.style.background = translucent(st.fill, st.fillOpacity);
    if (st.stroke && st.strokeWidthPt > 0) {
      shape.style.border = pt(st.strokeWidthPt) + ' ' + (dash ? st.strokeDash : 'solid') + ' ' + translucent(st.stroke, st.strokeOpacity);
    }
    body.appendChild(shape);
    renderShapeText(body, element);
  }

  /* --- T05.22 : géométries, texte dans une forme, connecteurs --------------------------------------------
     Les tailles sont en pt de slide : le dessin d'une forme est un SVG dont le viewBox est son cadre en pt (w × h),
     sa géométrie suit donc le zoom sans re-rendu ; le trait garde la règle des contours (pt × échelle, T05.23). */
  // Contours en pt dans le cadre (w × h), proportions par défaut de PowerPoint (ss = petit côté) : flèches (corps de
  // 50 % et pointe de ss / 2), hexagone, parallélogramme et trapèze (ss / 4), chevron et pentagone flèche (ss / 2).
  var OUTLINES = {
    triangle: function (w, h) { return [[w / 2, 0], [w, h], [0, h]]; },
    rightTriangle: function (w, h) { return [[0, 0], [w, h], [0, h]]; },
    diamond: function (w, h) { return [[w / 2, 0], [w, h / 2], [w / 2, h], [0, h / 2]]; },
    pentagon: function (w, h) { return [[w / 2, 0], [w, h * 0.382], [w * 0.809, h], [w * 0.191, h], [0, h * 0.382]]; },
    hexagon: function (w, h) { var a = Math.min(w, h) / 4; return [[a, 0], [w - a, 0], [w, h / 2], [w - a, h], [a, h], [0, h / 2]]; },
    parallelogram: function (w, h) { var a = Math.min(w, h) / 4; return [[a, 0], [w, 0], [w - a, h], [0, h]]; },
    trapezoid: function (w, h) { var a = Math.min(w, h) / 4; return [[a, 0], [w - a, 0], [w, h], [0, h]]; },
    arrowRight: function (w, h) { var x = w - Math.min(Math.min(w, h) / 2, w); return [[0, h / 4], [x, h / 4], [x, 0], [w, h / 2], [x, h], [x, h * 3 / 4], [0, h * 3 / 4]]; },
    arrowLeft: function (w, h) { return mirrorX(OUTLINES.arrowRight(w, h), w); },
    arrowDown: function (w, h) { var y = h - Math.min(Math.min(w, h) / 2, h); return [[w / 4, 0], [w * 3 / 4, 0], [w * 3 / 4, y], [w, y], [w / 2, h], [0, y], [w / 4, y]]; },
    arrowUp: function (w, h) { return mirrorY(OUTLINES.arrowDown(w, h), h); },
    arrowLeftRight: function (w, h) {
      var a = Math.min(Math.min(w, h) / 2, w / 2);
      return [[0, h / 2], [a, 0], [a, h / 4], [w - a, h / 4], [w - a, 0], [w, h / 2], [w - a, h], [w - a, h * 3 / 4], [a, h * 3 / 4], [a, h]];
    },
    arrowUpDown: function (w, h) {
      var a = Math.min(Math.min(w, h) / 2, h / 2);
      return [[w / 2, 0], [w, a], [w * 3 / 4, a], [w * 3 / 4, h - a], [w, h - a], [w / 2, h], [0, h - a], [w / 4, h - a], [w / 4, a], [0, a]];
    },
    chevron: function (w, h) { var a = Math.min(Math.min(w, h) / 2, w); return [[0, 0], [w - a, 0], [w, h / 2], [w - a, h], [0, h], [a, h / 2]]; },
    homePlate: function (w, h) { var a = Math.min(Math.min(w, h) / 2, w); return [[0, 0], [w - a, 0], [w, h / 2], [w - a, h], [0, h]]; }
  };
  function mirrorX(points, w) { return points.map(function (p) { return [w - p[0], p[1]]; }); }
  function mirrorY(points, h) { return points.map(function (p) { return [p[0], h - p[1]]; }); }
  function fmt(n) { return String(Math.round(n * 1000) / 1000); }
  /** Cadre d'un élément en pt de slide ; sans layout (aperçus de galerie) : 48 × 30. */
  function framePt(element) {
    var l = element.layout;
    return l ? { x: l.x * SLIDE_W, y: l.y * SLIDE_H, w: l.width * SLIDE_W, h: l.height * SLIDE_H, rot: l.rotation || 0 } : { x: 0, y: 0, w: 48, h: 30, rot: 0 };
  }
  /** Trait d'un dessin SVG : épaisseur et tirets en pt × échelle (T05.23), opacité ; minPx : 1 px au moins (traits fins). */
  function applyStroke(node, st, width, minPx) {
    var dash = SHAPE_DASHES[st.strokeDash];
    node.setAttribute('vector-effect', 'non-scaling-stroke');
    node.setAttribute('stroke', st.stroke);
    if (typeof st.strokeOpacity === 'number' && st.strokeOpacity < 1) node.setAttribute('stroke-opacity', String(Math.max(0, st.strokeOpacity)));
    node.style.strokeWidth = minPx ? 'max(1px, ' + pt(width) + ')' : pt(width);
    if (dash) node.style.strokeDasharray = pt(dash[0] * width) + ' ' + pt(dash[1] * width);
  }
  function renderOutlineShape(body, element, type) {
    var st = element.style || {}, f = framePt(element);
    body.classList.add('dm-workspace-el__body--drawn');   // le trait, centré sur le contour, n'est pas coupé au bord du cadre
    var s = svg('svg', { 'class': 'dm-workspace-chart dm-workspace-shape-svg', viewBox: '0 0 ' + fmt(f.w) + ' ' + fmt(f.h), preserveAspectRatio: 'none' });
    var poly = svg('polygon', { points: OUTLINES[type](f.w, f.h).map(function (p) { return fmt(p[0]) + ',' + fmt(p[1]); }).join(' '),
      fill: st.fill || 'none', 'stroke-linejoin': 'miter' });
    if (st.fill && typeof st.fillOpacity === 'number' && st.fillOpacity < 1) poly.setAttribute('fill-opacity', String(Math.max(0, st.fillOpacity)));
    if (st.stroke && st.strokeWidthPt > 0) applyStroke(poly, st, st.strokeWidthPt, false);
    s.appendChild(poly);
    body.appendChild(s);
  }

  /** Style de zone du texte d'une forme : celui de la forme, sinon centré au milieu, 18 pt (PowerPoint). */
  function shapeTextZone(st) {
    var s = st || {};
    return { fontFamily: s.fontFamily || null, fontSizePt: s.fontSizePt || 18, bold: !!s.bold, italic: !!s.italic, underline: !!s.underline,
      color: s.color || '#101828', align: s.align || 'center', verticalAlign: s.verticalAlign || 'middle' };
  }
  /** Texte dans une forme : même dessin qu'une zone de texte (classes, marges, passages, listes), posé sur la forme. */
  function renderShapeText(body, element) {
    var c = element.content || {};
    if (!Array.isArray(c.paragraphs)) return;
    var zone = shapeTextZone(element.style);
    body.classList.add('dm-workspace-el__body--drawn');
    var box = el('div', 'dm-workspace-text dm-workspace-shape__text');
    if (zone.verticalAlign === 'middle') box.classList.add('dm-workspace-text--middle');
    if (zone.verticalAlign === 'bottom') box.classList.add('dm-workspace-text--bottom');
    var simple = U.text.isSimple(c.paragraphs);
    var inner = el('div', 'dm-workspace-text__inner', simple ? c.text : null);
    applyZoneFont(inner, zone);
    if (!simple) renderParagraphs(inner, c.paragraphs, zone, {});
    box.appendChild(inner);
    body.appendChild(box);
  }

  /* Connecteur : extrémités { elementId, site, exit, x, y } ; x, y en fraction de son cadre (le cadre est la boîte du
     tracé, recalculée par normalizeSlide). Sites d'ancrage : milieu de chaque côté, porté sur le contour de la forme et
     tourné avec elle ; exit : direction de sortie du tracé à l'écran (coudé, courbe). */
  var SITE_DIRS = { top: [0, -1], right: [1, 0], bottom: [0, 1], left: [-1, 0] };
  var STUB_PT = 12;            // longueur de sortie d'un tracé coudé
  var MIN_BOX_PT = 2;          // cadre minimal d'un connecteur horizontal ou vertical
  function dirName(v) { return Math.abs(v[0]) >= Math.abs(v[1]) ? (v[0] >= 0 ? 'right' : 'left') : (v[1] >= 0 ? 'bottom' : 'top'); }
  function rotate(p, c, deg) {
    if (!deg) return p;
    var a = deg * Math.PI / 180, cs = Math.cos(a), sn = Math.sin(a), dx = p[0] - c[0], dy = p[1] - c[1];
    return [c[0] + dx * cs - dy * sn, c[1] + dx * sn + dy * cs];
  }
  /** Point du site dans le cadre (pt) : rayon du centre vers le côté, coupé par le contour (le plus loin), sinon le milieu du côté. */
  function localSite(element, site, w, h) {
    var d = SITE_DIRS[site], c = [w / 2, h / 2];
    var type = element.kind === 'shape' && element.content ? element.content.shapeType : null;
    var poly = OUTLINES[type] ? OUTLINES[type](w, h) : null, best = -1;
    if (poly) {
      poly.forEach(function (a, i) {
        var b = poly[(i + 1) % poly.length], ex = b[0] - a[0], ey = b[1] - a[1];
        var den = d[0] * ey - d[1] * ex;
        if (Math.abs(den) < 1e-9) return;
        var t = ((a[0] - c[0]) * ey - (a[1] - c[1]) * ex) / den, u = ((a[0] - c[0]) * d[1] - (a[1] - c[1]) * d[0]) / den;
        if (t >= 0 && u >= -1e-9 && u <= 1 + 1e-9 && t > best) best = t;
      });
    }
    return best >= 0 ? [c[0] + d[0] * best, c[1] + d[1] * best] : [c[0] + d[0] * w / 2, c[1] + d[1] * h / 2];
  }
  /** Site d'ancrage d'un objet : point en pt de slide et direction de sortie à l'écran (rotation de l'objet comprise). */
  function anchor(target, site) {
    var f = framePt(target), c = [f.x + f.w / 2, f.y + f.h / 2], p = localSite(target, site, f.w, f.h);
    var abs = rotate([f.x + p[0], f.y + p[1]], c, f.rot), d = SITE_DIRS[site];
    return { point: abs, exit: dirName(rotate(d, [0, 0], f.rot)) };
  }
  /** Site le plus proche d'un point (pt de slide) et sa distance : pour attacher une extrémité lâchée près d'un objet. */
  function nearestSite(target, point) {
    var best = null;
    C.POC2.CONNECTOR_SITES.forEach(function (s) {
      var a = anchor(target, s), dist = Math.hypot(a.point[0] - point[0], a.point[1] - point[1]);
      if (!best || dist < best.dist) best = { site: s, exit: a.exit, point: a.point, dist: dist };
    });
    return best;
  }
  function inferExit(from, to) { return dirName([to[0] - from[0], to[1] - from[1]]); }
  function addV(p, d, k) { return [p[0] + d[0] * k, p[1] + d[1] * k]; }
  /** Tracé coudé (segments horizontaux et verticaux) entre deux points, chaque bout sortant dans sa direction. */
  function elbowPoints(p1, d1, p2, d2) {
    var a = addV(p1, d1, STUB_PT), b = addV(p2, d2, STUB_PT), h1 = d1[0] !== 0, h2 = d2[0] !== 0, mid;
    if (h1 && h2) {
      if (d1[0] === -d2[0] && (b[0] - a[0]) * d1[0] >= 0) mid = [[(a[0] + b[0]) / 2, a[1]], [(a[0] + b[0]) / 2, b[1]]];   // face à face
      else if (d1[0] === d2[0]) { var ex = d1[0] > 0 ? Math.max(a[0], b[0]) : Math.min(a[0], b[0]); mid = [[ex, a[1]], [ex, b[1]]]; }
      else mid = [[a[0], (a[1] + b[1]) / 2], [b[0], (a[1] + b[1]) / 2]];                                                // dos à dos
    } else if (!h1 && !h2) {
      if (d1[1] === -d2[1] && (b[1] - a[1]) * d1[1] >= 0) mid = [[a[0], (a[1] + b[1]) / 2], [b[0], (a[1] + b[1]) / 2]];
      else if (d1[1] === d2[1]) { var ey = d1[1] > 0 ? Math.max(a[1], b[1]) : Math.min(a[1], b[1]); mid = [[a[0], ey], [b[0], ey]]; }
      else mid = [[(a[0] + b[0]) / 2, a[1]], [(a[0] + b[0]) / 2, b[1]]];
    } else {
      var c1 = h1 ? [b[0], a[1]] : [a[0], b[1]];
      var ok1 = h1 ? (c1[0] - a[0]) * d1[0] >= 0 && (c1[1] - b[1]) * d2[1] >= 0 : (c1[1] - a[1]) * d1[1] >= 0 && (c1[0] - b[0]) * d2[0] >= 0;
      mid = [ok1 ? c1 : (h1 ? [a[0], b[1]] : [b[0], a[1]])];
    }
    return simplify([p1, a].concat(mid, [b, p2]));
  }
  /** Points consécutifs confondus et points alignés retirés (le tracé reste le même). */
  function simplify(pts) {
    var out = [];
    pts.forEach(function (p) { var q = out[out.length - 1]; if (!q || Math.abs(q[0] - p[0]) > 1e-6 || Math.abs(q[1] - p[1]) > 1e-6) out.push(p); });
    for (var i = out.length - 2; i >= 1; i--) {
      var a = out[i - 1], b = out[i], c = out[i + 1];
      if ((Math.abs(a[0] - b[0]) < 1e-6 && Math.abs(b[0] - c[0]) < 1e-6) || (Math.abs(a[1] - b[1]) < 1e-6 && Math.abs(b[1] - c[1]) < 1e-6)) out.splice(i, 1);
    }
    return out;
  }
  /**
   * Tracé d'un connecteur en pt (repère quelconque) : { curve: false, points } (droit, coudé) ou { curve: true, points:
   * [p1, c1, c2, p2] } (courbe de Bézier). Une sortie absente (extrémité libre) est déduite de la position de l'autre bout.
   */
  function route(kind, p1, exit1, p2, exit2) {
    var e1 = exit1 || inferExit(p1, p2), e2 = exit2 || inferExit(p2, p1), d1 = SITE_DIRS[e1], d2 = SITE_DIRS[e2];
    if (kind === 'elbow') return { curve: false, points: elbowPoints(p1, d1, p2, d2) };
    if (kind === 'curved') {
      var k = Math.max(STUB_PT, Math.hypot(p2[0] - p1[0], p2[1] - p1[1]) * 0.4);
      return { curve: true, points: [p1, addV(p1, d1, k), addV(p2, d2, k), p2] };
    }
    return { curve: false, points: [p1, p2] };
  }
  function bezierAt(q, t) {
    var u = 1 - t;
    return [0, 1].map(function (i) { return u * u * u * q[0][i] + 3 * u * u * t * q[1][i] + 3 * u * t * t * q[2][i] + t * t * t * q[3][i]; });
  }
  function routeBox(r) {
    var pts = r.curve ? Array.apply(null, Array(25)).map(function (_, i) { return bezierAt(r.points, i / 24); }) : r.points;
    var xs = pts.map(function (p) { return p[0]; }), ys = pts.map(function (p) { return p[1]; });
    return { x0: Math.min.apply(null, xs), y0: Math.min.apply(null, ys), x1: Math.max.apply(null, xs), y1: Math.max.apply(null, ys) };
  }
  /** Extrémité en pt de slide, d'après le cadre du connecteur. */
  function endPoint(element, end) {
    var f = framePt(element);
    return [f.x + end.x * f.w, f.y + end.y * f.h];
  }
  function round6(n) { return Math.round(n * 1e6) / 1e6; }
  /** Pose un connecteur entre deux points (pt de slide) : cadre = boîte du tracé (2 pt au moins), extrémités en fraction du cadre. */
  function placeConnector(element, p1, p2) {
    var k = element.content.connector, b = routeBox(route(k.route, p1, k.start.exit, p2, k.end.exit));
    if (b.x1 - b.x0 < MIN_BOX_PT) { var mx = (b.x0 + b.x1) / 2; b.x0 = mx - MIN_BOX_PT / 2; b.x1 = mx + MIN_BOX_PT / 2; }
    if (b.y1 - b.y0 < MIN_BOX_PT) { var my = (b.y0 + b.y1) / 2; b.y0 = my - MIN_BOX_PT / 2; b.y1 = my + MIN_BOX_PT / 2; }
    var w = b.x1 - b.x0, h = b.y1 - b.y0;
    element.layout = { x: round6(b.x0 / SLIDE_W), y: round6(b.y0 / SLIDE_H), width: round6(w / SLIDE_W), height: round6(h / SLIDE_H), rotation: 0 };
    var f = framePt(element);   // fractions rapportées au cadre arrondi : les extrémités restent exactement à leur place
    [[k.start, p1], [k.end, p2]].forEach(function (pair) {
      pair[0].x = round6(Math.min(1, Math.max(0, (pair[1][0] - f.x) / f.w)));
      pair[0].y = round6(Math.min(1, Math.max(0, (pair[1][1] - f.y) / f.h)));
    });
    return element;
  }
  // à une unité d'arrondi près (1e-6, cadres arrondis au millionième) : un cadre calculé par l'import serveur (trame/formes.py)
  // n'est pas réécrit pour un écart d'arrondi entre Python et le navigateur
  function sameBox(a, b) {
    return !!a && !!b && ['x', 'y', 'width', 'height', 'rotation'].every(function (k) { return Math.abs((a[k] || 0) - (b[k] || 0)) <= 1.5e-6; });
  }
  /**
   * Remet les connecteurs d'une slide en cohérence (appelé à chaque modification validée du Workspace) :
   * - extrémité attachée : placée sur le site de son objet (déplacé, redimensionné, pivoté) ;
   * - objet supprimé, absent de la slide, ou devenu ligne / connecteur : extrémité DÉTACHÉE à sa place (jamais orpheline) ;
   * - connecteur déplacé ou redimensionné lui-même alors que son objet n'a pas bougé : extrémité détachée (PowerPoint).
   * prevSlide : la même slide avant la modification (ou null). Renvoie le nombre d'extrémités détachées.
   */
  function normalizeSlide(prevSlide, slide) {
    var byId = {}, prevById = {}, detached = 0;
    slide.elements.forEach(function (x) { byId[x.elementId] = x; });
    (prevSlide ? prevSlide.elements : []).forEach(function (x) { prevById[x.elementId] = x; });
    slide.elements.forEach(function (c) {
      if (!U.shapes.isConnector(c) || !c.content.connector || !c.content.connector.start || !c.content.connector.end) return;
      var k = c.content.connector, before = prevById[c.elementId];
      var userMoved = !!before && !sameBox(before.layout, c.layout) && JSON.stringify(before.content) === JSON.stringify(c.content);
      var pts = [k.start, k.end].map(function (end) {
        var p = endPoint(c, end);
        if (typeof end.elementId !== 'string') return p;
        var t = byId[end.elementId], tb = t && prevById[t.elementId];
        if (!t || U.shapes.isStroke(t) || (userMoved && tb && sameBox(tb.layout, t.layout))) { U.shapes.detachEnd(end); detached += 1; return p; }
        var a = anchor(t, C.POC2.CONNECTOR_SITES.indexOf(end.site) !== -1 ? end.site : 'top');
        if (C.POC2.CONNECTOR_SITES.indexOf(end.site) === -1) end.site = 'top';
        end.exit = a.exit;
        return a.point;
      });
      var old = [endPoint(c, k.start), endPoint(c, k.end)];
      var moved = pts.some(function (p, i) { return Math.abs(p[0] - old[i][0]) > 1e-3 || Math.abs(p[1] - old[i][1]) > 1e-3; });
      var fresh = placeConnector(U.clone(c), pts[0], pts[1]);
      if (moved || !sameBox(fresh.layout, c.layout)) { c.layout = fresh.layout; c.content = fresh.content; }
    });
    return detached;
  }

  /** Pointe de flèche (triangle) en p, dans la direction u ; renvoie le point où le trait doit s'arrêter. */
  function arrowHead(group, p, u, w, color, opacity) {
    var L = Math.max(4.5, 3 * w), n = [-u[1], u[0]], b = [p[0] - u[0] * L, p[1] - u[1] * L];
    var tri = svg('polygon', { points: [p, [b[0] + n[0] * L / 2, b[1] + n[1] * L / 2], [b[0] - n[0] * L / 2, b[1] - n[1] * L / 2]]
      .map(function (q) { return fmt(q[0]) + ',' + fmt(q[1]); }).join(' '), fill: color, 'class': 'dm-workspace-connector__head' });
    if (opacity < 1) tri.setAttribute('fill-opacity', String(Math.max(0, opacity)));
    group.appendChild(tri);
    return [p[0] - u[0] * L * 0.8, p[1] - u[1] * L * 0.8];
  }
  function unit(a, b) { var dx = b[0] - a[0], dy = b[1] - a[1], n = Math.hypot(dx, dy) || 1; return [dx / n, dy / n]; }
  function renderConnector(body, element) {
    var st = element.style || {}, k = element.content.connector, f = framePt(element);
    var stroke = { stroke: st.stroke || '#24528F', strokeDash: st.strokeDash, strokeOpacity: st.strokeOpacity };
    var w = st.strokeWidthPt > 0 ? st.strokeWidthPt : 1, opacity = typeof st.strokeOpacity === 'number' ? st.strokeOpacity : 1;
    body.classList.add('dm-workspace-el__body--drawn', 'dm-workspace-connector-body');
    var s = svg('svg', { 'class': 'dm-workspace-chart dm-workspace-connector', viewBox: '0 0 ' + fmt(f.w) + ' ' + fmt(f.h), preserveAspectRatio: 'none' });
    var p1 = [k.start.x * f.w, k.start.y * f.h], p2 = [k.end.x * f.w, k.end.y * f.h];
    var r = route(k.route, p1, k.start.exit, p2, k.end.exit), pts = r.points.map(function (p) { return p.slice(); });
    var heads = svg('g');
    if (st.arrowEnd === 'triangle') pts[pts.length - 1] = arrowHead(heads, p2, unit(pts[pts.length - 2], p2), w, stroke.stroke, opacity);
    if (st.arrowStart === 'triangle') pts[0] = arrowHead(heads, p1, unit(pts[1], p1), w, stroke.stroke, opacity);
    var pathD = function (q) {
      return 'M' + fmt(q[0][0]) + ' ' + fmt(q[0][1]) + (r.curve
        ? ' C' + q.slice(1).map(function (p) { return fmt(p[0]) + ' ' + fmt(p[1]); }).join(' ')
        : q.slice(1).map(function (p) { return ' L' + fmt(p[0]) + ' ' + fmt(p[1]); }).join(''));
    };
    var d = pathD(pts);   // trait arrêté à la base des pointes
    var hit = svg('path', { d: pathD(r.points), 'class': 'dm-workspace-connector__hit', fill: 'none' });   // zone de clic : tout le tracé, invisible
    var path = svg('path', { d: d, fill: 'none', 'stroke-linejoin': 'round', 'class': 'dm-workspace-connector__path' });
    applyStroke(path, stroke, w, true);
    s.appendChild(hit);
    s.appendChild(path);
    s.appendChild(heads);
    body.appendChild(s);
  }

  function renderImage(body, element) {
    var c = element.content || {};
    var st = element.style || {};
    if (c.src) {
      var img = el('img', 'dm-workspace-image');
      img.src = c.src;
      img.alt = c.alt || '';
      img.style.objectFit = st.objectFit || 'contain';
      img.draggable = false;
      if (st.crop) { renderCroppedImage(body, img, element); return; }
      body.appendChild(img);
      return;
    }
    var ph = el('div', 'dm-workspace-image-empty');
    ph.appendChild(icon('image'));
    ph.appendChild(el('span', null, c.alt ? c.alt : 'Image non fournie'));
    body.appendChild(ph);
  }
  // T05.24 : rognage non destructif (style.crop, image-crop.js). Sans rognage (ou rognage nul), rendu inchangé ci-dessus.
  // L'image entière est placée dans un clip à la place de la partie conservée ; « contain » et « cover » ont besoin du
  // rapport de l'image source : en attendant son chargement, la partie conservée remplit le cadre.
  function renderCroppedImage(body, img, element) {
    var IC = DM.workspace.imageCrop;
    if (!IC) throw new Error('image-crop.js non chargé : rognage impossible à afficher');
    if (!IC.cropOf(element)) { img.style.objectFit = IC.fitOf(element); body.appendChild(img); return; }
    var clip = el('div', 'dm-workspace-image-clip');
    img.classList.add('dm-workspace-image--cropped');
    img.style.objectFit = 'fill';   // l'image entière occupe exactement sa boîte calculée
    clip.appendChild(img);
    body.appendChild(clip);
    IC.placeCropped(clip, img, element, SLIDE_W, SLIDE_H);
    if (IC.fitOf(element) !== 'fill' && !IC.naturalAspect(element.content.src)) {
      var sw = SLIDE_W, sh = SLIDE_H;
      img.addEventListener('load', function () {
        IC.rememberNatural(element.content.src, img.naturalWidth, img.naturalHeight);
        IC.placeCropped(clip, img, element, sw, sh);
      });
    }
  }

  /* --- Graphique ---------------------------------------------------------------- */
  // TASK 07 (Agent 2) : moteur SVG des graphiques (dont camembert, anneau, nuage XY, combiné, axe secondaire,
  // étiquettes de données) — chart-render.js
  function renderChart(body, element, interactive) { DM.workspace.charts.render(body, element, interactive); }

  DM.workspace = DM.workspace || {};
  DM.workspace.render = Object.freeze({
    KIND_LABELS: KIND_LABELS,
    renderSlideContent: renderSlideContent,
    renderElement: renderElement,
    renderShape: renderShape,   // T05.23 : aperçus de la galerie des styles rapides, même dessin que la slide
    // T05.22 : géométries dessinées, texte d'une forme, connecteurs (ancrages, tracé, mise en cohérence d'une slide)
    OUTLINE_TYPES: Object.keys(OUTLINES),
    shapeTextZone: shapeTextZone,
    connectors: Object.freeze({
      anchor: anchor, nearestSite: nearestSite, route: route, place: placeConnector, endPoint: endPoint,
      normalizeSlide: normalizeSlide, framePt: framePt
    }),
    applyLayout: applyLayout,
    uprightIndicators: uprightIndicators,
    setSlideSize: setSlideSize,
    slideSize: slideSize,
    icon: icon
  });
})(window.DeckMaker = window.DeckMaker || {});
