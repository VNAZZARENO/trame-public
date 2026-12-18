/* Source explicite de PERF_SOURCE. Lecture du snapshot seulement ; aucun accès réseau. */
(function (DM) {
  'use strict';
  var CONTRACT = 'trame-source-1', PERIODS = ['1M', '3M', '6M', 'YTD', '1A'];
  function enabled() {
    return DM.calculationContract.enabled() && (window.TRAME_CALCULATION_CAPABILITIES || {}).formulaSources === CONTRACT;
  }
  function binding(element, cell) {
    var id = cell && cell.formula && cell.formula.sourceBindingId;
    return id && (element.bindings || []).find(function (b) { return b.bindingId === id; }) || null;
  }
  function period(expression) {
    var parsed = DM.formulaPreview.parse(expression, { functions: true }), periods = [];
    function walk(n) {
      if (n.kind === 'call') {
        if (n.name === 'PERF_SOURCE' && n.args.length === 1 && typeof n.args[0].value === 'string' && PERIODS.indexOf(n.args[0].value) !== -1) periods.push(n.args[0].value);
        if (n.name === 'PERF_YTD' && n.args.length === 0) periods.push('YTD');
        n.args.forEach(walk);
      } else if (n.kind === 'binary') { walk(n.left); walk(n.right); }
      else if (n.kind === 'group' || n.kind === 'unary') walk(n.value);
    }
    if (parsed.ok) walk(parsed.value);
    return periods.length && periods.every(function (p) { return p === periods[0]; }) ? periods[0] : null;
  }
  function withPeriod(expression, p) {
    // Les chaînes ordinaires restent intactes ; seuls les appels à argument littéral changent.
    return expression.replace(/"(?:[^"]|"")*"|\bPERF_SOURCE\s*\(\s*"(?:[^"]|"")*"\s*\)|\bPERF_YTD\s*\(\s*\)/gi, function (s) {
      if (/^PERF_YTD/i.test(s) && p === 'YTD') return s;
      return s[0] === '"' ? s : 'PERF_SOURCE("' + p + '")';
    });
  }
  /* P10.5-06 : horizon nommé d'une performance enregistrée. level-return-1 : `period`. level-return-2 (réécrite par une
     actualisation distante, date-selection.js) : seulement si `startRule` est EXACTEMENT la règle de début de l'horizon
     (period-performance.js, mêmes clés, mêmes valeurs, mêmes types) ; toute autre règle → null (jamais réinterprétée). */
  function horizon(snapshot) {
    if (snapshot.version === 'level-return-1') return snapshot.period;
    var r = snapshot.version === 'level-return-2' ? snapshot.startRule : null;
    if (!r || typeof r !== 'object' || Array.isArray(r)) return null;
    for (var i = 0; i < PERIODS.length; i++) {
      var h = DM.periodPerformance.startRuleOf(PERIODS[i]), kr = Object.keys(r).sort(), kh = Object.keys(h).sort();
      if (kr.join('|') === kh.join('|') && kh.every(function (k) { return r[k] === h[k]; })) return PERIODS[i];
    }
    return null;
  }
  function read(element, cell, p, reporting) {
    function fail(message) { throw { formulaPreviewError: true, kind: 'SOURCE', message: message }; }
    if (typeof p !== 'string' || PERIODS.indexOf(p) === -1) fail('PERF_SOURCE attend 1M, 3M, 6M, YTD ou 1A.');
    var b = binding(element, cell), snapshot = b && b.performance;
    if (!enabled() || !b || b.role !== 'series' || !b.seriesId || !snapshot) fail('Associez explicitement une source à la formule dans Données.');
    if (horizon(snapshot) !== p) fail('Période modifiée : actualisez explicitement la source dans Données.');
    var points = [snapshot.start, snapshot.end].map(function (x) { return { date: x.observed, value: x.value }; });
    var result = DM.periodPerformance.resolve(b, points, reporting, null);
    if (result.error) fail(result.error);
    if (['start', 'end'].some(function (k) { return result.performance[k].requested !== snapshot[k].requested || result.performance[k].observed !== snapshot[k].observed; })) fail('Provenance à actualiser pour cette date.');
    return result.fraction;
  }
  DM.formulaSource = { contract: CONTRACT, enabled: enabled, binding: binding, period: period, withPeriod: withPeriod, read: read };
})(window.DeckMaker = window.DeckMaker || {});
