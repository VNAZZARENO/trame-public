/* TASK 45 : modèles partagés, couleurs appliquées dans le projet, styles manuels prioritaires.
   P10-14 : onglet « Tableaux » refondu selon le POC « Thèmes personnalisés » : grille d'aperçu interactive INDÉPENDANTE (état de travail local, aucune donnée ni
   aucun objet du projet n'est lu ou modifié), sélection de cellules (clic, Ctrl + clic, glisser, lignes, colonnes, tout), réglages ciblés Texte / Fond / Bordures.
   Les styles individuels sont portés par le champ facultatif `cells` d'un thème (30 styles de cellule, règles de style.cellStyles). Catalogue partagé,
   enregistrement, suppression et « Appliquer au tableau » (fond et texte de base) inchangés ; création / gestion complète : P10-16, application : P10-21. */
(function (DM) {
  'use strict';
  var ROWS = 5, COLS = 6, N = ROWS * COLS;
  var FONTS = ['Calibri', 'Arial', 'Segoe UI', 'Cambria', 'Georgia', 'Times New Roman', 'Verdana'];
  var ALIGNS = [['left', 'Gauche'], ['center', 'Centre'], ['right', 'Droite']];
  var WIDTHS = [0.5, 0.75, 1, 1.5, 2.25, 3];
  var DASHES = [['solid', 'Continu'], ['dashed', 'Tirets'], ['dotted', 'Points']];
  var SIDES = ['top', 'right', 'bottom', 'left'], OPPOSITE = { top: 'bottom', bottom: 'top', left: 'right', right: 'left' };
  var SIDE_LABEL = { top: 'Haut', right: 'Droite', bottom: 'Bas', left: 'Gauche' };
  var DEFAULT_SIDE = { widthPt: 1, dash: 'solid', color: '#344054' };
  /* P10-16 « Visualiser » : valeurs FICTIVES de la grille d'aperçu (jamais enregistrées, jamais lues depuis un objet du Workspace). */
  var SAMPLE = [['Indice', 'Niveau', 'Perf. 1M', 'YTD', 'Risque', 'Poids'], ['MSCI World', '3 412,5', '+2,8 %', '+13,4 %', '12,1 %', '30 %'],
    ['Stoxx 600', '523,6', '+1,4 %', '+9,6 %', '9,4 %', '20 %'], ['Nasdaq 100', '22 184', '+3,6 %', '+18,9 %', '16,2 %', '25 %'], ['TOPIX', '2 873', '\u22120,8 %', '+7,2 %', '11,6 %', '25 %']];
  var DECIDE_DEFAULT = [['edit', 'Revenir \u00e0 l\u0027édition'], ['discard', 'Abandonner'], ['save', 'Sauvegarder', 'dm-ui-btn--primary']];

  DM.workspace.openThemeDialog = function (cfg) {
    var P = DM.workspace.colorPalette, catalog, selected = '', busy = false, closed = false, chartBusy = false, tab = cfg.tab === 'charts' ? 'chart' : 'table';   // P10-15 : l'éditeur s'ouvre sur l'onglet demandé, avec ou sans objet réel
    var el0 = cfg.element || { style: {}, locked: true };
    var preview = false, pendingClose = false, deciding = null, tableRef = '';   // P10-16 : Visualiser, fermeture différée, décision ouverte, référence du brouillon Tableaux   // P10-15 : aucun objet réel requis (les deux onglets sont autonomes)
    var previous = document.activeElement;
    function node(tag, text, cls) { var n = document.createElement(tag); if (text) n.textContent = text; if (cls) n.className = cls; return n; }
    function attr(n, k, v) { n.setAttribute('data-dm-th', k); if (v !== undefined) n.setAttribute('aria-label', v); return n; }
    var overlay = node('div', null, 'dm-workspace-overlay'), form = node('form', null, 'dm-workspace-dialog dm-theme-dialog dm-themeedit');
    form.setAttribute('role', 'dialog'); form.setAttribute('aria-modal', 'true'); form.setAttribute('aria-label', 'Thèmes personnalisés'); form.noValidate = true;

    /* ---- état de travail (indépendant du projet) ---------------------------------------------------------------------------------------------- */
    var base = { bg: '#FFFFFF', color: '#000000', size: null };          // fond / texte / taille de base (champs historiques d'un thème)
    var cells = Array.from({ length: N }, function () { return {}; });   // styles individuels EXPLICITES (jamais les propriétés d'un autre objet)
    var sel = new Set([0]), mode = 'cell', cur = JSON.parse(JSON.stringify(DEFAULT_SIDE));
    var touched = {}, cellsDirty = false;   // D1-B : propriétés générales (bg / color / size) et styles individuels réellement édités depuis le dernier enregistrement réussi
    var original = null;   // P10-14 (D1) : copie INDEPENDANTE du thème chargé (propriétés historiques non exposées : zebra, en-tête, bande…) ; null = nouveau thème
    function eff(i) {
      var c = cells[i];
      return { background: c.background !== undefined ? c.background : base.bg, color: c.color !== undefined ? c.color : base.color,
        fontFamily: c.fontFamily || 'Calibri', fontSizePt: typeof c.fontSizePt === 'number' ? c.fontSizePt : (base.size || 11), bold: c.bold === true, align: c.align || 'left' };
    }

    /* ---- en-tête, onglets ---------------------------------------------------------------------------------------------------------------------- */
    var head = node('div', null, 'dm-themeedit__head');
    head.appendChild(node('h2', 'Thèmes personnalisés', 'dm-workspace-dialog__title'));
    head.appendChild(node('p', 'Créer et modifier les styles · l’application aux objets se fait depuis le ruban.', 'dm-themeedit__sub'));
    var tabs = node('div', null, 'dm-themeedit__tabs'); tabs.setAttribute('role', 'tablist');
    var tabBtn = {};
    [['table', 'Tableaux'], ['chart', 'Graphiques']].forEach(function (t) {
      var b = node('button', t[1], 'dm-themeedit__tab dm-theme-tab'); b.type = 'button'; b.setAttribute('role', 'tab'); attr(b, 'tab-' + t[0]);
      b.onclick = function () { if (busy || chartBusy) return; tab = t[0]; showTab(); }; tabs.appendChild(b);   // aucun changement d'onglet pendant un enregistrement
       tabBtn[t[0]] = b;
    });
    var tabRow = node('div', null, 'dm-themeedit__tabrow'); tabRow.appendChild(tabs);
    var vis = node('button', '\u25C9 Visualiser', 'dm-ui-btn dm-ui-btn--sm dm-themeedit__visual'); vis.type = 'button'; attr(vis, 'visualise'); vis.setAttribute('aria-pressed', 'false');
    vis.title = 'Remplir l\u2019aperçu avec des données fictives (aucune donnée réelle n\u2019est lue ni modifiée)';
    vis.onclick = function () { setPreview(!preview); }; tabRow.appendChild(vis);
    head.appendChild(tabRow); form.appendChild(head);
    var shell = node('div', null, 'dm-themeedit__shell'); form.appendChild(shell);
    var lib = node('aside', null, 'dm-themeedit__lib'); attr(lib, 'lib', 'Mes thèmes'); shell.appendChild(lib);
    var libHead = node('div', null, 'dm-themeedit__libhead'); libHead.appendChild(node('strong', 'Mes thèmes'));
    var libCount = node('span', '0', 'dm-themeedit__libcount'); attr(libCount, 'lib-count'); libCount.title = 'Thèmes enregistrés'; libHead.appendChild(libCount); lib.appendChild(libHead);
    lib.appendChild(node('p', 'Liste des thèmes enregistrés', 'dm-themeedit__libhint'));
    var libNew = node('button', '\uFF0B Nouveau thème', 'dm-ui-btn dm-themeedit__libnew'); libNew.type = 'button'; attr(libNew, 'lib-new'); lib.appendChild(libNew);
    var libSearch = node('input', null, 'dm-ui-input dm-themeedit__libsearch'); libSearch.type = 'search'; libSearch.placeholder = 'Rechercher\u2026'; attr(libSearch, 'lib-search', 'Rechercher dans mes thèmes'); lib.appendChild(libSearch);
    var libFiltre = node('p', null, 'dm-themeedit__libfiltre'); attr(libFiltre, 'lib-filtre'); libFiltre.setAttribute('role', 'status'); lib.appendChild(libFiltre);
    var libList = node('div', null, 'dm-themeedit__liblist'); attr(libList, 'lib-list'); lib.appendChild(libList);
    var libActions = node('div', null, 'dm-themeedit__libactions'); lib.appendChild(libActions);
    var libBtn = function (label, k, titre) { var b = node('button', label, 'dm-ui-btn dm-ui-btn--sm'); b.type = 'button'; b.title = titre; attr(b, k); libActions.appendChild(b); return b; };
    var libDup = libBtn('Dupliquer', 'lib-duplicate', 'Dupliquer le thème'), libRen = libBtn('Renommer', 'lib-rename', 'Renommer le thème'), libDel = libBtn('Supprimer', 'lib-remove', 'Supprimer le thème');
    lib.appendChild(node('p', 'Cliquez sur un thème pour modifier sa copie de travail. \u00ab Sauvegarder le thème \u00bb enregistre les modifications.', 'dm-themeedit__libhint'));
    var body = node('div', null, 'dm-themeedit__body'); shell.appendChild(body);
    var chartPane = node('div', null, 'dm-themeedit__pane dm-theme-charts-host'), chartsTab = null;   // onglet Graphiques : theme-charts.js (V97)
    var tablePane = node('div', null, 'dm-themeedit__pane'); body.appendChild(tablePane); body.appendChild(chartPane);
    function showTab() {
      Object.keys(tabBtn).forEach(function (k) { tabBtn[k].setAttribute('aria-selected', String(k === tab)); tabBtn[k].classList.toggle('is-selected', k === tab); });
      tablePane.hidden = tab !== 'table'; chartPane.hidden = tab !== 'chart';
      form.classList.toggle('dm-theme-dialog--charts', tab === 'chart');
      if (typeof foot !== 'undefined') foot.style.display = tab === 'chart' ? 'none' : '';   // l'onglet Graphiques porte son propre pied de page ; les deux brouillons restent en mémoire
      if (tab === 'chart' && !chartsTab && DM.workspace.themeChartsTab) {
        chartsTab = DM.workspace.themeChartsTab({ P: P, overlay: overlay, catalog: function () { return catalog; }, close: function () { requestClose(); }, decide: decide, demo: preview, panel: true, onChange: function () { renderLib(); },
          canSave: function () { return !busy; }, reload: function () { return P.readCatalog().then(function (c) { catalog = c; return c; }); }, onBusy: function (b, ok) { chartBusy = b; if (typeof controls === 'function') controls(); if (!b) afterSave(ok); },
          save: function (list) { var next = JSON.parse(JSON.stringify(catalog)); next.chartThemes = list; return P.saveCatalog(next).then(function (c) { catalog = c; return c; }); } });
        chartPane.appendChild(chartsTab.node);
        if (chartsTab.foot) {   // même pied que l'onglet Tableaux : message, actions secondaires, Fermer, puis « Sauvegarder le thème » (principal, dernier)
          var cf = chartsTab.foot, sv = cf.querySelector('.dm-ui-btn--primary'); cf.classList.add('dm-themeedit__foot');
          cf.insertBefore(node('span', 'Création / modification uniquement · aucun objet du Workspace n’est modifié', 'dm-themeedit__footmsg'), cf.firstChild);
          if (sv) cf.appendChild(sv); form.appendChild(cf);
        }   // P10-16 : Sauvegarder / Fermer hors de la zone qui défile (toujours accessibles)
      }
      if (chartsTab && chartsTab.foot) chartsTab.foot.style.display = tab === 'chart' ? '' : 'none';
      if (libSearch.dataset.tab !== tab) { libSearch.value = ''; libSearch.dataset.tab = tab; }   // POC : la recherche est vidée au changement d'onglet
      renderLib();
      if (tab === 'chart') { form.tabIndex = -1; if (!form.contains(document.activeElement)) form.focus(); }   // Échap fonctionne dès l'ouverture (liste désactivée tant que le catalogue charge)
      if (tab === 'chart' && chartsTab) { chartsTab.refresh(); var f0 = chartsTab.node.querySelector('select,input'); if (f0 && !chartPane.contains(document.activeElement)) f0.focus(); }
    }

    /* ---- modèle et nom ------------------------------------------------------------------------------------------------------------------------ */
    var top = node('div', null, 'dm-themeedit__top'); tablePane.appendChild(top);
    function fld(label, input, cls) { var f = node('div', null, 'dm-themeedit__field' + (cls ? ' ' + cls : '')); f.appendChild(node('span', label, 'dm-themeedit__label')); input.setAttribute('aria-label', label); f.appendChild(input); return f; }
    var select = node('select', null, 'dm-ui-input'); attr(select, 'model'); top.appendChild(fld('Modèle partagé', select)); select.parentNode.style.display = 'none';   // P10-16 « Mes thèmes » : sélection par le panneau (même gestionnaire protégé)
    var name = node('input', null, 'dm-ui-input'); name.maxLength = 80; name.placeholder = 'Ex. Reporting Acme AM'; attr(name, 'name'); top.appendChild(fld('Nom du thème', name, 'dm-themeedit__grow'));

    /* ---- grille d'aperçu ---------------------------------------------------------------------------------------------------------------------- */
    var card = node('section', null, 'dm-themeedit__card'); tablePane.appendChild(card);
    var bar = node('div', null, 'dm-themeedit__bar'); card.appendChild(bar);
    bar.appendChild(node('strong', 'Aperçu du tableau'));
    var count = node('span', null, 'dm-themeedit__count'); count.setAttribute('role', 'status'); attr(count, 'count'); bar.appendChild(count);
    var modes = node('div', null, 'dm-themeedit__modes'); modes.setAttribute('role', 'group'); modes.setAttribute('aria-label', 'Mode de sélection'); card.appendChild(modes);
    var modeBtn = {};
    [['cell', 'Cellules'], ['row', 'Lignes'], ['col', 'Colonnes']].forEach(function (m) {
      var b = node('button', m[1], 'dm-ui-btn dm-ui-btn--sm'); b.type = 'button'; attr(b, 'mode-' + m[0]); b.onclick = function () { mode = m[0]; refresh(); }; modes.appendChild(b); modeBtn[m[0]] = b;
    });
    var all = node('button', 'Tout sélectionner', 'dm-ui-btn dm-ui-btn--sm'); all.type = 'button'; attr(all, 'select-all'); modes.appendChild(all);
    var none = node('button', 'Effacer la sélection', 'dm-ui-btn dm-ui-btn--sm'); none.type = 'button'; attr(none, 'select-none'); modes.appendChild(none);
    var wrap = node('div', null, 'dm-themeedit__gridwrap'); card.appendChild(wrap);
    var grid = node('table', null, 'dm-themeedit__grid'); grid.setAttribute('role', 'grid'); grid.setAttribute('aria-label', 'Aperçu du tableau (exemple fictif)'); attr(grid, 'grid'); wrap.appendChild(grid);
    var tds = [];
    for (var r = 0; r < ROWS; r++) {
      var tr = node('tr'); tr.setAttribute('role', 'row');
      for (var c = 0; c < COLS; c++) {
        var td = node('td', 'Texte'); td.setAttribute('role', 'gridcell'); td.setAttribute('data-i', String(tds.length)); td.tabIndex = tds.length === 0 ? 0 : -1;
        SIDES.forEach(function (s) { var line = node('i', null, 'dm-themeedit__edge dm-themeedit__edge--' + s); line.setAttribute('data-side', s); td.appendChild(line); });
        tr.appendChild(td); tds.push(td);
      }
      grid.appendChild(tr);
    }
    card.appendChild(node('p', 'Clic : une cellule · Ctrl + clic : sélection multiple · glisser : plage. Les autres cellules ne sont pas modifiées.', 'dm-themeedit__hint'));

    /* ---- sélection ------------------------------------------------------------------------------------------------------------------------------ */
    var drag = null;
    function rc(i) { return [Math.floor(i / COLS), i % COLS]; }
    function span(a, b) {
      var A = rc(a), B = rc(b), out = [], r1 = Math.min(A[0], B[0]), r2 = Math.max(A[0], B[0]), c1 = Math.min(A[1], B[1]), c2 = Math.max(A[1], B[1]);
      if (mode === 'row') { r1 = Math.min(A[0], B[0]); r2 = Math.max(A[0], B[0]); c1 = 0; c2 = COLS - 1; }
      if (mode === 'col') { c1 = Math.min(A[1], B[1]); c2 = Math.max(A[1], B[1]); r1 = 0; r2 = ROWS - 1; }
      for (var y = r1; y <= r2; y++) for (var x = c1; x <= c2; x++) out.push(y * COLS + x);
      return out;
    }
    function cellAt(ev) { var e = document.elementFromPoint(ev.clientX, ev.clientY), t = e && e.closest && e.closest('td[data-i]'); return t && grid.contains(t) ? Number(t.getAttribute('data-i')) : -1; }
    grid.addEventListener('pointerdown', function (ev) {
      var i = cellAt(ev); if (i < 0 || ev.button !== 0) return;
      ev.preventDefault();
      drag = { from: i, add: ev.ctrlKey || ev.metaKey, snapshot: new Set(sel) };
      drag.remove = drag.add && drag.snapshot.has(i);   // Ctrl + clic sur une cellule déjà choisie : elle est retirée de la sélection
      rangeSel(i); refresh(); tds[i].focus({ preventScroll: true });
    });
    document.addEventListener('pointermove', onMove);
    document.addEventListener('pointerup', onUp);
    function onMove(ev) {
      if (!drag) return; var i = cellAt(ev); if (i < 0) return;
      rangeSel(i); refresh();
    }
    function rangeSel(i) {
      sel = drag.add ? new Set(drag.snapshot) : new Set();
      span(drag.from, i).forEach(function (k) { if (drag.remove) sel.delete(k); else sel.add(k); });
    }
    function onUp() { drag = null; }
    grid.addEventListener('keydown', function (ev) {
      var t = ev.target.closest && ev.target.closest('td[data-i]'); if (!t) return;
      var i = Number(t.getAttribute('data-i')), A = rc(i), step = { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] }[ev.key];
      if (ev.key === 'a' && (ev.ctrlKey || ev.metaKey)) { ev.preventDefault(); sel = new Set(tds.map(function (_, k) { return k; })); refresh(); return; }
      if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); sel = ev.ctrlKey ? new Set(sel) : new Set(); sel.add(i); refresh(); return; }
      if (!step) return;
      ev.preventDefault(); ev.stopPropagation();
      var y = Math.max(0, Math.min(ROWS - 1, A[0] + step[0])), x = Math.max(0, Math.min(COLS - 1, A[1] + step[1])), k = y * COLS + x;
      tds.forEach(function (d) { d.tabIndex = -1; }); tds[k].tabIndex = 0; tds[k].focus(); sel = new Set(span(k, k)); refresh();
    });
    all.onclick = function () { sel = new Set(tds.map(function (_, k) { return k; })); refresh(); };
    none.onclick = function () { sel = new Set(); refresh(); };

    /* ---- réglages ciblés ------------------------------------------------------------------------------------------------------------------- */
    var panels = node('div', null, 'dm-themeedit__panels'); tablePane.appendChild(panels);
    var intro = node('p', 'Personnalisation des cellules sélectionnées · les autres cellules ne sont pas modifiées.', 'dm-themeedit__panelhint'); tablePane.insertBefore(intro, panels);
    function box(title) { var b = node('section', null, 'dm-themeedit__card dm-themeedit__box'); b.appendChild(node('h3', title, 'dm-themeedit__boxtitle')); panels.appendChild(b); return b; }
    var status = node('p'); status.setAttribute('role', 'status'); status.className = 'dm-themeedit__status'; attr(status, 'status');
    function chosen() { return Array.from(sel).sort(function (a, b) { return a - b; }); }
    function edit(fn, key) {
      if (busy) return;   // D1-B : aucune modification pendant un enregistrement (elle serait perdue à la resynchronisation)
      if (!sel.size) { status.textContent = 'Sélectionnez au moins une cellule.'; return; }
      status.textContent = ''; cellsDirty = true; if (key) touched[key] = true; chosen().forEach(function (i) { fn(cells[i], i); }); refresh();
    }
    function common(get) { var v = chosen().map(get); return v.length && v.every(function (x) { return x === v[0]; }) ? v[0] : undefined; }   // undefined = état mixte (ou aucune sélection)
    /** Sélecteur de couleur (P10 palettes unifiées) : pastille qui ouvre la palette Trame commune (thème, nuances, standard, récentes,
        Autres couleurs… HEX), comme l'onglet Graphiques (P10-15), et code HEX direct ; onPick(hex). Plus de pastilles propres ni de sélecteur système. */
    function colorWidget(key, onPick, extra) {
      var w = node('div', null, 'dm-themeedit__colors'), current = null;
      var row = node('div', null, 'dm-themeedit__row'), trigger = node('button', null, 'dm-palette-trigger'), hex = node('input', null, 'dm-ui-input');
      trigger.type = 'button'; attr(trigger, key + '-palette', 'Palette Trame'); trigger.setAttribute('aria-haspopup', 'dialog');
      hex.type = 'text'; hex.maxLength = 7; hex.placeholder = '#RRGGBB'; attr(hex, key + '-hex', 'Couleur personnalisée : code HEX');
      function pickHex(v) { var h = P && P.normalize ? P.normalize(v) : (/^#[0-9A-Fa-f]{6}$/.test(v) ? v.toUpperCase() : null); if (!h) { status.textContent = 'Couleur invalide : utilisez #RRGGBB.'; return; } if (P && P.remember) P.remember('fill', h); onPick(h); }
      trigger.onclick = function () {
        if (!P || !P.open) return;
        var pk = P.open({ anchor: trigger, container: overlay, family: 'fill', title: 'Couleur', current: current === undefined ? 'mixed' : current,
          onPick: function (h) { if (h) pickHex(h); } });
        pk.node.style.zIndex = 'calc(var(--dm-z-modal) + 1)';   // au-dessus de la fenêtre des thèmes (comme l'onglet Graphiques)
      };
      hex.onchange = function () { pickHex(hex.value.trim()); };
      row.appendChild(trigger); row.appendChild(hex); if (extra) row.appendChild(extra); w.appendChild(row);
      w.sync = function (value) {   // value : #RRGGBB, null (aucune) ou undefined (mixte)
        current = value; trigger.style.background = value || 'transparent'; trigger.title = value ? 'Couleur — ' + value : value === undefined ? 'Mixte' : 'Aucune';
        hex.value = value || ''; hex.placeholder = value === undefined ? 'Mixte' : '#RRGGBB';
      };
      return w;
    }
    function opt(sel2, list, mixed) { sel2.textContent = ''; if (mixed) { var o = node('option', 'Mixte'); o.value = ''; sel2.appendChild(o); } list.forEach(function (x) { var o = node('option', x[1]); o.value = x[0]; sel2.appendChild(o); }); }

    /* Texte */
    var bt = box('Texte'), row1 = node('div', null, 'dm-themeedit__row');
    var font = node('select', null, 'dm-ui-input'); attr(font, 'font'); row1.appendChild(fld('Police', font));
    var size = node('input', null, 'dm-ui-input'); size.type = 'number'; size.min = '1'; size.max = '4000'; size.step = '0.5'; attr(size, 'size'); row1.appendChild(fld('Taille (pt)', size, 'dm-themeedit__narrow')); bt.appendChild(row1);
    var row2 = node('div', null, 'dm-themeedit__row');
    var bold = node('button', 'B', 'dm-ui-btn dm-themeedit__bold'); bold.type = 'button'; attr(bold, 'bold', 'Gras'); row2.appendChild(bold);
    var align = node('select', null, 'dm-ui-input'); attr(align, 'align'); row2.appendChild(fld('Alignement', align)); bt.appendChild(row2);
    var tcolor = colorWidget('tcolor', function (h) { edit(function (c) { c.color = h; }, 'color'); }); bt.appendChild(fld('Couleur du texte', tcolor));
    font.onchange = function () { if (font.value) edit(function (c) { c.fontFamily = font.value; }); };
    size.onchange = function () { var v = Number(String(size.value).replace(',', '.')); if (!isFinite(v) || v < 1 || v > 4000) { status.textContent = 'Taille attendue de 1 à 4000 pt.'; refresh(); return; } edit(function (c) { c.fontSizePt = v; }, 'size'); };
    bold.onclick = function () { var on = common(function (i) { return eff(i).bold; }) === true; edit(function (c) { c.bold = !on; }); };
    align.onchange = function () { if (align.value) edit(function (c) { c.align = align.value; }); };
    /* Fond */
    var bf = box('Fond des cellules');
    var nofill = node('button', 'Sans fond', 'dm-ui-btn dm-ui-btn--sm'); nofill.type = 'button'; attr(nofill, 'bg-none');
    var fcolor = colorWidget('bg', function (h) { edit(function (c) { c.background = h; }, 'bg'); }, nofill); bf.appendChild(fld('Couleur de remplissage', fcolor));
    nofill.onclick = function () { edit(function (c) { c.background = null; }, 'bg'); };
    /* Bordures */
    var bb = box('Bordures'), presets = node('div', null, 'dm-themeedit__presets'); bb.appendChild(presets);
    function neighbor(i, s) { var A = rc(i), y = A[0] + (s === 'top' ? -1 : s === 'bottom' ? 1 : 0), x = A[1] + (s === 'left' ? -1 : s === 'right' ? 1 : 0); return y < 0 || y >= ROWS || x < 0 || x >= COLS ? -1 : y * COLS + x; }
    /** Une arête est une propriété partagée : écrite sur les deux cellules voisines (représentation technique d'une frontière commune, sans double trait). */
    function setEdge(i, s, spec) {
      function put(k, side) { var c = cells[k]; c.borders = c.borders || {}; if (spec) c.borders[side] = { widthPt: spec.widthPt, dash: spec.dash, color: spec.color }; else delete c.borders[side]; if (!Object.keys(c.borders).length) delete c.borders; }
      put(i, s); var j = neighbor(i, s); if (j >= 0) put(j, OPPOSITE[s]);
    }
    function preset(kind) {
      edit(function (c, i) {
        SIDES.forEach(function (s) {
          var j = neighbor(i, s), inside = j >= 0 && sel.has(j);
          if (kind === 'none') setEdge(i, s, null);
          else if (kind === 'all' || (kind === 'inner' && inside) || (kind === 'outer' && !inside)) setEdge(i, s, cur);
        });
      });
    }
    [['all', 'Toutes'], ['outer', 'Extérieures'], ['inner', 'Intérieures'], ['none', 'Aucune']].forEach(function (p) { var b = node('button', p[1], 'dm-ui-btn dm-ui-btn--sm'); b.type = 'button'; attr(b, 'b-' + p[0]); b.onclick = function () { preset(p[0]); }; presets.appendChild(b); });
    var sideBox = node('div', null, 'dm-themeedit__sides'), sideBtn = {}; sideBox.setAttribute('role', 'group'); sideBox.setAttribute('aria-label', 'Côtés de la bordure');
    SIDES.forEach(function (s) {
      var b = node('button', null, 'dm-themeedit__side dm-themeedit__side--' + s); b.type = 'button'; b.title = SIDE_LABEL[s]; attr(b, 'side-' + s, 'Côté ' + SIDE_LABEL[s].toLowerCase());
      b.onclick = function () { var on = common(function (i) { return !!(cells[i].borders && cells[i].borders[s]); }) === true; edit(function (c, i) { setEdge(i, s, on ? null : cur); }); };
      sideBox.appendChild(b); sideBtn[s] = b;
    });
    var bright = node('div', null, 'dm-themeedit__bright'); var bgrid = node('div', null, 'dm-themeedit__row'); bb.appendChild(bgrid); bgrid.appendChild(sideBox); bgrid.appendChild(bright);
    var bw = node('select', null, 'dm-ui-input'); attr(bw, 'bwidth'); bright.appendChild(fld('Épaisseur', bw));
    var bd = node('select', null, 'dm-ui-input'); attr(bd, 'bdash'); bright.appendChild(fld('Style', bd));
    opt(bw, WIDTHS.map(function (w) { return [String(w), String(w).replace('.', ',') + ' pt']; })); opt(bd, DASHES);
    /** D2 : modification CIBLÉE — chaque bordure existante garde ses autres propriétés (ancien style + propriété modifiée) ; cur ne sert qu'aux NOUVELLES bordures. */
    function restyle(patch) {
      Object.keys(patch).forEach(function (k) { cur[k] = patch[k]; });
      edit(function (c, i) { SIDES.forEach(function (s) { if (cells[i].borders && cells[i].borders[s]) { var old = cells[i].borders[s]; setEdge(i, s, Object.assign({}, old, patch)); } }); });
    }
    bw.onchange = function () { if (bw.value !== '') restyle({ widthPt: Number(bw.value) }); }; bd.onchange = function () { if (bd.value !== '') restyle({ dash: bd.value }); };
    var bcolor = colorWidget('bcolor', function (h) { restyle({ color: h }); }); bb.appendChild(fld('Couleur de la bordure', bcolor));
    tablePane.appendChild(status);

    /* ---- rendu de l'aperçu et synchronisation des contrôles ------------------------------------------------------------------------- */
    function refresh() {
      tds.forEach(function (td, i) {
        var e = eff(i), c = cells[i];
        td.firstChild.nodeValue = preview ? SAMPLE[Math.floor(i / COLS)][i % COLS] : 'Texte';
        td.style.background = e.background || 'transparent'; td.style.color = e.color; td.style.fontFamily = '"' + e.fontFamily + '", Calibri, "Segoe UI", sans-serif';
        td.style.fontSize = e.fontSizePt + 'pt'; td.style.fontWeight = e.bold ? '700' : '400'; td.style.textAlign = e.align;
        td.setAttribute('aria-selected', String(sel.has(i))); td.classList.toggle('is-selected', sel.has(i));
        SIDES.forEach(function (s) {
          var line = td.querySelector('[data-side=' + s + ']'), b = c.borders && c.borders[s];
          var cap = s.charAt(0).toUpperCase() + s.slice(1);   // une arête = une seule bordure CSS (superposée, sans effet sur la géométrie)
          if (b && b.widthPt > 0) { line.style.display = 'block'; line.style['border' + cap + 'Style'] = b.dash; line.style['border' + cap + 'Color'] = b.color || 'currentColor'; line.style['border' + cap + 'Width'] = b.widthPt + 'pt'; }
          else line.style.display = 'none';
        });
      });
      Object.keys(modeBtn).forEach(function (k) { modeBtn[k].setAttribute('aria-pressed', String(mode === k)); });
      count.textContent = sel.size === 0 ? 'Aucune cellule sélectionnée' : sel.size === 1 ? '1 cellule sélectionnée' : sel.size + ' cellules sélectionnées';
      var has = sel.size > 0, g = function (k) { return common(function (i) { return eff(i)[k]; }); };
      var fam = g('fontFamily'); opt(font, FONTS.map(function (f) { return [f, f]; }).concat(fam && FONTS.indexOf(fam) === -1 ? [[fam, fam]] : []), has && fam === undefined); font.value = fam === undefined ? '' : fam;
      var sz = g('fontSizePt'); size.value = sz === undefined ? '' : String(sz); size.placeholder = has && sz === undefined ? 'Mixte' : '';
      var bo = g('bold'); bold.setAttribute('aria-pressed', bo === undefined ? 'mixed' : String(bo)); bold.classList.toggle('is-on', bo === true);
      var al = g('align'); opt(align, ALIGNS, has && al === undefined); align.value = al === undefined ? '' : al;
      tcolor.sync(has ? g('color') : null); fcolor.sync(has ? g('background') : null);
      SIDES.forEach(function (s) { var v = common(function (i) { return !!(cells[i].borders && cells[i].borders[s]); }); sideBtn[s].setAttribute('aria-pressed', v === undefined ? 'mixed' : String(v)); });
      // D2 : par propriété, valeur commune des bordures existantes de la sélection ; sinon état « Mixte » (une simple sélection ne modifie rien)
      var specs = []; chosen().forEach(function (i) { SIDES.forEach(function (s) { var b = cells[i].borders && cells[i].borders[s]; if (b) specs.push(b); }); });
      var same = function (k) { return specs.length ? (specs.every(function (x) { return x[k] === specs[0][k]; }) ? specs[0][k] : undefined) : cur[k]; };
      var bwV = same('widthPt'), bdV = same('dash'), bcV = same('color');
      if (bwV !== undefined) cur.widthPt = bwV; if (bdV !== undefined) cur.dash = bdV; if (bcV !== undefined) cur.color = bcV;
      opt(bw, WIDTHS.map(function (w) { return [String(w), String(w).replace('.', ',') + ' pt']; }).concat(bwV !== undefined && WIDTHS.indexOf(bwV) === -1 ? [[String(bwV), String(bwV).replace('.', ',') + ' pt']] : []), bwV === undefined);
      opt(bd, DASHES, bdV === undefined);
      bw.value = bwV === undefined ? '' : String(bwV); bd.value = bdV === undefined ? '' : bdV; bcolor.sync(bcV);
      Array.from(form.querySelectorAll('[data-dm-th=bold],[data-dm-th=font],[data-dm-th=size],[data-dm-th=align],[data-dm-th^=b-],[data-dm-th^=side-],[data-dm-th=bwidth],[data-dm-th=bdash],[data-dm-th=bg-none]')).forEach(function (n) { n.disabled = !has; });
    }

    /* ---- pied de dialogue (opérations historiques conservées) ------------------------------------------------------------------- */
    var foot = node('div', null, 'dm-workspace-dialog__foot dm-themeedit__foot'); form.appendChild(foot);
    foot.appendChild(node('span', 'Création / modification uniquement · aucun objet du Workspace n’est modifié', 'dm-themeedit__footmsg'));
    function button(label, fn, cls) { var b = node('button', label, 'dm-ui-btn' + (cls ? ' ' + cls : '')); b.type = 'button'; b.onclick = fn; foot.appendChild(b); return b; }
    var remove = attr(button('Supprimer le modèle', function () {   // P10-16 : opération destructrice secondaire, confirmée
      if (busy || chartBusy || !selected || !catalog) return;
      var cible = (catalog.themes.filter(function (x) { return x.id === selected; })[0] || {}).name || selected;
      decide({ title: 'Supprimer ce thème ?', text: 'Le thème de tableau « ' + cible + ' » sera supprimé du catalogue partagé. Les tableaux déjà mis en forme conservent leurs styles.',
        actions: [['cancel', 'Annuler'], ['delete', 'Supprimer le thème', 'dm-ui-btn--danger']] }).then(function (v) { if (v === 'delete') persist(true); });
    }), 'remove');
    remove.style.display = 'none';   // suppression depuis le panneau « Mes thèmes » (même confirmation)
    var apply = attr(button('Appliquer au tableau', function () {
      var t = values(); if (!t) return;
      // P10-21 : thème COMPLET (fond / texte de base ET styles individuels des cellules) par le moteur commun de la galerie (theme-apply.js) ;
      // avant P10-21, seuls le fond, le texte et la taille de base étaient transmis : les styles des cellules n'étaient jamais appliqués.
      if (cfg.onApply && cfg.onApply(t)) close();
    }), 'apply'); apply.title = 'Applique le thème en cours (styles des cellules compris) au tableau sélectionné ; vos réglages personnalisés restent prioritaires';    attr(button('Fermer', function () { requestClose(); }), 'close');
    var save = attr(button('Sauvegarder le thème', function () { persist(false); }, 'dm-ui-btn--primary'), 'save');

    /* ---- thème <-> état de travail --------------------------------------------------------------------------------------------------------- */
    /** Fond / texte / taille de BASE du thème (champs historiques, utilisés par « Appliquer au tableau ») : valeur effective commune à toutes les cellules
        quand elle est unique, sinon la base chargée (aucune valeur inventée). */
    function derivedBase() {
      var out = { bg: base.bg, color: base.color, size: base.size };
      var uni = function (get) { var v = tds.map(function (_, i) { return get(eff(i)); }); return v.every(function (x) { return x === v[0]; }) ? v[0] : undefined; };
      var bg = uni(function (e) { return e.background; }), co = uni(function (e) { return e.color; }), sz = uni(function (e) { return e.fontSizePt; });
      // D1-B : une propriété générale n'est dérivée que si elle a été éditée (l'uniformité seule n'est pas une preuve de modification volontaire)
      if (touched.bg && typeof bg === 'string') out.bg = bg; if (touched.color && typeof co === 'string') out.color = co;
      // D3 : la taille générale (contrat 1 à 4 000 pt) n'est dérivée que si elle respecte son propre contrat ; une taille de cellule de 2 à 4 pt reste dans cells
      if (touched.size && typeof sz === 'number' && sz >= 1 && sz <= 4000) out.size = sz;
      return out;
    }
    function values() {
      var b = derivedBase();
      // D1 : un thème existant repart de SES propriétés d'origine (id, zebra, en-tête, bande, taille…) ; seules les propriétés éditées changent
      var result = original ? JSON.parse(JSON.stringify(original)) : { id: selected || 'theme-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 8), zebra: false };
      result.name = (original && name.value === original.name) ? original.name : name.value.trim();   // D7 : un nom historique non modifié reste strictement identique
      result.bodyBackground = b.bg; result.bodyColor = b.color;
      if (!original) {   // nouveau thème : clés historiques du catalogue (format serveur inchangé) neutres, jamais affichées
        result.headerBackground = result.bodyBackground; result.headerColor = result.bodyColor; result.bodyBandBackground = result.bodyBackground;
      }
      if (b.size) result.fontSizePt = b.size;
      if (cellsDirty || !original) {   // D1-B : sans modification individuelle, `cells` d'origine (présent, vide ou absent) est conservé tel quel
        var explicit = cells.some(function (c) { return Object.keys(c).length; });
        if (explicit || (original && original.cells)) result.cells = JSON.parse(JSON.stringify(cells)); else delete result.cells;
      }
      if (!(original && name.value === original.name) && !P.nameOk(result.name)) { status.textContent = 'Nom attendu : 1 à 80 caractères.'; name.focus(); return null; }
      if (!(original && name.value === original.name) && catalog && catalog.themes.some(function (x) { return x.id !== result.id && x.name === result.name; })) { status.textContent = 'Un thème portant ce nom existe déjà.'; name.focus(); return null; }   // POC n° 15
      return result;
    }
    function load(t) {
      touched = {}; cellsDirty = false;
      original = t ? JSON.parse(JSON.stringify(t)) : null;
      base = t ? { bg: t.bodyBackground, color: t.bodyColor, size: typeof t.fontSizePt === 'number' ? t.fontSizePt : null } : { bg: '#FFFFFF', color: '#000000', size: null };
      cells = Array.from({ length: N }, function (_, i) { return t && t.cells ? JSON.parse(JSON.stringify(t.cells[i] || {})) : {}; });   // ancien thème : aucun style individuel ajouté
      name.value = t ? t.name : ''; sel = new Set([0]); status.textContent = ''; refresh(); tableRef = tableSnap();
    }
    function tableSnap() { return JSON.stringify({ n: name.value, b: base, c: cells }); }
    function tableDirty() { return tableSnap() !== tableRef; }
    function controls() { renderLibLater(); name.disabled = busy || chartBusy; save.disabled = busy || chartBusy || !catalog; remove.disabled = busy || chartBusy || !selected; apply.disabled = busy || chartBusy || el0.locked; Object.keys(tabBtn).forEach(function (k) { tabBtn[k].disabled = busy || chartBusy; }); select.disabled = busy || !catalog; }
    function renderList() {
      select.textContent = ''; var fresh = node('option', 'Nouveau thème'); fresh.value = ''; select.appendChild(fresh);
      catalog.themes.forEach(function (t) { var o = node('option', t.name); o.value = t.id; select.appendChild(o); }); select.value = selected; controls();
    }
    function charger(id) { selected = id; select.value = id; load(catalog.themes.filter(function (x) { return x.id === id; })[0]); controls(); }
    select.onchange = function () {   // P10-16 : le brouillon actif n'est jamais remplacé silencieusement
      var cible = select.value;
      if (busy || chartBusy) { select.value = selected; return; }
      if (!tableDirty()) { charger(cible); return; }
      select.value = selected;
      decide({ title: 'Modifications non sauvegardées', text: 'Le thème de tableau en cours a été modifié. Que voulez-vous faire avant de changer de modèle ?' }).then(function (v) {
        if (v === 'discard') charger(cible);
        else if (v === 'save') persist(false).then(function (ok) { if (ok) charger(cible); });
      });
    };
    function persist(deleting) {
      if (busy || chartBusy || !catalog) return Promise.resolve(false);   // un seul enregistrement à la fois (catalogue partagé, contrôle de révision)
      var t = deleting ? null : values(); if (!deleting && !t) return Promise.resolve(false);
      var next = JSON.parse(JSON.stringify(catalog)), pos = next.themes.findIndex(function (x) { return x.id === selected; });
      if (deleting) next.themes = next.themes.filter(function (x) { return x.id !== selected; });
      else if (pos >= 0) next.themes[pos] = t; else next.themes.push(t);   // D1 : le thème garde sa place, les autres thèmes ne sont pas touchés
      busy = true; controls(); status.textContent = 'Enregistrement…';
      var ok = false;
      return P.saveCatalog(next).then(function (c) {
        if (closed) return; catalog = c; selected = t ? t.id : ''; renderList();
        if (deleting) load(null);
        else {   // D1-B : resynchronisation sur le thème effectivement enregistré (catalogue serveur) ; sélection et édition conservées
          var saved = c.themes.filter(function (x) { return x.id === t.id; })[0] || t;
          original = JSON.parse(JSON.stringify(saved)); touched = {}; cellsDirty = false;
          base = { bg: saved.bodyBackground, color: saved.bodyColor, size: typeof saved.fontSizePt === 'number' ? saved.fontSizePt : null };
          cells = Array.from({ length: N }, function (_, i) { return saved.cells ? JSON.parse(JSON.stringify(saved.cells[i] || {})) : {}; });
          refresh(); tableRef = tableSnap();
        }
        ok = true;
        status.textContent = deleting ? 'Modèle supprimé. Les tableaux déjà mis en forme sont conservés.' : 'Modèle enregistré dans le catalogue partagé.';
      }).catch(function (e) {   // brouillon conservé ; catalogue relu (révision à jour) pour permettre une nouvelle tentative
        if (closed) return;
        status.textContent = (e && e.message ? e.message : 'Enregistrement impossible.') + ' Votre brouillon est conservé : vous pouvez réessayer.';
        P.readCatalog().then(function (c) { if (!closed) catalog = c; }).catch(function () {});
      }).then(function () { busy = false; if (!closed) controls(); afterSave(ok); return ok; });
    }
    /** P10-16 : décision modale dans la fenêtre (Revenir à l'édition / Abandonner / Sauvegarder, ou actions fournies) ; Échap = première action. */
    function decide(o) {
      return new Promise(function (resolve) {
        var acts = o.actions || DECIDE_DEFAULT, veil = node('div', null, 'dm-themeedit__veil'), box = node('div', null, 'dm-themeedit__decision');
        box.setAttribute('role', 'alertdialog'); box.setAttribute('aria-modal', 'true');
        var h = node('h3', o.title, 'dm-themeedit__decisiontitle'); h.id = 'dm-th-decision-' + Date.now(); box.setAttribute('aria-labelledby', h.id); box.appendChild(h);
        box.appendChild(node('p', o.text, 'dm-themeedit__decisiontext'));
        var row = node('div', null, 'dm-themeedit__decisionactions'); box.appendChild(row); veil.appendChild(box); form.appendChild(veil);
        var fin = function (v) { if (deciding !== fin) return; deciding = null; veil.remove(); resolve(v); };
        fin.esc = acts[0][0]; deciding = fin;
        acts.forEach(function (a) { var b = node('button', a[1], 'dm-ui-btn' + (a[2] ? ' ' + a[2] : '')); b.type = 'button'; b.onclick = function () { fin(a[0]); }; row.appendChild(b); });
        row.firstChild.focus();
      });
    }
    function renderLibLater() { if (typeof renderLib === 'function') renderLib(); }
    function couleurs(t, chart) {   // aperçu discret : couleurs réellement enregistrées seulement
      var c = chart ? ((t.style && Array.isArray(t.style.palette)) ? t.style.palette : []) : [t.bodyBackground, t.bodyColor, t.headerBackground].concat((t.cells || []).map(function (x) { return x && x.background; }));
      return c.filter(function (v, i) { return typeof v === 'string' && /^#[0-9A-Fa-f]{6}$/.test(v) && c.indexOf(v) === i; }).slice(0, 4);
    }
    function renderLib() {
      if (typeof libList === 'undefined' || !libList) return;
      var chart = tab === 'chart', items = chart ? (chartsTab ? chartsTab.themes() : ((catalog && catalog.chartThemes) || [])) : ((catalog && catalog.themes) || []);
      var cur = chart ? (chartsTab ? chartsTab.currentId() : '') : selected, lock = busy || chartBusy || !catalog;
      var q = libSearch.value.trim().toLocaleLowerCase('fr-FR');
      var vus = items.slice().sort(function (a, b) { return a.name.localeCompare(b.name, 'fr'); }).filter(function (t) { return t.name.toLocaleLowerCase('fr-FR').indexOf(q) !== -1; });
      libCount.textContent = catalog ? String(items.length) : '…';
      libFiltre.textContent = q ? vus.length + ' résultat' + (vus.length > 1 ? 's' : '') + ' sur ' + items.length : '';
      libList.textContent = '';
      var TG = DM.workspace.themeGallery;
      if (TG && catalog) TG.favorites.prune(chart ? 'chart' : 'table', items.map(function (t) { return t.id; }));   // P10-21 : thème supprimé → favori retiré
      vus.forEach(function (t) {
        var b = node('button', null, 'dm-themeedit__libitem'); b.type = 'button'; attr(b, 'lib-item'); b.setAttribute('data-id', t.id); b.setAttribute('data-kind', chart ? 'chart' : 'table');
        b.setAttribute('aria-pressed', String(t.id === cur)); b.title = t.name; b.disabled = lock;
        var txt = node('span', null, 'dm-themeedit__libtext'); txt.appendChild(node('span', t.name, 'dm-themeedit__libname')); txt.appendChild(node('span', chart ? 'Thème graphique' : 'Thème de tableau', 'dm-themeedit__libnote')); b.appendChild(txt);
        var sw = node('span', null, 'dm-themeedit__libswatches'); couleurs(t, chart).forEach(function (c) { var x = node('i', null, 'dm-themeedit__libswatch'); x.style.background = c; sw.appendChild(x); }); b.appendChild(sw);
        b.onclick = function () { choisirTheme(t.id); };
        if (!TG) { libList.appendChild(b); return; }
        // P10-21 : cœur de favori (bouton DISTINCT, à côté de l'entrée : ne charge ni n'applique le thème ; même mémoire que la galerie)
        var row = node('div', null, 'dm-themeedit__librow'); row.appendChild(b);
        row.appendChild(TG.heartButton(chart ? 'chart' : 'table', t, null));
        libList.appendChild(row);
      });
      if (!vus.length) libList.appendChild(node('p', !catalog ? 'Chargement du catalogue…' : items.length ? 'Aucun résultat pour cette recherche.' : 'Aucun thème enregistré. Créez votre premier thème.', 'dm-themeedit__libempty'));
      var has = !!cur && items.some(function (t) { return t.id === cur; });
      libNew.disabled = lock; libDup.disabled = libRen.disabled = libDel.disabled = lock || !has;
    }
    function choisirTheme(id) {   // même gestionnaire protégé que l'ancien sélecteur (décision à trois choix si brouillon modifié)
      if (busy || chartBusy) return;
      if (tab === 'chart') { if (chartsTab) chartsTab.pick(id); return; }
      select.value = id; select.onchange();
    }
    function dupliquerTableau() {   // POC : copie de travail « Nom — copie », non enregistrée ; nouvel identifiant ; original intact
      if (busy || chartBusy || !selected || !catalog) return;
      var id = selected;
      var suite = function () {
        var src = catalog.themes.filter(function (x) { return x.id === id; })[0]; if (!src) return;
        load(src);
        original = JSON.parse(JSON.stringify(src)); original.id = 'theme-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 8);
        selected = ''; select.value = ''; name.value = src.name + ' \u2014 copie'; tableRef = ''; controls(); name.focus(); name.select();
      };
      if (!tableDirty()) { suite(); return; }
      decide({ title: 'Modifications non sauvegardées', text: 'Le thème de tableau en cours a été modifié. Que voulez-vous faire avant de continuer ?' }).then(function (v) {
        if (v === 'discard') suite(); else if (v === 'save') persist(false).then(function (ok) { if (ok) suite(); });
      });
    }
    libSearch.oninput = renderLib;   // filtrage seulement : aucune sélection ni écriture
    libNew.onclick = function () { choisirTheme(''); };
    libDup.onclick = function () { if (tab === 'chart') { if (chartsTab) chartsTab.duplicate(); } else dupliquerTableau(); };
    libRen.onclick = function () {
      if (tab === 'chart') { if (chartsTab) chartsTab.rename(); return; }
      if (busy || chartBusy || !selected) return;
      name.focus(); name.select(); status.textContent = 'Saisissez le nouveau nom, puis cliquez sur \u00ab Sauvegarder le thème \u00bb.';
    };
    libDel.onclick = function () { if (tab === 'chart') { if (chartsTab) chartsTab.remove(); } else remove.onclick(); };
    function dirtyTabs() { var d = []; if (tableDirty()) d.push('table'); if (chartsTab && chartsTab.dirty()) d.push('chart'); return d; }
    /** Fermer / Échap : jamais de perte silencieuse ; pendant un enregistrement la fermeture est DIFFÉRÉE jusqu'à sa réussite (échec : la fenêtre reste ouverte). */
    function requestClose() {
      if (closed || deciding) return;
      if (busy || chartBusy) { pendingClose = true; status.textContent = 'Enregistrement en cours : la fenêtre se fermera après la sauvegarde.'; return; }
      var d = dirtyTabs();
      if (!d.length) { close(); return; }
      var quoi = d.map(function (k) { return k === 'table' ? 'thème de tableau' : 'thème graphique'; }).join(' et ');
      decide({ title: 'Modifications non sauvegardées', text: 'Le ' + quoi + ' en cours contient des modifications non sauvegardées. Que voulez-vous faire ?' }).then(function (v) {
        if (v === 'discard') close();
        else if (v === 'save') saveAll(d).then(function (ok) { if (ok && !dirtyTabs().length) close(); });
      });
    }
    function saveAll(list) {   // enregistrements successifs (un seul à la fois : catalogue partagé, révision)
      return list.reduce(function (p, k) {
        return p.then(function (ok) { if (!ok) return false; tab = k; showTab(); return k === 'table' ? persist(false) : chartsTab.save(); });
      }, Promise.resolve(true));
    }
    function afterSave(ok) { if (!pendingClose) return; pendingClose = false; if (ok) requestClose(); }
    function setPreview(b) {   // données fictives dans les deux aperçus ; aucune personnalisation ni sélection modifiée
      preview = !!b; vis.setAttribute('aria-pressed', String(preview)); vis.classList.toggle('is-active', preview);
      vis.textContent = preview ? '\u25C9 Visualiser : ON' : '\u25C9 Visualiser'; refresh(); if (chartsTab) chartsTab.setPreview(preview);
    }
    function close() { if (closed) return; closed = true; document.removeEventListener('pointermove', onMove); document.removeEventListener('pointerup', onUp); P.close(false); overlay.remove(); if (cfg.onClose) cfg.onClose(); if (previous && previous.isConnected) previous.focus(); }
    form.onsubmit = function (e) { e.preventDefault(); };
    form.onkeydown = function (e) {
      e.stopPropagation(); if (e.key === 'Escape') { e.preventDefault(); if (deciding) deciding(deciding.esc); else requestClose(); return; }
      if (e.key === 'Tab') { var list = Array.prototype.slice.call((deciding ? form.querySelector('.dm-themeedit__veil') : form).querySelectorAll('input,select,button,td[tabindex="0"]')).filter(function (n) { return !n.disabled && n.offsetParent !== null; }), i = list.indexOf(document.activeElement); e.preventDefault(); list[(i + (e.shiftKey ? -1 : 1) + list.length) % list.length].focus(); }
    };
    overlay.appendChild(form); cfg.root.appendChild(overlay); showTab(); refresh(); controls(); tableRef = tableSnap(); if (tab === 'table') name.focus();
    P.readCatalog().then(function (c) { if (!closed) { catalog = c; renderList(); if (chartsTab) chartsTab.refresh(); } }).catch(function (e) { if (!closed) status.textContent = e.message; });
  };
})(window.DeckMaker);
