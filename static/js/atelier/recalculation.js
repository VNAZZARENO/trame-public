/* Orchestration seulement : le client existant lit, les résolveurs existants valident,
   le Workspace valide une seule transaction. Aucun calcul financier dupliqué. */
(function (DM) {
  'use strict';
  /* Points d'une série de graphique à période (règle + fréquence enregistrées) : DS.evaluateChart sans confirmation, comme la
     sidebar Données et l'actualisation agent (workspace.js datedChartPoints) ; historique lu tronqué avant le début demandé = refus.
     observation = fin de période demandée et dernière observation réellement utilisée (jamais postérieure). */
  function chartPoints(raw, t, info) {
    var TD = DM.tableData, DS = DM.dateSelection, meta = info && info.metadata || {};
    if (!DS || !DS.evaluateChart) return {error:'Moteur de dates indisponible.'};
    var ev = DS.evaluateChart(null, raw, {frequency:meta.observationFrequency, keep:{rule:t.dateRule, frequency:t.frequency}});
    if (ev.errors.length) return {error:ev.errors[0]};
    var all = TD.normalizePoints(raw);
    if (Array.isArray(raw) && raw.length >= TD.POINTS_LIMIT && all.length && all[0].date > ev.a)
      return {error:'Période trop longue : historique lu limité aux ' + TD.POINTS_LIMIT + ' dernières observations (premier point lu le ' + TD.frDate(all[0].date) + ').'};
    if (!ev.points.length || !ev.last) return {error:'Aucune observation sur la période.'};
    return {points:ev.points.map(function (p) { return {x:p.date, y:p.value}; }), requested:ev.b, observed:ev.last.observed};
  }
  function create(host) {
    var generation = 0, state = {kind:'snapshot', message:'Valeurs enregistrées, non relues depuis les données.'};
    function publish(kind, message, extra) { state = Object.assign({kind:kind, message:message}, extra || {}); if(host.onState)host.onState(state); }
    /* 15/12/2026 : lectures DataLoader par lots de READ_POOL (169 lectures simultanées faisaient expirer des séries) et
       READ_RETRIES nouvelles tentatives par série en échec avant d'abandonner ; progression publiée à chaque série lue. */
    var READ_POOL = 6, READ_RETRIES = 2;
    function pause(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
    async function readAll(ids, serial) {
      var out = new Map(), failed = [], next = 0, done = 0;
      async function one(id) {
        for (var attempt = 0; ; attempt++) {
          try { return await host.points(id, true); }
          catch (e) {
            if (attempt >= READ_RETRIES || serial !== generation) throw e;
            await pause(1500 * (attempt + 1));
          }
        }
      }
      async function worker() {
        while (next < ids.length && serial === generation) {
          var id = ids[next++];
          try { out.set(id, await one(id)); }
          catch (e) { failed.push({id:id, message:(e && e.message) || 'lecture impossible'}); }
          done++;
          if (serial === generation) publish('running', 'Lecture des données : ' + done + ' / ' + ids.length + ' séries' + (failed.length ? ' (' + failed.length + ' en échec)' : '') + '…', {progress:{done:done, total:ids.length}});
        }
      }
      var workers = [];
      for (var w = 0; w < Math.min(READ_POOL, ids.length); w++) workers.push(worker());
      await Promise.all(workers);
      if (failed.length) {
        var names = failed.map(function (f) { return String(f.id).split('|')[1] || f.id; });
        throw new Error('Lecture impossible après ' + (READ_RETRIES + 1) + ' essais pour ' + failed.length + ' série(s) : ' + names.slice(0, 8).join(', ') +
          (names.length > 8 ? '…' : '') + ' (' + failed[0].message.replace(/^\s*DataLoader\s*:?\s*/i, '') + ').');
      }
      return out;
    }
    function cancel() { generation++; publish('cancelled', 'Opération annulée ; dernières valeurs conservées.'); }
    async function run(remote) {
      var serial = ++generation, before = host.getProject(), stamp = JSON.stringify(before);
      // P11-08 : ancre UNIQUE de l'opération = date civile Paris AU TOUT DÉBUT (avant les lectures DataLoader) ; toutes les résolutions et la
      // transaction l'utilisent, même si minuit passe pendant les lectures (aucune date de référence mélangée dans un même résultat)
      var TD = DM.tableData, anchor = TD.parisNow();
      publish('running', remote ? 'Actualisation des sources en cours…' : 'Recalcul local en cours…');
      try {
        var targets = remote ? DM.tableData.reportingTargets(before, true) : [], updates = [], warnings = [];
        // 08/12/2026 : séries de graphique à période relative + fréquence (P12-16) relues dans la MÊME opération (interface seulement :
        // le moteur agent garde sa voie refreshCharts, contrôlée par le serveur)
        var charts = remote && host.chartPeriods ? TD.chartPeriodTargets(before) : [];
        // Une lecture par série, pas une requête par horizon/cellule ; pas de DataLoader depuis une expression.
        var ids = [];
        targets.concat(charts).forEach(function (t) { if (ids.indexOf(t.seriesId) === -1) ids.push(t.seriesId); });
        var histories = await readAll(ids, serial);
        if (serial !== generation) return {ok:false, stale:true};
        TD.withAnchor(anchor, function () {
          for (var j = 0; j < targets.length; j++) {
            var target = targets[j], info = host.series && host.series(target.seriesId), points = histories.get(target.seriesId);
            var resolved = target.performance ? DM.periodPerformance.resolve(target, points, anchor, info) :
              TD.resolve(target.dateRule, points, {reportingDate:anchor, frequency:info&&info.metadata&&info.metadata.observationFrequency});
            if (resolved.error) throw new Error(target.label + ' : ' + resolved.error);
            if (resolved.warning) warnings.push(target.label + ' : ' + resolved.warning);
            updates.push(Object.assign({}, target, {value:resolved.value,
              observation:{requested:resolved.requested, observed:resolved.observed}, performance:resolved.performance}));
          }
          for (var k = 0; k < charts.length; k++) {
            var ct = charts[k], cinfo = host.series && host.series(ct.seriesId), w = chartPoints(histories.get(ct.seriesId), ct, cinfo);
            if (w.error) throw new Error(ct.label + ' : ' + w.error);
            updates.push(Object.assign({}, ct, {points:w.points, observation:{requested:w.requested, observed:w.observed}}));
          }
        });
        if (serial !== generation) return {ok:false, stale:true};
        if (JSON.stringify(host.getProject()) !== stamp) throw new Error('Présentation modifiée pendant les lectures : relancez. Aucune valeur remplacée.');
        // arbitrage D : la date de référence n'est enregistrée (project.reportingDate + marqueur) QUE pour une actualisation DISTANTE
        // COMPLÈTE : toutes les cibles lues, validées et appliquées dans une seule transaction (sinon l'exception ci-dessus : rien d'écrit)
        // V154 (D1) : « complète » = toutes les automatisations dépendantes du PIT ont été actualisées ; les familles que cette opération ne lit pas
        // (graphiques à séries, camemberts relatifs) la rendent PARTIELLE : réussie sur son périmètre, jamais certifiée pour la présentation entière
        // P11-21B : une présentation qui ne contient que des dates internes relatives est quand même actualisée. Une date incalculable ou un
        // graphique non couvert empêche le certificat « actualisation complète ».
        var relativeText = TD.countRelativeTextDates(before);
        var internalCharts = remote && host.chartPeriods ? before.slides.reduce(function (n, slide) {
          return n + slide.elements.filter(function (e) {
            return e.kind === 'chart' && (e.content.series || []).some(function (s) { return s.synthetic; });
          }).length;
        }, 0) : 0;
        var refreshing = !!(remote && (targets.length || charts.length || relativeText || internalCharts));
        var textErrors = refreshing && relativeText ? TD.withAnchor(anchor, function () { return TD.textDateErrors(before); }) : 0;
        var open = refreshing ? TD.uncoveredAutomations(before, {chartPeriods:!!host.chartPeriods}) : [];
        var cert = TD.refreshCertification(remote, targets.length + charts.length + internalCharts, open.length, relativeText, textErrors);
        var meta = cert ? {anchor:anchor, complete:cert.complete} : null;
        var result = TD.withAnchor(anchor, function () { return host.apply(before, updates, !remote, meta); });
        if (!result.ok) throw new Error(result.message || result.error && result.error.message || 'Transaction refusée.');
        if (open.length) result = Object.assign({}, result, {partial:open});
        var hasErrors = host.getProject().slides.some(function (s) { return s.elements.some(function (e) {
          return e.kind === 'table' && e.content.rows.some(function (r) { return Object.keys(r.cells).some(function (k) { return r.cells[k].formula && r.cells[k].formula.state === 'error'; }); });
        }); });
        var partialText = open.length ? 'Actualisation partielle : ' + open.length + ' automatisation(s) relative(s) de graphique ou camembert ne sont pas actualisées par cette opération ; la présentation n’est pas entièrement à jour. ' : '';
        var textNote = textErrors ? 'Une date de texte n\'a pas pu être calculée : actualisation incomplète. ' : '';
        var okMessage = warnings.length ? warnings.join(' ; ') : !targets.length && relativeText ? 'Dates internes recalculées à la date du jour à Paris.' : 'Sources relues et observations validées ; résultats recalculés.';
        publish(hasErrors ? 'unavailable' : warnings.length || open.length || textErrors ? 'warning' : refreshing ? 'fresh' : 'snapshot', hasErrors ?
          'Calcul terminé avec des formules indisponibles ; consultez leurs erreurs.' : refreshing ? textNote + partialText + okMessage :
          'Valeurs vérifiées, non relues depuis les données.', {summary:{remote:!!remote, series:ids.length, values:updates.length, anchor:anchor}});
        return result;
      } catch (e) {
        if (serial === generation) publish('failure', (e.message || 'Source indisponible.') + ' Dernières valeurs validées conservées.');
        return {ok:false, message:e.message};
      }
    }
    return {run:run, cancel:cancel, invalidate:function () { generation++; publish('snapshot','Valeurs enregistrées, non relues depuis les données.'); },
      /* P11-08 (arbitrage B) : après minuit à Paris (retour de focus), la présentation n'est plus « à jour » : message seulement, AUCUNE
         lecture ni actualisation financière, aucune écriture. Une opération en cours garde son ancre et n'est pas interrompue. */
      markStale:function (day) {
        if (state.kind === 'running') return;
        publish('stale', 'La date de référence (Paris) est maintenant le ' + DM.tableData.frDate(day) + ' : les automatisations relatives ne sont plus à jour. Actualisez pour les recalculer ; rien n\'est modifié automatiquement.');
      },
      state:function () { return Object.assign({},state); }};
  }
  DM.recalculation = {create:create};
})(window.DeckMaker = window.DeckMaker || {});
