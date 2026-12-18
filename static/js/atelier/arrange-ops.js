/* ==========================================================================
   DECK MAKER — Organisation des objets (T05.19, T05.20)
   Lot Agent 2 « tableaux et sélection », branche agent2/tableaux-selection.
   Rôle prévu : Aligner, distribuer, rotation de 90°, ordre de superposition, pour une sélection. Opérations pures.
   Calculs normalisés, indépendants du zoom. Boîtes avant rotation (contrat existant).
   Commandes du ruban : DM.workspace.ribbonCommandMap (protocole de l'Agent 1, voir la passation).
   ========================================================================== */
(function (DM) {
  'use strict';
  DM.workspace = DM.workspace || {};
  var U = DM.utils;
  function fail(message) { return { ok: false, message: message }; }
  function check(elements, minimum) {
    if (elements.length < minimum) return fail('Sélectionnez au moins ' + minimum + ' objet(s).');
    if (elements.some(function (e) { return e.locked; })) return fail('La sélection contient un objet verrouillé : déverrouillez-le ou retirez-le de la sélection.');
    return null;
  }
  function round(v) { return Math.round(v * 1e8) / 1e8; }
  function align(elements, where) {
    var error = check(elements, 1);
    if (error) return error;
    if (['left', 'center', 'right', 'top', 'middle', 'bottom'].indexOf(where) === -1) return fail('Alignement inconnu.');
    var horizontal = ['left', 'center', 'right'].indexOf(where) !== -1, pos = horizontal ? 'x' : 'y', size = horizontal ? 'width' : 'height';
    var min = elements.length === 1 ? 0 : Math.min.apply(null, elements.map(function (e) { return e.layout[pos]; }));
    var max = elements.length === 1 ? 1 : Math.max.apply(null, elements.map(function (e) { return e.layout[pos] + e.layout[size]; }));
    var out = elements.map(U.clone);
    out.forEach(function (e) { e.layout[pos] = round(where === 'left' || where === 'top' ? min : where === 'right' || where === 'bottom' ? max - e.layout[size] : (min + max - e.layout[size]) / 2); });
    return { ok: true, elements: out };
  }
  function distribute(elements, horizontal) {
    var error = check(elements, 3);
    if (error) return error;
    var pos = horizontal ? 'x' : 'y', size = horizontal ? 'width' : 'height';
    var out = elements.map(U.clone).sort(function (a, b) { return a.layout[pos] - b.layout[pos]; });
    var start = out[0].layout[pos], last = out[out.length - 1], end = last.layout[pos] + last.layout[size];
    var total = out.reduce(function (sum, e) { return sum + e.layout[size]; }, 0), gap = (end - start - total) / (out.length - 1);
    // P12-17 : les extrémités peuvent être hors slide ; la répartition reste entre elles (espace de travail borné).
    var cursor = start, span = DM.contracts.LIMITS.layoutSpan;
    for (var i = 0; i < out.length; i++) {
      out[i].layout[pos] = round(cursor);
      if (cursor < -span - 1e-8 || cursor + out[i].layout[size] > span + 1e-8) return fail('Répartition impossible dans l’espace de travail : espacez les objets.');
      cursor += out[i].layout[size] + gap;
    }
    return { ok: true, elements: out };
  }
  function rotate(elements, angle) {
    var error = check(elements, 1);
    if (error) return error;
    if (!Number.isFinite(angle)) return fail('Angle invalide.');
    // T05.22 : un connecteur suit ses extrémités, il ne pivote pas (déplacez ses extrémités ou les objets reliés)
    if (elements.some(function (e) { return U.shapes && U.shapes.isConnector(e); })) return fail('Un connecteur ne pivote pas : déplacez ses extrémités ou les objets qu\'il relie.');
    var out = elements.map(U.clone);
    out.forEach(function (e) { e.layout.rotation = round(((e.layout.rotation || 0) + angle + 540) % 360 - 180); });
    return { ok: true, elements: out };
  }
  function reorder(elements, ids, mode) {
    if (['front', 'back', 'forward', 'backward'].indexOf(mode) === -1) return fail('Disposition inconnue.');
    var selected = function (e) { return ids.indexOf(e.elementId) !== -1; }, out = elements.slice();
    if (elements.some(function (e) { return selected(e) && e.locked; })) return fail('La sélection contient un objet verrouillé.');
    if (mode === 'front') out = elements.filter(function (e) { return !selected(e); }).concat(elements.filter(selected));
    if (mode === 'back') out = elements.filter(selected).concat(elements.filter(function (e) { return !selected(e); }));
    if (mode === 'forward') for (var i = out.length - 2; i >= 0; i--) { if (selected(out[i]) && !selected(out[i + 1])) { var a = out[i]; out[i] = out[i + 1]; out[i + 1] = a; } }
    if (mode === 'backward') for (var j = 1; j < out.length; j++) { if (selected(out[j]) && !selected(out[j - 1])) { var b = out[j]; out[j] = out[j - 1]; out[j - 1] = b; } }
    return { ok: true, elements: out };
  }
  var map = DM.workspace.ribbonCommandMap = DM.workspace.ribbonCommandMap || {};
  [['distributeH', 'Distribuer horizontalement', 3], ['distributeV', 'Distribuer verticalement', 3],
    ['rotate90L', 'Pivoter de 90° à gauche', 1], ['rotate90R', 'Pivoter de 90° à droite', 1]].forEach(function (d) {
    map['arrange.' + d[0]] = { label: d[1], icon: 'command', state: function (api) {
      var err = check(api.selection(), d[2]); return { disabled: !!err, reason: err ? err.message : d[1] };
    }, run: function (api) { api.arrange(d[0]); } };
  });
  DM.workspace.arrangeOps = Object.freeze({ align: align, distribute: distribute, rotate: rotate, reorder: reorder });
})(window.DeckMaker = window.DeckMaker || {});
