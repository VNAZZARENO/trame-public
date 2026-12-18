/* Adaptateur d'ESSAI NON PERSISTANT : même calculateur et même modèle de texte.
   Aucun appel réseau, aucune modification de projet, aucune certification financière. */
(function (DM) {
  'use strict';
  var FIELDS = ['price', 'px_last', 'nav', 'vl'];
  function eligible(series) {
    return !!(series && FIELDS.indexOf(String(series.field || '').toLowerCase()) !== -1);
  }
  function calculate(series, period, reportingDate, points) {
    if (!eligible(series)) return { ok: false, error: { message: 'Essai réservé aux champs de niveaux price / PX_LAST / NAV / VL.' } };
    var metadata = series.metadata || {}, field = String(series.field).toLowerCase();
    return DM.periodReturnPreview.calculate({ period: period, reportingDate: reportingDate, points: points,
      truncated: Array.isArray(points) && points.length >= DM.tableData.POINTS_LIMIT,
      policy: { version: 'phase6-trial-NOT-APPROVED', dateBasis: 'requested_end', calendar: 'phase5',
        observation: 'at_or_before', initialValue: 'positive', finalValue: 'nonnegative',
        maxAgeDays: DM.tableData.tolerance(metadata.observationFrequency) },
      source: { kind: field === 'nav' || field === 'vl' ? 'nav_level' : 'price_level',
        currency: metadata.currency || 'UNKNOWN', distributions: 'unknown', sameSeries: true } });
  }
  function paragraphs(element, target, formatted) {
    var TM = DM.workspace.textModel, paras = element.content.paragraphs, result;
    if (target.mode === 'edit') result = TM.unlinkFieldAt(paras, target.pos, formatted);
    else result = TM.insertText(paras, target.range, formatted,
      TM.styleAt(paras, target.mode === 'replace' ? { p: target.range.start.p, o: target.range.start.o + 1 } : target.range.start));
    return result && result.ok ? result.paragraphs : null;
  }
  DM.periodReturnTrial = { eligible: eligible, calculate: calculate, paragraphs: paragraphs };
})(window.DeckMaker = window.DeckMaker || {});
