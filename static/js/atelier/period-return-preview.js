/* P6-09 : calcul PUR d'essai sur des niveaux d'une même série. Non branché à la persistance.
   La politique est obligatoire et explicite. Aucune convention métier n'est approuvée par cet outil.
   Réutilise les dates/observations Phase 5 ; aucun réseau, cache ou moteur d'automatisation supplémentaire. */
(function (DM) {
  'use strict';
  var PERIODS = { '1M': { kind: 'offset', n: 1, unit: 'months' }, '3M': { kind: 'offset', n: 3, unit: 'months' },
    '6M': { kind: 'offset', n: 6, unit: 'months' }, 'YTD': { kind: 'ytd' }, '1A': { kind: 'offset', n: 1, unit: 'years' } };
  function fail(message) { return { ok: false, error: { message: message }, mode: 'preview' }; }
  function calculate(options) {
    var o = options || {}, TD = DM.tableData, policy = o.policy;
    if (!TD) return fail('Résolveur de dates indisponible.');
    if (!policy || !policy.version || policy.dateBasis !== 'requested_end' || policy.calendar !== 'phase5' ||
        policy.observation !== 'at_or_before' || policy.initialValue !== 'positive' || policy.finalValue !== 'nonnegative' ||
        !Number.isInteger(policy.maxAgeDays) || policy.maxAgeDays < 0) return fail('Politique de démonstration explicite requise ; aucune convention par défaut.');
    if (!o.source || ['price_level', 'total_return_level', 'nav_level'].indexOf(o.source.kind) === -1 ||
        typeof o.source.currency !== 'string' || !o.source.currency || o.source.sameSeries !== true ||
        ['included', 'excluded', 'unknown'].indexOf(o.source.distributions) === -1) return fail('Nature, devise, distributions et comparabilité de source doivent être explicites.');
    if (!Object.prototype.hasOwnProperty.call(PERIODS, o.period)) return fail('Horizon inconnu.');
    if (!TD.parseDay(o.reportingDate)) return fail('Date de fin absente ou invalide.');
    if (!Array.isArray(o.points) || !o.points.length) return fail('Historique absent.');
    var dates = Object.create(null);
    for (var i = 0; i < o.points.length; i++) {
      var p = o.points[i];
      if (!p || !TD.parseDay(p.date) || dates[p.date]) return fail('Date invalide ou doublon dans l’historique.');
      dates[p.date] = true;
      if (p.value !== null && (typeof p.value !== 'number' || !Number.isFinite(p.value))) return fail('Valeur historique non numérique ou non finie.');
    }
    var requested = TD.requestedFrom ? TD.requestedFrom(PERIODS[o.period], o.reportingDate) : TD.requestedDate(PERIODS[o.period], o.reportingDate);   // P10-26 D2 : début = recul depuis la fin explicite
    if (requested.error) return fail(requested.error);
    var normalized = TD.normalizePoints(o.points);
    // Le seuil est celui explicitement fourni par l'appelant de l'essai, pas un seuil métier implicite.
    var start = TD.observe(normalized, requested.date, { unbounded: true, truncated: o.truncated === true });
    var end = TD.observe(normalized, o.reportingDate, { unbounded: true, truncated: o.truncated === true });
    if (start.error || end.error) return fail(start.error || end.error);
    if (start.gapDays > policy.maxAgeDays || end.gapDays > policy.maxAgeDays) return fail('Observation hors du seuil explicite de cet essai.');
    if (start.value <= 0) return fail('Valeur initiale strictement positive requise par la politique d’essai.');
    if (end.value < 0) return fail('Valeur finale négative refusée par la politique d’essai.');
    if (start.observed >= end.observed) return fail('Deux observations distinctes et chronologiques sont nécessaires.');
    var fraction = end.value / start.value - 1;
    if (!Number.isFinite(fraction)) return fail('Résultat non fini.');
    return { ok: true, mode: 'preview', financiallyValidated: false, fraction: fraction,
      period: o.period, start: start, end: end, conventionVersion: policy.version };
  }
  function formatFraction(value, decimals) {
    if (typeof value !== 'number' || !Number.isFinite(value) || !Number.isInteger(decimals) || decimals < 0 || decimals > 6) return null;
    return new Intl.NumberFormat('fr-FR', { style: 'percent', signDisplay: 'exceptZero', minimumFractionDigits: decimals, maximumFractionDigits: decimals }).format(value);
  }
  DM.periodReturnPreview = { calculate: calculate, formatFraction: formatFraction };
})(window.DeckMaker = window.DeckMaker || {});
