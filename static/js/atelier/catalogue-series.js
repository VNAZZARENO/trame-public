/* P11-27 V2 : regroupement visuel et panier par seriesId exact. Aucun historique ni équivalence financière. */
(function (DM) {
  'use strict';
  function esc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function create(limit) { return { selected: new Map(), availability: new Map(), expanded: new Set(), limit: limit || Infinity, trayOpen: false, notice: null }; }
  function groups(series) {
    var out = new Map();
    series.forEach(function (s) {
      var key = s.ticker || JSON.stringify([null, s.seriesId]);
      if (!out.has(key)) out.set(key, { key: key, ticker: s.ticker || 'Ticker non renseigné', series: [] });
      out.get(key).series.push(s);
    });
    return Array.from(out.values());
  }
  function choose(basket, serie, checked) {
    if (!serie || !serie.seriesId) return false;
    if (!checked) { basket.selected.delete(serie.seriesId); basket.notice = null; return true; }
    if (basket.selected.has(serie.seriesId)) return true;
    if (basket.limit === 1) {
      if (blockReason(basket)) { basket.notice = 'Retirez explicitement la sélection indisponible avant de choisir une autre série.'; return false; }
      basket.selected.clear();
    }
    if (basket.selected.size >= basket.limit) { basket.notice = 'Limite de sélection atteinte : ' + basket.limit + ' série(s).'; return false; }
    basket.selected.set(serie.seriesId, serie); basket.notice = null; return true;
  }
  function reconcile(basket, data) {
    basket.availability = basket.availability || new Map();
    var byId = new Map(data.series.map(function (s) { return [s.seriesId, s]; }));
    var status = data.sync && data.sync.status;
    var universes = new Map((data.universes || []).map(function (u) { return [u.universeId, u.catalogueStatus]; }));
    var complete = status === 'ready' && !Array.from(universes.values()).some(function (s) { return s === 'error'; });
    basket.selected.forEach(function (_, id) {
      if (byId.has(id)) {
        var serie = byId.get(id);
        basket.selected.set(id, serie); // Map.set conserve la place et les paramètres ne sont pas des métadonnées
        if (complete || status === 'partial' && universes.get(serie.universeId) === 'ready') basket.availability.set(id, 'available');
      } else if (complete) basket.availability.set(id, 'missing');
      else if (basket.availability.get(id) !== 'missing') basket.availability.set(id, 'unverified');
    });
  }
  function unresolved(basket) {
    return Array.from(basket.selected.keys()).filter(function (id) { return basket.availability && ['missing', 'unverified'].indexOf(basket.availability.get(id)) !== -1; });
  }
  function blockReason(basket) {
    var ids = unresolved(basket);
    if (!ids.length) return null;
    var missing = ids.some(function (id) { return basket.availability.get(id) === 'missing'; });
    return (missing ? 'Série(s) sélectionnée(s) indisponible(s)' : 'Disponibilité non vérifiée (catalogue partiel ou en cache)') +
      ' : ' + ids.join(', ') + '. Retirez-les explicitement ou actualisez le catalogue avant de continuer.';
  }
  function obsolete() { var error = new Error('Réponse de catalogue obsolète ignorée.'); error.stale = true; return error; }
  function verify(basket, readCatalog) {
    var token = (basket.verifyEpoch = (basket.verifyEpoch || 0) + 1);
    return Promise.resolve().then(readCatalog).then(function (data) {
      if (token !== basket.verifyEpoch) throw obsolete();
      reconcile(basket, data); return data;
    }, function (error) { if (token !== basket.verifyEpoch) throw obsolete(); throw error; });
  }
  function source(s) { return s.universeId || 'Univers inconnu'; }
  function date(v) { return v ? esc(String(v).slice(0, 10).split('-').reverse().join('/')) : 'Non renseignée'; }
  function tray(basket) {
    var n = basket.selected.size;
    if (!n) return basket.notice ? '<p role="alert">' + esc(basket.notice) + '</p>' : '';
    var blocked = blockReason(basket);
    return '<section class="dm-cs-tray" aria-label="Séries sélectionnées"><header><button type="button" data-cs-action="tray" aria-expanded="' + basket.trayOpen + '">' + n + ' série(s) sélectionnée(s)</button>' +
      '<button type="button" data-cs-action="clear">Tout désélectionner</button></header>' + (basket.trayOpen ? '<div class="dm-cs-tray-list">' + Array.from(basket.selected.values()).map(function (s) {
        var availability = basket.availability && basket.availability.get(s.seriesId);
        var warning = availability === 'missing' ? 'Indisponible — disparition confirmée' : availability === 'unverified' ? 'Disponibilité non vérifiée — synchronisation incomplète' : '';
        return '<div><span><strong>' + esc(s.ticker) + ' · ' + esc(s.field) + '</strong><small>' + esc(source(s)) + ' · ' + esc(s.seriesId) + '</small>' + (warning ? '<strong data-cs-availability="' + availability + '">' + warning + '</strong>' : '') + '</span><button type="button" data-cs-remove="' + esc(s.seriesId) + '" aria-label="Retirer ' + esc(s.ticker + ' ' + s.field + ' ' + source(s)) + '">×</button></div>';
      }).join('') + '</div>' : '') + (blocked ? '<p role="alert">' + esc(blocked) + '</p>' : '') + (basket.notice ? '<p role="alert">' + esc(basket.notice) + '</p>' : '') + '</section>';
  }
  function html(series, basket, limit) {
    var grouped = groups(series), visible = grouped.slice(0, limit || grouped.length);
    return '<div class="dm-cs-summary" role="status">' + grouped.length + ' ticker(s) · ' + series.length + ' série(s)' +
      (basket.limit === 1 ? ' · Une seule série pour cette destination ; un nouveau choix remplace le précédent.' : '') + '</div>' +
      '<div class="dm-cs-tools"><button type="button" data-cs-action="collapse">Tout replier</button><button type="button" data-cs-action="expand">Tout déplier</button></div>' +
      '<div class="dm-cs-groups">' + visible.map(function (g) {
        var open = basket.expanded.has(g.key), n = g.series.filter(function (s) { return basket.selected.has(s.seriesId); }).length;
        var totalSelected = Array.from(basket.selected.values()).filter(function (s) { return s.ticker === g.ticker; }).length;
        var fields = new Set(g.series.map(function (s) { return s.field; })).size;
        return '<section class="dm-cs-group" data-cs-group="' + esc(g.key) + '"><button type="button" class="dm-cs-toggle" data-cs-toggle="' + esc(g.key) + '" aria-expanded="' + open + '">' +
          '<span class="dm-cs-arrow" aria-hidden="true">›</span><span class="dm-cs-name"><strong>' + esc(g.ticker) + '</strong><small>' + esc(Array.from(new Set(g.series.map(function (s) { return s.description || s.label || ''; }))).join(' / ')) + '</small></span>' +
          '<span class="dm-cs-count">' + fields + ' champ(s) · ' + g.series.length + ' série(s)' + (totalSelected ? '<b>' + totalSelected + ' sélectionnée(s)</b>' : '') + '</span></button>' +
          (open ? '<div class="dm-cs-fields"><label class="dm-cs-all"><input type="checkbox" data-cs-all="' + esc(g.key) + '"' + (n === g.series.length ? ' checked' : '') + (n && n < g.series.length ? ' data-partial="true"' : '') + (basket.limit === 1 && g.series.length > 1 ? ' disabled' : '') + '> Tout sélectionner (résultats)</label>' +
          '<table><thead><tr><th>Sélection</th><th>Champ / Univers</th><th>Début</th><th>Fin</th><th>Fréquence</th></tr></thead><tbody>' + g.series.map(function (s) {
            var md = s.metadata || {}, selected = basket.selected.has(s.seriesId);
            var freq = DM.contracts && DM.contracts.FREQUENCY_LABELS || {};
            return '<tr data-series="' + esc(s.seriesId) + '" class="' + (selected ? 'is-chosen' : '') + '" aria-selected="' + selected + '"><td><input type="checkbox" data-cs-series="' + esc(s.seriesId) + '" aria-label="' + esc(s.ticker + ' ' + s.field + ' ' + source(s)) + '"' + (selected ? ' checked' : '') + '></td>' +
              '<td><strong>' + esc(s.field || 'Champ inconnu') + '</strong><small>' + esc(source(s)) + '</small><small class="dm-cs-identity">' + esc(s.seriesId) + '</small>' +
              '<small>' + esc(md.currency || 'Devise inconnue') + ' · ' + esc(md.unit || 'Unité inconnue') + ' · ' + esc(md.layer || 'Couche inconnue') + '</small>' + (md.source ? '<small>' + esc(md.source) + '</small>' : '') + '</td>' +
              '<td>' + date(md.coverageStart) + '</td><td>' + date(md.coverageEnd) + '</td><td>' + esc(freq[md.observationFrequency] || md.observationFrequency || 'Non renseignée') + '<small>' + (md.lastRefreshAt ? 'Act. ' + date(md.lastRefreshAt) : 'Actualisation inconnue') + '</small></td></tr>';
          }).join('') + '</tbody></table></div>' : '') + '</section>';
      }).join('') + '</div>' + (grouped.length > visible.length ? '<button type="button" class="dm-ui-btn" data-act="more" data-cs-action="more">Afficher plus de tickers (' + (grouped.length - visible.length) + ')</button>' : '');
  }
  function paint(root) { root.querySelectorAll('input[data-partial]').forEach(function (n) { n.indeterminate = true; }); }
  function action(event, basket, data, visible) {
    var t = event.target.closest('[data-cs-toggle],[data-cs-series],[data-cs-all],[data-cs-remove],[data-cs-action]');
    if (!t) return false;
    if (event.type === 'click' && t.matches('input')) return 'input'; // change reste chargé de la mutation, sans détruire la case
    if (event.type !== 'change' && t.matches('input')) return true;
    if (t.hasAttribute('data-cs-series')) {
      choose(basket, data.series.find(function (s) { return s.seriesId === t.getAttribute('data-cs-series'); }), t.checked);
    } else if (t.hasAttribute('data-cs-all')) {
      var g = groups(visible || []).find(function (g) { return g.key === t.getAttribute('data-cs-all'); });
      if (g) g.series.forEach(function (s) { choose(basket, s, t.checked); });
    } else if (t.hasAttribute('data-cs-toggle')) {
      var key = t.getAttribute('data-cs-toggle');
      if (basket.expanded.has(key)) basket.expanded.delete(key); else basket.expanded.add(key);
    } else if (t.hasAttribute('data-cs-remove')) basket.selected.delete(t.getAttribute('data-cs-remove'));
    else {
      var a = t.getAttribute('data-cs-action');
      if (a === 'clear') basket.selected.clear();
      else if (a === 'tray') basket.trayOpen = !basket.trayOpen;
      else if (a === 'collapse') basket.expanded.clear();
      else if (a === 'expand') groups(visible || []).forEach(function (g) { basket.expanded.add(g.key); });
      else if (a === 'more') return 'more';
    }
    return true;
  }
  DM.catalogSeries = { create: create, groups: groups, choose: choose, reconcile: reconcile, tray: tray, html: html, paint: paint, action: action, esc: esc,
    unresolved: unresolved, blockReason: blockReason, verify: verify };
}(window.DeckMaker = window.DeckMaker || {}));
