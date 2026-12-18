/* =============================================================================
   Trame — PHASE 11 (P11-36) : BENCHMARK SYNTHÉTIQUE — FENÊTRE DE CONFIGURATION
   -----------------------------------------------------------------------------
   Reprise fidèle du POC validé « 26 -TRAME_POC_BENCHMARK_SYNTHETIQUE.html » (partie gauche : composition et paramètres ;
   partie droite : aperçu dynamique) avec les VRAIES données : catalogue DataLoader existant (recherche partagée avec les
   sidebars Données), historiques lus par l'hôte, moteur DM.benchmark.compute. Aucun bouton d'enregistrement ni d'export.
   Ajouts nécessaires au POC (cadrage validé) : devise et nature de chaque série renseignables (jamais déduites), sélection de la
   série de change quand une devise diffère de la devise de référence, avertissements de fraîcheur et de données.
   Publie : DeckMaker.benchmark.openDialog(host, opts) → { close }
   host : { catalog(forcer) → Promise<{universes, series}>, points(seriesId, relire) → Promise<[{date, value}]>, series(id) → fiche, pit() → date Paris }
   opts : { mode: 'create'|'edit', config, onApply(config, result) → { ok, message }, onBack(), onClose(), toast(message, kind) }
   ========================================================================== */
(function (DM) {
  'use strict';

  var B = DM.benchmark, U = DM.utils, TD = DM.tableData, DS = DM.dateSelection;
  if (!B || !U || !TD) throw new Error('[DeckMaker:benchmark-dialog] benchmark-engine.js, contrats.js et table-data.js doivent être chargés avant.');

  var COLORS = ['#6344bd', '#397bd0', '#159d94', '#d09532', '#b64f81', '#77839c', '#52964e', '#ce7458'];
  var ICONS = { plus: 'M12 5v14M5 12h14', trash: 'M4 7h16M9 7V4h6v3m-9 0 1 14h10l1-14M10 10v7m4-7v7', search: 'M4 10a6 6 0 1 0 12 0a6 6 0 1 0-12 0M15 15l5 5',
    back: 'm14 5-7 7 7 7', db: 'M4 5a8 3 0 1 0 16 0a8 3 0 1 0-16 0M4 5v14c0 4 16 4 16 0V5M4 12c0 4 16 4 16 0', check: 'm5 12 4 4L19 6', chart: 'M3 3v18h18M6 15l5-6 4 3 6-7' };

  function esc(v) { return U.escapeHtml(v); }
  function icon(n) { return '<svg class="dm-bm-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="' + ICONS[n] + '"/></svg>'; }
  function fr(x, d) { d = d === undefined ? 2 : d; return Number(x).toLocaleString('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d }); }
  function signed(x, d) { return (x > 0 ? '+' : x < 0 ? '−' : '') + fr(Math.abs(x), d); }
  function opt(value, label, cur) { return '<option value="' + esc(value) + '"' + (value === cur ? ' selected' : '') + '>' + esc(label) + '</option>'; }
  function shared() { return DM.panels && DM.panels.dataSidebarShared; }

  function openDialog(host, opts) {
    var o = opts || {}, edit = o.mode === 'edit';
    var cfg = o.config ? U.clone(o.config) : B.defaults();
    var anchor = host.pit();
    cfg.fx = cfg.fx || {};
    var st = { histories: Object.create(null), pending: new Map(), res: null, loading: false, token: 0,
      catalog: null, catalogRequest: null, cat: null, destroyed: false, timer: null, lastFocus: document.activeElement,
      coverage: null, dates: null, dateKey: null, dateSpec: dateSpec(cfg.period), periodError: null };

    var overlay = document.createElement('div');
    overlay.className = 'dm-workspace-overlay dm-bm-overlay';
    overlay.innerHTML =
      '<section class="dm-bm-modal dm-bm-builder" role="dialog" aria-modal="true" aria-labelledby="dm-bm-title">' +
        '<header class="dm-bm-head">' + ('<button type="button" class="dm-bm-ghost dm-bm-iconbtn" data-act="back" aria-label="Retour"' + (edit ? ' hidden' : '') + '>' + icon('back') + '</button>') +
          '<span class="dm-bm-symbol">' + icon('chart') + '</span><h2 id="dm-bm-title" tabindex="-1">' + (edit ? 'Modifier le benchmark synthétique' : 'Créer un benchmark synthétique') + '</h2>' +
          '<span class="dm-bm-spacer"></span><button type="button" class="dm-bm-iconbtn dm-bm-close" data-act="close" aria-label="Fermer">×</button></header>' +
        '<div class="dm-bm-body"><aside class="dm-bm-settings" data-zone="settings"></aside><main class="dm-bm-preview" data-zone="preview"></main></div>' +
        '<section class="dm-bm-step dm-tdp" data-zone="catalogue" aria-label="Catalogue des séries" hidden></section>' +
        '<section class="dm-bm-step dm-bm-confirm" data-zone="confirmation" aria-label="Confirmation de la série" hidden></section>' +
        '<footer class="dm-bm-foot"><span class="dm-bm-hint" data-zone="hint" role="status"></span><span class="dm-bm-spacer"></span><button type="button" class="dm-bm-btn" data-act="cancel">Annuler</button>' +
          '<button type="button" class="dm-bm-btn dm-bm-primary" data-act="apply">' + icon('check') + (edit ? 'Appliquer les modifications' : 'Insérer le graphique') + '</button></footer>' +
      '</section>';
    document.body.appendChild(overlay);
    var settings = overlay.querySelector('[data-zone=settings]'), preview = overlay.querySelector('[data-zone=preview]'), hint = overlay.querySelector('[data-zone=hint]'), applyBtn = overlay.querySelector('[data-act=apply]');
    var main = overlay.querySelector('.dm-bm-body'), title = overlay.querySelector('#dm-bm-title');
    var catalogue = zone('catalogue'), confirmation = zone('confirmation'), page = 'composition', compositionTitle = title.textContent;

    /* --- Noms et métadonnées ----------------------------------------------------------------------- */
    function fiche(id) { return host.series ? host.series(id) : null; }
    function name(id) { var f = fiche(id); return f && f.label ? f.label : String(id).split('|')[1] || id; }
    function sub(id) { var p = String(id).split('|'); return p[1] + ' · ' + p[2]; }
    function freshDays(id) { var f = fiche(id); return TD.tolerance(f && f.metadata ? f.metadata.observationFrequency : null); }
    function pit() { return anchor; }
    function readHistory(id) {
      if (Object.prototype.hasOwnProperty.call(st.histories, id)) return Promise.resolve(st.histories[id]);
      if (!st.pending.has(id)) st.pending.set(id, Promise.resolve().then(function () { return host.points(id, false); }).then(function (points) {
        return (st.histories[id] = B.normalizeSeries(points));
      }).finally(function () { st.pending.delete(id); }));
      return st.pending.get(id);
    }

    /* --- Calcul : lecture des historiques puis moteur ----------------------------------------------- */
    function refresh(immediate) {
      clearTimeout(st.timer);
      var tok = ++st.token;
      st.loading = true;
      st.res = null;
      renderPreview();
      st.timer = setTimeout(function () { run(tok); }, immediate ? 0 : 140);
    }
    function run(tok) {
      if (st.destroyed) return;
      var ids = B.requiredSeries(cfg);
      Promise.all(ids.map(function (id) {
        return readHistory(id).then(function () { return null; }, function (e) { return { id: id, e: e }; });
      })).then(function (rs) {
        if (st.destroyed || tok !== st.token) return;
        st.loading = false;
        var bad = rs.find(Boolean);
        updateHistory(ids);
        st.res = bad ? { error: 'Lecture impossible de « ' + name(bad.id) + ' » (' + ((bad.e && bad.e.message) || 'erreur') + ').', code: 'read', seriesId: bad.id } : computeNow();
        renderPreview();
      });
    }
    function computeNow() {
      if (st.periodError) return { error: st.periodError };
      var truncated = {};
      Object.keys(st.histories).forEach(function (id) { truncated[id] = (st.histories[id] || []).length >= TD.POINTS_LIMIT; });
      var result = B.compute(cfg, { levels: st.histories, truncated: truncated }, { pit: pit(), fresh: freshDays, label: name, info: fiche });
      if (result.ok && result.state === 'partial') return { error: result.warnings.join(' '), code: 'partial' };
      if (result.ok && st.coverage && result.end > st.coverage.end) return { error: 'Le calcul dépasserait la dernière observation commune (' + B.frDate(st.coverage.end) + '). Choisissez une fin dans cet historique.', code: 'coverage' };
      return result;
    }

    function dateSpec(period) {
      if (period.kind === 'custom') return DS.chartSpec({ kind: 'fixed', date: period.start, reference: period.end }, 'source');
      var d = DS.defaultChartSpec(), p = DS.preset(period.kind);
      if (p) { d.preset = p[0]; d.startN = p[2]; d.startU = p[3]; }
      else d.preset = 'all';
      return d;
    }
    function periodOf(d) {
      if (d.kind === 'fixed') return { kind: 'custom', start: d.fixedStart, end: d.fixedEnd };
      var kind = d.preset === 'all' ? 'max' : d.preset;
      return B.PERIODS.indexOf(kind) !== -1 && kind !== 'custom' ? { kind: kind } : null;
    }
    function chartPeriod(d) {
      var period = periodOf(d);
      if (!period && d.preset === 'custom' && d.kind === 'rolling') return { error: 'Choisissez un raccourci de période variable.' };
      if (!period) {
        // Lors du choix d'un raccourci fixe, le sélecteur résout temporairement sa règle variable.
        var bounds = TD.withAnchor(pit(), function () { return DS.chartBounds(d); });
        return { start: bounds.a, end: bounds.b, error: bounds.error };
      }
      var p = B.resolvePeriod(period, pit());
      if (period.kind === 'max') return st.coverage ? { start: st.coverage.start, end: st.coverage.end } : { error: 'Historique commun indisponible.' };
      return p;
    }
    function updateHistory(ids) {
      var key = JSON.stringify([ids, ids.filter(function (id) { return !!st.histories[id]; }), neededPairs().every(function (p) { return !!cfg.fx[p]; })]);
      if (key === st.dateKey) return;
      st.dateKey = key;
      var histories = ids.map(function (id) { return (st.histories[id] || []).filter(function (p) { return p.date <= pit() && p.value > 0; }); });
      st.coverage = null;
      var points = [];
      if (histories.length && histories.every(function (h) { return h.length; }) && neededPairs().every(function (p) { return !!cfg.fx[p]; })) {
        var start = histories.map(function (h) { return h[0].date; }).sort().pop();
        var end = histories.map(function (h) { return h[h.length - 1].date; }).sort()[0];
        if (start < end) {
          st.coverage = { start: start, end: end };
          var days = histories.slice(1).map(function (h) { return new Set(h.map(function (p) { return p.date; })); });
          points = histories[0].filter(function (p) { return p.date >= start && p.date <= end && days.every(function (d) { return d.has(p.date); }); });
        }
      }
      mountDates(points);
    }
    function mountDates(points) {
      if (st.dates) st.dates.destroy();
      var body = zone('dates'), foot = zone('dates-foot');
      body.replaceWith(body.cloneNode(false)); foot.replaceWith(foot.cloneNode(false));
      zone('coverage').textContent = st.coverage ? 'Historique commun du ' + B.frDate(st.coverage.start) + ' au ' + B.frDate(st.coverage.end) : 'Historique commun indisponible.';
      st.dates = DM.tableDatesStep.create({ chart: true, body: zone('dates'), foot: zone('dates-foot'),
        cells: [{ key: 'benchmark', name: 'Observations simultanées', seriesId: 'benchmark', frequency: 'daily', spec: st.dateSpec }],
        readPoints: function () { return points; }, chartPeriod: chartPeriod, fixedDragOnly: true,
        fullPeriod: function () { return st.coverage; },
        allowPreset: function (d, key) { return d.kind === 'fixed' || (key !== 'custom' && B.PERIODS.indexOf(key) !== -1); },
        onChange: function (selection) {
          var d = selection[0].spec;
          if (JSON.stringify(d) === JSON.stringify(st.dateSpec)) return;
          st.dateSpec = U.clone(d);
          var p = periodOf(d);
          st.periodError = p ? null : 'Choisissez un raccourci de période variable.';
          if (p) cfg.period = p;
          refresh(true);
        } });
    }

    /* --- Partie gauche ------------------------------------------------------------------------------ */
    function neededPairs() {
      var pairs = [];   // paires nécessaires, même quand la sélection FX est incomplète
      (cfg.components || []).concat(cfg.compare ? [cfg.compare] : []).forEach(function (s) {
        if (B.CURRENCIES.indexOf(s.currency) !== -1 && s.currency !== cfg.currency) { var k = B.pairKey(s.currency, cfg.currency); if (pairs.indexOf(k) === -1) pairs.push(k); }
      });
      return pairs;
    }
    function currencySelect(cur) {
      return '<select class="dm-ui-select" id="dm-bm-effective">' + opt('', 'À renseigner', cur) +
        B.CURRENCIES.map(function (c) { return opt(c, c, cur); }).join('') + '</select>';
    }
    function natureSelect(cur) {
      return '<select class="dm-ui-select" id="dm-bm-nature">' + opt('', 'À renseigner', cur) + B.NATURES.map(function (n) { return opt(n, B.NATURE_LABELS[n], cur); }).join('') + '</select>';
    }
    function confirmedMetadata(s, editAttr) {
      return '<button type="button" class="dm-bm-ghost dm-bm-small dm-bm-metadata" ' + editAttr + ' title="Modifier les métadonnées">' + esc(s.currency + ' · ' + B.NATURE_LABELS[s.nature]) + '</button>';
    }
    function renderSettings() {
      var comps = cfg.components, pairs = neededPairs();
      settings.innerHTML =
        '<div class="dm-bm-section"><h3>Composition du benchmark</h3><span data-zone="count">' + comps.length + ' série' + (comps.length > 1 ? 's' : '') + '</span></div>' +
        '<div class="dm-bm-list"><div class="dm-bm-listhead"><span>Série DataLoader</span><span style="text-align:right">Poids</span><span></span></div>' +
        (comps.map(function (c, i) {
          return '<div class="dm-bm-comp"><div><button type="button" class="dm-bm-compname" data-replace="' + i + '" title="Changer la série"><b>' + esc(name(c.seriesId)) + '</b><small>' + esc(sub(c.seriesId)) + '</small></button>' +
            confirmedMetadata(c, 'data-meta="' + i + '"') + '</div>' +
            '<div class="dm-bm-weightbox"><input type="number" min="0" max="100" step="0.01" data-weight="' + i + '" aria-label="Pondération ' + esc(name(c.seriesId)) + '" value="' + esc(c.weight) + '"><span>%</span></div>' +
            '<button type="button" class="dm-bm-remove" data-remove="' + i + '" aria-label="Retirer ' + esc(name(c.seriesId)) + '" title="Retirer la série">' + icon('trash') + '</button></div>';
        }).join('') || '<div class="dm-bm-empty muted">Ajoutez une première série au benchmark.</div>') +
        '<button type="button" class="dm-bm-add" data-act="add"' + (comps.length >= B.MAX_COMPONENTS ? ' disabled' : '') + '>' + icon('plus') + 'Ajouter une série</button></div>' +
        '<div class="dm-bm-total"><span>Pondération totale</span><strong data-zone="total"></strong></div>' +
        '<div class="dm-bm-row" style="justify-content:space-between;margin-bottom:10px"><span data-zone="wmsg" class="dm-bm-small muted"></span><button type="button" class="dm-bm-ghost dm-bm-small" data-act="equal" title="Répartir les poids également"' + (comps.length ? '' : ' disabled') + '>Équipondérer</button></div>' +
        '<hr class="dm-bm-divider">' +
        '<div class="dm-bm-field"><label for="dm-bm-name">Nom du benchmark</label><input id="dm-bm-name" maxlength="80" value="' + esc(cfg.name) + '"></div>' +
        '<div class="dm-bm-field"><label for="dm-bm-reb">Rebalancement</label><select id="dm-bm-reb">' + B.REBALANCE.map(function (r) { return opt(r, B.REBALANCE_LABELS[r], cfg.rebalance); }).join('') + '</select><p class="dm-bm-small muted" data-zone="rebhint" style="margin-top:6px"></p></div>' +
        '<div class="dm-bm-field"><label for="dm-bm-cur">Devise de référence</label><select id="dm-bm-cur">' + B.CURRENCIES.map(function (c) { return opt(c, c, cfg.currency); }).join('') + '</select>' +
        '<p class="dm-bm-small muted" style="margin-top:6px">Rendements convertis avec les séries de change sélectionnées (non couvert).</p></div>' +
        (pairs.length ? '<div class="dm-bm-field"><label>Taux de change</label>' + pairs.map(function (p) {
          var f = cfg.fx[p], cc = p.split('/'), q = f ? f.quote : 'ref_per_local';
          return '<div class="dm-bm-fx"><button type="button" class="dm-bm-compare" data-fx="' + esc(p) + '">' + icon(f ? 'db' : 'plus') + '<span>' + (f ? esc(name(f.seriesId)) : 'Série de change ' + cc[0] + ' → ' + cc[1]) + '</span></button>' +
            (f ? '<button type="button" class="dm-bm-btn dm-bm-small" data-meta-fx="' + esc(p) + '">1 ' + (q === 'ref_per_local' ? cc[0] + ' = x ' + cc[1] : cc[1] + ' = x ' + cc[0]) + '</button>' : '') + '</div>';
        }).join('') + '</div>' : '') +
        '<hr class="dm-bm-divider">' +
        '<div class="dm-bm-field"><label>Série de comparaison <span class="muted" style="font-weight:400">(facultative)</span></label><div class="dm-bm-row"><button type="button" class="dm-bm-compare" data-act="pick-compare">' +
        (cfg.compare ? icon('db') + '<span>' + esc(name(cfg.compare.seriesId)) + '</span>' : icon('plus') + 'Sélectionner une série') + '</button>' +
        (cfg.compare ? '<button type="button" class="dm-bm-iconbtn" data-act="remove-compare" title="Supprimer la comparaison" aria-label="Supprimer la comparaison">' + icon('trash') + '</button>' : '') + '</div>' +
        (cfg.compare ? confirmedMetadata(cfg.compare, 'data-act="meta-compare"') : '') + '</div>';
    }

    /* --- Partie droite -------------------------------------------------------------------------------- */
    function renderPreviewShell() {
      preview.innerHTML =
        '<div class="dm-bm-section"><span class="dm-bm-ptitle">Période du benchmark</span></div>' +
        '<p class="dm-bm-small muted dm-bm-coverage" data-zone="coverage" role="status">Historique commun indisponible.</p>' +
        '<div class="dm-tdp dm-bm-dateselect"><div class="dm-ds" data-zone="dates"></div><div data-zone="dates-foot" hidden></div></div>' +
        '<div class="dm-bm-section"><span class="dm-bm-ptitle">Aperçu du graphique</span><span>Performance cumulée</span></div>' +
        '<div class="dm-bm-stats" data-zone="stats"></div>' +
        '<div class="dm-bm-chartbox"><div class="dm-bm-charthead"><span data-zone="range">Période de calcul</span><span data-zone="ccy"></span></div><div class="dm-bm-plot" data-zone="plot"></div><div class="dm-bm-chartfoot" data-zone="legend"></div></div>' +
        '<div class="dm-bm-warns" data-zone="warns"></div>' +
        '<div class="dm-bm-composition"><div class="dm-bm-row"><h3>Composition du benchmark</h3><span class="dm-bm-spacer"></span><span class="dm-bm-small muted">Poids cibles</span></div><div class="dm-bm-stack" data-zone="stack"></div><div class="dm-bm-legend" data-zone="legend2"></div></div>' +
        '<details class="dm-bm-method"><summary>Convention de calcul</summary>' +
        '<p>Rendement simple du niveau de chaque série ; dividendes jamais reconstitués (la nature prix / rendement total est celle que vous déclarez). Chaque composant est converti dans la devise de référence avec la série de change choisie (non couvert) et sa position évolue de ce rendement : les poids dérivent donc avec les performances converties.</p>' +
        '<p>Le benchmark démarre à 0 % au dernier niveau observé à la date de début (ou avant). Les poids cibles sont rétablis à la clôture de la dernière date de chaque mois, trimestre ou année civils (calendrier civil, jamais décidé par les données), sinon ils dérivent. Un composant sans observation un jour donné garde son dernier niveau (fermeture de marché probable jusqu’à ' + B.CLOSURE_MAX_BD + ' dates ; au-delà, observations manquantes). Aucune observation postérieure à une date n’est utilisée pour cette date.</p>' +
        '<p>Aucun coût de transaction ni frais. Le benchmark n’est jamais présenté comme à jour si une série dépasse son seuil de fraîcheur.</p></details>';
    }
    function drawChart(el, res) {
      var W = 720, H = 300, L = 53, R = 17, T = 18, Bt = 32, all = res.series.concat(res.compare || []);
      var min = Math.min.apply(null, [0].concat(all)), max = Math.max.apply(null, [0].concat(all)), span = max - min || 1, raw = span / 5, unit = Math.pow(10, Math.floor(Math.log10(raw)));
      var step = [1, 2, 2.5, 5, 10].filter(function (v) { return v * unit >= raw; })[0] * unit, lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
      if (lo === hi) hi = lo + step;
      var ts = res.dates.map(function (d) { return Date.parse(d); }), dur = ts[ts.length - 1] - ts[0] || 1;
      function x(i) { return L + (ts[i] - ts[0]) / dur * (W - L - R); }
      function y(v) { return T + (hi - v) / (hi - lo) * (H - T - Bt); }
      function path(a) { return a.map(function (v, i) { return (i ? 'L' : 'M') + x(i).toFixed(2) + ' ' + y(v).toFixed(2); }).join(' '); }
      var lines = '';
      for (var v = lo; v <= hi + step * 0.001; v += step) {
        var clean = Math.abs(v) < step * 0.001 ? 0 : v;
        lines += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v) + '" y2="' + y(v) + '" stroke="' + (clean === 0 ? 'var(--dm-bm-zero)' : 'var(--dm-bm-grid)') + '" stroke-width="' + (clean === 0 ? 1.1 : 0.8) + '"/><text x="' + (L - 9) + '" y="' + (y(v) + 4) + '" text-anchor="end" font-size="10" fill="var(--dm-bm-muted)">' + fr(clean, step < 1 ? 1 : 0) + ' %</text>';
      }
      var n = Math.min(5, res.dates.length - 1);
      for (var j = 0; j <= n; j++) {
        var i = Math.round(j / n * (res.dates.length - 1)), d = res.dates[i];
        lines += '<text x="' + x(i) + '" y="' + (H - 10) + '" text-anchor="' + (j === 0 ? 'start' : j === n ? 'end' : 'middle') + '" font-size="10" fill="var(--dm-bm-muted)">' + d.slice(8, 10) + '/' + d.slice(5, 7) + '/' + d.slice(2, 4) + '</text>';
      }
      var shade = res.compare ? '<path d="' + path(res.series) + ' ' + res.compare.map(function (c, k) { return [c, k]; }).reverse().map(function (p) { return 'L' + x(p[1]).toFixed(2) + ' ' + y(p[0]).toFixed(2); }).join(' ') + ' Z" fill="var(--dm-bm-line)" opacity=".09"/>' :
        '<path d="' + path(res.series) + ' L' + x(res.series.length - 1) + ' ' + y(0) + ' L' + x(0) + ' ' + y(0) + ' Z" fill="var(--dm-bm-line)" opacity=".045"/>';
      el.innerHTML = '<svg viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="Performance cumulée du benchmark">' + lines + shade +
        (res.compare ? '<path d="' + path(res.compare) + '" fill="none" stroke="var(--dm-bm-compare)" stroke-width="1.55" stroke-linejoin="round"/>' : '') +
        '<path d="' + path(res.series) + '" fill="none" stroke="var(--dm-bm-line)" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>' +
        '<g class="cross" visibility="hidden"><line x1="0" x2="0" y1="' + T + '" y2="' + (H - Bt) + '" stroke="var(--dm-bm-muted)" stroke-dasharray="3 3"/><circle r="3.5" fill="var(--dm-bm-line)" stroke="var(--dm-color-surface)" stroke-width="1.5"/></g>' +
        '<rect class="hit" x="' + L + '" y="' + T + '" width="' + (W - L - R) + '" height="' + (H - T - Bt) + '" fill="transparent" tabindex="0" aria-label="Survoler ou utiliser les flèches pour consulter les valeurs"/></svg><div class="dm-bm-tooltip" hidden></div>';
      var svg = el.querySelector('svg'), cross = el.querySelector('.cross'), hit = el.querySelector('.hit'), tip = el.querySelector('.dm-bm-tooltip'), idx = res.series.length - 1;
      function show(k) {
        idx = Math.max(0, Math.min(res.series.length - 1, k));
        cross.setAttribute('visibility', 'visible'); cross.setAttribute('transform', 'translate(' + x(idx) + ' 0)'); cross.querySelector('circle').setAttribute('cy', y(res.series[idx]));
        tip.innerHTML = '<b>' + B.frDate(res.dates[idx]) + '</b><br><span style="color:var(--dm-bm-line)">' + esc(cfg.name) + '</span> : <b>' + signed(res.series[idx]) + ' %</b>' +
          (res.compare ? '<br>' + esc(name(cfg.compare.seriesId)) + ' : <b>' + signed(res.compare[idx]) + ' %</b>' : '');
        tip.hidden = false;
        var px = x(idx) / W * svg.clientWidth;
        tip.style.left = Math.max(5, Math.min(el.clientWidth - tip.offsetWidth - 5, px + 12)) + 'px'; tip.style.top = '12px';
      }
      function hide() { cross.setAttribute('visibility', 'hidden'); tip.hidden = true; }
      hit.addEventListener('pointermove', function (e) {
        var b = svg.getBoundingClientRect(), t = ts[0] + ((e.clientX - b.left) / b.width * W - L) / (W - L - R) * dur, best = 0;
        for (var k = 1; k < ts.length; k++) if (Math.abs(ts[k] - t) < Math.abs(ts[best] - t)) best = k;
        show(best);
      });
      hit.addEventListener('pointerleave', hide); hit.addEventListener('focus', function () { show(idx); }); hit.addEventListener('blur', hide);
      hit.addEventListener('keydown', function (e) {
        if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].indexOf(e.key) === -1) return;
        e.preventDefault(); show(e.key === 'Home' ? 0 : e.key === 'End' ? res.series.length - 1 : idx + (e.key === 'ArrowRight' ? 1 : -1));
      });
    }
    function zone(n) { return overlay.querySelector('[data-zone=' + n + ']'); }
    function renderTotals() {
      var total = B.totalWeight(cfg), ok = Math.abs(total - 100) < 1e-7;
      zone('total').textContent = fr(total, 2) + ' %'; zone('total').className = ok ? 'ok' : 'bad';
      zone('wmsg').textContent = ok ? '✓ Total correct' : total < 100 ? 'Il manque ' + fr(100 - total) + ' %' : 'Excédent de ' + fr(total - 100) + ' %';
      zone('wmsg').className = 'dm-bm-small ' + (ok ? 'ok' : 'warning');
      zone('rebhint').textContent = { daily: 'Les poids cibles sont rétablis chaque date d’observation.', monthly: 'Les poids dérivent pendant le mois, puis sont rétablis à la clôture du dernier jour du mois.',
        quarterly: 'Les poids sont rétablis à la clôture de chaque trimestre civil.', yearly: 'Les poids sont rétablis à la clôture de chaque année civile.', none: 'Les poids sont définis au départ, puis dérivent avec les performances.' }[cfg.rebalance];
      zone('count').textContent = cfg.components.length + ' série' + (cfg.components.length > 1 ? 's' : '');
    }
    function renderPreview() {
      if (st.destroyed) return;
      renderTotals();
      var res = st.res, valid = !!(res && res.ok), plot = zone('plot'), ben = cfg.name || 'Benchmark synthétique';
      if (page === 'composition') {
        applyBtn.disabled = !valid || st.loading;
        hint.textContent = st.loading ? 'Lecture des données du DataLoader?' : valid ?
          (edit ? 'Les modifications seront appliquées au graphique sélectionné.' : 'Le graphique sera inséré dans la slide sélectionnée.') : (res && res.error) || '';
        hint.className = 'dm-bm-hint ' + (valid ? '' : 'bad');
      }
      zone('ccy').textContent = cfg.currency + ' · Base 0 %' + (valid ? ' · ' + B.NATURE_RESULT_LABELS[res.nature] : '');
      zone('range').textContent = valid ? B.frDate(res.start) + ' au ' + B.frDate(res.end) + ' · ' + res.observations + ' observations' : 'Période de calcul';
      zone('stats').innerHTML = '<div class="dm-bm-stat"><div class="dm-bm-statlabel"><span class="dm-bm-swatch"></span>' + esc(ben) + '</div><strong style="color:var(--dm-bm-line)">' + (valid ? signed(res.perf) + ' %' : '–') + '</strong></div>' +
        (cfg.compare ? '<div class="dm-bm-stat"><div class="dm-bm-statlabel"><span class="dm-bm-swatch" style="background:var(--dm-bm-compare)"></span>' + esc(name(cfg.compare.seriesId)) + '</div><strong>' + (valid ? signed(res.compPerf) + ' %' : '–') + '</strong></div>' +
          '<div class="dm-bm-stat"><div class="dm-bm-statlabel">Écart de performance</div><strong class="' + (valid ? (res.perf >= res.compPerf ? 'ok' : 'bad') : '') + '">' + (valid ? signed(res.perf - res.compPerf) + ' pt' : '–') + '</strong></div>' : '');
      zone('legend').innerHTML = '<span class="dm-bm-row"><span class="dm-bm-swatch"></span>' + esc(ben) + '</span>' + (cfg.compare ? '<span class="dm-bm-row"><span class="dm-bm-swatch" style="background:var(--dm-bm-compare)"></span>' + esc(name(cfg.compare.seriesId)) + '</span>' : '');
      zone('stack').innerHTML = cfg.components.map(function (c, i) { return '<div style="background:' + COLORS[i % COLORS.length] + ';flex:' + Math.max(0, Number(c.weight) || 0) + '" title="' + esc(name(c.seriesId)) + ' : ' + esc(c.weight) + ' %"></div>'; }).join('');
      zone('legend2').innerHTML = cfg.components.map(function (c, i) { return '<div class="dm-bm-entry"><span class="dm-bm-dot" style="background:' + COLORS[i % COLORS.length] + '"></span><span title="' + esc(name(c.seriesId)) + '">' + esc(name(c.seriesId)) + '</span><b>' + fr(Number(c.weight) || 0, 2) + ' %</b></div>'; }).join('');
      var warns = '';
      if (valid) {
        (res.warnings.concat(res.notes)).forEach(function (w) { warns += '<p class="dm-bm-warn">' + esc(w) + '</p>'; });
        warns += '<details class="dm-bm-method"><summary>Détails du calcul</summary><table class="dm-bm-detail"><tr><th>Série</th><th>Dernière obs.</th><th>Fermetures</th><th>Manquantes</th></tr>' +
          res.components.map(function (c) { return '<tr><td>' + esc(name(c.seriesId)) + '</td><td>' + B.frDate(c.lastObs) + '</td><td>' + c.closures + '</td><td>' + c.missing + '</td></tr>'; }).join('') +
          '</table><p class="dm-bm-small muted">Début demandé ' + B.frDate(res.requestedStart) + ', base observée ' + B.frDate(res.start) + ' ; fin demandée ' + B.frDate(res.requestedEnd) + '. « Fermetures » : dates sans observation jusqu’à ' + B.CLOSURE_MAX_BD + ' consécutives (fermeture de marché probable) ; « Manquantes » : séquences plus longues.</p></details>';
      }
      zone('warns').innerHTML = warns;
      if (valid) drawChart(plot, res);
      else {
        var extra = res && res.code === 'coverage' && st.coverage ? '<p style="margin-top:10px"><button type="button" class="dm-bm-btn" data-act="use-max">Choisir l’historique commun fixe (depuis le ' + B.frDate(st.coverage.start) + ')</button></p>' : '';
        plot.innerHTML = '<div class="dm-bm-plotempty"><div>' + icon('chart') + '<p style="margin-top:8px">' + (st.loading ? 'Lecture des données du DataLoader…' : esc((res && res.error) || 'Aucune donnée')) + '</p>' + (st.loading ? '' : extra) + '</div></div>';
      }
    }
    function renderAll() { renderSettings(); renderPreviewShell(); mountDates([]); renderPreview(); }

    /* --- Catalogue (réutilise le catalogue DataLoader et la recherche des sidebars Données) -------------- */
    var Nav = DM.catalogNavigation, CS = DM.catalogSeries;
    function loadCatalog(force) {
      if (st.catalogRequest) return st.catalogRequest;
      if (st.catalog && !force) return Promise.resolve(st.catalog);
      st.catalogRequest = Promise.resolve().then(function () { return host.catalog(!!force); }).then(function (data) {
        st.catalog = data; return data;
      }).finally(function () { st.catalogRequest = null; });
      return st.catalogRequest;
    }
    function showPage(next) {
      page = next;
      main.hidden = next !== 'composition'; catalogue.hidden = next !== 'catalogue'; confirmation.hidden = next !== 'confirmation';
      title.textContent = next === 'composition' ? compositionTitle : next === 'catalogue' ? 'Catalogue DATA' : 'Confirmer la série';
      overlay.querySelector('.dm-bm-symbol').innerHTML = icon(next === 'composition' ? 'chart' : next === 'catalogue' ? 'db' : 'check');
      overlay.querySelector('[data-act=back]').hidden = next === 'composition' && edit;
      applyBtn.textContent = next === 'catalogue' ? 'Continuer' : next === 'confirmation' ? 'Confirmer et revenir' : edit ? 'Appliquer les modifications' : 'Insérer le graphique';
      hint.textContent = ''; hint.className = 'dm-bm-hint';
      title.focus();
    }
    function openCatalog(mode, index, pair) {
      var cat = { mode: mode, index: index, pair: pair, source: document.activeElement, query: '', applied: '', universe: null, path: [],
        data: st.catalog, basket: CS.create(1), status: 'loading', limit: shared().MAX_RESULTS, field: '', visible: [] };
      st.cat = cat;
      catalogue.innerHTML = '<div class="dm-bm-catalog-toolbar"><div class="dm-catalog-search-row"><div class="dm-tdp-search">' + icon('search') +
        '<input type="search" class="dm-ui-input" id="dm-bm-q" aria-label="Rechercher une série" placeholder="Rechercher : nom, ticker, champ, univers…"></div>' +
        '<div data-czone="modes"></div><select class="dm-ui-select dm-bm-catalog-field" data-cinput="field" aria-label="Filtrer par champ"></select></div>' +
        '<label class="dm-tdp-regex"><input type="checkbox" data-cinput="regex"> Regex</label></div>' +
        '<div class="dm-tdp-body" data-czone="results"></div><div data-cs-tray-slot></div>';
      showPage('catalogue'); syncCatalog(cat, false);
      catalogue.querySelector('#dm-bm-q').focus();
    }
    function syncCatalog(cat, force) {
      cat.status = 'loading'; cat.error = null; renderCatalog();
      loadCatalog(force).then(function (data) {
        if (st.cat !== cat || st.destroyed) return;
        cat.data = data; cat.status = 'ready';
        if (!cat.started) {
          var first = shared().catalogUniverses(data)[0];
          cat.universe = cat.legacyUniverse = first && first.id || null;
          cat.started = true;
        }
        CS.reconcile(cat.basket, data);
        search(cat, cat.query, true);
      }, function (e) {
        if (st.cat !== cat || st.destroyed) return;
        cat.error = e && e.message || 'Catalogue indisponible.'; cat.status = 'error'; renderCatalog();
      });
    }
    function cancelSearch(cat) {
      clearTimeout(cat.searchTimer);
      if (cat.regexJob) cat.regexJob.cancel();
      cat.regexJob = null; cat.searching = false; cat.searchError = null;
      cat.searchEpoch = (cat.searchEpoch || 0) + 1;
    }
    function search(cat, query, immediate) {
      cancelSearch(cat);
      cat.query = query;
      var epoch = cat.searchEpoch;
      cat.searching = cat.regex && !!query.trim();
      renderCatalog();
      cat.searchTimer = setTimeout(function () {
        if (st.cat !== cat || page !== 'catalogue' || epoch !== cat.searchEpoch) return;
        cat.applied = query;
        if (!cat.searching || !cat.data) { cat.searching = false; renderCatalog(); return; }
        cat.regexJob = DM.catalog.searchRegex(query, cat.data.series, cat.data.universes);
        cat.regexJob.promise.then(function (result) {
          if (st.cat !== cat || page !== 'catalogue' || epoch !== cat.searchEpoch) return;
          cat.regexJob = null; cat.searching = false; cat.matches = result.matches || []; cat.searchError = result.error;
          renderCatalog();
        });
      }, immediate ? 0 : 160);
    }
    function renderCatalog(focus) {
      if (page !== 'catalogue' || !st.cat || st.destroyed) return;
      var cat = st.cat, data = cat.data, results = catalogue.querySelector('[data-czone=results]');
      catalogue.querySelector('[data-czone=modes]').innerHTML = Nav.switchHtml(cat);
      var field = catalogue.querySelector('[data-cinput=field]');
      var fields = data ? Array.from(new Set(data.series.map(function (s) { return s.field; }))).sort() : [];
      if (cat.field && fields.indexOf(cat.field) === -1) cat.field = '';
      field.innerHTML = opt('', 'Tous les champs', cat.field) + fields.map(function (f) { return opt(f, f, cat.field); }).join('');
      applyBtn.disabled = true;
      if (!data) {
        results.innerHTML = '<p class="dm-tdp-muted" role="status">' + (cat.error ? esc(cat.error) + ' <button type="button" class="dm-ui-btn" data-act="retry">Réessayer</button>' : 'Chargement du catalogue DataLoader…') + '</p>';
        return;
      }
      var categorized = Nav.enabled(cat) && Nav.mode(cat) === 'categories';
      var found = shared().catalogSearch(cat);
      if (found === null && categorized) found = cat.path.length ? Nav.index(data).records(cat.path.join('/')) : data.series;
      cat.visible = (found || []).filter(function (s) { return !cat.field || cat.field === s.field; });
      var universes = !categorized && !cat.query.trim() ? '<div class="dm-tdp-universes" aria-label="Univers du catalogue">' + shared().catalogUniverses(data).map(function (u) {
        var on = cat.universe === u.id;
        return '<button type="button" class="dm-tdp-universe' + (on ? ' is-on' : '') + '" data-cs-universe="' + esc(u.id) + '" aria-pressed="' + on + '"><strong>' + esc(u.label) + '</strong><span>' + u.count + ' série(s) · ' + esc(u.fields.slice(0, 4).join(', ')) + '</span></button>';
      }).join('') + '</div>' : '';
      var list = cat.searching || cat.query !== cat.applied ? '<p class="dm-tdp-muted" role="status">Recherche en cours…</p>' :
        cat.searchError ? '<p class="dm-tdp-notice dm-tdp-notice--danger" role="alert">' + esc(cat.searchError) + '</p>' :
        cat.visible.length ? '<div class="dm-bm-series-results">' + CS.html(cat.visible, cat.basket, cat.limit) + '</div>' :
        '<p class="dm-tdp-muted" role="status">' + (found === null ? 'Choisissez un univers ou lancez une recherche.' : 'Aucune série ne correspond à la recherche.') + '</p>';
      var error = cat.error ? '<p class="dm-tdp-notice dm-tdp-notice--danger" role="alert">' + esc(cat.error) + '</p>' : '';
      results.innerHTML = Nav.html(cat) + error + universes + list;
      catalogue.querySelector('[data-cs-tray-slot]').innerHTML = CS.tray(cat.basket);
      CS.paint(results);
      var reason = CS.blockReason(cat.basket);
      applyBtn.disabled = cat.status === 'loading' || !!cat.error || !!reason || !cat.basket.selected.size;
      hint.textContent = reason && cat.basket.selected.size ? reason : '';
      if (focus) { var control = catalogue.querySelector(focus); if (control) control.focus({ preventScroll: true }); }
    }
    function dismissPicker() {
      var cat = st.cat;
      if (cat) cancelSearch(cat);
      st.cat = null;
      showPage('composition'); renderPreview();
      if (cat && cat.source && document.contains(cat.source)) cat.source.focus();
      else { var add = overlay.querySelector('[data-act=add]'); if (add) add.focus(); }
    }
    function backPicker() {
      if (page === 'confirmation' && !st.cat.direct) { showPage('catalogue'); renderCatalog(); }
      else dismissPicker();
    }
    function openMetadata(mode, index, pair, current) {
      st.cat = { mode: mode, index: index, pair: pair, direct: true, source: document.activeElement, current: current };
      openConfirmation(fiche(current.seriesId) || { seriesId: current.seriesId, label: name(current.seriesId) });
    }
    function openConfirmation(s) {
      var cat = st.cat, m = s.metadata || {}, pair = cat.pair, current = cat.current || {};
      cancelSearch(cat);
      cat.selected = s; cat.approvedHistory = false;
      var duplicate = !pair && cat.mode !== 'compare' && cfg.components.some(function (c, i) { return c.seriesId === s.seriesId && i !== cat.index; });
      var reason = duplicate ? 'Cette série figure déjà dans la composition.' : !pair ? B.incompatibleReason(s.seriesId, s) : null;
      if (!reason && !pair && (m.unit === 'GBp' || m.currency === 'GBp')) reason = 'La cotation GBp demande une vérification de l’unité effective avant tout calcul.';
      showPage('confirmation');
      var facts = [['Identifiant', s.seriesId], ['Champ', s.field], ['Devise de cotation', pair ? null : (m.currency || 'Non fournie par le Catalogue')], ['Couche déclarée', m.layer], ['Unité déclarée', m.unit],
        ['Historique', m.coverageStart && m.coverageEnd ? B.frDate(m.coverageStart) + ' au ' + B.frDate(m.coverageEnd) : null]];
      var summary = '<aside class="dm-bm-confirm-card"><h3>' + esc(s.label || s.seriesId) + '</h3><dl>' + facts.filter(function (f) { return !!f[1]; }).map(function (f) {
        return '<dt>' + esc(f[0]) + '</dt><dd>' + esc(f[1]) + '</dd>';
      }).join('') + '</dl></aside>';
      var fields;
      if (pair) {
        var p = pair.split('/');
        fields = '<div class="dm-bm-field"><label for="dm-bm-quote">Sens du taux</label><select class="dm-ui-select" id="dm-bm-quote">' +
          opt('', 'Choisir le sens', current.quote || '') + opt('ref_per_local', '1 ' + p[0] + ' = x ' + p[1], current.quote) +
          opt('local_per_ref', '1 ' + p[1] + ' = x ' + p[0], current.quote) + '</select></div>';
      } else {
        fields = '<div class="dm-bm-field"><label for="dm-bm-effective">Devise effective</label>' + currencySelect(current.currency || '') +
          '<p class="dm-bm-small muted" data-czone="ccy-note">La devise effective est celle des observations reçues, qui peut différer de la devise de cotation. Le Catalogue ne la prouve pas : votre déclaration évite une double conversion.</p></div>' +
          '<div class="dm-bm-field"><label for="dm-bm-nature">Type de données</label>' + natureSelect(current.nature || '') + '</div>' +
          '<label class="dm-bm-check" id="dm-bm-level-row" hidden><input type="checkbox" id="dm-bm-level"> Je confirme qu’il s’agit d’un niveau de prix ou d’indice.</label>';
      }
      var checks = '<label class="dm-bm-check"><input type="checkbox" id="dm-bm-explicit"> ' + (pair ? 'Je confirme la paire et le sens du taux.' : 'Je confirme la devise effective et le type de données.') + '</label>';
      confirmation.innerHTML = '<div class="dm-bm-confirm-layout"><div class="dm-bm-confirm-card"><h3>' + (reason ? 'Série indisponible' : 'Métadonnées à vérifier') + '</h3>' +
        (reason ? '<p class="dm-tdp-notice dm-tdp-notice--danger" role="alert">' + esc(reason) + '</p>' : fields + checks + '<p data-czone="history" class="dm-bm-small muted" role="status">Lecture de l’historique…</p>') + '</div>' + summary + '</div>';
      updateConfirmation();
      if (!reason) readHistory(s.seriesId).then(function (points) {
        if (st.cat !== cat || cat.selected !== s || page !== 'confirmation' || st.destroyed) return;
        cat.approvedHistory = points.filter(function (p) { return p.date <= pit() && p.value > 0; }).length >= 2;
        confirmation.querySelector('[data-czone=history]').textContent = cat.approvedHistory ? '' : 'Moins de deux observations exploitables pour cette série.';
        updateConfirmation();
      }, function () {
        if (st.cat !== cat || cat.selected !== s || page !== 'confirmation' || st.destroyed) return;
        confirmation.querySelector('[data-czone=history]').textContent = 'Lecture de l’historique impossible. Revenez au catalogue pour réessayer.';
        updateConfirmation();
      });
    }
    function updateConfirmation(changed) {
      var explicit = confirmation.querySelector('#dm-bm-explicit');
      if (!explicit) { applyBtn.disabled = true; return; }
      if (changed && changed !== explicit) explicit.checked = false;
      var currency = confirmation.querySelector('#dm-bm-effective'), nature = confirmation.querySelector('#dm-bm-nature'), level = confirmation.querySelector('#dm-bm-level'), quote = confirmation.querySelector('#dm-bm-quote');
      if (level) confirmation.querySelector('#dm-bm-level-row').hidden = nature.value !== 'unknown';
      var declared = quote ? !!quote.value : !!(currency.value && nature.value && (nature.value !== 'unknown' || level.checked));
      applyBtn.disabled = !st.cat.approvedHistory || !explicit.checked || !declared;
    }
    function commitSelection() {
      updateConfirmation();
      if (applyBtn.disabled) return;
      var cat = st.cat, id = cat.selected.seriesId;
      if (cat.pair) cfg.fx[cat.pair] = { seriesId: id, quote: confirmation.querySelector('#dm-bm-quote').value };
      else {
        var selected = { seriesId: id, currency: confirmation.querySelector('#dm-bm-effective').value, nature: confirmation.querySelector('#dm-bm-nature').value };
        if (selected.nature === 'unknown') selected.levelConfirmed = true;
        if (cat.mode === 'compare') cfg.compare = selected;
        else if (cat.mode === 'replace') cfg.components[cat.index] = Object.assign(selected, { weight: cfg.components[cat.index].weight });
        else cfg.components.push(Object.assign(selected, { weight: Math.max(0, Math.round((100 - B.totalWeight(cfg)) * 100) / 100) }));
      }
      renderSettings(); dismissPicker(); refresh(true);
    }
    catalogue.addEventListener('input', function (e) {
      if (e.target.id === 'dm-bm-q') search(st.cat, e.target.value, false);
    });
    catalogue.addEventListener('change', function (e) {
      var cat = st.cat, input = e.target.dataset.cinput;
      if (input === 'regex') { cat.regex = e.target.checked; search(cat, cat.query, true); }
      else if (input === 'field') { cat.field = e.target.value; renderCatalog(); }
      else if (cat.data && CS.action(e, cat.basket, cat.data, cat.visible) === true) {
        var id = e.target.dataset.csSeries;
        renderCatalog(id ? '[data-cs-series="' + CSS.escape(id) + '"]' : null);
      }
    });
    catalogue.addEventListener('click', function (e) {
      var cat = st.cat, b = e.target.closest('button');
      if (!cat || !b) return;
      if (b.dataset.act === 'retry') return syncCatalog(cat, true);
      if (b.dataset.catalogMode) { Nav.setMode(cat, b.dataset.catalogMode); return renderCatalog('[data-catalog-mode="' + b.dataset.catalogMode + '"]'); }
      if (b.dataset.catalogPath || b.dataset.csUniverse) {
        if (b.dataset.catalogPath) Nav.select(cat, b.dataset.catalogPath); else cat.universe = b.dataset.csUniverse;
        catalogue.querySelector('#dm-bm-q').value = '';
        return search(cat, '', true);
      }
      var action = cat.data && CS.action(e, cat.basket, cat.data, cat.visible);
      if (action === 'more') { cat.limit += shared().MAX_RESULTS; renderCatalog(); }
      else if (action === true) renderCatalog();
    });
    confirmation.addEventListener('change', function (e) { updateConfirmation(e.target); });

    function close(reason) {
      if (st.destroyed) return;
      st.destroyed = true; clearTimeout(st.timer);
      if (st.cat) cancelSearch(st.cat);
      if (st.dates) st.dates.destroy();
      document.removeEventListener('keydown', onKey, true); overlay.remove();
      if (st.lastFocus && document.contains(st.lastFocus) && st.lastFocus.focus) st.lastFocus.focus();
      if (typeof o.onClose === 'function') o.onClose(reason);
    }
    function apply() {
      if (st.loading || B.validate(cfg, { label: name }).error || !B.requiredSeries(cfg).every(function (id) { return st.histories[id]; })) return;
      var res = computeNow();   // recalcul synchrone sur la configuration COURANTE : jamais une configuration plus récente que l'aperçu
      if (!res.ok) { st.res = res; renderPreview(); return; }
      var final = U.clone(cfg);
      final.name = final.name.trim();
      final.calc = B.calcRecord(res, pit(), new Date().toISOString());
      var r = o.onApply ? o.onApply(final, res) : { ok: true };
      if (r && r.ok === false) { if (o.toast) o.toast(r.message || 'Opération refusée.', 'warning'); return; }
      close('applied');
    }
    overlay.addEventListener('click', function (e) {
      var b = e.target.closest('button');
      if (!b) { if (e.target === overlay && page === 'composition') close('cancel'); return; }
      var a = b.dataset.act;
      if (a === 'close') return page === 'composition' ? close('cancel') : dismissPicker();
      if (a === 'cancel') return page === 'composition' ? close('cancel') : backPicker();
      if (a === 'back') {
        if (page !== 'composition') return backPicker();
        close('back'); if (o.onBack) o.onBack(); return;
      }
      if (a === 'apply') {
        if (b.disabled) return;
        if (page === 'catalogue') return openConfirmation(st.cat.basket.selected.values().next().value);
        if (page === 'confirmation') return commitSelection();
        return apply();
      }
      if (page !== 'composition') return;
      if (a === 'add' && cfg.components.length < B.MAX_COMPONENTS) return openCatalog('add');
      if (a === 'equal') { var w = B.equalWeights(cfg.components.length); cfg.components.forEach(function (c, i) { c.weight = w[i]; }); renderSettings(); return refresh(true); }
      if (a === 'pick-compare') return openCatalog('compare');
      if (a === 'meta-compare') return openMetadata('compare', null, null, cfg.compare);
      if (a === 'remove-compare') { cfg.compare = null; renderSettings(); return refresh(true); }
      if (a === 'use-max') {
        if (!st.coverage) return;
        cfg.period = { kind: 'custom', start: st.coverage.start, end: st.coverage.end };
        st.dateSpec = dateSpec(cfg.period); st.periodError = null; st.dateKey = null;
        return refresh(true);
      }
      if (b.dataset.remove !== undefined) { cfg.components.splice(Number(b.dataset.remove), 1); renderSettings(); return refresh(true); }
      if (b.dataset.replace !== undefined) return openCatalog('replace', Number(b.dataset.replace));
      if (b.dataset.meta !== undefined) return openMetadata('replace', Number(b.dataset.meta), null, cfg.components[Number(b.dataset.meta)]);
      if (b.dataset.fx !== undefined) return openCatalog('fx', null, b.dataset.fx);
      if (b.dataset.metaFx !== undefined) return openMetadata('fx', null, b.dataset.metaFx, cfg.fx[b.dataset.metaFx]);
    });
    overlay.addEventListener('input', function (e) {
      var t = e.target;
      if (t.dataset.weight !== undefined) { cfg.components[Number(t.dataset.weight)].weight = t.value === '' ? '' : Number(t.value); refresh(false); }
      else if (t.id === 'dm-bm-name') { cfg.name = t.value; refresh(false); }
    });
    overlay.addEventListener('change', function (e) {
      var t = e.target;
      if (t.id === 'dm-bm-reb') cfg.rebalance = t.value;
      else if (t.id === 'dm-bm-cur') { cfg.currency = t.value; renderSettings(); }
      else return;
      refresh(true);
    });
    function onKey(e) {
      if (st.destroyed) return;
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); if (page !== 'composition') backPicker(); else close('cancel'); return; }
      if (e.key === 'Enter' && e.target.id === 'dm-bm-q') { e.preventDefault(); search(st.cat, e.target.value, true); return; }
      if (e.key !== 'Tab') return;
      var top = overlay, ctl = Array.prototype.filter.call(top.querySelectorAll('button:not(:disabled),input:not(:disabled),select:not(:disabled),summary,[tabindex="0"]'), function (x) { return x.getClientRects().length && x.tabIndex >= 0; });
      if (!ctl.length) return;
      if (e.shiftKey && document.activeElement === ctl[0]) { e.preventDefault(); ctl[ctl.length - 1].focus(); }
      else if (!e.shiftKey && document.activeElement === ctl[ctl.length - 1]) { e.preventDefault(); ctl[0].focus(); }
    }
    document.addEventListener('keydown', onKey, true);

    renderAll();
    loadCatalog(false).then(function () { if (!st.destroyed) { renderSettings(); renderPreview(); } }, function () {});   // libellés des séries : catalogue chargé en arrière-plan
    refresh(true);
    var first = overlay.querySelector('[data-act=add]'); if (first) first.focus();
    return { close: close };
  }

  B.openDialog = openDialog;
})(window.DeckMaker = window.DeckMaker || {});
