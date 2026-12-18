/* =============================================================================
   Trame — PHASE 9 (P9-06, P9-07) : SIDEBAR DONNÉES DES GRAPHIQUES
   -----------------------------------------------------------------------------
   Publie : DeckMaker.panels.createChartDataPanel(container, props, host) → { update, destroy }
   Référence : docs/9 - PHASE 9.md, BUG FEATURES N°2 (page principale) ; POC « 11 - Trame PHASE 8 SIDE BARRE
   GRAPHIQUE.html », corrigé par le Markdown : aperçu SANS quadrillage, axes, légende ni titre, agrandi dans son
   cadre, aux VRAIES couleurs du graphique (même moteur de rendu que la slide, appliqué à une copie allégée).

   Même en-tête, mêmes étapes, mêmes compteurs et même légende des références que la sidebar des tableaux
   (classes dm-tdp-*, composants partagés DM.panels.dataSidebarShared). Le graphique n'est jamais modifié ici
   sans passer par l'hôte : séries ajoutées / retirées (props.onSeriesAdd / onSeriesRemove, mêmes opérations que
   le ruban), liaison vidée (host.ws().applyChartAutomation, une opération d'historique).

   P9-07 (BUG FEATURES N°9) : pages Catalogue et Dates reprises de la sidebar des tableaux (même balisage, même recherche
   partagée, mêmes choix rapides adaptés). Arbitrage du 12/11 : la PÉRIODE d'une série est enregistrée sur sa liaison
   (dateRule = début de l'historique, reference = fin fixe, absente = date du reporting : la profondeur suit le reporting) ;
   points mensuels (dernière observation de chaque mois de la période), relus à neuf du DataLoader à chaque opération.
   Part de camembert / anneau : règle de date d'une cellule de tableau (valeur brute à la date demandée).
   Valider = UNE opération d'historique (host.ws().applyChartAutomation) ; « Visualiser » = host.ws().previewChart, jamais écrit.

   host : { ws() → instance du Workspace, catalog(forcer), points(seriesId, relire), series(seriesId) → fiche | null }
   ========================================================================== */
