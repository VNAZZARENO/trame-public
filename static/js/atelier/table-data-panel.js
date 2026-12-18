/* =============================================================================
   Trame — PHASE 5 (TASK 18 à 24) : SIDEBAR DONNÉES DES TABLEAUX (V3)
   -----------------------------------------------------------------------------
   Publie : DeckMaker.panels.createTableDataPanel(container, props, host) → { update, destroy }
            DeckMaker.panels.dataPanelRouter(tableFactory) → fabrique du panneau Données :
            tableau = cette sidebar, tout autre élément (graphiques compris) = panneau historique.
   Parcours en TROIS étapes : 1 Grille → 2 Catalogue (avec métadonnées) → 3 Dates (Visualiser ON/OFF).
   Référence UX : docs/TRAME_Sidebar_Donnees_V3_Jours_Calendaires.html (données fictives : rien n'en est repris).

   Règles :
   - la série et son champ, choisis dans le catalogue, fixent la nature de la donnée : aucune question
     Valeur / Performance, aucune transformation (une VL reste une VL, quelle que soit la règle de date) ;
   - valeurs = nombres bruts du DataLoader (DM.tableData), format de la cellule conservé ;
   - « Visualiser » écrit dans le vrai tableau via host.ws().previewTable, jamais dans le projet ;
   - Valider = UNE opération d'historique (host.ws().applyTableAutomation), puis retour à la grille ;
   - toute confirmation (remplacement de liaison, texte écrasé) vaut pour UNE opération : remise à zéro
     à chaque nouvelle opération, sélection ou source.

   host : { ws() → instance du Workspace, catalog(forcer) → Promise<{universes, series}>,
            points(seriesId, relire) → Promise<[{date, value}]>, series(seriesId) → fiche du catalogue | null }
   ========================================================================== */
