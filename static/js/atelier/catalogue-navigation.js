/* P11-27 : classification Trame et cache des seules métadonnées. Aucun historique, aucune déduplication financière. */
(function (DM) {
  'use strict';
  var esc = function (v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
  }); };
  function norm(v) { return String(v || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[’‘]/g, "'").replace(/\s+/g, ' ').trim(); }
  var indexes = new WeakMap();
  var preferredMode = 'universes';
  function mode(cat) {
    if (!cat.displayMode) {
      try { preferredMode = localStorage.getItem('trame-catalogue-affichage') || preferredMode; } catch (_) {}
      cat.displayMode = preferredMode === 'categories' ? 'categories' : 'universes';
    }
    return cat.displayMode;
  }
  function setMode(cat, value) {
    if (value !== 'universes' && value !== 'categories') return;
    if (mode(cat) === value) return;
    if (value === 'categories') { cat.legacyUniverse = cat.universe; cat.universe = (cat.path || [])[2] || null; }
    else cat.universe = cat.legacyUniverse || null;
    cat.displayMode = preferredMode = value;
    try { localStorage.setItem('trame-catalogue-affichage', value); } catch (_) {}
  }
  function switchHtml(cat) {
    return '<div class="dm-cnav-switch" role="group" aria-label="Affichage du catalogue">' + [['universes', 'Univers'], ['categories', 'Catégories']].map(function (v) {
      return '<button type="button" data-catalog-mode="' + v[0] + '" data-dm-focus-key="catalog-mode-' + v[0] + '" aria-pressed="' + (mode(cat) === v[0]) + '">' + v[1] + '</button>';
    }).join('') + '</div>';
  }
  function index(data) {
    if (indexes.has(data)) return indexes.get(data);
    var config = data.classification, categories = config.categories, valid = new Set(), groups = new Map(), universes = new Map(), paths = new Map();
    categories.forEach(function (c) { c.subs.forEach(function (s) { valid.add(c.id + '/' + s[0]); }); });
    function checked(a) { return (a || []).filter(function (p) { return valid.has(p); }); }
    function matches(rule, u) { return (rule.ids || []).indexOf(u.universeId) !== -1 || (rule.labels || []).some(function (label) { return norm(label) === norm(u.label || u.universeId); }); }
    data.universes.forEach(function (u) {
      universes.set(u.universeId, u);
      var p = [];
      (config.universeRules || []).forEach(function (r) { if (matches(r, u)) p = p.concat(checked(r.paths)); });
      paths.set(u.universeId, Array.from(new Set(p.length ? p : ['other/unknown'])));
    });
    data.series.forEach(function (s) {
      var p = (paths.get(s.universeId) || ['other/unknown']).slice();
      (config.seriesRules || []).forEach(function (r) {
        if ((r.seriesIds || []).indexOf(s.seriesId) === -1) return;
        p = r.mode === 'replace' ? checked(r.paths) : p.concat(checked(r.paths));
      });
      if (!p.length) p = ['other/unknown'];
      var prefixes = new Set();
      p.forEach(function (v) { prefixes.add(v); prefixes.add(v.split('/')[0]); });
      prefixes.forEach(function (v) { if (!groups.has(v)) groups.set(v, []); groups.get(v).push(s); });
    });
    var populated = new Set(data.series.map(function (s) { return s.universeId; }));
    var unknown = data.universes.filter(function (u) {
      return !populated.has(u.universeId) && (u.catalogueStatus !== 'ready' || u.seriesCount > 0);
    });
    function records(prefix) { return groups.get(prefix) || []; }
    function uncertain(prefix) { return unknown.filter(function (u) { return paths.get(u.universeId).some(function (p) { return p === prefix || p.indexOf(prefix + '/') === 0; }); }); }
    function visible(prefix) { return records(prefix).length > 0 || uncertain(prefix).length > 0; }
    var result = { categories: categories, universes: universes, records: records, uncertain: uncertain, visible: visible };
    indexes.set(data, result); return result;
  }
  function enabled(cat) { return !!(cat.data && cat.data.classification && Array.isArray(cat.data.classification.categories)); }
  function path(cat) {
    var p = (cat.path || []).slice(), ix = index(cat.data);
    while (p.length && (!ix.visible(p.slice(0, 2).join('/')) || (p.length === 3 && !ix.records(p.slice(0, 2).join('/')).some(function (s) { return s.universeId === p[2]; }) && !ix.uncertain(p.slice(0, 2).join('/')).some(function (u) { return u.universeId === p[2]; })))) p.pop();
    cat.path = p; cat.universe = p[2] || null; return p;
  }
  function select(cat, value) { cat.path = JSON.parse(value); cat.universe = cat.path[2] || null; cat.query = ''; cat.applied = ''; }
  function filter(cat, series) {
    if (!enabled(cat) || mode(cat) !== 'categories' || String(cat.applied || '').trim()) return series;
    var p = path(cat);
    if (p.length < 3) return null;
    var ids = new Set(index(cat.data).records(p.slice(0, 2).join('/')).map(function (s) { return s.seriesId; }));
    return series.filter(function (s) { return s.universeId === p[2] && ids.has(s.seriesId); });
  }
  function icon(universe) { return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true">' + (universe ? '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0"/>' : '<path d="M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>') + '</svg>'; }
  function button(label, p, more, universe) { return '<button type="button" class="dm-cnav-tile" data-catalog-path="' + esc(JSON.stringify(p)) + '">' + icon(universe) + '<strong>' + esc(label) + '</strong><span>' + esc(more) + '</span></button>'; }
  function status(cat, refresh) {
    var sync = cat.data && cat.data.sync || {}, bad = sync.status === 'stale' || sync.status === 'partial';
    var text = cat.status === 'loading' ? 'Synchronisation du catalogue…' : bad ? (sync.status === 'partial' ? 'Catalogue partiel : ' : 'Catalogue en cache : ') + (sync.error || 'DataLoader indisponible') : 'Catalogue chargé';
    if (sync.lastSuccessAt) text += ' · ' + sync.lastSuccessAt.replace('T', ' ');
    return '<div class="dm-cnav-status' + (bad ? ' is-warning' : '') + '" role="status"><span>' + esc(text) + '</span>' + (refresh === false ? '' : '<button type="button" class="dm-cnav-refresh" data-act="retry" aria-label="Actualiser le catalogue" title="Actualiser le catalogue"' + (cat.status === 'loading' ? ' disabled' : '') + '>↻</button>') + '</div>';
  }
  function html(cat, refresh) {
    if (!enabled(cat)) return '';
    if (mode(cat) !== 'categories') return '<div class="dm-cnav">' + status(cat, refresh) + '</div>';
    var ix = index(cat.data), p = path(cat), c = ix.categories.find(function (x) { return x.id === p[0]; });
    var names = [c && c.name, c && (c.subs.find(function (s) { return s[0] === p[1]; }) || [])[1], ix.universes.get(p[2]) && (ix.universes.get(p[2]).label || p[2])];
    var search = String(cat.query || cat.applied || '').trim();
    var out = '<div class="dm-cnav">' + status(cat, refresh) + '<nav class="dm-cnav-crumbs" aria-label="Fil d’Ariane"><button type="button" data-catalog-path="[]">Catalogue</button>';
    out += search ? '<span>› Recherche globale</span>' : p.map(function (_, i) { return '<span>›</span><button type="button" data-catalog-path="' + esc(JSON.stringify(p.slice(0, i + 1))) + '"' + (i === p.length - 1 ? ' aria-current="page"' : '') + '>' + esc(names[i]) + '</button>'; }).join('');
    out += '</nav>';
    if (search) return out + '</div>';
    out += '<h3>' + esc(p.length ? names[p.length - 1] : 'Catégories') + '</h3>';
    function counts(prefix) { return ix.records(prefix).length + ' série(s)' + (ix.uncertain(prefix).length ? ' · univers indisponible(s)' : ''); }
    if (!p.length) out += '<div class="dm-cnav-tiles">' + ix.categories.filter(function (a) { return ix.visible(a.id); }).map(function (a) { return button(a.name, [a.id], a.subs.filter(function (b) { return ix.visible(a.id + '/' + b[0]); }).length + ' sous-catégorie(s) · ' + counts(a.id)); }).join('') + '</div>';
    else if (p.length === 1) out += '<div class="dm-cnav-tiles">' + c.subs.filter(function (s) { return ix.visible(c.id + '/' + s[0]); }).map(function (s) { return button(s[1], [c.id, s[0]], counts(c.id + '/' + s[0])); }).join('') + '</div>';
    else if (p.length === 2) {
      var ids = new Set(ix.records(p.join('/')).map(function (s) { return s.universeId; }));
      ix.uncertain(p.join('/')).forEach(function (u) { ids.add(u.universeId); });
      out += '<div class="dm-cnav-tiles">' + Array.from(ids).map(function (id) { var u = ix.universes.get(id) || {}; return button(u.label || id, p.concat([id]), u.catalogueStatus === 'error' ? 'Indisponible — données connues conservées' : ix.records(p.join('/')).filter(function (s) { return s.universeId === id; }).length + ' série(s)', true); }).join('') + '</div>';
    } else if (ix.universes.get(p[2]).catalogueStatus === 'error') out += '<p class="dm-cnav-warning" role="status">Univers indisponible. Les séries connues restent accessibles ; son absence de résultats ne prouve pas qu’il est vide.</p>';
    return out + '</div>';
  }
  function universesHtml(cat) {
    var counts = new Map();
    cat.data.series.forEach(function (s) { counts.set(s.universeId, (counts.get(s.universeId) || 0) + 1); });
    return '<div class="dm-cnav-tiles">' + cat.data.universes.filter(function (u) { return counts.has(u.universeId) || u.catalogueStatus !== 'ready' || u.seriesCount > 0; }).map(function (u) {
      return '<button type="button" class="dm-cnav-tile" data-cs-universe="' + esc(u.universeId) + '">' + icon(true) + '<strong>' + esc(u.label || u.universeId) + '</strong><span>' +
        (u.catalogueStatus === 'error' ? 'Univers indisponible — cache conservé' : (counts.get(u.universeId) || 0) + ' série(s)') + '</span>' + (u.description ? '<span>' + esc(u.description) + '</span>' : '') +
        (u.coverageStart || u.coverageEnd ? '<span>' + esc(u.coverageStart || 'Début inconnu') + ' → ' + esc(u.coverageEnd || 'Fin inconnue') + '</span>' : '') +
        '<span>' + (u.lastUpdateAt ? 'Actualisé : ' + esc(u.lastUpdateAt) : 'Actualisation inconnue') + '</span></button>';
    }).join('') + '</div>';
  }

  /* Une génération récente gagne toujours ; les ouvertures de panneaux partagent la promesse. */
  function createCache(fetchCatalog) {
    var value = null, pending = null, seq = 0, failure = null;
    function latest() { if (pending) return pending; if (value) return value; throw failure || new Error('Catalogue indisponible.'); }
    function load(force) {
      if (!force) {
        if (pending) return pending;
        if (value) return Promise.resolve(value);
        if (failure) return Promise.reject(failure);
      }
      var token = ++seq;
      pending = Promise.resolve().then(function () { return fetchCatalog(!!force); }).then(function (data) {
        if (token !== seq) return latest();
        if (!data || !Array.isArray(data.series) || !Array.isArray(data.universes)) throw new Error('Réponse de catalogue invalide.');
        value = data; failure = null; pending = null; return value;
      }).catch(function (error) {
        if (token !== seq) return latest();
        failure = error; pending = null;
        if (!value) throw error;
        value = Object.assign({}, value, { sync: Object.assign({}, value.sync, { status: 'stale', error: error.message || String(error) }) });
        return value;
      });
      return pending;
    }
    return { load: load };
  }
  DM.catalogNavigation = { enabled: enabled, index: index, path: path, select: select, filter: filter, html: html,
    mode: mode, setMode: setMode, switchHtml: switchHtml, createCache: createCache, universesHtml: universesHtml };
}(window.DeckMaker = window.DeckMaker || {}));