(function (DM) {
  'use strict';

  var C = DM.contracts, U = DM.utils, TD = DM.tableData;
  if (!C || !U || !TD) throw new Error('[DeckMaker:chart-data-panel] contrats.js et table-data.js doivent être chargés avant.');

  var STEPS = [['grid', 'Grille'], ['catalog', 'Catalogue'], ['dates', 'Dates']];
  var PIE_TYPES = ['pie', 'doughnut'];
  var TYPE_LABELS = { line: 'Courbes', column: 'Colonnes', bar: 'Barres horizontales', area: 'Aires', pie: 'Secteurs',
    doughnut: 'Anneau', scatter: 'Nuage de points', combo: 'Graphique combiné', halfDoughnut: 'Demi-anneau' };
  // P9-07 : choix rapides des tableaux adaptés aux graphiques (profondeur de l'historique, jusqu'à la date de départ)
  var PERIOD_PRESETS = [
    ['1m', '1 mois', { kind: 'offset', n: 1, unit: 'months' }], ['3m', '3 mois', { kind: 'offset', n: 3, unit: 'months' }],
    ['6m', '6 mois', { kind: 'offset', n: 6, unit: 'months' }], ['1y', '1 an', { kind: 'offset', n: 1, unit: 'years' }],
    ['2y', '2 ans', { kind: 'offset', n: 2, unit: 'years' }], ['3y', '3 ans', { kind: 'offset', n: 3, unit: 'years' }],
    ['5y', '5 ans', { kind: 'offset', n: 5, unit: 'years' }], ['10y', '10 ans', { kind: 'offset', n: 10, unit: 'years' }],
    ['ytd', 'YTD', { kind: 'ytd' }], ['fixed', 'Date précise', { kind: 'fixed' }]
  ];
  var PERIOD_MODES = [['offset:months', 'mois'], ['offset:years', 'an(s)'], ['offset:days', 'jour(s)'], ['ytd', 'YTD · 31/12 N−1'], ['fixed', 'Date précise']];
  var CELL_MODES = [['report', 'Aujourd’hui (Paris)'], ['offset:days', 'jour(s) avant'], ['offset:months', 'mois avant'],
    ['offset:years', 'an(s) avant'], ['ytd', 'YTD · 31/12 N−1'], ['latest', 'Dernière disponible'], ['fixed', 'Date précise']];
  var MONTH_FMT = new Intl.DateTimeFormat('fr-FR', { month: 'short', year: '2-digit', timeZone: 'UTC' });
  var helpSerial = 0;

  function shared() { return DM.panels.dataSidebarShared; }
  function esc(v) { return U.escapeHtml(v); }
  function opt(value, label, current) { return '<option value="' + esc(value) + '"' + (value === current ? ' selected' : '') + '>' + esc(label) + '</option>'; }
  /** Période propre au contrat P9-07 (clés exactes ; reference conservée aussi pour une date de début fixe). */
  function cleanPeriod(rule) {
    var out = { kind: rule.kind };
    if (rule.kind === 'fixed') out.date = rule.date;
    if (rule.kind === 'offset') { out.n = rule.n; out.unit = rule.unit; }
    if (typeof rule.reference === 'string') out.reference = rule.reference;
    if (rule.end && rule.kind !== 'fixed') out.end = { kind: 'offset', n: rule.end.n, unit: rule.end.unit };   // P10-25 : fin relative
    return out;
  }
  function norm(s) { return shared().norm(s); }
  function plural(n, one, many) { return n + ' ' + (n > 1 ? many : one); }
  function pad2(n) { return (n < 10 ? '0' : '') + n; }
  function num(v) { return typeof v === 'number' && isFinite(v); }

  /** Libellé de catégorie de la mini-grille : date → « avr. 26 », sinon la catégorie telle quelle. */
  function categoryText(x, xKind) {
    if (xKind === 'date' && typeof x === 'string' && TD.parseDay(x.slice(0, 10))) return MONTH_FMT.format(new Date(x.slice(0, 10) + 'T12:00:00Z'));
    return x === null || x === undefined ? '—' : String(x);
  }
  function valueText(v) { return num(v) ? U.formatNumber(v, { kind: 'number', decimals: Math.min(6, Math.max(0, (String(v).split('.')[1] || '').length)) }) : '—'; }

  /* --- Modèle du graphique : séries (ou parts) et leurs liaisons ------------------------------------------- */
  function chartModel(el) {
    var content = el.content || {}, st = el.style || {}, styles = st.seriesStyles || {}, byId = {};
    (el.bindings || []).forEach(function (b) { byId[b.bindingId] = b; });
    var isPie = PIE_TYPES.indexOf(content.chartType) !== -1, items = [], cats = [], seen = {};
    if (isPie) {
      (content.slices || []).forEach(function (p, i) {
        var ps = (st.sliceStyles || {})[p.sliceKey] || {}, b = byId[p.bindingId] || null;
        items.push({ key: p.sliceKey, kind: 'slice', name: p.label || 'Part ' + (i + 1), color: ps.color || C.CHART_PALETTE[i % C.CHART_PALETTE.length] || C.CHART_OTHER_COLOR,
          type: content.chartType, axis: null, binding: b, xBinding: null, linked: !!(b && b.seriesId), values: [p.value] });
      });
      cats = ['Part'];
    } else {
      (content.series || []).forEach(function (s, i) {
        var ss = styles[s.seriesKey] || {}, b = byId[s.bindingId] || null, xb = s.xSource ? byId[s.xSource.bindingId] || null : null;
        var type = content.chartType === 'scatter' ? 'scatter' : (ss.chartType || content.chartType);
        var pts = Array.isArray(s.cachedPoints) ? s.cachedPoints : [];
        var color = ss.color || C.CHART_PALETTE[i] || C.CHART_OTHER_COLOR, name = s.label || 'Série ' + (i + 1);
        items.push({ key: s.seriesKey, kind: 'series', name: name, color: color,
          type: type, axis: type === 'scatter' ? null : ss.axis === 'secondary' ? 'droite' : 'gauche', binding: b, xBinding: xb, synthetic: s.synthetic, linked: !!(b && b.seriesId), points: pts });
        // nuage : la série X a sa propre liaison (reliable, déliable, comptée), comme dans l'ancien panneau
        if (s.xSource) items.push({ key: s.seriesKey + '|x', kind: 'xsource', parent: s.seriesKey, name: name + ' · X', color: color, type: 'scatter', axis: null,
          binding: xb, xBinding: null, linked: !!(xb && xb.seriesId), points: [] });
        if (content.chartType !== 'scatter') pts.forEach(function (p) { var k = JSON.stringify(p.x); if (!seen[k]) { seen[k] = true; cats.push(p.x); } });
      });
    }
    // D3 : axe de dates → union des dates dans l'ordre chronologique (présentation seulement ; catégories textuelles : ordre d'origine)
    if (!isPie && content.xKind === 'date' && cats.length && cats.every(function (c) { return typeof c === 'string' && TD.parseDay(c.slice(0, 10)); })) cats.sort();
    // Liaisons de données comptées : séries Y, sources X d'un nuage, parts (P9-06 arbitrage Q3 : parts reliées incluses)
    var bindings = [];
    items.forEach(function (x) { if (x.binding && !x.synthetic) bindings.push(x.binding); });   // P12-35 (C3) : un benchmark interne n'est ni relié, ni manuel
    var types = {};
    items.forEach(function (x) { types[x.type] = true; });
    var kind = content.chartType === 'doughnut' && st.pie && st.pie.arc === 'half' ? 'halfDoughnut'
      : !isPie && content.chartType !== 'scatter' && Object.keys(types).length > 1 ? 'combo' : content.chartType;
    return { el: el, isPie: isPie, items: items, cats: cats, bindings: bindings, kind: kind,
      byKey: items.reduce(function (o, x) { o[x.key] = x; return o; }, {}) };
  }

  /** Copie allégée pour l'aperçu : ni titre, ni légende, ni quadrillage, ni axes, ni étiquettes ; mêmes données et couleurs. */
  function previewElement(el, widthPx, heightPx) {
    var copy = U.clone(el), st = copy.style = copy.style || {}, size = DM.workspace.render && DM.workspace.render.slideSize ? DM.workspace.render.slideSize() : C.SLIDE;
    var w = 400, h = Math.max(40, Math.round(400 * heightPx / Math.max(1, widthPx)));
    copy.layout = Object.assign({}, copy.layout, { width: w / size.widthPt, height: h / size.heightPt, rotation: 0 });
    st.title = null; st.showTitle = false; delete st.description; st.showLegend = false; st.showGridlines = false; st.background = null; st.fontSizePt = 6;
    // PATCH 3 : fond blanc permanent (cadre CSS .dm-cdp-preview__plot) ; ni fond / opacité / contour de la Chart Area, ni ceux de la Plot Area
    delete st.backgroundOpacity; delete st.frameBorder; delete st.plotArea;
    ['axisX', 'axisY', 'axisY2'].forEach(function (k) { if (st[k]) st[k] = Object.assign({}, st[k], { show: false, title: null }); });
    st.dataLabels = Object.assign({}, st.dataLabels || {}, { show: false });
    Object.keys(st.seriesStyles || {}).forEach(function (k) { if (st.seriesStyles[k] && st.seriesStyles[k].dataLabels) st.seriesStyles[k].dataLabels = Object.assign({}, st.seriesStyles[k].dataLabels, { show: false }); });
    return copy;
  }

  /* ========================================================================================================= */
  function createChartDataPanel(container, props, host) {
    var root = document.createElement('div');
    root.className = 'dm-tdp dm-cdp';
    root.setAttribute('data-dm-tdp', '');
    root.setAttribute('data-context', 'chart');
    container.appendChild(root);
    var helpPrefix = 'cdp-help-' + (++helpSerial);
    var state = { props: props, elementId: null, step: 'grid', selected: null, search: '', foldOpen: false, notice: null, confirmUnlink: null,
      op: null,   // P9-07 : opération en cours (voir beginOp)
      catalog: { status: 'idle', data: null, error: null, universe: null, query: '', applied: '', timer: null, token: 0, searchToken: 0,
        limit: shared().MAX_RESULTS, regex: false, regexJob: null, matches: null, searching: false, searchError: null } };
    var destroyed = false, resizeObs = null, applying = false, nTimer = null;

    function ctx() { return state.props.context; }
    function actualElement() { var c = ctx(); return c && c.element && c.element.kind === 'chart' ? c.element : null; }
    function element() { var e = actualElement(), op = state.op; return e && op && op.batchDraft && op.batchDraft.elementId === e.elementId ? op.batchDraft : e; }
    function ws() { return host && typeof host.ws === 'function' ? host.ws() : null; }
    function seriesInfo(id) { return id && host && typeof host.series === 'function' ? host.series(id) : null; }
    function ops() { return DM.workspace && DM.workspace.ops07; }

    function help(key, label, text) {
      var id = helpPrefix + '-' + key;
      return '<span class="dm-tdp-help"><button type="button" data-help="' + key + '" aria-label="Aide : ' + esc(label) + '" aria-describedby="' + id + '" aria-expanded="false">?</button>' +
        '<span id="' + id + '" class="dm-tdp-help-text" role="tooltip" hidden>' + esc(text) + '</span></span>';
    }
    function showHelp(button, show) {
      var tip = button && root.querySelector('#' + CSS.escape(button.getAttribute('aria-describedby') || ''));
      if (!tip) return;
      button.setAttribute('aria-expanded', String(show)); tip.hidden = !show;
      if (show) {
        var box = button.getBoundingClientRect(), pane = root.getBoundingClientRect();
        tip.style.left = Math.max(pane.left + 8, Math.min(box.left, pane.right - tip.offsetWidth - 8)) + 'px';
        tip.style.top = (box.bottom + tip.offsetHeight + 8 < window.innerHeight ? box.bottom + 5 : box.top - tip.offsetHeight - 5) + 'px';
      }
    }
    function helpEvent(e) {
      var wrap = e.target.closest && e.target.closest('.dm-tdp-help');
      if (!wrap || (e.relatedTarget && wrap.contains(e.relatedTarget))) return;
      showHelp(wrap.querySelector('button'), e.type === 'focusin' || e.type === 'pointerover');
    }

    /** Couleurs des références : même attribution que la sidebar des tableaux (palette des liaisons). */
    function linkColors(m) {
      var ids = [];
      m.bindings.forEach(function (b) { if (b.seriesId && ids.indexOf(b.seriesId) === -1) ids.push(b.seriesId); });
      return shared().colorsFor(ids);
    }
    function sourceText(b) {
      if (!b || !b.seriesId) return null;
      var info = seriesInfo(b.seriesId), parts = String(b.seriesId).split('|');
      return info ? (info.ticker || parts[1]) + ' · ' + (info.field || parts[2]) : (parts[1] || b.seriesId) + (parts[2] ? ' · ' + parts[2] : '');
    }
    function typeText(t) { return (TYPE_LABELS[t] || 'Graphique').toLowerCase(); }

    /* --- Rendu ---------------------------------------------------------------------------------------------- */
    function render() {
      if (destroyed) return;
      var e = element();
      if (!e) { root.innerHTML = '<p class="dm-tdp-empty">Sélectionnez un graphique.</p>'; return; }
      var c = ctx(), m = chartModel(e);
      if (!m.byKey[state.selected]) state.selected = m.items.length ? m.items[0].key : null;
      var scroll = root.querySelector('.dm-tdp-body'), keep = scroll ? scroll.scrollTop : 0, sameStep = root.getAttribute('data-step') === state.step;
      root.setAttribute('data-step', state.step);
      var stepIdx = STEPS.map(function (s) { return s[0]; }).indexOf(state.step);
      var catsN = m.isPie ? m.items.length : m.cats.length;
      var sub = 'Slide ' + c.slideNumber + ' · Élément ' + c.elementNumber + ' · ' + (m.isPie ? plural(m.items.length, 'part', 'parts')
        : (m.kind === 'scatter' ? plural(pointsCount(m), 'point', 'points') : plural(catsN, 'catégorie', 'catégories')) + ' · ' + plural(m.items.length, 'série', 'séries'));
      var head = '<header class="dm-tdp-head"><div class="dm-tdp-head__row"><div class="dm-tdp-head__title">' +
        '<input class="dm-tdp-title" type="text" data-dm-ident="name" maxlength="' + C.LIMITS.nameMaxLength + '" aria-label="Nom du graphique" title="Nom du graphique (modifiable)" placeholder="Graphique sans nom" value="' + esc(e.name || '') + '">' +
        '<p class="dm-cdp-sub">' + esc(sub) + '</p></div>' +
        '<button type="button" class="dm-tdp-close" data-act="close">Fermer l’onglet</button></div>' +
        '<nav class="dm-tdp-nav" aria-label="Étapes"><ol class="dm-tdp-steps">' + STEPS.map(function (s, i) {
          return '<li><button type="button" class="dm-tdp-step' + (i === stepIdx ? ' is-on' : i < stepIdx ? ' is-done' : '') + '" data-step="' + s[0] + '"' +
            (i === stepIdx ? ' aria-current="step"' : '') + (reachable(i) ? '' : ' disabled') + '><span>' + (i + 1) + '</span>' + s[1] + '</button></li>';
        }).join('') + '</ol><div class="dm-tdp-arrows">' +
        '<button type="button" class="dm-tdp-arrow" data-act="prev" title="Étape précédente" aria-label="Étape précédente"' + (stepIdx === 0 ? ' disabled' : '') + '>‹</button>' +
        '<button type="button" class="dm-tdp-arrow" data-act="next" title="Étape suivante" aria-label="Étape suivante"' +
        ((state.step === 'grid' && state.op) || (state.step === 'catalog' && state.op && state.op.seriesId) ? '' : ' disabled') + '>›</button></div></nav></header>';
      var notice = state.notice ? '<div class="dm-tdp-notice dm-tdp-notice--' + state.notice.tone + '" role="status">' + esc(state.notice.text) + '</div>' : '';
      var body = state.step === 'grid' ? gridHtml(m) : state.step === 'catalog' ? catalogHtml() : datesHtml(m);
      var foot = state.step === 'grid' ? '' : state.step === 'catalog'
        ? '<footer class="dm-tdp-foot"><button type="button" class="dm-ui-btn" data-act="prev">‹ Grille</button><button type="button" class="dm-ui-btn dm-ui-btn--primary" data-act="next"' + (state.op && state.op.seriesId ? '' : ' disabled') + '>Choisir les dates ›</button></footer>'
        : '<footer class="dm-tdp-foot"><button type="button" class="dm-ui-btn" data-act="cancel">Annuler</button><button type="button" class="dm-ui-btn dm-ui-btn--primary" data-act="apply">Valider et revenir à la grille ✓</button></footer>';
      if (state.step === 'dates' && useNew()) foot = '<footer class="dm-tdp-foot dm-ds dm-ds--chart dm-ds-foot" data-ds-foot></footer>';
      else unmountDates();
      var focusKey = focusSelector(document.activeElement);
      root.innerHTML = head + '<div class="dm-tdp-body">' + notice + body + '</div>' + (state.step === 'catalog' && DM.catalogSeries ? '<div data-cs-tray-slot></div>' : '') + foot;
      var nb = root.querySelector('.dm-tdp-body');
      if (sameStep) nb.scrollTop = keep;
      var again = focusKey && root.querySelector(focusKey);   // le focus clavier survit au rendu (même commande, même champ)
      if (again && !again.disabled) again.focus({ preventScroll: true });
      if (state.step === 'grid') drawPreview(m);
      if (state.step === 'catalog') renderCatalogResults();
      if (state.step === 'catalog' && state.op && state.op.catalogBasket && state.catalog.universe !== syntheticUniverse) {
        var next = root.querySelector('.dm-tdp-foot [data-act=next]');
        if (next) next.textContent = 'Choisir les dates (' + state.op.catalogBasket.selected.size + ') ›';
      }

      syncEditor();
      if (state.step === 'dates' && state.op.kind === 'synthetic') mountSyntheticDates();
      else if (state.step === 'dates' && useNew()) mountDates();
      else if (state.step === 'dates') paintResults();
    }
    function reachable(i) {
      var op = state.op;
      return i === 0 || !!(op && (i === 1 ? op.kind === 'link' : (op.kind === 'dates' || op.kind === 'synthetic' || !!op.seriesId)));
    }
    function focusSelector(n) {
      if (!n || !root.contains(n) || n === root) return null;
      var attrs = ['data-act', 'data-input', 'data-row-n', 'data-row-mode', 'data-row-date', 'data-step', 'data-preset', 'data-universe', 'data-series', 'data-catalog-mode', 'data-catalog-path', 'data-cs-series', 'data-cs-toggle', 'data-cs-all', 'data-cs-remove', 'data-cs-action', 'data-dm-ident', 'data-pick'];
      for (var i = 0; i < attrs.length; i++) if (n.hasAttribute(attrs[i])) return '[' + attrs[i] + '="' + CSS.escape(n.getAttribute(attrs[i])) + '"]';
      return null;
    }

    /* --- Page 1 : page principale (POC « Grille » des graphiques) ------------------------------------------- */
    function gridHtml(m) {
      var linked = m.bindings.filter(function (b) { return b.seriesId; }).length, unlinked = m.bindings.length - linked, e = m.el;
      var addWhy = ops() ? ops().seriesAddReason(e) : 'Indisponible.';
      var html = '<div class="dm-tdp-counts"><span class="dm-tdp-badge dm-tdp-badge--on" data-count="linked">' + linked + ' reliée' + (linked > 1 ? 's' : '') + '</span>' +
        '<span class="dm-tdp-badge" data-count="unlinked">' + unlinked + ' non reliée' + (unlinked > 1 ? 's' : '') + '</span>' + syntheticBadge(m) +
        '<input class="dm-ui-input dm-tdp-gridsearch" type="search" data-input="series-search" placeholder="Série ou ticker…" aria-label="Rechercher une série ou un ticker" value="' + esc(state.search) + '"></div>';
      html += originHtml(e);
      html += '<div class="dm-cdp-title-row"><strong class="dm-cdp-section">' + (m.isPie ? 'Parts du graphique' : 'Séries du graphique') + '</strong>' +
        '<button type="button" class="dm-ui-btn dm-ui-btn--primary" data-act="add"' + (addWhy || typeof state.props.onSeriesAdd !== 'function' ? ' disabled title="' + esc(addWhy || 'Indisponible.') + '"' : '') + '>+ Ajouter une série</button></div>';
      html += '<div class="dm-cdp-preview"><div class="dm-cdp-preview__plot" data-preview aria-label="Aperçu du graphique"></div>' +
        '<div class="dm-cdp-preview__caption"><span>' + esc(TYPE_LABELS[m.kind] || 'Graphique') + ' · ' + esc(m.isPie ? plural(m.items.length, 'part', 'parts') : m.kind === 'scatter' ? plural(pointsCount(m), 'point', 'points') : plural(m.cats.length, 'catégorie', 'catégories')) + '</span>' +
        help('preview', 'Aperçu du graphique', 'Cliquez sur une barre, une courbe, un point ou une portion pour choisir sa série. Aperçu sans titre, légende, quadrillage ni axes ; le graphique de la slide est inchangé.') + '</div></div>';
      var colors = linkColors(m), refs = [];
      m.bindings.forEach(function (b) { if (b.seriesId && refs.indexOf(b.seriesId) === -1) refs.push(b.seriesId); });
      if (refs.length) html += '<div class="dm-tdp-legend" data-refs>' + refs.map(function (id) { var i = seriesInfo(id); return '<span><i style="background:' + colors[id] + '"></i>' + esc(i ? i.label : sourceText({ seriesId: id })) + '</span>'; }).join('') + '</div>';
      html += foldHtml(m) + '<div data-choices>' + choicesHtml(m) + '</div>' + activeHtml(m) + statusHtml();
      html += '<details class="dm-tdp-identity dm-cdp-desc"><summary>Description</summary>' +
        '<textarea class="dm-ui-input" data-dm-ident="description" rows="3" maxlength="' + 400 + '" aria-label="Description du graphique" placeholder="Description du graphique">' + esc(e.description || '') + '</textarea></details>';
      return html;
    }
    function pointsCount(m) { return m.items.reduce(function (n, x) { return n + (x.points ? x.points.length : 0); }, 0); }

    function foldHtml(m) {
      var head = '<button type="button" class="dm-cdp-fold__toggle" data-act="fold" aria-expanded="' + state.foldOpen + '"><span>Mini-grille des séries</span><span class="dm-cdp-fold__end">Afficher les valeurs <span class="dm-cdp-fold__chev" aria-hidden="true">⌄</span></span></button>';
      if (!state.foldOpen) return '<section class="dm-cdp-fold">' + head + '</section>';
      var xKind = m.el.content.xKind, cols;
      if (m.isPie) cols = ['Valeur'];
      else if (m.kind === 'scatter') cols = null;
      else cols = m.cats.map(function (x) { return categoryText(x, xKind); });
      var rows = m.items.filter(function (x) { return x.kind !== 'xsource'; }).map(function (x) {
        var cells;
        if (m.isPie) cells = [valueText(x.values[0])];
        else if (!cols) cells = x.points.map(function (p) { return valueText(p.x) + ' ; ' + valueText(p.y); });
        else {
          var byX = {};
          x.points.forEach(function (p) { var k = JSON.stringify(p.x); if (!(k in byX)) byX[k] = p.y; });
          cells = m.cats.map(function (c) { var k = JSON.stringify(c); return k in byX ? valueText(byX[k]) : '—'; });
        }
        return '<tr class="' + (x.key === state.selected ? 'is-current' : '') + '" data-pick="' + esc(x.key) + '"><td>● ' + esc(x.name) + '</td>' + cells.map(function (v) { return '<td>' + esc(v) + '</td>'; }).join('') + '</tr>';
      }).join('');
      var thead = '<tr><th>' + (m.isPie ? 'Part' : 'Série') + '</th>' + (cols ? cols.map(function (c) { return '<th>' + esc(c) + '</th>'; }).join('') : '<th>Points (X ; Y)</th>') + '</tr>';
      return '<section class="dm-cdp-fold is-open">' + head + '<div class="dm-cdp-fold__body"><table class="dm-cdp-values"><thead>' + thead + '</thead><tbody>' + rows + '</tbody></table></div></section>';
    }

    function choicesHtml(m) {
      var q = norm(state.search).trim(), shown = 0;
      var html = '<div class="dm-cdp-choices" role="list">' + m.items.map(function (x, i) {
        var src = sourceText(x.binding);
        if (q && norm([x.name, src].join(' ')).indexOf(q) === -1) return '';
        shown++;
        var meta = (x.synthetic ? 'Série synthétique · ' + DM.syntheticBenchmarks.rateText(x.synthetic) : x.linked ? src : 'Valeurs manuelles') + ' · ' + (x.kind === 'xsource' ? 'abscisses' : typeText(x.type)) + (x.axis ? ' · axe ' + x.axis : '');
        return '<button type="button" role="listitem" class="dm-cdp-choice' + (x.key === state.selected ? ' is-selected' : '') + '" data-pick="' + esc(x.key) + '" aria-pressed="' + (x.key === state.selected) + '">' +
          '<span class="dm-cdp-choice__mark' + (x.type === 'line' ? ' is-line' : '') + '" style="background:' + esc(x.color) + '"></span>' +
          '<span class="dm-cdp-choice__text"><strong>' + esc(x.name) + '</strong><span>' + esc(meta) + '</span></span>' +
          '<span class="dm-cdp-choice__num">' + pad2(i + 1) + ' ›</span></button>';
      }).join('') + '</div>';
      if (!shown) html = '<p class="dm-tdp-muted" role="status">Aucune série ne correspond à la recherche.</p>';
      return html;
    }

    function activeHtml(m) {
      var x = m.byKey[state.selected];
      if (!x) return '<section class="dm-tdp-selbox"><p class="dm-tdp-muted">Aucune série dans ce graphique.</p></section>';
      var b = x.binding, field = b && b.seriesId ? (seriesInfo(b.seriesId) || {}).field || String(b.seriesId).split('|')[2] : null;
      var removeWhy = x.kind === 'slice' ? 'Un camembert ou un anneau n’a pas de séries : retirez une part avec Modifier les données.'
        : x.kind === 'xsource' ? 'La série X d’un nuage se retire avec sa série.' : ops() ? ops().seriesRemoveReason(m.el, x.key) : 'Indisponible.';
      if (x.synthetic) return '<section class="dm-tdp-selbox"><strong>' + esc(x.name) + '</strong><p>Série synthétique · ' + esc(DM.syntheticBenchmarks.rateText(x.synthetic)) + ' · Ancre du ' + esc(TD.frDate(x.synthetic.anchor)) + '</p>' +
        synButton('syn-edit-chart', 'Modifier le benchmark du graphique') +
        '<button type="button" class="dm-ui-btn dm-ui-btn--ghost" data-act="remove"' + (removeWhy ? ' disabled' : '') + '>Supprimer</button></section>' + editorHtml();
      var linkedAny = x.linked;
      var html = '<section class="dm-tdp-selbox dm-cdp-active" aria-label="Série sélectionnée"><p class="dm-cdp-active__title"><strong>' + esc(x.name) + '</strong>' + (x.linked ? ' · ' + esc(sourceText(b)) : '') + '</p>' +
        '<p class="dm-cdp-active__source"><span class="dm-cdp-pill">' + (x.linked ? '● Donnée reliée' : '○ Valeurs manuelles') + '</span>' +
        esc([field, x.kind === 'slice' ? 'part' : x.kind === 'xsource' ? 'abscisses' : x.axis].filter(Boolean).join(' · ')) + '</p>';
      html += '<div class="dm-tdp-actions"><button type="button" class="dm-ui-btn dm-ui-btn--primary" data-act="link"' + (b ? '' : ' disabled') + '>' + (x.linked ? 'Relier / remplacer' : 'Relier une donnée') + '</button>' +
        '<button type="button" class="dm-ui-btn" data-act="dates"' + (x.linked ? '' : ' disabled') + '>Modifier uniquement les dates</button>' +
        '<button type="button" class="dm-ui-btn dm-ui-btn--ghost" data-act="ask-unlink"' + (linkedAny ? '' : ' disabled') + '>Délier</button>' +
        '<button type="button" class="dm-ui-btn dm-ui-btn--ghost dm-cdp-delete" data-act="remove"' + (removeWhy || typeof state.props.onSeriesRemove !== 'function' ? ' disabled title="' + esc(removeWhy || 'Indisponible.') + '"' : '') + '>Supprimer</button></div>';
      if (state.confirmUnlink === x.key && linkedAny) {
        html += '<div class="dm-tdp-confirm" role="alertdialog" aria-label="Confirmer"><p>Délier « ' + esc(x.name) + ' » ? Ses valeurs actuelles restent affichées, sans mise à jour.</p>' +
          '<button type="button" class="dm-ui-btn dm-ui-btn--danger" data-act="unlink">Délier</button><button type="button" class="dm-ui-btn" data-act="no-unlink">Annuler</button></div>';
      }
      return html + '</section>';
    }
    /** P6-22 conservé : statut du Repérage (global et par série reliée), même bloc que l'ancien panneau, affiché seulement
        Repérage ON (ctx.automationStatus fourni par le Workspace). Indicateur d'interface, lecture seule. */
    function statusHtml() {
      var st = ctx().automationStatus;
      if (!st || !Array.isArray(st.items)) return '';
      return '<section class="dm-panel-data__status" aria-label="Statut d’automatisation" data-dm-ui-only="">' +
        '<header class="dm-panel-status__head" data-dm-status="' + esc(st.status) + '"><i aria-hidden="true"></i><strong>Statut global : ' + esc(st.label) + '</strong>' +
        '<span>' + st.items.length + (st.items.length > 1 ? ' séries reliées' : ' série reliée') + '</span></header>' +
        '<ul class="dm-panel-status__list">' + st.items.map(function (it) {
          return '<li data-dm-status="' + esc(it.status) + '"><i aria-hidden="true"></i><div><strong>' + esc(it.label + ' · ' + it.statusLabel) + '</strong>' +
            '<span>' + esc('Demandée ' + TD.frDate(it.requested) + ' · observée ' + TD.frDate(it.observed) + (typeof it.gapDays === 'number' && it.gapDays > 0 ? ' · décalage ' + it.gapDays + ' j' : '')) + '</span>' +
            (it.message ? '<span class="dm-panel-status__msg">' + esc(it.message) + '</span>' : '') + '</div></li>';
        }).join('') + '</ul><p class="dm-panel-status__note">Indicateur d’interface uniquement · non exporté dans PowerPoint</p></section>';
    }

    /** Aperçu : moteur de rendu de la slide sur une copie allégée ; clic = série dont la couleur est celle de la forme. */
    function drawPreview(m) {
      var holder = root.querySelector('[data-preview]');
      if (!holder || !DM.workspace || !DM.workspace.charts) return;
      var w = holder.clientWidth || 360, h = holder.clientHeight || 170;
      holder.textContent = '';
      try { DM.workspace.charts.render(holder, previewElement(m.el, w, h)); }
      catch (err) { holder.innerHTML = '<p class="dm-tdp-muted">Aperçu indisponible.</p>'; }
      holder.setAttribute('data-preview-size', w + 'x' + h);
    }
    function pickFromPreview(target) {
      var m = chartModel(element()), shape = target.closest && target.closest('rect,path,circle,line,polyline,polygon');
      if (!shape) return;
      var fill = (shape.getAttribute('fill') || '').toUpperCase(), stroke = (shape.getAttribute('stroke') || '').toUpperCase();
      var hit = m.items.filter(function (x) { var c = String(x.color).toUpperCase(); if (x.kind === 'xsource') return false; return (fill && fill !== 'NONE' && c === fill) || (stroke && stroke !== 'NONE' && c === stroke); });
      if (hit.length === 1) select(hit[0].key);
    }
    function select(key) { modelEditor = null; state.selected = key; state.confirmUnlink = null; state.notice = null; render(); }

    /* --- Actions -------------------------------------------------------------------------------------------- */
    /* ======================================================================================================
       P9-07 — OPÉRATION « link » (Catalogue → Dates, série visée) ou « dates » (Dates seules, toutes les séries reliées du
       graphique). Brouillon jusqu'à la validation.
       ====================================================================================================== */
    function rowKeyOf(x) { return x.kind === 'xsource' ? x.parent : x.key; }
    /** Règle de départ d'une ligne : celle enregistrée ; sinon (liaison antérieure à P9-07) déduite des points actuels. */
    function draftOf(m, row, rep) {
      var b = row.binding, xb = row.xBinding;
      if (m.isPie) return { rule: b && b.seriesId && b.dateRule ? U.clone(b.dateRule) : { kind: 'report' }, legacy: false };
      var saved = (b && b.seriesId && b.dateRule) || (xb && xb.seriesId && xb.dateRule);
      if (saved) return { rule: U.clone(saved), legacy: false };
      var dates = (row.points || []).map(function (p) { return p && (typeof p.date === 'string' ? p.date : p.x); })
        .filter(function (d) { return typeof d === 'string' && TD.parseDay(d.slice(0, 10)); }).map(function (d) { return d.slice(0, 10); }).sort();
      var end = rep || dates[dates.length - 1];
      if (dates.length > 1 && TD.parseDay(end)) {
        var months = (Number(end.slice(0, 4)) - Number(dates[0].slice(0, 4))) * 12 + Number(end.slice(5, 7)) - Number(dates[0].slice(5, 7));
        if (months >= 1) return { rule: { kind: 'offset', n: months, unit: 'months' }, legacy: true };
      }
      return { rule: { kind: 'offset', n: 1, unit: 'years' }, legacy: true };
    }
    function beginOp(kind, targetKey) {
      var m = chartModel(element()), target = m.byKey[targetKey];
      endPreview();
      if (!target || !target.binding) { state.notice = { tone: 'warning', text: 'Sélectionnez une série du graphique.' }; return render(); }
      if (kind === 'dates' && !target.linked) { state.notice = { tone: 'warning', text: 'Série non reliée : reliez d’abord une donnée.' }; return render(); }
      var rep = TD.parisToday()   /* P11-08 : ancre Paris */, rows = [];
      // « Relier / remplacer » : la série visée seule (comme les cellules d'un tableau) ; « Modifier uniquement les dates » :
      // toutes les séries reliées, relues ensemble (actualisation du graphique, axe de dates cohérent)
      m.items.forEach(function (x) {
        var k = rowKeyOf(x);
        if ((kind === 'dates' ? x.linked : x.key === targetKey) && rows.indexOf(k) === -1) rows.push(k);
      });
      var drafts = {}, legacy = {}, saved = false;
      rows.forEach(function (k) {
        var x = m.byKey[k], d = draftOf(m, x, rep);
        drafts[k] = d.rule; legacy[k] = d.legacy;
        if ((x.binding && x.binding.seriesId && x.binding.dateRule) || (x.xBinding && x.xBinding.seriesId && x.xBinding.dateRule)) saved = true;
      });
      var refs = rows.map(function (k) { return drafts[k].kind === 'fixed' && m.isPie ? null : drafts[k].reference || null; });
      var common = refs.every(function (r) { return r === refs[0]; }) ? refs[0] : undefined;
      state.op = { kind: kind, target: targetKey, rows: rows, seriesId: null, drafts: drafts, legacy: legacy, pie: m.isPie, saved: saved,
        refMode: 'report', refDate: '', rules: savedRules(m, rows),   // D5 ; P11-08 : ancre = Paris, une ancienne référence propre n'est plus reprise (migration complète)
        confirmReplace: false, preview: false, results: {}, token: 0, error: null, read: {} };
      state.notice = null; state.confirmUnlink = null;
      state.step = kind === 'link' ? 'catalog' : 'dates';
      if (kind === 'link') loadCatalog(false);
      render();
      if (state.step === 'dates') recompute();
    }
    function dropOp() { endPreview(); state.op = null; }
    function goStep(step) {
      var op = state.op;
      if (step === state.step) return;
      if (step !== 'grid' && !op) return;
      if (step === 'catalog' && op.kind !== 'link') return;
      if (step === 'dates' && op.kind === 'link' && !prepareCatalogSources()) return;
      if (step === 'dates' && op.kind === 'link' && !op.seriesId) return;
      if (state.step === 'dates') endPreview();
      state.step = step;
      if (step === 'catalog') loadCatalog(false);
      render();
      if (step === 'dates') recompute();
    }
    function previous() {
      if (state.op && state.op.kind === 'synthetic' && !state.op.syntheticKey) return beginOp('link', state.selected);
      goStep(state.step === 'dates' ? (state.op.kind === 'link' ? 'catalog' : 'grid') : 'grid'); }
    function next() {
      if (state.step === 'grid' && state.op) goStep(state.op.kind === 'link' ? 'catalog' : 'dates');
      else if (state.step === 'catalog') goStep('dates');
    }

    /* --- Catalogue : même page que les tableaux (recherche et univers partagés) ------------------------------ */
    function loadCatalog(force) {
      var cat = state.catalog;
      if (!host || typeof host.catalog !== 'function') { cat.status = 'error'; cat.error = 'Catalogue indisponible.'; return; }
      if (cat.status === 'ready' && !force) return;
      cat.status = 'loading';
      var token = ++cat.token;
      Promise.resolve(host.catalog(!!force)).then(function (data) {
        if (destroyed || token !== cat.token) return;
        cat.status = 'ready'; cat.data = data; cat.error = null;
        if (state.op && state.op.catalogBasket) basketChanged();
        if (state.step === 'catalog') { render(); scheduleSearch(cat.query, true); }
      }, function (err) {
        if (destroyed || token !== cat.token) return;
        cat.status = 'error'; cat.error = (err && err.message) || 'erreur inconnue';
        if (state.step === 'catalog') render();
      });
    }
    function scheduleSearch(text, immediate) {
      var cat = state.catalog;
      cat.query = text;
      clearTimeout(cat.timer);
      if (cat.regexJob) cat.regexJob.cancel();
      cat.regexJob = null; cat.searching = false; cat.searchError = null;
      var token = ++cat.searchToken;
      var unis = root.querySelector('.dm-tdp-universes');
      if (unis) unis.classList.toggle('is-compact', !!cat.universe || !!text.trim());
      var run = function () {
        if (destroyed || token !== cat.searchToken) return;
        cat.applied = cat.query;
        cat.limit = shared().MAX_RESULTS;
        if (cat.regex && cat.applied.trim() && cat.data) {
          cat.searching = true; cat.matches = null;
          cat.regexJob = DM.catalog.searchRegex(cat.applied, cat.data.series, cat.data.universes);
          cat.regexJob.promise.then(function (result) {
            if (destroyed || token !== cat.searchToken || result.cancelled) return;
            cat.searching = false; cat.regexJob = null; cat.matches = result.matches || []; cat.searchError = result.error || null;
            if (state.step === 'catalog') renderCatalogResults();
          });
        }
        renderCatalogResults();
      };
      if (immediate) run(); else { cat.timer = setTimeout(run, shared().SEARCH_DELAY_MS); renderCatalogResults(); }
      var pending = root.querySelector('[data-tdp-pending]');
      if (pending) pending.hidden = immediate || cat.query === cat.applied;
    }
    function catalogBasket() {
      var op = state.op, CS = DM.catalogSeries;
      if (!op || op.kind !== 'link' || !CS) return null;
      if (!op.catalogBasket) {
        op.catalogBasket = CS.create(op.text || op.formulaSource ? 1 : Infinity);
        if (op.seriesId) CS.choose(op.catalogBasket, seriesInfo(op.seriesId), true);
      }
      if (state.catalog.data) CS.reconcile(op.catalogBasket, state.catalog.data);
      return op.catalogBasket;
    }
    function basketChanged() {
      var op = state.op, b = catalogBasket();
      if (!op || !b) return;
      var ids = Array.from(b.selected.keys());
      if (JSON.stringify(ids) === JSON.stringify(op.selectedIds || [])) return;
      op.selectedIds = ids; op.seriesId = ids[0] || null;
      op.confirmReplace = false; op.results = {}; op.error = null; op.dsState = null;
      op.sourceByCell = null;
      if (op.batchOriginal) { Object.assign(op, op.batchOriginal); delete op.batchDraft; delete op.batchOriginal; delete op.sourceByRow; }
    }
    function chooseSeries(id, checked) {
      var op = state.op, b = catalogBasket();
      if (!op || op.kind !== 'link') return;
      if (b) {
        var serie = (state.catalog.data.series || []).find(function (s) { return s.seriesId === id; });
        DM.catalogSeries.choose(b, serie, checked === undefined ? !b.selected.has(id) : checked);
        basketChanged();
      } else if (op.seriesId !== id) { op.seriesId = id; op.confirmReplace = false; op.results = {}; }
      render();
    }
    function catalogAction(e) {
      var b = catalogBasket();
      if (!b || !state.catalog.data) return false;
      var action = DM.catalogSeries.action(e, b, state.catalog.data, shared().catalogSearch(state.catalog) || []);
      if (!action) return false;
      if (action !== 'input') {
        if (action === 'more') state.catalog.limit += shared().MAX_RESULTS;
        basketChanged(); render();
      }
      return true;
    }

    var syntheticUniverse = 'trame-synthetic';
    var models = null, modelError = '', modelLoading = false, modelEditor = null;

    function loadModels() {
      if (modelLoading) return;
      modelLoading = true; modelError = '';
      host.syntheticCatalog().then(function (value) { models = value; }, function (err) {
        modelError = err.message || 'Catalogue interne indisponible.';
      }).finally(function () { modelLoading = false; if (!destroyed && state.step === 'catalog') render(); });
    }

    function syntheticCard() {
      if (!host.syntheticCatalog || !DM.syntheticBenchmarks.compatible(actualElement())) return '';
      return '<button type="button" class="dm-tdp-universe dm-tdp-universe--synthetic' +
        (state.catalog.universe === syntheticUniverse ? ' is-on' : '') + '" data-universe="' + syntheticUniverse +
        '" aria-pressed="' + (state.catalog.universe === syntheticUniverse) + '"><strong>Séries synthétiques</strong><span>Catalogue TRAME</span></button>';
    }

    function synButton(action, label, id) {
      return '<button type="button" class="dm-ui-btn dm-ui-btn--sm" data-act="' + action + '"' +
        (id ? ' data-model="' + esc(id) + '"' : '') + '>' + label + '</button>';
    }

    function editorHtml() {
      if (!modelEditor) return '';
      var m = modelEditor;
      return '<section class="dm-tdp-selbox" data-synthetic-editor><strong>' +
        (m.chart ? 'Modifier le benchmark du graphique' : m.id ? 'Modifier le modèle' : 'Créer un benchmark linéaire') +
        '</strong>' + (!m.chart && m.id ? '<p class="dm-tdp-muted">Les graphiques existants gardent leur copie du modèle.</p>' : '') +
        '<label class="dm-tdp-field">Nom de la série<input class="dm-ui-input" data-input="syn-name" maxlength="80" value="' + esc(m.name) + '"></label>' +
        '<label class="dm-tdp-field">Performance annuelle (%)<input class="dm-ui-input" data-input="syn-rate" inputmode="decimal" value="' + esc(m.rate) + '"></label>' +
        '<div class="dm-tdp-actions">' + [2, 4, 5, 10].map(function (r) { return synButton('syn-rate', r + ' %', r); }).join('') + '</div>' +
        '<label class="dm-tdp-field">Convention<select class="dm-ui-input" data-input="syn-method"><option value="linear">Linéaire simple</option><option value="compound"' +
        (m.method === 'compound' ? ' selected' : '') + '>Capitalisée</option></select></label>' +
        '<div data-syn-preview></div><p class="dm-tdp-muted" role="status" data-syn-result></p>' +
        '<div class="dm-tdp-actions">' + synButton('syn-save', m.chart ? 'Choisir les dates' : 'Enregistrer le modèle') + synButton('syn-cancel', 'Annuler') + '</div></section>';
    }

    function syncEditor() {
      var m = modelEditor, box = root.querySelector('[data-synthetic-editor]');
      if (!m || !box) return;
      m.name = box.querySelector('[data-input=syn-name]').value;
      m.rate = box.querySelector('[data-input=syn-rate]').value;
      m.method = box.querySelector('[data-input=syn-method]').value;
      var model = readModel(m), err = DM.syntheticBenchmarks.modelError(Object.assign({}, model, {
        id: model.id || 'preview', name: model.name || 'Aperçu'
      }));
      var preview = box.querySelector('[data-syn-preview]'), result = box.querySelector('[data-syn-result]'), values = [];
      preview.replaceChildren();
      box.querySelector('[data-act=syn-save]').disabled = !!err || !model.name || !!m.busy;
      box.querySelectorAll('[data-act=syn-rate]').forEach(function (b) {
        b.setAttribute('aria-pressed', String(Number(b.getAttribute('data-model')) === model.rate));
      });
      if (err) { result.textContent = m.error || err; return; }
      for (var n = 0; n <= 3; n++) {
        try { values.push(DM.syntheticBenchmarks.performance(model, n)); }
        catch (_) { break; }
      }
      var sample = U.createElement('chart');
      sample.layout.width = 0.44; sample.layout.height = 0.18;
      sample.style.showTitle = false; sample.style.showLegend = false;
      sample.style.axisY.format = { kind: 'percent', percentBasis: 'fraction', decimals: 2, currency: null };
      sample.content.xKind = 'category';
      sample.content.series[0].cachedPoints = values.map(function (v, i) { return {x: i + (i > 1 ? ' ans' : ' an'), y: v}; });
      DM.workspace.charts.render(preview, sample);
      result.textContent = m.error || values.map(function (v, i) {
        return i + (i > 1 ? ' ans : ' : ' an : ') + U.formatNumber(v, {kind:'percent', percentBasis:'fraction', decimals:4});
      }).join(' · ') + (values.length < 4 ? ' · Projection hors domaine au-delà.' : '');
    }

    function readModel(m) {
      var rate = String(m.rate).trim().replace(',', '.');
      return {id: m.id || null, type: 'annual-target', name: m.name.trim(),
        method: m.method, rate: /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(rate) ? Number(rate) : NaN};
    }

    function syntheticCatalogHtml() {
      var message = modelError ? esc(modelError) + synButton('syn-reload', 'Réessayer') : modelLoading ? 'Chargement des modèles…' : '';
      var search = state.catalog.query.trim().toLocaleLowerCase('fr');
      var rows = models ? models.models.filter(function (m) { return !search || m.name.toLocaleLowerCase('fr').includes(search); }) : [];
      var target = chartModel(actualElement()).byKey[state.op.target];
      return '<section class="dm-tdp-selbox"><strong>Séries synthétiques</strong> ' + synButton('syn-new', 'Créer un benchmark') +
        '<p class="dm-tdp-muted">' + message + '</p>' +
        rows.map(function (m) {
          return '<div class="dm-tdp-field"><strong>' + esc(m.name) + '</strong> · ' + esc(DM.syntheticBenchmarks.rateText(m)) + '<div class="dm-tdp-actions">' +
            synButton('syn-edit', 'Modifier', m.id) + synButton('syn-pick', 'Sélectionner', m.id) +
            (actualElement().content.series.length === 1 && target && !target.linked && !target.synthetic ?
              synButton('syn-replace', 'Remplacer la seule série manuelle', m.id) : '') + '</div></div>';
        }).join('') + '</section>' + editorHtml();
    }

    /** C3 : benchmarks internes comptés à part des séries reliées et des séries manuelles. */
    function syntheticBadge(m) {
      var n = m.items.filter(function (x) { return x.synthetic; }).length;
      return n ? '<span class="dm-tdp-badge" data-count="synthetic">' + n + ' synthétique' + (n > 1 ? 's' : '') + '</span>' : '';
    }

    /** C1 : origine commune affichée, ou comparaison à confirmer (série ajoutée ou changée après le benchmark). */
    function originHtml(e) {
      var B = DM.syntheticBenchmarks, series = e.content.series || [];
      if (!B || !series.some(function (s) { return s.synthetic; })) return '';
      var open = B.unconfirmed(e), origin = DM.workspace.charts.rebased(e.content, e.style).origin;
      return (origin ? '<p class="dm-tdp-muted" data-syn-origin>Origine commune : ' + esc(TD.frDate(origin)) + ' · recalage d’affichage, données conservées</p>' : '') +
        (open.length ? '<div class="dm-tdp-notice dm-tdp-notice--warning" role="status" data-syn-unconfirmed>Comparaison non alignée : nature à confirmer pour ' +
          esc(open.map(function (s) { return '« ' + s.label + ' »'; }).join(', ')) + '. ' + synButton('syn-align', 'Confirmer') + '</div>' : '');
    }

    /** Choix explicites de comparaison (C1) : une question par série en %, une pour les séries en niveaux. */
    function comparisonOf(e, edit) {
      var B = DM.syntheticBenchmarks, refs = B.sources(e), natures = {};
      var levels = refs.filter(function (s) { return !B.isPercent(e, s); });
      var based = e.style.rebase === true;
      refs.forEach(function (s) { if (s.percentNature) natures[s.seriesKey] = s.percentNature; });
      return { percents: refs.filter(function (s) { return B.isPercent(e, s); }), levels: levels, based: based, natures: natures,
        asks: based ? refs.length > 0 : levels.length > 0 && DM.workspace.charts.rebaseApplicable(e.content, e.style),
        mode: edit ? (based ? 'base100' : 'axis') : '' };
    }
    function comparisonHtml(c) {
      if (!c || !(c.percents.length || c.asks)) return '';
      var option = function (value, label, current) { return '<option value="' + value + '"' + (value === current ? ' selected' : '') + '>' + label + '</option>'; };
      return '<section class="dm-tdp-selbox" data-syn-comparison><strong>Comparaison à origine commune</strong>' +
        '<p class="dm-tdp-muted">Affichage et exports seulement : données, périodes et observations antérieures conservées.</p>' +
        c.percents.map(function (s) {
          return '<label class="dm-tdp-field">' + esc(s.label) + '<select class="dm-ui-input" data-input="syn-nature" data-series="' + esc(s.seriesKey) + '">' +
            option('', 'Choisir…', c.natures[s.seriesKey] || '') + option('cumulative', 'Performance cumulée : recaler à 0 %', c.natures[s.seriesKey]) +
            option('other', 'Autre pourcentage : ne pas recaler', c.natures[s.seriesKey]) + '</select></label>';
        }).join('') +
        (c.asks ? '<label class="dm-tdp-field">' + (c.based ? 'Graphique en base 100' : 'Séries en niveaux') + '<select class="dm-ui-input" data-input="syn-mode">' +
          option('', 'Choisir…', c.mode) + option('base100', 'Base 100 : toutes les séries à 100 au départ commun', c.mode) +
          (c.based ? '' : option('axis', 'Niveaux conservés, benchmark sur l’axe secondaire', c.mode)) + '</select></label>' : '') + '</section>';
    }

    /** Période commune des séries reliées (même règle et même fréquence), proposée au benchmark pour qu'il évolue avec elles. */
    function linkedPeriod(e) {
      var refs = DM.syntheticBenchmarks.sources(e), first = null;
      var same = refs.length && refs.every(function (s) {
        var b = (e.bindings || []).find(function (x) { return x.bindingId === s.bindingId; });
        if (!b || !b.seriesId || !b.dateRule || !b.frequency) return false;
        first = first || b;
        return JSON.stringify([b.dateRule, b.frequency]) === JSON.stringify([first.dateRule, first.frequency]);
      });
      return same ? first : null;
    }

    function startSynthetic(model, replace, seriesKey) {
      var e = actualElement(), prior = seriesKey && e.content.series.find(function (s) { return s.seriesKey === seriesKey; });
      var spec = prior ? DM.dateSelection.chartSpec(prior.synthetic.rule, prior.synthetic.frequency) :
        DM.dateSelection.chartSpec({kind:'offset', n:3, unit:'years'}, 'monthly');
      var starts = e.content.series.filter(function (s) { return !s.synthetic && s.cachedPoints.length; }).flatMap(function (s) {
        return s.cachedPoints.filter(function (p) { return typeof p.x === 'string' && Number.isFinite(p.y); }).map(function (p) { return p.x; });
      }).sort();
      var period = !prior && !replace && linkedPeriod(e);
      if (period) spec = DM.dateSelection.chartSpec(period.dateRule, period.frequency);
      else if (!prior && !replace && starts.length > 1 && starts[0] !== starts[starts.length - 1]) {
        spec.kind = 'fixed'; spec.preset = 'custom'; spec.fixedStart = starts[0]; spec.fixedEnd = starts[starts.length - 1];
      }
      modelEditor = null;
      state.op = { kind: 'synthetic', model: model, replace: replace, syntheticKey: seriesKey, syntheticSpec: spec,
        comparison: replace ? null : comparisonOf(e, !!prior), base: JSON.stringify(e), preview: false };
      state.step = 'dates';
      render();
    }

    function mountSyntheticDates() {
      var op = state.op, DS = DM.dateSelection, e = actualElement();
      unmountDates();
      dsComp = DM.tableDatesStep.create({
        chart: true, synthetic: true, body: root.querySelector('[data-ds-body]'), foot: root.querySelector('[data-ds-foot]'),
        cells: [{key:'synthetic', name:op.model.name + ' (synthétique)', seriesId:'trame-synthetic', color:'#8254de', spec:op.syntheticSpec}],
        saved: op.dsState || null, isPreview: function () { return !!op.preview; },
        readPoints: function () { return []; },
        evaluate: function (_, spec) {
          var bounds = DS.chartBounds(spec), cr = DS.chartRule(spec);
          var cfg = Object.assign({}, op.model, {rule:cr.rule, frequency:cr.frequency});
          try {
            if (op.comparison && op.comparison.asks && !op.comparison.mode) throw new Error(op.comparison.based ?
              'Confirmez le départ commun à 100 de toutes les séries.' : 'Choisissez comment comparer les séries en niveaux.');
            var next = DM.syntheticBenchmarks.configure(e, op.syntheticKey || (op.replace && state.selected), cfg, op.replace, ops().addSeries, null, syntheticChoices(op));
            var series = op.syntheticKey ? next.content.series.find(function (s) { return s.seriesKey === op.syntheticKey; }) :
              next.content.series[next.content.series.length - 1];
            var pts = series.cachedPoints.map(function (p) { return {date:p.x, value:p.y}; });
            return { a:bounds.a, b:bounds.b, value:pts.length, points:pts, raw:pts, notes:['Départ effectif : ' + TD.frDate(pts[0].date)],
              first:{observed:pts[0].date}, last:{observed:pts[pts.length - 1].date}, config:cfg, draft:next, errors:[] };
          } catch (err) {
            return {a:bounds.a, b:bounds.b, value:null, errors:[err.message], notes:[], raw:[], points:[]};
          }
        },
        onChange: function (rows) {
          op.result = rows[0] && rows[0].ev;
          op.dsState = dsComp ? dsComp.state : op.dsState;
          if (op.preview) previewSynthetic(true);
        }
      });
      op.dsState = dsComp.state;
    }

    function syntheticChoices(op) {
      return op.comparison ? { natures: op.comparison.natures, base100: op.comparison.mode === 'base100' } : null;
    }

    function previewSynthetic(on) {
      var op = state.op, w = ws();
      if (!w || !op) return;
      if (!on || !op.result || !op.result.draft) return endPreview();
      op.preview = true;
      w.previewChart(state.elementId, op.result.draft, onPreviewEnd);
      var toggle = root.querySelector('[data-act=preview]');
      if (toggle) toggle.setAttribute('aria-checked', 'true');
    }

    function syntheticAction(action, target, row) {
      var id = target.getAttribute('data-model'), model = models && models.models.find(function (m) { return m.id === id; });
      if (action === 'syn-reload') return loadModels();
      if (action === 'syn-new') { modelEditor = {name:'', rate:4, method:'linear'}; return render(); }
      if (action === 'syn-edit' && model) { modelEditor = U.clone(model); return render(); }
      if (action === 'syn-edit-chart' && row && row.synthetic) { modelEditor = Object.assign({}, row.synthetic, {chart:row.key}); return render(); }
      if (action === 'syn-align') {
        var bench = actualElement().content.series.find(function (s) { return s.synthetic; });
        return bench && startSynthetic(U.clone(bench.synthetic), false, bench.seriesKey);
      }
      if (action === 'syn-cancel') { modelEditor = null; return render(); }
      if (action === 'syn-rate') { root.querySelector('[data-input=syn-rate]').value = id; return syncEditor(); }
      if ((action === 'syn-pick' || action === 'syn-replace') && model) return startSynthetic(U.clone(model), action === 'syn-replace');
      if (action !== 'syn-save' || !modelEditor) return;
      var draft = modelEditor, value = readModel(draft);
      if (draft.chart) return startSynthetic(value, false, draft.chart);
      if (!models) return loadModels();
      draft.busy = true; syncEditor();
      host.saveSynthetic(value, models.revision).then(function (catalog) {
        models = catalog; if (modelEditor === draft) modelEditor = null;
      }, function (err) {
        draft.error = err.message || 'Échec de l’enregistrement.';
        loadModels();
      }).finally(function () { draft.busy = false; if (!destroyed) render(); });
    }

    function applySynthetic() {
      var op = state.op;
      if (!op.result || !op.result.config) return;
      endPreview();
      applying = true;
      var r = ws().applyChartAutomation({slideId:ctx().slideId, elementId:state.elementId, action:'synthetic',
        comparison:syntheticChoices(op), config:op.result.config, replace:op.replace, key:op.syntheticKey || (op.replace && state.selected), base:op.base});
      applying = false;
      if (!r.ok) {
        state.notice = {tone:'danger', text:r.error.message};
        return render();
      }
      state.op = null; state.step = 'grid';
      state.notice = {tone:'success', text:'Benchmark synthétique enregistré dans le graphique.'};
      render();
    }

    function catalogHtml() {
      var cat = state.catalog, S = shared(), N = DM.catalogNavigation;
      var html = '<div class="dm-catalog-search-row"><div class="dm-tdp-search"><input class="dm-ui-input" type="search" data-input="catalog-search" placeholder="Rechercher : nom, ticker, champ, univers…" aria-label="Rechercher une série" value="' + esc(cat.query) + '">' +
        '<span class="dm-tdp-pending" data-tdp-pending' + (cat.query === cat.applied ? ' hidden' : '') + '>…</span></div>' + (N ? N.switchHtml(cat) : '') + '</div>' +
        '<label class="dm-tdp-regex"><input type="checkbox" data-input="catalog-regex"' + (cat.regex ? ' checked' : '') + '> Regex <span class="dm-tdp-muted">(ex. ^WLSN)</span></label>';
      html += '<p class="dm-tdp-muted">Ajout groupé : anciennes séries conservées ; ' + C.LIMITS.chartMaxSeries + ' séries au plus dans le graphique.</p>';
      if (state.op && state.op.error) html += '<p class="dm-tdp-notice dm-tdp-notice--danger" role="alert">' + esc(state.op.error) + '</p>';
      if (cat.universe === syntheticUniverse) return html + '<div class="dm-tdp-universes is-compact">' + syntheticCard() + '</div>' + syntheticCatalogHtml();
      if (!cat.data) html += '<div class="dm-tdp-universes">' + syntheticCard() + '</div>';
      if ((cat.status === 'loading' || cat.status === 'idle') && !cat.data) return html + '<p class="dm-tdp-muted" role="status">Chargement du catalogue du DataLoader… (jusqu’à une vingtaine de secondes la première fois)</p>';
      if (cat.status === 'error') return html + '<div class="dm-tdp-notice dm-tdp-notice--danger" role="alert">Catalogue indisponible : ' + esc(cat.error) + ' <button type="button" class="dm-ui-btn dm-ui-btn--sm" data-act="retry">Réessayer</button></div>';
      html += '<div data-catalog-navigation></div>';
      var compact = !!cat.universe || !!cat.query.trim();
      html += '<div class="dm-tdp-universes' + (compact ? ' is-compact' : '') + '" role="list">' + S.catalogUniverses(cat.data).map(function (u) {
        var on = cat.universe === u.id;
        return '<button type="button" role="listitem" class="dm-tdp-universe' + (on ? ' is-on' : '') + '" data-universe="' + esc(u.id) + '" aria-pressed="' + on + '">' +
          '<strong>' + esc(u.label) + '</strong>' + (compact ? '' : '<span>' + (u.status === 'error' && !u.count ? 'Disponibilité inconnue' : u.count + ' séries') + (u.fields.length ? ' · ' + esc(u.fields.slice(0, 4).join(', ')) + (u.fields.length > 4 ? '…' : '') : '') + '</span>' +
          (u.end ? '<span>jusqu’au ' + esc(TD.frDate(String(u.end).slice(0, 10))) + '</span>' : '') + (u.description ? '<span>' + esc(u.description) + '</span>' : '') + S.refreshHtml(u.refreshed)) + '</button>';
      }).join('') + syntheticCard() + '</div><div data-tdp-results></div>';
      return html;
    }
    function renderCatalogResults() {
      var slot = root.querySelector('[data-tdp-results]');
      if (!slot) return;
      var cat = state.catalog, op = state.op, S = shared(), list = S.catalogSearch(cat);
      var N = DM.catalogNavigation, classified = N && N.enabled(cat), nav = root.querySelector('[data-catalog-navigation]');
      root.classList.toggle('dm-cnav-categories', !!(classified && N.mode(cat) === 'categories'));
      root.classList.toggle('dm-cnav-searching', !!(classified && cat.query.trim()));
      if (nav) nav.innerHTML = classified ? N.html(cat) : '';

      var basket = catalogBasket(), CS = DM.catalogSeries;
      var selectionHtml = basket ? CS.tray(basket) : '';
      if (basket) root.querySelectorAll('[data-act=next]').forEach(function (b) { b.disabled = !!CS.blockReason(basket) || !op.seriesId; });
      var traySlot = root.querySelector('[data-cs-tray-slot]');
      if (traySlot) { traySlot.innerHTML = selectionHtml; selectionHtml = ''; }
      if (cat.query !== cat.applied || cat.searching) { slot.innerHTML = selectionHtml + '<p class="dm-tdp-muted" role="status">Recherche en cours…</p>'; return; }
      if (cat.searchError) { slot.innerHTML = selectionHtml + '<p class="dm-tdp-notice dm-tdp-notice--danger" role="alert">' + esc(cat.searchError) + '</p>'; return; }
      var pending = root.querySelector('[data-tdp-pending]');
      if (pending) pending.hidden = cat.query === cat.applied;
      if (list === null) { slot.innerHTML = selectionHtml; return; }
      if (!list.length) { slot.innerHTML = selectionHtml + '<p class="dm-tdp-muted" role="status">Aucune série ne correspond' + (cat.applied ? ' à « ' + esc(cat.applied) + ' »' : '') + '.</p>'; return; }
      if (basket) { slot.innerHTML = CS.html(list, basket, cat.limit) + selectionHtml; CS.paint(slot); return; }
      var shown = list.slice(0, cat.limit), chosen = op && op.seriesId;
      slot.innerHTML = selectionHtml + '<p class="dm-tdp-muted" role="status">' + list.length + ' série(s)' + (list.length > shown.length ? ', ' + shown.length + ' affichées' : '') + '</p>' +
        '<div class="dm-tdp-results"><table><thead><tr><th>Ticker</th><th>Début</th><th>Fin</th><th>Fréquence</th></tr></thead><tbody>' +
        shown.map(function (s) {
          var md = s.metadata || {};
          return '<tr class="' + (s.seriesId === chosen ? 'is-chosen' : '') + '" data-series="' + esc(s.seriesId) + '" tabindex="0" aria-selected="' + (s.seriesId === chosen) + '" title="' + esc(s.universeId + ' · ' + s.field) + '">' +
            '<td><strong>' + esc(s.ticker) + '</strong><br><span>' + esc(s.description || s.label || 'Non renseignée') + '</span></td>' +
            '<td>' + esc(md.coverageStart ? TD.frDate(md.coverageStart) : '—') + '</td><td>' + esc(md.coverageEnd ? TD.frDate(md.coverageEnd) : '—') + '</td>' +
            '<td>' + esc(S.freqText(md.observationFrequency)) + S.refreshHtml(md.lastRefreshAt) + '</td></tr>';
        }).join('') + '</tbody></table></div>' +
        (list.length > shown.length ? '<button type="button" class="dm-ui-btn dm-ui-btn--sm" data-act="more">Afficher plus</button>' : '');
    }

    /* --- Dates : période des séries (ou date des parts), résultats et aperçu ----------------------------------- */
    function sourcesOf(k) {
      var op = state.op, x = chartModel(element()).byKey[k], link = op.kind === 'link';
      var y = link && op.sourceByRow && op.sourceByRow[k] ? op.sourceByRow[k] : link && op.target === k ? op.seriesId : (x.binding && x.binding.seriesId) || null;
      var xs = x.xBinding ? (link && op.target === k + '|x' ? op.seriesId : x.xBinding.seriesId || null) : null;
      return { y: y, x: xs, scatter: !!x.xBinding };
    }
    function prepareCatalogSources() {
      var op = state.op, basket = catalogBasket();
      if (basket && DM.catalogSeries.blockReason(basket)) { op.error = DM.catalogSeries.blockReason(basket); render(); return false; }
      if (!basket) return !!op.seriesId;
      basketChanged();
      var ids = Array.from(basket.selected.keys());
      if (ids.length < 2) return !!ids.length;
      if (op.batchDraft) return true;
      var base = actualElement(), draft = U.clone(base), additions = [], rows = [], sourceMap = {};
      var why = base.locked ? 'Graphique verrouillé.' : base.content.benchmark ? 'Le benchmark synthétique ne se modifie pas par insertion groupée.' : base.content.chartType === 'scatter' ? 'Un nuage exige un appariement X/Y explicite : utilisez le parcours individuel.' : null;
      if (!why && base.content.xKind !== 'date' && base.content.series.some(function (s) { return s.cachedPoints && s.cachedPoints.length; })) why = 'Abscisses catégorielles existantes : ajout groupé de séries datées incompatible, anciennes séries conservées.';
      for (var i = 0; !why && i < ids.length; i++) {
        var info = seriesInfo(ids[i]);
        var add = ops().addSeries(draft, { label: (info ? info.ticker + ' · ' + info.field + ' · ' + info.universeId : ids[i]) });
        if (!add.ok) { why = add.message; break; }
        draft = add.replace;
        var added = draft.content.series[draft.content.series.length - 1];
        rows.push(added.seriesKey); sourceMap[added.seriesKey] = ids[i];
        additions.push({ seriesKey: added.seriesKey, label: added.label, bindingId: added.bindingId });
      }
      if (why) { op.error = why + ' Insertion refusée intégralement.'; render(); return false; }
      op.batchOriginal = { target: op.target, rows: op.rows, drafts: op.drafts, legacy: op.legacy, rules: op.rules, saved: op.saved };
      op.catalogueBase = JSON.stringify(base); op.batchDraft = draft; op.insertions = additions;
      op.rows = rows; op.target = rows[0]; op.sourceByRow = sourceMap; op.drafts = {}; op.legacy = {}; op.saved = false;
      rows.forEach(function (k) { op.drafts[k] = { kind: 'offset', n: 1, unit: 'years' }; });
      op.rules = savedRules(chartModel(draft), rows); op.error = null;
      return true;
    }
    function effectiveRule(k) {
      var op = state.op, d = U.clone(op.drafts[k]);
      delete d.reference;   // P11-08 : plus de point d'ancrage propre ; une date fixe reste la règle « Date précise » (kind fixed)
      return d;
    }
    /** D4 : signature du contexte d'un calcul (date du reporting, liaisons et règles, séries et parts du graphique). */
    function contextSig() {
      var e = element(), c = ctx();
      if (!e) return null;
      return JSON.stringify([(c && c.reportingDate) || null, (e.bindings || []).map(function (b) { return [b.bindingId, b.seriesId, b.universeId, b.dateRule || null]; }),
        (e.content.series || []).map(function (s) { return s.seriesKey; }), (e.content.slices || []).map(function (p) { return p.sliceKey; })]);
    }
    /** D5 : règles de dates ENREGISTRÉES des lignes d'une opération (liaison Y, liaison X d'un nuage), base de son brouillon. */
    function savedRules(m, rows) {
      return JSON.stringify(rows.map(function (k) {
        var x = m.byKey[k];
        return x ? [x.binding ? [x.binding.bindingId, x.binding.dateRule || null] : null, x.xBinding ? [x.xBinding.bindingId, x.xBinding.dateRule || null] : null] : null;
      }));
    }
    function freqOf(id) { var i = seriesInfo(id); return i && i.metadata ? i.metadata.observationFrequency : null; }
    function readPoints(id) {
      var op = state.op, fresh = !op.read[id];
      op.read[id] = true;   // une lecture fraîche par série et par opération : données jamais plus anciennes que son début
      return Promise.resolve(host && typeof host.points === 'function' ? host.points(id, fresh) : Promise.reject(new Error('lecture indisponible')));
    }
    function recompute() {
      var op = state.op;
      if (!op || state.step !== 'dates') return;
      if (useNew()) return;   // P10-25 : lectures, jetons et résultats gérés par le composant commun
      var token = ++op.token, rep = TD.parisToday()   /* P11-08 : ancre Paris */;
      op.error = null;
      op.sig = contextSig();   // D4 : contexte de ce calcul
      // Présentation sans date du reporting : fin de période PROPOSÉE = dernière observation lue de la source (donnée réelle,
      // jamais la date du PC), affichée comme « Autre date de départ » fixe, avec un message explicite ; jamais quand une règle
      // est déjà enregistrée (une règle dynamique n'est jamais transformée en règle fixe sans action de l'utilisateur).
      if (!rep && op.refMode === 'report' && !op.autoRefTried && !op.saved) {
        var first = op.rows.map(sourcesOf).map(function (x) { return x.y || x.x; }).filter(Boolean)[0];
        if (first) {
          op.autoRefTried = true;
          op.rows.forEach(function (k) { op.results[k] = { pending: true }; });
          paintResults();
          readPoints(first).then(function (pts) {
            if (destroyed || state.op !== op || token !== op.token) return;
            var all = TD.normalizePoints(pts);
            if (all.length) { op.refMode = 'custom'; op.refDate = all[all.length - 1].date; op.autoRef = true; render(); }
            recompute();
          }, function (e) {
            if (destroyed || state.op !== op || token !== op.token) return;
            op.rows.forEach(function (k) { op.results[k] = { error: 'Échec de lecture DataLoader (' + String((e && e.message) || 'erreur') + ').' }; });
            paintResults();
          });
          return;
        }
      }
      op.rows.forEach(function (k) {
        var rule = effectiveRule(k), src = sourcesOf(k), done = function (res) {
          if (destroyed || state.op !== op || token !== op.token) return;   // réponse périmée : ignorée
          op.results[k] = res; paintResults();
          if (op.preview) pushPreview();
        }, fail = function (e) { done({ error: 'Échec de lecture DataLoader (' + String((e && e.message) || 'erreur').replace(/^\s*DataLoader\s*:?\s*/i, '') + ').' }); };
        op.results[k] = { pending: true };
        if (op.pie) {
          if (!src.y) return done({ error: 'Source non définie.' });
          var req = TD.requestedDate(rule, rep);
          if (req.error) return done({ error: req.error });
          readPoints(src.y).then(function (pts) {
            var res = TD.resolve(rule, pts, { reportingDate: rep, frequency: freqOf(src.y), flexible: true });
            if (res && res.confirmable && !res.error) {
              res.a = res.requested; res.b = res.requested;
              res.confirmations = [{ bound: 'Date demandée', requested: res.requested, observed: res.observed, gapDays: res.gapDays, threshold: res.threshold }];
            }
            done(res);
          }, fail);
          return;
        }
        var per = TD.chartPeriod(rule, rep);
        if (per.error) return done({ error: per.error });
        if (src.scatter) {   // nuage : X et Y sur la même période, points aux dates communes (comme la liaison historique)
          if (!src.y || !src.x) return done({ keep: true, start: per.start, end: per.end, message: 'Reliez aussi la série ' + (src.y ? 'X' : 'Y') + ' : points du nuage conservés.' });
          Promise.all([readPoints(src.y), readPoints(src.x)]).then(function (r) {
            done(scatterResult(src, rule, r));
          }, fail);
          return;
        }
        if (!src.y) return done({ error: 'Source non définie.' });
        readPoints(src.y).then(function (pts) {
          var w = TD.periodPoints(pts, per, { frequency: freqOf(src.y), flexible: true });
          if (w.error) return done(w);
          var row = { points: w.points.map(function (p) { return { x: p.date, y: p.value }; }), start: w.start, end: w.end, observed: w.observed, gapDays: w.gapDays, value: w.points.length, a: w.start, b: w.end, warning: w.confirmable ? undefined : w.warning };
          if (w.confirmable) row.confirmations = [{ bound: 'Fin', requested: w.end, observed: w.observed, gapDays: w.gapDays, threshold: w.threshold }];
          done(row);
        }, fail);
      });
      paintResults();
    }
    function resultText(k, res) {
      var op = state.op;
      if (!res || res.pending) return 'Lecture du DataLoader…';
      if (res.error) return '⚠ ' + res.error;
      if (res.keep) return res.message;
      if (op.pie) return '→ ' + TD.frDate(res.observed) + ' · ' + valueText(res.value) + (res.observed !== res.requested ? ' (demandée ' + TD.frDate(res.requested) + ', écart ' + res.gapDays + ' j)' : '') + (res.warning ? ' · ' + res.warning : '');
      return '→ ' + plural(res.points.length, 'point mensuel', 'points mensuels') + ' du ' + TD.frDate(res.start) + ' au ' + TD.frDate(res.end) +
        (res.observed && res.observed !== res.end ? ' (dernier le ' + TD.frDate(res.observed) + ')' : '') + (res.warning ? ' · ' + res.warning : '') +
        (op.legacy[k] ? ' · période déduite des points actuels' : '');
    }
    function paintResults() {
      var op = state.op;
      if (!op || state.step !== 'dates') return;
      if (useNew()) return;
      var applyButton = root.querySelector('[data-act=apply]');
      if (applyButton) applyButton.disabled = op.rows.some(function (k) { var r = op.results[k]; return !r || r.pending || r.error; }) || !!replaceCollision() && !op.confirmReplace;
      op.rows.forEach(function (k) {
        var slot = root.querySelector('[data-result="' + CSS.escape(k) + '"]'), res = op.results[k];
        if (!slot) return;
        slot.className = 'dm-tdp-date__res' + (res && res.error ? ' is-error' : res && (res.warning || res.keep) ? ' is-warning' : '');
        slot.textContent = resultText(k, res);
      });
    }
    /** Série visée déjà reliée à une AUTRE source : remplacement à confirmer (comme les cellules des tableaux). */
    function replaceCollision() {
      var op = state.op;
      if (!op || op.kind !== 'link' || !op.seriesId) return null;
      var x = chartModel(element()).byKey[op.target];
      return x && x.binding && x.binding.seriesId && x.binding.seriesId !== op.seriesId ? x : null;
    }
    function rowInner(m, k) {
      var op = state.op, d = op.drafts[k], x = m.byKey[k], src = sourcesOf(k), info = seriesInfo(src.y || src.x);
      var mode = d.kind === 'offset' ? 'offset:' + d.unit : d.kind, colors = linkColors(m);
      var color = colors[src.y] || colors[src.x] || shared().PALETTE[0];
      var modes = op.pie ? CELL_MODES : PERIOD_MODES;
      return '<span class="dm-tdp-date__name" title="' + esc(x.name) + '">' + esc(x.name) + '</span>' +
        '<input class="dm-ui-input dm-tdp-num" inputmode="numeric" data-row-n="' + esc(k) + '" aria-label="Nombre pour ' + esc(x.name) + '" placeholder="—" value="' + (d.kind === 'offset' ? esc(d.n) : '') + '"' + (d.kind === 'offset' ? '' : ' disabled') + '>' +
        '<select class="dm-ui-input" data-row-mode="' + esc(k) + '" aria-label="' + (op.pie ? 'Règle pour ' : 'Période pour ') + esc(x.name) + '">' + modes.map(function (o) { return opt(o[0], o[1], mode); }).join('') + '</select>' +
        (d.kind === 'fixed' ? '<input type="date" class="dm-ui-input dm-tdp-date__fixed" data-row-date="' + esc(k) + '" aria-label="' + (op.pie ? 'Date précise pour ' : 'Date de début pour ') + esc(x.name) + '" value="' + esc(d.date || '') + '">' : '') +
        '<span class="dm-tdp-date__info"><span class="dm-tdp-date__src"><i style="background:' + color + '"></i>' + esc(info ? info.ticker + ' · ' + info.field : sourceText({ seriesId: src.y || src.x }) || 'Source non définie') +
        (op.refMode === 'mixed' && d.reference ? ' · jusqu’au ' + esc(TD.frDate(d.reference)) : '') + '</span>' +
        '<span class="dm-tdp-date__res" data-result="' + esc(k) + '"></span></span>';
    }
    /* P10-25 : étape Dates des graphiques à SÉRIES refondue d'après le POC n°20 (composant commun DM.tableDatesStep en mode graphique, modèle DM.dateSelection).
       P12-23 : parts à une date et nuages X/Y utilisent aussi la présentation commune, avec leurs résolveurs existants. */
    // P12-23: same X/Y period and intersection, shared presentation only.
    function scatterResult(src, rule, r) {
      var per = TD.chartPeriod(rule, TD.parisToday());
      if (per.error) return { error: per.error };
      if (!src.y || !src.x) return { keep: true, start: per.start, end: per.end, value: 0, message: 'Reliez aussi la série ' + (src.y ? 'X' : 'Y') + ' : points du nuage conservés.' };
      var wy = TD.periodPoints(r[0], per, { frequency: freqOf(src.y), flexible: true }), wx = TD.periodPoints(r[1], per, { frequency: freqOf(src.x), flexible: true });
      if (wy.error || wx.error) return { error: (wy.error ? 'Y : ' + wy.error : '') + (wx.error ? (wy.error ? ' ' : '') + 'X : ' + wx.error : '') };
      var byDate = {};
      wx.points.forEach(function (p) { byDate[p.date] = p.value; });
      var pts = wy.points.filter(function (p) { return Object.prototype.hasOwnProperty.call(byDate, p.date); }).map(function (p) { return { x: byDate[p.date], y: p.value, date: p.date }; });
      if (!pts.length) return { error: 'Séries X et Y sans date commune du ' + TD.frDate(per.start) + ' au ' + TD.frDate(per.end) + '.' };
      // P10.5 D2 : la fraîcheur porte sur la dernière date COMMUNE réellement retenue (jamais sur chaque série seule) ;
      // seuils existants de chaque série (fréquence) appliqués à cette même date ; une seule confirmation pour l'anomalie.
      var lc = pts[pts.length - 1].date, gap = DM.dateSelection.diff(lc, per.end);
      var over = [freqOf(src.y), freqOf(src.x)].map(function (f) { return TD.tolerance(f); }).filter(function (t) { return gap > t; });
      var scatter = { points: pts, start: per.start, end: per.end, observed: lc, value: pts.length, a: per.start, b: per.end, warning: over.length ? undefined : (wy.warning || wx.warning) };
      if (over.length) scatter.confirmations = [{ bound: 'Date commune X/Y', requested: per.end, observed: lc, gapDays: gap, threshold: Math.min.apply(null, over) }];
      return scatter;
    }
    var dsComp = null;
    function useNew() {
      var op = state.op, e = element();
      return !!(op && e && DM.tableDatesStep && DM.dateSelection && DM.dateSelection.evaluateChart);
    }
    function unmountDates() { if (dsComp) { dsComp.destroy(); dsComp = null; } }
    function mountDates() {
      var op = state.op, special = op.pie || element().content.chartType === 'scatter', paired = {}, m = chartModel(element()), body = root.querySelector('[data-ds-body]'), foot = root.querySelector('[data-ds-foot]'), DSel = DM.dateSelection;
      if (!body || !foot) return;
      unmountDates();
      op.sig = contextSig();   // D4 : chaque montage relit les sources du contexte COURANT (résultats en attente jusqu'à la nouvelle lecture)
      var cells = op.rows.map(function (k) {
        var x = m.byKey[k], sid = sourcesOf(k).y || sourcesOf(k).x, info = seriesInfo(sid), b = x.binding && x.binding.seriesId ? x.binding : x.xBinding || x.binding;
        var saved = b && b.dateRule ? { rule: U.clone(b.dateRule), frequency: b.frequency || undefined } : null;   // remplacement de source : la période et la fréquence de la série sont conservées
        var spec = op.pie ? DSel.fromRules(saved ? saved.rule : op.drafts[k], null, false) : special ? DSel.chartSpec(saved ? saved.rule : op.drafts[k], saved && saved.frequency) : op.seriesSpecs && op.seriesSpecs[sid] || (saved ? DSel.chartSpec(saved.rule, saved.frequency) : DSel.defaultChartSpec());
        return { key: k, name: x.name, seriesId: sid, color: x.color, label: info ? info.ticker + ' · ' + info.field : String(sid || 'Source non définie'),
          frequency: freqOf(sid), equity: DSel.isEquity(info), spec: spec, initialSpec: DSel.clone(spec), keep: saved };
      });
      op.ds = op.ds || {};
      if (op.batchDraft && !op.dsState) {
        op.dsState = { common: U.clone(cells[0].spec), overrides: {}, scope: cells[0].key, inspect: cells[0].key, advanced: false, full: false, preview: false };
        cells.forEach(function (c) { op.dsState.overrides[c.key] = U.clone(c.spec); });
      }
      dsComp = DM.tableDatesStep.create({
        chart: !op.pie, singleDate: op.pie, legacyPeriod: special && !op.pie,
        evaluate: special ? function (c, spec, pts) {
          var unchanged = JSON.stringify(spec) === JSON.stringify(c.initialSpec);
          var rule = unchanged && c.keep ? c.keep.rule : op.pie ? DSel.toRules(spec).start : DSel.chartRule(spec).rule;
          var src = sourcesOf(c.key), res = op.pie ? TD.resolve(rule, pts, { reportingDate: TD.parisToday(), frequency: freqOf(src.y), flexible: true }) : scatterResult(src, rule, paired[c.key]);
          if (res.keep) res.value = (m.byKey[c.key].points || []).length;
          if (op.pie && res.confirmable && !res.error) res.confirmations = [{ bound: 'Date demandée', requested: res.requested, observed: res.observed, gapDays: res.gapDays, threshold: res.threshold }];
          var a = op.pie ? res.requested : res.start, b = op.pie ? res.requested : res.end;
          var displayPoints = (res.points || []).map(function (p) { return { date: p.date, value: p.y }; });
          function observation(p) { return p ? { observed: p.date, value: p.value } : null; }
          return { rule: rule, result: res, value: res.error ? null : res.value, errors: res.error ? [res.error] : [], notes: res.warning || res.message ? [res.warning || res.message] : [],
            confirmations: res.confirmations, a: a, b: b, first: op.pie ? res : observation(displayPoints[0]), last: op.pie ? res : observation(displayPoints[displayPoints.length - 1]), points: displayPoints, raw: res.error || res.keep ? [] : TD.normalizePoints(pts) };
        } : null, body: body, foot: foot, cells: cells, saved: op.dsState || null, isPreview: function () { return !!(state.op && state.op.preview); },
        readPoints: function (sid) {
          if (!special || op.pie) return readPoints(sid);
          var rows = op.rows.filter(function (key) { return (sourcesOf(key).y || sourcesOf(key).x) === sid; });
          return Promise.all(rows.map(function (key) {
            var src = sourcesOf(key);
            return Promise.all([src.y ? readPoints(src.y) : Promise.resolve([]), src.x ? readPoints(src.x) : Promise.resolve([])]).then(function (r) { paired[key] = r; return src.y ? r[0] : r[1]; });
          })).then(function (all) { return all[0] || []; });
        },   // 1re lecture d'une opération = fraîche (readPoints), remontages = même lecture
        onChange: function (list) {
          if (!state.op || state.op !== op) return;
          op.evals = op.evals || {}; op.specs = op.specs || {};
          list.forEach(function (it) {
            var ev = it.ev || { pending: true };
            op.evals[it.key] = ev; op.specs[it.key] = it.spec;
            if (op.batchDraft) { op.seriesSpecs = op.seriesSpecs || {}; op.seriesSpecs[sourcesOf(it.key).y] = U.clone(it.spec); }
            op.ds[it.key] = ev.pending ? null : { rule: ev.rule, frequency: ev.frequency };
            op.results[it.key] = ev.result || (ev.pending ? { pending: true } : ev.value === null || ev.value === undefined ? { error: (ev.errors && ev.errors[0]) || 'Série indisponible.' }
              : { points: ev.points.map(function (pt) { return { x: pt.date, y: pt.value }; }), start: ev.a, end: ev.b, observed: ev.last && ev.last.observed, confirmations: ev.confirmations, value: ev.value, a: ev.a, b: ev.b });
          });
          op.dsState = dsComp ? dsComp.state : op.dsState;
          if (op.preview) pushPreview();
        }
      });
      op.dsState = dsComp.state;
    }
    function datesHtml(m) {
      if (state.op.kind === 'synthetic') return '<p class="dm-tdp-muted">Série synthétique. La période des séries existantes reste inchangée.</p>' + comparisonHtml(state.op.comparison) + '<div class="dm-ds dm-ds--chart" data-ds-body></div>';
      if (useNew()) {
        var coll0 = replaceCollision();
        return (state.op.error ? '<div class="dm-tdp-notice dm-tdp-notice--danger" role="alert" data-ds-error>' + esc(state.op.error) + '</div>' : '') +
          (coll0 ? '<label class="dm-tdp-check dm-tdp-warn"><input type="checkbox" data-input="confirm-replace"' + (state.op.confirmReplace ? ' checked' : '') + '> Remplacer la source actuelle de la série</label>' : '') +
          '<div class="dm-ds dm-ds--chart' + (state.op.pie ? ' dm-ds--single' : '') + '" data-ds-body></div>';
      }
      var op = state.op, rep = TD.parisToday()   /* P11-08 : ancre Paris */, src = op.kind === 'link' ? seriesInfo(op.seriesId) : null, many = op.rows.length > 1;
      var html = '<p class="dm-tdp-summary"><strong>' + (many ? op.rows.length + (op.pie ? ' parts' : ' séries') : esc(m.byKey[op.rows[0]].name)) + '</strong> · ' +
        (op.kind === 'link' ? 'Source : ' + esc(src ? src.label : op.seriesId) + (many ? ' (' + esc(m.byKey[op.target].name) + ')' : '') : 'Sources existantes conservées') + '</p>';
      // P11-08 : point d'ancrage AUTOMATIQUE = date du jour à Paris, en lecture seule (plus de « date du reporting » ni d'« autre date de départ »)
      html += '<div class="dm-tdp-field"><div class="dm-tdp-help-row"><span class="dm-tdp-label">Référence</span>' +
        help('reference', 'Référence', 'Règles relatives calculées depuis la date du jour à Paris, à chaque actualisation ; jours calendaires, week-ends inclus. Sans observation ce jour-là : la précédente, dans la limite de son ancienneté. Jamais une observation postérieure. Pour une date figée, choisissez « Date précise ».') + '</div>' +
        '<span class="dm-tdp-report-fixed" data-report-fixed>' + esc(TD.anchorLabel ? TD.anchorLabel() : 'Aujourd’hui à Paris') + ' · ' + esc(TD.frDate(TD.parisToday())) + '</span></div>';
      var presets = op.pie ? shared().PRESETS : PERIOD_PRESETS;
      html += '<div class="dm-tdp-field"><div class="dm-tdp-help-row"><span class="dm-tdp-label">Choix rapide' + (many ? (op.pie ? ' · toutes les parts' : ' · toutes les séries') : '') + '</span>' +
        help('presets', 'Choix rapide', op.pie ? 'Applique une règle aux parts. YTD vise le 31 décembre précédent, sans calcul de performance. Les décalages conservent la fin du mois. Dernière disponible utilise la dernière observation sans inventer de valeur.'
          : 'Profondeur de l’historique, jusqu’à la date de départ. YTD : depuis le 31 décembre précédent. Points mensuels : dernière observation de chaque mois de la période, jamais une observation postérieure ni inventée.') + '</div><div class="dm-tdp-presets">' +
        presets.map(function (p) { return '<button type="button" class="dm-tdp-chip" data-preset="' + p[0] + '"' + (p[0] === 'latest' && op.refMode === 'mixed' ? ' disabled' : '') + '>' + p[1] + '</button>'; }).join('') + '</div></div>';
      if (op.error) html += '<div class="dm-tdp-notice dm-tdp-notice--danger" role="alert">' + esc(op.error) + '</div>';
      html += '<div class="dm-tdp-field"><div class="dm-tdp-help-row"><span class="dm-tdp-label">' + (op.pie ? (many ? 'Dates par part' : 'Date de la part') : (many ? 'Périodes par série' : 'Période de la série')) + '</span>' +
        help('rows', 'Période', op.pie ? 'Valeur brute du DataLoader à la date demandée. Sans observation ce jour-là : la précédente, dans la limite de son ancienneté ; jamais une observation future.'
          : 'Chaque série garde sa source. Toutes les séries reliées sont relues ensemble pour un axe de dates cohérent. Les erreurs restent visibles et doivent être résolues avant validation.') + '</div><div class="dm-tdp-dates" role="list">' +
        op.rows.map(function (k) { return '<div class="dm-tdp-date" role="listitem" data-row-key="' + esc(k) + '">' + rowInner(m, k) + '</div>'; }).join('') + '</div></div>';
      var coll = replaceCollision();
      if (coll) html += '<label class="dm-tdp-check dm-tdp-warn"><input type="checkbox" data-input="confirm-replace"' + (op.confirmReplace ? ' checked' : '') + '> Remplacer la source actuelle de « ' + esc(coll.name) + ' » (' + esc(sourceText(coll.binding)) + ')</label>';
      html += '<div class="dm-tdp-preview"><div class="dm-tdp-help-row"><strong>Visualiser sur la slide</strong>' + help('preview-slide', 'Visualiser sur la slide', 'ON : points provisoires dans le vrai graphique. OFF : état validé. Cet aperçu ne modifie pas le projet et disparaît à la fermeture ou au changement d’objet. Seule la validation enregistre une opération réversible.') + '</div>' +
        '<button type="button" class="dm-tdp-switch' + (op.preview ? ' is-on' : '') + '" role="switch" aria-checked="' + op.preview + '" aria-label="Visualiser sur la slide" data-act="preview"></button></div>';
      return html;
    }
    function renderRow(k) {
      var row = root.querySelector('[data-row-key="' + CSS.escape(k) + '"]');
      if (row) row.innerHTML = rowInner(chartModel(element()), k);
    }
    function applyPreset(id) {
      var op = state.op;
      if (!op) return;
      var p = (op.pie ? shared().PRESETS : PERIOD_PRESETS).filter(function (x) { return x[0] === id; })[0];
      if (!p) return;
      op.rows.forEach(function (k) {
        var ref = op.drafts[k].reference;   // D2 : la profondeur change, la date de fin de la ligne reste la sienne
        op.drafts[k] = p[2].kind === 'fixed' ? { kind: 'fixed', date: op.drafts[k].kind === 'fixed' ? op.drafts[k].date : '' } : U.clone(p[2]);
        if (typeof ref === 'string' && !(op.pie && op.drafts[k].kind === 'fixed')) op.drafts[k].reference = ref;
        op.legacy[k] = false;
      });
      render(); recompute();
    }
    function changeRow(k, type, value) {
      var op = state.op, d = op && op.drafts[k];
      if (!d) return;
      if (type === 'mode') {
        var parts = value.split(':');
        op.drafts[k] = parts[0] === 'offset' ? { kind: 'offset', n: d.kind === 'offset' ? d.n : 1, unit: parts[1] } : parts[0] === 'fixed' ? { kind: 'fixed', date: '' } : { kind: parts[0] };
        // D2 : unité, YTD ou date précise ne changent jamais la date de fin (une part de camembert n'a pas de fin avec fixed)
        if (typeof d.reference === 'string' && !(op.pie && parts[0] === 'fixed')) op.drafts[k].reference = d.reference;
        renderRow(k);
      } else if (type === 'n') d.n = TD.parseCount(value);
      else if (type === 'date') d.date = value;
      op.legacy[k] = false;
      recompute();
    }

    /* --- Aperçu « Visualiser » et validation -------------------------------------------------------------------- */
    function provisional() {
      var op = state.op, e = U.clone(element()), dated = false;
      op.rows.forEach(function (k) {
        var r = op.results[k];
        if (!r || r.pending || r.error || r.keep) return;
        var part = (e.content.slices || []).filter(function (x) { return x.sliceKey === k; })[0];
        var s = (e.content.series || []).filter(function (x) { return x.seriesKey === k; })[0];
        if (op.pie && part) part.value = r.value;
        else if (s) { s.cachedPoints = U.clone(r.points); if (e.content.chartType !== 'scatter') dated = true; }
      });
      if (dated && e.content.xKind !== 'date') {
        e.content.xKind = 'date';
        e.style.axisX = Object.assign({}, e.style.axisX || {}, { format: Object.assign({}, (e.style.axisX || {}).format || {}, { kind: 'date' }) });
      }
      return e;
    }
    function onPreviewEnd(reason) {
      var op = state.op;
      if (!op || reason === 'replaced') return;
      op.preview = false;
      var sw = root.querySelector('[data-act=preview]');
      if (sw) { sw.classList.remove('is-on'); sw.setAttribute('aria-checked', 'false'); }
    }
    function pushPreview() {
      var w = ws();
      if (w && typeof w.previewChart === 'function' && state.op) w.previewChart(state.elementId, provisional(), onPreviewEnd);
    }
    function endPreview() {
      var op = state.op, w = ws();
      if (!op || !op.preview) return;
      op.preview = false;
      if (w && typeof w.previewChart === 'function') w.previewChart(state.elementId, null);
    }
    function setPreview(on) {
      var op = state.op;
      if (!op) return;
      if (!on) endPreview(); else { op.preview = true; pushPreview(); }
      var sw = root.querySelector('[data-act=preview]');
      if (sw) { sw.classList.toggle('is-on', !!op.preview); sw.setAttribute('aria-checked', String(!!op.preview)); }
    }
    function apply(availabilityChecked) {
      var op = state.op, m = chartModel(element()), items = [];
      if (!op) return;
      if (op.catalogBasket && op.catalogBasket.selected.size && availabilityChecked !== true) {
        DM.catalogSeries.verify(op.catalogBasket, function () { return host.catalog(false); }).then(function (data) {
          if (destroyed || state.op !== op) return;
          state.catalog.data = data;
          var reason = DM.catalogSeries.blockReason(op.catalogBasket);
          if (reason) { op.error = reason; render(); return; }
          op.error = null; apply(true);
        }, function (err) { if (err && err.stale) return; if (!destroyed && state.op === op) { op.error = 'Disponibilité impossible à vérifier : insertion refusée.'; render(); } });
        return;
      }
      if (op.batchDraft && JSON.stringify(actualElement()) !== op.catalogueBase) { op.error = 'Le graphique a changé : insertion groupée refusée intégralement.'; return render(); }
      if (op.rules !== savedRules(m, op.rows)) {   // D5 : jamais de validation d'un brouillon bâti sur une règle remplacée (aucune opération)
        dropOp(); state.step = 'grid'; state.notice = { tone: 'warning', text: 'Les règles de dates enregistrées de ce graphique ont changé pendant la configuration : opération abandonnée, rien n’a été modifié. Rouvrez la page Dates pour partir du nouvel état.' };
        return render();
      }
      if (useNew() && replaceCollision() && !op.confirmReplace) { op.error = 'Confirmez le remplacement de la source de la série.'; return render(); }
      if (op.sig !== contextSig()) {   // D4 : jamais de validation d'un résultat calculé sur un autre contexte (aucune opération créée)
        if (useNew()) { op.sig = contextSig(); op.read = {}; }   // P10-25 : relecture FRAÎCHE au prochain montage
        recompute();
        op.error = 'Le contexte a changé pendant la configuration : données relues, vérifiez puis validez à nouveau.';
        return render();
      }
      for (var i = 0; i < op.rows.length; i++) {
        var r = op.results[op.rows[i]];
        if (!r || r.pending) return;
        if (r.error) { op.error = 'Validation impossible : ' + m.byKey[op.rows[i]].name + ' — ' + r.error; return render(); }
      }
      if (DM.tableDatesStep) {
        var gate = DM.tableDatesStep.confirmPartial(op, function () {
          var m2 = chartModel(element());
          return op.rows.map(function (k) {
            var src = sourcesOf(k);
            var x2 = m2.byKey[k], nv2 = op.ds && op.ds[k];
            return { key: k, name: x2.name, seriesId: JSON.stringify({ y: src.y || null, x: src.x || null }), spec: (op.specs || {})[k],
              kind: JSON.stringify([x2.binding ? x2.binding.bindingId : null, x2.xBinding ? x2.xBinding.bindingId : null, nv2 ? nv2.rule : effectiveRule(k),
                nv2 && nv2.frequency || null, src.y ? freqOf(src.y) : null, src.x ? freqOf(src.x) : null]),
              ev: (op.evals && op.evals[k]) || op.results[k] || {} };
          });
        });
        if (gate === 'wait') return;
        if (gate && gate.then) { gate.then(function (st) { if (st === 'stale') render(); else if (st === 'go') apply(); }); return; }
      }
      op.rows.forEach(function (k) {
        var nv = useNew() && op.ds && op.ds[k];   // P10-25 : règle et fréquence issues du composant (réglage NON modifié = règle enregistrée, fréquence inchangée)
        var x = m.byKey[k], r = op.results[k], rule = nv ? (op.pie ? TD.cleanRule(nv.rule) : cleanPeriod(nv.rule)) : op.pie ? TD.cleanRule(effectiveRule(k)) : cleanPeriod(effectiveRule(k));
        var sid = op.sourceByRow && op.sourceByRow[k] || op.seriesId;
        var newY = op.kind === 'link' && (op.sourceByRow ? !!op.sourceByRow[k] : op.target === k), newX = op.kind === 'link' && op.target === k + '|x', info = seriesInfo(sid);
        if (x.binding && (x.binding.seriesId || newY)) {
          var it = { bindingId: x.binding.bindingId, dateRule: rule };
          if (nv && nv.frequency) it.frequency = nv.frequency;
          if (newY) { it.seriesId = sid; it.universeId = info ? info.universeId : String(sid).split('|')[0]; }
          if (op.pie) { it.value = r.value; it.observation = { requested: r.requested, observed: r.observed }; }
          else if (!r.keep) it.points = r.points;
          items.push(it);
        }
        if (x.xBinding && (x.xBinding.seriesId || newX)) {
          var ix = { bindingId: x.xBinding.bindingId, dateRule: rule };
          if (newX) { ix.seriesId = op.seriesId; ix.universeId = info ? info.universeId : String(op.seriesId).split('|')[0]; }
          items.push(ix);
        }
      });
      var w = ws();
      endPreview();
      applying = true;
      var res = w && typeof w.applyChartAutomation === 'function'
        ? w.applyChartAutomation({ slideId: ctx().slideId, elementId: state.elementId, action: 'dates', items: items, confirmReplace: op.confirmReplace,
          insertions: op.batchDraft ? op.insertions : undefined, catalogueBase: op.batchDraft ? op.catalogueBase : undefined }) : null;
      applying = false;
      if (!res || res.ok === false) { op.error = (res && res.error && res.error.message) || 'Opération refusée : rien n’a été modifié.'; return render(); }
      var n = op.rows.length;
      state.op = null; state.step = 'grid';
      state.notice = { tone: 'success', text: (op.pie ? plural(n, 'part validée', 'parts validées') : plural(n, 'série validée', 'séries validées')) + ' : données relues du DataLoader, ' +
        (op.pie ? 'règles de date enregistrées' : 'période enregistrée') + ' (Ctrl+Z pour annuler).' };
      render();
    }
    function requestLink(x) { beginOp('link', x.key); }
    function unlink(x) {
      var w = ws(), ids = [x.binding].filter(function (b) { return b && b.seriesId; }).map(function (b) { return b.bindingId; });
      state.confirmUnlink = null;
      var r = w && typeof w.applyChartAutomation === 'function' ? w.applyChartAutomation({ slideId: ctx().slideId, elementId: state.elementId, action: 'unlink', bindingIds: ids }) : null;
      state.notice = r && r.ok !== false ? { tone: 'success', text: '« ' + x.name + ' » déliée : ses valeurs restent affichées, sans mise à jour (Ctrl+Z pour annuler).' }
        : { tone: 'danger', text: (r && r.error && r.error.message) || 'Opération refusée : rien n’a été modifié.' };
      render();
    }
    function seriesOp(res) {
      state.notice = res && res.ok === false ? { tone: 'danger', text: res.message || 'Modification refusée.' } : null;
      render();
    }

    /* --- Événements ----------------------------------------------------------------------------------------- */
    function onClick(e) {
      if (catalogAction(e)) return;
      var navigation = e.target.closest('[data-catalog-mode],[data-catalog-path]');
      if (navigation && root.contains(navigation) && DM.catalogNavigation) {
        if (navigation.hasAttribute('data-catalog-mode')) {
          DM.catalogNavigation.setMode(state.catalog, navigation.getAttribute('data-catalog-mode'));
          render();
        } else {
          DM.catalogNavigation.select(state.catalog, navigation.getAttribute('data-catalog-path'));
          render(); scheduleSearch('', true);
        }
        return;
      }

      var helpButton = e.target.closest('[data-help]');
      if (helpButton) { e.preventDefault(); showHelp(helpButton, true); return; }
      if (e.target.closest('[data-preview]')) { pickFromPreview(e.target); return; }
      var t = e.target.closest('[data-act],[data-pick],[data-step],[data-universe],[data-series],[data-preset]');
      if (!t || !root.contains(t) || t.disabled) return;
      if (t.hasAttribute('data-pick')) { select(t.getAttribute('data-pick')); return; }
      if (t.hasAttribute('data-step')) { goStep(t.getAttribute('data-step')); return; }
      if (t.hasAttribute('data-universe')) {
        var u = t.getAttribute('data-universe');
        if (u === syntheticUniverse) {
          state.catalog.universe = state.catalog.universe === u ? null : u;
          modelEditor = null;
          if (state.catalog.universe === u) loadModels();
          return render();
        }
        state.catalog.universe = state.catalog.universe === u ? null : u;
        state.catalog.limit = shared().MAX_RESULTS;
        render();
        return;
      }
      if (t.hasAttribute('data-series')) { chooseSeries(t.getAttribute('data-series')); return; }
      if (t.hasAttribute('data-preset')) { applyPreset(t.getAttribute('data-preset')); return; }
      var a = t.getAttribute('data-act'), m = chartModel(element()), x = m.byKey[state.selected];
      if (a && a.indexOf('syn-') === 0) return syntheticAction(a, t, x);
      if (state.op && state.op.kind === 'synthetic') {
        if (a === 'apply') return applySynthetic();
        if (a === 'preview') return previewSynthetic(!state.op.preview);
      }
      if (a === 'close') { modelEditor = null; dropOp(); if (typeof state.props.onClose === 'function') state.props.onClose(); }
      else if (a === 'prev') previous();
      else if (a === 'next') next();
      else if (a === 'dates' && x) beginOp('dates', x.key);
      else if (a === 'cancel') { dropOp(); state.step = 'grid'; state.notice = { tone: 'info', text: 'Configuration annulée : rien n’a été modifié.' }; render(); }
      else if (a === 'apply') apply();
      else if (a === 'preview') setPreview(!state.op.preview);
      else if (a === 'retry') { loadCatalog(true); render(); }
      else if (a === 'more') { state.catalog.limit += shared().MAX_RESULTS; renderCatalogResults(); }
      else if (a === 'fold') { state.foldOpen = !state.foldOpen; render(); }
      else if (a === 'add') seriesOp(state.props.onSeriesAdd());
      else if (a === 'remove' && x) seriesOp(state.props.onSeriesRemove(x.key));
      else if (a === 'link' && x) requestLink(x);
      else if (a === 'ask-unlink' && x) { state.confirmUnlink = x.key; render(); }
      else if (a === 'no-unlink') { state.confirmUnlink = null; render(); }
      else if (a === 'unlink' && x) unlink(x);
    }
    function onInput(e) {
      if (e.target.closest('[data-synthetic-editor]')) return syncEditor();
      if (e.target.matches('[data-input=catalog-search]') && state.catalog.universe === syntheticUniverse) {
        state.catalog.query = e.target.value;
        return render();
      }
      var kind = e.target.getAttribute('data-input');
      if (kind === 'catalog-search') { scheduleSearch(e.target.value, false); return; }
      if (e.target.hasAttribute('data-row-n')) {
        var k = e.target.getAttribute('data-row-n'), v = e.target.value;
        clearTimeout(nTimer);
        nTimer = setTimeout(function () { if (state.op) changeRow(k, 'n', v); }, 350);
        return;
      }
      if (kind !== 'series-search') return;
      state.search = e.target.value;
      var slot = root.querySelector('[data-choices]');
      if (slot) slot.innerHTML = choicesHtml(chartModel(element()));
    }
    function onChange(e) {
      if (e.target.closest('[data-synthetic-editor]')) return syncEditor();
      if (catalogAction(e)) return;
      var t = e.target, kind = t.getAttribute('data-input'), op = state.op;
      if (op && op.comparison && (kind === 'syn-nature' || kind === 'syn-mode')) {
        if (kind === 'syn-mode') op.comparison.mode = t.value;
        else if (t.value) op.comparison.natures[t.getAttribute('data-series')] = t.value;
        else delete op.comparison.natures[t.getAttribute('data-series')];
        return render();
      }
      if (kind === 'catalog-regex') { state.catalog.regex = t.checked; scheduleSearch(state.catalog.query, true); return; }
      if (op && !t.hasAttribute('data-dm-ident')) {
        if (t.hasAttribute('data-row-mode')) changeRow(t.getAttribute('data-row-mode'), 'mode', t.value);
        else if (t.hasAttribute('data-row-n')) { clearTimeout(nTimer); changeRow(t.getAttribute('data-row-n'), 'n', t.value); }
        else if (t.hasAttribute('data-row-date')) changeRow(t.getAttribute('data-row-date'), 'date', t.value);
        else if (kind === 'confirm-replace') { op.confirmReplace = t.checked; paintResults(); }
        return;
      }
      if (!t.hasAttribute('data-dm-ident')) return;   // nom (titre) et description : même circuit que la sidebar des tableaux
      var r = typeof state.props.onChange === 'function' ? state.props.onChange({ elementId: state.elementId, path: t.getAttribute('data-dm-ident'), value: t.value.trim() || null }) : null;
      if (r && r.ok === false) { state.notice = { tone: 'danger', text: r.error.message }; render(); }
    }
    function onKeydown(e) {
      if (e.key === 'Escape' && e.target.hasAttribute('data-help')) { e.preventDefault(); e.stopPropagation(); showHelp(e.target, false); return; }
      if (e.key === 'Enter' && e.target.getAttribute('data-input') === 'catalog-search') { e.preventDefault(); scheduleSearch(e.target.value, true); return; }
      if ((e.key === 'Enter' || e.key === ' ') && e.target.hasAttribute('data-series')) { e.preventDefault(); chooseSeries(e.target.getAttribute('data-series')); return; }
      // les touches de la sidebar ne doivent pas agir sur la slide (Suppr, flèches, Ctrl+Z…) ; Échap et Ctrl+S remontent
      if (e.key === 'Escape' || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's')) return;
      e.stopPropagation();
    }
    root.addEventListener('click', onClick);
    ['focusin', 'focusout', 'pointerover', 'pointerout'].forEach(function (name) { root.addEventListener(name, helpEvent); });
    root.addEventListener('input', onInput);
    root.addEventListener('change', onChange);
    root.addEventListener('keydown', onKeydown);
    if (typeof ResizeObserver === 'function') {   // largeur du panneau modifiée à la poignée : l'aperçu garde tout son cadre
      var lastW = 0;
      resizeObs = new ResizeObserver(function () {
        var holder = root.querySelector('[data-preview]'), e = element();
        if (!holder || !e || Math.abs(holder.clientWidth - lastW) < 2) return;
        lastW = holder.clientWidth;
        drawPreview(chartModel(e));
      });
      resizeObs.observe(root);
    }

    /* --- Cycle de vie --------------------------------------------------------------------------------------- */
    function update(next) {
      state.props = Object.assign({}, state.props, next || {});
      var e = element(), id = e ? e.elementId : null;
      if (state.op && state.op.batchDraft && !applying && JSON.stringify(actualElement()) !== state.op.catalogueBase) {
        dropOp(); state.step = 'grid'; state.notice = { tone: 'warning', text: 'Le graphique a changé : insertion groupée abandonnée, rien n’a été modifié.' };
      }
      if (id !== state.elementId) {   // autre graphique : tout état provisoire est abandonné
        dropOp(); modelEditor = null;
        state.elementId = id; state.step = 'grid'; state.selected = null; state.search = ''; state.notice = null; state.confirmUnlink = null;
      }
      var lt = ctx() && ctx().linkTarget;   // graphique inséré (Workspace) : Catalogue de sa première liaison, une seule fois
      if (lt && e && lt.elementId === id && lt.serial !== state.linkSerial) {
        state.linkSerial = lt.serial;
        var cible = chartModel(e).items.filter(function (x) { return x.binding && x.binding.bindingId === lt.bindingId; })[0];
        if (cible) { state.selected = cible.key; beginOp('link', cible.key); return; }
      }
      if (state.op && state.op.kind !== 'synthetic' && e && !applying) {   // séries disparues ou source changée ailleurs : l'opération n'est plus fiable
        var m = chartModel(e), op = state.op;
        if (!m.byKey[op.target] || op.rows.some(function (k) { return !m.byKey[k]; })) {
          dropOp(); state.step = 'grid'; state.notice = { tone: 'warning', text: 'Le graphique a changé : configuration abandonnée, rien n’a été modifié.' };
        }
      }
      // D5 : une règle de dates ENREGISTRÉE a changé (Ctrl+Z, autre action…) : le brouillon construit sur l'ancienne règle est
      // obsolète. Opération abandonnée, sans fusion ni écriture ; la règle récente est conservée.
      if (state.op && e && !applying && state.op.kind !== 'synthetic' && state.op.rules !== savedRules(chartModel(e), state.op.rows)) {
        dropOp(); state.step = 'grid'; state.notice = { tone: 'warning', text: 'Les règles de dates enregistrées de ce graphique ont changé pendant la configuration : opération abandonnée, rien n’a été modifié. Rouvrez la page Dates pour partir du nouvel état.' };
      }
      // D4 : contexte changé pendant la page Dates (reporting, liaison, règle, Ctrl+Z / Ctrl+Y…) : résultats périmés jetés, relecture
      if (state.op && e && !applying && state.step === 'dates' && state.op.sig && contextSig() !== state.op.sig) { state.op.results = {}; recompute(); }
      if (state.op && state.step !== 'grid') {   // pages Catalogue / Dates : la saisie en cours n'est pas interrompue
        if (!root.contains(document.activeElement)) render();
        return;
      }
      var focus = document.activeElement;
      if (focus && root.contains(focus) && focus.matches('input[type=text], input[type=search], textarea')) {   // saisie en cours : on ne la casse pas
        var holder = root.querySelector('[data-preview]');
        if (holder && e) drawPreview(chartModel(e));
        return;
      }
      render();
    }
    function destroy() {
      if (destroyed) return;
      dropOp();
      destroyed = true;
      clearTimeout(state.catalog.timer); clearTimeout(nTimer);
      if (state.catalog.regexJob) state.catalog.regexJob.cancel();
      if (resizeObs) resizeObs.disconnect();
      root.remove();
    }
    update(props);
    return { update: update, destroy: destroy };
  }

  DM.panels = DM.panels || {};
  DM.panels.createChartDataPanel = createChartDataPanel;
})(window.DeckMaker = window.DeckMaker || {});
