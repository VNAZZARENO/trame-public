/* =============================================================================
   DECK MAKER — LOT C — COMPOSANT « PANNEAU DONNÉES » (TASK 08)
   -----------------------------------------------------------------------------
   Fichier  : 03_PANNEAUX/data-panel.js
   Contrat  : 00_CONTRATS/UI_CONTRACTS.md (poc-1) § 4.4, § 9.1, § 9.2, § 9.4
   Publie   : DeckMaker.panels.createDataPanel(container, PanelProps) → PanelInstance
   Dépend   : contrats.js (DeckMaker.contracts, DeckMaker.utils)
              static/css/atelier/panels.css (styles dm-panel-*)

   Contenu de l'onglet « Données » du panneau droit du Workspace :
   bandeau d'identification (n° d'élément, type, description), liste défilante
   de TOUTES les liaisons de l'élément avec FRÉQUENCE MAJ / START / END,
   métadonnées détaillées et bouton « Remplacer » par liaison.

   Le composant :
   - ne lit jamais DeckMaker.demo, le DOM du Workspace ni localStorage ;
   - ne modifie jamais context.element (copie reçue de l'hôte) ;
   - ne navigue pas : « Remplacer » appelle props.onRequestBindingReplace(BindingContext).
     C'est l'HÔTE (Workspace) qui émet ensuite l'intention dm:binding:replace-request.
   ========================================================================== */