(function (DM) {
  'use strict';

  var C = DM.contracts, U = DM.utils, TD = DM.tableData;
  if (!C || !U || !TD) throw new Error('[DeckMaker:table-data-panel] contrats.js et table-data.js doivent être chargés avant.');

  var SEARCH_DELAY_MS = 500;
  var MAX_RESULTS = 200;
  var helpSerial = 0;
  var PALETTE = ['#2f9e77', '#7b61d9', '#d9822b', '#2b8fd9', '#d94f70', '#7aa83a', '#b25fc9', '#1f9fa6', '#c2683f', '#4f6fd9'];
  var STEPS = [['grid', 'Grille'], ['catalog', 'Catalogue'], ['dates', 'Dates']];
  var PRESETS = [
    ['report', 'Aujourd’hui', { kind: 'report' }], ['1d', '1 jour', { kind: 'offset', n: 1, unit: 'days' }],
    ['5d', '5 jours', { kind: 'offset', n: 5, unit: 'days' }], ['7d', '7 jours', { kind: 'offset', n: 7, unit: 'days' }],
    ['15d', '15 jours', { kind: 'offset', n: 15, unit: 'days' }], ['1m', '1 mois', { kind: 'offset', n: 1, unit: 'months' }],
    ['3m', '3 mois', { kind: 'offset', n: 3, unit: 'months' }], ['6m', '6 mois', { kind: 'offset', n: 6, unit: 'months' }],
    ['1y', '1 an', { kind: 'offset', n: 1, unit: 'years' }], ['ytd', 'YTD', { kind: 'ytd' }],
    ['latest', 'Dernière disponible', { kind: 'latest' }], ['fixed', 'Date précise', { kind: 'fixed' }]
  ];
  var MODES = [['report', 'Aujourd’hui (Paris)'], ['offset:days', 'jour(s) avant'], ['offset:months', 'mois avant'],
    ['offset:years', 'an(s) avant'], ['ytd', 'YTD · 31/12 N−1'], ['latest', 'Dernière disponible'], ['fixed', 'Date précise']];
  var FREQ = { daily: 'Quotidienne', weekly: 'Hebdomadaire', monthly: 'Mensuelle', quarterly: 'Trimestrielle', semiannual: 'Semestrielle', annual: 'Annuelle', irregular: 'Irrégulière' };
  /* Phase 6 (P6-17 à P6-19) : contexte « Texte » de la même sidebar. Pas de mini-grille : Catalogue → Dates et format ;
     l'accueil liste les champs de la zone (cartes). Le champ visé est traité comme une « cellule » unique ('new' pour un
     champ à créer, 'fN' pour le N-ième champ existant) : règles, lectures, aperçu et validation reprennent le parcours
     des tableaux. « Date » est la seule sous-section ajoutée au catalogue : source interne, sans série ni historique. */
  var DATE_SOURCE = '@trame-date';
  var DATE_INFO = { seriesId: DATE_SOURCE, ticker: 'Date', field: 'interne Trame', label: 'Date (Trame)', universeId: null,
    description: 'Date calculée par Trame (date du jour à Paris, relative ou précise), sans donnée financière.', metadata: {} };
  var STEPS_TEXT = [['catalog', 'Catalogue'], ['dates', 'Dates et format']];
  var DATE_PATTERNS = ['dd/mm/yyyy', 'dd/mm/yy', 'yyyy-mm-dd', 'd mmm yyyy', 'd mmmm yyyy', 'dddd d mmmm yyyy', 'mmmm yyyy', 'mmm yyyy', 'mm/yyyy', 'yyyy'];
  var NUMBER_KINDS = [['number', 'Nombre'], ['percent', 'Pourcentage'], ['currency', 'Devise'], ['bps', 'Points de base']];
  var RUN_KEYS = ['fontFamily', 'fontSizePt', 'bold', 'italic', 'underline', 'strike', 'color', 'highlightColor', 'baseline', 'letterSpacingPt', 'shadow'];
  var LINK_SVG = '<svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 0 0 7.07 0l3-3a5 5 0 0 0-7.07-7.07l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.07 0l-3 3a5 5 0 0 0 7.07 7.07l1.7-1.7"/></svg>';

  function esc(v) { return U.escapeHtml(v); }
  function opt(value, label, current) { return '<option value="' + esc(value) + '"' + (value === current ? ' selected' : '') + '>' + esc(label) + '</option>'; }
  function norm(s) { return String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, ''); }
  function hash(s) { var h = 0; for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0; return Math.abs(h); }
  function same(a, b) { return a.length === b.length && a.every(function (x, i) { return x === b[i]; }); }
  function freqText(k) { return FREQ[k] || 'Non renseignée'; }
  function universeLabel(u) {
    var label = u.label || u.universeId;
    return norm(u.universeId) === 'igv' && norm(label) === 'igv' ? 'Univers FUND_B' : label;
  }
  function refreshHtml(stamp) {
    return stamp ? '<span class="dm-tdp-refresh-date" title="' + esc(stamp) + '">Actualisé le ' + esc(TD.frDate(String(stamp).slice(0, 10))) + '</span>' : '';
  }

  /* --- Modèle du tableau : cellules visibles, fusions, liaisons ------------------------------------------- */
  function tableModel(el) {
    var content = el.content, offset = 0;   // Migrated r0 is an ordinary, targetable row.
    var merges = DM.workspace.tables.mergeMap(content), byId = {}, cells = [], byKey = {};
    (el.bindings || []).forEach(function (b) { byId[b.bindingId] = b; });
    content.rows.forEach(function (row, r) {
      content.columns.forEach(function (col, c) {
        if (merges.covered[r + '|' + c]) return;   // couverte par une fusion : jamais une cible
        var cell = row.cells[col.columnKey] || { value: null, bindingId: null };
        var span = merges.origins[r + '|' + c] || { rowSpan: 1, colSpan: 1 };
        var b = byId[cell.bindingId || cell.formula && cell.formula.sourceBindingId] || null;
        var x = { key: row.rowKey + '|' + col.columnKey, row: row.rowKey, col: col.columnKey, r: r, c: c, vr: r + offset,
          rowSpan: span.rowSpan, colSpan: span.colSpan, cell: cell, binding: b, linked: !!(b && b.seriesId),
          name: 'L' + (r + offset + 1) + 'C' + (c + 1) };
        cells.push(x);
        byKey[x.key] = x;
      });
    });
    return { el: el, offset: offset, rows: content.rows.length + offset, cols: content.columns.length, cells: cells, byKey: byKey };
  }
  /** Phase 6 : champs d'une zone de texte, sous la forme des « cellules » de la sidebar (clé fN, plus 'new'). */
  function textFieldsModel(el) {
    var byId = {}, TMx = DM.workspace.textModel;
    (el.bindings || []).forEach(function (b) { byId[b.bindingId] = b; });
    var cells = TMx.fieldsOf(el.content.paragraphs).map(function (x, i) {
      var b = x.field.bindingId ? byId[x.field.bindingId] || null : null, isDate = !!(x.field.format && x.field.format.kind === 'date');
      return { key: 'f' + i, index: i, pos: { p: x.p, o: x.o }, field: x.field, binding: b, isDate: isDate, linked: !!(b && b.seriesId),
        name: 'Champ ' + (i + 1), cell: { value: x.field.value } };
    });
    var byKey = {};
    cells.forEach(function (x) { byKey[x.key] = x; });
    byKey['new'] = { key: 'new', name: 'Nouveau champ', binding: null, linked: false, isDate: false, cell: { value: null } };
    return { el: el, text: true, offset: 0, rows: 0, cols: 0, cells: cells, byKey: byKey };
  }
  /** Format d'affichage proposé pour une source : date, pourcentage (unité %), sinon nombre à 2 décimales. */
  function defaultFormat(id, info) {
    if (id === DATE_SOURCE) return { kind: 'date', decimals: 0, currency: null, pattern: 'dd/mm/yyyy' };
    var unit = String((info && info.metadata && info.metadata.unit) || '');
    return { kind: /%|pct|percent/i.test(unit) ? 'percent' : 'number', decimals: 2, currency: null };
  }
  /** Message d'erreur du format, ou null (mêmes règles que le contrat). */
  function formatError(f) {
    if (!f) return 'Format d’affichage non défini.';
    if (f.kind === 'date') return DATE_PATTERNS.indexOf(f.pattern) === -1 ? 'Format de date inconnu.' : null;
    if (!(Number.isInteger(f.decimals) && f.decimals >= 0 && f.decimals <= 6)) return 'Décimales : entier de 0 à 6.';
    if (f.kind === 'currency' && !/^[A-Z]{3}$/.test(f.currency || '')) return 'Devise : code ISO de 3 lettres (EUR, USD…).';
    if (f.suffix !== undefined) {
      var s = f.suffix, bad = typeof s !== 'string' || !s || s.length > 16 || s.trim() !== s || /[<>]/.test(s);
      for (var i = 0; !bad && i < s.length; i++) if (s.charCodeAt(i) < 32) bad = true;
      if (bad) return 'Suffixe : 1 à 16 caractères, sans < ni >.';
    }
    return null;
  }

  /** Couleur stable d'une série dans un tableau : case de la palette tirée de son identifiant, la suivante libre si prise. */
  function seriesColors(model) {
    var ids = [];
    model.cells.forEach(function (x) { if (x.linked && ids.indexOf(x.binding.seriesId) === -1) ids.push(x.binding.seriesId); });
    return colorsFor(ids);
  }
  /** P9-06 : même attribution pour la sidebar des graphiques (identifiants de séries reliées). */
  function colorsFor(ids) {
    var out = {}, used = {};
    ids.slice().sort().forEach(function (id) {
      var k = hash(id) % PALETTE.length, tries = 0;
      while (used[k] && tries++ < PALETTE.length) k = (k + 1) % PALETTE.length;
      used[k] = true;
      out[id] = PALETTE[k];
    });
    return out;
  }

  /* Catalogue (page 2) : univers et recherche, partagés par les sidebars des tableaux, des textes et des graphiques (P9-07). */
  function catalogUniverses(data) {
    var out = [];
    if (!data) return out;
    var fields = {};
    data.series.forEach(function (s) { (fields[s.universeId] = fields[s.universeId] || {})[s.field] = true; });
    data.universes.forEach(function (u) {
      if (!fields[u.universeId] && u.catalogueStatus === 'ready' && !u.seriesCount) return;
      out.push({ id: u.universeId, label: universeLabel(u), count: u.seriesCount || 0, fields: Object.keys(fields[u.universeId] || {}).sort(),
        start: u.coverageStart, end: u.coverageEnd, refreshed: u.lastUpdateAt, status: u.updateStatus, description: u.description || null });
    });
    return out;
  }
  /** cat : { data, applied, universe, regex, matches } → séries trouvées (null : rien à afficher). */
  function catalogSearch(cat) {
    var data = cat.data;
    if (!data) return [];
    var q = norm(cat.applied).trim(), words = q ? q.split(/\s+/) : [];
    var N = DM.catalogNavigation, classified = N && N.enabled(cat);
    if (classified && !words.length && N.mode(cat) === 'categories') return N.filter(cat, data.series);
    if (!words.length && !cat.universe) return null;   // rien à afficher tant qu'aucun univers ni aucune recherche
    if (cat.regex && words.length) return (cat.matches || []).filter(function (s) { return classified || !cat.universe || s.universeId === cat.universe; });
    var labels = {};
    data.universes.forEach(function (u) { labels[u.universeId] = u.label || u.universeId; });
    var out = [];
    data.series.forEach(function (s) {
      if (cat.universe && !(classified && words.length) && s.universeId !== cat.universe) return;
      var hay = norm([s.ticker, s.label, s.field, s.universeId, labels[s.universeId], s.description].join(' '));
      if (!words.every(function (w) { return hay.indexOf(w) !== -1; })) return;
      var t = norm(s.ticker), score = t === q ? 0 : t.indexOf(q) === 0 ? 1 : norm(s.label).indexOf(q) !== -1 ? 2 : 3;
      out.push({ s: s, score: score });
    });
    out.sort(function (a, b) { return a.score - b.score || String(a.s.label).localeCompare(String(b.s.label), 'fr'); });
    return out.map(function (x) { return x.s; });
  }

  /* ========================================================================================================= */
  function createTableDataPanel(container, props, host) {
    var root = document.createElement('div');
    root.className = 'dm-tdp';
    root.setAttribute('data-dm-tdp', '');
    container.appendChild(root);
    var helpPrefix = 'tdp-help-' + (++helpSerial);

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

    var state = {
      props: props, elementId: null, step: 'grid', sel: [], anchor: null, gridSearch: '', notice: null, confirmUnlink: false,
      op: null,       // opération en cours (voir beginOp)
      catalog: { status: 'idle', data: null, error: null, universe: null, query: '', applied: '', timer: null, token: 0, searchToken: 0, limit: MAX_RESULTS,
        regex: false, regexJob: null, matches: null, searching: false, searchError: null },
      identityOpen: false,
      textSerial: 0, confirmField: null   // Phase 6 : dernière cible « Automatiser texte » prise en compte ; Délier / Supprimer à confirmer
    };
    var drag = null, destroyed = false, applying = false;

    function ctx() { return state.props.context; }
    function element() { var c = ctx(); return c && c.element && (c.element.kind === 'table' || c.element.kind === 'text') ? c.element : null; }
    function isText() { var e = element(); return !!e && e.kind === 'text'; }
    function model() { var e = element(); return e ? (e.kind === 'text' ? textFieldsModel(e) : tableModel(e)) : null; }
    function ws() { return host && typeof host.ws === 'function' ? host.ws() : null; }
    function seriesInfo(id) { return id === DATE_SOURCE ? DATE_INFO : id && host && typeof host.series === 'function' ? host.series(id) : null; }
    function persistentReturns(){return DM.calculationModel && DM.calculationModel.enabled();}

    /* --- Synchronisation avec la sélection de cellules de la slide ---------------------------------------- */
    function selFromContext(m) {
      var focus = (ctx() && ctx().focusCells) || [], keys = [];
      focus.forEach(function (p) {
        var x = m.cells.filter(function (y) { return y.r === p.r && y.c === p.c; })[0];
        if (x && keys.indexOf(x.key) === -1) keys.push(x.key);
      });
      return keys;
    }
    function pushSelection(keys, m) {
      state.sel = keys.slice();
      var host_ws = ws();
      if (host_ws && typeof host_ws.selectTableCells === 'function') {
        host_ws.selectTableCells(state.elementId, keys.map(function (k) { return { r: m.byKey[k].r, c: m.byKey[k].c }; }));
      }
    }

    /* --- Opération : « link » (relier une donnée) ou « dates » (modifier uniquement les dates) ------------- */
    function beginOp(kind, keys, carry) {
      var m = model();
      endPreview();
      var cells = keys.filter(function (k) { return m.byKey[k] && (kind === 'link' || m.byKey[k].linked); });
      if (!cells.length) {
        state.notice = { tone: 'warning', text: kind === 'link' ? 'Sélectionnez une ou plusieurs cellules du tableau.' : 'Aucune cellule reliée dans la sélection.' };
        return render();
      }
      var drafts = {};
      cells.forEach(function (k) {
        var b = m.byKey[k].binding;
        drafts[k] = b && b.seriesId && b.dateRule ? U.clone(b.dateRule) : { kind: 'report' };
      });
      var refs = cells.map(function (k) { return drafts[k].kind === 'fixed' ? null : drafts[k].reference || null; });
      var commonRef = refs.every(function (r) { return r === refs[0]; }) ? refs[0] : undefined;
      state.op = {
        kind: kind, cells: cells, ignored: keys.length - cells.length, seriesId: null, drafts: drafts,
        refMode: commonRef === undefined ? 'mixed' : commonRef ? 'custom' : 'report', refDate: commonRef || '',
        reportDraft: TD.parisToday(),   // D2 : date de fin par défaut = aujourd'hui à Paris
        dist: { mode: 'same', step: '1', unit: 'months', order: 'desc' },
        confirmReplace: false, confirmText: false, preview: false, results: {}, extra: {}, token: 0, error: null,
        edited: {}, targets: {}, base: null,
        read: Object.assign({}, carry && carry.read), readOk: Object.assign({}, carry && carry.read),   // P12-09 : seules les lectures terminées de la cellule précédente
        selection: state.sel.slice()   // P12-09 : sélection de la slide qui a ouvert l'opération
      };
      state.notice = carry && carry.notice || null;
      state.confirmUnlink = false;
      var prior=m.byKey[cells[0]].binding;
      if(DM.formulaSource&&DM.formulaSource.enabled()&&cells.length===1&&m.byKey[cells[0]].cell.formula){state.op.formulaSource=true;state.op.returnTrial=true;state.op.returnPeriod=DM.formulaSource.period(m.byKey[cells[0]].cell.formula.expr)||'1M';}
      if(!useNew()&&persistentReturns()&&prior&&prior.performance&&cells.every(function(k){var b=m.byKey[k].binding;return b&&b.performance&&b.performance.period===prior.performance.period;})){state.op.returnTrial=true;if(!state.op.formulaSource)state.op.returnPeriod=prior.performance.period;}
      if(state.op.returnTrial&&prior&&prior.dateRule.kind==='fixed'){state.op.returnFixed=true;state.op.reportDraft=prior.dateRule.date;}
      state.op.sig0 = opSignature(state.op);
      state.step = kind === 'link' ? 'catalog' : 'dates';
      if (kind === 'link') loadCatalog(false);
      render();
      if (state.step === 'dates') recompute();
    }
    function trackRead(op, sid, promise) {   // P12-09 : une lecture échouée n'est jamais « déjà faite » ; seule une lecture terminée est reportable
      op.readOk = op.readOk || {};
      var read = op.read, latest = op.latestRead || (op.latestRead = new Map());
      var ticket = {};
      latest.set(sid, ticket);
      delete op.readOk[sid];
      function finish(ok) {
        if (op.read !== read || latest.get(sid) !== ticket) return;
        latest.delete(sid);
        if (ok) op.readOk[sid] = true;
        else delete read[sid];
      }
      promise.then(function () { finish(true); }, function () { finish(false); });
      return promise;
    }
    function doneReads(op) { return Object.assign({}, op && op.readOk); }
    function clearNavApply() { state.navApplying = null; state.navQueued = null; }
    function dropOp() { endPreview(); state.op = null; state.pendingNav = null; clearNavApply(); }

    /* --- P12-09 : navigation entre cellules, sidebar ouverte ----------------------------------------------------------
       Une autre sélection dans la slide ouvre ses propres réglages : cellule reliée → Dates, sinon → Catalogue (protections
       de beginOp et de la validation inchangées). Brouillon modifié → Valider / Abandonner explicites, jamais d'écriture
       implicite. Les réponses tardives sont ignorées par l'identité de l'opération (state.op !== op). */
    function opSignature(op) {   // réglages hors étape Dates V2 ; l'état d'affichage (aperçu, inspection) n'en fait pas partie
      var v2 = !op.text && !op.formulaSource && DM.tableDatesStep && DM.dateSelection;
      return JSON.stringify([op.seriesId || null, op.selectedIds || [], !!op.returnTrial, op.returnPeriod || null, !!op.returnFixed,
        op.reportDraft || null, v2 ? null : [op.drafts, op.dist, op.refMode, op.refDate]]);
    }
    function dsSignature(op) {   // réglages effectifs de chaque cellule dans l'étape Dates V2, brouillon courant compris
      var st = op.dsState, DSel = DM.dateSelection;
      if (!st || !DSel) return '';
      var s = { common: U.clone(st.common), overrides: U.clone(st.overrides || {}) };
      if (st.draft) DSel.commit(s, st.scope, U.clone(st.draft));
      return JSON.stringify(op.cells.map(function (k) { return DSel.resolveFor(s, k); }));
    }
    function isDirty(op) {
      return !!op && (opSignature(op) !== op.sig0 || (op.dsSig0 !== undefined && dsSignature(op) !== op.dsSig0));
    }
    function sameKeys(a, b) { return same(a.slice().sort(), b.slice().sort()); }
    function requestNav(keys) {
      if (state.pendingNav && sameKeys(state.pendingNav, keys)) return;
      if (isDirty(state.op)) { state.pendingNav = keys.slice(); render(); return; }
      navigate(keys, { read: doneReads(state.op) });
    }
    function navigate(keys, carry) {
      var m = model(), cells = keys.filter(function (k) { return m.byKey[k]; });
      dropOp();
      state.sel = keys.slice(); state.confirmUnlink = false;
      if (!cells.length) { state.step = 'grid'; state.notice = carry && carry.notice || null; render(); return; }
      if (m.el.locked || m.el.excelLink) {   // protections existantes : aucune configuration ouverte sur un tableau verrouillé ou automatisé par Excel
        state.step = 'grid';
        state.notice = { tone: 'warning', text: 'Destination protégée : le tableau est verrouillé ou automatisé par Excel. Rien n’a été modifié.' };
        render(); return;
      }
      beginOp(cells.every(function (k) { return m.byKey[k].linked; }) ? 'dates' : 'link', cells, carry);
    }
    function navConfirmHtml(m) {
      var label = function (ks) { ks = ks.filter(function (k) { return m.byKey[k]; }); return ks.length === 1 ? m.byKey[ks[0]].name : ks.length + ' cellules'; };
      var from = label(state.op.cells), to = label(state.pendingNav), canApply = state.step === 'dates';
      return '<div class="dm-tdp-confirm dm-tdp-navconfirm" role="alertdialog" aria-label="Modifications non validées" data-nav-confirm>' +
        '<p>Modifications non validées sur <strong>' + esc(from) + '</strong>. Avant d’ouvrir <strong>' + esc(to) + '</strong> :</p>' +
        (canApply ? '' : '<p class="dm-tdp-muted">Validation possible à l’étape Dates.</p>') +
        '<button type="button" class="dm-ui-btn dm-ui-btn--primary" data-act="nav-apply"' + (canApply ? '' : ' disabled') + '>Valider</button>' +
        '<button type="button" class="dm-ui-btn dm-ui-btn--danger" data-act="nav-discard">Abandonner</button>' +
        '<button type="button" class="dm-ui-btn" data-act="nav-stay">Rester sur ' + esc(from) + '</button></div>';
    }

    /* --- Phase 6 : opération sur un champ de texte (cible capturée par « Automatiser texte » ou par une carte) ------- */
    function beginTextOp(target) {
      var m = model(), e = element(), TMx = DM.workspace.textModel;
      endPreview();
      state.op = null; state.notice = null; state.confirmField = null;
      if (!target || target.mode === 'overview') { state.step = 'grid'; render(); return; }
      var x = null, key = 'new';
      if (target.mode === 'edit') {
        x = m.cells.filter(function (c) { return c.pos.p === target.pos.p && c.pos.o === target.pos.o; })[0];
        if (!x) { state.step = 'grid'; state.notice = { tone: 'warning', text: 'Champ introuvable : rien n’a été modifié.' }; render(); return; }
        key = x.key;
      }
      var mixed = false;
      if (target.mode === 'replace') {
        var st = TMx.rangeState(e.content.paragraphs, target.range, e.style || {});
        mixed = RUN_KEYS.some(function (k) { return st[k] === 'mixed'; });
      }
      state.op = textDraft(target, key, x, mixed);
      state.step = state.op.seriesId ? 'dates' : 'catalog';
      if (state.step === 'catalog') loadCatalog(false);
      render();
      if (state.step === 'dates') recompute();
    }
    function textDraft(target, key, x, mixed, kind) {
      var original = x ? (x.isDate ? DATE_SOURCE : (x.binding && x.binding.seriesId) || null) : null;
      var sameKind = !kind || (kind === 'date') === (original === DATE_SOURCE);
      var src = sameKind ? original : null;
      var rule = src && (x.isDate ? x.field.dateRule : x.binding.dateRule);
      var draft = rule ? U.clone(rule) : kind === 'date' ? { kind: 'calendar', direction: 'present' } : { kind: 'report' };
      var op = {
        kind: 'link', text: true, target: target, cells: [key], ignored: 0,
        seriesId: kind === 'date' ? DATE_SOURCE : src, origSeries: original, drafts: {},
        refMode: draft.kind !== 'fixed' && draft.reference ? 'custom' : 'report', refDate: draft.reference || '',
        reportDraft: TD.parisToday(), dist: { mode: 'same', step: '1', unit: 'months', order: 'desc' },
        confirmReplace: false, confirmText: false, confirmStyle: false, mixedStyle: mixed, preview: false, results: {}, extra: {},
        token: 0, error: null, edited: {}, targets: {}, base: null, read: {},
        format: src ? U.clone(x.field.format) : kind === 'date' ? defaultFormat(DATE_SOURCE) : null
      };
      op.drafts[key] = draft;
      if (src && persistentReturns() && x.binding && x.binding.performance) {
        op.returnTrial = true;
        op.returnPeriod = x.binding.performance.period;
        if (x.binding.dateRule.kind === 'fixed') {
          op.returnFixed = true;
          op.reportDraft = x.binding.dateRule.date;
        }
      }
      return op;
    }
    function selectTextKind(kind) {
      var op = state.op;
      if (!op || !op.text || state.step !== 'catalog') return;
      var current = op.seriesId === DATE_SOURCE ? 'date' : 'series';
      if (current !== kind) {
        var drafts = op.textDrafts || {};
        var key = op.cells[0];
        drafts[current] = op;
        var next = drafts[kind] || textDraft(op.target, key, model().byKey[key], op.mixedStyle, kind);
        next.textDrafts = drafts;
        state.op = next;
      }
      if (kind === 'date') {
        goStep('dates');
        var title = root.querySelector('[data-cal-title]');
        if (title) title.focus({ preventScroll: true });
      } else {
        loadCatalog(false);
        render();
      }
    }
    /** Cible d'une carte : le champ N de la zone, dans l'état actuel du texte. */
    function cardTarget(x) { return { mode: 'edit', pos: U.clone(x.pos), base: JSON.stringify(element().content.paragraphs) }; }
    /** Délier / Supprimer un champ depuis sa carte : une opération d'historique, après confirmation. */
    function fieldAction(action, key) {
      var m = model(), x = m.byKey[key], w = ws();
      state.confirmField = null;
      if (!x || !x.pos || !w) return render();
      var r = w.applyTextAutomation({ slideId: ctx().slideId, elementId: state.elementId, base: JSON.stringify(element().content.paragraphs), action: action, pos: x.pos });
      state.notice = r && r.ok !== false
        ? { tone: 'success', text: action === 'unlink' ? x.name + ' délié : sa dernière valeur reste dans le texte, en statique (Ctrl+Z pour annuler).' : x.name + ' supprimé, le reste du texte est intact (Ctrl+Z pour annuler).' }
        : { tone: 'danger', text: (r && r.error && r.error.message) || 'Opération refusée : rien n’a été modifié.' };
      render();
    }

    /* --- Navigation -------------------------------------------------------------------------------------- */
    function goStep(step) {
      var op = state.op;
      if (step === state.step) return;
      if (step !== 'grid' && !op) return;
      if (step === 'catalog' && op.kind !== 'link') return;
      if (step === 'dates' && op.kind === 'link' && !prepareCatalogSources()) return;
      if (step === 'dates' && op.kind === 'link' && !op.seriesId) return;
      if (state.step === 'dates') { endPreview(); if (op.text) ++op.token; }
      state.pendingNav = null;
      state.step = step;
      if (step === 'catalog') loadCatalog(false);   // opération ouverte aux Dates (champ existant) : catalogue chargé au besoin
      render();
      if (step === 'dates') recompute();
    }
    function canResume() { return !!state.op && (state.op.text || same(state.op.cells.slice().sort(), state.sel.slice().sort())); }
    function previous() { goStep(state.step === 'dates' ? (state.op.kind === 'link' ? 'catalog' : 'grid') : 'grid'); }
    function next() {
      if (state.step === 'grid' && canResume()) goStep(state.op.kind === 'link' ? 'catalog' : 'dates');
      else if (state.step === 'catalog') goStep('dates');
    }

    /* --- Catalogue ---------------------------------------------------------------------------------------- */
    function loadCatalog(force) {
      var cat = state.catalog;
      if (!host || typeof host.catalog !== 'function') { cat.status = 'error'; cat.error = 'Catalogue indisponible.'; return; }
      if (cat.status === 'ready' && !force) return;
      cat.status = 'loading';
      var token = ++cat.token;
      Promise.resolve(host.catalog(!!force)).then(function (data) {
        if (destroyed || token !== cat.token) return;   // réponse périmée
        cat.status = 'ready'; cat.data = data; cat.error = null;
        if (state.op && state.op.catalogBasket) basketChanged();
        if (state.step === 'catalog') { render(); scheduleSearch(cat.query, true); }
      }, function (err) {
        if (destroyed || token !== cat.token) return;
        cat.status = 'error'; cat.error = (err && err.message) || 'erreur inconnue';
        if (state.step === 'catalog') render();
      });
    }
    function universesInfo() { return catalogUniverses(state.catalog.data); }
    /** Séries correspondant à la recherche appliquée (tous les mots, sans accents) et à l'univers choisi. */
    function searchSeries() { return catalogSearch(state.catalog); }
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
        if (destroyed || token !== cat.searchToken) return;   // une frappe plus récente l'emporte
        cat.applied = cat.query;
        cat.limit = MAX_RESULTS;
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
      if (immediate) run(); else { cat.timer = setTimeout(run, SEARCH_DELAY_MS); renderCatalogResults(); }
      var pending = root.querySelector('[data-tdp-pending]');
      if (pending) pending.hidden = immediate || cat.query === cat.applied;
    }
    function catalogBasket() {
      var op = state.op, CS = DM.catalogSeries;
      if (!op || op.kind !== 'link' || !CS || (op.text && op.seriesId === DATE_SOURCE)) return null;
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
      if (op.text && op.seriesId && !op.format) op.format = defaultFormat(op.seriesId, seriesInfo(op.seriesId));
      if (op.sourceByCell) op.lastSourceByCell = op.sourceByCell;   // P12-20-C1 : mémorise les sources précédentes pour détecter un remplacement
      op.sourceByCell = null;
      if (op.batchOriginal) { Object.assign(op, op.batchOriginal); delete op.batchDraft; delete op.batchOriginal; delete op.sourceByRow; }
    }
    function chooseSeries(id, checked) {
      var op = state.op, b = catalogBasket();
      if (!op || op.kind !== 'link') return;
      if (id === DATE_SOURCE) { selectTextKind('date'); return; }
      if (b) {
        var serie = (state.catalog.data.series || []).find(function (s) { return s.seriesId === id; });
        DM.catalogSeries.choose(b, serie, checked === undefined ? !b.selected.has(id) : checked);
        basketChanged();
      } else if (op.seriesId !== id) {
        op.seriesId = id; op.confirmReplace = false; op.results = {};
        if (op.text && !op.format) op.format = defaultFormat(id, seriesInfo(id));
      }
      render();
    }
    function catalogAction(e) {
      var b = catalogBasket();
      if (!b || !state.catalog.data) return false;
      var action = DM.catalogSeries.action(e, b, state.catalog.data, searchSeries() || []);
      if (!action) return false;
      if (action !== 'input') {
        if (action === 'more') state.catalog.limit += MAX_RESULTS;
        basketChanged(); render();
      }
      return true;
    }

    /** Clé des réglages de période d'une cellule en insertion groupée : la série (une par cellule) ou la cellule elle-même si la série est partagée (P12-20). */
    function specKey(k) { return state.op && state.op.sharedSeries ? 'cell|' + k : cellSeries(k); }
    function cellSeries(k) {
      var op = state.op, x = model().byKey[k];
      return op.kind === 'link' ? (op.sourceByCell && op.sourceByCell[k]) || op.seriesId : x && x.binding ? x.binding.seriesId : null;
    }
    function prepareCatalogSources() {
      var op = state.op, b = catalogBasket(), m = model();
      if (b && DM.catalogSeries.blockReason(b)) { op.error = DM.catalogSeries.blockReason(b); render(); return false; }
      if (!b || op.text || op.formulaSource) return !!op.seriesId;
      basketChanged();
      var ids = Array.from(b.selected.keys()), targets = new Set(op.cells);
      var cells = m.cells.filter(function (x) { return targets.has(x.key); });
      // P12-20 : UNE seule série pour PLUSIEURS cellules = la même série liée à chaque cellule (liaison, période et paramètres propres à chacune) ;
      // N séries pour N cellules = une série par cellule (inchangé) ; tout autre rapport (ex. 2 séries pour 3 cellules) reste refusé : aucune règle d'affectation.
      var sharedSeries = ids.length === 1 && cells.length > 1;
      var why = ids.length !== cells.length && !sharedSeries ? 'Sélection incompatible : ' + ids.length + ' série(s) pour ' + cells.length + ' cellule(s). Choisissez exactement une série par cellule, ou une seule série pour toutes les cellules, sans redimensionnement.' : null;
      if (m.el.locked || m.el.excelLink) why = 'Destination protégée : le tableau est verrouillé ou automatisé par Excel. Rien n’a été modifié.';
      if ((ids.length > 1 || sharedSeries) && cells.some(function (x) { return x.cell.formula || x.binding && x.binding.seriesId; })) why = 'Destination protégée : une cellule contient une formule ou une automatisation existante. Insertion groupée refusée intégralement.';
      if (why) { op.error = why; render(); return false; }
      var before = op.lastSourceByCell || op.sourceByCell || {}; op.lastSourceByCell = null;
      op.cells = cells.map(function (x) { return x.key; }); op.sourceByCell = {};
      op.cells.forEach(function (k, i) { op.sourceByCell[k] = sharedSeries ? ids[0] : ids[i]; });
      // P12-20-C1 : source REMPLACÉE pour une cellule → la période est conservée, mais le seuil de tolérance (fonction de la fréquence de la série) est recalculé pour la nouvelle source ; l'état de l'étape Dates est reconstruit
      // P12-20-C2 : réservé au mode série PARTAGÉE (réglages par cellule) ; en N séries / N cellules les réglages suivent la série (clé = seriesId) et sont conservés (inversion, etc.)
      var swapped = op.sharedSeries && sharedSeries ? op.cells.filter(function (k) { return before[k] && before[k] !== op.sourceByCell[k]; }) : [];
      if (swapped.length) {
        swapped.forEach(function (k) {
          var sp = op.seriesSpecs && op.seriesSpecs['cell|' + k], info = seriesInfo(op.sourceByCell[k]);
          if (sp) sp.threshold = TD.tolerance(info && info.metadata ? info.metadata.observationFrequency : null);
        });
        op.dsState = null;
      }
      if (!!op.sharedSeries !== sharedSeries) { op.seriesSpecs = null; op.dsState = null; }   // changement de mode : aucune période d'une configuration précédente n'est reprise
      op.sharedSeries = sharedSeries;
      op.catalogueBatch = ids.length > 1 || sharedSeries; op.catalogueBase = JSON.stringify(m.el); op.error = null;
      return !!ids.length;
    }
    function reportingDate() { return state.op ? state.op.reportDraft || null : (ctx() && ctx().reportingDate) || null; }
    /** Règle telle qu'elle sera enregistrée : référence fixe de l'opération ou date du reporting. */
    function effectiveRule(k) {
      var op = state.op, d = U.clone(op.drafts[k]);
      if (d.kind === 'fixed') delete d.reference;
      else if (op.refMode === 'report') delete d.reference;
      else if (op.refMode === 'custom') d.reference = op.refDate;
      return d;
    }
    /* P10-26 (D2) : la date du reporting n'ancre plus aucune règle (ancre = date du jour à Paris) ; plus d'actualisation collective par changement de reporting. */
    function reportingChanged() {
      return false;
    }
    function extraCells() {
      var op = state.op, w = ws();
      if (!op || op.text || !reportingChanged() || !w) return [];   // texte : jamais de recalcul collectif depuis cette page
      return TD.reportingTargets(w.getProject()).filter(function (x) {
        return x.elementId !== state.elementId || op.cells.indexOf(x.row + '|' + x.col) === -1;
      });
    }
    function recompute() {
      var op = state.op;
      if (!op || state.step !== 'dates') return;
      if (useNew()) return;   // P10-26 : lectures, jetons et résultats sont gérés par DM.tableDatesStep
      if (op.returnTrial) { recomputeReturnTrial(); return; }
      var token = ++op.token, m = model(), rep = reportingDate(), w = ws();
      op.base = TD.reportingSnapshot(w.getProject());
      op.targets = {};
      op.results = {};
      var jobs = op.cells.map(function (k) {
        var x = m.byKey[k], b = x.binding;
        // Changing the project date alone never opts a legacy/fixed cell into automation.
        var keep = reportingChanged() && op.kind === 'dates' && !op.edited[k] && !TD.dependsOnReporting(b);
        return { k: k, rule: effectiveRule(k), seriesId: cellSeries(k), target: 'results', keep: keep, cell: x.cell, binding: b };
      }).concat(extraCells().map(function (x) {
        var k = JSON.stringify([x.slideId, x.elementId, x.row, x.col]);
        op.targets[k] = x;
        return { k: k, rule: U.clone(x.dateRule), seriesId: x.seriesId, target: 'extra' };
      }));
      op.extra = {};
      var reads = {};
      var pending = jobs.map(function (j) {
        if (j.keep) {
          var o = j.binding && j.binding.observation;
          return Promise.resolve({ j: j, res: { preserved: true, value: j.cell.value, requested: o && o.requested, observed: o && o.observed } });
        }
        var kept = op.text && textPreserved(j.k);
        if (kept) return Promise.resolve({ j: j, res: kept });
        var err = TD.ruleError(j.rule) || TD.requestedDate(j.rule, rep).error;
        if (err) return Promise.resolve({ j: j, res: { error: err } });
        if (!j.seriesId) return Promise.resolve({ j: j, res: { error: 'Source non définie.' } });
        if (j.seriesId === DATE_SOURCE) {   // Phase 6 : date interne, calculée sans DataLoader ni historique inventé
          if (j.rule.kind === 'latest') return Promise.resolve({ j: j, res: { error: '« Dernière disponible » est sans objet pour une date interne : choisissez une autre règle.' } });
          var q = TD.requestedDate(j.rule, rep);
          return Promise.resolve({ j: j, res: { value: q.date, requested: q.date, observed: q.date, gapDays: 0, reference: q.reference } });
        }
        op[j.target][j.k] = { pending: true };
        var fresh = !op.read[j.seriesId];
        op.read[j.seriesId] = true;
        if (!reads[j.seriesId]) reads[j.seriesId] = trackRead(op, j.seriesId, Promise.resolve().then(function () { return host.points(j.seriesId, fresh); }));
        return reads[j.seriesId].then(function (pts) {
          var info = seriesInfo(j.seriesId), freq = info && info.metadata ? info.metadata.observationFrequency : null;
          var binding=j.binding || j.cell && j.cell.binding || j.target==='extra' && op.targets[j.k];
          var keepPerformance=binding && binding.performance && binding.seriesId===j.seriesId && (j.target==='extra'||!op.returnDisabled);
          var res = keepPerformance && DM.periodPerformance ? DM.periodPerformance.resolve(binding,pts,rep,info) : TD.resolve(j.rule, pts, { reportingDate: rep, frequency: freq, flexible: !!(op.text && j.target === 'results') });
          if (res && res.confirmable && !res.error) res.confirmations = [{ bound: 'Date demandée', requested: res.requested, observed: res.observed, gapDays: res.gapDays, threshold: res.threshold }];
          if (reportingChanged() && (j.target === 'extra' || (op.kind === 'dates' && TD.dependsOnReporting(j.binding))) && !res.error && res.gapDays > TD.tolerance(freq)) res = { error: 'Observation trop ancienne pour la validation collective (' + res.gapDays + ' jours).' };
          return { j: j, res: res };
        }, function (e) { return { j: j, res: { error: 'DataLoader : ' + ((e && e.message) || 'lecture impossible') + '.' } }; });
      });
      paintResults();
      Promise.all(pending).then(function (all) {
        if (destroyed || !state.op || state.op !== op || token !== op.token) return;   // réglage plus récent : réponse ignorée
        all.forEach(function (x) { op[x.j.target][x.j.k] = x.res; });
        paintResults();
        if (op.preview) pushPreview();
      });
    }
    /* Essai de variation : résultats séparés des valeurs validables. Les mêmes lectures et générations
       que la sidebar sont utilisées. Jamais de fraction envoyée à applyTable/TextAutomation. */
    function clearReturnVisual(op) {
      var w = ws();
      if (!w || !op.preview) return;
      if (op.text) w.previewText(state.elementId, null); else w.previewTable(state.elementId, null);
    }
    function recomputeReturnTrial() {
      var op = state.op, w = ws(), token = ++op.token, period = op.returnPeriod || '1M', rep = reportingDate();
      clearReturnVisual(op);
      op.base = TD.reportingSnapshot(w.getProject());
      op.returnResults = {}; op.error = null;
      op.extra={};op.targets={};
      var jobs=op.cells.map(function(k){return {k:k,sid:cellSeries(k),target:'returnResults'};});
      if(persistentReturns()&&!op.text&&!op.returnFixed&&reportingChanged())extraCells().forEach(function(x){var key=JSON.stringify([x.slideId,x.elementId,x.row,x.col]);op.targets[key]=x;jobs.push({k:key,sid:x.seriesId,target:'extra',binding:x});});
      var reads = {}, pending = jobs.map(function (job) {
        var k=job.k,sid=job.sid, info = seriesInfo(sid);
        var previous=model().byKey[k],binding=previous&&previous.binding,descriptor=binding&&binding.seriesId===sid?binding.performance:null;
        op[job.target][k] = { pending: true };
        if (job.target==='returnResults'&&!DM.periodReturnTrial.eligible(info)) return Promise.resolve({ k: k,target:job.target, res: { error: 'Champ incompatible avec un essai de variation de niveau.' } });
        var fresh = !op.read[sid]; op.read[sid] = true;
        if (!reads[sid]) reads[sid] = trackRead(op, sid, Promise.resolve().then(function () { return host.points(sid, fresh); }));
        return reads[sid].then(function (points) {
          if(job.target==='extra')return {k:k,target:'extra',res:job.binding.performance?DM.periodPerformance.resolve(job.binding,points,rep,info):TD.resolve(job.binding.dateRule,points,{reportingDate:rep,frequency:info&&info.metadata.observationFrequency})};
          var value = persistentReturns() ? DM.periodPerformance.calculate(info,period,rep,points,descriptor) : DM.periodReturnTrial.calculate(info, period, rep, points);
          if(persistentReturns())return {k:k,target:job.target,res:value};
          return { k: k,target:job.target, res: value.ok ? value : { error: value.error.message } };
        }, function () { return { k: k,target:job.target, res: { error: 'Source DataLoader indisponible ; aucun résultat d’essai utilisable.' } }; });
      });
      paintResults();
      Promise.all(pending).then(function (all) {
        if (destroyed || state.op !== op || token !== op.token || state.step !== 'dates' || !op.returnTrial) return;
        if (op.base !== TD.reportingSnapshot(w.getProject())) {
          op.returnResults = {}; op.preview = false;
          op.error = 'Le projet a changé : recommencez cet essai.'; render(); return;
        }
        all.forEach(function (item) { op[item.target][item.k] = item.res; });
        paintResults(); if (op.preview) pushPreview();
      });
    }
    function pushReturnTrialPreview() {
      var op = state.op, w = ws(), results = op.returnResults || {};
      if (!op.cells.every(function (k) { return results[k] && !results[k].pending; })) return;
      if (op.cells.some(function (k) { return results[k].error; })) { clearReturnVisual(op); return; }
      var mode = { mode: 'return-trial' }, r;
      if (op.text) {
        var formatted = DM.periodReturnPreview.formatFraction(results[op.cells[0]].fraction, 2);
        var paras = DM.periodReturnTrial.paragraphs(element(), op.target, formatted);
        r = paras ? w.previewText(state.elementId, paras, onPreviewEnd, mode) : null;
      } else {
        var values = {};
        op.cells.forEach(function (k) { values[k] = DM.periodReturnPreview.formatFraction(results[k].fraction, 2); });
        var numeric = {}; op.cells.forEach(function (k) { numeric[k] = results[k].fraction; });
        r = w.previewTable(state.elementId, values, onPreviewEnd, [], Object.assign({ numeric: numeric }, mode));
      }
      if (!r || r.ok === false) { op.preview = false; op.error = 'Aperçu indisponible : la cible a changé.'; render(); }
    }
    /** Phase 6 : champ existant dont ni la source ni la règle n'ont changé → valeur et observation conservées (format seul). */
    function textPreserved(k) {
      var op = state.op, x = model().byKey[k];
      if (!x || !x.field || op.edited[k] || op.seriesId !== op.origSeries || reportingChanged()) return null;
      if (x.isDate) return x.field.value ? { preserved: true, value: x.field.value, requested: x.field.value, observed: x.field.value, gapDays: 0 } : null;
      var o = x.binding && x.binding.observation;
      if (typeof x.field.value !== 'number') return null;
      // liaison antérieure sans règle de date (TASK 42) : valeur conservée telle quelle, aucune règle ajoutée en silence
      if (!o) return x.binding && x.binding.seriesId && !x.binding.dateRule ? { preserved: true, legacy: true, value: x.field.value, requested: null, observed: null, gapDays: 0 } : null;
      return { preserved: true, value: x.field.value, requested: o.requested, observed: o.observed, gapDays: TD.parseDay(o.requested) && TD.parseDay(o.observed) ? Math.round((TD.parseDay(o.requested) - TD.parseDay(o.observed)) / 86400000) : 0 };
    }
    function allResults() {
      var op = state.op, ks = op.cells.concat(Object.keys(op.extra));
      return ks.map(function (k) { return { k: k, target: op.targets[k], res: op.cells.indexOf(k) !== -1 ? op.results[k] : op.extra[k] }; });
    }
    /** Phase 6 : paragraphes tels qu'ils seraient validés (même transformation que applyTextAutomation), ou null. */
    function provisionalParagraphs(res) {
      var op = state.op, e = element(), TMx = DM.workspace.textModel, t = op.target, paras = e.content.paragraphs;
      var f = { value: res.value, format: U.clone(op.format), bindingId: null };
      var r = t.mode === 'edit' ? TMx.replaceFieldAt(paras, t.pos, f)
        : TMx.insertFieldStyled(paras, t.range, f, t.mode === 'replace' ? TMx.styleAt(paras, { p: t.range.start.p, o: t.range.start.o + 1 }) : TMx.styleAt(paras, t.range.start));
      return r && r.ok ? r.paragraphs : null;
    }
    function pushTextPreview() {
      var op = state.op, w = ws(), res = op.results[op.cells[0]];
      if (!res || res.pending) return;   // l'aperçu suivant arrive avec le résultat
      var paras = !res.error && !formatError(op.format) ? provisionalParagraphs(res) : null;
      // erreur ou format invalide : le texte validé reste affiché (jamais de valeur inventée), l'erreur est dans la page
      var r = paras ? w.previewText(state.elementId, paras, onPreviewEnd) : w.previewText(state.elementId, null);
      if (r && r.ok === false) { op.preview = false; state.notice = { tone: 'danger', text: r.error.message }; render(); }
    }
    function pushPreview() {
      var op = state.op, w = ws();
      if (!op || !op.preview || !w) return;
      if (op.returnTrial) { pushReturnTrialPreview(); return; }
      if (op.text) { pushTextPreview(); return; }
      var ready = allResults().every(function (x) { return x.res && !x.res.pending; });
      if (!ready) return;   // l'aperçu suivant arrive avec les dernières réponses
      var values = {}, errors = [], formats = {}, el = element(), styles = el && el.style.cellStyles || {};   // cellule en erreur : valeur validée conservée, seulement signalée (jamais vidée ni inventée)
      var failed = reportingChanged() && allResults().some(function (x) { return x.res.error; });
      allResults().forEach(function (x) {
        var t = x.target;
        if (t && t.elementId !== state.elementId) return;
        var k = t ? t.row + '|' + t.col : x.k;
        // P10-26 : une performance (fraction) est prévisualisée en pourcentage, comme après validation (jamais la fraction brute au format nombre)
        if (x.res.error) errors.push(k); else if (!failed && !x.res.preserved) {
          values[k] = x.res.value;   // valeur NUMÉRIQUE (les formules dépendantes sont recalculées dans l'aperçu)
          var at = k.split('|'), cs = (styles[at[0]] || {})[at[1]] || {};
          if (x.res.performance) formats[k] = { kind: 'percent', decimals: 2, currency: null, percentBasis: 'fraction' };   // format posé par la validation
          else if (cs.percentRestore) formats[k] = U.clone(cs.percentRestore.format);          // retour d'une performance au niveau : format restauré à la validation
        }
      });
      var r = w.previewTable(state.elementId, values, onPreviewEnd, errors, { formats: formats });
      if (r && r.ok === false) { op.preview = false; state.notice = { tone: 'danger', text: r.error.message }; render(); }
    }
    function onPreviewEnd(reason) {
      if (destroyed || applying || reason === 'off') return;
      if (state.op && state.op.preview) {
        state.op.preview = false;
        if (reason !== 'close') state.notice = { tone: 'info', text: 'Visualiser désactivé : ' + (state.op.text ? 'le texte' : 'le tableau') + ' a retrouvé son état validé.' };
        if (state.step === 'dates') render();
      }
    }
    function endPreview() {
      var op = state.op, w = ws();
      if (op && op.preview) { op.preview = false; if (w) { if (op.text) w.previewText(state.elementId, null); else w.previewTable(state.elementId, null); } }
    }
    function setPreview(on) {
      var op = state.op;
      if (!op) return;
      if (!on) { endPreview(); render(); return; }
      op.preview = true;
      render();
      pushPreview();
    }

    function applyPreset(id) {
      var op = state.op, p = PRESETS.filter(function (x) { return x[0] === id; })[0];
      if (!op || !p) return;
      var base = U.clone(p[2]), m = model();
      if (base.kind === 'fixed') base.date = reportingDate() && op.refMode !== 'custom' ? reportingDate() : op.refDate || reportingDate() || '';
      var cells = op.cells.map(function (k) { return { id: k, row: m.byKey[k].r, col: m.byKey[k].c }; });
      var dist = op.dist;
      var res = TD.distribute(cells, base.kind === 'fixed' && !base.date ? { kind: 'fixed', date: '' } : base,
        { mode: op.cells.length > 1 ? dist.mode : 'same', step: dist.step, unit: dist.unit, order: dist.order });
      if (res.error) {
        if (base.kind === 'fixed' && !base.date) op.cells.forEach(function (k) { op.drafts[k] = { kind: 'fixed', date: '' }; });
        else { op.error = res.error; render(); return; }
      } else {
        op.cells.forEach(function (k) { op.drafts[k] = res.rules[k]; });
      }
      op.cells.forEach(function (k) { op.edited[k] = true; });
      op.error = null;
      render();
      recompute();
    }
    function changeCell(k, type, value) {
      var op = state.op, d = op && op.drafts[k];
      if (!d) return;
      op.edited[k] = true;
      if (type === 'mode') {
        var prevN = d.kind === 'offset' ? d.n : '';
        if (value.indexOf('offset:') === 0) op.drafts[k] = { kind: 'offset', n: prevN === undefined ? '' : prevN, unit: value.slice(7) };
        else if (value === 'fixed') op.drafts[k] = { kind: 'fixed', date: d.date || reportingDate() || '' };
        else op.drafts[k] = { kind: value };
        renderDatesRow(k);
      } else if (type === 'n') d.n = TD.parseCount(value);
      else if (type === 'date') d.date = value;
      recompute();
    }

    /** Phase 6 : validation d'un champ de texte — UNE opération d'historique, puis retour à la liste des champs. */
    function applyText() {
      var op = state.op, token = op.token, w = ws(), k = op.cells[0], res = op.results[k], problems = [];
      if (op.returnTrial) { op.error = 'Cet essai n’est pas enregistrable : contrat et conventions à valider.'; render(); return; }
      var rule = effectiveRule(k), isDate = op.seriesId === DATE_SOURCE;
      var formatOnly = !!(res && res.preserved && op.seriesId === op.origSeries);   // ni source ni règle changées : dates non utilisées
      if (!op.seriesId) problems.push('Choisissez « Date » ou une série dans le catalogue.');
      if (!formatOnly && op.refMode === 'custom' && !TD.parseDay(op.refDate)) problems.push('Date de départ invalide.');
      if (!formatOnly && op.refMode === 'report' && rule.kind !== 'fixed' && !TD.parseDay(op.reportDraft || '')) problems.push('Date du reporting non définie.');
      if (!res || res.pending) problems.push('Calcul en cours.');
      else if (res.error) problems.push(res.error);
      var fe = formatError(op.format);
      if (fe) problems.push(fe);
      if (replaceCollisions().length && !op.confirmReplace) problems.push('Confirmez le remplacement de la source du champ.');
      if (op.mixedStyle && !op.confirmStyle) problems.push('Confirmez la mise en forme du champ (sélection à plusieurs mises en forme).');
      if (problems.length) { op.error = problems.slice(0, 4).join(' · ') + (problems.length > 4 ? ' · …' : ''); render(); return; }
      var gateText = DM.tableDatesStep && DM.tableDatesStep.confirmPartial(op, function () {
        return [{ key: k, name: (model().byKey[k] && model().byKey[k].name) || 'Texte', seriesId: op.seriesId, spec: { preset: rule.kind === 'ytd' ? 'ytd' : 'custom' }, ev: res && res.confirmations ? res : {} }];
      });
      if (gateText === 'wait') return;
      if (gateText && gateText.then) { gateText.then(function (st) { if (state.op !== op || state.step !== 'dates' || token !== op.token) return; if (st === 'stale') render(); else if (st === 'go') applyText(); }); return; }
      var clean = TD.cleanRule(rule), t = op.target, info = isDate ? null : seriesInfo(op.seriesId);
      var field = { value: res.value, format: U.clone(op.format), bindingId: null };
      if (isDate) field.dateRule = clean;
      var req = { slideId: ctx().slideId, elementId: state.elementId, base: t.base, action: t.mode, range: t.range, pos: t.pos, field: field, confirmReplace: op.confirmReplace };
      if (!isDate && res.preserved && op.seriesId === op.origSeries) req.keepSource = true;   // format seul : liaison intacte
      else if (!isDate) {
        req.source = { seriesId: op.seriesId, universeId: info ? info.universeId : String(op.seriesId).split('|')[0], dateRule: clean,
          observation: { requested: res.requested, observed: res.observed }, label: 'Texte — ' + (info ? info.ticker + ' · ' + info.field : op.seriesId) };
      }
      if (reportingChanged()) req.reportingDate = op.reportDraft || null;
      applying = true;
      endPreview();
      var r;
      try { r = w.applyTextAutomation(req); } finally { applying = false; }
      if (!r || r.ok === false) { op.error = (r && r.error && r.error.message) || 'Validation refusée : rien n\'a été modifié.'; render(); return; }
      var shown = U.formatTextField(field);
      state.op = null;
      state.step = 'grid';
      state.notice = { tone: 'success', text: (t.mode === 'edit' ? 'Champ mis à jour' : 'Champ inséré') + ' : « ' + shown + ' » (Ctrl+Z pour annuler).' };
      render();
    }
    /** Vérifie et applique : une seule opération d'historique, puis retour à la grille. */
    function apply(availabilityChecked) {
      var op = state.op, m = model(), w = ws();
      if (!op || !w) return;
      if (op.catalogBasket && op.catalogBasket.selected.size && availabilityChecked !== true) {
        var token = op.token;
        state.applyAsync = true;
        DM.catalogSeries.verify(op.catalogBasket, function () { return host.catalog(false); }).then(function (data) {
          if (state.op === op) state.applyAsync = false;
          if (destroyed || state.op !== op || (op.text && (token !== op.token || state.step !== 'dates'))) return;
          state.catalog.data = data;
          var reason = DM.catalogSeries.blockReason(op.catalogBasket);
          if (reason) { op.error = reason; render(); return; }
          op.error = null; apply(true);
        }, function (err) { if (err && err.stale) return; if (!destroyed && state.op === op) { op.error = 'Disponibilité impossible à vérifier : insertion refusée.'; render(); } });
        return;
      }
      if (op.returnTrial && persistentReturns()) { applyReturn(); return; }
      if (op.returnTrial) { op.error = 'Cet essai n’est pas enregistrable : contrat et conventions à valider.'; render(); return; }
      if (op.text) { applyText(); return; }
      var problems = [];
      if (op.kind === 'link' && !op.seriesId) problems.push('Choisissez une série dans le catalogue.');
      if (!useNew() && op.refMode === 'custom' && !TD.parseDay(op.refDate)) problems.push('Date de départ invalide.');
      if (!useNew() && op.refMode === 'report' && !TD.parseDay(op.reportDraft || '')) problems.push('Date du reporting non définie.');
      allResults().forEach(function (x) {
        var name = x.target ? x.target.label : m.byKey[x.k] ? m.byKey[x.k].name : x.k;
        if (!x.res || x.res.pending) problems.push(name + ' : calcul en cours.');
        else if (x.res.error) problems.push(name + ' : ' + x.res.error);
      });
      var collisions = replaceCollisions(), texts = textCells();
      if (collisions.length && !op.confirmReplace) problems.push('Confirmez le remplacement des liaisons existantes.');
      if (texts.length && !op.confirmText) problems.push('Confirmez le remplacement du texte des cellules concernées.');
      if (problems.length) { op.error = problems.slice(0, 4).join(' · ') + (problems.length > 4 ? ' · …' : ''); render(); return; }
      if (useNew() && DM.tableDatesStep) {
        var gate = DM.tableDatesStep.confirmPartial(op, function () {
          var m2 = model();
          return op.cells.map(function (k) {
            var x = m2.byKey[k];
            return { key: k, name: x ? x.name : k, seriesId: cellSeries(k), spec: (op.specs || {})[k], ev: (op.evals || {})[k] || {} };
          });
        });
        if (gate === 'wait') { clearNavApply(); return; }
        if (gate && gate.then) {
          state.applyAsync = true;
          gate.then(function (st) {
            if (state.op !== op) return;
            state.applyAsync = false;
            if (state.step === 'dates' && st === 'go') { apply(); return; }
            clearNavApply();
            if (st === 'stale') render();
          });
          return;
        }   // P12-09 : jamais appliqué à une autre cellule
      }
      var info = op.kind === 'link' ? seriesInfo(op.seriesId) : null;
      var items = op.cells.filter(function (k) { return !op.results[k].preserved; }).map(function (k) {
        var x = m.byKey[k], res = op.results[k];
        var it = { row: x.row, col: x.col, dateRule: TD.cleanRule(effectiveRule(k)), observation: { requested: res.requested, observed: res.observed },
          value: res.value, confirmReplace: op.confirmReplace, confirmText: op.confirmText };
        if (op.kind === 'link') { var sid = cellSeries(k), ownInfo = seriesInfo(sid); it.seriesId = sid; it.universeId = ownInfo ? ownInfo.universeId : String(sid).split('|')[0]; }
        if(res.performance)it.performance=res.performance;
        return it;
      });
      // P10.5-13 : une borne au-delà du seuil n'est enregistrable qu'après la confirmation humaine de CETTE opération
      // (op.partialStamp) ; la performance porte alors la copie exacte de ce qui a été accepté, vérifiée par le serveur.
      var stale = items.filter(function (it) {
        var p = it.performance;
        return p && p.start && p.end && (DM.dateSelection.diff(p.start.observed, p.start.requested) > p.maxAgeDays || DM.dateSelection.diff(p.end.observed, p.end.requested) > p.maxAgeDays);
      });
      if (stale.length && !op.partialStamp) { op.error = 'Observations anciennes : confirmation requise. Rien n’a été enregistré.'; render(); return; }
      stale.forEach(function (it) { it.performance = DM.dateSelection.withConfirmation(it.performance, it.seriesId || cellSeries(op.cells.filter(function (k) { var x = m.byKey[k]; return x && x.row === it.row && x.col === it.col; })[0]), it.dateRule); });
      var req = { slideId: ctx().slideId, elementId: state.elementId, cells: items };
      if (op.catalogueBatch) { req.catalogueBatch = true; req.catalogueBase = op.catalogueBase; }
      if (reportingChanged()) {
        req.reportingDate = op.reportDraft || null;
        req.reportingBase = op.base;
        req.reportingUpdates = Object.keys(op.extra).map(function (k) {
          var x = U.clone(op.targets[k]), res = op.extra[k];
          x.observation = { requested: res.requested, observed: res.observed };
          x.value = res.value;
          if(res.performance)x.performance=res.performance;
          return x;
        });
      }
      applying = true;
      endPreview();
      var r;
      try { r = w.applyTableAutomation(req); } finally { applying = false; }
      if (!r || r.ok === false) { op.error = (r && r.error && r.error.message) || 'Validation refusée : rien n\'a été modifié.'; render(); return; }
      var n = items.length, extra = Object.keys(op.extra).length;
      state.op = null;
      state.step = 'grid';
      state.notice = { tone: 'success', text: n + ' cellule' + (n > 1 ? 's validées' : ' validée') + (extra ? ' · ' + extra + ' autre(s) recalculée(s) à la nouvelle date du reporting' : '') + '.' };
      render();
      afterApply();
    }
    function afterApply() {   // P12-09 : « Valider » depuis la confirmation de navigation → ouvre la cellule demandée
      var q = state.navQueued; clearNavApply();
      if (q && !state.op) navigate(q, { notice: state.notice });
    }
    function applyReturn(){
      var op=state.op,w=ws(),m=model(),results=op.returnResults||{};
      if(!persistentReturns()){op.error='Performance non enregistrable : contrat de calcul indisponible.';render();return;}   // P10-26 : plus de confirmation manuelle d’homogénéité (arbitrage du 20/11)
      if(op.base!==TD.reportingSnapshot(w.getProject())){op.error='Le projet a changé : relancez le calcul.';render();return;}
      if(op.cells.some(function(k){return !results[k]||results[k].pending||results[k].error;})){op.error='Résultat manquant ou en erreur : rien enregistré.';render();return;}
      if(Object.keys(op.extra).some(function(k){var r=op.extra[k];return !r||r.pending||r.error;})){op.error='Actualisation collective incomplète ou en erreur : aucune date ni valeur enregistrée.';render();return;}
      if(replaceCollisions().length&&!op.confirmReplace){op.error='Confirmez le remplacement de la source.';render();return;}
      if(textCells().length&&!op.confirmText){op.error='Confirmez le remplacement des cellules contenant un texte ou une formule.';render();return;}
      var rule=!op.returnFixed&&op.reportDraft===TD.parisToday()?{kind:'report'}:{kind:'fixed',date:op.reportDraft};   // D2 : une autre date de fin choisie explicitement est une date FIXE
      var request={slideId:ctx().slideId,elementId:state.elementId},r;
      if(op.text){
        var value=results[op.cells[0]],info=seriesInfo(op.seriesId),t=op.target;
        Object.assign(request,{base:t.base,action:t.mode,range:t.range,pos:t.pos,confirmReplace:op.confirmReplace,
          field:{value:value.fraction,format:{kind:'percent',decimals:2,currency:null,percentBasis:'fraction'},bindingId:null},
          source:{seriesId:op.seriesId,universeId:info.universeId,dateRule:rule,observation:{requested:value.end.requested,observed:value.end.observed},performance:value.performance,label:'Variation du niveau · '+op.returnPeriod}});
      }else request.cells=op.cells.map(function(k){var x=m.byKey[k],v=results[k],info=seriesInfo(cellSeries(k));return {row:x.row,col:x.col,seriesId:info.seriesId,universeId:info.universeId,dateRule:rule,
        observation:{requested:v.end.requested,observed:v.end.observed},value:v.fraction,performance:v.performance,confirmReplace:op.confirmReplace,confirmText:op.confirmText,formulaSource:!!op.formulaSource};});
      if(!op.text&&!op.returnFixed&&reportingChanged()){
        request.reportingDate=op.reportDraft;request.reportingBase=op.base;
        request.reportingUpdates=Object.keys(op.extra).map(function(k){var v=op.extra[k],x=U.clone(op.targets[k]);x.value=v.value;x.observation={requested:v.requested,observed:v.observed};if(v.performance)x.performance=v.performance;return x;});
      }
      applying=true;endPreview();try{r=op.text?w.applyTextAutomation(request):w.applyTableAutomation(request);}finally{applying=false;}
      if(!r||r.ok===false){op.error=r&&r.error&&r.error.message||'Enregistrement refusé.';render();return;}
      state.op=null;state.step='grid';state.notice={tone:'success',text:'Performance de niveau enregistrée avec ses deux observations (Ctrl+Z pour annuler).'};render();afterApply();
    }
    function replaceCollisions() {
      var op = state.op, m = model();
      return op && op.kind === 'link' && op.seriesId ? op.cells.filter(function (k) { var b = m.byKey[k].binding; return b && b.seriesId && b.seriesId !== op.seriesId; }) : [];
    }
    function textCells() {
      var op = state.op, m = model();
      if (op && (op.text || op.formulaSource)) return [];   // champ de texte : la cible (sélection, curseur, champ) est explicite
      return op ? op.cells.filter(function (k) { var cell=m.byKey[k].cell,v=cell.value; return !(cell.formula&&cell.formula.sourceBindingId)&&!(op.results[k] && op.results[k].preserved) && (cell.formula || typeof v === 'string' && v.trim() !== ''); }) : [];
    }

    function unlink() {
      var m = model(), w = ws(), chosen = Array.isArray(state.confirmUnlink) ? state.confirmUnlink : state.sel;
      var keys = chosen.filter(function (k) { return m.byKey[k] && m.byKey[k].linked; });
      if (!keys.length || !w) return;
      var r = w.applyTableAutomation({ slideId: ctx().slideId, elementId: state.elementId,
        cells: keys.map(function (k) { return { row: m.byKey[k].row, col: m.byKey[k].col, unlink: true }; }) });
      state.confirmUnlink = false;
      state.notice = r && r.ok !== false
        ? { tone: 'success', text: keys.some(function(k){return m.byKey[k].cell.formula;})?'Source de formule retirée ; résultat recalculé selon l’expression (Ctrl+Z pour annuler).':keys.length + ' cellule(s) déliée(s) : leur dernière valeur reste affichée, en statique (Ctrl+Z pour annuler).' }
        : { tone: 'danger', text: (r && r.error && r.error.message) || 'Suppression refusée.' };
      render();
    }

    /* ======================================================================================================
       RENDU
       ==================================================================================================== */
    function render() {
      if (destroyed) return;
      var e = element();
      if (!e) { root.innerHTML = '<p class="dm-tdp-empty">Sélectionnez un tableau.</p>'; return; }
      var c = ctx(), m = model(), text = isText();
      if (!(state.step === 'dates' && useNew())) unmountDates();
      var scroll = root.querySelector('.dm-tdp-body'), keep = scroll ? scroll.scrollTop : 0, sameStep = root.getAttribute('data-step') === state.step;
      root.setAttribute('data-step', state.step);
      root.setAttribute('data-context', text ? 'text' : 'table');
      var steps = text ? STEPS_TEXT : STEPS;   // Phase 6 : texte sans mini-grille (Catalogue → Dates et format)
      var stepIdx = steps.map(function (s) { return s[0]; }).indexOf(state.step);
      var head = '<header class="dm-tdp-head"><div class="dm-tdp-head__row"><div class="dm-tdp-head__title">' +
        '<input class="dm-tdp-title" type="text" data-dm-ident="name" maxlength="' + C.LIMITS.nameMaxLength + '" aria-label="' + (text ? 'Nom de la zone de texte' : 'Nom du tableau') + '" title="' + (text ? 'Nom de la zone de texte' : 'Nom du tableau') + ' (modifiable)" placeholder="' + (text ? 'Zone de texte sans nom' : 'Tableau sans nom') + '" value="' + esc(e.name || '') + '">' +
        '</div>' +
        '<button type="button" class="dm-tdp-close" data-act="close">Fermer l’onglet</button></div>' +
        '<nav class="dm-tdp-nav" aria-label="Étapes"><ol class="dm-tdp-steps">' + steps.map(function (s, i) {
          var reachable = text ? !!state.op && (s[0] === 'catalog' || !!state.op.seriesId)
            : i === 0 || (state.op && (i === 1 ? state.op.kind === 'link' : (state.op.kind === 'dates' || !!state.op.seriesId)) && (i <= stepIdx || canResume()));
          return '<li><button type="button" class="dm-tdp-step' + (i === stepIdx ? ' is-on' : i < stepIdx ? ' is-done' : '') + '" data-step="' + s[0] + '"' +
            (i === stepIdx ? ' aria-current="step"' : '') + (reachable ? '' : ' disabled') + '><span>' + (i + 1) + '</span>' + s[1] + '</button></li>';
        }).join('') + '</ol><div class="dm-tdp-arrows">' +
        '<button type="button" class="dm-tdp-arrow" data-act="prev" title="Étape précédente" aria-label="Étape précédente"' + ((text ? state.step === 'grid' : stepIdx === 0) ? ' disabled' : '') + '>‹</button>' +
        '<button type="button" class="dm-tdp-arrow" data-act="next" title="Étape suivante" aria-label="Étape suivante"' +
        ((state.step === 'grid' && canResume()) || (state.step === 'catalog' && state.op && state.op.seriesId) ? '' : ' disabled') + '>›</button></div></nav></header>';
      if (state.navApplying && state.op && state.op.error) clearNavApply();
      var notice = (state.pendingNav && state.op && !text ? navConfirmHtml(m) : '') + (state.notice ? '<div class="dm-tdp-notice dm-tdp-notice--' + state.notice.tone + '" role="status">' + esc(state.notice.text) + '</div>' : '');
      var body = state.step === 'grid' ? (text ? textOverviewHtml(m) : gridHtml(m)) : state.step === 'catalog' ? catalogHtml() : datesHtml(m);
      var foot = state.step === 'grid' ? '' : state.step === 'catalog'
        ? '<footer class="dm-tdp-foot"><button type="button" class="dm-ui-btn" data-act="prev">' + (text ? '‹ Champs' : '‹ Grille') + '</button><button type="button" class="dm-ui-btn dm-ui-btn--primary" data-act="next"' + (state.op && state.op.seriesId ? '' : ' disabled') + '>' + (text ? 'Dates et format ›' : 'Choisir les dates ›') + '</button></footer>'
        : datesFooter(state.op, text);
      if (state.step === 'dates' && useNew()) foot = '<footer class="dm-tdp-foot dm-ds dm-ds-foot" data-ds-foot></footer>';
      var focusKey = focusSelector(document.activeElement);
      root.innerHTML = head + '<div class="dm-tdp-body">' + notice + body + '</div>' + (state.step === 'catalog' && DM.catalogSeries ? '<div data-cs-tray-slot></div>' : '') + foot;
      var nb = root.querySelector('.dm-tdp-body');
      if (sameStep) nb.scrollTop = keep;
      var again = focusKey && root.querySelector(focusKey);   // le focus clavier survit au rendu (même commande, même champ)
      if (again && !again.disabled) again.focus({ preventScroll: true });
      if (state.step === 'catalog') renderCatalogResults();
      if (state.step === 'catalog' && state.op && state.op.catalogBasket) {
        var next = root.querySelector('.dm-tdp-foot [data-act=next]');
        if (next) next.textContent = 'Choisir les dates (' + state.op.catalogBasket.selected.size + ') ›';
      }

      if (state.step === 'dates' && useNew()) mountDates();
      else if (state.step === 'dates') paintResults();
    }

    /** Sélecteur stable de l'élément ciblé par le focus (commande, champ, cellule), ou null hors de la sidebar. */
    function focusSelector(n) {
      if (!n || !root.contains(n) || n === root) return null;
      var action = n.getAttribute('data-act');
      if (action === 'cal-dir') return '[data-act="cal-dir"][data-dir="' + CSS.escape(n.dataset.dir) + '"]';
      if (action === 'cal-step') return '[data-act="cal-step"][data-step="' + CSS.escape(n.dataset.step) + '"]';
      if (action === 'cal-preset') return '[data-act="cal-preset"][data-n="' + CSS.escape(n.dataset.n) + '"][data-unit="' + CSS.escape(n.dataset.unit) + '"]';
      var attrs = ['data-act', 'data-input', 'data-cell', 'data-cell-mode', 'data-cell-n', 'data-cell-date', 'data-step', 'data-preset', 'data-universe', 'data-series', 'data-catalog-mode', 'data-catalog-path', 'data-cs-series', 'data-cs-toggle', 'data-cs-all', 'data-cs-remove', 'data-cs-action', 'data-dm-ident', 'data-target-field'];
      for (var i = 0; i < attrs.length; i++) {
        if (n.hasAttribute(attrs[i])) return '[' + attrs[i] + '="' + CSS.escape(n.getAttribute(attrs[i])) + '"]';
      }
      return null;
    }

    /* --- Page 1 : grille ------------------------------------------------------------------------------------- */
    function gridHtml(m) {
      var colors = seriesColors(m), linked = m.cells.filter(function (x) { return x.linked; }).length, q = norm(state.gridSearch).trim();
      var html = '<div class="dm-tdp-counts"><span class="dm-tdp-badge dm-tdp-badge--on">' + linked + ' reliée' + (linked > 1 ? 's' : '') + '</span>' +
        '<span class="dm-tdp-badge">' + (m.cells.length - linked) + ' non reliée' + (m.cells.length - linked > 1 ? 's' : '') + '</span>' +
        '<input class="dm-ui-input dm-tdp-gridsearch" type="search" data-input="grid-search" placeholder="Cellule ou ticker…" aria-label="Rechercher une cellule ou un ticker" value="' + esc(state.gridSearch) + '"></div>';
      html += '<div class="dm-tdp-matrix-scroll"><div class="dm-tdp-matrix" role="grid" aria-label="Cellules du tableau" style="grid-template-columns:38px repeat(' + m.cols + ',minmax(34px,1fr));grid-template-rows:26px repeat(' + m.rows + ',30px)">';
      html += '<button type="button" class="dm-tdp-axis" data-axis="all" style="grid-row:1;grid-column:1" title="Tout sélectionner" aria-label="Tout sélectionner">▦</button>';
      for (var c = 0; c < m.cols; c++) html += '<button type="button" class="dm-tdp-axis" data-axis="col" data-val="' + c + '" style="grid-row:1;grid-column:' + (c + 2) + '" title="Colonne C' + (c + 1) + '">C' + (c + 1) + '</button>';
      for (var r = 0; r < m.rows; r++) html += '<button type="button" class="dm-tdp-axis" data-axis="row" data-val="' + r + '" style="grid-row:' + (r + 2) + ';grid-column:1" title="Ligne L' + (r + 1) + '"' + '>L' + (r + 1) + '</button>';

      m.cells.forEach(function (x) {
        var b = x.binding, info = x.linked ? seriesInfo(b.seriesId) : null, ticker = x.linked ? (info && info.ticker) || String(b.seriesId).split('|')[1] || b.seriesId : '';
        var on = state.sel.indexOf(x.key) !== -1, found = q && (norm(x.name).indexOf(q) !== -1 || norm(ticker).indexOf(q) !== -1);
        var title = x.name + (x.linked ? ' · ' + (info ? info.label : b.seriesId) + ' · ' + TD.describe(b.dateRule) : ' · non reliée');
        html += '<button type="button" role="gridcell" class="dm-tdp-cell' + (x.linked ? ' is-linked' : '') + (on ? ' is-selected' : '') + (found ? ' is-found' : '') + (x.rowSpan > 1 || x.colSpan > 1 ? ' is-merged' : '') + '"' +
          ' data-cell="' + esc(x.key) + '" aria-pressed="' + on + '" aria-label="' + esc(title) + '" title="' + esc(title) + '"' +
          ' style="grid-row:' + (x.vr + 2) + ' / span ' + x.rowSpan + ';grid-column:' + (x.c + 2) + ' / span ' + x.colSpan + (x.linked ? ';--tdp-serie:' + colors[b.seriesId] : '') + '">' +
          (x.linked ? LINK_SVG + '<span class="dm-tdp-cell__ticker">' + esc(ticker) + '</span>' : '<span class="dm-tdp-cell__dot">·</span>') + '</button>';
      });
      html += '</div></div>';
      var ids = Object.keys(colors);
      if (ids.length) html += '<div class="dm-tdp-legend">' + ids.map(function (id) { var i = seriesInfo(id); return '<span><i style="background:' + colors[id] + '"></i>' + esc(i ? i.label : id) + '</span>'; }).join('') + '</div>';
      html += selectionHtml(m);
      return html;
    }
    function linkedCard(x, color) {
      var b = x.binding, info = seriesInfo(b.seriesId), o = b.observation;
      function action(a, label, cls) { return '<button type="button" class="dm-ui-btn dm-ui-btn--sm ' + (cls || '') + '" data-act="card-' + a + '" data-target-cell="' + esc(x.key) + '">' + label + '</button>'; }
      return '<article class="dm-tdp-linked-card" data-linked-cell="' + esc(x.key) + '" aria-label="Cellule liée ' + esc(x.name) + '">' +
        '<header><strong>' + esc(x.name) + '</strong><i aria-hidden="true" style="background:' + color + '"></i><strong>' + esc(info ? info.label : b.seriesId) + '</strong></header>' +
        '<table class="dm-tdp-kv"><tbody>' +
        '<tr><th>Description</th><td>' + esc(info && info.description ? info.description : 'Non renseignée') + '</td></tr>' +
        '<tr><th>Date demandée</th><td>' + esc(o ? TD.frDate(o.requested) : 'Non renseignée') + (b.dateRule ? ' · ' + esc(TD.describe(b.dateRule)) : '') + '</td></tr>' +
        '<tr><th>Date observée</th><td>' + esc(o ? TD.frDate(o.observed) : 'Non renseignée') + '</td></tr>' +
        '<tr><th>Valeur brute</th><td>' + esc(x.cell.value === null ? '—' : String(x.cell.value)) + '</td></tr></tbody></table>' +
        '<div class="dm-tdp-card-actions">' + action('link', 'Remplacer') + action('dates', 'Dates') + action('unlink', 'Délier') +
        action('delete', '<svg width="12" height="12" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/></svg> Supprimer', 'dm-tdp-card-delete') + '</div></article>';
    }
    function selectionHtml(m) {
      var keys = state.sel.filter(function (k) { return m.byKey[k]; }), linkedKeys = keys.filter(function (k) { return m.byKey[k].linked; });
      var html = '<section class="dm-tdp-selbox" aria-label="Sélection">';
      if (!keys.length) html += '<p class="dm-tdp-muted">Aucune cellule sélectionnée.</p>';
      else {
        html += '<p><strong>' + (keys.length === 1 ? esc(m.byKey[keys[0]].name) : keys.length + ' cellules') + '</strong> · ' +
          (linkedKeys.length ? linkedKeys.length + ' reliée(s)' : 'non reliée' + (keys.length > 1 ? 's' : '')) + '</p>';
      }
      var colors = seriesColors(m);
      linkedKeys.forEach(function (k) { var x = m.byKey[k]; html += linkedCard(x, colors[x.binding.seriesId]); });
      html += '<div class="dm-tdp-actions"><button type="button" class="dm-ui-btn dm-ui-btn--primary" data-act="link"' + (keys.length ? '' : ' disabled') + '>' + (keys.length===1&&m.byKey[keys[0]].cell.formula&&DM.formulaSource&&DM.formulaSource.enabled()?'Associer / modifier la source de la formule':linkedKeys.length ? 'Relier / remplacer une donnée' : 'Relier une donnée') + '</button>' +
        '<button type="button" class="dm-ui-btn" data-act="dates"' + (linkedKeys.length ? '' : ' disabled') + '>Modifier uniquement les dates</button>' +
        '<button type="button" class="dm-ui-btn dm-ui-btn--ghost" data-act="ask-unlink"' + (linkedKeys.length ? '' : ' disabled') + '>Délier</button>' +
        '<button type="button" class="dm-ui-btn dm-ui-btn--ghost" data-act="delete-linked"' + (linkedKeys.length ? '' : ' disabled') + '>Supprimer les cellules liées</button></div>' +
        '<button type="button" class="dm-ui-btn dm-ui-btn--ghost dm-tdp-refresh" data-act="refresh"' + (m.cells.some(function (x) { return x.linked; }) ? '' : ' disabled') + ' title="Relire les données de toutes les cellules liées, puis valider leurs dates">Actualiser les données liées</button>';
      if (state.confirmUnlink && linkedKeys.length) {
        var unlinkCount = Array.isArray(state.confirmUnlink) ? state.confirmUnlink.length : linkedKeys.length;
        html += '<div class="dm-tdp-confirm" role="alertdialog" aria-label="Confirmer"><p>Délier ' + unlinkCount + ' cellule(s) ? '+(Array.isArray(state.confirmUnlink)&&state.confirmUnlink.some(function(k){return m.byKey[k].cell.formula;})?'La source de formule sera retirée ; le résultat sera recalculé et pourra afficher #SOURCE!.':'Leur valeur actuelle reste affichée, sans mise à jour.')+'</p>' +
          '<button type="button" class="dm-ui-btn dm-ui-btn--danger" data-act="unlink">Délier</button><button type="button" class="dm-ui-btn" data-act="no-unlink">Annuler</button></div>';
      }
      return html + '</section>';
    }

    /* --- Phase 6 : accueil d'une zone de texte (cartes des champs) ------------------------------------------------ */
    function textOverviewHtml(m) {
      var autos = m.cells.filter(function (x) { return x.isDate || x.linked; }).length, manual = m.cells.length - autos, colors = seriesColors(m);
      var html = '<div class="dm-tdp-counts"><span class="dm-tdp-badge dm-tdp-badge--on">' + autos + ' automatisé' + (autos > 1 ? 's' : '') + '</span>' +
        (manual ? '<span class="dm-tdp-badge">' + manual + ' manuel' + (manual > 1 ? 's' : '') + '</span>' : '') + '</div>';
      html += '<section class="dm-tdp-selbox" aria-label="Champs dynamiques du texte">';
      if (!m.cells.length) html += '<p class="dm-tdp-muted">Aucun champ dynamique dans cette zone de texte.</p>';
      m.cells.forEach(function (x) { html += fieldCard(x, x.isDate ? '#7b61d9' : x.linked ? colors[x.binding.seriesId] : '#98a2b3'); });
      var cf = state.confirmField, cx = cf && m.byKey[cf.key];
      if (cx) {
        html += '<div class="dm-tdp-confirm" role="alertdialog" aria-label="Confirmer"><p>' + (cf.action === 'unlink'
          ? 'Délier ' + esc(cx.name) + ' ? Sa valeur affichée « ' + esc(U.formatTextField(cx.field)) + ' » reste dans le texte, sans mise à jour.'
          : 'Supprimer ' + esc(cx.name) + ' et sa valeur « ' + esc(U.formatTextField(cx.field)) + ' » ? Le reste du texte est conservé.') + '</p>' +
          '<button type="button" class="dm-ui-btn dm-ui-btn--danger" data-act="field-confirm">' + (cf.action === 'unlink' ? 'Délier' : 'Supprimer') + '</button>' +
          '<button type="button" class="dm-ui-btn" data-act="field-no">Annuler</button></div>';
      }
      html += '</section><div class="dm-tdp-help-row"><p class="dm-tdp-muted">Ajouter un champ : double-cliquez dans le texte, sélectionnez une valeur, puis « Données ».</p>' +
        help('add-field', 'Ajouter un champ', 'Sélectionnez une date ou un nombre pour le remplacer par une valeur automatisée, ou placez simplement le curseur pour insérer un champ à cet endroit. Le reste de la phrase et sa mise en forme ne changent pas.') + '</div>';
      return html;
    }
    function fieldCard(x, color) {
      var b = x.binding, info = x.isDate ? DATE_INFO : x.linked ? seriesInfo(b.seriesId) : null;
      var rule = x.isDate ? x.field.dateRule : x.linked ? b.dateRule : null, o = x.isDate ? { requested: x.field.value, observed: x.field.value } : x.linked ? b.observation : null;
      function action(a, label, cls) { return '<button type="button" class="dm-ui-btn dm-ui-btn--sm ' + (cls || '') + '" data-act="field-' + a + '" data-target-field="' + esc(x.key) + '">' + label + '</button>'; }
      var source = x.isDate ? 'Date (Trame)' : x.linked ? (info ? info.label : b.seriesId) : 'Valeur manuelle';
      return '<article class="dm-tdp-linked-card" data-field-card="' + esc(x.key) + '" aria-label="' + esc(x.name) + '">' +
        '<header><strong>' + esc(x.name) + '</strong><i aria-hidden="true" style="background:' + color + '"></i><strong>' + esc(source) + '</strong></header>' +
        '<table class="dm-tdp-kv"><tbody>' +
        '<tr><th>Description</th><td>' + esc(info && info.description ? info.description : x.linked || x.isDate ? 'Non renseignée' : 'Saisie manuelle, sans source') + '</td></tr>' +
        '<tr><th>Date demandée</th><td>' + esc(o && o.requested ? TD.frDate(o.requested) : 'Non renseignée') + (rule ? ' · ' + esc(TD.describe(rule)) : '') + '</td></tr>' +
        '<tr><th>Date observée</th><td>' + esc(o && o.observed ? TD.frDate(o.observed) : 'Non renseignée') + '</td></tr>' +
        '<tr><th>Valeur brute</th><td>' + esc(x.field.value === null ? '—' : String(x.field.value)) + '</td></tr>' +
        '<tr><th>Affichage</th><td>' + esc(U.formatTextField(x.field)) + '</td></tr></tbody></table>' +
        '<div class="dm-tdp-card-actions">' + action('edit', x.linked || x.isDate ? 'Modifier' : 'Automatiser') + (x.linked || x.isDate ? action('link', 'Remplacer') : '') + action('unlink', 'Délier') +
        action('delete', '<svg width="12" height="12" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/></svg> Supprimer', 'dm-tdp-card-delete') + '</div></article>';
    }

    /* --- Page 2 : catalogue ----------------------------------------------------------------------------------- */
    function catalogHtml() {
      var cat = state.catalog, op = state.op, N = DM.catalogNavigation;
      var html = '<div class="dm-catalog-search-row"><div class="dm-tdp-search"><input class="dm-ui-input" type="search" data-input="catalog-search" placeholder="Rechercher : nom, ticker, champ, univers…" aria-label="Rechercher une série" value="' + esc(cat.query) + '">' +
        '<span class="dm-tdp-pending" data-tdp-pending' + (cat.query === cat.applied ? ' hidden' : '') + '>…</span></div>' + (N ? N.switchHtml(cat) : '') + '</div>' +
        '<label class="dm-tdp-regex"><input type="checkbox" data-input="catalog-regex"' + (cat.regex ? ' checked' : '') + '> Regex <span class="dm-tdp-muted">(ex. ^WLSN)</span></label>';
      if (state.op && state.op.error) html += '<p class="dm-tdp-notice dm-tdp-notice--danger" role="alert">' + esc(state.op.error) + '</p>';
      if (op && op.ignored) html += '<p class="dm-tdp-muted">' + op.ignored + ' cellule(s) de la sélection ignorée(s).</p>';
      var compact = !!cat.universe || !!cat.query.trim(), dateOn = isText() && !!(op && op.seriesId === DATE_SOURCE);
      var seriesOn = isText() && !!(op && op.seriesId && op.seriesId !== DATE_SOURCE);
      var choices = isText() ? '<div class="dm-cal-choices" role="group" aria-label="Type d’automatisation"><button type="button" class="dm-cal-choice dm-tdp-universe dm-tdp-universe--date' + (dateOn ? ' is-on' : '') + '" data-act="pick-date" data-universe="' + DATE_SOURCE + '" aria-pressed="' + dateOn + '"><strong>Automatisation de date</strong><span>Date interne Trame<br>Passé, aujourd’hui ou futur</span></button><button type="button" class="dm-cal-choice' + (seriesOn ? ' is-on' : '') + '" data-act="pick-series" aria-pressed="' + seriesOn + '"><strong>Automatisation de série</strong><span>Valeur ou performance<br>Source DataLoader</span></button></div>' : '';
      if (dateOn) return choices + '<div class="dm-cal-datecard"><strong>Date (Trame)</strong><p>Aujourd’hui ou date relative, sans série historique. Aucune observation financière n’est lue.</p></div>';
      var dateCard = '';
      if ((cat.status === 'loading' || cat.status === 'idle') && !cat.data) return choices + html + '<p class="dm-tdp-muted" role="status">Chargement du catalogue du DataLoader… (jusqu’à une vingtaine de secondes la première fois)</p>';
      if (cat.status === 'error') return choices + html + '<div class="dm-tdp-notice dm-tdp-notice--danger" role="alert">Catalogue indisponible : ' + esc(cat.error) + ' <button type="button" class="dm-ui-btn dm-ui-btn--sm" data-act="retry">Réessayer</button></div>';
      html = choices + html + '<div data-catalog-navigation></div>';
      var unis = universesInfo();
      html += '<div class="dm-tdp-universes' + (compact ? ' is-compact' : '') + '" role="list">' + dateCard + unis.map(function (u) {
        var on = cat.universe === u.id;
        return '<button type="button" role="listitem" class="dm-tdp-universe' + (on ? ' is-on' : '') + '" data-universe="' + esc(u.id) + '" aria-pressed="' + on + '">' +
          '<strong>' + esc(u.label) + '</strong>' + (compact ? '' : '<span>' + (u.status === 'error' && !u.count ? 'Disponibilité inconnue' : u.count + ' séries') + (u.fields.length ? ' · ' + esc(u.fields.slice(0, 4).join(', ')) + (u.fields.length > 4 ? '…' : '') : '') + '</span>' +
          (u.end ? '<span>jusqu’au ' + esc(TD.frDate(String(u.end).slice(0, 10))) + '</span>' : '') + (u.description ? '<span>' + esc(u.description) + '</span>' : '') + refreshHtml(u.refreshed)) + '</button>';
      }).join('') + '</div>' + (dateOn ? '<p class="dm-tdp-muted" role="status">Date interne choisie : réglez la règle et le format à l’étape suivante.</p>' : '') + '<div data-tdp-results></div>';
      return html;
    }
    function renderCatalogResults() {
      var slot = root.querySelector('[data-tdp-results]');
      if (!slot) return;
      var cat = state.catalog, op = state.op, list = searchSeries();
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
      var html = '<p class="dm-tdp-muted" role="status">' + list.length + ' série(s)' + (list.length > shown.length ? ', ' + shown.length + ' affichées' : '') + '</p>' +
        '<div class="dm-tdp-results"><table><thead><tr><th>Ticker</th><th>Début</th><th>Fin</th><th>Fréquence</th></tr></thead><tbody>' +
        shown.map(function (s) {
          var md = s.metadata || {};
          return '<tr class="' + (s.seriesId === chosen ? 'is-chosen' : '') + '" data-series="' + esc(s.seriesId) + '" tabindex="0" aria-selected="' + (s.seriesId === chosen) + '" title="' + esc(s.universeId + ' · ' + s.field) + '">' +
            '<td><strong>' + esc(s.ticker) + '</strong><br><span>' + esc(s.description || s.label || 'Non renseignée') + '</span></td>' +
            '<td>' + esc(md.coverageStart ? TD.frDate(md.coverageStart) : '—') + '</td><td>' + esc(md.coverageEnd ? TD.frDate(md.coverageEnd) : '—') + '</td>' +
            '<td>' + esc(freqText(md.observationFrequency)) + refreshHtml(md.lastRefreshAt) + '</td></tr>';
        }).join('') + '</tbody></table></div>' +
        (list.length > shown.length ? '<button type="button" class="dm-ui-btn dm-ui-btn--sm" data-act="more">Afficher plus</button>' : '');
      slot.innerHTML = html;
    }

    /* --- Page 3 : dates ---------------------------------------------------------------------------------------- */
    /* P10-26 : étape Dates des TABLEAUX refondue (POC n°19) — composant DM.tableDatesStep ; le texte (Phase 6) et PERF_SOURCE gardent l'ancienne page. */
    var dsComp = null;
    function useNew() { var op = state.op; return !!(op && !op.text && !op.formulaSource && DM.tableDatesStep && DM.dateSelection); }
    function unmountDates() { if (dsComp) { dsComp.destroy(); dsComp = null; } }
    function existingSpec(binding) {
      var DSel = DM.dateSelection, p = binding && binding.performance;
      if (p && DM.periodPerformance && DM.periodPerformance.specOf) return DM.periodPerformance.specOf(binding);
      if (binding && binding.dateRule && !p && ['report', 'latest', 'ytd', 'fixed', 'offset'].indexOf(binding.dateRule.kind) >= 0) {
        var spec = DSel.fromRules(binding.dateRule, null, false, undefined), info = seriesInfo(binding.seriesId);
        spec.threshold = TD.tolerance(info && info.metadata ? info.metadata.observationFrequency : null);
        return spec;
      }
      return null;
    }
    function dsSource(info) {
      var md = info && info.metadata || {}, field = String(info && info.field || '').toLowerCase();
      return { kind: field === 'nav' || field === 'vl' ? 'nav_level' : 'price_level', currency: /^[A-Z]{3}$/.test(md.currency || '') ? md.currency : 'UNKNOWN', distributions: 'unknown', sameSeries: true };
    }
    function mountDates() {
      var op = state.op, m = model(), body = root.querySelector('[data-ds-body]'), foot = root.querySelector('[data-ds-foot]');
      if (!body || !foot || !m) return;
      unmountDates();
      op.refMode = 'report';
      var firstInfo = seriesInfo(cellSeries(op.cells[0])), fallback = DM.dateSelection.defaultSpec();
      fallback.perf = op.kind === 'link';   // D5 : nouveau lien = mode initial du POC (Performances ON) ; cellule déjà liée sans règle = niveau, jamais transformée en performance
      fallback.threshold = TD.tolerance(firstInfo && firstInfo.metadata ? firstInfo.metadata.observationFrequency : null);
      var cells = op.cells.map(function (k) {
        var x = m.byKey[k], sid = cellSeries(k), info = seriesInfo(sid), md = info && info.metadata || {};
        var spec = (op.kind === 'dates' && existingSpec(x.binding)) || op.seriesSpecs && op.seriesSpecs[specKey(k)] || U.clone(fallback);
        if (op.catalogueBatch && !(op.seriesSpecs && op.seriesSpecs[specKey(k)])) { spec.perf = false; spec.threshold = TD.tolerance(md.observationFrequency); }
        return { key: k, name: x.name, seriesId: sid, label: info ? info.ticker + ' · ' + info.field : String(sid || 'Source non définie'), frequency: md.observationFrequency, equity: DM.dateSelection.isEquity(info), source: dsSource(info),
          spec: U.clone(spec) };
      });
      if (op.catalogueBatch && !op.dsState) {
        op.dsState = { common: U.clone(cells[0].spec), overrides: {}, scope: cells[0].key, inspect: cells[0].key, advanced: false, full: false, preview: false };
        cells.forEach(function (c) { op.dsState.overrides[c.key] = U.clone(c.spec); });
      }
      dsComp = DM.tableDatesStep.create({
        body: body, foot: foot, cells: cells, saved: op.dsState || null, isPreview: function () { return !!(state.op && state.op.preview); },
        readPoints: function (sid, fresh) { var f = fresh || !op.read[sid]; op.read[sid] = true; return trackRead(op, sid, host.points(sid, f)); },   // 1re lecture d'une opération = données FRAÎCHES (comme l'ancienne étape), remontages = même lecture
        onChange: function (list) {
          if (!state.op || state.op !== op) return;
          op.evals = op.evals || {}; op.specs = op.specs || {};
          list.forEach(function (it) {
            var ev = it.ev || { pending: true }, res;
            op.evals[it.key] = ev; op.specs[it.key] = it.spec;
            if (op.catalogueBatch) { op.seriesSpecs = op.seriesSpecs || {}; op.seriesSpecs[specKey(it.key)] = U.clone(it.spec); }
            if (ev.pending) res = { pending: true };
            else if (ev.value === null || ev.value === undefined) res = { error: (ev.errors && ev.errors[0]) || 'Résultat indisponible.' };
            else {
              res = { value: ev.value, requested: ev.observation.requested, observed: ev.observation.observed, gapDays: DM.dateSelection.diff(ev.observation.observed, ev.observation.requested) };
              if (ev.performance) res.performance = ev.performance;
              if (ev.confirmations && ev.confirmations.length) res.confirmable = true;
              if (ev.notes && ev.notes.length) res.warning = ev.notes.join(' ');
            }
            op.results[it.key] = res;
            op.drafts[it.key] = it.spec.perf ? ev.rules && ev.rules.end || { kind: 'report' } : ev.rules && ev.rules.start || { kind: 'report' };
          });
          op.dsState = dsComp ? dsComp.state : op.dsState;
          if (op.preview) pushPreview();
        }
      });
      op.dsState = dsComp.state;
      if (op.dsSig0 === undefined) op.dsSig0 = dsSignature(op);   // P12-09 : réglages à l'ouverture des Dates
    }
    var CAL_PRESETS = [['1J', 1, 'days'], ['5J', 5, 'days'], ['1S', 1, 'weeks'], ['15J', 15, 'days'], ['1M', 1, 'months'], ['3M', 3, 'months'], ['6M', 6, 'months'], ['1A', 1, 'years'], ['5A', 5, 'years'], ['10A', 10, 'years']];
    // Présentation des anciennes règles sans modifier le brouillon enregistré.
    function calendarView(d) {
      if (d.kind === 'offset' && d.n >= 1) return { direction: 'past', n: d.n, unit: d.unit };
      if (d.kind === 'report') return { direction: 'present' };
      return d;
    }
    function setCalendar(patch, typing) {
      var op = state.op, k = op.cells[0], cur = calendarView(op.drafts[k]);
      var direction = patch.direction || cur.direction || 'present';
      var offset = op.calendarOffset || { n: 1, unit: 'days' };
      if (cur.direction && cur.direction !== 'present') offset = { n: cur.n, unit: cur.unit };
      if (direction === 'present') {
        op.calendarOffset = offset;
        op.drafts[k] = { kind: 'calendar', direction: 'present' };
      } else {
        op.drafts[k] = { kind: 'calendar', direction: direction,
          n: patch.n !== undefined ? patch.n : offset.n, unit: patch.unit || offset.unit };
      }
      op.edited[k] = true;
      op.error = null;
      if (!typing) render();
      recompute();
    }
    function textPreviewHtml(op) {
      return '<div class="previewrow"><span>Visualiser sur la slide</span><button type="button" class="toggle" role="switch" aria-label="Visualiser sur la slide" aria-checked="' + op.preview + '" data-act="preview"></button></div>';
    }
    function datesFooter(op, text) {
      var calendar = text && op.seriesId === DATE_SOURCE;
      var label = op.returnTrial ? (persistentReturns() ? 'Enregistrer la performance' : 'Essai non enregistrable')
        : text ? 'Valider ✓' : 'Valider et revenir à la grille ✓';
      var actions = '<button type="button" class="dm-ui-btn" data-act="cancel">Annuler</button>' +
        '<button type="button" class="dm-ui-btn dm-ui-btn--primary" data-act="apply"' +
        (op.returnTrial && !persistentReturns() ? ' disabled' : '') + '>' + label + '</button>';
      if (calendar) {
        return '<footer class="dm-tdp-foot dm-ds dm-cal-foot"><div class="result dm-cal-output" role="status">' +
          '<span class="cap">Date affichée dans le texte</span><strong data-result="' + esc(op.cells[0]) + '">—</strong></div>' +
          textPreviewHtml(op) + '<div class="dm-cal-actions">' + actions + '</div></footer>';
      }
      return '<footer class="dm-tdp-foot' + (text ? ' dm-tdp-text-foot' : '') + '">' + actions + '</footer>';
    }
    function calendarDatesHtml() {
      var op = state.op, rule = op.drafts[op.cells[0]], d = calendarView(rule);
      var relative = d.direction && d.direction !== 'present';
      var legacy = rule.kind === 'fixed' ? 'Date fixe conservée · ' + TD.frDate(rule.date)
        : rule.kind === 'ytd' ? 'Règle YTD conservée · 31/12 de l’année précédente' : '';
      var dirs = [['past', 'Passé'], ['present', 'Aujourd’hui'], ['future', 'Futur']];
      var html = '<div class="dm-ds dm-ds--text">' +
        (op.error ? '<div class="dm-tdp-notice dm-tdp-notice--danger" role="alert">' + esc(op.error) + '</div>' : '') +
        '<section class="modecard"><div class="boundcard dm-cal-reference"><div><span class="cap">Date de référence</span><b>' +
        esc(TD.frDate(TD.parisToday())) + '</b></div><span class="muted small">Europe/Paris</span></div>' +
        '<h3 class="label" tabindex="-1" data-cal-title>Date à afficher</h3>' +
        (legacy ? '<p class="hint" role="status">' + esc(legacy) + '</p>' : '') +
        '<div class="seg" role="group" aria-label="Direction">' + dirs.map(function (x) {
          var on = d.direction === x[0];
          return '<button type="button" data-act="cal-dir" data-dir="' + x[0] + '" aria-pressed="' + on + '"' + (on ? ' class="active"' : '') + '>' + x[1] + '</button>';
        }).join('') + '</div>';
      if (relative) {
        html += '<div class="section field"><label for="dm-cal-n">Décalage</label><div class="dm-cal-quantity">' +
          '<div class="dm-cal-stepper"><button type="button" data-act="cal-step" data-step="-1" aria-label="Diminuer">−</button>' +
          '<input id="dm-cal-n" type="number" min="1" max="' + TD.MAX_N + '" step="1" inputmode="numeric" data-input="cal-n" aria-label="Décalage" value="' + (Number.isInteger(d.n) ? d.n : '') + '">' +
          '<button type="button" data-act="cal-step" data-step="1" aria-label="Augmenter">+</button></div>' +
          '<select data-input="cal-unit" aria-label="Unité du décalage">' +
          [['days', 'Jours calendaires'], ['weeks', 'Semaines'], ['months', 'Mois'], ['years', 'Années']].map(function (u) { return opt(u[0], u[1], d.unit); }).join('') +
          '</select></div></div><div class="presets dm-cal-shortcuts" role="group" aria-label="Raccourcis de décalage">' + CAL_PRESETS.map(function (p) {
            return '<button type="button" data-act="cal-preset" data-n="' + p[1] + '" data-unit="' + p[2] + '">' + p[0] + '</button>';
          }).join('') + '</div>';
      }
      html += '</section><section class="chartbox dm-cal-timeline" aria-label="Frise de la date relative">' +
        '<div class="row"><strong>Frise de la date</strong><span class="muted small" data-cal-gap></span></div>' +
        '<div class="dm-cal-dates">' + dirs.map(function (x) { return '<span>' + x[1] + '</span>'; }).join('') + '</div>' +
        '<div class="dm-cal-track" data-cal-track aria-hidden="true"><i></i><i></i><i></i></div>' +
        '<div class="dm-cal-dates">' + dirs.map(function (x) { return '<strong data-cal-date="' + x[0] + '"></strong>'; }).join('') + '</div></section>' + formatHtml();
      return html + '</div>';
    }
    function paintCalendar(res) {
      var track = root.querySelector('[data-cal-track]');
      if (!track) return;
      var op = state.op, d = calendarView(op.drafts[op.cells[0]]);
      var now = TD.parisToday(), date = res && !res.pending && !res.error ? res.value : null;
      var dir = date ? date < now ? 'past' : date > now ? 'future' : 'present' : '';
      track.dataset.dir = dir;
      if (date) {
        Array.prototype.forEach.call(root.querySelector('[data-input=fmt-pattern]').options, function (opt) {
          opt.textContent = U.formatTextField({ value: date, format: { kind: 'date', decimals: 0, currency: null, pattern: opt.value } });
        });
      }
      root.querySelector('[data-cal-date=present]').textContent = TD.frDate(now);
      ['past', 'future'].forEach(function (side) {
        root.querySelector('[data-cal-date=' + side + ']').textContent = dir === side ? TD.frDate(date) : '';
      });
      var units = { days: ['jour', 'jours'], weeks: ['semaine', 'semaines'], months: ['mois', 'mois'], years: ['an', 'ans'] };
      root.querySelector('[data-cal-gap]').textContent = d.direction && d.direction !== 'present' && date && units[d.unit]
        ? (d.direction === 'past' ? '−' : '+') + d.n + ' ' + units[d.unit][d.n === 1 ? 0 : 1] : '';
      root.querySelectorAll('[data-act=cal-preset]').forEach(function (button) {
        var on = Number(button.dataset.n) === d.n && button.dataset.unit === d.unit;
        button.classList.toggle('active', on);
        button.setAttribute('aria-pressed', String(on));
      });
    }
    function datesHtml(m) {
      if (useNew()) {
        // D6 : règles de modification existantes conservées — remplacer une liaison, un texte ou une formule exige toujours la confirmation de l'opération
        var col = replaceCollisions(), tx = textCells(), names = function (ks) { return esc(ks.map(function (k) { return m.byKey[k].name; }).slice(0, 6).join(', ')) + (ks.length > 6 ? '…' : ''); };
        return (state.op.error ? '<div class="dm-tdp-notice dm-tdp-notice--danger" role="alert" data-ds-error>' + esc(state.op.error) + '</div>' : '') +
          (col.length ? '<label class="dm-tdp-check dm-tdp-warn"><input type="checkbox" data-input="confirm-replace"' + (state.op.confirmReplace ? ' checked' : '') + '> Remplacer la source de ' + col.length + ' cellule(s) déjà reliée(s) (' + names(col) + ')</label>' : '') +
          (tx.length ? '<label class="dm-tdp-check dm-tdp-warn"><input type="checkbox" data-input="confirm-text"' + (state.op.confirmText ? ' checked' : '') + '> Remplacer le texte de ' + tx.length + ' cellule(s) (' + names(tx) + ')</label>' : '') +
          '<div class="dm-ds" data-ds-body></div>';
      }
      var op = state.op, c = ctx(), src = op.kind === 'link' ? seriesInfo(op.seriesId) : null, text = !!op.text;
      if (text && op.seriesId === DATE_SOURCE) return calendarDatesHtml();
      // Phase 6 : texte — la date du reporting n'est modifiable ici que si elle n'existe pas encore (sinon : depuis un tableau)
      var reportEditable = !text || !c.reportingDate;
      var html = '<p class="dm-tdp-summary"><strong>' + (op.cells.length === 1 ? esc(m.byKey[op.cells[0]].name) : op.cells.length + ' cellules') + '</strong> · ' +
        (op.kind === 'link' ? 'Source : ' + esc(src ? src.label : op.seriesId) : 'Sources existantes conservées') + (op.ignored ? ' · ' + op.ignored + ' ignorée(s)' : '') + '</p>';
      if (DM.periodReturnTrial && (op.returnTrial || op.cells.every(function (k) { return DM.periodReturnTrial.eligible(seriesInfo(cellSeries(k))); }))) {
        html += '<label class="dm-tdp-check"><input type="checkbox" data-input="return-trial"' + (op.returnTrial ? ' checked' : '') + (op.formulaSource?' disabled':'') + '> ' + (op.formulaSource?'Source de PERF_SOURCE · formule conservée':persistentReturns() ? 'Performance de période · variation du niveau' : 'Essai de variation du niveau · non enregistré') + '</label>';
      }
      if (op.returnTrial) return text ? '<div class="dm-ds dm-ds--text dm-ds--series">' + html + returnTrialHtml() + '</div>' : html + returnTrialHtml();
      // P10-26 (D2) : ancre automatique = date du jour à Paris ; plus de choix « date du reporting / autre date de départ » ni de date du reporting modifiable
      if (op.refMode !== 'report') op.refMode = 'report';
      html += '<div class="dm-tdp-field"><div class="dm-tdp-help-row"><span class="dm-tdp-label">Référence</span>' + help('reference', 'Référence', 'Règles relatives calculées depuis la date du jour à Paris, à chaque actualisation ; jours calendaires, week-ends inclus. Sans observation ce jour-là : la précédente, dans la limite de son ancienneté. Pour une date figée, choisissez « Date précise ».') + '</div>' +
        '<span class="dm-tdp-report-fixed" data-report-fixed>' + esc(TD.anchorLabel ? TD.anchorLabel() : 'Aujourd’hui à Paris') + ' · ' + esc(TD.frDate(TD.parisToday())) + '</span></div>';
      html += '<div class="dm-tdp-field"><div class="dm-tdp-help-row"><span class="dm-tdp-label">Choix rapide' + (op.cells.length > 1 ? ' · toutes les cellules' : '') + '</span>' + help('presets', 'Choix rapide', 'Applique une règle aux cellules sélectionnées. YTD vise le 31 décembre précédent, sans calcul de performance. Les décalages conservent la fin du mois. Dernière disponible utilise la dernière observation sans inventer de valeur.') + '</div><div class="dm-tdp-presets">' +
        PRESETS.map(function (p) { return '<button type="button" class="dm-tdp-chip" data-preset="' + p[0] + '"' + (p[0] === 'latest' && (op.refMode === 'mixed' || op.seriesId === DATE_SOURCE) ? ' disabled' : '') + '>' + p[1] + '</button>'; }).join('') + '</div></div>';
      if (op.cells.length > 1) {
        var d = op.dist;
        html += '<div class="dm-tdp-field dm-tdp-dist"><div class="dm-tdp-help-row"><span class="dm-tdp-label">Répartition</span>' + help('distribution', 'Répartition', 'Choisissez la direction et le pas, puis cliquez un choix rapide : il sert de date de départ.') + '</div><div class="dm-tdp-row">' +
          '<select class="dm-ui-input" data-input="dist-mode" aria-label="Répartition">' + opt('same', 'Même date partout', d.mode) + opt('cols', 'Une date par colonne →', d.mode) +
          opt('rows', 'Une date par ligne ↓', d.mode) + opt('sequence', 'Cellule par cellule', d.mode) + '</select>' +
          (d.mode === 'same' ? '' : '<span class="dm-tdp-muted">pas</span><input class="dm-ui-input dm-tdp-num" inputmode="numeric" data-input="dist-step" aria-label="Pas" value="' + esc(d.step) + '">' +
            '<select class="dm-ui-input" data-input="dist-unit" aria-label="Unité du pas">' + opt('days', 'jour(s)', d.unit) + opt('months', 'mois', d.unit) + opt('years', 'an(s)', d.unit) + '</select>' +
            '<select class="dm-ui-input" data-input="dist-order" aria-label="Sens">' + opt('desc', 'récent → ancien', d.order) + opt('asc', 'ancien → récent', d.order) + '</select>') +
          '</div></div>';
      }
      if (op.error) html += '<div class="dm-tdp-notice dm-tdp-notice--danger" role="alert">' + esc(op.error) + '</div>';
      html += '<div class="dm-tdp-field"><div class="dm-tdp-help-row"><span class="dm-tdp-label">' + (text ? 'Date du champ' : op.cells.length === 1 ? 'Date de la cellule' : 'Dates par cellule') + '</span>' +
        (text ? help('cells', 'Date du champ', op.seriesId === DATE_SOURCE ? 'La date affichée est calculée par Trame depuis la règle : aucune donnée financière n’est lue. YTD vise le 31 décembre précédent ; « 5 jours » = 5 jours calendaires.' : 'Valeur brute du DataLoader à la date demandée. Sans observation ce jour-là : la précédente, dans la limite de son ancienneté ; jamais une observation future. YTD est une date, pas un calcul de performance.')
          : help('cells', 'Dates par cellule', 'Chaque cellule conserve sa source et son format. La date observée et la valeur brute sont indiquées sous sa règle. Une observation future n’est jamais utilisée. Les erreurs restent visibles et doivent être résolues avant validation.')) + '</div><div class="dm-tdp-dates" role="list">' +
        op.cells.map(function (k) { return '<div class="dm-tdp-date" role="listitem" data-row-key="' + esc(k) + '">' + dateRowInner(m, k) + '</div>'; }).join('') + '</div></div>';
      var collisions = replaceCollisions(), texts = textCells(), textFormat = text ? [] : op.cells.filter(function (k) { return cellFormatKind(m, k) === 'text'; });
      if (collisions.length && text) html += '<label class="dm-tdp-check dm-tdp-warn"><input type="checkbox" data-input="confirm-replace"' + (op.confirmReplace ? ' checked' : '') + '> Remplacer la source actuelle du champ (' + esc((seriesInfo(m.byKey[collisions[0]].binding.seriesId) || {}).label || m.byKey[collisions[0]].binding.seriesId) + ')</label>';
      else if (collisions.length) html += '<label class="dm-tdp-check dm-tdp-warn"><input type="checkbox" data-input="confirm-replace"' + (op.confirmReplace ? ' checked' : '') + '> Remplacer la source de ' + collisions.length + ' cellule(s) déjà reliée(s) (' + esc(collisions.map(function (k) { return m.byKey[k].name; }).slice(0, 6).join(', ')) + (collisions.length > 6 ? '…' : '') + ')</label>';
      if (text && op.mixedStyle) html += '<label class="dm-tdp-check dm-tdp-warn"><input type="checkbox" data-input="confirm-style"' + (op.confirmStyle ? ' checked' : '') + '> La sélection a plusieurs mises en forme : le champ prendra celle de son premier caractère</label>';
      if (texts.length) html += '<label class="dm-tdp-check dm-tdp-warn"><input type="checkbox" data-input="confirm-text"' + (op.confirmText ? ' checked' : '') + '> Remplacer le texte de ' + texts.length + ' cellule(s) (' + esc(texts.map(function (k) { return m.byKey[k].name; }).slice(0, 6).join(', ')) + ')</label>';
      if (texts.length || collisions.length) html += '<div class="dm-tdp-help-row"><span class="dm-tdp-muted">Confirmation de remplacement</span>' + help('replace', 'Confirmation de remplacement', 'Votre confirmation vaut pour cette opération uniquement. Annuler conserve les valeurs, formats et liaisons précédents. Un changement de source exige une nouvelle confirmation.') + '</div>';
      if (textFormat.length) html += '<div class="dm-tdp-help-row"><span class="dm-tdp-muted">Format Texte : ' + textFormat.length + ' cellule(s)</span>' + help('format', 'Format Texte', 'La valeur brute s’affichera telle quelle. Choisissez un format numérique dans le ruban si besoin : cette page ne convertit pas les valeurs.') + '</div>';
      if (text) html += formatHtml();
      if (text) return '<div class="dm-ds dm-ds--text dm-ds--series">' + html + textPreviewHtml(op) + '</div>';
      html += '<div class="dm-tdp-preview"><div class="dm-tdp-help-row"><strong>Visualiser sur la slide</strong>' + help('preview', 'Visualiser sur la slide', text ? 'ON : la valeur provisoire apparaît directement dans le paragraphe. OFF : le texte retrouve exactement son état antérieur. Rien n’est enregistré avant la validation ; Annuler ou Fermer l’onglet ne laisse aucune trace.' : 'ON : valeurs provisoires dans le tableau. OFF : état validé. Cet aperçu ne modifie pas le projet et disparaît à la fermeture ou au changement d’objet. Seule la validation enregistre une opération réversible.') + '</div>' +
        '<button type="button" class="dm-tdp-switch' + (op.preview ? ' is-on' : '') + '" role="switch" aria-checked="' + op.preview + '" aria-label="Visualiser sur la slide" data-act="preview"></button></div>';
      return html;
    }
    function returnTrialHtml() {
      var op = state.op, period = op.returnPeriod || '1M';
      var html = '<div class="dm-tdp-notice dm-tdp-notice--warning">Essai technique, non validé financièrement. Règle d’essai : fin = reporting, recul calendaire Phase 5, YTD = 31/12 précédent ; dernière observation antérieure dans le seuil technique de chaque série. Devise, distributions et frais à confirmer. Rien ne sera inséré ou sauvegardé.</div>';
      if(persistentReturns()) html='<div class="dm-tdp-notice dm-tdp-notice--warning">Variation de niveau = fin / début − 1. Recul calendaire Phase 5, YTD au 31/12 précédent, dernière observation antérieure dans le seuil de la série aux deux bornes. Aucune conversion de devise ni réintégration de distributions. Métadonnées absentes déclarées inconnues.</div>';
      if(persistentReturns()&&replaceCollisions().length)html+='<label class="dm-tdp-check"><input type="checkbox" data-input="confirm-replace"'+(op.confirmReplace?' checked':'')+'> Confirmer le remplacement de la source</label>';
      if(persistentReturns()&&textCells().length)html+='<label class="dm-tdp-check"><input type="checkbox" data-input="confirm-text"'+(op.confirmText?' checked':'')+'> Confirmer le remplacement du texte ou de la formule</label>';
      if(persistentReturns()&&!op.text)html+='<label class="dm-tdp-check"><input type="checkbox" data-input="return-fixed"'+(op.returnFixed?' checked':'')+'> Référence fixe pour cette performance</label>';
      html += '<label class="dm-tdp-label">'+(persistentReturns()?'Horizon de performance':'Horizon de l’essai')+'<select class="dm-ui-input" data-input="return-period" aria-label="Horizon">' + ['1M','3M','6M','YTD','1A'].map(function (p) { return opt(p, p, period); }).join('') + '</select></label>';
      html += '<label class="dm-tdp-label">Date de fin demandée<input type="date" class="dm-ui-input" data-input="return-report" aria-label="Date de fin de l’essai" value="' + esc(op.reportDraft) + '"></label>';
      if(persistentReturns())html+='<p class="dm-tdp-muted">'+(op.returnFixed||op.reportDraft!==TD.parisToday()?'Date de fin fixe : conservée à chaque actualisation.':'Date de fin = aujourd’hui à Paris, recalculée à chaque actualisation ; une autre date est enregistrée comme date fixe.')+'</p>';
      html += '<button type="button" class="dm-ui-btn dm-ui-btn--sm" data-act="return-refresh">'+(persistentReturns()?'Actualiser les niveaux':'Relire la source pour cet essai')+'</button>';
      if (op.error) html += '<p class="dm-tdp-notice dm-tdp-notice--danger" role="alert">' + esc(op.error) + '</p>';
      html += '<div class="dm-return-results" data-return-results aria-live="polite"></div>';
      return html + '<div class="dm-tdp-preview"><strong>Visualiser l’essai sur la slide</strong><button type="button" class="dm-tdp-switch' + (op.preview ? ' is-on' : '') + '" role="switch" aria-checked="' + op.preview + '" aria-label="Visualiser l’essai sur la slide" data-act="preview"></button></div>';
    }
    function paintReturnResults() {
      var op = state.op, slot = root.querySelector('[data-return-results]'), m = model(), results = op.returnResults || {};
      if (!slot) return;
      slot.innerHTML = op.cells.map(function (k) {
        var r = results[k], info = seriesInfo(cellSeries(k)), md = info && info.metadata || {};
        var body = !r || r.pending ? 'Lecture en cours — aucun résultat courant.' : r.error ? esc(r.error) :
          '<strong data-return-value>' + esc(DM.periodReturnPreview.formatFraction(r.fraction, 2)) + '</strong>' +
          '<div>Début demandé : ' + esc(TD.frDate(r.start.requested)) + ' · observé : ' + esc(TD.frDate(r.start.observed)) + '</div>' +
          '<div>Fin demandée : ' + esc(TD.frDate(r.end.requested)) + ' · observée : ' + esc(TD.frDate(r.end.observed)) + '</div>';
        if(persistentReturns()&&r&&r.performance)body+='<div>Devise : '+esc(r.performance.source.currency==='UNKNOWN'?'non renseignée':r.performance.source.currency)+' · distributions non qualifiées, aucune réintégration.</div>';
        return '<div class="dm-return-result' + (r && r.error ? ' is-error' : '') + '"><span>' + esc(m.byKey[k].name) + ' · ' + esc(op.returnPeriod || '1M') + ' · seuil d’essai ' + TD.tolerance(md.observationFrequency) + ' j par borne</span><div>' + body + '</div></div>';
      }).join('');
    }
    /** Phase 6 (P6-18) : format d'affichage du champ — date (5 motifs) ou nombre (type, décimales, devise, milliers, signe +, suffixe). */
    function formatHtml() {
      var op = state.op, f = op.format;
      if (!f) return '';
      var res = op.results[op.cells[0]], sampleDay = res && !res.error && !res.pending && op.seriesId === DATE_SOURCE ? res.value : '2026-09-30';
      var html = '<div class="dm-tdp-field dm-tdp-format"><div class="dm-tdp-help-row"><span class="dm-tdp-label">Format d’affichage</span>' +
        help('display', 'Format d’affichage', f.kind === 'date' ? 'Change seulement la présentation de la date dans le texte : la règle et la date calculée restent identiques.'
          : 'Change seulement l’affichage dans le texte : la valeur brute, sa source et sa date d’observation restent identiques. Pourcentage : 4,35 s’affiche 4,35 % (aucun facteur 100). Le suffixe suit la valeur après une espace insécable.') + '</div>';
      if (f.kind === 'date') {
        html += '<select class="dm-ui-input" data-input="fmt-pattern" aria-label="Format de la date">' + DATE_PATTERNS.map(function (p) {
          return opt(p, U.formatTextField({ value: sampleDay, format: { kind: 'date', decimals: 0, currency: null, pattern: p } }), f.pattern);
        }).join('') + '</select>';
      } else {
        html += '<div class="dm-tdp-row dm-tdp-format__row"><select class="dm-ui-input" data-input="fmt-kind" aria-label="Type de format">' + NUMBER_KINDS.map(function (k) { return opt(k[0], k[1], f.kind); }).join('') + '</select>' +
          '<label class="dm-tdp-inline">Décimales <input class="dm-ui-input dm-tdp-num" type="number" min="0" max="6" step="1" data-input="fmt-decimals" aria-label="Décimales" value="' + esc(f.decimals) + '"></label>' +
          (f.kind === 'currency' ? '<input class="dm-ui-input dm-tdp-num" maxlength="3" data-input="fmt-currency" aria-label="Devise (code ISO)" value="' + esc(f.currency || '') + '">' : '') + '</div>' +
          '<div class="dm-tdp-row dm-tdp-format__row"><label class="dm-tdp-check"><input type="checkbox" data-input="fmt-thousands"' + (f.thousands !== false ? ' checked' : '') + '> Séparateur de milliers</label>' +
          '<label class="dm-tdp-check"><input type="checkbox" data-input="fmt-plus"' + (f.plusSign === true ? ' checked' : '') + '> Signe + si positif</label></div>' +
          '<input class="dm-ui-input" maxlength="16" data-input="fmt-suffix" aria-label="Suffixe ou unité (facultatif)" placeholder="Suffixe ou unité (facultatif)" value="' + esc(f.suffix || '') + '">';
      }
      return html + '<p class="dm-tdp-format__sample">Aperçu : <strong data-format-sample>—</strong></p></div>';
    }
    /** Phase 6 : modification du format (aucune relecture des données : la valeur brute est inchangée). */
    function changeFormat(kind, t) {
      var op = state.op, f = op && op.format;
      if (!f) return;
      if (kind === 'fmt-pattern') f.pattern = t.value;
      else if (kind === 'fmt-kind') { f.kind = t.value; if(f.kind!=='percent')delete f.percentBasis; f.currency = t.value === 'currency' ? f.currency || 'EUR' : null; render(); }
      else if (kind === 'fmt-decimals') { var d = t.value.trim() === '' ? NaN : Number(t.value); f.decimals = Number.isInteger(d) ? d : NaN; }
      else if (kind === 'fmt-currency') f.currency = t.value.trim().toUpperCase();
      else if (kind === 'fmt-thousands') { if (t.checked) delete f.thousands; else f.thousands = false; }
      else if (kind === 'fmt-plus') { if (t.checked) f.plusSign = true; else delete f.plusSign; }
      else if (kind === 'fmt-suffix') { var s = t.value.trim(); if (s) f.suffix = s; else delete f.suffix; }
      else return;
      op.error = null;
      paintResults();
      if (op.preview) pushPreview();
    }
    function cellFormatKind(m, k) {
      var x = m.byKey[k], st = m.el.style || {};
      var f = (((st.cellStyles || {})[x.row] || {})[x.col] || {}).format || ((st.columnStyles || {})[x.col] || {}).format;
      return f ? f.kind : 'text';
    }
    function dateRowInner(m, k) {
      var op = state.op, d = op.drafts[k], x = m.byKey[k], sid = cellSeries(k), info = seriesInfo(sid);
      var mode = d.kind === 'offset' ? 'offset:' + d.unit : d.kind, colors = seriesColors(m);
      var color = colors[sid] || PALETTE[hash(String(sid)) % PALETTE.length];
      return '<span class="dm-tdp-date__name">' + esc(x.name) + '</span>' +
        '<input class="dm-ui-input dm-tdp-num" inputmode="numeric" data-cell-n="' + esc(k) + '" aria-label="Nombre pour ' + esc(x.name) + '" placeholder="—" value="' + (d.kind === 'offset' ? esc(d.n) : '') + '"' + (d.kind === 'offset' ? '' : ' disabled') + '>' +
        '<select class="dm-ui-input" data-cell-mode="' + esc(k) + '" aria-label="Règle pour ' + esc(x.name) + '">' + MODES.filter(function (o) { return !(sid === DATE_SOURCE && o[0] === 'latest'); }).map(function (o) { return opt(o[0], o[1], mode); }).join('') + '</select>' +
        (d.kind === 'fixed' ? '<input type="date" class="dm-ui-input dm-tdp-date__fixed" data-cell-date="' + esc(k) + '" aria-label="Date précise pour ' + esc(x.name) + '" value="' + esc(d.date || '') + '">' : '') +
        '<span class="dm-tdp-date__info"><span class="dm-tdp-date__src"><i style="background:' + color + '"></i>' + esc(info ? info.ticker + ' · ' + info.field : sid || 'Source non définie') +
        (op.refMode === 'mixed' && d.reference ? ' · depuis le ' + esc(TD.frDate(d.reference)) : '') + '</span>' +
        '<span class="dm-tdp-date__res" data-result="' + esc(k) + '"></span></span>';
    }
    function renderDatesRow(k) {
      var row = root.querySelector('[data-row-key="' + CSS.escape(k) + '"]');
      if (row) row.innerHTML = dateRowInner(model(), k);
    }
    function paintResults() {
      var op = state.op;
      if (!op || state.step !== 'dates') return;
      if (useNew()) return;
      var applyButton = root.querySelector('[data-act=apply]');
      if (op.returnTrial) { if (applyButton) applyButton.disabled = !persistentReturns() || op.cells.some(function(k){var v=(op.returnResults||{})[k];return !v||v.pending||v.error;}) || Object.keys(op.extra||{}).some(function(k){return !op.extra[k]||op.extra[k].pending||op.extra[k].error;}); paintReturnResults(); return; }
      if (applyButton) applyButton.disabled = allResults().some(function (x) { return !x.res || x.res.pending || (op.text && x.res.error); });
      op.cells.forEach(function (k) {
        var slot = root.querySelector('[data-result="' + CSS.escape(k) + '"]'), res = op.results[k];
        if (!slot) return;
        if (!(op.text && op.seriesId === DATE_SOURCE)) slot.className = 'dm-tdp-date__res' + (res && res.error ? ' is-error' : res && res.warning ? ' is-warning' : '');
        slot.textContent = !res || res.pending ? op.seriesId === DATE_SOURCE ? '…' : 'Lecture du DataLoader…'
          : op.text && res.error ? '⚠ ' + res.error
          : op.text && op.seriesId === DATE_SOURCE ? (res.value ? U.formatTextField({ value: res.value, format: op.format }) : '—') + (res.preserved ? ' · date actuelle conservée' : '')
          : op.text && res.legacy ? '→ ' + String(res.value) + ' · valeur conservée (liaison sans règle de date : choisissez une règle pour la recalculer)'
          : op.text && res.preserved ? '→ ' + TD.frDate(res.observed) + ' · ' + String(res.value) + ' · valeur et date d’observation conservées' + (res.observed !== res.requested ? ' (demandée ' + TD.frDate(res.requested) + ')' : '')
          : res.preserved ? 'Reference fixe ou cellule sans automatisation temporelle : conservee.'
          : res.error ? '⚠ ' + res.error
          : '→ ' + TD.frDate(res.observed) + ' · ' + U.formatNumber(res.value, { kind: 'number', decimals: Math.min(6, decimalsOf(res.value)) }) +
            (res.observed !== res.requested ? ' (demandée ' + TD.frDate(res.requested) + ', écart ' + res.gapDays + ' j)' : '') + (res.warning ? ' · ' + res.warning : '');
      });
      if (op.text && op.seriesId === DATE_SOURCE) paintCalendar(op.results[op.cells[0]]);
      if (op.text) {   // Phase 6 : aperçu du format tel qu'il apparaîtra dans le texte
        var sample = root.querySelector('[data-format-sample]'), r0 = op.results[op.cells[0]], fe = formatError(op.format);
        if (sample) sample.textContent = fe ? fe : !r0 || r0.pending ? '…' : r0.error ? '—' : U.formatTextField({ value: r0.value, format: op.format });
        if (sample) sample.parentNode.classList.toggle('is-error', !!fe);
      }
      var extra = Object.keys(op.extra), slot2 = root.querySelector('[data-extra]');
      if (!extra.length) { if (slot2) slot2.remove(); return; }
      var errs = extra.filter(function (k) { return op.extra[k] && op.extra[k].error; }).length;
      if (!slot2) {
        slot2 = document.createElement('p');
        slot2.setAttribute('data-extra', '');
        var dates = root.querySelector('.dm-tdp-dates');
        if (dates) dates.parentNode.insertBefore(slot2, dates.nextSibling);
      }
      slot2.className = errs ? 'dm-tdp-warn' : 'dm-tdp-muted';
      slot2.textContent = extra.length + ' autre(s) cellule(s) automatisee(s) de la presentation suivent la date du reporting.' + (errs ? ' Validation impossible : ' + extra.filter(function (k) { return op.extra[k] && op.extra[k].error; }).map(function (k) { return op.targets[k].label + ' : ' + op.extra[k].error; }).join(' ; ') : ' Verification collective avant application.');
    }
    function decimalsOf(v) { var s = String(v), i = s.indexOf('.'); return i === -1 || /e/i.test(s) ? 2 : Math.max(2, s.length - i - 1); }

    /* ======================================================================================================
       ÉVÉNEMENTS
       ==================================================================================================== */
    function selectAxis(axis, val, add) {
      var m = model(), keys = m.cells.filter(function (x) {
        return axis === 'all' || (axis === 'row' && x.vr <= val && val < x.vr + x.rowSpan) || (axis === 'col' && x.c <= val && val < x.c + x.colSpan);
      }).map(function (x) { return x.key; });
      changeSelection(add ? union(state.sel, keys) : keys, m);
    }
    function union(a, b) { var out = a.slice(); b.forEach(function (k) { if (out.indexOf(k) === -1) out.push(k); }); return out; }
    function rect(m, k1, k2) {
      var a = m.byKey[k1], b = m.byKey[k2];
      if (!a || !b) return [k2];
      var r0 = Math.min(a.r, b.r), r1 = Math.max(a.r + a.rowSpan - 1, b.r + b.rowSpan - 1), c0 = Math.min(a.c, b.c), c1 = Math.max(a.c + a.colSpan - 1, b.c + b.colSpan - 1);
      return m.cells.filter(function (x) { return x.r <= r1 && x.r + x.rowSpan - 1 >= r0 && x.c <= c1 && x.c + x.colSpan - 1 >= c0; }).map(function (x) { return x.key; });
    }
    function changeSelection(keys, m) {
      state.notice = null;
      state.confirmUnlink = false;
      pushSelection(keys, m);   // le Workspace renvoie la sélection par update() ; rendu immédiat pour la réactivité
      render();
    }
    function pickCell(k, e) {
      var m = model();
      if (e.shiftKey && state.anchor && m.byKey[state.anchor]) changeSelection((e.ctrlKey || e.metaKey) ? union(state.sel, rect(m, state.anchor, k)) : rect(m, state.anchor, k), m);
      else if (e.ctrlKey || e.metaKey) {
        var i = state.sel.indexOf(k), next = state.sel.slice();
        if (i === -1) next.push(k); else next.splice(i, 1);
        state.anchor = k;
        changeSelection(next, m);
      } else { state.anchor = k; changeSelection([k], m); }
    }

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
      var cellBtn = e.detail === 0 && e.target.closest('[data-cell]');   // Entrée / Espace sur une cellule de la grille
      if (cellBtn && root.contains(cellBtn) && state.step === 'grid') { pickCell(cellBtn.getAttribute('data-cell'), e); return; }
      var t = e.target.closest('[data-act],[data-step],[data-axis],[data-universe],[data-series],[data-preset]');
      if (!t || !root.contains(t) || t.disabled) return;
      if (t.hasAttribute('data-act')) {
        var a = t.getAttribute('data-act');
        if (a === 'close') { dropOp(); if (typeof state.props.onClose === 'function') state.props.onClose(); }
        else if (a === 'prev') previous();
        else if (a === 'next') next();
        else if (a === 'link') beginOp('link', state.sel);
        else if (a === 'dates') beginOp('dates', state.sel);
        else if (a === 'refresh') { var m = model(); beginOp('dates', m.cells.filter(function (x) { return x.linked; }).map(function (x) { return x.key; })); }
        else if (a.indexOf('card-') === 0) {
          var key = t.getAttribute('data-target-cell'), modelNow = model(), x = modelNow.byKey[key];
          if (!x || !x.linked) return;
          if (a === 'card-delete') { if (ws() && ws().clearTableCells) ws().clearTableCells(state.elementId, [{ row: x.row, col: x.col }]); }
          else if (a === 'card-unlink') { state.confirmUnlink = [key]; render(); }
          else { pushSelection([key], modelNow); beginOp(a === 'card-link' ? 'link' : 'dates', [key]); }
        }
        else if (a === 'delete-linked') {
          var current = model(), refs = state.sel.filter(function (k) { return current.byKey[k] && current.byKey[k].linked; })
            .map(function (k) { return { row: current.byKey[k].row, col: current.byKey[k].col }; });
          if (ws() && ws().clearTableCells) ws().clearTableCells(state.elementId, refs);
        }
        else if (a === 'ask-unlink') { var mm = model(); state.confirmUnlink = state.sel.filter(function (k) { return mm.byKey[k] && mm.byKey[k].linked; }); render(); }
        else if (a === 'no-unlink') { state.confirmUnlink = false; render(); }
        else if (a === 'unlink') unlink();
        else if (a === 'cancel') { dropOp(); state.step = 'grid'; state.notice = { tone: 'info', text: 'Configuration annulée : rien n’a été modifié.' }; render(); }
        else if (a === 'apply') apply();
        else if (a === 'nav-stay') { var back = model(); state.pendingNav = null; state.op.selection = state.op.cells.slice(); pushSelection(state.op.cells, back); render(); }
        else if (a === 'nav-discard') { var go = state.pendingNav; if (go) navigate(go, { read: doneReads(state.op) }); }
        else if (a === 'nav-apply') {
          var q = state.pendingNav, op0 = state.op; state.pendingNav = null; state.navQueued = q; state.navApplying = op0; op0.error = null; state.applyAsync = false;
          apply();
          if (state.op === op0 && !state.applyAsync) clearNavApply();   // refus ou retour synchrone sans validation : rien n'est conservé
        }
        else if (a === 'return-refresh') { clearReturnVisual(state.op); state.op.read = {}; state.op.readOk = {}; recompute(); }
        else if (a === 'preview') setPreview(!state.op.preview);
        else if (a === 'retry') { loadCatalog(true); render(); }
        else if (a === 'pick-date') { selectTextKind('date'); return; }
        else if (a === 'pick-series') { selectTextKind('series'); return; }
        else if (a === 'cal-dir') { setCalendar({ direction: t.getAttribute('data-dir') }); return; }
        else if (a === 'cal-preset') { setCalendar({ n: Number(t.getAttribute('data-n')), unit: t.getAttribute('data-unit'), direction: state.op.drafts[state.op.cells[0]].direction === 'future' ? 'future' : 'past' }); return; }
        else if (a === 'cal-step') {
          var cur = calendarView(state.op.drafts[state.op.cells[0]]), step = Number(t.getAttribute('data-step'));
          if (cur.direction && Number.isInteger(cur.n)) setCalendar({ n: Math.min(TD.MAX_N, Math.max(1, cur.n + step)) });
          return;
        }
        else if (a === 'more') { state.catalog.limit += MAX_RESULTS; renderCatalogResults(); }
        else if (a.indexOf('field-') === 0) {   // Phase 6 : cartes des champs d'un texte
          var fk = t.getAttribute('data-target-field'), fm = model(), fx = fk && fm.byKey[fk];
          if (a === 'field-confirm') { if (state.confirmField) fieldAction(state.confirmField.action, state.confirmField.key); }
          else if (a === 'field-no') { state.confirmField = null; render(); }
          else if (!fx || !fx.pos) return;
          else if (a === 'field-unlink' || a === 'field-delete') { state.confirmField = { action: a === 'field-unlink' ? 'unlink' : 'delete', key: fk }; render(); }
          else {
            beginTextOp(cardTarget(fx));
            if (a === 'field-link' && state.op) goStep('catalog');   // Remplacer : directement au catalogue
          }
        }
        return;
      }
      if (t.hasAttribute('data-step')) { goStep(t.getAttribute('data-step')); return; }
      if (t.hasAttribute('data-axis')) { selectAxis(t.getAttribute('data-axis'), Number(t.getAttribute('data-val')), e.ctrlKey || e.metaKey); return; }
      if (t.hasAttribute('data-universe')) {
        var u = t.getAttribute('data-universe');
        if (u === DATE_SOURCE) { state.catalog.universe = null; chooseSeries(DATE_SOURCE); return; }   // Phase 6 : sous-section Date
        state.catalog.universe = state.catalog.universe === u ? null : u;
        state.catalog.limit = MAX_RESULTS;
        render();
        return;
      }
      if (t.hasAttribute('data-series')) { chooseSeries(t.getAttribute('data-series')); return; }
      if (t.hasAttribute('data-preset')) applyPreset(t.getAttribute('data-preset'));
    }
    var nTimer = null;
    function onInput(e) {
      var t = e.target, kind = t.getAttribute('data-input');
      if (kind === 'catalog-search') scheduleSearch(t.value, false);
      else if (kind === 'cal-n' || kind === 'cal-unit') {
        var cur = state.op && state.op.drafts[state.op.cells[0]];
        if (!cur) return;
        var direction = calendarView(cur).direction;
        if (kind === 'cal-unit') setCalendar({ unit: t.value, direction: direction }, true);
        else setCalendar({ n: TD.parseCount(t.value) === '' ? NaN : TD.parseCount(t.value), direction: direction }, true);
        return;
      }
      else if (kind === 'grid-search') {
        state.gridSearch = t.value;
        var q = norm(t.value).trim(), m = model();
        root.querySelectorAll('[data-cell]').forEach(function (b) {
          var x = m.byKey[b.getAttribute('data-cell')], info = x && x.linked ? seriesInfo(x.binding.seriesId) : null;
          var ticker = x && x.linked ? (info && info.ticker) || String(x.binding.seriesId) : '';
          b.classList.toggle('is-found', !!(q && x && (norm(x.name).indexOf(q) !== -1 || norm(ticker).indexOf(q) !== -1)));
        });
      } else if (t.hasAttribute('data-cell-n')) {
        var k = t.getAttribute('data-cell-n'), v = t.value;
        clearTimeout(nTimer);
        nTimer = setTimeout(function () { if (state.op) changeCell(k, 'n', v); }, 350);
      } else if (kind === 'dist-step' && state.op) state.op.dist.step = t.value;
      else if (kind === 'fmt-decimals' || kind === 'fmt-currency' || kind === 'fmt-suffix') changeFormat(kind, t);   // Phase 6
    }
    function onChange(e) {
      if (catalogAction(e)) return;
      var t = e.target, kind = t.getAttribute('data-input'), op = state.op;
      if (kind === 'catalog-regex') { state.catalog.regex = t.checked; scheduleSearch(state.catalog.query, true); return; }
      if (t.hasAttribute('data-dm-ident')) {   // nom (titre) et description : même circuit que l'ancien panneau (TASK 26)
        var path = t.getAttribute('data-dm-ident'), v = t.value.trim();
        var r = typeof state.props.onChange === 'function' ? state.props.onChange({ elementId: state.elementId, path: path, value: v || null }) : null;
        if (r && r.ok === false) { state.notice = { tone: 'danger', text: r.error.message }; render(); }
        return;
      }
      if (!op) return;
      if(kind==='return-confirm'){op.returnConfirm=t.checked;paintResults();return;}
      if(kind==='return-fixed'){op.returnFixed=t.checked;render();recompute();return;}
      if (kind === 'return-trial') { endPreview(); op.returnTrial = t.checked; op.returnDisabled=!t.checked; if(persistentReturns()&&!t.checked){op.cells.forEach(function(k){op.edited[k]=true;});if(op.text&&op.format)op.format={kind:'number',decimals:2,currency:null};} op.returnPeriod = op.returnPeriod || '1M'; op.returnResults = {}; op.error = null; render(); recompute(); return; }
      if (kind === 'return-period' || kind === 'return-report') {
        if (kind === 'return-period') op.returnPeriod = t.value; else op.reportDraft = t.value;
        render(); recompute(); return;
      }
      if (t.hasAttribute('data-cell-mode')) changeCell(t.getAttribute('data-cell-mode'), 'mode', t.value);
      else if (t.hasAttribute('data-cell-n')) { clearTimeout(nTimer); changeCell(t.getAttribute('data-cell-n'), 'n', t.value); }
      else if (t.hasAttribute('data-cell-date')) changeCell(t.getAttribute('data-cell-date'), 'date', t.value);
      else if (kind === 'ref-mode') {
        op.refMode = t.value;
        op.cells.forEach(function (k) { op.edited[k] = true; });
        if (t.value === 'custom' && !op.refDate) op.refDate = op.reportDraft || '';
        render(); recompute();
      } else if (kind === 'report-date') { op.reportDraft = t.value; render(); recompute(); }
      else if (kind === 'ref-date') { op.refDate = t.value; op.cells.forEach(function (k) { op.edited[k] = true; }); recompute(); }
      else if (kind === 'dist-mode') { op.dist.mode = t.value; render(); }
      else if (kind === 'dist-unit') op.dist.unit = t.value;
      else if (kind === 'dist-order') op.dist.order = t.value;
      else if (kind === 'confirm-replace') op.confirmReplace = t.checked;
      else if (kind === 'confirm-text') op.confirmText = t.checked;
      else if (kind === 'confirm-style') op.confirmStyle = t.checked;   // Phase 6
      else if (kind && kind.indexOf('fmt-') === 0) changeFormat(kind, t);
    }
    function onKeydown(e) {
      if (e.key === 'Escape' && e.target.hasAttribute('data-help')) { e.preventDefault(); e.stopPropagation(); showHelp(e.target, false); return; }
      if (e.key === 'Enter' && e.target.getAttribute('data-input') === 'catalog-search') { e.preventDefault(); scheduleSearch(e.target.value, true); return; }
      if ((e.key === 'Enter' || e.key === ' ') && e.target.hasAttribute('data-series')) { e.preventDefault(); chooseSeries(e.target.getAttribute('data-series')); return; }
      // les touches de la sidebar ne doivent pas agir sur la slide (Suppr, flèches, Ctrl+Z…) ; Échap et Ctrl+S remontent
      if (e.key === 'Escape' || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's')) return;
      e.stopPropagation();
    }
    function onToggle(e) { if (e.target.classList && e.target.classList.contains('dm-tdp-identity')) state.identityOpen = e.target.open; }
    function onPointerDown(e) {
      var c = e.target.closest('[data-cell]');
      if (!c || e.button !== 0 || state.step !== 'grid') return;
      var key = c.getAttribute('data-cell');
      drag = { start: key, moved: false, add: e.ctrlKey || e.metaKey, base: state.sel.slice(), move: (e.ctrlKey || e.metaKey) && state.sel.indexOf(key) !== -1, to: key };
    }
    function onPointerMove(e) {
      if (!drag || !(e.buttons & 1)) return;
      var to = document.elementFromPoint(e.clientX, e.clientY), c = to && to.closest && to.closest('[data-cell]');
      if (!c || !root.contains(c)) return;
      var k = c.getAttribute('data-cell');
      if (k === drag.start && !drag.moved) return;
      drag.moved = true;
      if (drag.move) { drag.to = k; return; }
      var m = model(), keys = rect(m, drag.start, k);
      state.sel = drag.add ? union(drag.base, keys) : keys;
      root.querySelectorAll('[data-cell]').forEach(function (b) { var on = state.sel.indexOf(b.getAttribute('data-cell')) !== -1; b.classList.toggle('is-selected', on); b.setAttribute('aria-pressed', String(on)); });
    }
    function onPointerUp(e) {
      if (!drag) return;
      var d = drag;
      drag = null;
      var release = e.target.closest && e.target.closest('[data-cell]');
      if (d.move && d.moved) {
        if (!release || !root.contains(release)) return;
        var mm = model(), from = mm.byKey[d.start], to = mm.byKey[d.to];
        if (from && to && ws() && ws().moveTableCells) ws().moveTableCells(state.elementId, d.base.map(function (k) { return { row: mm.byKey[k].row, col: mm.byKey[k].col }; }), to.r - from.r, to.c - from.c);
        return;
      }
      if (d.moved) { state.anchor = d.start; changeSelection(state.sel, model()); return; }
      var c = e.target.closest('[data-cell]');
      if (c && c.getAttribute('data-cell') === d.start) pickCell(d.start, e);
    }
    root.addEventListener('click', onClick);
    ['focusin', 'focusout', 'pointerover', 'pointerout'].forEach(function (name) { root.addEventListener(name, helpEvent); });
    root.addEventListener('input', onInput);
    root.addEventListener('change', onChange);
    root.addEventListener('keydown', onKeydown);
    root.addEventListener('toggle', onToggle, true);
    root.addEventListener('pointerdown', onPointerDown);
    root.addEventListener('pointermove', onPointerMove);
    root.addEventListener('pointerup', onPointerUp);
    document.addEventListener('pointerup', onPointerUp);
    root.addEventListener('pointercancel', function () { drag = null; });

    /* --- Cycle de vie ----------------------------------------------------------------------------------------- */
    function update(next) {
      var previous = element();
      state.props = Object.assign({}, state.props, next || {});
      if (state.op && state.op.returnTrial && state.op.base && ws() && state.op.base !== TD.reportingSnapshot(ws().getProject())) {
        dropOp(); state.step = 'grid'; state.notice = { tone: 'warning', text: 'Le projet a changé : essai abandonné, rien n’a été enregistré.' };
      }
      var e = element();
      var id = e ? e.elementId : null;
      if (id !== state.elementId) {   // autre tableau : tout état provisoire est abandonné
        dropOp();
        state.elementId = id; state.step = 'grid'; state.sel = []; state.anchor = null; state.notice = null; state.confirmUnlink = false; state.gridSearch = '';
      }
      if (!e) { render(); return; }
      if (state.op && !applying && e.kind === 'table' && previous && previous.elementId === id &&
          JSON.stringify([previous.content, previous.bindings]) !== JSON.stringify([e.content, e.bindings])) {
        dropOp(); state.step = 'grid';
        state.notice = { tone: 'warning', text: 'Le tableau a changé : configuration abandonnée, rien n’a été modifié.' };
      }
      if (e.kind === 'text') {   // Phase 6 : cible « Automatiser texte » nouvelle → opération ; texte modifié → opération abandonnée
        var tt = ctx().textTarget;
        if (tt && tt.serial !== state.textSerial) { state.textSerial = tt.serial; beginTextOp(tt); return; }
        if (state.op && !applying && state.op.target.base !== JSON.stringify(e.content.paragraphs)) {
          dropOp(); state.step = 'grid'; state.notice = { tone: 'warning', text: 'Le texte a changé : configuration abandonnée, rien n’a été modifié.' };
        }
        if (state.step === 'grid' || !state.op) render();
        else if (state.step === 'dates' && !root.contains(document.activeElement)) render();
        return;
      }
      var m = model(), fromSlide = selFromContext(m);
      if (state.op && !applying && !drag && !state.op.text) {
        // P12-09 : autre cellule choisie dans la slide, sidebar ouverte (sélection vide = navigation, ignorée : P12-14)
        var keys = fromSlide.filter(function (k) { return m.byKey[k]; }), home = state.op.selection || state.op.cells;
        var away = keys.length && !sameKeys(keys, home) && !sameKeys(keys, state.op.cells);
        if (state.navApplying === state.op) {   // validation en cours : on suit la dernière destination ; retour à l'origine = pas de navigation
          if (keys.length) state.navQueued = away ? keys.slice() : null;
          return;
        }
        if (state.step === 'catalog' || state.step === 'dates') {   // décision : jamais depuis la Grille (opération suspendue comprise)
          if (away) { requestNav(keys); return; }
          if (state.pendingNav) { state.pendingNav = null; render(); }   // retour à l'origine ou sélection vidée : demande périmée, brouillon conservé
        }
      }
      if (!drag) state.sel = fromSlide;
      if (state.op) {   // structure changée (cellules disparues) : l'opération n'est plus fiable
        var lost = state.op.cells.some(function (k) { return !m.byKey[k]; });
        if (lost) { dropOp(); state.step = 'grid'; state.notice = { tone: 'warning', text: 'Le tableau a changé : configuration abandonnée, rien n’a été modifié.' }; }
      }
      if (state.step === 'grid' || !state.op) render();
      else if (state.step === 'dates') { var focus = document.activeElement; if (!root.contains(focus)) { render(); } }
    }
    function destroy() {
      if (destroyed) return;
      dropOp();
      destroyed = true;
      clearTimeout(state.catalog.timer); clearTimeout(nTimer);
      if (state.catalog.regexJob) state.catalog.regexJob.cancel();
      document.removeEventListener('pointerup', onPointerUp);
      root.remove();
    }
    update(props);
    return { update: update, destroy: destroy };
  }

  /** Panneau Données : la sidebar V3 pour un tableau, le panneau historique pour tout le reste (graphiques inchangés). */
  function dataPanelRouter(tableFactory, chartFactory) {
    return function (container, props) {
      var inner = null, kind = null, current = props;
      // Phase 6 (P6-17) : les zones de texte utilisent la même sidebar (contexte « Texte »)
      // P9-06 : graphiques → sidebar Données des graphiques (chartFactory) ; autres éléments → panneau historique
      function kindOf(p) {
        var k = p && p.context && p.context.element && p.context.element.kind;
        var bm = k === 'chart' && p.context.element.content && p.context.element.content.benchmark && DM.benchmark && typeof DM.benchmark.createPanel === 'function';   // P11-36
        return bm ? 'benchmark' : k === 'table' || k === 'text' ? 'sidebar' : k === 'chart' && typeof chartFactory === 'function' ? 'chart' : 'other';
      }
      function mount(p) {
        if (inner) inner.destroy();
        container.textContent = '';
        kind = kindOf(p);
        inner = kind === 'benchmark' ? DM.benchmark.createPanel(container, p) : kind === 'sidebar' ? tableFactory(container, p) : kind === 'chart' ? chartFactory(container, p) : DM.panels.createDataPanel(container, p);
      }
      mount(props);
      return {
        update: function (next) {
          current = Object.assign({}, current, next || {});
          if (kindOf(current) !== kind) mount(current); else inner.update(next);
        },
        destroy: function () { if (inner) inner.destroy(); inner = null; }
      };
    };
  }

  DM.panels = DM.panels || {};
  DM.panels.createTableDataPanel = createTableDataPanel;
  DM.panels.dataPanelRouter = dataPanelRouter;
  // P9-06 / P9-07 : composants partagés avec la sidebar Données des graphiques (même rendu, même recherche)
  DM.panels.dataSidebarShared = Object.freeze({
    PALETTE: PALETTE, PRESETS: PRESETS, FREQ: FREQ, SEARCH_DELAY_MS: SEARCH_DELAY_MS, MAX_RESULTS: MAX_RESULTS,
    colorsFor: colorsFor, catalogUniverses: catalogUniverses, catalogSearch: catalogSearch, universeLabel: universeLabel,
    refreshHtml: refreshHtml, freqText: freqText, norm: norm, LINK_SVG: LINK_SVG
  });
})(window.DeckMaker = window.DeckMaker || {});
