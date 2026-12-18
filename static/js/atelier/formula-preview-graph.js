/* Graphe PUR d'essais locaux. Aucune lecture d'une formule dans les cellules du projet :
   seules les expressions explicitement confiées par l'utilisateur à la session sont évaluées.
   Pas de persistance, rebasage, fonction Excel ou appel réseau. */
(function (DM) {
  'use strict';
  var MAX_FORMULAS = 128, MAX_REFERENCES = 1024, MAX_READS = 16384;
  function fail(kind, message) { return { ok: false, error: { kind: kind, message: message, position: 0 } }; }
  function references(expression, options) {
    var parsed = DM.formulaPreview.parse(expression, options);
    if (!parsed.ok) return parsed;
    var out = [], seen = Object.create(null), work = 0;
    function add(row, col) {
      var address = DM.formulaPreview.address(row, col);
      if (!seen[address]) {
        if (out.length >= MAX_REFERENCES) throw new Error('references-limit');
        seen[address] = true; out.push({ row: row, col: col, address: address });
      }
    }
    function walk(node) {
      if (++work > DM.formulaPreview.limits.tokens * 2) throw new Error('references-limit');
      if (node.kind === 'ref') add(node.row, node.col);
      else if (node.kind === 'range') {
        var r0 = Math.min(node.first.row, node.last.row), r1 = Math.max(node.first.row, node.last.row);
        var c0 = Math.min(node.first.col, node.last.col), c1 = Math.max(node.first.col, node.last.col);
        if ((r1 - r0 + 1) * (c1 - c0 + 1) > MAX_REFERENCES) throw new Error('references-limit');
        for (var r = r0; r <= r1; r++) for (var c = c0; c <= c1; c++) add(r, c);
      } else if (node.kind === 'group' || node.kind === 'unary') walk(node.value);
      else if(node.kind==='call')node.args.forEach(walk);
      else if (node.kind === 'binary') { walk(node.left); walk(node.right); }
    }
    try { walk(parsed.value); }
    catch (error) { if (error.message !== 'references-limit') throw error; return fail('LIMIT', 'Plage ou graphe d’essai trop grand.'); }
    return { ok: true, value: out };
  }
  function calculate(formulas, read, options) {
    if (!formulas || typeof formulas !== 'object' || Array.isArray(formulas)) return fail('TYPE', 'Dictionnaire d’essais locaux attendu.');
    var keys = Object.keys(formulas), own = function (key) { return Object.prototype.hasOwnProperty.call(formulas, key); };
    if (keys.length > MAX_FORMULAS) return fail('LIMIT', 'Trop d’essais dans la session.');
    var results = Object.create(null), dependencies = Object.create(null), refs = Object.create(null), state = Object.create(null);
    for (var i = 0; i < keys.length; i++) {
      var key = keys[i], position = DM.formulaPreview.parse('=' + key);
      if (!/^[A-Z]+[1-9]\d*$/.test(key) || !position.ok || position.value.kind !== 'ref') return fail('REFERENCE', 'Adresse d’essai non valide.');
      var extracted = references(formulas[key], options);
      refs[key] = extracted.ok ? extracted.value : [];
      dependencies[key] = refs[key].map(function (r) { return r.address; });
      if (!extracted.ok) results[key] = extracted;
    }
    var stack = [], cycles = [], cyclic = Object.create(null);
    function visit(key) {
      if (state[key] === 2) return;
      if (state[key] === 1) {
        var cycle = stack.slice(stack.indexOf(key));
        cycle.forEach(function (member) { cyclic[member] = true; });
        cycles.push(cycle.concat(key)); return;
      }
      state[key] = 1; stack.push(key);
      dependencies[key].forEach(function (address) { if (own(address)) visit(address); });
      stack.pop(); state[key] = 2;
    }
    keys.forEach(visit);
    Object.keys(cyclic).forEach(function (key) { results[key] = fail('CYCLE', 'Cycle dans les essais de session : ' + cycles.map(function (c) { return c.join(' → '); }).join(' ; ')); });
    var reads = 0, evaluated = [], reused = [];
    function valueOf(key) {
      if (results[key]) return results[key];
      // Le coordinateur fournit uniquement des résultats dont la signature exacte a été vérifiée.
      // Les erreurs de syntaxe et cycles ont déjà été traités et ne sont jamais contournés.
      var cached = options && typeof options.cached === 'function' && options.cached(key);
      if (cached && cached.ok && cached.value && (typeof cached.value.number === 'number' && Number.isFinite(cached.value.number) ||
          typeof cached.value.number === 'string' || typeof cached.value.number === 'boolean')) {
        reused.push(key); results[key] = cached; return cached;
      }
      evaluated.push(key);
      results[key] = DM.formulaPreview.calculate(formulas[key], function (reference) {
        if (++reads > MAX_READS) throw { formulaPreviewError: true, kind: 'LIMIT', message: 'Budget de lecture du graphe dépassé.' };
        if (!own(reference.address)) return typeof read === 'function' ? read(reference) : undefined;
        var upstream = valueOf(reference.address);
        if (!upstream.ok) throw { formulaPreviewError: true, kind: upstream.error.kind, message: reference.address + ' : ' + upstream.error.message };
        return upstream.value.number;
      }, Object.assign({}, options, options && typeof options.source === 'function' ? {source:function(period){return options.source(key,period);}} : {}));
      return results[key];
    }
    keys.forEach(valueOf);
    return { ok: true, mode: 'preview', results: results, dependencies: dependencies, cycles: cycles, evaluated: evaluated, reused: reused };
  }
  DM.formulaPreviewGraph = { references: references, calculate: calculate, maxFormulas: MAX_FORMULAS };
})(window.DeckMaker = window.DeckMaker || {});
