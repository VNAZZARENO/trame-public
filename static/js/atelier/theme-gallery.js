/* ==========================================================================
   Trame — P10-21 : galerie du bouton « Thèmes » (ruban Accueil) — appliquer un thème enregistré au tableau ou au graphique sélectionné.
   Un clic sur une carte = application IMMÉDIATE (moteur unique theme-apply.js, un pas d'annulation) ; le cœur (favori) est un bouton
   DISTINCT qui n'applique jamais rien ; « Gérer mes thèmes » ouvre l'éditeur existant (P10-15 / P10-16).
   Favoris : identifiants stables des thèmes, mémorisés par utilisateur dans le navigateur (localStorage, comme les couleurs récentes de la
   palette) — jamais dans le catalogue partagé (aucun partage entre utilisateurs, aucune donnée de présentation). Un identifiant qui n'existe
   plus dans le catalogue est retiré (suppression d'un thème favori). Miniatures : styles RÉELS du thème sur des données fictives.
   ========================================================================== */
(function (DM) {
  'use strict';
  DM.workspace = DM.workspace || {};
  var STORE = 'dm-themes-favoris-v1', KINDS = ['table', 'chart'], SVGNS = 'http://www.w3.org/2000/svg';

  function h(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = text; return n; }
  function s(tag, attrs) { var n = document.createElementNS(SVGNS, tag); Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); }); return n; }
  function hex(v) { return typeof v === 'string' && /^#[0-9A-Fa-f]{6}$/.test(v) ? v : null; }

  /* ---- favoris -------------------------------------------------------------------------------------------------------------------------- */
  var memory = null;
  function load() {
    if (memory) return memory;
    memory = { table: [], chart: [] };
    try {
      var v = JSON.parse(window.localStorage.getItem(STORE) || 'null');
      if (v && typeof v === 'object') KINDS.forEach(function (k) { if (Array.isArray(v[k])) memory[k] = v[k].filter(function (x, i, a) { return typeof x === 'string' && a.indexOf(x) === i; }); });
    } catch (e) { /* stockage indisponible : favoris de la session seulement */ }
    return memory;
  }
  function save() { try { window.localStorage.setItem(STORE, JSON.stringify(memory)); } catch (e) { /* session seulement */ } }
  var favorites = Object.freeze({
    list: function (kind) { return load()[kind].slice(); },
    has: function (kind, id) { return load()[kind].indexOf(id) !== -1; },
    toggle: function (kind, id) {
      var m = load(), i = m[kind].indexOf(id);
      if (i === -1) m[kind].push(id); else m[kind].splice(i, 1);
      save();
      return i === -1;
    },
    /** Retire les favoris dont le thème n'existe plus (catalogue relu) ; jamais de copie ni d'écriture dans le catalogue. */
    prune: function (kind, ids) {
      var m = load(), keep = m[kind].filter(function (id) { return ids.indexOf(id) !== -1; });
      if (keep.length !== m[kind].length) { m[kind] = keep; save(); }
    },
    reload: function () { memory = null; return load(); }
  });

  /* ---- miniatures (styles réels, données fictives) ------------------------------------------------------------------------------------ */
  function tableMini(t) {
    var g = h('span', 'dm-themegallery__mini dm-themegallery__mini--table');
    g.setAttribute('aria-hidden', 'true');
    for (var i = 0; i < 30; i++) {
      var c = (t.cells && t.cells[i]) || {}, cell = h('span', 'dm-themegallery__cell'), b = c.borders || {};
      cell.style.background = hex(c.background) || hex(t.bodyBackground) || '#FFFFFF';
      var bar = h('i'); bar.style.background = hex(c.color) || hex(t.bodyColor) || '#000000'; if (c.bold) bar.style.height = '2px'; cell.appendChild(bar);
      ['top', 'right', 'bottom', 'left'].forEach(function (side) {
        var x = b[side];
        if (x && hex(x.color) && x.widthPt > 0) cell.style['border' + side[0].toUpperCase() + side.slice(1)] = Math.min(2, Math.max(1, Math.round(x.widthPt))) + 'px ' + (x.dash === 'dashed' ? 'dashed' : x.dash === 'dotted' ? 'dotted' : 'solid') + ' ' + x.color;
      });
      g.appendChild(cell);
    }
    return g;
  }
  function chartMini(t) {
    var st = t.style || {}, pal = Array.isArray(st.palette) && st.palette.length ? st.palette : (DM.contracts ? DM.contracts.CHART_PALETTE : ['#2A78D6']);
    var svg = s('svg', { viewBox: '0 0 96 56', 'class': 'dm-themegallery__mini dm-themegallery__mini--chart', 'aria-hidden': 'true' });
    var fb = st.frameBorder && st.frameBorder.enabled !== false && hex(st.frameBorder.color) ? st.frameBorder.color : null;
    svg.appendChild(s('rect', { x: 0.5, y: 0.5, width: 95, height: 55, fill: hex(st.background) || '#FFFFFF', stroke: fb || 'none' }));
    var pa = st.plotArea || {};
    if (hex(pa.background)) svg.appendChild(s('rect', { x: 8, y: 6, width: 82, height: 42, fill: pa.background, 'fill-opacity': typeof pa.opacity === 'number' ? pa.opacity : 1 }));
    var gv = (st.gridlines && st.gridlines.value) || {}, grid = hex(gv.color) || '#E4E7EC';
    if (st.showGridlines !== false && gv.show !== false) [14, 26, 38].forEach(function (y) { svg.appendChild(s('line', { x1: 8, x2: 90, y1: y, y2: y, stroke: grid, 'stroke-width': 0.6, 'stroke-dasharray': gv.dash === 'dash' ? '3 2' : gv.dash === 'dot' ? '1 2' : 'none' })); });
    var hs = [24, 32, 18, 36], n = Math.min(4, pal.length);
    hs.forEach(function (v, j) { for (var i = 0; i < Math.min(2, n); i++) svg.appendChild(s('rect', { x: 12 + j * 19 + i * 6, y: 48 - v * (1 - 0.25 * i), width: 5, height: v * (1 - 0.25 * i), fill: pal[i % pal.length] })); });
    if (n > 2) svg.appendChild(s('polyline', { points: '12,30 31,22 50,27 69,14 88,18', fill: 'none', stroke: pal[2 % pal.length], 'stroke-width': Math.min(3, Math.max(1, (st.lineWidthPt || 2) / 1.5)) }));
    svg.appendChild(s('line', { x1: 8, x2: 90, y1: 48, y2: 48, stroke: '#98A2B3', 'stroke-width': 0.8 }));
    return svg;
  }
  function heart(filled) {
    var svg = s('svg', { viewBox: '0 0 24 24', width: 16, height: 16, 'aria-hidden': 'true' });
    svg.appendChild(s('path', { d: 'M12 20.5s-7.5-4.6-9.3-9.2C1.4 8 3.3 4.5 6.9 4.5c2 0 3.4 1.1 4.1 2.4.7-1.3 2.1-2.4 4.1-2.4 3.6 0 5.5 3.5 4.2 6.8-1.8 4.6-9.3 9.2-9.3 9.2z',
      fill: filled ? 'currentColor' : 'none', stroke: 'currentColor', 'stroke-width': 1.8, 'stroke-linejoin': 'round' }));
    return svg;
  }
  /** Cœur de favori (bouton distinct) ; onToggle(nouvel état). Utilisé par la galerie et par la liste « Mes thèmes » de l'éditeur. */
  function heartButton(kind, theme, onToggle) {
    var b = h('button', 'dm-themegallery__fav');
    b.type = 'button';
    var sync = function () {
      var on = favorites.has(kind, theme.id);
      b.setAttribute('aria-pressed', String(on));
      b.setAttribute('aria-label', (on ? 'Retirer des favoris : ' : 'Ajouter aux favoris : ') + theme.name);
      b.title = on ? 'Retirer des favoris' : 'Ajouter aux favoris';
      b.textContent = ''; b.appendChild(heart(on));
    };
    b.setAttribute('data-dm-fav', theme.id);
    b.addEventListener('mousedown', function (e) { e.preventDefault(); });
    b.addEventListener('click', function (e) { e.preventDefault(); e.stopPropagation(); var on = favorites.toggle(kind, theme.id); sync(); if (onToggle) onToggle(on); });
    sync();
    return b;
  }

  /* ---- galerie --------------------------------------------------------------------------------------------------------------------------- */
  /**
   * ctx : { kind: 'table' | 'chart', appliedId: id du thème appliqué à l'objet (ou null), load(): Promise<liste des thèmes du type>,
   *         base: [{ id, label, theme, swatch }] (thèmes de base du tableau), apply(theme): boolean, manage(), close() }
   */
  function create(ctx) {
    var kind = ctx.kind, themes = null, error = null;
    var node = h('div', 'dm-themegallery');
    node.setAttribute('role', 'group'); node.setAttribute('aria-label', kind === 'table' ? 'Thèmes de tableau' : 'Thèmes de graphique');
    var head = h('div', 'dm-themegallery__head');
    var title = h('span', 'dm-themegallery__title', kind === 'table' ? 'Thèmes de tableau' : 'Thèmes de graphique');
    var search = h('input', 'dm-ui-input dm-themegallery__search');
    search.type = 'search'; search.placeholder = 'Rechercher un thème…'; search.setAttribute('aria-label', 'Rechercher un thème'); search.setAttribute('data-dm-tg', 'search');
    head.appendChild(title); head.appendChild(search);
    var body = h('div', 'dm-themegallery__body');
    var foot = h('div', 'dm-themegallery__foot');
    var manage = h('button', 'dm-ui-btn dm-ui-btn--sm', 'Gérer mes thèmes');
    manage.type = 'button'; manage.setAttribute('data-dm-tg', 'manage'); manage.title = 'Créer, modifier, renommer, dupliquer ou supprimer vos thèmes (éditeur de thèmes)';
    manage.addEventListener('click', function () { ctx.manage(); });
    foot.appendChild(manage);
    node.appendChild(head); node.appendChild(body); node.appendChild(foot);

    function card(t) {
      var wrap = h('div', 'dm-themegallery__card');
      wrap.setAttribute('data-dm-tg-card', t.id);
      if (t.id === ctx.appliedId) wrap.classList.add('is-applied');
      var b = h('button', 'dm-themegallery__apply');
      b.type = 'button'; b.title = t.name; b.setAttribute('data-dm-tg-apply', t.id);
      b.setAttribute('aria-label', 'Appliquer le thème « ' + t.name + ' »' + (t.id === ctx.appliedId ? ' (appliqué)' : ''));
      b.appendChild(kind === 'table' ? tableMini(t) : chartMini(t));
      b.appendChild(h('span', 'dm-themegallery__name', t.name));
      b.addEventListener('click', function () { ctx.apply(t); });
      wrap.appendChild(b);
      wrap.appendChild(heartButton(kind, t, function () { render(); var f = node.querySelector('[data-dm-fav="' + cssId(t.id) + '"]'); if (f) f.focus(); }));
      return wrap;
    }
    function cssId(id) { return String(id).replace(/["\\]/g, '\\$&'); }
    function section(label, list, key) {
      var sec = h('section', 'dm-themegallery__section');
      sec.setAttribute('data-dm-tg-section', key);
      sec.appendChild(h('h4', 'dm-themegallery__sectiontitle', label));
      var grid = h('div', 'dm-themegallery__grid');
      list.forEach(function (t) { grid.appendChild(card(t)); });
      sec.appendChild(grid);
      body.appendChild(sec);
    }
    function render() {
      body.textContent = '';
      if (error) { body.appendChild(h('p', 'dm-themegallery__empty', 'Catalogue des thèmes indisponible : ' + error)); return; }
      if (!themes) { body.appendChild(h('p', 'dm-themegallery__empty', 'Chargement des thèmes…')); return; }
      if (ctx.base && ctx.base.length) {   // thèmes de base du tableau (fond et texte), même moteur d'application
        var row = h('div', 'dm-themegallery__base');
        row.setAttribute('data-dm-tg-section', 'base');
        ctx.base.forEach(function (bt) {
          var b = h('button', 'dm-themegallery__chip'); b.type = 'button'; b.setAttribute('data-dm-tg-base', bt.id); b.title = bt.label;
          var sw = h('i'); sw.style.background = bt.theme.bodyBackground; sw.style.color = bt.theme.bodyColor; sw.textContent = 'A'; b.appendChild(sw);
          b.appendChild(h('span', null, bt.label));
          if (bt.id === ctx.appliedId) b.classList.add('is-applied');
          b.addEventListener('click', function () { ctx.apply(bt.theme); });
          row.appendChild(b);
        });
        var bs = h('section', 'dm-themegallery__section'); bs.appendChild(h('h4', 'dm-themegallery__sectiontitle', 'Thèmes de base')); bs.appendChild(row); body.appendChild(bs);
      }
      var q = search.value.trim().toLocaleLowerCase('fr-FR');
      var all = themes.slice().sort(function (a, b) { return a.name.localeCompare(b.name, 'fr'); }).filter(function (t) { return !q || t.name.toLocaleLowerCase('fr-FR').indexOf(q) !== -1; });
      var favs = all.filter(function (t) { return favorites.has(kind, t.id); });
      if (favs.length) section('Favoris', favs, 'favorites');
      if (all.length) section('Tous les thèmes', all, 'all');
      else body.appendChild(h('p', 'dm-themegallery__empty', themes.length ? 'Aucun thème ne correspond à cette recherche.'
        : 'Aucun thème ' + (kind === 'table' ? 'de tableau' : 'graphique') + ' enregistré. Créez-en un avec « Gérer mes thèmes ».'));
    }
    search.addEventListener('input', render);
    search.addEventListener('keydown', function (e) { if (e.key === 'Escape' && search.value) { e.preventDefault(); e.stopPropagation(); search.value = ''; render(); } });
    render();
    ctx.load().then(function (list) {
      themes = Array.isArray(list) ? list : [];
      favorites.prune(kind, themes.map(function (t) { return t.id; }));
      render();
    }).catch(function (e) { error = (e && e.message) || 'erreur inconnue'; render(); });
    return { node: node, refresh: render };
  }

  DM.workspace.themeGallery = Object.freeze({ create: create, favorites: favorites, heartButton: heartButton, tableMini: tableMini, chartMini: chartMini });
})(window.DeckMaker = window.DeckMaker || {});