(function (DM) {
  'use strict';

  var C = DM.contracts;
  var U = DM.utils;
  if (!C || !U) {
    throw new Error('[DeckMaker:panels] contrats.js doit être chargé avant data-panel.js');
  }
  var M = C.MESSAGES;
  var MODULE = 'panels';
  /** Nombre de liaisons à partir duquel le champ de filtre est proposé. */
  var FILTER_THRESHOLD = 6;
  /** Repli quand l'hôte ne prend pas la demande en charge (UI_CONTRACTS § 8.3). */
  var REPLACE_FALLBACK = 'Choix Data — ' + M.connectionLater.toLowerCase() + '. Aucune liaison modifiée.';

  var KIND_LABELS = { chart: 'Graphique', table: 'Tableau', text: 'Texte', shape: 'Forme', image: 'Image' };
  var ROLE_LABELS = { series: 'Série de graphique', cell: 'Cellule de tableau' };
  var STATUS_TONES = { up_to_date: 'success', stale: 'warning', error: 'danger', unknown: 'neutral' };

  /* --- Icônes : SVG statiques (aucun contenu utilisateur) ------------------- */
  var ICONS = {
    chart: '<path d="M4 19.5h16"/><path d="M5 15.5l4-5 4 3 6-7.5"/>',
    table: '<rect x="3.5" y="4.5" width="17" height="15" rx="2"/><path d="M3.5 9.5h17M3.5 14.5h17M9.5 9.5v10"/>',
    text: '<path d="M5 6h14M12 6v13M9 19h6"/>',
    shape: '<rect x="4" y="4" width="9" height="9" rx="1.5"/><circle cx="15.5" cy="15.5" r="4.5"/>',
    image: '<rect x="3.5" y="5" width="17" height="14" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M5 17l4.5-4.5 3 3 2.5-2.5 4 4"/>',
    close: '<path d="M6 6l12 12M18 6L6 18"/>',
    swap: '<path d="M4.5 8.5h14l-3.5-3.5"/><path d="M19.5 15.5h-14l3.5 3.5"/>',
    link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    chevron: '<path d="M9 6l6 6-6 6"/>',
    search: '<circle cx="11" cy="11" r="6"/><path d="M20 20l-4.5-4.5"/>',
    info: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8h.01"/>',
    warning: '<path d="M12 4.5l8.5 15h-17z"/><path d="M12 10.5v4M12 17h.01"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
    clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    question: '<circle cx="12" cy="12" r="8.5"/><path d="M9.6 9.5a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .8-1 1.5v.4M12 16.8h.01"/>',
    database: '<ellipse cx="12" cy="6" rx="7" ry="2.5"/><path d="M5 6v12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5V6M5 12c0 1.4 3.1 2.5 7 2.5s7-1.1 7-2.5"/>',
    cursor: '<path d="M6 4l12 7-5.5 1.5L10 18z"/>'
  };
  var STATUS_ICONS = { up_to_date: 'check', stale: 'clock', error: 'warning', unknown: 'question' };

  /* --- Aides DOM --------------------------------------------------------------- */

  /**
   * Crée un élément. `attrs.text` → textContent (contenu utilisateur), `attrs.svg`
   * → icône statique de ICONS (jamais de contenu utilisateur en innerHTML).
   */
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

  function pad2(n) { return (n < 10 ? '0' : '') + n; }

  function normalizeText(s) {
    return String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  }

  function statusBadge(status) {
    var key = C.DATA_STATUSES.indexOf(status) !== -1 ? status : 'unknown';
    var tone = STATUS_TONES[key];
    var cls = 'dm-ui-badge dm-panel-status' + (tone === 'neutral' ? '' : ' dm-ui-badge--' + tone);
    return h('span', { className: cls, title: 'Statut de mise à jour (fictif)' },
      [icon(STATUS_ICONS[key], 'dm-panel-icon--xs'), U.formatDataStatus(key)]);
  }

  /** Format d'affichage d'une valeur selon l'unité de la série (affichage uniquement). */
  function formatForUnit(value, series) {
    var md = series.metadata || {};
    if (md.unit === 'percent') return U.formatNumber(value, { kind: 'percent', decimals: 2 });
    if (md.unit === 'bps') return U.formatNumber(value, { kind: 'bps', decimals: 0 });
    if (md.unit === 'amount' && md.currency) return U.formatNumber(value, { kind: 'currency', decimals: 0, currency: md.currency });
    return U.formatNumber(value, { kind: 'number', decimals: 2 });
  }

  /* --- Analyse d'une liaison ---------------------------------------------------- */

  /** Où la liaison est utilisée dans l'élément (affichage seulement : pas d'identification par index). */
  function describeUsage(element, binding) {
    var content = element.content || {};
    if (element.kind === 'chart' && Array.isArray(content.series)) {
      for (var i = 0; i < content.series.length; i++) {
        var s = content.series[i];
        var st = element.style && element.style.seriesStyles && element.style.seriesStyles[s.seriesKey];
        if (s.bindingId === binding.bindingId) {
          return { text: (content.chartType === 'scatter' ? 'Série Y de « ' : 'Série « ') + (s.label || s.seriesKey) + ' »', color: st ? st.color : null };
        }
        // TASK 07 : série X d'un nuage de points (poc-2, § 7.3)
        if (s.xSource && s.xSource.bindingId === binding.bindingId) {
          return { text: 'Série X de « ' + (s.label || s.seriesKey) + ' »' + (s.xSource.label ? ' (' + s.xSource.label + ')' : ''), color: st ? st.color : null };
        }
      }
    }
    // TASK 07 : part d'un camembert ou d'un anneau (poc-2, § 7.2) — dernière valeur de la série reliée
    if (element.kind === 'chart' && Array.isArray(content.slices)) {
      for (var p = 0; p < content.slices.length; p++) {
        var sl = content.slices[p];
        if (sl.bindingId === binding.bindingId) {
          var ss = element.style && element.style.sliceStyles && element.style.sliceStyles[sl.sliceKey];
          return { text: 'Part « ' + (sl.label || sl.sliceKey) + ' » (dernière valeur)', color: ss ? ss.color : null };
        }
      }
    }
    if (element.kind === 'table' && Array.isArray(content.rows) && Array.isArray(content.columns)) {
      for (var r = 0; r < content.rows.length; r++) {
        var row = content.rows[r];
        for (var c = 0; c < content.columns.length; c++) {
          var col = content.columns[c];
          var cell = row.cells && row.cells[col.columnKey];
          if (cell && cell.bindingId === binding.bindingId) {
            return { text: 'Ligne ' + (r + 1) + ' · colonne « ' + (col.header || col.columnKey) + ' »', color: null };
          }
        }
      }
    }
    return { text: ROLE_LABELS[binding.role] || 'Composante', color: null };
  }

  function analyseBinding(ctx, binding) {
    if (!binding.seriesId) return { state: 'unassigned', series: null, universe: null };
    var series = ctx.seriesById ? ctx.seriesById[binding.seriesId] : null;
    if (!series) return { state: 'missing', series: null, universe: null };
    var universe = ctx.universesById ? ctx.universesById[binding.universeId] || null : null;
    var status = series.metadata && series.metadata.dataStatus;
    return { state: status === 'up_to_date' ? 'ok' : 'alert', series: series, universe: universe };
  }

  function bindingSearchText(ctx, binding) {
    var a = analyseBinding(ctx, binding);
    var parts = [binding.label, binding.bindingId, binding.universeId, binding.seriesId];
    if (a.series) parts.push(a.series.ticker, a.series.label);
    return normalizeText(parts.join(' '));
  }

  /* =============================================================================
     FABRIQUE
     ========================================================================== */

  /**
   * @param {HTMLElement} container  Conteneur fourni par l'hôte (le composant y occupe 100 %).
   * @param {PanelProps}  props      { context, chrome, onClose, onRequestBindingReplace } — § 9.2
   * @returns {{update:function(Object):void, destroy:function():void}}
   */
  function createDataPanel(container, props) {
    if (!container || container.nodeType !== 1) {
      throw new Error('[DeckMaker:panels] createDataPanel : conteneur DOM invalide.');
    }

    var state = {
      props: {
        context: null,
        chrome: 'none',
        onClose: null,
        onRequestBindingReplace: null,
        onChange: null,   // facultatif : nom et description d'un tableau (ctx.identityEdit), même circuit que Personnaliser
        // T05.27, facultatifs : séries d'un graphique. onSeriesAdd() / onSeriesRemove(seriesKey) → { ok, message? } ;
        // l'hôte applique ops07.addSeries / removeSeries (une série reliée est refusée, avec le motif affiché ici).
        onSeriesAdd: null,
        onSeriesRemove: null
      },
      elementId: null,       // élément actuellement affiché (détection du changement de cible)
      filter: '',
      expanded: {},          // bindingId → true (détails dépliés)
      notice: null,          // { bindingId, tone, text } retour local d'une action
      destroyed: false
    };
    mergeProps(props);

    /* --- Structure persistante (créée une fois, jamais reconstruite) -------- */
    var root = h('section', {
      className: 'dm-panel-root dm-panel-data',
      'aria-label': 'Panneau Données',
      'data-dm-panel': 'data'
    });
    var topbar = h('div', { className: 'dm-panel-topbar' }, [
      h('span', { className: 'dm-panel-topbar__title' }, [icon('database'), 'Données']),
      h('button', {
        type: 'button', className: 'dm-ui-btn dm-ui-btn--ghost dm-ui-btn--icon dm-ui-btn--sm dm-panel-topbar__close',
        'data-dm-action': 'close', 'aria-label': 'Fermer le panneau', title: 'Fermer le panneau (Échap)'
      }, icon('close'))
    ]);
    var live = h('p', { className: 'dm-ui-sr-only', 'aria-live': 'polite' });
    var identSlot = h('div', { className: 'dm-panel-data__ident' });
    // P6-22 : statut d'automatisation d'un graphique (fourni par le Workspace en Repérage ON) — indicateur d'interface
    var statusSlot = h('section', { className: 'dm-panel-data__status', 'aria-label': 'Statut d\'automatisation', 'data-dm-ui-only': '' });
    var toolbar = h('div', { className: 'dm-panel-data__toolbar' });
    var summary = h('div', { className: 'dm-panel-data-summary' });
    var filterInput = h('input', {
      type: 'search', className: 'dm-ui-input dm-panel-filter__input',
      placeholder: 'Filtrer : nom, ticker, univers…', 'aria-label': 'Filtrer les liaisons', autocomplete: 'off',
      'data-dm-role': 'filter'
    });
    var filterCount = h('span', { className: 'dm-panel-filter__count', 'aria-live': 'polite' });
    var filterRow = h('div', { className: 'dm-panel-filter' }, [
      icon('search', 'dm-panel-filter__icon'), filterInput, filterCount
    ]);
    append(toolbar, [summary, filterRow]);
    var scroller = h('div', { className: 'dm-panel-scroll dm-ui-scroll', tabindex: '-1' });
    var footnote = h('p', { className: 'dm-panel-footnote' }, [
      icon('info', 'dm-panel-icon--xs'), 'Métadonnées lues dans le DataLoader ; une liaison non reliée garde les valeurs du fichier d\'origine.'
    ]);
    append(root, [topbar, live, identSlot, statusSlot, toolbar, scroller, footnote]);
    container.appendChild(root);

    /* --- Écouteurs (délégation, protégés par try/catch — § 11.3 r. 4) ------- */
    var onClick = guard(function (ev) {
      var target = ev.target.closest('[data-dm-action]');
      if (!target || !root.contains(target)) return;
      var action = target.getAttribute('data-dm-action');
      if (action === 'close') requestClose();
      else if (action === 'replace') requestReplace(target.getAttribute('data-dm-binding-id'));
      else if (action === 'toggle-details') toggleDetails(target.getAttribute('data-dm-binding-id'));
      else if (action === 'toggle-all') toggleAll();
      else if (action === 'clear-filter') { setFilter(''); filterInput.focus(); }
      else if (action === 'add-series') requestSeries(null, null);
      else if (action === 'remove-series') requestSeries(target.getAttribute('data-dm-series-key'), target.getAttribute('data-dm-binding-id'));
    });
    var onInput = guard(function (ev) {
      if (ev.target === filterInput) setFilter(filterInput.value);
    });
    var onKeydown = guard(function (ev) {
      if (ev.key !== 'Escape') return;
      if (ev.target === filterInput && filterInput.value) {
        setFilter('');
        ev.stopPropagation();
        return;
      }
      if (typeof state.props.onClose === 'function') {
        ev.stopPropagation();
        requestClose();
      }
    });
    root.addEventListener('click', onClick);
    root.addEventListener('input', onInput);
    root.addEventListener('keydown', onKeydown);

    render();

    /* --- API publique ----------------------------------------------------------- */
    return {
      /** Fusionne partialProps avec les props courantes et re-rend (sans recréer le composant). */
      update: function (partialProps) {
        if (state.destroyed) {
          if (window.console) window.console.warn('[DeckMaker:panels] update() appelé après destroy() — ignoré.');
          return;
        }
        try {
          mergeProps(partialProps);
          render();
        } catch (e) {
          fatal(e);
        }
      },
      /** Retire le DOM et les écouteurs. */
      destroy: function () {
        if (state.destroyed) return;
        state.destroyed = true;
        root.removeEventListener('click', onClick);
        root.removeEventListener('input', onInput);
        root.removeEventListener('keydown', onKeydown);
        if (root.parentNode) root.parentNode.removeChild(root);
      }
    };

    /* --- Logique ------------------------------------------------------------------ */

    function mergeProps(partial) {
      if (!partial || typeof partial !== 'object') return;
      Object.keys(partial).forEach(function (k) {
        if (Object.prototype.hasOwnProperty.call(state.props, k)) state.props[k] = partial[k];
      });
      if (state.props.chrome !== 'standalone') state.props.chrome = 'none';
    }

    function guard(fn) {
      return function (ev) {
        try { fn(ev); } catch (e) { fatal(e); }
      };
    }

    function fatal(e) {
      U.reportError(MODULE, { code: C.ERROR_CODES.UNKNOWN, message: M.unexpectedError, details: { component: 'data-panel', error: String(e && e.message || e) } });
      state.notice = { bindingId: null, tone: 'danger', text: M.unexpectedError };
      try { renderList(); } catch (ignored) { /* déjà journalisé */ }
    }

    function requestClose() {
      if (typeof state.props.onClose === 'function') state.props.onClose();
    }

    function currentContext() {
      var ctx = state.props.context;
      return ctx && ctx.element ? ctx : null;
    }

    function render() {
      var ctx = currentContext();
      topbar.hidden = state.props.chrome !== 'standalone';
      var newId = ctx ? ctx.element.elementId : null;
      var changedTarget = newId !== state.elementId;
      if (changedTarget) {
        state.elementId = newId;
        state.filter = '';
        filterInput.value = '';
        state.expanded = {};
        state.notice = null;
        live.textContent = ctx
          ? 'Données de l\'élément ' + (ctx.element.name || KIND_LABELS[ctx.element.kind] || '') + ' affichées.'
          : 'Aucun élément sélectionné.';
      }
      root.setAttribute('data-dm-element-id', newId || '');
      renderIdent(ctx);
      renderAutomationStatus(ctx);
      renderToolbar(ctx);
      var keepScroll = changedTarget ? 0 : scroller.scrollTop;
      renderList();
      scroller.scrollTop = keepScroll;
    }

    /** P6-22 : statut global du graphique puis une ligne par série (ou part) reliée : statut, dates et raison. */
    function renderAutomationStatus(ctx) {
      var st = ctx && ctx.automationStatus;
      statusSlot.textContent = '';
      statusSlot.hidden = !st;
      if (!st) return;
      function fr(v) { return typeof v === 'string' && v.length >= 10 ? v.slice(8, 10) + '/' + v.slice(5, 7) + '/' + v.slice(0, 4) : '—'; }
      append(statusSlot, [
        h('header', { className: 'dm-panel-status__head', 'data-dm-status': st.status }, [
          h('i', { 'aria-hidden': 'true' }), h('strong', {}, 'Statut global : ' + st.label),
          h('span', {}, st.items.length + (st.items.length > 1 ? ' séries reliées' : ' série reliée'))
        ]),
        h('ul', { className: 'dm-panel-status__list' }, st.items.map(function (it) {
          return h('li', { 'data-dm-status': it.status }, [
            h('i', { 'aria-hidden': 'true' }),
            h('div', {}, [
              h('strong', {}, it.label + ' · ' + it.statusLabel),
              h('span', {}, 'Demandée ' + fr(it.requested) + ' · observée ' + fr(it.observed) + (typeof it.gapDays === 'number' && it.gapDays > 0 ? ' · décalage ' + it.gapDays + ' j' : '')),
              it.message ? h('span', { className: 'dm-panel-status__msg' }, it.message) : null
            ])
          ]);
        })),
        h('p', { className: 'dm-panel-status__note' }, 'Indicateur d\'interface uniquement · non exporté dans PowerPoint')
      ]);
    }

    function renderIdent(ctx) {
      identSlot.textContent = '';
      if (!ctx) return;
      var el = ctx.element;
      var kindLabel = KIND_LABELS[el.kind] || el.kind;
      var desc = el.description
        ? h('p', { className: 'dm-panel-ident__desc', text: el.description })
        : h('p', { className: 'dm-panel-ident__desc dm-panel-ident__desc--missing' }, 'Description : ' + M.missingValue);
      append(identSlot, h('header', { className: 'dm-panel-ident' }, [
        h('div', { className: 'dm-panel-ident__top' }, [
          h('span', { className: 'dm-panel-kind dm-panel-kind--' + el.kind }, [icon(el.kind), kindLabel]),
          h('span', { className: 'dm-panel-ident__pos' }, [
            'Slide ' + ctx.slideNumber,
            h('span', { className: 'dm-panel-sep', 'aria-hidden': 'true', text: '·' }),
            'Élément modifiable n° ' + ctx.elementNumber
          ])
        ]),
        ctx.identityEdit && !ctx.readOnly ? identityFields(el, kindLabel) : h('h2', { className: 'dm-panel-ident__name', title: el.name || '', text: el.name || (kindLabel + ' sans nom') }),
        ctx.identityEdit && !ctx.readOnly ? null : desc,
        h('p', { className: 'dm-panel-ident__id' }, [
          h('span', { className: 'dm-panel-ident__id-label', text: 'ID' }),
          h('code', { className: 'dm-panel-code', text: el.elementId }),
          ctx.readOnly ? h('span', { className: 'dm-ui-badge dm-ui-badge--unavailable', text: 'Lecture seule' }) : null
        ])
      ]));
    }

    /* Facultatif (hôte : ctx.identityEdit, tableaux) : nom et description modifiables ici, le panneau Données étant le
       seul panneau de l'élément. Même circuit que le panneau Personnaliser : props.onChange({ elementId, path, value }). */
    function identityFields(el, kindLabel) {
      var error = h('p', { className: 'dm-panel-ident__error', role: 'alert', hidden: true });
      var field = function (path, label, value, max, multiline) {
        var input = h(multiline ? 'textarea' : 'input', {
          className: 'dm-ui-input dm-panel-ident__input' + (multiline ? ' dm-panel-ident__input--desc' : ''),
          'aria-label': label, placeholder: path === 'name' ? kindLabel + ' sans nom' : 'Description (facultative)',
          maxlength: String(max), 'data-dm-ident': path
        });
        if (multiline) input.rows = 2; else input.type = 'text';
        input.value = value || '';
        input.addEventListener('change', function () {
          var v = input.value.trim();
          var res = typeof state.props.onChange === 'function' ? state.props.onChange({ elementId: el.elementId, path: path, value: v || null }) : null;
          error.hidden = !(res && res.ok === false);
          error.textContent = res && res.ok === false && res.error ? res.error.message : '';
        });
        return input;
      };
      return h('div', { className: 'dm-panel-ident__edit' }, [
        field('name', 'Nom de l\'élément', el.name, C.LIMITS.nameMaxLength, false),
        field('description', 'Description', el.description, 400, true),
        error
      ]);
    }

    function renderToolbar(ctx) {
      summary.textContent = '';
      var bindings = ctx ? ctx.element.bindings || [] : [];
      toolbar.hidden = !ctx || bindings.length === 0;
      if (toolbar.hidden) return;
      var linked = 0, unassigned = 0, alerts = 0;
      bindings.forEach(function (b) {
        var a = analyseBinding(ctx, b);
        if (a.state === 'unassigned') unassigned += 1; else linked += 1;
        if (a.state !== 'ok') alerts += 1;
      });
      var allOpen = bindings.every(function (b) { return state.expanded[b.bindingId]; });
      append(summary, [
        h('p', { className: 'dm-panel-data-summary__stats' }, [
          h('strong', { text: String(bindings.length) }),
          bindings.length > 1 ? ' données utilisées' : ' donnée utilisée',
          h('span', { className: 'dm-panel-sep', 'aria-hidden': 'true', text: '·' }),
          linked + (linked > 1 ? ' reliées' : ' reliée'),
          unassigned ? h('span', { className: 'dm-panel-data-summary__flag dm-panel-data-summary__flag--warning' },
            [h('span', { className: 'dm-panel-sep', 'aria-hidden': 'true', text: '·' }), unassigned + ' à définir']) : null,
          alerts ? h('span', { className: 'dm-panel-data-summary__flag dm-panel-data-summary__flag--alert', title: 'Liaisons non reliées, séries introuvables ou statut différent de « À jour »' },
            [h('span', { className: 'dm-panel-sep', 'aria-hidden': 'true', text: '·' }), alerts + (alerts > 1 ? ' alertes' : ' alerte')]) : null
        ]),
        h('button', {
          type: 'button', className: 'dm-panel-linkbtn', 'data-dm-action': 'toggle-all',
          'aria-pressed': allOpen ? 'true' : 'false'
        }, allOpen ? 'Tout replier' : 'Tout déplier')
      ]);
      filterRow.hidden = bindings.length < FILTER_THRESHOLD;
    }

    function setFilter(value) {
      state.filter = value;
      if (filterInput.value !== value) filterInput.value = value;
      renderList();
    }

    function toggleDetails(bindingId) {
      if (!bindingId) return;
      state.expanded[bindingId] = !state.expanded[bindingId];
      var card = scroller.querySelector('[data-dm-binding-id="' + cssEscape(bindingId) + '"].dm-panel-binding');
      if (card) {
        renderCardDetails(card, bindingId);
      }
      renderToolbar(currentContext());
    }

    function toggleAll() {
      var ctx = currentContext();
      if (!ctx) return;
      var bindings = ctx.element.bindings || [];
      var open = !bindings.every(function (b) { return state.expanded[b.bindingId]; });
      bindings.forEach(function (b) { state.expanded[b.bindingId] = open; });
      renderToolbar(ctx);
      renderList();
    }

    function requestReplace(bindingId) {
      var ctx = currentContext();
      if (!ctx || !bindingId) return;
      if (ctx.readOnly) {
        state.notice = { bindingId: bindingId, tone: 'info', text: 'Élément en lecture seule : remplacement indisponible.' };
        renderList();
        return;
      }
      var binding = (ctx.element.bindings || []).filter(function (b) { return b.bindingId === bindingId; })[0];
      if (!binding) {
        // Cible disparue entre le rendu et le clic : aucune autre liaison n'est visée (§ 9.4).
        state.notice = { bindingId: null, tone: 'danger', text: 'Liaison introuvable sur cet élément : aucune demande envoyée.' };
        renderList();
        return;
      }
      /** BindingContext — UI_CONTRACTS § 9.4 */
      var bindingContext = {
        projectId: ctx.projectId,
        slideId: ctx.slideId,
        elementId: ctx.element.elementId,
        bindingId: binding.bindingId,
        currentSeriesId: binding.seriesId,
        currentUniverseId: binding.universeId
      };
      var handler = state.props.onRequestBindingReplace;
      if (typeof handler !== 'function') {
        state.notice = { bindingId: bindingId, tone: 'info', text: REPLACE_FALLBACK };
        renderList();
        return;
      }
      // Retour facultatif de l'hôte (extension compatible poc-1, voir README) :
      // { handled:false, message? } → le panneau affiche le repli près de la liaison.
      var res = handler(U.clone(bindingContext));
      if (res && res.handled === false) {
        state.notice = { bindingId: bindingId, tone: 'info', text: res.message || REPLACE_FALLBACK };
      } else {
        state.notice = null;
      }
      renderList();
    }

    /* --- Séries d'un graphique (T05.27) ---------------------------------------------- */

    /** Graphique à séries (pas un camembert / anneau) dont l'hôte gère l'ajout et le retrait. */
    function seriesEditable(ctx) {
      var e = ctx && ctx.element;
      return !!e && e.kind === 'chart' && Array.isArray(e.content.series) && !Array.isArray(e.content.slices) &&
        (typeof state.props.onSeriesAdd === 'function' || typeof state.props.onSeriesRemove === 'function');
    }
    /** seriesKey null = ajout ; le refus motivé de l'hôte s'affiche près de la carte (ou en tête de liste). */
    function requestSeries(seriesKey, bindingId) {
      var ctx = currentContext();
      if (!ctx || !seriesEditable(ctx)) return;
      var handler = seriesKey === null ? state.props.onSeriesAdd : state.props.onSeriesRemove;
      if (ctx.readOnly || typeof handler !== 'function') {
        state.notice = { bindingId: bindingId, tone: 'info', text: 'Séries non modifiables ici.' };
        renderList();
        return;
      }
      var res = seriesKey === null ? handler() : handler(seriesKey);
      state.notice = res && res.ok === false ? { bindingId: bindingId, tone: 'danger', text: res.message || 'Modification refusée.' } : null;
      renderList();
    }
    function seriesBar(ctx) {
      var e = ctx.element, max = C.LIMITS.chartMaxSeries, n = e.content.series.length;
      var why = n >= max ? 'Limite atteinte : ' + max + ' séries au plus par graphique.' : null;
      return h('div', { className: 'dm-panel-seriesbar' }, [
        h('p', { className: 'dm-panel-seriesbar__count', text: n + ' série' + (n > 1 ? 's' : '') + ' sur ' + max + ' possibles' }),
        typeof state.props.onSeriesAdd === 'function' ? h('button', {
          type: 'button', className: 'dm-ui-btn dm-ui-btn--sm', 'data-dm-action': 'add-series',
          title: why || 'Nouvelle série libre, à relier ensuite à une donnée du catalogue', disabled: why || ctx.readOnly ? true : null
        }, [icon('link'), 'Ajouter une série']) : null
      ]);
    }
    /** Clé de la série dont `binding` est la série Y (une série X de nuage se retire avec sa série). */
    function seriesKeyOf(ctx, binding) {
      var s = (ctx.element.content.series || []).filter(function (x) { return x.bindingId === binding.bindingId; })[0];
      return s ? s.seriesKey : null;
    }

    /* --- Rendu de la liste ------------------------------------------------------ */

    function renderList() {
      var ctx = currentContext();
      scroller.textContent = '';
      if (state.notice && !state.notice.bindingId) {
        append(scroller, noticeNode(state.notice));
      }
      if (!ctx) {
        append(scroller, emptyState('cursor', 'Aucun élément sélectionné',
          'Sélectionnez un graphique, un tableau ou un texte dans la slide pour afficher les données qu\'il utilise.'));
        return;
      }
      var bindings = ctx.element.bindings || [];
      if (!bindings.length) {
        append(scroller, emptyState('link', 'Aucune liaison de données',
          'Cet élément (' + (KIND_LABELS[ctx.element.kind] || ctx.element.kind).toLowerCase() +
          ') n\'utilise aucune série du catalogue : son contenu est saisi à la main.'));
        return;
      }
      var needle = normalizeText(state.filter.trim());
      var shown = bindings.filter(function (b) {
        return !needle || bindingSearchText(ctx, b).indexOf(needle) !== -1;
      });
      filterCount.textContent = needle ? shown.length + ' / ' + bindings.length : '';
      if (!shown.length) {
        append(scroller, h('div', { className: 'dm-panel-empty dm-panel-empty--inline' }, [
          h('p', { className: 'dm-panel-empty__title', text: 'Aucune liaison ne correspond au filtre' }),
          h('button', { type: 'button', className: 'dm-ui-btn dm-ui-btn--sm', 'data-dm-action': 'clear-filter' }, 'Effacer le filtre')
        ]));
        return;
      }
      if (seriesEditable(ctx) && !needle) append(scroller, seriesBar(ctx));
      var list = h('ol', { className: 'dm-panel-bindings', 'aria-label': 'Données utilisées par l\'élément' });
      var focus = Array.isArray(ctx.focusBindingIds) ? ctx.focusBindingIds : [], first = null;
      bindings.forEach(function (b, i) {
        if (shown.indexOf(b) === -1) return;
        var card = bindingCard(ctx, b, i);
        // facultatif (hôte) : liaisons des cellules sélectionnées sur la slide, mises en évidence
        if (focus.indexOf(b.bindingId) !== -1) { card.classList.add('dm-panel-binding--focus'); card.setAttribute('aria-current', 'true'); first = first || card; }
        list.appendChild(h('li', { className: 'dm-panel-bindings__item' }, card));
      });
      append(scroller, list);
      if (first && first.scrollIntoView) first.scrollIntoView({ block: 'nearest' });
    }

    function bindingCard(ctx, binding, index) {
      var a = analyseBinding(ctx, binding);
      var usage = describeUsage(ctx.element, binding);
      var md = a.series ? a.series.metadata || {} : {};
      var card = h('article', {
        className: 'dm-panel-binding dm-panel-binding--' + a.state,
        'data-dm-binding-id': binding.bindingId,
        'aria-label': 'Donnée ' + (index + 1) + ' : ' + binding.label
      });

      var replaceLabel = a.state === 'unassigned' ? 'Relier' : 'Remplacer';
      var head = h('header', { className: 'dm-panel-binding__head' }, [
        h('span', { className: 'dm-panel-binding__index', 'aria-hidden': 'true', text: pad2(index + 1) }),
        h('div', { className: 'dm-panel-binding__titles' }, [
          h('h3', { className: 'dm-panel-binding__label', title: binding.label, text: binding.label }),
          h('p', { className: 'dm-panel-binding__usage' }, [
            usage.color ? h('span', { className: 'dm-panel-swatch', style: 'background:' + usage.color, 'aria-hidden': 'true' }) : null,
            h('span', { text: usage.text })
          ])
        ]),
        h('button', {
          type: 'button',
          className: 'dm-ui-btn dm-ui-btn--sm dm-panel-binding__replace' + (a.state === 'unassigned' ? ' dm-ui-btn--primary' : ''),
          'data-dm-action': 'replace',
          'data-dm-binding-id': binding.bindingId,
          'aria-label': replaceLabel + ' la donnée « ' + binding.label + ' »',
          title: 'Choisir une autre série dans le catalogue (Choix Data)',
          disabled: ctx.readOnly ? true : null
        }, [icon(a.state === 'unassigned' ? 'link' : 'swap'), replaceLabel])
      ]);
      var key = seriesEditable(ctx) && typeof state.props.onSeriesRemove === 'function' ? seriesKeyOf(ctx, binding) : null;
      if (key) {   // T05.27 : série reliée → le clic explique le refus (jamais de retrait silencieux)
        append(head, h('button', {
          type: 'button', className: 'dm-ui-btn dm-ui-btn--sm dm-ui-btn--ghost dm-panel-binding__remove',
          'data-dm-action': 'remove-series', 'data-dm-series-key': key, 'data-dm-binding-id': binding.bindingId,
          'aria-label': 'Retirer la série « ' + binding.label + ' »',
          title: binding.seriesId ? 'Série reliée au DataLoader : protégée' : 'Retirer cette série libre (Ctrl+Z pour revenir)',
          disabled: ctx.readOnly ? true : null
        }, 'Retirer'));
      }
      append(card, head);

      if (a.state === 'unassigned') {
        append(card, h('div', { className: 'dm-panel-alert dm-panel-alert--warning' }, [
          icon('warning', 'dm-panel-icon--sm'),
          h('p', {}, [h('strong', { text: 'Aucune série reliée. ' }), 'Cette composante doit être associée à une donnée du catalogue.'])
        ]));
      } else if (a.state === 'missing') {
        append(card, h('div', { className: 'dm-panel-alert dm-panel-alert--danger' }, [
          icon('warning', 'dm-panel-icon--sm'),
          h('p', {}, [
            h('strong', { text: 'Série introuvable dans le catalogue. ' }),
            'Référence ',
            h('code', { className: 'dm-panel-code', text: binding.seriesId }),
            binding.universeId ? ' (univers ' + binding.universeId + ')' : '',
            ' : métadonnées indisponibles.'
          ])
        ]));
      } else {
        append(card, h('div', { className: 'dm-panel-binding__series' }, [
          h('div', { className: 'dm-panel-binding__ids' }, [
            h('span', { className: 'dm-panel-ticker', title: 'Ticker (fictif)', text: a.series.ticker }),
            h('span', { className: 'dm-panel-chip', title: 'Univers d\'origine' }, [
              h('span', { className: 'dm-panel-chip__label', text: 'Univers' }), binding.universeId
            ]),
            statusBadge(md.dataStatus)
          ]),
          h('p', { className: 'dm-panel-binding__series-label', title: a.series.label, text: a.series.label })
        ]));
      }

      append(card, h('dl', { className: 'dm-panel-metrics' }, [
        metric('Fréquence MAJ', U.formatFrequency(md.updateFrequency), !md.updateFrequency),
        metric('START', U.formatDate(md.coverageStart || null), !md.coverageStart),
        metric('END', U.formatDate(md.coverageEnd || null), !md.coverageEnd)
      ]));

      var expanded = !!state.expanded[binding.bindingId];
      var detailsId = 'dm-panel-details-' + binding.bindingId;
      append(card, h('button', {
        type: 'button', className: 'dm-panel-binding__toggle', 'data-dm-action': 'toggle-details',
        'data-dm-binding-id': binding.bindingId, 'aria-expanded': expanded ? 'true' : 'false', 'aria-controls': detailsId
      }, [icon('chevron', 'dm-panel-binding__chevron'), expanded ? 'Masquer les métadonnées' : 'Toutes les métadonnées']));
      var details = h('div', { className: 'dm-panel-binding__details', id: detailsId, hidden: !expanded });
      append(card, details);
      if (expanded) fillDetails(details, ctx, binding, a, usage);

      if (state.notice && state.notice.bindingId === binding.bindingId) {
        append(card, noticeNode(state.notice));
      }
      return card;
    }

    function renderCardDetails(card, bindingId) {
      var ctx = currentContext();
      if (!ctx) return;
      var binding = (ctx.element.bindings || []).filter(function (b) { return b.bindingId === bindingId; })[0];
      if (!binding) return;
      var expanded = !!state.expanded[bindingId];
      var toggle = card.querySelector('.dm-panel-binding__toggle');
      var details = card.querySelector('.dm-panel-binding__details');
      toggle.setAttribute('aria-expanded', expanded ? 'true' : 'false');
      toggle.lastChild.textContent = expanded ? 'Masquer les métadonnées' : 'Toutes les métadonnées';
      details.textContent = '';
      details.hidden = !expanded;
      if (expanded) fillDetails(details, ctx, binding, analyseBinding(ctx, binding), describeUsage(ctx.element, binding));
    }

    function fillDetails(details, ctx, binding, a, usage) {
      var s = a.series;
      var md = s ? s.metadata || {} : {};
      var rows = [];
      if (s) {
        rows.push(['Série', s.label]);
        rows.push(['Description', s.description || M.missingValue, !s.description]);
      }
      rows.push(['Univers d\'origine', binding.universeId || M.missingValue, !binding.universeId]);
      if (a.universe) rows.push(['Statut de l\'univers', U.formatDataStatus(a.universe.updateStatus)]);
      rows.push(['Unité', md.unit ? C.UNIT_LABELS[md.unit] || md.unit : M.missingValue, !md.unit]);
      rows.push(['Devise', md.currency || M.missingValue, !md.currency]);
      rows.push(['Source', md.source || M.missingValue, !md.source]);
      rows.push(['Fréquence d\'observation', U.formatFrequency(md.observationFrequency), !md.observationFrequency]);
      rows.push(['Dernière extraction', U.formatDate(md.lastRefreshAt || null), !md.lastRefreshAt]);
      rows.push(['Statut de mise à jour', U.formatDataStatus(md.dataStatus), !md.dataStatus]);
      rows.push(['Rôle', ctx.element.kind === 'chart' && binding.role === 'cell' ? 'Valeur d\'une part de graphique' : ROLE_LABELS[binding.role] || binding.role]);   // TASK 07
      rows.push(['Emplacement', usage.text]);
      rows.push(['ID série', binding.seriesId || M.missingValue, !binding.seriesId, true]);
      rows.push(['ID liaison', binding.bindingId, false, true]);

      var dl = h('dl', { className: 'dm-panel-meta' });
      rows.forEach(function (r) {
        append(dl, h('div', { className: 'dm-panel-meta__row' }, [
          h('dt', { className: 'dm-panel-meta__key', text: r[0] }),
          h('dd', {
            className: 'dm-panel-meta__value' + (r[2] ? ' dm-panel-meta__value--missing' : '') + (r[3] && !r[2] ? ' dm-panel-code' : ''),
            text: r[1]
          })
        ]));
      });
      append(details, dl);
      if (s && Array.isArray(s.samplePoints) && s.samplePoints.length > 1) append(details, sparkline(s));
    }

    function sparkline(series) {
      var pts = series.samplePoints;
      var values = pts.map(function (p) { return p.value; });
      var min = Math.min.apply(null, values);
      var max = Math.max.apply(null, values);
      var span = max - min || 1;
      var W = 300, H = 56, P = 4;
      var coords = values.map(function (v, i) {
        var x = P + (i / (values.length - 1)) * (W - 2 * P);
        var y = P + (1 - (v - min) / span) * (H - 2 * P);
        return x.toFixed(1) + ',' + y.toFixed(1);
      });
      var svgNS = 'http://www.w3.org/2000/svg';
      var svg = document.createElementNS(svgNS, 'svg');
      svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
      svg.setAttribute('preserveAspectRatio', 'none');
      svg.setAttribute('class', 'dm-panel-spark__svg');
      svg.setAttribute('role', 'img');
      svg.setAttribute('aria-label', 'Évolution sur ' + pts.length + ' points');
      var area = document.createElementNS(svgNS, 'polygon');
      area.setAttribute('points', P + ',' + (H - P) + ' ' + coords.join(' ') + ' ' + (W - P) + ',' + (H - P));
      area.setAttribute('class', 'dm-panel-spark__area');
      var line = document.createElementNS(svgNS, 'polyline');
      line.setAttribute('points', coords.join(' '));
      line.setAttribute('class', 'dm-panel-spark__line');
      svg.appendChild(area);
      svg.appendChild(line);
      var first = pts[0], last = pts[pts.length - 1];
      return h('figure', { className: 'dm-panel-spark' }, [
        h('figcaption', { className: 'dm-panel-spark__caption' }, [
          h('span', { text: 'Échantillon fictif — ' + pts.length + ' points' }),
          h('span', { className: 'dm-panel-spark__range', text: U.formatDate(first.date) + ' → ' + U.formatDate(last.date) })
        ]),
        svg,
        h('div', { className: 'dm-panel-spark__stats' }, [
          sparkStat('Min', formatForUnit(min, series)),
          sparkStat('Max', formatForUnit(max, series)),
          sparkStat('Dernière', formatForUnit(last.value, series))
        ])
      ]);
    }
  }

  /* --- Petits composants d'affichage -------------------------------------------- */

  function metric(label, value, missing) {
    return h('div', { className: 'dm-panel-metrics__item' }, [
      h('dt', { className: 'dm-panel-metrics__label', text: label }),
      h('dd', { className: 'dm-panel-metrics__value' + (missing ? ' dm-panel-metrics__value--missing' : ''), text: value })
    ]);
  }

  function sparkStat(label, value) {
    return h('span', { className: 'dm-panel-spark__stat' }, [
      h('span', { className: 'dm-panel-spark__stat-label', text: label }), value
    ]);
  }

  function emptyState(iconName, title, text) {
    return h('div', { className: 'dm-panel-empty' }, [
      h('span', { className: 'dm-panel-empty__icon' }, icon(iconName)),
      h('p', { className: 'dm-panel-empty__title', text: title }),
      h('p', { className: 'dm-panel-empty__text', text: text })
    ]);
  }

  function noticeNode(notice) {
    return h('div', { className: 'dm-panel-alert dm-panel-alert--' + notice.tone, role: 'status' }, [
      icon(notice.tone === 'danger' ? 'warning' : 'info', 'dm-panel-icon--sm'),
      h('p', { text: notice.text })
    ]);
  }

  function cssEscape(value) {
    return window.CSS && typeof window.CSS.escape === 'function'
      ? window.CSS.escape(value)
      : String(value).replace(/["\\]/g, '\\$&');
  }

  DM.panels = DM.panels || {};
  DM.panels.createDataPanel = createDataPanel;
})(window.DeckMaker = window.DeckMaker || {});
