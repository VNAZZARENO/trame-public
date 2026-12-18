/* =============================================================================
   Trame — PHASE 11 (P11-36) : BENCHMARK SYNTHÉTIQUE — PANNEAU DONNÉES
   -----------------------------------------------------------------------------
   Remplace la sidebar Données d'un graphique dont content.benchmark existe (routeur de table-data-panel.js) : composition
   enregistrée, paramètres, état d'automatisation (jamais « à jour » si partiel, périmé ou en échec), « Modifier la composition »
   (rouvre la fenêtre de configuration) et « Recalculer le benchmark ». Aucune écriture directe : tout passe par l'hôte.
   Publie : DeckMaker.benchmark.createPanel(container, props) → { update, destroy }
   props : { context: { element }, onBenchmarkEdit(), onBenchmarkRefresh(), benchmarkRuntime(elementId) }
   ========================================================================== */
(function (DM) {
  'use strict';
  var B = DM.benchmark, U = DM.utils, TD = DM.tableData;
  if (!B || !U || !TD) throw new Error('[DeckMaker:benchmark-panel] benchmark-engine.js doit être chargé avant.');

  function esc(v) { return U.escapeHtml(v); }
  function fr(x, d) { return Number(x).toLocaleString('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d }); }

  function createPanel(container, props) {
    var root = document.createElement('div');
    root.className = 'dm-bm-panel';
    root.setAttribute('data-dm-benchmark-panel', '');
    container.appendChild(root);
    var current = props, destroyed = false;

    function render() {
      if (destroyed) return;
      var e = current.context && current.context.element, cfg = e && e.content && e.content.benchmark;
      if (!cfg) { root.innerHTML = '<p>Ce graphique n’est plus un benchmark synthétique.</p>'; return; }
      var runtime = typeof current.benchmarkRuntime === 'function' ? current.benchmarkRuntime(e.elementId) : null, busy = !!(runtime && runtime.kind === 'refreshing');
      var status = B.statusOf(cfg, TD.parisToday(), runtime), calc = cfg.calc, cls = { a_jour: 'is-ok', fixe: 'is-ok', perimee: 'is-partial', partielle: 'is-partial', jamais: 'is-partial', erreur: 'is-error' }[status.key];
      var periodText = cfg.period.kind === 'custom' ? 'Personnalisée : ' + B.frDate(cfg.period.start) + ' au ' + B.frDate(cfg.period.end) : B.PERIOD_LABELS[cfg.period.kind] + ' (suit la date du jour, Paris)';
      root.innerHTML =
        '<h3>' + esc(cfg.name) + '</h3><p class="muted" style="margin:0">Source : benchmark synthétique</p>' +
        '<div class="dm-bm-status ' + cls + '" role="status" data-bm-status="' + status.key + '"><b>' + esc(busy ? 'Actualisation en cours…' : status.label) + '</b><br>' + esc(busy ? runtime.message : status.message) + '</div>' +
        cfg.components.map(function (c) {
          var label = typeof current.benchmarkLabel === 'function' ? current.benchmarkLabel(c.seriesId) : String(c.seriesId).split('|')[1];
          return '<div class="dm-bm-pc"><span title="' + esc(c.seriesId) + '">' + esc(label) + ' <span class="muted">· ' + esc(c.currency) + ' · ' + esc(B.NATURE_LABELS[c.nature]) + '</span></span><b>' + fr(c.weight, 2) + ' %</b></div>';
        }).join('') +
        '<dl><dt>Rebalancement</dt><dd>' + esc(B.REBALANCE_LABELS[cfg.rebalance]) + '</dd><dt>Devise</dt><dd>' + esc(cfg.currency) + '</dd>' +
        '<dt>Nature</dt><dd>' + esc(B.NATURE_RESULT_LABELS[B.nature(cfg)]) + '</dd><dt>Période</dt><dd>' + esc(periodText) + '</dd>' +
        (cfg.compare ? '<dt>Comparaison</dt><dd title="' + esc(cfg.compare.seriesId) + '">' + esc(typeof current.benchmarkLabel === 'function' ? current.benchmarkLabel(cfg.compare.seriesId) : String(cfg.compare.seriesId).split('|')[1]) + '</dd>' : '') +
        (calc ? '<dt>Calculé sur</dt><dd>' + B.frDate(calc.start) + ' au ' + B.frDate(calc.end) + ' · ' + calc.observations + ' obs.</dd><dt>Date de référence</dt><dd>' + B.frDate(calc.pit) + '</dd><dt>Performance</dt><dd>' + (calc.perf > 0 ? '+' : '') + fr(calc.perf, 2) + ' %</dd>' : '') + '</dl>' +
        (calc && calc.warnings && calc.warnings.length ? calc.warnings.map(function (w) { return '<p class="dm-bm-warn">' + esc(w) + '</p>'; }).join('') : '') +
        '<button type="button" class="dm-bm-btn dm-bm-primary" data-act="edit"' + (busy ? ' disabled' : '') + '>Modifier la composition</button>' +
        '<button type="button" class="dm-bm-btn" data-act="refresh"' + (busy ? ' disabled' : '') + '>Recalculer le benchmark</button>' +
        '<p class="muted" style="font-size:11px">Le recalcul relit toutes les séries du DataLoader et refait le calcul sur tout l’historique ; en cas d’échec, les dernières valeurs validées sont conservées.</p>';
    }
    root.addEventListener('click', function (ev) {
      var b = ev.target.closest('button[data-act]');
      if (!b || b.disabled) return;
      if (b.dataset.act === 'edit' && current.onBenchmarkEdit) current.onBenchmarkEdit();
      if (b.dataset.act === 'refresh' && current.onBenchmarkRefresh) current.onBenchmarkRefresh();
    });
    render();
    return {
      update: function (next) { current = Object.assign({}, current, next || {}); render(); },
      destroy: function () { destroyed = true; root.remove(); }
    };
  }

  B.createPanel = createPanel;
})(window.DeckMaker = window.DeckMaker || {});
